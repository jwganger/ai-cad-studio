import {createCipheriv,createDecipheriv,randomBytes,createHmac,timingSafeEqual} from 'node:crypto';
export function seal(value){const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',Buffer.from(process.env.RELAY_KEY,'hex'),iv);const raw=Buffer.concat([c.update(JSON.stringify(value),'utf8'),c.final()]);return Buffer.concat([iv,raw,c.getAuthTag()]).toString('base64');}
export function open(value){const b=Buffer.from(value,'base64'),d=createDecipheriv('aes-256-gcm',Buffer.from(process.env.RELAY_KEY,'hex'),b.subarray(0,12));d.setAuthTag(b.subarray(-16));return JSON.parse(Buffer.concat([d.update(b.subarray(12,-16)),d.final()]).toString());}
export function equal(a,b){if(typeof a!=='string'||typeof b!=='string'||!a||!b)return false;const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
export function csrf(email){return createHmac('sha256',process.env.NEXTAUTH_SECRET).update('design-csrf:'+email).digest('hex');}
