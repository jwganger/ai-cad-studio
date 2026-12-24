import pg from 'pg';import fs from 'node:fs';import path from 'node:path';
let pool;
export function db(){return pool??=new pg.Pool({connectionString:process.env.DATABASE_URL,ssl:{rejectUnauthorized:true,ca:fs.readFileSync(path.join(process.cwd(),'supabase-ca.txt'),'utf8')},max:2,idleTimeoutMillis:10000,connectionTimeoutMillis:8000,options:'-c search_path=design_studio -c statement_timeout=10000'});}
