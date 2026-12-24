import {access} from '../../lib/access';import {relay,sendResult} from '../../lib/relay';
export const config={api:{bodyParser:false,responseLimit:'3mb'}};
const allowed=new Set(['tools','tool','tool_source','tool_view','tool_export','tool_fit_test','home','device_evidence','device_reference_image','video_design','video_view','video_frame','release','release_view','release_job','families','family_job','family_view','family_impact','projects','phase3','upload','state','proposal','job','library','evidence','recording','reference']);
export default async function handler(req,res){const route=(req.query.route||[]).join('/');const write=req.method==='POST';if(!['GET','POST'].includes(req.method)){res.status(405).end();return;}if(!await access(req,res,write))return;
 try{let body=Buffer.alloc(0);for await(const chunk of req){body=Buffer.concat([body,chunk]);if(body.length>1048576){res.status(413).json({error:'Upload chunk exceeds 1 MB'});return;}}
 if(write){if(!['action','chunk'].includes(route))throw Error('Unsupported command');if(route==='action'){const d=JSON.parse(body.toString());if(['pairing','enable_phone','forget_phones'].includes(d.action))throw Error('This setup action belongs on the home computer');}}
 else if(!allowed.has(route))throw Error('Unsupported request');
 const url=new URL(req.url,'https://local');const headers={};if(req.headers.range)headers.Range=req.headers.range;if(['recording','tool_source','tool_export','tool_fit_test'].includes(route)&&!headers.Range)headers.Range='bytes=0-1048575';
 sendResult(res,await relay({method:req.method,path:url.pathname+url.search,headers,body:body.toString('base64')}));
 }catch{res.status(400).json({error:'The request could not be completed. Check the connection and refresh.'});}}
