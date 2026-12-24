import * as THREE from 'three';
export function revolveFields({form,field,inputs,button,el,ctx,op,bodyChoices,getView}) {
 let profile=op.profile_face?{face:op.profile_face,body:op.profile_body}:ctx.getSelectedFace();
 if(!op.profile_face&&!profile?.normal)profile=null;
 let axis=op.revolve_axis||null,pending=profile?'axis':'profile';
 const summary=el('p',profile?'1 profile selected':'Select a planar face to revolve.');form.append(summary);
 form.append(button('Select profile',()=>{pending='profile';ctx.selectFaces();}));
 const select=field('axis_choice','Axis',axis?'selected':'','select',[['','Select axis'],['X','X axis'],['Y','Y axis'],['Z','Z axis'],['selected','Selected model edge']]);
 select.onchange=()=>{if(['X','Y','Z'].includes(select.value)){axis={origin:[0,0,0],direction:['X','Y','Z'].map(k=>k===select.value?1:0)};pending=null;}else if(!select.value)axis=null;};
 form.append(button('Select axis edge',()=>{pending='axis';ctx.selectEdges();}));
 field('project_axis','Project Axis',String(op.project_axis??true),'select',[['true','Yes'],['false','No']]);
 const extent=field('extent','Extent Type',op.extent||'partial','select',[['partial','Partial'],['full','Full']]);
 field('angle','Angle · °',op.angle??360);
 const direction=field('direction','Direction',op.direction||'one','select',[['one','One Side'],['two','Two Sides'],['symmetric','Symmetric']]);
 field('angle_two','Side 2 angle · °',op.angle_two??90);
 field('flipped','Flip direction',String(op.flipped??false),'select',[['false','No'],['true','Yes']]);
 field('mode','Operation',op.mode||'new','select',[['new','New Body'],['join','Join'],['cut','Cut'],['intersect','Intersect']]);
 field('target','Target body',op.target||profile?.body,'select',bodyChoices());
 function visible(){inputs.angle.closest('label').hidden=extent.value==='full';direction.closest('label').hidden=extent.value==='full';inputs.angle_two.closest('label').hidden=extent.value==='full'||direction.value!=='two';inputs.target.closest('label').hidden=inputs.mode.value==='new';}
 extent.onchange=direction.onchange=inputs.mode.onchange=visible;visible();ctx.selectFaces();
 const face=e=>{if(pending!=='profile'||!e.detail?.normal||document.querySelector('#cad-command-dock')?.hidden)return;profile=e.detail;summary.textContent='1 profile selected';inputs.target.value=profile.body;pending='axis';showAngle();};
 const edge=e=>{if(pending!=='axis'||document.querySelector('#cad-command-dock')?.hidden)return;const pts=e.detail?.points||[],a=pts[0],b=pts.at(-1);if(!a||!b)return;const v=b.map((x,i)=>x-a[i]),length=Math.hypot(...v),unit=v.map(x=>x/length);if(length<1e-6||pts.some(p=>{const d=p.map((x,i)=>x-a[i]),dot=d.reduce((s,x,i)=>s+x*unit[i],0);return Math.hypot(...d.map((x,i)=>x-dot*unit[i]))>1e-5;})){summary.textContent='Select a straight axis edge.';return;}axis={origin:a,direction:unit};select.value='selected';pending=null;ctx.selectFaces();summary.textContent='Profile and axis selected.';};
 function showAngle(input=inputs.angle){document.dispatchEvent(new Event('studio-angle-close'));if(!profile||!axis||extent.value==='full')return;const f=getView()?.faces?.find(f=>f.id===profile.face&&f.body===profile.body);if(!f?.normal)return;const normal=new THREE.Vector3(...f.normal),center=new THREE.Vector3(...f.descriptor.center),origin=new THREE.Vector3(...axis.origin),unit=new THREE.Vector3(...axis.direction).normalize();if(inputs.project_axis.value==='true'){origin.addScaledVector(normal,-origin.clone().sub(center).dot(normal));unit.addScaledVector(normal,-unit.dot(normal));if(unit.lengthSq()<1e-12)return;unit.normalize();}origin.addScaledVector(unit,center.clone().sub(origin).dot(unit));let radial=center.clone().sub(origin);if(radial.lengthSq()<1e-8)radial=new THREE.Vector3(...f.positions[0]).sub(origin);radial.addScaledVector(unit,-radial.dot(unit));const radius=Math.max(10,...f.positions.map(p=>{const v=new THREE.Vector3(...p).sub(origin);return v.addScaledVector(unit,-v.dot(unit)).length();}))*1.1;document.dispatchEvent(new CustomEvent('studio-angle-start',{detail:{origin:origin.toArray(),axis:unit.toArray(),radial:radial.toArray(),radius,input,factor:(inputs.flipped.value==='true'?-1:1)*(input===inputs.angle_two?-1:direction.value==='symmetric'?.5:1)}}));}
 const changed=()=>showAngle();form.addEventListener('change',changed);inputs.angle.addEventListener('focus',()=>showAngle());inputs.angle_two.addEventListener('focus',()=>showAngle(inputs.angle_two));
 document.addEventListener('cad-face-selected',face);document.addEventListener('cad-edge-selected',edge);
 const cancelPick=()=>{if(pending==='axis')ctx.selectFaces();pending=null;};document.addEventListener('face-extrude-close',cancelPick);
 showAngle();return {serialize(){if(!profile||!axis)throw Error('Select a profile and a revolve axis.');return {revolve_version:2,profile_face:profile.face,profile_body:profile.body,revolve_axis:axis,project_axis:inputs.project_axis.value==='true',extent:extent.value,angle:Number(inputs.angle.value),angle_two:Number(inputs.angle_two.value),direction:extent.value==='full'?'one':direction.value,flipped:inputs.flipped.value==='true'};},dispose(){cancelPick();form.removeEventListener('change',changed);document.dispatchEvent(new Event('studio-angle-close'));document.removeEventListener('face-extrude-close',cancelPick);document.removeEventListener('cad-face-selected',face);document.removeEventListener('cad-edge-selected',edge);}};
}
