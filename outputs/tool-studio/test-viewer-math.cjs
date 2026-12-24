// Exercise production mating and movement math without a browser or paid API.
const fs=require('fs'),assert=require('node:assert/strict');
const THREE=require('../phase2/node_modules/three/build/three.cjs');
const source=fs.readFileSync('outputs/tool-studio/web/tool.js','utf8');
function fn(name,next){return source.slice(source.indexOf('function '+name+'('),source.indexOf('function '+next+'('));}
const setup=new Function('THREE',`
let mateBefore=null,mateLocked=false,matePick=null;
const targetGroup=new THREE.Group();targetGroup.position.set(10,20,30);targetGroup.updateMatrixWorld(true);
const values={'mate-gap':{value:0},'mate-slide':{value:0},'mate-side':{value:0},'mate-axis':{value:'y'},'mate-status':{}};
const $=id=>values[id],poseNow=()=>({translation:[0,0,0],rotation:[0,0,0]}),mateLockUI=()=>{},markMates=()=>{},dragToggle={},controls={};
let pose;const setPose=p=>pose=p;
const mateData={battery:{normal:[0,0,1],point:[0,0,0]},holder:{normal:[0,0,-1],point:[2,3,4]},turn:0};
${fn('tangent','previewMate')}${fn('previewMate','nudgeVector')}${fn('nudgeVector','nudgeHolder')}
return {previewMate,nudgeVector,values,mateData,targetGroup,getPose:()=>pose};`);
const t=setup(THREE),battery=t.targetGroup.position.clone();t.previewMate();
function contact(){const p=t.getPose();const q=new THREE.Quaternion().setFromEuler(new THREE.Euler(...p.rotation.map(THREE.MathUtils.degToRad),'ZYX'));return {p:new THREE.Vector3(...t.mateData.holder.point).applyQuaternion(q).add(new THREE.Vector3(...p.translation)),n:new THREE.Vector3(...t.mateData.holder.normal).applyQuaternion(q)};}
assert(contact().p.distanceTo(battery)<1e-8);assert(contact().n.distanceTo(new THREE.Vector3(0,0,-1))<1e-8);
t.values['mate-slide'].value=5;t.values['mate-gap'].value=.3;t.previewMate();assert(contact().p.distanceTo(new THREE.Vector3(10,25,30.3))<1e-8);assert(t.targetGroup.position.equals(battery));
for(const [direction,expected] of [['left',[-2,0,0]],['right',[2,0,0]],['up',[0,2,0]],['down',[0,-2,0]]])assert(t.nudgeVector(new THREE.Vector3(0,0,1),new THREE.Vector3(1,0,0),new THREE.Vector3(0,1,0),direction,2).distanceTo(new THREE.Vector3(...expected))<1e-8);
t.values['mate-gap'].value=NaN;assert.throws(()=>t.previewMate(),/finite offsets/);
console.log('PASS: mating aligns contacts and opposing normals; slide and gap move holder only; directional nudges; invalid input rejected');
