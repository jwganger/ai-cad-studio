import {db} from '../../lib/db';import {equal,seal,open} from '../../lib/crypto';
export const config={api:{bodyParser:{sizeLimit:'4mb'},responseLimit:'3mb'}};
import {ready} from '../../lib/config.mjs';
export default async function handler(req,res){if(!ready(res))return;res.setHeader('Cache-Control','no-store');if(req.method!=='POST'||!equal(req.headers.authorization,'Bearer '+process.env.BRIDGE_TOKEN)){res.status(401).json({error:'Unauthorized'});return;}try{
 await db().query("INSERT INTO host(id,seen) VALUES('home',now()) ON CONFLICT(id) DO UPDATE SET seen=now()");
 if(req.body.result){const {id,response}=req.body.result;if(typeof id!=='string'||!response||JSON.stringify(response).length>3750000)throw Error('Invalid result');await db().query("UPDATE requests SET state='done',result=$2 WHERE id=$1 AND state='claimed'",[id,seal(response)]);}
 await db().query("DELETE FROM requests WHERE expires<now()-interval '15 minutes'");await db().query('DELETE FROM auth_limits WHERE until<now()');
 const r=await db().query("UPDATE requests SET state='claimed' WHERE id=(SELECT id FROM requests WHERE state='queued' AND expires>now() ORDER BY created FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id,payload");
 res.json(r.rowCount?{job:{id:r.rows[0].id,...open(r.rows[0].payload)}}:{job:null});
 }catch{res.status(503).json({error:'Relay temporarily unavailable'});}}
