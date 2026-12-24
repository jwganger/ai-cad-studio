const fs=require('node:fs'),assert=require('node:assert/strict');
const code=fs.readFileSync(__dirname+'/web/tool.js','utf8');
const travelContact=Function(code.slice(code.indexOf('function travelContact('),code.indexOf('// Fast discrete sampling'))+';return travelContact;')();
const sheet=(body,z,up,x=0)=>({id:body,body,positions:[[x,0,z],[x+2,0,z],[x+2,2,z],[x,2,z]],triangles:up?[[0,1,2],[0,2,3]]:[[0,2,1],[0,3,2]]});
const body=(name,z,h,x=0)=>[sheet(name,z,false,x),sheet(name,z+h,true,x)];
const run=(a,b,travel,axis='+Z')=>travelContact({faces:a.concat(b)},{fixed:'a',moving:'b',travel,axis});
const a=body('a',4.25,.02),b=body('b',0,1);
assert.equal(run(a,b,10).travel,3.25);
assert.equal(run(a,b,3),null);
assert.equal(run(a,b,3.25).travel,3.25);
assert.equal(run(body('a',-1,1),b,20),null);
assert.equal(run(body('a',-1,1),b,20,'-Z').travel,0);
assert.equal(run(body('a',4,1,2),b,12),null);
assert.equal(run(body('a',4,1,1.999),b,12).travel,3);
for(const f of a.concat(b))for(const p of f.positions)p.unshift(p.pop());
assert.equal(run(a,b,10,'+X').travel,3.25);
console.log('Sweep tests passed');
if(process.argv[2]) {
 const view=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 console.time('tray sweep');
 const result=travelContact(view,{fixed:'import-1',moving:'import-4',travel:30,axis:'+Z'});
 console.timeEnd('tray sweep'); console.log(result)
}
