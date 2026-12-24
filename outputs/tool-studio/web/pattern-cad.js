import * as THREE from 'three';
export function patternFields({form,field,inputs,button,el,ctx,op}) {
 const mode=field('pattern_type','Pattern type',op.pattern_type||'rectangular','select',[['rectangular','Rectangular'],['circular','Circular']]);
 const status=el('p','Select origin axes or straight model edges.');form.append(status);
 let pending=null;
 const axes=structuredClone(op.axes||[{direction:[1,0,0],quantity:3,distance:0},{direction:[0,1,0],quantity:3,distance:0}]);
 let circular=structuredClone(op.pattern_axis||{origin:[0,0,0],direction:[0,0,1]});
 const axisOptions=[['X','X axis'],['Y','Y axis'],['Z','Z axis'],['edge','Selected edge']];
 const vec=k=>[k==='X'?1:0,k==='Y'?1:0,k==='Z'?1:0];
 const originName=d=>['X','Y','Z'].find(k=>vec(k).every((v,i)=>v===d[i]))||'edge';
 const distribution=field('distribution','Distribution',op.distribution||'extent','select',[]);
 for(let i=0;i<2;i++) {
  const a=axes[i],n=i+1;
  const select=field('axis'+i,'Axis '+n,originName(a.direction),'select',axisOptions);
  select.onchange=()=>{if(select.value!=='edge')axes[i].direction=vec(select.value);};
  const pick=button('Select axis '+n+' edge',()=>{pending=i;ctx.selectEdges();status.textContent='Select a straight edge for axis '+n+'.';});pick.dataset.patternRect='';form.append(pick);
  field('quantity'+i,'Axis '+n+' quantity',a.quantity??3);
  const distance=field('distance'+i,'Axis '+n+' distance · mm',a.distance??0);
  distance.addEventListener('focus',()=>document.dispatchEvent(new CustomEvent('studio-pattern-distance',{detail:{target:inputs.target.value,direction:axes[i].direction,distance,index:n}})));
  field('symmetric'+i,'Axis '+n+' direction',a.symmetric?'symmetric':'one','select',[['one','One Direction'],['symmetric','Symmetric']]);
 }
 const circularSelect=field('circular_axis','Rotation axis',originName(circular.direction),'select',axisOptions);
 circularSelect.onchange=()=>{if(circularSelect.value!=='edge')circular={origin:[0,0,0],direction:vec(circularSelect.value)};};
 const circularPick=button('Select rotation axis edge',()=>{pending='circular';ctx.selectEdges();status.textContent='Select a straight edge for the rotation axis.';});form.append(circularPick);
 field('quantity','Quantity',op.quantity??3);field('angle','Angle · °',op.angle??180);
 function visibility(reset=false) {
  const rect=mode.value==='rectangular';document.dispatchEvent(new Event('studio-distance-close'));
  if(reset||!distribution.options.length){distribution.replaceChildren();for(const [v,t]of rect?[['extent','Extent'],['spacing','Spacing']]:[['full','Full'],['partial','Partial'],['symmetric','Symmetric']])distribution.append(new Option(t,v));if(!reset&&op.distribution)distribution.value=op.distribution;}
  for(let i=0;i<2;i++)for(const k of ['axis','quantity','distance','symmetric'])inputs[k+i].closest('label').hidden=!rect;
  for(const b of form.querySelectorAll('[data-pattern-rect]'))b.hidden=!rect;
  for(const k of ['circular_axis','quantity','angle'])inputs[k].closest('label').hidden=rect||(k==='angle'&&distribution.value==='full');
  circularPick.hidden=rect;pending=null;
 }
 mode.onchange=()=>{visibility(true);refresh();};distribution.onchange=()=>{visibility();refresh();};visibility();
 function picked(e) {
  if(pending===null||document.querySelector('#cad-command-dock')?.hidden)return;
  const pts=e.detail?.points||[],a=pts[0],b=pts.at(-1);
  if(!a||!b)return;
  const delta=b.map((v,i)=>v-a[i]),length=Math.hypot(...delta),unit=delta.map(v=>v/length);
  if(length<1e-6||pts.some(p=>{const d=p.map((v,i)=>v-a[i]),t=d.reduce((s,v,i)=>s+v*unit[i],0);return Math.hypot(...d.map((v,i)=>v-t*unit[i]))>1e-5;})){status.textContent='Choose a straight edge; curved edges cannot define this axis.';return;}
  if(pending==='circular'){circular={origin:a,direction:unit};circularSelect.value='edge';}
  else {axes[pending].direction=unit;inputs['axis'+pending].value='edge';}
  pending=null;ctx.selectFaces();status.textContent='Straight edge selected.';refresh();
 }
 document.addEventListener('cad-edge-selected',picked);
 function cancelPick(){if(pending!==null)ctx.selectFaces();pending=null;}
 document.addEventListener('face-extrude-close',cancelPick);
 function serialize(){if(mode.value==='rectangular')return {pattern_type:mode.value,distribution:distribution.value,axes:axes.map((a,i)=>({...a,quantity:Number(inputs['quantity'+i].value),distance:Number(inputs['distance'+i].value),symmetric:inputs['symmetric'+i].value==='symmetric'}))};return {pattern_type:mode.value,distribution:distribution.value,pattern_axis:circular,quantity:Number(inputs.quantity.value),angle:Number(inputs.angle.value)};}
 function refresh(){document.dispatchEvent(new CustomEvent('studio-pattern-preview',{detail:{...serialize(),target:inputs.target.value}}));}
 form.addEventListener('input',refresh);form.addEventListener('change',refresh);refresh();
 return {
  serialize,
  dispose(){cancelPick();document.removeEventListener('face-extrude-close',cancelPick);document.removeEventListener('cad-edge-selected',picked);form.removeEventListener('input',refresh);form.removeEventListener('change',refresh);document.dispatchEvent(new Event('studio-pattern-close'));}
 };
}

export function installPatternPreview({scene,getModel}) {
 const group=new THREE.Group();group.name='Pattern preview';scene.add(group);
 function clear(){for(const child of [...group.children]){child.material.dispose();group.remove(child);}}
 function close(){clear();document.dispatchEvent(new Event('studio-distance-close'));}
 document.addEventListener('studio-pattern-distance',e=>{const d=e.detail,bounds=new THREE.Box3();getModel().updateMatrixWorld(true);getModel().traverse(mesh=>{if(mesh.isMesh&&mesh.userData.body===d.target)bounds.expandByObject(mesh);});if(bounds.isEmpty())return;document.dispatchEvent(new CustomEvent('studio-distance-start',{detail:{selection:{point:bounds.getCenter(new THREE.Vector3()).toArray(),normal:d.direction},distance:d.distance,handleLabel:'Drag pattern axis '+d.index+' distance',inputLabel:'Pattern axis '+d.index+' distance on model'}}));});
 function distances(n,d,kind,symmetric=false){if(!Number.isInteger(n)||n<1||n>100||!Number.isFinite(d))throw Error('Invalid pattern');if(n===1||d===0)return [0];const positive=symmetric?Math.ceil((n-1)/2):n-1,step=kind==='extent'?d/positive:d;return [0,...Array.from({length:positive},(_,i)=>(i+1)*step),...Array.from({length:n-1-positive},(_,i)=>-(i+1)*step)];}
 function preview(e){clear();try{const p=e.detail,matrices=[];
  if(p.pattern_type==='rectangular'){
   const directions=p.axes.map(a=>new THREE.Vector3(...a.direction).normalize());if(Math.abs(directions[0].dot(directions[1]))>1e-6)return;
   const offsets=p.axes.map(a=>distances(a.quantity,a.distance,p.distribution,a.symmetric));if(offsets[0].length*offsets[1].length>100)return;
   for(const x of offsets[0])for(const y of offsets[1])if(x||y){const v=directions[0].clone().multiplyScalar(x).addScaledVector(directions[1],y);matrices.push(new THREE.Matrix4().makeTranslation(...v.toArray()));}
  }else{
   const n=p.quantity;if(!Number.isInteger(n)||n<1||n>100)return;
   const angles=p.distribution==='full'?Array.from({length:n-1},(_,i)=>(i+1)*360/n):distances(n,p.distribution==='symmetric'?p.angle/2:p.angle,'extent',p.distribution==='symmetric').slice(1);
   const origin=new THREE.Vector3(...p.pattern_axis.origin),axis=new THREE.Vector3(...p.pattern_axis.direction).normalize();
   for(const angle of angles){const t=new THREE.Matrix4().makeTranslation(...origin.toArray());t.multiply(new THREE.Matrix4().makeRotationAxis(axis,angle*Math.PI/180));t.multiply(new THREE.Matrix4().makeTranslation(...origin.clone().negate().toArray()));matrices.push(t);}
  }
  getModel().updateMatrixWorld(true);getModel().traverse(mesh=>{if(!mesh.isMesh||mesh.userData.body!==p.target)return;for(const matrix of matrices){const copy=new THREE.Mesh(mesh.geometry,new THREE.MeshBasicMaterial({color:0x8a8f95,transparent:true,opacity:.48,depthWrite:false,side:THREE.DoubleSide}));copy.matrixAutoUpdate=false;copy.matrix.copy(matrix).multiply(mesh.matrixWorld);group.add(copy);}});
 }catch{clear();}}
 document.addEventListener('studio-pattern-preview',preview);
 for(const event of ['studio-pattern-close','studio-manual-close','studio-construction-close','face-extrude-close','cad-command'])document.addEventListener(event,close);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});return {clear:close};
}
