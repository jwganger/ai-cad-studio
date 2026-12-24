import CredentialsProvider from 'next-auth/providers/credentials';
import {createHash} from 'node:crypto';
import {db} from './db';
const inventory=process.env.INVENTORY_DASHBOARD_URL?.replace(/\/$/,'');
export const authOptions={secret:process.env.NEXTAUTH_SECRET,session:{strategy:'jwt',maxAge:30*86400},pages:{signIn:'/login'},providers:[CredentialsProvider({name:'AI CAD Studio',credentials:{email:{label:'Email',type:'email'},password:{label:'Password',type:'password'}},async authorize(credentials){
 const email=String(credentials?.email||'').trim();const password=String(credentials?.password||'');if(!email||email.length>254||!password||password.length>512)return null;
 const key=createHash('sha256').update(email.toLowerCase()).digest('hex');
 const attempt=await db().query(`INSERT INTO auth_limits(key,count,until) VALUES($1,1,now()+interval '15 minutes') ON CONFLICT(key) DO UPDATE SET count=CASE WHEN auth_limits.until<now() THEN 1 ELSE auth_limits.count+1 END,until=CASE WHEN auth_limits.until<now() THEN now()+interval '15 minutes' ELSE auth_limits.until END RETURNING count`,[key]);if(attempt.rows[0].count>10)return null;
 const jar=new Map();async function request(path,options={}){const res=await fetch(inventory+path,{...options,redirect:'manual',signal:AbortSignal.timeout(10000),headers:{...options.headers,Cookie:[...jar].map(([k,v])=>k+'='+v).join('; ')}});for(const cookie of res.headers.getSetCookie()){const pair=cookie.split(';')[0],i=pair.indexOf('=');jar.set(pair.slice(0,i),pair.slice(i+1));}return res;}
 try{const response=await request('/api/auth/csrf');const token=await response.json();if(!token.csrfToken)return null;await request('/api/auth/callback/credentials',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded',Origin:inventory},body:new URLSearchParams({csrfToken:token.csrfToken,email,password,callbackUrl:inventory,json:'true'})});const session=await (await request('/api/auth/session')).json();if(!session.user?.email)return null;await db().query('DELETE FROM auth_limits WHERE key=$1',[key]);return {id:'owner',email:session.user.email,name:session.user.name||'Operator'};}catch{return null;}
 }})]};
