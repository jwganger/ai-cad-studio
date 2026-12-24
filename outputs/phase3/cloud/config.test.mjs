import test from 'node:test';
import assert from 'node:assert/strict';
import {randomBytes} from 'node:crypto';
import {configured, ready} from './lib/config.mjs';
const sample = () => randomBytes(32).toString('hex');
const env = {NEXTAUTH_URL:'https://studio.fixture.local', INVENTORY_DASHBOARD_URL:'https://inventory.fixture.local',
 NEXTAUTH_SECRET:sample(), BRIDGE_TOKEN:sample(), RELAY_KEY:sample(), DATABASE_URL:'postgresql://db.local/shop'};
test('configuration is fail closed for each missing field',()=>{
 assert.equal(configured(env),true);
 for(const k of Object.keys(env)) assert.equal(configured({...env,[k]:undefined}),false);
});
test('demo origins, repeated keys and accidental downgrade are rejected',()=>{
 for(const overrides of [{NEXTAUTH_URL:'http://studio.fixture.local'}, {INVENTORY_DASHBOARD_URL:'https://example.com'},
  {RELAY_KEY:'0'.repeat(64)}, {NEXTAUTH_SECRET:env.BRIDGE_TOKEN}, {BRIDGE_TOKEN:'placeholder'}])
   assert.equal(configured({...env,...overrides}),false);
});
test('unconfigured route fails before using a provider',()=>{
 const old=process.env.BRIDGE_TOKEN;
 try {
  delete process.env.BRIDGE_TOKEN;
  let status;
  assert.equal(ready({setHeader(){},status(n){status=n;return this;},json(){}}),false);
  assert.equal(status,503);
 } finally {if(old!==undefined)process.env.BRIDGE_TOKEN=old;}
});
