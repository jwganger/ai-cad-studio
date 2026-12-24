const fs=require('fs'),assert=require('assert');const text=fs.readFileSync('outputs/tool-studio/web/tool.js','utf8');const fn=text.slice(text.indexOf('function selectCorner('),text.indexOf('function clearFaceHighlight()'));
class V {constructor(x,y,z){this.x=x;this.y=y;this.z=z;}clone(){return new V(this.x,this.y,this.z)}project(){return this}distanceTo(){return 10}}
let occluded=false;class R{constructor(){this.ray={origin:{}}}setFromCamera(){}intersectObjects(){return occluded?[{distance:1,object:{userData:{selectable:true}}}]:[]}}
const factory=new Function('THREE',`let corners=[{id:'a',point:[0,0,0]},{id:'b',point:[.5,0,0]}],camera={},group={children:[]},box=[0,0,0,1,1,1],selectedFaces=new Map(),selectedCorners=new Map(),modelSelection=null;const $=()=>({value:''}),highlight=()=>{};${fn};return {selectCorner,selectedCorners};`);
const t=factory({Vector3:V,Vector2:V,Raycaster:R}),rect={left:0,top:0,width:100,height:100};
t.selectCorner({clientX:50,clientY:50},rect);assert.equal(t.selectedCorners.size,1);
t.selectCorner({clientX:75,clientY:50,ctrlKey:true},rect);assert.equal(t.selectedCorners.size,2);
t.selectCorner({clientX:75,clientY:50,ctrlKey:true},rect);assert.equal(t.selectedCorners.size,1);
t.selectCorner({clientX:50,clientY:50},rect);assert.equal(t.selectedCorners.size,0);t.selectCorner({clientX:50,clientY:50},rect);assert.equal(t.selectedCorners.size,1);
occluded=true;assert.equal(t.selectCorner({clientX:75,clientY:50},rect),false);assert.equal(t.selectedCorners.size,1);
console.log('PASS corner hit tolerance, Ctrl-add, Ctrl-remove, occlusion');
