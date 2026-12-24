import NextAuth from 'next-auth';import {authOptions} from '../../../lib/auth';import {ready} from '../../../lib/config.mjs';
const auth=NextAuth(authOptions);
export default function handler(req,res){if(ready(res))return auth(req,res);}
