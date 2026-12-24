import {evaluateDimension,dimensionText} from '/dimension-expression.js';
import {freeMoveGizmo} from '/free-move-gizmo.js';
import {movementStep} from '/movement-increments.js';
import * as THREE from 'three';
export function movePreview({form,inputs,field,op,el,ctx,getView,previewOperation,onReadinessChange,onModeChange}){
 let version=0,ready=-1,revision=null,timer=null,running=false,closed=false,fingerprint=null,angleKey=null,translateKey=null,pendingPick=null,pickDown=null,pickSelectionMode=null,fromSelected=Array.isArray(op.from_point),toSelected=Array.isArray(op.to_point),selectedAxis=op.axis_direction?{origin:op.axis_origin,direction:op.axis_direction}:null;
 // Keep the saved solid exactly, then edit it incrementally in its current frame.
 const localCoordinates=true;
 let transformRecipe=op.transform_recipe?structuredClone(op.transform_recipe):null;
 let localTransform=op.transform?new THREE.Matrix4().set(...op.transform.flat()):new THREE.Matrix4();
 if(op.id&&(op.move_type||'free')==='free'&&!op.transform){
  const bb=getView()?.bodies?.find(b=>b.id===inputs.target.value)?.bounds;
  const pivot=new THREE.Vector3(...(op.pivot||(bb?[0,1,2].map(i=>(bb[i]+bb[i+3])/2):[0,0,0])));
  localTransform.makeRotationFromEuler(new THREE.Euler(...[0,1,2].map(i=>THREE.MathUtils.degToRad(Number(inputs['rotation'+i].value))),'ZYX'));
  localTransform.setPosition(pivot.clone().add(new THREE.Vector3(...[0,1,2].map(i=>Number(inputs['translation'+i].value)))).sub(pivot.clone().applyMatrix4(localTransform)));
 }
 if(transformRecipe){localTransform.set(...transformRecipe.base.flat());for(const step of transformRecipe.steps){const a=new THREE.Vector3(...step.axis),p=new THREE.Vector3(...step.pivot),amount=evaluateDimension(step.amount);if(step.local){a.transformDirection(localTransform);p.applyMatrix4(localTransform);}let change;if(step.kind==='rotate')change=new THREE.Matrix4().makeTranslation(...p.toArray()).multiply(new THREE.Matrix4().makeRotationAxis(a,THREE.MathUtils.degToRad(amount))).multiply(new THREE.Matrix4().makeTranslation(...p.negate().toArray()));else{a.multiplyScalar(amount);if(step.second)a.addScaledVector(new THREE.Vector3(...step.second).transformDirection(step.local?localTransform:new THREE.Matrix4()),evaluateDimension(step.amount2));change=new THREE.Matrix4().makeTranslation(...a.toArray());}localTransform.premultiply(change);}}
 // Native saved Free Move reopens at transformed origin, discarding the transient pick frame.
 if(op.id&&(op.move_type||'free')==='free'){inputs.pivot_mode.value='custom';[0,1,2].forEach(i=>inputs['pivot'+i].value=0);}
 let freeOverride=null,pivotEditing=false,pivotNumeric=null,gizmo=null,pivotAxes=!op.id&&op.pivot_axes?new THREE.Matrix4().set(...op.pivot_axes.flat()):new THREE.Matrix4();
 const numericKeys=['translation0','translation1','translation2','rotation0','rotation1','rotation2'];
 if(op.id&&localCoordinates&&(op.move_type||'free')==='free')numericKeys.forEach(k=>inputs[k].value=0);
 let numericValues=numericKeys.map(k=>Number(inputs[k].value)),numericEdit=null,numericStarted=false;
 function setFaceFrame(face){
  const record=getView()?.faces?.find(f=>f.id===face?.face&&f.body===face?.body),frame=record?.surface_frame;
  if(!localCoordinates||!frame)return false;
  // Face orientation reverses v and the normal together, preserving a proper frame.
  const orientation=frame.reversed?-1:1;pivotAxes.makeBasis(new THREE.Vector3(...frame.u),new THREE.Vector3(...frame.v).multiplyScalar(orientation),new THREE.Vector3(...frame.normal).multiplyScalar(orientation));
  inputs.pivot_mode.value='custom';frame.origin.forEach((v,i)=>inputs['pivot'+i].value=v);return true;
 }
 if(!op.id&&!op.continuation)setFaceFrame(ctx.getSelectedFace());
 const freeValues=()=>JSON.stringify(['target','translation0','translation1','translation2','rotation0','rotation1','rotation2','pivot_mode','pivot0','pivot1','pivot2'].map(k=>inputs[k].value));
 const savedRotationValues=op.transform?[0,1,2].map(i=>inputs['rotation'+i].value):null;
 const status=el('p','');status.setAttribute('role','status');form.append(status);
 const mode=field('move_type','Move Type',op.move_type||'free','select',[['free','Free Move'],['translate','Translate'],['rotate','Rotate'],['point_to_point','Point to Point'],['point_to_position','Point to Position']]);
 form.prepend(mode.closest('label'));
 for(const [prefix,label,defaults] of [['axis_origin','Axis origin',[0,0,0]],['axis_direction','Axis direction',[0,0,1]],['from_point','Origin point',[0,0,0]],['to_point','Target point',[0,0,0]]])['X','Y','Z'].forEach((axis,i)=>field(prefix+i,label+' '+axis+(prefix==='axis_direction'?'':' · mm'),op[prefix]?.[i]??defaults[i]));
 field('angle','Angle · °',op.angle??0);
 const axisChoice=field('move_axis_choice','Axis',op.axis_direction?'selected':'','select',[['','Select axis'],['X','X axis'],['Y','Y axis'],['Z','Z axis'],['selected','Selected model edge']]);
 axisChoice.querySelector('option[value=selected]').disabled=!selectedAxis;
 function restorePickMode(){if(pickSelectionMode!==null){ctx.setSelectionMode(pickSelectionMode);pickSelectionMode=null;}}
 function pickButton(label,kind){const b=el('button',label);b.type='button';b.addEventListener('click',()=>{if(pickSelectionMode===null)pickSelectionMode=ctx.getSelectionMode();pendingPick=kind;angleKey=null;document.dispatchEvent(new Event('studio-angle-close'));version++;fingerprint=null;clearTimeout(timer);notify();document.dispatchEvent(new Event('studio-combine-close'));if(kind==='axis')ctx.selectEdges();status.textContent=kind==='axis'?'Select a straight model edge.':'Select a visible model vertex.';});form.append(b);return b;}
 const pivotButton=el('button','Set Pivot');pivotButton.type='button';pivotButton.addEventListener('click',()=>{pivotEditing=!pivotEditing;pivotNumeric=null;numericEdit=null;numericValues.fill(0);numericKeys.forEach(k=>inputs[k].value=0);pivotButton.textContent=pivotEditing?'Done':'Set Pivot';fingerprint=null;schedule();onReadinessChange();});form.append(pivotButton);
 const axisButton=pickButton('Select axis edge','axis'),originButton=pickButton('Select origin point','from_point'),targetButton=pickButton('Select target point','to_point');
 function fillVector(prefix,values){values.forEach((v,i)=>{inputs[prefix+i].value=v;});}
 axisChoice.addEventListener('change',()=>{if(['X','Y','Z'].includes(axisChoice.value)){fillVector('axis_origin',[0,0,0]);fillVector('axis_direction',['X','Y','Z'].map(a=>a===axisChoice.value?1:0));pendingPick=null;}else if(axisChoice.value==='selected'&&selectedAxis){fillVector('axis_origin',selectedAxis.origin);fillVector('axis_direction',selectedAxis.direction);}visibility();});
 function pickedEdge(e){if(closed||pendingPick!=='axis')return;const points=e.detail?.points||[],a=points[0],b=points.at(-1);if(!a||!b)return;const d=b.map((v,i)=>v-a[i]),length=Math.hypot(...d),unit=d.map(v=>v/length);if(length<1e-6||points.some(p=>{const delta=p.map((v,i)=>v-a[i]),dot=delta.reduce((sum,v,i)=>sum+v*unit[i],0);return Math.hypot(...delta.map((v,i)=>v-dot*unit[i]))>1e-5;})){status.textContent='Select a straight model edge.';return;}fillVector('axis_origin',a);fillVector('axis_direction',unit);selectedAxis={origin:a,direction:unit};axisChoice.querySelector('option[value=selected]').disabled=false;axisChoice.value='selected';pendingPick=null;restorePickMode();visibility();schedule();}
 function pointDown(e){if(!closed&&(pivotEditing||['from_point','to_point'].includes(pendingPick))&&e.button===0){e.preventDefault();e.stopImmediatePropagation();pickDown=[e.clientX,e.clientY];}}
 function pointUp(e){if(closed||(!pivotEditing&&!['from_point','to_point'].includes(pendingPick))||e.button!==0)return;e.preventDefault();e.stopImmediatePropagation();if(!pickDown||Math.hypot(e.clientX-pickDown[0],e.clientY-pickDown[1])>5){pickDown=null;return;}pickDown=null;if(pivotEditing){const picked=pickMovePivot({event:e,rect:ctx.renderer.domElement.getBoundingClientRect(),camera:ctx.getCamera(),view:getView(),target:inputs.target.value,transform:localTransform});if(picked)selectPivot(picked);else status.textContent='Select a planar face or its corner.';return;}const point=ctx.pickVertex(e,ctx.renderer.domElement.getBoundingClientRect());if(!point){status.textContent='Select a visible model vertex.';return;}if(pendingPick==='from_point'&&((point.body&&point.body!==inputs.target.value)||(point.bodies?.length&&!point.bodies.includes(inputs.target.value)))){status.textContent='Select an origin point on the body being moved.';return;}fillVector(pendingPick,point.point);if(pendingPick==='from_point'){fromSelected=true;if(mode.value==='point_to_position')fillVector('to_point',point.point);}else toSelected=true;pendingPick=null;visibility();schedule();}
 document.addEventListener('cad-edge-selected',pickedEdge);ctx.renderer.domElement.addEventListener('pointerdown',pointDown,true);ctx.renderer.domElement.addEventListener('pointerup',pointUp,true);

 function visibility(){
  const active=mode.value;pivotButton.hidden=active!=='free';if(active!=='free'){pivotEditing=false;pivotNumeric=null;pivotButton.textContent='Set Pivot';}pendingPick=null;restorePickMode();axisChoice.closest('label').hidden=axisButton.hidden=active!=='rotate';originButton.hidden=!active.startsWith('point_');targetButton.hidden=active!=='point_to_point';originButton.textContent=fromSelected?'Origin point: 1 selected':'Select origin point';targetButton.textContent=toSelected?'Target point: 1 selected':'Select target point';
  for(const [prefix,visible] of [['translation',['free','translate'].includes(active)],['rotation',active==='free'],['pivot',active==='free'],['axis_origin',false],['axis_direction',false],['from_point',false],['to_point',active==='point_to_position'&&fromSelected]])for(let i=0;i<3;i++)inputs[prefix+i].closest('label').hidden=!visible||(prefix==='pivot'&&inputs.pivot_mode.value!=='custom');
  inputs.pivot_mode.closest('label').hidden=active!=='free';inputs.angle.closest('label').hidden=active!=='rotate'||!axisChoice.value;
  for(const button of form.querySelectorAll('button'))if(button.textContent==='Select pivot on model')button.hidden=active!=='free';
 }
 inputs.target.addEventListener('change',()=>{fromSelected=false;if(localCoordinates)selectFace(null);visibility();});let activeMode=mode.value;mode.addEventListener('change',async()=>{const next=mode.value;if(next===activeMode)return;if(op.id||!onModeChange){if(op.id){localTransform.identity();numericKeys.forEach(k=>inputs[k].value=0);numericValues.fill(0);numericEdit=null;numericStarted=false;freeOverride=null;inputs.angle.value=0;fromSelected=false;toSelected=false;}activeMode=next;visibility();schedule();return;}mode.value=activeMode;try{await onModeChange(next);}catch(error){ctx.notice(error.message,true);}});inputs.pivot_mode.addEventListener('change',visibility);visibility();
 function translationHandles(){
  const body=getView()?.bodies?.find(b=>b.id===inputs.target.value),bb=body?.bounds;
  if(closed||pendingPick||mode.value!=='translate'||!bb){if(translateKey!==null){translateKey=null;document.dispatchEvent(new Event('studio-move-handles-close'));}return;}
  const key=JSON.stringify([inputs.target.value,bb]);if(key===translateKey)return;translateKey=key;
  const center=[0,1,2].map(i=>(bb[i]+bb[i+3])/2);
  for(const [i,axis] of ['X','Y','Z'].entries())document.dispatchEvent(new CustomEvent('studio-move-distance-'+axis,{detail:{selection:{point:center,normal:[0,1,2].map(j=>j===i?1:0)},getOrigin:()=>center.map((v,j)=>v+(i===j?0:Number(inputs['translation'+j].value)||0)),distance:inputs['translation'+i],handleLabel:'Drag move '+axis,inputLabel:'Move '+axis+' on model',deferInput:true,exclusiveGroup:'move-translate',reverseWithDistance:false,preciseDrag:true,getDragSnap:({scale})=>movementStep('linear',scale),handlePixels:48,onConfirm:()=>{const ok=[...document.querySelectorAll('#cad-command-dock button')].find(b=>b.textContent==='OK');if(ok&&!ok.disabled)ok.click();}}}));
 }
 function rotationHandle(){
  const body=getView()?.bodies?.find(b=>b.id===inputs.target.value),bb=body?.bounds;
  if(closed||pendingPick||mode.value!=='rotate'||!axisChoice.value||!bb){if(angleKey!==null){angleKey=null;document.dispatchEvent(new Event('studio-angle-close'));}return;}
  const origin=[0,1,2].map(i=>Number(inputs['axis_origin'+i].value)),direction=[0,1,2].map(i=>Number(inputs['axis_direction'+i].value)),key=JSON.stringify([origin,direction,bb]);if(key===angleKey)return;
  const axis=new THREE.Vector3(...direction).normalize(),base=new THREE.Vector3(...origin),center=new THREE.Vector3(...[0,1,2].map(i=>(bb[i]+bb[i+3])/2));base.addScaledVector(axis,center.clone().sub(base).dot(axis));let radial=center.sub(base);if(radial.lengthSq()<1e-10){radial=new THREE.Vector3(Math.abs(axis.x)<.8?1:0,Math.abs(axis.x)<.8?0:1,0);radial.addScaledVector(axis,-radial.dot(axis));}
  angleKey=key;document.dispatchEvent(new CustomEvent('studio-angle-start',{detail:{origin:base.toArray(),axis:axis.toArray(),radial:radial.normalize().toArray(),input:inputs.angle,pixelRadius:100,ringHandle:true,deferInput:true,wrapDrag:true,getDragSnap:()=>movementStep('rotation'),min:-36000,max:36000,handleLabel:'Drag rotation angle',inputLabel:'Rotation angle on model'}}));
 }
 function parameters(allowZero=false){
  const scalar=input=>{if(input.value.trim()==='')throw Error('Enter a value for each active coordinate.');const n=Number(input.value);if(!Number.isFinite(n))throw Error('Enter finite distances and angles.');return n;};
  const vector=prefix=>[0,1,2].map(i=>scalar(inputs[prefix+i]));
  const result={target:inputs.target.value,move_type:mode.value,copy:inputs.copy.value==='true'};let changed=false;
  if(['free','translate'].includes(mode.value)){result.translation=vector('translation');changed=result.translation.some(v=>Math.abs(v)>1e-9);}
  if(mode.value==='free'){
   result.rotation=vector('rotation');changed||=result.rotation.some(v=>Math.abs(v)>1e-9);if(inputs.pivot_mode.value==='custom')result.pivot=vector('pivot');
   const bb=getView()?.bodies?.find(b=>b.id===result.target)?.bounds;if(!bb)throw Error('Wait for the selected body.');
   const pivot=new THREE.Vector3(...(result.pivot||[0,1,2].map(i=>(bb[i]+bb[i+3])/2))),angles=result.rotation.map(THREE.MathUtils.degToRad),matrix=freeOverride?.rotationValues.every((v,i)=>v===inputs['rotation'+i].value)?new THREE.Matrix4().extractRotation(new THREE.Matrix4().set(...freeOverride.matrix.flat())):savedRotationValues&&savedRotationValues.every((v,i)=>v===inputs['rotation'+i].value)?new THREE.Matrix4().extractRotation(new THREE.Matrix4().set(...op.transform.flat())):new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(...angles,'ZYX'));
   matrix.setPosition(pivot.clone().add(new THREE.Vector3(...result.translation)).sub(pivot.clone().applyMatrix4(matrix)));
   result.transform=[0,1,2,3].map(i=>[0,1,2,3].map(j=>matrix.elements[j*4+i]));
   if(freeOverride&&freeOverride.values===freeValues())result.transform=freeOverride.matrix;
   if(localCoordinates){result.transform=rows(localTransform);result.free_coordinates='local';if(transformRecipe)result.transform_recipe=structuredClone(transformRecipe);}
   result.pivot_axes=[0,1,2,3].map(i=>[0,1,2,3].map(j=>pivotAxes.elements[j*4+i]));
   changed=result.transform.flat().some((v,i)=>Math.abs(v-(i%5===0?1:0))>1e-9);
  }
  if(mode.value==='rotate'){if(!axisChoice.value)throw Error('Select a rotation axis.');result.axis_origin=vector('axis_origin');result.axis_direction=vector('axis_direction');result.angle=scalar(inputs.angle);if(Math.hypot(...result.axis_direction)<1e-12)throw Error('Select a nonzero rotation axis.');changed=Math.abs(result.angle)>1e-9;}
  if(mode.value.startsWith('point_')){if(!fromSelected)throw Error('Select an origin point on the body.');if(mode.value==='point_to_point'&&!toSelected)throw Error('Select a target point.');result.from_point=vector('from_point');result.to_point=vector('to_point');changed=result.from_point.some((v,i)=>Math.abs(v-result.to_point[i])>1e-9);}
  if(!result.target)throw Error('Select a body to move.');if(!allowZero&&!result.copy&&!changed)throw Error('Enter a distance or angle to move the selected body.');return result;
 }
 function notify(){ready=-1;revision=null;onReadinessChange();}
 function schedule(){if(closed)return;translationHandles();rotationHandle();const values=JSON.stringify(Object.entries(inputs).filter(([key])=>key!=='name').map(([key,input])=>[key,input.value]));if(values===fingerprint)return;fingerprint=values;const request=++version;notify();clearTimeout(timer);document.dispatchEvent(new Event('studio-combine-close'));try{const operation=parameters();if(['free','translate'].includes(operation.move_type))document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:{target:operation.target,...(operation.transform?{rigidTransform:operation.transform}:{rigidTranslation:operation.translation}),preserveTarget:operation.copy,resultColor:0x5e8dc6}}));}catch(e){status.textContent=e.message;if(inputs.target.value)document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:{target:inputs.target.value}}));return;}status.textContent='Computing preview…';timer=setTimeout(()=>build(request),250);}
 async function build(request){if(closed||request!==version)return;if(running){timer=setTimeout(()=>build(version),100);return;}running=true;try{const operation=parameters(),result=await previewOperation(operation);if(closed||request!==version)return;document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:{...operation,view:result.view,preserveTarget:operation.copy,resultTargets:[operation.copy?result.operationId:operation.target],resultColor:0x5e8dc6}}));ready=request;revision=result.revision;status.textContent='Preview ready.';onReadinessChange();}catch(e){if(!closed&&request===version)status.textContent=e.message;}finally{running=false;}}
 function freeState(){if(closed||pendingPick||mode.value!=='free')return null;try{const operation=parameters(true),bb=getView()?.bodies.find(b=>b.id===operation.target)?.bounds;if(!bb)return null;const transform=new THREE.Matrix4().set(...operation.transform.flat()),basePivot=new THREE.Vector3(...(operation.pivot||[0,1,2].map(i=>(bb[i]+bb[i+3])/2)));return {recipe:transformRecipe,numericValues:[...numericValues],transform,basePivot,pivot:pivotNumeric?.pivot.clone()||basePivot.clone().applyMatrix4(transform),frame:pivotNumeric?.frame.clone()||new THREE.Matrix4().extractRotation(transform).multiply(pivotAxes),editing:pivotEditing};}catch{return null;}}
 function acceptTransform(matrix,basePivot,gesture){const state=freeState();if(!state)return;if(localCoordinates){numericEdit=null;numericStarted=true;localTransform.copy(matrix);transformRecipe=gesture?.recipe||null;if(gesture){const offset=gesture.kind==='rotate'?3:0;gesture.values.forEach((value,i)=>{const index=offset+(gesture.index+i)%3;numericValues[index]=gesture.initialValues[index]+value;inputs[numericKeys[index]].value=Number(numericValues[index].toFixed(8));});}fingerprint=null;schedule();return;}const pivot=basePivot||state.basePivot,rotation=new THREE.Matrix4().extractRotation(matrix),angles=new THREE.Euler().setFromRotationMatrix(rotation,'ZYX'),shift=new THREE.Vector3().setFromMatrixPosition(matrix).sub(pivot).add(pivot.clone().applyMatrix4(rotation));fillVector('translation',shift.toArray().map(v=>Number(v.toFixed(8))));fillVector('rotation',[angles.x,angles.y,angles.z].map(v=>Number(THREE.MathUtils.radToDeg(v).toFixed(8))));freeOverride={values:freeValues(),rotationValues:[0,1,2].map(i=>inputs['rotation'+i].value),matrix:[0,1,2,3].map(i=>[0,1,2,3].map(j=>matrix.elements[j*4+i]))};fingerprint=null;schedule();}
 gizmo=freeMoveGizmo({ctx,getState:freeState,onInvalid:message=>{version++;notify();clearTimeout(timer);status.textContent=message;},onTransform:(matrix,gesture)=>acceptTransform(matrix,null,gesture),onPivot:(pivot,frame)=>{const state=freeState();if(!state)return;pivotNumeric=null;const basePivot=pivot.clone().applyMatrix4(state.transform.clone().invert());inputs.pivot_mode.value='custom';fillVector('pivot',basePivot.toArray().map(v=>Number(v.toFixed(8))));pivotAxes=new THREE.Matrix4().extractRotation(state.transform).invert().multiply(frame);visibility();acceptTransform(state.transform,basePivot);}});
 function rows(matrix){return [0,1,2,3].map(i=>[0,1,2,3].map(j=>matrix.elements[j*4+i]));}
 function applyNumeric(input){
  const index=numericKeys.findIndex(k=>inputs[k]===input);if(!localCoordinates||mode.value!=='free'||index<0||input.value.trim()==='')return;
  const value=Number(input.value);if(!Number.isFinite(value))return;const state=freeState();if(!state)return;
  // Switching controls commits the previous edit. Replacing the active value
  // still uses its frozen baseline, so typing 2 then 20 does not apply 22.
  if(numericEdit?.index!==index){numericEdit={recipe:transformRecipe?structuredClone(transformRecipe):null,index,transform:localTransform.clone(),pivot:state.pivot.clone(),frame:state.frame.clone(),axis:new THREE.Vector3(...[0,1,2].map(i=>i===index%3?1:0)).transformDirection(state.frame),offset:0};numericStarted=true;}
  const session=numericEdit,delta=value-session.offset,axis=session.axis.clone();let change;
  if(index<3)change=new THREE.Matrix4().makeTranslation(...axis.multiplyScalar(delta).toArray());
  else change=new THREE.Matrix4().makeTranslation(...session.pivot.toArray()).multiply(new THREE.Matrix4().makeRotationAxis(axis,THREE.MathUtils.degToRad(delta))).multiply(new THREE.Matrix4().makeTranslation(...session.pivot.clone().negate().toArray()));
  // Native Set Pivot numeric fields preview the manipulator, never the solid.
  // Finishing Set Pivot discards this numeric preview (verified against its STEP result).
  if(pivotEditing)pivotNumeric={pivot:session.pivot.clone().applyMatrix4(change),frame:new THREE.Matrix4().extractRotation(change).multiply(session.frame)};
  else{localTransform.copy(change.multiply(session.transform));transformRecipe={base:session.recipe?.base||rows(session.transform),steps:[...(session.recipe?.steps||[]),{kind:index<3?'translate':'rotate',local:true,axis:session.axis.clone().transformDirection(session.transform.clone().invert()).toArray(),pivot:session.pivot.clone().applyMatrix4(session.transform.clone().invert()).toArray(),amount:`(${dimensionText(input)}) - ${session.offset}`}]};}
  numericValues[index]=value;
 }
 const changed=e=>{if(e.target===mode)return;if(e.target!==inputs.name){if(['pivot_mode','pivot0','pivot1','pivot2'].some(k=>inputs[k]===e.target)){pivotNumeric=null;numericEdit=null;numericStarted=true;}applyNumeric(e.target);schedule();}};form.addEventListener('input',changed);form.addEventListener('change',changed);
 function close(){if(closed)return;closed=true;gizmo?.dispose();gizmo=null;translateKey=null;document.dispatchEvent(new Event('studio-move-handles-close'));angleKey=null;document.dispatchEvent(new Event('studio-angle-close'));pendingPick=null;pickDown=null;restorePickMode();document.removeEventListener('cad-edge-selected',pickedEdge);ctx.renderer.domElement.removeEventListener('pointerdown',pointDown,true);ctx.renderer.domElement.removeEventListener('pointerup',pointUp,true);version++;clearTimeout(timer);notify();document.dispatchEvent(new Event('studio-combine-close'));}
 document.addEventListener('face-extrude-close',close);document.addEventListener('studio-manual-close',close);schedule();
 function beginTargetPick(){if(pickSelectionMode===null)pickSelectionMode=ctx.getSelectionMode();pendingPick='body';version++;fingerprint=null;clearTimeout(timer);notify();document.dispatchEvent(new Event('studio-combine-close'));status.textContent='Select a body in the model.';}
 function selectFace(face){pendingPick=null;restorePickMode();if(!localCoordinates){schedule();return;}numericEdit=null;pivotNumeric=null;numericStarted=false;localTransform.identity();numericValues.fill(0);numericKeys.forEach(k=>inputs[k].value=0);pivotAxes.identity();inputs.pivot_mode.value='center';setFaceFrame(face);visibility();fingerprint=null;schedule();}
 function selectPivot(face){if(!localCoordinates||!face?.point)return false;const state=freeState();if(!state)return false;const source=getView()?.faces?.find(f=>f.id===face.face&&f.body===face.body)?.surface_frame;
  let point=new THREE.Vector3(...face.point),worldFrame=face.pivotFrame;
  if(!worldFrame&&source){const sign=source.reversed?-1:1,placement=face.body===inputs.target.value?state.transform:new THREE.Matrix4();point=new THREE.Vector3(...source.origin).applyMatrix4(placement);worldFrame=new THREE.Matrix4().extractRotation(placement).multiply(new THREE.Matrix4().makeBasis(new THREE.Vector3(...source.u),new THREE.Vector3(...source.v).multiplyScalar(sign),new THREE.Vector3(...source.normal).multiplyScalar(sign)));}
  const base=point.applyMatrix4(state.transform.clone().invert());pivotNumeric=null;numericEdit=null;numericValues.fill(0);numericKeys.forEach(k=>inputs[k].value=0);inputs.pivot_mode.value='custom';fillVector('pivot',base.toArray());if(worldFrame)pivotAxes=new THREE.Matrix4().extractRotation(state.transform).invert().multiply(worldFrame);visibility();fingerprint=null;schedule();return true;}
 return {beginTargetPick,selectFace,selectPivot,get isUnchanged(){if(pendingPick||pivotEditing||inputs.copy.value==='true')return false;if(mode.value==='rotate'&&!axisChoice.value)return inputs.angle.value.trim()!==''&&Number(inputs.angle.value)===0;if(mode.value.startsWith('point_')&&!fromSelected)return true;try{const p=parameters(true);if(p.copy)return false;if(p.move_type==='free')return p.transform.flat().every((v,i)=>Math.abs(v-(i%5===0?1:0))<1e-9);if(p.move_type==='translate')return p.translation.every(v=>Math.abs(v)<1e-9);if(p.move_type==='rotate')return Math.abs(p.angle)<1e-9;return p.from_point.every((v,i)=>Math.abs(v-p.to_point[i])<1e-9);}catch{return false;}},get canCommit(){return !closed&&!pendingPick&&!pivotEditing&&ready===version&&revision===ctx.getState().current;},serialize(){if(!this.canCommit)throw Error('Wait for a valid move preview before accepting.');return parameters();},dispose(){close();form.removeEventListener('input',changed);form.removeEventListener('change',changed);document.removeEventListener('face-extrude-close',close);document.removeEventListener('studio-manual-close',close);}};
}


// Pick the displayed rigid preview, retaining the source face's exact plane frame.
function pickMovePivot({event,rect,camera,view,target,transform}){
 const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1),camera);
 let best=null;const identity=new THREE.Matrix4();
 for(const face of view.faces||[]){
  const matrix=face.body===target?transform:identity;
  const points=face.positions.map(p=>new THREE.Vector3(...p).applyMatrix4(matrix));
  for(const ids of face.triangles){const hit=ray.ray.intersectTriangle(points[ids[0]],points[ids[1]],points[ids[2]],false,new THREE.Vector3());if(!hit)continue;const distance=hit.distanceToSquared(ray.ray.origin);if(!best||distance<best.distance-1e-9)best={face,matrix,distance};}
 }
 if(!best?.face.surface_frame)return null;
 const {face,matrix}=best,frame=face.surface_frame,orientation=frame.reversed?-1:1;
 const basis=new THREE.Matrix4().makeBasis(new THREE.Vector3(...frame.u),new THREE.Vector3(...frame.v).multiplyScalar(orientation),new THREE.Vector3(...frame.normal).multiplyScalar(orientation));
 const worldFrame=new THREE.Matrix4().extractRotation(matrix).multiply(basis);
 let point=new THREE.Vector3(...frame.origin).applyMatrix4(matrix),distance=12,snapped=false;
 for(const corner of view.corners||[]){
  if(!face.positions.some(p=>Math.hypot(...p.map((v,i)=>v-corner.point[i]))<1e-6))continue;
  const world=new THREE.Vector3(...corner.point).applyMatrix4(matrix),screen=world.clone().project(camera);if(screen.z< -1||screen.z>1)continue;
  const d=Math.hypot(rect.left+(screen.x+1)*rect.width/2-event.clientX,rect.top+(1-screen.y)*rect.height/2-event.clientY);
  if(d<distance){distance=d;point=world;snapped=true;}
 }
 return {face:face.id,body:face.body,point:point.toArray(),pivotFrame:worldFrame,vertex:snapped};
}
