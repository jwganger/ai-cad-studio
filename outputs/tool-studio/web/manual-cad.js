import {bindDimension,dimensionExpressions} from '/dimension-expression.js';
import {lengthUnit} from '/cad-shell.js';
import * as THREE from 'three';
import {movePreview} from '/move-preview.js';
import {edgeTreatmentFields} from '/edge-treatment-cad.js';
import {combineFields} from '/combine-cad.js';
import {revolveFields} from '/revolve-cad.js';
import {commandSession,browserRow,browserHistory,activeComponent,componentVisible} from '/command-session.js';
import {patternFields} from '/pattern-cad.js';
// Draw the sketch grid behind the transparent model canvas, in sketch coordinates.
function sketchGrid(ctx,frame,onSpacing,onZoom){
 const view=ctx.renderer.domElement;
 const canvas=document.createElement('canvas');
 canvas.className='studio-plane-grid';
 canvas.setAttribute('aria-hidden','true');
 view.before(canvas);
 view.classList.add('studio-grid-foreground');
 document.dispatchEvent(new CustomEvent('studio-plane-grid',{detail:true}));
 const origin=new THREE.Vector3(...frame.origin),x=new THREE.Vector3(...frame.x),y=new THREE.Vector3(...frame.y);
 const normal=new THREE.Vector3(...frame.normal);
 const plane=new THREE.Plane().setFromNormalAndCoplanarPoint(normal,origin);
 function draw(){
  const camera=ctx.getCamera(),w=view.clientWidth,h=view.clientHeight;
  onSpacing(0);
  if(!w||!h)return;
  const scale=Math.min(devicePixelRatio,2);
  canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
  const c=canvas.getContext('2d');c.scale(scale,scale);
  if(document.querySelector('[data-ground-grid]')?.checked===false)return;
  camera.updateMatrixWorld();
  const screen=(u,v)=>{const p=origin.clone().addScaledVector(x,u).addScaledVector(y,v).project(camera);return [(1+p.x)*w/2,(1-p.y)*h/2];};
  const corners=[];
  for(const a of [-1,1])for(const b of [-1,1]){
   const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2(a,b),camera);
   const hit=ray.ray.intersectPlane(plane,new THREE.Vector3());
   if(!hit)return;
   hit.sub(origin);corners.push([hit.dot(x),hit.dot(y)]);
  }
  const xs=corners.map(p=>p[0]),ys=corners.map(p=>p[1]);
  const left=Math.min(...xs),right=Math.max(...xs),bottom=Math.min(...ys),top=Math.max(...ys);
  const units=lengthUnit(ctx.getState().id)==='in'?25.4:1;
  const target=Math.max((right-left)/w,(top-bottom)/h)*72/units;
  if(!(target>0&&Number.isFinite(target)))return;
  const decade=10**Math.floor(Math.log10(target));
  const major=[1,2,5,10].reduce((a,b)=>Math.abs(Math.log(a*decade/target))<Math.abs(Math.log(b*decade/target))?a:b)*decade;
  const step=major*units/5;
  onSpacing(step);
  function stroke(a,b,color){c.strokeStyle=color;c.lineWidth=1;c.beginPath();c.moveTo(...a);c.lineTo(...b);c.stroke();}
  function number(value,p,dx,dy){
   c.save();c.translate(p[0]+dx,p[1]+dy);c.rotate(Math.PI/2);
   c.fillStyle='#797979';c.font='13px Segoe UI, sans-serif';c.fillText(String(Number(value.toPrecision(8))),0,0);c.restore();
  }
  const color=i=>i%5===0?'#d1d1d1':'#eaeaea';
  for(let i=Math.ceil(left/step);i<=Math.floor(right/step);i++)if(i)stroke(screen(i*step,bottom),screen(i*step,top),color(i));
  for(let i=Math.ceil(bottom/step);i<=Math.floor(top/step);i++)if(i)stroke(screen(left,i*step),screen(right,i*step),color(i));
  stroke(screen(left,0),screen(right,0),'#ed6f71');stroke(screen(0,bottom),screen(0,top),'#52cf65');
  for(let i=Math.ceil(left/(step*5));i<=Math.floor(right/(step*5));i++)if(i)number(i*major,screen(i*step*5,0),-2,5);
  for(let i=Math.ceil(bottom/(step*5));i<=Math.floor(top/(step*5));i++)if(i)number(i*major,screen(0,i*step*5),5,-4);
  const center=screen(0,0);c.beginPath();c.arc(...center,8,0,Math.PI*2);c.strokeStyle='#8889';c.lineWidth=3;c.stroke();
 }
 let controls=ctx.getControls();const observer=new ResizeObserver(draw);
 function rebindGrid(){controls.removeEventListener('change',draw);controls=ctx.getControls();controls.addEventListener('change',draw);draw();}
 document.addEventListener('studio-camera-controls-changed',rebindGrid);
 observer.observe(view);controls.addEventListener('change',draw);document.addEventListener('studio-units-changed',draw);
 function zoom(e){draw();onZoom(e.detail);}
 view.addEventListener('studio-sketch-zoom',zoom);
 const gridCheck=document.querySelector('[data-ground-grid]');gridCheck?.addEventListener('change',draw);draw();
 return ()=>{document.removeEventListener('studio-camera-controls-changed',rebindGrid);view.removeEventListener('studio-sketch-zoom',zoom);observer.disconnect();controls.removeEventListener('change',draw);document.removeEventListener('studio-units-changed',draw);gridCheck?.removeEventListener('change',draw);canvas.remove();view.classList.remove('studio-grid-foreground');document.dispatchEvent(new CustomEvent('studio-plane-grid',{detail:false}));};
}
export function installManualCAD(ctx){
 const {$,el,button,uid,act}=ctx;let draft=[],edit=null,key='',loadedView=null,activePlane=null,faceSelection=null,selectionTarget=null,mirrorPlane=null,patternEditor=null,revolveEditor=null,combineEditor=null,edgeEditor=null,moveEditor=null;
 const panel=el('section','');panel.className='card manual-cad';panel.id='manual-cad';panel.append(el('summary','Manual CAD · sketches, solids & history'));$('model-title').closest('.view-heading').before(panel);
 const help=el('p','Dimensioned sketches and solid operations. Preview changes, then Keep. Editing an earlier step rebuilds everything after it. Imported STEP starts a new history; Fusion timelines are not imported.');panel.append(help);
 const toolbar=el('div','');toolbar.className='manual-tools';panel.append(toolbar);
 const undo=button('Undo',async()=>{const sketch=document.querySelector('.studio-sketch-dialog');if(sketch){sketch.undoSketch?.();return;}if(!await browserHistory.travel('undo'))await act('manual_history',{direction:'undo'});}),redo=button('Redo',async()=>{const sketch=document.querySelector('.studio-sketch-dialog');if(sketch){sketch.redoSketch?.();return;}if(!await browserHistory.travel('redo'))await act('manual_history',{direction:'redo'});});const keep=button('Keep change',()=>act('decide',{decision:'keep'})),reject=button('Reject change',()=>act('decide',{decision:'reject'}));toolbar.append(undo,redo,keep,reject,button('Fit view',()=>$('fit').click()));
 const kind=el('select','');kind.setAttribute('aria-label','Manual operation');
 for(const [v,label] of [['extrude','Sketch & extrude'],['face_extrude','Extrude selected face'],['connect','Connect hollow ends'],['loft','Loft two profiles'],['revolve','Revolve profile'],['text','Raised / engraved text'],['move','Move / rotate body'],['mirror','Mirror body'],['pattern','Pattern body'],['combine','Combine / cut bodies'],['fillet','Fillet'],['chamfer','Chamfer']])kind.append(new Option(label,v));toolbar.append(kind);
 const form=el('div','');form.className='manual-fields';panel.append(form);const inputs={};
 function field(key,label,value,type='number',values=[]){const l=el('label',label),i=el(type==='select'?'select':type==='textarea'?'textarea':'input','');if(type==='select')for(const [v,t] of values)i.append(new Option(t,v));else if(type!=='textarea'){i.type=type;i.step='any';}if(type!=='select'||value!=null)i.value=value??'';i.setAttribute('aria-label',label);l.append(i);form.append(l);inputs[key]=i;if(type==='number'){bindDimension(i);const path=key.replace(/^(origin|translation|rotation|pivot)([012])$/,'$1.$2');if(editingExpressions[path])i.value=editingExpressions[path];}return i;}
 let editRequest=0,loadingHistory=false,editingExpressions={};
 async function beginEdit(op){
  if(op.type==='reducer'){await openParameters();return;}
  const request=++editRequest;edit=null;loadingHistory=true;combineEditor?.dispose();revolveEditor?.dispose();patternEditor?.dispose();document.dispatchEvent(new Event('face-extrude-close'));form.replaceChildren(el('p','Loading geometry before '+op.name+'…'));document.dispatchEvent(new CustomEvent('cad-command',{detail:'Edit '+op.name}));render();
  try{const result=await ctx.previewCommand(draft.slice(0,draft.findIndex(x=>x.id===op.id)));if(request!==editRequest)return;await ctx.showHistory(result.view,op.name);if(request!==editRequest)return;edit=op.id;editor(op);}
  catch(error){if(request===editRequest){ctx.notice(error.message,true);document.dispatchEvent(new Event('studio-manual-close'));}}
  finally{if(request===editRequest){loadingHistory=false;render();}}
 }
 document.addEventListener('studio-command-cancel',()=>{editRequest++;loadingHistory=false;edit=null;ctx.restoreHistory().catch(e=>ctx.notice(e.message,true));});
 const bodyChoices=()=> (loadedView?.bodies|| (ctx.getState()?.current?[{id:'import-1',name:'Imported body 1'}]:[])).map(b=>[b.id,b.name]);
 let commandComponent;
 function editor(op={}){commandMessage.hidden=true;editingExpressions=op.expressions||{};commandComponent=op.component_id||activeComponent();moveEditor?.dispose();moveEditor=null;edgeEditor?.dispose();edgeEditor=null;combineEditor?.dispose();combineEditor=null;revolveEditor?.dispose();revolveEditor=null;patternEditor?.dispose();patternEditor=null;selectionTarget=null;mirrorPlane=op.mirror_plane||null;document.dispatchEvent(new Event('face-extrude-close'));form.replaceChildren();for(const k of Object.keys(inputs))delete inputs[k];kind.value=op.type||kind.value;document.dispatchEvent(new CustomEvent('cad-command',{detail:kind.options[kind.selectedIndex].text}));const t=kind.value;field('name','Feature name',op.name||'','text');
 if(t==='connect'){
  inputs.name.value=op.name||'Connect';inputs.name.closest('label').hidden=true;
  ctx.selectFaces();clearSketchDrawing();
  field('target','First body',op.target||'','text').readOnly=true;
  field('first_face','First end',op.first_face||'','text').readOnly=true;
  field('other','Second body',op.other||'','text').readOnly=true;
  field('second_face','Second end',op.second_face||'','text').readOnly=true;
  form.append(el('p','Click the flat ring on the first open end, then the facing ring on the other body. Connect builds a hollow taper matching both walls.'));
  form.append(button('Select first end',()=>selectionTarget='connect_first'),button('Select second end',()=>selectionTarget='connect_second'),button('Connect',()=>{if(!inputs.first_face.value||!inputs.second_face.value)throw Error('Select both end faces first');return session.start();}));
  for(const key of ['target','other','first_face','second_face'])inputs[key].closest('label').hidden=true;
  const ends=el('p',op.first_face&&op.second_face?'Both ends selected.':'No ends selected.');ends.dataset.connectEnds='';form.append(ends);
  selectionTarget=op.first_face?'connect_second':'connect_first';
 }else if(t==='face_extrude'){ctx.selectFaces();
 faceSelection=op.face?{face:op.face,body:op.target,point:op.point,normal:op.normal}:ctx.getSelectedFace();
 if(!faceSelection?.normal){form.append(el('p','Select a flat face, then click Extrude.'));return;}
 field('target','Target body',faceSelection.body,'select',bodyChoices());
 const distance=field('distance','Distance · mm',op.distance??0);
 field('mode','Operation',op.mode||'auto','select',[['auto','Automatic · outward Join / inward Cut'],['join','Join'],['cut','Cut'],['new','New body']]);
 form.append(el('p','Drag the arrow or enter a distance. Preview checks the solid; Keep change saves it.'));
 document.dispatchEvent(new CustomEvent('face-extrude-start',{detail:{selection:faceSelection,face:loadedView?.faces?.find(f=>f.id===faceSelection.face&&f.body===faceSelection.body),distance}}));
 }else if(t==='fillet'||t==='chamfer'){inputs.name.value=op.name||(t==='fillet'?'Fillet':'Chamfer');inputs.name.closest('label').hidden=true;clearSketchDrawing();edgeEditor=edgeTreatmentFields({form,field,el,button,ctx,op,type:t,onConfirm:()=>session.start(),getView:()=>loadedView,onReadinessChange:()=>queueMicrotask(render),previewOperation:operation=>{const next=structuredClone(draft),candidate={...operation,id:edit||'live-edge',name:inputs.name.value||t,type:t};if(edit)next.splice(next.findIndex(o=>o.id===edit),next.length,candidate);else next.push(candidate);return ctx.previewCommand(next);}});
 }else if(t==='combine'){combineEditor=combineFields({form,field,el,button,ctx,op,bodyChoices,previewOperation:operation=>{const next=structuredClone(draft),candidate={...operation,id:edit||'live-combine',name:inputs.name.value||'Combine',type:'combine'};if(edit)next.splice(next.findIndex(o=>o.id===edit),next.length,candidate);else next.push(candidate);return ctx.previewCommand(next);}});
 }else if(t==='revolve'&&(!op.id||op.revolve_version===2)){revolveEditor=revolveFields({form,field,inputs,button,el,ctx,op,bodyChoices,getView:()=>loadedView});
 }else if(['extrude','loft','revolve','text'].includes(t)){
 if(t==='text'){
 field('text_layout','Text layout',op.text_layout??(op.id?1:2),'select',[[2,'Text frame'],[1,'Legacy baseline (existing features)']]);
 field('text','Text',op.text??'Label','textarea').maxLength=400;
 field('font','Font',op.font||'Arial','select',[['Arial','Arial'],['Times New Roman','Times New Roman'],['Courier New','Courier New']]);
 field('font_size','Text height · mm',op.font_size??8);
 for(const [key,label] of [['bold','Bold'],['italic','Italic'],['flip_horizontal','Flip horizontally'],['flip_vertical','Flip vertically']])field(key,label,String(op[key]??false),'select',[['false','No'],['true','Yes']]);
 field('character_spacing','Character spacing · %',op.character_spacing??0);
 field('align','Horizontal alignment',op.align||'left','select',[['left','Left'],['center','Center'],['right','Right']]);
 field('vertical_align','Vertical alignment',op.vertical_align||'top','select',[['top','Top'],['middle','Middle'],['bottom','Bottom']]);
 for(const [key,label,value] of [['frame_x','Frame X · mm',0],['frame_y','Frame Y · mm',0],['frame_width','Frame width · mm',60],['frame_height','Frame height · mm',20]])field(key,label,op[key]??value);
 }
 field('profile','Profile',op.profile||'rectangle','select',[['rectangle','Rectangle'],['rounded_rectangle','Rounded rectangle'],['slot','Rounded slot'],['circle','Circle'],...(t==='extrude'?[['annulus','Ring'],...(op.contours?[['region','Selected sketch area']]:[])]:[]),['hexagon','Hexagon · corner diameter'],['polygon','Closed polygon']]);field('plane','Sketch plane',op.plane||'XY','select',[['XY','XY · top'],['XZ','XZ · front'],['YZ','YZ · side']]);
 if(op.contours)inputs.profile.dataset.contours=JSON.stringify(op.contours);
 if(op.hole_offset)inputs.profile.dataset.holeOffset=JSON.stringify(op.hole_offset);
 if(t==='extrude')field('inner_diameter','Inner diameter · mm',op.inner_diameter??10);
 field('width','Width / diameter · mm',op.width??20);field('height','Rectangle height · mm',op.height??20);field('corner_radius','Rounded rectangle radius · mm',op.corner_radius??2);field('length',t==='loft'?'Profile separation · mm':'Extrusion depth · mm',op.length??(t==='text'?1:10));
 if(t==='loft'){field('end_width','End width / diameter · mm',op.end_width??10);field('end_height','End height · mm',op.end_height??10);}
 if(t==='revolve')field('angle','Revolve about sketch Y axis · °',op.angle??360);
 if(t==='extrude'){
  const extent=field('extent','Extent',op.extent||'distance','select',[['distance','Distance'],['to_face','To Face']]);
  for(const key of ['to_face','to_body']){const input=field(key,key,op[key]||'','hidden');input.parentElement.hidden=true;}
  const endpoint=field('to_point','End face point',op.to_point?JSON.stringify(op.to_point):'','hidden');endpoint.parentElement.hidden=true;
  const pick=button('Select end face',()=>{selectionTarget='extrude_end';ctx.selectFaces();ctx.notice('Click the face where the extrusion should end. Curved faces are supported.');});pick.dataset.extrudeEnd='true';form.append(pick);
  const changeExtent=()=>{const toFace=extent.value==='to_face';inputs.length.closest('label').hidden=toFace;pick.hidden=!toFace;if(inputs.reverse)inputs.reverse.closest('label').hidden=toFace;if(toFace){selectionTarget='extrude_end';ctx.selectFaces();ctx.notice('Click the end face on the component.');}else selectionTarget=null;render();};extent.addEventListener('change',changeExtent);queueMicrotask(changeExtent);
 }
 field('reverse','Extrusion direction',String(op.reverse??false),'select',[['false','Along sketch normal'],['true','Into sketch face']]);
 field('mode','Result',op.mode||'new','select',[['new','New body'],['join','Join target'],['cut','Cut target'],['intersect','Intersect target']]);field('target','Target body',op.target,'select',bodyChoices());inputs.target.dataset.explicitTarget=op.target?'true':'';inputs.target.addEventListener('change',()=>inputs.target.dataset.explicitTarget='true');
 ['X','Y','Z'].forEach((a,i)=>field('origin'+i,'Position '+a+' · mm',op.origin?.[i]??activePlane?.origin[i]??0));['X','Y','Z'].forEach((a,i)=>field('rotation'+i,'Angle '+a+' · °',op.rotation?.[i]??activePlane?.rotation[i]??0));
 form.append(button('Sketch on selected face',()=>{const face=ctx.getFace();inputs.plane.value='XY';for(let i=0;i<3;i++){inputs['origin'+i].value=face.point[i].toFixed(4);inputs['rotation'+i].value=face.rotation[i].toFixed(4);}if(face.body)inputs.target.value=face.body;}));
 const points=field('points','Polygon vertices: X,Y; X,Y; …',op.points?.map(p=>p.join(',')).join('; ')||'0,0; 20,0; 20,20; 0,20','textarea');
 if(t==='loft')field('end_points','End polygon vertices',op.end_points?.map(p=>p.join(',')).join('; ')||'0,0; 10,0; 10,10; 0,10','textarea');
 const canvas=el('canvas','');canvas.width=420;canvas.height=210;canvas.className='manual-sketch';form.append(canvas);
 const caption=el('p','Polygon: click the sketch to place vertices on a 1 mm grid. Coordinates remain editable above. Clear points to start another outline.');form.append(caption);
 const clear=button('Clear polygon points',()=>{points.value='';paint();});form.append(clear);
 function paint(){const c=canvas.getContext('2d'),pts=points.value.split(';').filter(x=>x.trim()).map(x=>x.split(',').map(Number));c.clearRect(0,0,420,210);c.fillStyle='#f2f7f8';c.fillRect(0,0,420,210);c.strokeStyle='#c9dadd';for(let x=10;x<420;x+=20){c.beginPath();c.moveTo(x,0);c.lineTo(x,210);c.stroke();}for(let y=10;y<210;y+=20){c.beginPath();c.moveTo(0,y);c.lineTo(420,y);c.stroke();}c.strokeStyle='#00818b';c.beginPath();for(let i=0;i<pts.length;i++){const [x,y]=pts[i];i?c.lineTo(30+x*3,180-y*3):c.moveTo(30+x*3,180-y*3);}c.closePath();c.stroke();c.fillStyle='#00818b';for(const [x,y] of pts)c.fillRect(27+x*3,177-y*3,6,6);}
 if(t==='extrude'&&['annulus','region'].includes(op.profile)){
  const unit=lengthUnit(ctx.getState().id),scale=unit==='in'?25.4:1;
  const refreshRingHandle=(focusInput=false)=>{
   document.dispatchEvent(new Event('face-extrude-close'));
   if(inputs.profile.value!==op.profile)return;
   const outer=Number(inputs.width.value)/2,inner=Number(inputs.inner_diameter.value)/2;
   const [dx,dy]=op.hole_offset||[0,0];
   if(op.profile==='annulus'&&!(inner>0&&outer>inner+Math.hypot(dx,dy)))return;
   const outline=new THREE.Shape();outline.absarc(0,0,outer,0,Math.PI*2,false);
   const hole=new THREE.Path();hole.absarc(dx,dy,inner,0,Math.PI*2,true);outline.holes.push(hole);
   const geometry=new THREE.ShapeGeometry(op.contours?regionOutline(op.contours):outline,48);
   const rotation=new THREE.Euler(...[0,1,2].map(i=>THREE.MathUtils.degToRad(Number(inputs['rotation'+i].value))),'ZYX');
   const origin=new THREE.Vector3(...[0,1,2].map(i=>Number(inputs['origin'+i].value)));
   const planeRotation=new THREE.Euler(inputs.plane.value==='XZ'?Math.PI/2:0,inputs.plane.value==='YZ'?Math.PI/2:0,0);
   const world=v=>v.applyEuler(planeRotation).applyEuler(rotation).add(origin);
   const positions=Array.from({length:geometry.attributes.position.count},(_,i)=>world(new THREE.Vector3().fromBufferAttribute(geometry.attributes.position,i)).toArray());
   const indices=geometry.index.array,triangles=[];
   for(let i=0;i<indices.length;i+=3)triangles.push([indices[i],indices[i+1],indices[i+2]]);
   geometry.dispose();
   const normal=new THREE.Vector3(0,0,inputs.reverse.value==='true'?-1:1).applyEuler(planeRotation).applyEuler(rotation);
   const anchor=new THREE.Vector3(...(op.anchor||[(outer+dx+inner)/2,0,0]));
   if(!op.contours&&(anchor.length()>outer||Math.hypot(anchor.x-dx,anchor.y-dy)<inner))anchor.set((outer+dx+inner)/2,0,0);
   document.dispatchEvent(new CustomEvent('face-extrude-start',{detail:{
    selection:{point:world(anchor).toArray(),normal:normal.toArray()},face:{positions,triangles},distance:inputs.length,
    getResult:()=>inputs.mode?.value||'new',min:-1000,max:1000,unit,inputScale:scale,focusInput:focusInput&&inputs.extent?.value!=='to_face',profileOnly:inputs.extent?.value==='to_face',
    displayValue:()=>String(Number((Number(inputs.length.value)/scale).toFixed(8))),
    onConfirm:()=>{if(Math.abs(Number(inputs.length.value))>=.01&&!ok.disabled)ok.click();}
   }}));
  };
  for(const field of ['profile','plane','width','inner_diameter','reverse','origin0','origin1','origin2','rotation0','rotation1','rotation2'])inputs[field].addEventListener('change',()=>refreshRingHandle());
  inputs.extent?.addEventListener('change',()=>refreshRingHandle());
  refreshRingHandle(true);
 }
 const polyVisibility=()=>{const profile=inputs.profile.value;const visible=t!=='text'&&profile==='polygon';if(inputs.inner_diameter)inputs.inner_diameter.closest('label').hidden=profile!=='annulus';for(const name of ['profile','width','height','corner_radius'])inputs[name].closest('label').hidden=t==='text'||(name==='height'&&['circle','annulus','region','hexagon','polygon'].includes(profile))||(name==='width'&&['polygon','region'].includes(profile))||(name==='corner_radius'&&profile!=='rounded_rectangle');inputs.length.closest('label').hidden=t==='revolve';canvas.hidden=!visible;caption.hidden=!visible;clear.hidden=!visible;points.closest('label').hidden=!visible;if(inputs.end_points)inputs.end_points.closest('label').hidden=!visible;};inputs.profile.onchange=polyVisibility;polyVisibility();
 canvas.onclick=e=>{const r=canvas.getBoundingClientRect(),x=Math.round(((e.clientX-r.left)*420/r.width-30)/3),y=Math.round((180-(e.clientY-r.top)*210/r.height)/3);points.value+=(points.value.trim()?'; ':'')+x+','+y;inputs.profile.value='polygon';paint();};points.oninput=paint;paint();
 if(t==='text'){
 canvas.hidden=false;canvas.onclick=null;canvas.style.touchAction='none';canvas.style.width='100%';canvas.style.height='auto';canvas.style.gridColumn='1 / -1';canvas.setAttribute('aria-label','Text placement frame preview');
 caption.hidden=false;caption.textContent='Drag to place a text frame. Dimensions are in sketch millimeters. Text height stays fixed when the frame changes. Preview operation checks the final 3D lettering; Keep change saves it.';
 let start=null;
 const coords=e=>{const r=canvas.getBoundingClientRect();return [Math.round(((e.clientX-r.left)*420/r.width-30)/3),Math.round((180-(e.clientY-r.top)*210/r.height)/3)];};
 function paintText(){
 const legacy=inputs.text_layout.value==='1';canvas.hidden=legacy;for(const name of ['font','bold','italic','character_spacing','align','vertical_align','flip_horizontal','flip_vertical','frame_x','frame_y','frame_width','frame_height'])inputs[name].closest('label').hidden=legacy;caption.textContent=legacy?'Existing baseline layout is preserved. Choose Text frame to use the new placement and formatting controls.':'Drag to place a text frame. Text height stays fixed when the frame changes. Preview operation checks the final 3D lettering; Keep change saves it.';if(legacy)return;
 const c=canvas.getContext('2d'),n=k=>Number(inputs[k].value),text=inputs.text.value,sz=n('font_size'),w=n('frame_width'),h=n('frame_height');
 c.clearRect(0,0,420,210);c.fillStyle='#f2f7f8';c.fillRect(0,0,420,210);c.strokeStyle='#d5dfe5';for(let x=0;x<420;x+=30){c.beginPath();c.moveTo(x,0);c.lineTo(x,210);c.stroke();}for(let y=0;y<210;y+=30){c.beginPath();c.moveTo(0,y);c.lineTo(420,y);c.stroke();}
 if(![sz,w,h,n('frame_x'),n('frame_y')].every(Number.isFinite)||sz<=0||w<=0||h<=0)return;
 c.save();c.translate(30+n('frame_x')*3,180-(n('frame_y')+h)*3);c.strokeStyle='#1675b7';c.strokeRect(0,0,w*3,h*3);
 if(inputs.flip_horizontal.value==='true'){c.translate(w*3,0);c.scale(-1,1);}if(inputs.flip_vertical.value==='true'){c.translate(0,h*3);c.scale(1,-1);}
 const style=(inputs.italic.value==='true'?'italic ':'')+(inputs.bold.value==='true'?'bold ':'');c.font=style+'100px "'+inputs.font.value+'"';const cap=c.measureText('H').actualBoundingBoxAscent||72;const pixels=sz*3*100/cap;c.font=style+pixels+'px "'+inputs.font.value+'"';c.fillStyle='#163a50';
 const lines=text.split('\n'),metrics=lines.map(line=>c.measureText(line)),ascent=Math.max(0,...metrics.map((m,i)=>m.actualBoundingBoxAscent-i*sz*3*1.3)),bottom=Math.max(0,...metrics.map((m,i)=>m.actualBoundingBoxDescent+i*sz*3*1.3)),total=ascent+bottom;
 const baseline=inputs.vertical_align.value==='top'?ascent:inputs.vertical_align.value==='middle'?(h*3-total)/2+ascent:h*3-bottom;
 lines.forEach((line,i)=>{const spacing=n('character_spacing')/100,advance=spacing===0?c.measureText(line).width:[...line].reduce((sum,ch)=>sum+c.measureText(ch).width*(1+spacing),0);let x=inputs.align.value==='left'?0:inputs.align.value==='center'?(w*3-advance)/2:w*3-advance;const y=baseline+i*sz*3*1.3;if(spacing===0)c.fillText(line,x,y);else for(const ch of line){c.fillText(ch,x,y);x+=c.measureText(ch).width*(1+spacing);}});c.restore();
 }
 canvas.onpointerdown=e=>{start=coords(e);canvas.setPointerCapture(e.pointerId);};canvas.onpointermove=e=>{if(!start)return;const end=coords(e);inputs.frame_x.value=Math.min(start[0],end[0]);inputs.frame_y.value=Math.min(start[1],end[1]);inputs.frame_width.value=Math.max(1,Math.abs(end[0]-start[0]));inputs.frame_height.value=Math.max(1,Math.abs(end[1]-start[1]));paintText();};canvas.onpointerup=canvas.onpointercancel=()=>{start=null;};
 for(const input of Object.values(inputs))input.addEventListener('input',paintText);paintText();
 }
 }else{
 field('target','Target body',op.target||ctx.getSelectedFace()?.body,'select',bodyChoices());form.append(button('Select target body',()=>{selectionTarget='target';moveEditor?.beginTargetPick();ctx.selectFaces();}));
 if(t==='move'||(t==='pattern'&&op.id&&!op.pattern_type)){['X','Y','Z'].forEach((a,i)=>field('translation'+i,(t==='pattern'?'Spacing ':'Move ')+a+' · mm',op.translation?.[i]??(t==='pattern'&&i===0?25:0)));}
 if(t==='move'){['X','Y','Z'].forEach((a,i)=>field('rotation'+i,'Rotate '+a+' · °',op.rotation?.[i]??0));field('copy','Create copy',String(op.copy??false),'select',[['false','No'],['true','Yes']]);const pivot=field('pivot_mode','Rotation center',op.pivot?'custom':'center','select',[['center','Body center'],['custom','Set pivot']]);['X','Y','Z'].forEach((a,i)=>field('pivot'+i,'Pivot '+a+' · mm',op.pivot?.[i]??0));const update=()=>{for(let i=0;i<3;i++)inputs['pivot'+i].closest('label').hidden=pivot.value!=='custom';};pivot.onchange=update;update();form.append(button('Select pivot on model',()=>{selectionTarget='pivot';ctx.selectFaces();}));moveEditor=movePreview({form,inputs,field,op,el,ctx,onModeChange:async nextMode=>{const target=inputs.target.value;const reopen=()=>{edit=null;editor({type:'move',target,move_type:nextMode,continuation:true});render();};if(moveEditor.canCommit)await session.start({onAccepted:reopen,preserveOnCancel:true});else if(moveEditor.isUnchanged)reopen();else throw Error('Wait for a valid move preview before changing Move Type.');},getView:()=>loadedView,onReadinessChange:()=>queueMicrotask(render),previewOperation:async operation=>{const next=structuredClone(draft),candidate={...operation,id:edit||'live-move',name:inputs.name.value||'Move / Copy',type:'move'};if(edit)next.splice(next.findIndex(o=>o.id===edit),next.length,candidate);else next.push(candidate);const result=await ctx.previewCommand(next);return {...result,operationId:candidate.id};}});}
 if(t==='pattern'&&op.id&&!op.pattern_type){field('count','Total copies',op.count??2);field('angle','Angle per copy around world Z · °',op.angle??0);}
 if(t==='pattern'&&(!op.id||op.pattern_type))patternEditor=patternFields({form,field,inputs,button,el,ctx,op});
 if(t==='mirror'){field('axis','Mirror plane normal',op.axis||'X','select',[['X','X'],['Y','Y'],['Z','Z']]);field('offset','Plane offset · mm',op.offset??0);const summary=el('p',mirrorPlane?'Selected planar face':'Origin plane');form.append(button('Select mirror plane',()=>{selectionTarget='mirror_plane';ctx.selectFaces();}),summary);inputs.axis.addEventListener('change',()=>{mirrorPlane=null;summary.textContent='Origin plane';});inputs.offset.addEventListener('input',()=>{mirrorPlane=null;summary.textContent='Origin plane';});}

 if(t==='fillet'||t==='chamfer'){field('radius',t==='fillet'?'Radius · mm':'Chamfer distance · mm',op.radius??1);const b=button('Select edges in viewer',()=>{ctx.selectEdges();});form.append(b,el('p','Ctrl-click edges on the target body, then preview. If an earlier edit changes an edge, Studio stops and asks you to reselect it.'));}
 }
 }
 const commandMessage=el('p','');commandMessage.className='cad-command-status';commandMessage.setAttribute('role','status');commandMessage.hidden=true;panel.append(commandMessage);const commandError=error=>{commandMessage.hidden=false;commandMessage.textContent=error.message;commandMessage.style.color='#b42318';ctx.notice(error.message,true);};
 const row=el('div','');row.className='manual-tools';const submitOperation=async()=>{const op={id:edit||uid(),type:kind.value,component_id:commandComponent};if(kind.value==='face_extrude'){if(!faceSelection?.face)throw Error('Select a planar face first');Object.assign(op,{face:faceSelection.face,point:faceSelection.point,normal:faceSelection.normal});}for(const [k,i] of Object.entries(inputs)){if(k==='points'||k==='end_points'){op[k]=i.value.split(';').filter(s=>s.trim()).map(s=>s.split(',').map(Number));}else if(i.dataset.dimensionInput||i.type==='number'||k==='text_layout')op[k]=Number(i.value);else op[k]=i.value;}if(op.extent==='to_face'){if(!op.to_face||!op.to_body)throw Error('Select the end face.');op.to_point=op.to_point?JSON.parse(op.to_point):null;}else{delete op.to_face;delete op.to_body;delete op.to_point;}if(op.profile==='region')op.contours=JSON.parse(inputs.profile.dataset.contours);if(op.profile==='annulus'&&inputs.profile.dataset.holeOffset)op.hole_offset=JSON.parse(inputs.profile.dataset.holeOffset);for(const k of ['origin','translation','rotation'])if(inputs[k+'0']){op[k]=[0,1,2].map(i=>Number(inputs[k+i].value));for(let i=0;i<3;i++)delete op[k+i];}if(op.type==='move'){op.copy=op.copy==='true';if(inputs.pivot_mode.value==='custom')op.pivot=[0,1,2].map(i=>Number(inputs['pivot'+i].value));for(let i=0;i<3;i++)delete op['pivot'+i];delete op.pivot_mode;}if(op.type==='revolve'&&revolveEditor){Object.assign(op,revolveEditor.serialize());delete op.axis_choice;}if(op.type==='pattern'&&patternEditor){const data=patternEditor.serialize();for(const k of Object.keys(op))if(!['id','type','name','target'].includes(k))delete op[k];Object.assign(op,data);}if(op.type==='combine'&&combineEditor)Object.assign(op,combineEditor.serialize());if(op.type==='mirror'&&mirrorPlane)op.mirror_plane=mirrorPlane;if('reverse'in op)op.reverse=op.reverse==='true';if('keep_tool'in op)op.keep_tool=op.keep_tool===true||op.keep_tool==='true';if(moveEditor){const data=moveEditor.serialize();for(const k of Object.keys(op))if(!['id','type','name'].includes(k))delete op[k];Object.assign(op,data);}if(edgeEditor){const data=edgeEditor.serialize();for(const k of Object.keys(op))if(!['id','type','name','component_id'].includes(k))delete op[k];Object.assign(op,data);}if(['fillet','chamfer'].includes(op.type)&&!edgeEditor){const selected=ctx.getEdges().filter(e=>!e.body||e.body===op.target);op.edges=selected.map(e=>e.id);if(!op.edges.length&&edit)op.edges=draft.find(x=>x.id===edit)?.edges||[];}const expressions={...(op.expressions||{})};for(const [k,v] of Object.entries(dimensionExpressions(inputs))){const path=k.replace(/^(origin|translation|rotation|pivot)([012])$/,'$1.$2');if(path.includes('.')?Array.isArray(op[path.split('.')[0]]):typeof op[k]==='number')expressions[path]=v;}if(Object.keys(expressions).length)op.expressions=expressions;op.name=op.name.trim()||kind.options[kind.selectedIndex].text;let next=structuredClone(draft);if(edit)next[next.findIndex(x=>x.id===edit)]=op;else next.push(op);await act('manual',{operations:next});};const session=commandSession({submit:submitOperation,getState:ctx.getState,refresh:ctx.refresh,decide:decision=>act('decide',{decision}),close:()=>document.dispatchEvent(new Event('studio-manual-close')),onError:commandError,onSettled:()=>render()});const preview=button('Preview operation',submitOperation),ok=button('OK',async()=>{commandMessage.hidden=false;commandMessage.style.color='';commandMessage.textContent='Applying operation...';try{await session.start();}catch(error){commandError(error);}}),cancel=button('Cancel',()=>document.dispatchEvent(new Event('studio-manual-close')));document.addEventListener('studio-command-cancel',()=>session.cancel());row.append(ok,cancel,preview);panel.append(row);
 async function deleteBody(body){
  const state=ctx.getState();
  if(state.proposal?.kind==='manual'&&!state.current&&(loadedView?.bodies||[]).length===1){await act('decide',{decision:'reject'});document.dispatchEvent(new Event('studio-manual-close'));return;}
  document.dispatchEvent(new Event('studio-manual-close'));
  if((loadedView?.bodies||[]).length===1){await act('delete_body',{body:body.id});return;}
  const deletion=commandSession({submit:()=>act('delete_body',{body:body.id}),getState:ctx.getState,refresh:ctx.refresh,decide:decision=>act('decide',{decision}),close:()=>{},onError:error=>ctx.notice(error.message,true),onSettled:render});
  await deletion.start();
 }
 async function openParameters(){
  document.dispatchEvent(new Event('studio-manual-close'));
  const state=ctx.getState(),response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':document.querySelector('meta[name="design-session"]').content},body:JSON.stringify({action:'tool_reducer_setup',project:state.id,serial:state.serial})}),setup=await response.json();if(!response.ok){ctx.notice(setup.error,true);return;}
  document.dispatchEvent(new CustomEvent('cad-command',{detail:'Reducer parameters'}));panel.hidden=true;
  const section=el('section','');section.className='reducer-parameters';const status=el('p','Change dimensions or formulas. All lengths are in millimeters.');status.setAttribute('role','status');section.append(status);const table=el('table',''),head=el('tr','');for(const text of ['Parameter','Value / formula','mm'])head.append(el('th',text));table.append(head);section.append(table);const fields=Object.create(null),results=Object.create(null);
  const op=structuredClone(setup.operation),base=state.current;let version=0,ready=-1,closed=false,timer,running=false;
  function addParameterRow(name,value,derived=false){const row=el('tr',''),label=el('td',name),cell=el('td',''),input=el('input',''),result=el('td','');input.type='text';input.value=value;input.setAttribute('aria-label',name);input.readOnly=derived;cell.append(input);row.append(label,cell,result);table.append(row);results[name]=result;if(!derived){fields[name]=input;input.oninput=()=>schedule();}result.textContent=setup.values[name]===undefined?'':String(setup.values[name]);}
  for(const [name,value] of Object.entries({...op.parameters,...setup.derived}))addParameterRow(name,value,Object.hasOwn(setup.derived,name));
  const create=el('div','');create.className='parameter-create';const newName=el('input',''),newValue=el('input',''),message=el('p','');newName.type=newValue.type='text';newName.placeholder='Name (example: clearance)';newValue.placeholder='Value or formula';newName.setAttribute('aria-label','New parameter name');newValue.setAttribute('aria-label','New parameter value or formula');message.setAttribute('role','status');
  const add=button('Add Parameter',()=>{const name=newName.value.trim(),value=newValue.value.trim();if(!/^[A-Za-z][A-Za-z0-9_]{0,47}$/.test(name)){message.textContent='Start the name with a letter; use letters, numbers, or underscores.';return;}if(Object.hasOwn(results,name)){message.textContent='That parameter name is already in use.';return;}if(!value){message.textContent='Enter a value or formula.';return;}if(Object.keys(fields).length>=64){message.textContent='Use at most 64 parameters.';return;}addParameterRow(name,value);newName.value=newValue.value='';message.textContent='Added '+name+'. Use its name in a dimension formula, then Apply parameters to save.';schedule();});create.append(newName,newValue,add,message);section.insertBefore(create,table);

  const operations=()=>{const candidate={...op,parameters:Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]))};return setup.converting?[candidate]:draft.map(o=>o.id===op.id?candidate:structuredClone(o));};
  const actions=el('div','');actions.className='manual-tools';const apply=button('Apply parameters',async()=>{if(ready!==version||ctx.getState().current!==base)throw Error('Wait for a valid preview.');await change.start();}),cancel=button('Cancel',()=>document.dispatchEvent(new Event('studio-manual-close')));actions.append(apply,cancel);section.append(actions);document.querySelector('#cad-command-dock').append(section);
  const change=commandSession({submit:()=>act('manual',{operations:operations()}),getState:ctx.getState,refresh:ctx.refresh,decide:decision=>act('decide',{decision}),close:()=>document.dispatchEvent(new Event('studio-manual-close')),onError:e=>{status.textContent=e.message;},onSettled:render});
  function schedule(){if(closed)return;++version;ready=-1;apply.disabled=true;clearTimeout(timer);document.dispatchEvent(new Event('studio-combine-close'));status.textContent='Calculating reducer…';timer=setTimeout(()=>preview(version),300);}
  async function preview(request){if(closed||request!==version)return;if(running){timer=setTimeout(()=>preview(version),100);return;}running=true;try{const result=await ctx.previewCommand(operations());if(closed||request!==version)return;if(result.revision!==base)throw Error('Model changed. Reopen Parameters.');for(const [name,value] of Object.entries(result.parameter_values||{}))results[name].textContent=Number(value.toFixed(4)).toString();document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:{target:op.id,view:result.view}}));ready=request;apply.disabled=false;status.textContent='Preview ready. Apply parameters to save.';}catch(e){if(!closed&&request===version)status.textContent=e.message;}finally{running=false;}}
  function close(){if(closed)return;closed=true;clearTimeout(timer);change.cancel();document.dispatchEvent(new Event('studio-combine-close'));section.remove();document.removeEventListener('studio-manual-close',close);document.removeEventListener('studio-command-cancel',close);}
  document.addEventListener('studio-manual-close',close);document.addEventListener('studio-command-cancel',close);schedule();
 }
 async function deleteFeature(id){
  const state=ctx.getState();if(state.proposal||['queued','running'].includes(state.work?.status))throw Error('Finish the current operation before deleting a feature.');
  const next=draft.filter(op=>op.id!==id);if(next.length===draft.length)return;
  const revision=state.revisions.find(r=>r.id===state.current);
  if(!next.length&&!revision?.manual?.base_asset&&(loadedView?.bodies||[]).length===1){await deleteBody(loadedView.bodies[0]);return;}
  document.dispatchEvent(new Event('studio-manual-close'));
  const deletion=commandSession({submit:()=>act('manual',{operations:next}),getState:ctx.getState,refresh:ctx.refresh,decide:decision=>act('decide',{decision}),close:()=>{},onError:error=>ctx.notice('Feature could not be deleted: '+error.message+' The saved model is unchanged.',true),onSettled:render});await deletion.start();
 }
 const inspector=el('details','');inspector.className='card';inspector.open=true;inspector.append(el('summary','CAD history & bodies'));document.querySelector('aside.controls').prepend(inspector);
 const history=el('div','');history.className='manual-history';inspector.append(el('h3','Feature history'),history);const bodies=el('div','');bodies.className='manual-bodies';inspector.append(el('h3','Bodies'),bodies);
 const exports=el('div','');exports.className='manual-tools';panel.append(exports);kind.onchange=()=>{edit=null;editor();};editor();
 document.addEventListener('studio-browser-history',()=>render());
 function render(){const state=ctx.getState();if(!state)return;
 const needsEndFace=inputs.extent?.value==='to_face'&&!inputs.to_face?.value;
 if(needsEndFace){commandMessage.hidden=false;commandMessage.style.color='';commandMessage.textContent='Select end face, then click the opposite face of the body. OK becomes available after the face is selected.';commandMessage.dataset.waitingForFace='true';}
 else if(commandMessage.dataset.waitingForFace){delete commandMessage.dataset.waitingForFace;commandMessage.hidden=true;commandMessage.textContent='';}
document.dispatchEvent(new Event('studio-components-state'));browserHistory.scope(state.id+':'+state.current);const rev=state.proposal?.revision||state.revisions.find(r=>r.id===state.current);const k=(rev?.id||state.id)+':'+String(!!state.proposal)+':'+state.work?.status;const pending=!!state.proposal||['queued','running'].includes(state.work?.status);preview.disabled=(inputs.extent?.value==='to_face'&&!inputs.to_face?.value)||awaitingExtrudeArea||pending||loadingHistory||!!edgeEditor&&!edgeEditor.canCommit||!!moveEditor&&!moveEditor.canCommit;ok.disabled=(inputs.extent?.value==='to_face'&&!inputs.to_face?.value)||awaitingExtrudeArea||pending||loadingHistory||session.active||!!edgeEditor&&!edgeEditor.canCommit||!!moveEditor&&!moveEditor.canCommit;if(pending)document.dispatchEvent(new Event('face-extrude-close'));keep.disabled=!state.proposal||['queued','running'].includes(state.work?.status);reject.disabled=keep.disabled;undo.disabled=pending||(!state.manual_undo?.length&&!browserHistory.canUndo);redo.disabled=pending||(!state.manual_redo?.length&&!browserHistory.canRedo);const sketchDialog=document.querySelector('.studio-sketch-dialog');if(sketchDialog){undo.disabled=!sketchDialog.canUndoSketch;redo.disabled=!sketchDialog.canRedoSketch;}
 const deletableFirstPreview=state.proposal?.kind==='manual'&&!state.current&&(loadedView?.bodies||[]).length===1&&!['queued','running'].includes(state.work?.status);
 for(const link of bodies.querySelectorAll('a')){const u=new URL(link.href);u.searchParams.set('revision',state.proposal?'preview':'current');link.href=u.toString();}
 if(k!==key){key=k;draft=structuredClone(rev?.manual?.operations||[]);if(edit&&!draft.some(o=>o.id===edit))edit=null;history.replaceChildren();for(const [i,op] of draft.entries()){const line=el('div','');line.className='manual-tools';line.append(el('span',(i+1)+'. '+op.name+(op.suppressed?' · suppressed':'')));line.append(button('Edit',()=>beginEdit(op)),button(op.suppressed?'Enable':'Suppress',()=>act('manual',{operations:draft.map(x=>x.id===op.id?{...x,suppressed:!x.suppressed}:x)})),button('Remove',()=>deleteFeature(op.id)));for(const b of line.querySelectorAll('button'))b.disabled=pending;history.append(line);}if(!draft.length)history.append(el('p',state.current?'Imported or existing geometry is preserved as the starting body. New features appear here.':'Start with a sketch and extrusion.'));
 exports.replaceChildren();if(rev){for(const [name,file] of [['Download STEP','model.step'],['Download STL','model.stl']]){const a=el('a',name);a.href='/api/tool_export?project='+state.id+'&revision='+(state.proposal?'preview':'current')+'&file='+file;exports.append(a);}}
 }
 }
 const hiddenBodies=new Set();
 function setView(v){loadedView=v;combineEditor?.refresh();const oldTarget=inputs.target?.value,oldTool=inputs.tool?.value;for(const field of ['target','tool'])if(inputs[field]&&!(combineEditor&&field==='target')){inputs[field].replaceChildren();for(const [id,name] of bodyChoices())inputs[field].append(new Option(name,id));inputs[field].value=(field==='target'?oldTarget:oldTool)||bodyChoices()[0]?.[0]||'';}
 document.querySelectorAll('#cad-browser .studio-browser-row[data-kind=Body]').forEach(row=>row.remove());bodies.replaceChildren();for(const b of v.bodies||[]){
 const owner=(ctx.getState().proposal?.revision||ctx.getState().revisions.find(r=>r.id===ctx.getState().current))?.manual?.operations?.find(op=>op.id===b.id||b.id.startsWith(op.id+'-'))?.component_id||'component-1';
 const rename=async name=>{const state=ctx.getState();if(state.proposal)throw Error('Finish the current change before renaming.');const next=structuredClone(draft);next.push({id:uid(),type:'rename_body',name:'Rename body',target:b.id,body_name:name});const change=commandSession({submit:()=>act('manual',{operations:next}),getState:ctx.getState,refresh:ctx.refresh,decide:decision=>act('decide',{decision}),close:()=>{},onError:e=>ctx.notice(e.message,true),onSettled:render});await change.start();};
 const exportBody=file=>{const st=ctx.getState(),a=document.createElement('a');a.href='/api/tool_export?project='+st.id+'&revision='+(st.proposal?'preview':'current')+'&body='+encodeURIComponent(b.id)+'&file='+file;a.click();};
 const row=browserRow({kind:'Body',id:b.id,name:b.name,visible:!hiddenBodies.has(b.id),onVisibility:visible=>{visible?hiddenBodies.delete(b.id):hiddenBodies.add(b.id);ctx.setBodyVisible(b.id,visible&&componentVisible(owner));},onSelect:()=>ctx.setFaces((loadedView.faces||[]).filter(f=>f.body===b.id),0x5e8dc6),onRename:rename,onDelete:()=>deleteBody(b),actions:[{label:'Export STEP',run:()=>exportBody('model.step')},{label:'Export STL',run:()=>exportBody('model.stl')}],onError:e=>ctx.notice(e.message,true)});row.dataset.componentId=owner;bodies.append(row);ctx.setBodyVisible(b.id,!hiddenBodies.has(b.id)&&componentVisible(owner));}if(!v.bodies)bodies.append(el('p','Body controls appear after the first manual operation.'));render();}
 document.addEventListener('cad-face-selected',e=>{
 if(kind.value==='extrude'&&selectionTarget==='extrude_end'&&!document.querySelector('#cad-command-dock')?.hidden){const face=e.detail;if(!face?.face||!face.body)return;inputs.to_face.value=face.face;inputs.to_body.value=face.body;if(inputs.target&&!inputs.target.dataset.explicitTarget)inputs.target.value=face.body;inputs.to_point.value=JSON.stringify(face.point);const selected=loadedView?.faces?.find(f=>f.id===face.face&&f.body===face.body);if(selected)ctx.setFaces([selected],0x278cde);form.querySelector('[data-extrude-end]').textContent='End face selected - click to change';selectionTarget=null;ctx.notice('End face selected. Click OK to extrude to this surface.');render();return;}

 if(kind.value==='connect'&&selectionTarget?.startsWith('connect_')&&!document.querySelector('#cad-command-dock')?.hidden){
  const f=e.detail;if(!f?.face||!f.body||!f.normal){ctx.notice('Select a flat circular end face.',true);return;}
  const first=selectionTarget==='connect_first';inputs[first?'target':'other'].value=f.body;inputs[first?'first_face':'second_face'].value=f.face;selectionTarget=first?'connect_second':null;
  const chosen=[['target','first_face'],['other','second_face']].map(([body,face])=>loadedView?.faces?.find(x=>x.body===inputs[body].value&&x.id===inputs[face].value)).filter(Boolean);ctx.setFaces(chosen,0x278cde);form.querySelector('[data-connect-ends]').textContent=chosen.length+' of 2 ends selected.';
  ctx.notice(first?'First end selected. Select the facing end on the other body.':'Both ends selected. Click Connect to join them into one body.');return;
 }
 if(selectionTarget&&e.detail&&!document.querySelector('#cad-command-dock')?.hidden){const face=e.detail;if(selectionTarget==='mirror_plane'){if(!face.normal)return;mirrorPlane={origin:face.point,normal:face.normal};form.querySelector('p').textContent='Selected planar face';}else if(selectionTarget==='pivot'&&moveEditor?.selectPivot(face)){}else if(selectionTarget==='pivot'){inputs.pivot_mode.value='custom';inputs.pivot_mode.dispatchEvent(new Event('change'));for(let i=0;i<3;i++)inputs['pivot'+i].value=face.point[i];inputs.pivot0.dispatchEvent(new Event('input',{bubbles:true}));}else if(inputs[selectionTarget]&&face.body){inputs[selectionTarget].value=face.body;inputs[selectionTarget].dispatchEvent(new Event('change',{bubbles:true}));if(selectionTarget==='target')moveEditor?.selectFace(face);}selectionTarget=null;return;}if(kind.value==='face_extrude'&&!loadingHistory&&e.detail?.normal&&!document.querySelector('#cad-command-dock')?.hidden&&!ctx.getState()?.proposal){const face=e.detail,previous=edit?draft.find(o=>o.id===edit):{};editor({...previous,type:'face_extrude',face:face.face,target:face.body,point:face.point,normal:face.normal,name:inputs.name?.value||previous?.name||'',distance:Number(inputs.distance?.value??previous?.distance??0),mode:inputs.mode?.value||previous?.mode||'auto'});}});
 const sketchGroup=new THREE.Group();
 ctx.scene.add(sketchGroup);
 const sketchFolder=document.createElement('details');sketchFolder.classList.add('studio-sketch-tree');
 sketchFolder.open=true;
 sketchFolder.append(el('summary','Sketches'));
 const sketchKey=()=> 'studio-sketches-v1:'+ctx.getState().id;
 const readSketches=()=>JSON.parse(localStorage.getItem(sketchKey())||'[]');
 const ringTargets=[];
 let awaitingExtrudeArea=false,finishSketchForExtrude=null,preparedExtrude=null,preparedSketchFace=null;
 document.addEventListener('studio-command-cancel',()=>{awaitingExtrudeArea=false;});
 let selectedRing=null,ringProject=null,restoredProject=null;
 function clearSketchSelection(){sketchGroup.visible=false;selectedRing=null;for(const mesh of ringTargets){mesh.visible=false;mesh.material.opacity=.17;}document.querySelectorAll('[data-ring-action]').forEach(b=>b.hidden=true);}
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('.studio-sketch-dialog'))clearSketchSelection();});

 // Split sketch curves at their intersections, then walk each bounded face with its interior on the left.
 function sketchRegions(sketch){
  const eps=1e-7,tau=2*Math.PI,curves=[];
  const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]],cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
  const dist=(a,b)=>Math.hypot(...sub(a,b)),wrap=a=>(a%tau+tau)%tau;
  for(const profile of [...(sketch.priorProfiles||[]),sketch]){
   const c=profile.circle||profile.arc;
   if(c){
    const radius=c.radius??c.diameter/2,heading=c.heading??0,sweep=c.sweep==null?tau:c.sweep*Math.PI/180;
    const cuts=[0,1],parts=Math.ceil(Math.abs(sweep)/(Math.PI/2));
    for(let i=1;i<parts;i++)cuts.push(i/parts);
    curves.push({center:c.center,radius,heading,sweep,cuts});
   }else{
    const pts=profile.points||[];
    for(let i=1;i<pts.length+(profile.closed?1:0);i++){
     const a=pts[i-1],b=pts[i%pts.length];if(dist(a,b)>eps)curves.push({a,b,cuts:[0,1]});
    }
   }
  }
  function at(c,t){
   if(!c.center)return c.a.map((v,i)=>v+(c.b[i]-v)*t);
   const angle=c.heading+c.sweep*t;
   return [c.center[0]+c.radius*Math.cos(angle),c.center[1]+c.radius*Math.sin(angle)];
  }
  function parameter(c,p){
   if(c.center){
    if(dist(p,at(c,0))<eps)return 0;
    const d=sub(p,c.center);
    return wrap((Math.atan2(d[1],d[0])-c.heading)*Math.sign(c.sweep))/Math.abs(c.sweep);
   }
   const d=sub(c.b,c.a),i=Math.abs(d[0])>Math.abs(d[1])?0:1;
   return (p[i]-c.a[i])/d[i];
  }
  function hits(a,b){
   if(!a.center&&!b.center){
    const u=sub(a.b,a.a),v=sub(b.b,b.a),w=sub(b.a,a.a),den=cross(u,v);
    if(Math.abs(den)<1e-12*Math.hypot(...u)*Math.hypot(...v))return Math.abs(cross(w,u))<eps*Math.hypot(...u)?[a.a,a.b,b.a,b.b]:[];
    return [at(a,cross(w,v)/den)];
   }
   if(!a.center)return hits(b,a);
   if(!b.center){
    const u=sub(b.b,b.a),v=sub(b.a,a.center),uu=u[0]**2+u[1]**2;
    const t=-(v[0]*u[0]+v[1]*u[1])/uu,foot=at(b,t),h=a.radius**2-dist(foot,a.center)**2;
    if(h < -eps*eps)return [];
    const dt=Math.sqrt(Math.max(0,h)/uu);return [at(b,t-dt),at(b,t+dt)];
   }
   const d=dist(a.center,b.center);
   if(d<eps)return Math.abs(a.radius-b.radius)<eps?[...a.cuts.map(t=>at(a,t)),...b.cuts.map(t=>at(b,t))]:[];
   if(d>a.radius+b.radius+eps||d<Math.abs(a.radius-b.radius)-eps)return [];
   const u=sub(b.center,a.center).map(v=>v/d),x=(a.radius**2-b.radius**2+d*d)/(2*d),y=Math.sqrt(Math.max(0,a.radius**2-x*x));
   return [-y,y].map(h=>[a.center[0]+x*u[0]-h*u[1],a.center[1]+x*u[1]+h*u[0]]);
  }
  for(let i=0;i<curves.length;i++)for(let j=0;j<i;j++){
   const a=curves[i],b=curves[j];
   for(const p of hits(a,b)){
    const t=parameter(a,p),u=parameter(b,p);
    if(t>=-1e-9&&t<=1+1e-9&&u>=-1e-9&&u<=1+1e-9){a.cuts.push(Math.max(0,Math.min(1,t)));b.cuts.push(Math.max(0,Math.min(1,u)));}
   }
  }
  const nodes=new Map(),edges=[],seen=new Set();
  function vertex(p){const key=p.map(v=>Math.round(v/eps)).join(',');if(!nodes.has(key))nodes.set(key,{p,out:[],key});return nodes.get(key);}
  for(const c of curves){
   const cuts=[...new Set(c.cuts)].sort((a,b)=>a-b);
   for(let i=1;i<cuts.length;i++){
    const t=cuts[i-1],u=cuts[i],a=vertex(at(c,t)),b=vertex(at(c,u));if(a===b)continue;
    const mid=at(c,(u+t)/2),key=[a.key,b.key].sort().join('|')+'|'+mid.map(v=>Math.round(v/eps)).join(',');
    if(seen.has(key))continue;seen.add(key);
    function half(from,to,start,stop){
     const theta=c.center?c.heading+c.sweep*start+Math.sign((stop-start)*c.sweep)*Math.PI/2:Math.atan2(to.p[1]-from.p[1],to.p[0]-from.p[0]);
     const e={from,to,c,start,stop,angle:wrap(theta),mid:c.center?mid:null};from.out.push(e);edges.push(e);return e;
    }
    const f=half(a,b,t,u),r=half(b,a,u,t);f.rev=r;r.rev=f;
   }
  }
  for(const n of nodes.values())n.out.sort((a,b)=>a.angle-b.angle);
  const loops=[];
  for(const first of edges){
   if(first.used)continue;
   let e=first;const path=[];
   do{e.used=true;path.push(e);const out=e.to.out;e=out[(out.indexOf(e.rev)+out.length-1)%out.length];}while(e!==first);
   // A dangling stroke is visited in both directions on the same face.
   const members=new Set(path),boundary=path.filter(e=>!members.has(e.rev));
   if(!boundary.length)continue;
   // Removing a bridge can separate a face into its outer loop and a hole.
   // At touching vertices, split the walk each time it returns to a vertex.
   const gap=boundary.findIndex((e,i)=>boundary[(i+boundary.length-1)%boundary.length].to!==e.from);
   if(gap>0)boundary.push(...boundary.splice(0,gap));
   let chain=[],indices=new Map();
   for(const edge of boundary){
    if(chain.length&&chain.at(-1).to!==edge.from){chain=[];indices=new Map();}
    indices.set(edge.from,chain.length);chain.push(edge);
    if(!indices.has(edge.to))continue;
    const cycle=chain.splice(indices.get(edge.to));
    for(const h of cycle)indices.delete(h.from);
    const xy=[],segments=[];
    for(const h of cycle){
     segments.push(h.mid?[h.from.p,h.to.p,h.mid]:[h.from.p,h.to.p]);
     const count=h.mid?Math.ceil(Math.abs(h.c.sweep*(h.stop-h.start))*48):1;
     for(let i=0;i<count;i++)xy.push(at(h.c,h.start+(h.stop-h.start)*i/count));
    }
    const area=THREE.ShapeUtils.area(xy.map(([x,y])=>new THREE.Vector2(x,y)));
    if(Math.abs(area)>eps*eps)loops.push({segments,xy,area,holes:[]});
   }
  }
  const regions=loops.filter(l=>l.area>0).sort((a,b)=>a.area-b.area);
  function contains(poly,x,y){
   let inside=false;
   for(let i=0,j=poly.length-1;i<poly.length;j=i++){
    const a=poly[i],b=poly[j];
    if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])inside=!inside;
   }return inside;
  }
  for(const hole of loops.filter(l=>l.area<0)){
   const [a,b]=hole.xy,d=sub(b,a),len=dist(a,b);
   const owner=regions.find(r=>r.area>Math.abs(hole.area)+eps*eps&&contains(r.xy,(a[0]+b[0])/2-d[1]*eps/len,(a[1]+b[1])/2+d[0]*eps/len));
   if(owner)owner.holes.push(hole);
  }
  return regions;
 }
 function regionOutline(contours){
  const paths=contours.map((segments,index)=>{
   const path=index?new THREE.Path():new THREE.Shape();
   path.moveTo(...segments[0][0]);
   for(const [a,b,m] of segments){
    if(!m){path.lineTo(...b);continue;}
    const x=b[0]-a[0],y=b[1]-a[1],u=m[0]-a[0],v=m[1]-a[1],den=2*(x*v-y*u);
    const cx=a[0]+((x*x+y*y)*v-(u*u+v*v)*y)/den,cy=a[1]+(x*(u*u+v*v)-u*(x*x+y*y))/den;
    path.absarc(cx,cy,Math.hypot(a[0]-cx,a[1]-cy),Math.atan2(a[1]-cy,a[0]-cx),Math.atan2(b[1]-cy,b[0]-cx),den>0);
   }
   return path;
  });paths[0].holes=paths.slice(1);return paths[0];
 }
 function showRingRegions(sketch){
  const basis=new THREE.Matrix4().makeBasis(...[sketch.x,sketch.y,sketch.normal].map(v=>new THREE.Vector3(...v)));
  const rotation=new THREE.Euler().setFromRotationMatrix(basis,'ZYX');
  ringProject=ctx.getState().id;
  for(const region of sketchRegions(sketch)){
   const contours=[region,...region.holes].map(l=>l.segments);
   const mesh=new THREE.Mesh(new THREE.ShapeGeometry(regionOutline(contours),32),new THREE.MeshBasicMaterial({color:0x1689ce,transparent:true,opacity:.17,side:THREE.DoubleSide,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2}));
   mesh.position.set(...sketch.origin);mesh.quaternion.setFromRotationMatrix(basis);
   mesh.userData.extrusion={target:sketch.support_body,component_id:sketch.component_id||'component-1',type:'extrude',profile:'region',length:0,contours,origin:sketch.origin,rotation:[rotation.x,rotation.y,rotation.z].map(THREE.MathUtils.radToDeg)};
   sketchGroup.add(mesh);mesh.updateMatrixWorld(true);ringTargets.push(mesh);
  }
 }
 const pickCanvas=ctx.renderer.domElement;
 let ringDown=null;
 pickCanvas.addEventListener('pointerdown',e=>{ringDown=e.button===0?[e.clientX,e.clientY]:null;},true);
 function ringAt(e){
  const r=pickCanvas.getBoundingClientRect(),ray=new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height),ctx.getCamera());
  const hit=ray.intersectObjects(ringTargets.filter(mesh=>mesh.visible),false)[0];
  if(hit&&e.type==='pointerup')hit.object.userData.extrusion.anchor=hit.object.worldToLocal(hit.point.clone()).toArray();
  return hit?.object||null;
 }
 pickCanvas.addEventListener('pointermove',e=>{
  if(selectionTarget==='extrude_end'||!ringTargets.length||e.buttons)return;
  const hovered=ringAt(e);
  for(const mesh of ringTargets)mesh.material.opacity=mesh===selectedRing?.72:mesh===hovered?.42:.17;
 },true);
 pickCanvas.addEventListener('pointerup',e=>{
  if(selectionTarget==='extrude_end'||!ringTargets.length||ringProject!==ctx.getState().id||!ringDown||e.button!==0||Math.hypot(e.clientX-ringDown[0],e.clientY-ringDown[1])>4)return;
  selectedRing=ringAt(e);
  for(const mesh of ringTargets)mesh.material.opacity=mesh===selectedRing?.72:.17;
  document.querySelectorAll('[data-ring-action]').forEach(b=>b.hidden=!selectedRing);
  if(selectedRing){
   e.stopImmediatePropagation();
   if(awaitingExtrudeArea){const operation=selectedRing.userData.extrusion;awaitingExtrudeArea=false;clearSketchDrawing();edit=null;editor(operation);render();return;}
   ctx.notice('Sketch area selected. Choose Extrude.');
   document.dispatchEvent(new Event('studio-ring-selected'));
  }
 },true);
 function clearSketchDrawing(){
  selectedRing=null;ringTargets.length=0;document.querySelectorAll('[data-ring-action]').forEach(b=>b.hidden=true);
  for(const item of [...sketchGroup.children]){
   sketchGroup.remove(item);item.geometry.dispose();item.material.dispose();
  }
 }
 function drawSketch(sketch,points,closed,circle=null,preserve=false){
  sketchGroup.visible=true;
  if(!preserve)clearSketchDrawing();
  const centers=[];
  for(const profile of [...(sketch.priorProfiles||[]),{points,closed,circle}]){
   if(profile.points.length)drawProfile(sketch,profile.points,profile.closed);
   if(profile.circle){
    const [x,y]=profile.circle.center;
    centers.push(new THREE.Vector3(...sketch.origin).addScaledVector(new THREE.Vector3(...sketch.x),x).addScaledVector(new THREE.Vector3(...sketch.y),y));
   }
  }
  if(centers.length){
   const geometry=new THREE.BufferGeometry().setFromPoints(centers);
   const marks=new THREE.Points(geometry,new THREE.PointsMaterial({color:0x00674e,size:6,sizeAttenuation:false,depthTest:false}));
   marks.userData.measureSketch=true;marks.renderOrder=21;sketchGroup.add(marks);
  }
 }
 function drawProfile(sketch,points,closed){
  const vertices=points.map(([x,y])=>new THREE.Vector3(...sketch.origin)
   .addScaledVector(new THREE.Vector3(...sketch.x),x)
   .addScaledVector(new THREE.Vector3(...sketch.y),y));
  if(closed)vertices.push(vertices[0]);
  const geometry=new THREE.BufferGeometry().setFromPoints(vertices);
  const line=new THREE.Line(geometry,new THREE.LineBasicMaterial({color:0x007cb8,depthTest:false}));
  line.userData.measureSketch=true;line.renderOrder=20;sketchGroup.add(line);
 }
 function listSketches(){
  const browser=document.querySelector('#cad-browser');
  if(!browser||!ctx.getState()?.id)return;
  if(!sketchFolder.isConnected)browser.append(sketchFolder);
  browser.querySelectorAll('[data-sketch-row]').forEach(b=>b.remove());
  initializeSketchVisibility();
  const items=readSketches();
  if(restoredProject!==ctx.getState().id){
   restoredProject=ctx.getState().id;
   const latest=items.at(-1);
   if(latest)drawVisibleSketches();
  }
  for(const item of items){
   const update=async next=>{const state=ctx.getState();if(state.proposal||['queued','running'].includes(state.work?.status))throw Error('Wait for the current body change to finish.');const before=readSketches(),scope=sketchKey();const apply=values=>{localStorage.setItem(scope,JSON.stringify(values));clearSketchDrawing();restoredProject=null;listSketches();};await browserHistory.perform(()=>apply(before),()=>apply(next));};
   const row=browserRow({kind:'Sketch',id:item.id,name:item.name,visible:!hiddenSketches.has(item.id),onVisibility:visible=>{visible?hiddenSketches.delete(item.id):hiddenSketches.add(item.id);drawVisibleSketches();},onSelect:()=>{hiddenSketches.delete(item.id);drawVisibleSketches();for(const child of sketchGroup.children)if(child.userData.browserSketch===item.id&&child.material?.color)child.material.color.setHex(0xffa500);},onRename:name=>update(readSketches().map(s=>s.id===item.id?{...s,name}:s)),onDelete:()=>update(readSketches().filter(s=>s.id!==item.id)),actions:[{label:'Edit sketch',run:()=>openSketch(item)}],onError:e=>ctx.notice(e.message,true)});
   row.dataset.componentId=item.component_id||'component-1';row.dataset.sketchRow=item.id;sketchFolder.append(row);
  }
 }
 const hiddenSketches=new Set();let initialSketchProject=null;
 function initializeSketchVisibility(){const id=ctx.getState()?.id;if(!id||initialSketchProject===id)return;initialSketchProject=id;hiddenSketches.clear();for(const item of readSketches())hiddenSketches.add(item.id);clearSketchDrawing();}
 function drawVisibleSketches(){initializeSketchVisibility();clearSketchDrawing();for(const item of readSketches()){if(hiddenSketches.has(item.id)||!componentVisible(item.component_id))continue;const start=sketchGroup.children.length;drawSketch(item,item.points,item.closed,item.circle,true);showRingRegions(item);for(const child of sketchGroup.children.slice(start))child.userData.browserSketch=item.id;}}
 document.addEventListener('studio-components-changed',()=>{for(const row of document.querySelectorAll('#cad-browser .studio-browser-row[data-kind=Body]'))ctx.setBodyVisible(row.dataset.itemId,!hiddenBodies.has(row.dataset.itemId)&&componentVisible(row.dataset.componentId));if(!document.querySelector('.studio-sketch-dialog'))drawVisibleSketches();});
 document.addEventListener('studio-browser-selected',e=>{ctx.setFaces([]);if(e.detail.kind!=='Sketch')for(const child of sketchGroup.children)if(child.material?.color)child.material.color.setHex(0x1689ce);});

 function openSketch(saved,chosenFace=null){
  const startingFace=chosenFace||ctx.getSelectedFace();
  const sketchComponent=saved?.component_id||activeComponent();
  document.dispatchEvent(new Event('studio-command-cancel'));
  document.dispatchEvent(new Event('studio-construction-close'));
  document.dispatchEvent(new Event('face-extrude-close'));
  document.dispatchEvent(new CustomEvent('cad-command',{detail:saved?'Edit Sketch':'Create Sketch'}));
  const dialog=el('section','');dialog.className='studio-sketch-dialog';
  const dock=document.querySelector('#cad-command-dock');
  panel.hidden=true;dock.append(dialog);
  const restoreSketchView=ctx.beginSketchView?.();
  const canvas=ctx.renderer.domElement;let camera=ctx.getCamera(),controls=ctx.getControls();
  const eye=camera.position.clone(),up=camera.up.clone(),target=controls.target.clone();
  const selection=ctx.getSelectionMode();let sketch=null,points=[],start=null,tool='Line',closed=false;
  const chooser=new THREE.Group();
  chooser.name='Sketch origin planes';
  const planeMeshes=[];
  function hideChooser(){
   controls.removeEventListener('change',sizeChooser);chooser.removeFromParent();
   chooser.traverse(item=>{item.geometry?.dispose();item.material?.dispose();});
   chooser.clear();planeMeshes.length=0;canvas.style.cursor='';
  }
  function pickPlane(event){
   const candidates=[...planeMeshes];
   ctx.scene.traverse(object=>{if(!object.isMesh||!object.userData.sketchPlaneFrame)return;for(let parent=object;parent;parent=parent.parent)if(!parent.visible)return;candidates.push(object);});
   if(!candidates.length)return null;
   ctx.scene.updateMatrixWorld(true);
   const rect=canvas.getBoundingClientRect();
   const cursor=new THREE.Vector2((event.clientX-rect.left)*2/rect.width-1,1-(event.clientY-rect.top)*2/rect.height);
   const ray=new THREE.Raycaster();ray.setFromCamera(cursor,ctx.getCamera());
   return ray.intersectObjects(candidates,false)[0]?.object;
  }
  function sizeChooser(){
   const view=ctx.getCamera();
   const depth=Math.abs(new THREE.Vector3().applyMatrix4(view.matrixWorldInverse).z);
   const height=view.isOrthographicCamera?(view.top-view.bottom)/view.zoom:2*depth*Math.tan(THREE.MathUtils.degToRad(view.fov/2))/view.zoom;
   chooser.scale.setScalar(Math.max(.001,height*100/Math.max(1,canvas.clientHeight)));
   chooser.updateMatrixWorld(true);
  }
  const ribbon=document.querySelector('.cad-ribbon');
  const sketchBar=el('div','');sketchBar.className='sketch-create-bar';
  const menu=el('div','');menu.className='sketch-create-menu';menu.hidden=true;
  const create=button('Create ▾',()=>toggleMenu(menu.hidden));
  create.setAttribute('aria-label','Sketch Create');create.setAttribute('aria-expanded','false');
  const tools=[
   ['Line'],['Midpoint Line'],['Rectangle',['2-Point Rectangle','Center Rectangle']],
   ['Circle'],['Arc'],['3-Point Arc'],['Polygon'],['Ellipse'],['Slot'],['Spline'],['Conic Curve'],
   ['Point'],['Text'],['Mirror'],['Circular Pattern'],['Rectangular Pattern'],
   ['Project / Include'],['Sketch Dimension']
  ];
  const supported=new Set(['Line','Midpoint Line','2-Point Rectangle','Center Rectangle','Circle','Arc','Polygon','3-Point Arc']);
  let hint=null;
  function toggleMenu(open){
   menu.hidden=!open;create.setAttribute('aria-expanded',String(open));
   if(!open)menu.querySelectorAll('details[open]').forEach(item=>item.open=false);
  }
  const sketchPast=[],sketchFuture=[];let externalSnapProfiles=[];
  const snapshot=()=>structuredClone({points,closed,circle,arc,start,arcEnd,readyForNext,tool,priorProfiles:sketch?.priorProfiles||[]});
  function syncSketchHistory(){dialog.canUndoSketch=sketchPast.length>0;dialog.canRedoSketch=sketchFuture.length>0;undo.disabled=!dialog.canUndoSketch;redo.disabled=!dialog.canRedoSketch;}
  function recordSketch(before){if(JSON.stringify(before)===JSON.stringify(snapshot()))return;sketchPast.push(before);sketchFuture.length=0;syncSketchHistory();}
  function travelSketch(redo=false){const from=redo?sketchFuture:sketchPast,to=redo?sketchPast:sketchFuture;if(!sketch||!from.length)return;to.push(snapshot());const state=from.pop();({points,closed,circle,arc,start,arcEnd,readyForNext,tool}=state);sketch.priorProfiles=state.priorProfiles;clearDimensions();drawSketch(sketch,points,closed,circle);if(hint)hint.textContent=toolHint();syncSketchHistory();}
  dialog.undoSketch=()=>travelSketch();dialog.redoSketch=()=>travelSketch(true);
  let readyForNext=false;

  function beginProfile(){
   if(points.length>=2)sketch.priorProfiles.push({points,closed,circle,arc});
   points=[];closed=false;circle=null;arc=null;start=null;arcEnd=null;
   readyForNext=false;clearDimensions();
  }
  function shapePlaced(){
   readyForNext=true;start=null;arcEnd=null;clearDimensions();
   drawSketch(sketch,points,closed,circle);
   hint.textContent=toolHint();
  }
  function chooseTool(next){
   toggleMenu(false);
   if(sketch)beginProfile();
   tool=next;
   if(sketch)drawSketch(sketch,points,closed,circle);
   if(hint)hint.textContent=toolHint();
  }
  function toolHint(){
   if(!tool)return 'Choose a sketch tool or finish the sketch.';
   if(tool==='3-Point Arc')return 'Click the start point of the arc.';
   if(tool==='Polygon')return 'Click the center, enter the radius to a corner, then Tab to the number of sides.';
   if(tool==='Arc')return 'Click the center, aim the starting radius, type its length, then Tab to the sweep angle.';
   if(tool==='Circle')return 'Click the center, then enter a diameter or click the rim.';
   if(tool==='Line')return 'Click successive points.';
   if(tool==='2-Point Rectangle')return 'Click two opposite corners.';
   if(tool==='Center Rectangle')return 'Click the center, then a corner.';
   return 'Click the midpoint, then one endpoint.';
  }
  function toolButton(label){
   const item=button(label,()=>chooseTool(label));
   if(!supported.has(label)){item.disabled=true;item.title='Unavailable in Studio';}
   return item;
  }
  for(const [label,variants] of tools){
   if(variants){const branch=el('details','');branch.append(el('summary',label));for(const variant of variants)branch.append(toolButton(variant));menu.append(branch);}
   else menu.append(toolButton(label));
  }
  const shortcuts=el('div','');shortcuts.className='sketch-create-shortcuts';
  shortcuts.append(button('Polygon',()=>chooseTool('Polygon')),button('Arc',()=>chooseTool('Arc')),button('3-Point Arc',()=>chooseTool('3-Point Arc')),button('Circle',()=>chooseTool('Circle')),button('Line',()=>chooseTool('Line')),button('Rectangle',()=>chooseTool('2-Point Rectangle')));
  sketchBar.append(shortcuts,create,menu);ribbon.append(sketchBar);ribbon.classList.add('editing-sketch');
  function dismissMenu(e){if(!sketchBar.contains(e.target))toggleMenu(false);}
  document.addEventListener('pointerdown',dismissMenu);
  let closeGrid=null,gridSpacing=0;
  const clean=()=>{
   document.removeEventListener('studio-camera-controls-changed',rebindSketchCamera);
   finishSketchForExtrude=null;controls.removeEventListener('change',showReferenceCenters);centerLayer.remove();
   canvas.removeEventListener('pointerleave',hideSnap);snapMark.remove();dimensionLayer.remove();document.removeEventListener('keydown',typeLength);closeGrid?.();
   canvas.removeEventListener('pointerdown',block,true);canvas.removeEventListener('pointerup',click,true);
   canvas.removeEventListener('pointermove',hover,true);document.removeEventListener('keydown',escape,true);
   document.removeEventListener('studio-command-cancel',clean);document.removeEventListener('studio-construction-close',clean);
   document.removeEventListener('pointerdown',dismissMenu);sketchBar.remove();ribbon.classList.remove('editing-sketch');hideChooser();dialog.dispatchEvent(new Event('studio-sketch-dispose'));dialog.remove();clearSketchDrawing();panel.hidden=false;
   camera.up.copy(up);camera.position.copy(eye);controls.target.copy(target);controls.update();restoreSketchView?.();ctx.setSelectionMode(selection);render();
  };
  document.addEventListener('studio-command-cancel',clean,{once:true});
  document.addEventListener('studio-construction-close',clean,{once:true});
  function escape(e){
   if(e.key!=='Escape'||!sketch)return;
   e.preventDefault();e.stopImmediatePropagation();
   if(!menu.hidden){toggleMenu(false);return;}
   if(dimensionLayer.contains(document.activeElement))document.activeElement.blur();
   start=null;tool=null;clearDimensions();
   if(points.length===1)points=[];
   readout.textContent='';
   hint.textContent='Choose a sketch tool or finish the sketch.';
   drawSketch(sketch,points,closed,circle);showRingRegions({...sketch,points,closed,circle,arc});
  }
  document.addEventListener('keydown',escape,true);
   function project(p){
    const v=new THREE.Vector3(...sketch.origin).addScaledVector(new THREE.Vector3(...sketch.x),p[0]).addScaledVector(new THREE.Vector3(...sketch.y),p[1]).project(ctx.getCamera());
    return [(v.x+1)*canvas.clientWidth/2,(1-v.y)*canvas.clientHeight/2];
   }
  function referenceCenters(){
   if(!sketch)return [];
   const result=[],origin=new THREE.Vector3(...sketch.origin);
   function add(world){const delta=new THREE.Vector3(...world).sub(origin),p=[sketch.x,sketch.y].map(axis=>delta.dot(new THREE.Vector3(...axis)));if(!result.some(q=>Math.hypot(p[0]-q[0],p[1]-q[1])<1e-5))result.push(p);}
   for(const reference of readSketches()){
    if(reference.id===saved?.id)continue;
    for(const profile of [...(reference.priorProfiles||[]),reference])if(profile.circle){const c=profile.circle.center;add(reference.origin.map((v,i)=>v+reference.x[i]*c[0]+reference.y[i]*c[1]));}
   }
   for(const circle of [...(loadedView?.circle_centers||[]),...(loadedView?.edges||[]).filter(e=>e.circle).map(e=>e.circle)])add(circle.center);
   return result;
  }
  function referenceLines(){
   const origin=new THREE.Vector3(...sketch.origin),x=new THREE.Vector3(...sketch.x),y=new THREE.Vector3(...sketch.y);
   const projectWorld=world=>{const d=new THREE.Vector3(...world).sub(origin);return [d.dot(x),d.dot(y)];};
   const result=[];
   for(const reference of readSketches()){
    if(reference.id===saved?.id||hiddenSketches.has(reference.id))continue;
    for(const profile of [...(reference.priorProfiles||[]),reference]){
     const vertices=(profile.points||[]).map(p=>projectWorld(reference.origin.map((v,i)=>v+reference.x[i]*p[0]+reference.y[i]*p[1])));
     result.push({points:vertices,closed:profile.closed||!!profile.circle,endpoints:profile.circle?[]:vertices});
    }
   }
   for(const edge of loadedView?.edges||[]){
    if(hiddenBodies.has(edge.body))continue;
    const vertices=(edge.points||[]).map(projectWorld);if(vertices.length<2)continue;
    const closed=Math.hypot(...vertices[0].map((v,i)=>v-vertices.at(-1)[i]))<1e-7;
    const midpoint=!closed&&edge.curve_type?.endsWith('_Line')?vertices[0].map((v,i)=>(v+vertices.at(-1)[i])/2):null;
    result.push({points:vertices,closed:false,endpoints:closed?[]:[vertices[0],vertices.at(-1)],midpoint});
   }
   // Curved surfaces have visible outlines that are not CAD topology edges.
   // Include the silhouette of the displayed mesh projected onto this plane.
   const silhouette=new Map(),normal=new THREE.Vector3(...sketch.normal);
   const vertexKey=p=>p.map(v=>Math.round(v*1e6)).join(',');
   for(const face of loadedView?.faces||[]){
    if(hiddenBodies.has(face.body))continue;
    if(face.descriptor?.kind==='PLANE'&&face.edge_ids?.length===4&&face.descriptor.center&&
       Math.abs(normal.dot(new THREE.Vector3(...face.normal)))>0.999999){
     result.push({points:[],endpoints:[],faceCenter:projectWorld(face.descriptor.center)});
    }
    for(const triangle of face.triangles||[]){
     const vertices=triangle.map(i=>face.positions[i]);if(vertices.some(p=>!p))continue;
     const a=new THREE.Vector3(...vertices[0]),b=new THREE.Vector3(...vertices[1]),c=new THREE.Vector3(...vertices[2]);
     const dot=b.sub(a).cross(c.sub(a)).normalize().dot(normal),sign=dot>1e-8?1:dot< -1e-8?-1:0;
     for(let i=0;i<3;i++){
      const v=vertices[i],w=vertices[(i+1)%3],key=face.body+':'+[vertexKey(v),vertexKey(w)].sort().join('|');
      let edge=silhouette.get(key);if(!edge){edge={points:[v,w],signs:new Set(),count:0};silhouette.set(key,edge);}edge.signs.add(sign);edge.count++;
     }
    }
   }
   for(const edge of silhouette.values())if(edge.signs.size>1||edge.count===1){
    const vertices=edge.points.map(projectWorld);if(Math.hypot(...vertices[0].map((v,i)=>v-vertices[1][i]))<1e-7)continue;
    result.push({points:vertices,closed:false,endpoints:[],silhouette:true});
   }
   return result;
  }
  function showReferenceCenters(){
   centerLayer.replaceChildren();if(!sketch)return;
   const r=canvas.getBoundingClientRect(),host=ctx.host.getBoundingClientRect();
   for(const center of referenceCenters()){
    const [x,y]=project(center);if(x<0||y<0||x>r.width||y>r.height)continue;
    const marker=el('span','');marker.className='sketch-reference-center';marker.setAttribute('aria-label','Projected circle center');marker.innerHTML='<span class="center-cross">+</span><span class="center-label">Center</span>';
    marker.style.left=(r.left-host.left+x)+'px';marker.style.top=(r.top-host.top+y)+'px';centerLayer.append(marker);
   }
  }
  function point(e){
   const r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();
   ray.setFromCamera(new THREE.Vector2(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height),camera);
   const origin=new THREE.Vector3(...sketch.origin),hit=ray.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(...sketch.normal),origin),new THREE.Vector3());
   if(!hit)return null;hit.sub(origin);
   const raw=[sketch.x,sketch.y].map(axis=>hit.dot(new THREE.Vector3(...axis)));
   snapMark.hidden=true;
   if((lockedLength||lockedAngle)&&tool!=='Line')return raw;
   const constraintBase=points.at(-1),constraintLength=Number(lengthBox.input.value)*(lengthUnit(ctx.getState().id)==='in'?25.4:1),constraintAngle=THREE.MathUtils.degToRad(Number(angleBox.input.value)),direction=[Math.cos(constraintAngle),Math.sin(constraintAngle)];
   const mouse=[e.clientX-r.left,e.clientY-r.top];
   let best=null,limit=12;
   function consider(candidate,kind){
    if(constraintBase){const dx=candidate[0]-constraintBase[0],dy=candidate[1]-constraintBase[1];if(lockedLength&&Math.abs(Math.hypot(dx,dy)-constraintLength)>1e-6)return;if(lockedAngle&&(Math.abs(dx*direction[1]-dy*direction[0])>1e-6||dx*direction[0]+dy*direction[1]<-1e-7))return;}
    const screen=project(candidate),distance=Math.hypot(screen[0]-mouse[0],screen[1]-mouse[1]);
    if(distance>limit)return;
    limit=distance;best={candidate,kind,screen};
   }
   for(const center of referenceCenters())consider(center,'Projected center');
   const profiles=[...sketch.priorProfiles,{points,closed,circle,arc},...externalSnapProfiles];
   for(const profile of profiles)if(profile.circle)consider(profile.circle.center,'Center');else for(const vertex of profile.endpoints||profile.points)consider(vertex,'Endpoint');
   for(const profile of externalSnapProfiles){
    if(profile.midpoint)consider(profile.midpoint,'Midpoint');
    if(profile.faceCenter)consider(profile.faceCenter,'Face center');
   }
   // Infer orthogonal directions without overriding explicit angle dimensions or endpoint snaps.
   if(!best&&tool==='Line'&&constraintBase&&!closed&&!lockedAngle){
    const dx=raw[0]-constraintBase[0],dy=raw[1]-constraintBase[1],radius=Math.hypot(dx,dy);
    const axes=[[1,0,'Horizontal'],[0,1,'Vertical']];
    if(points.length>1){const previous=points.at(-2),px=constraintBase[0]-previous[0],py=constraintBase[1]-previous[1],n=Math.hypot(px,py);if(n>1e-8)axes.push([-py/n,px/n,'Perpendicular']);}
    let angleBest=Infinity,rightAngle=null;
    if(radius>1e-8)for(const [x,y,label] of axes){const along=dx*x+dy*y,error=Math.asin(Math.min(1,Math.abs(dx*y-dy*x)/radius));if(error>Math.PI/36||error>=angleBest)continue;const length=lockedLength?Math.sign(along)*constraintLength:along;rightAngle={candidate:[constraintBase[0]+x*length,constraintBase[1]+y*length],kind:label};angleBest=error;}
    if(rightAngle){
     best={...rightAngle,screen:project(rightAngle.candidate)};
     // Keep the inferred direction and intersect it with reference geometry.
     const vx=rightAngle.candidate[0]-constraintBase[0],vy=rightAngle.candidate[1]-constraintBase[1],n=Math.hypot(vx,vy);
     if(n>1e-8){const ux=vx/n,uy=vy/n;
      const accept=p=>{if((p[0]-constraintBase[0])*ux+(p[1]-constraintBase[1])*uy>1e-7)consider(p,rightAngle.kind+' · On line');};
      for(const profile of profiles){
       if(profile.circle){const cx=constraintBase[0]-profile.circle.center[0],cy=constraintBase[1]-profile.circle.center[1],dot=cx*ux+cy*uy,d=dot*dot-cx*cx-cy*cy+(profile.circle.diameter/2)**2;if(d>=0)for(const t of [-dot-Math.sqrt(d),-dot+Math.sqrt(d)])accept([constraintBase[0]+t*ux,constraintBase[1]+t*uy]);continue;}
       const vertices=profile.points;
       for(let i=1;i<vertices.length+(profile.closed?1:0);i++){const a=vertices[i-1],b=vertices[i%vertices.length],dx=b[0]-a[0],dy=b[1]-a[1],cross=ux*dy-uy*dx;if(Math.abs(cross)<1e-10)continue;const ax=a[0]-constraintBase[0],ay=a[1]-constraintBase[1],u=(ax*uy-ay*ux)/cross;if(u>=-1e-8&&u<=1+1e-8)accept([a[0]+u*dx,a[1]+u*dy]);}
      }
     }
    }
   }
   if(!best){
    for(const profile of profiles){
     if(profile.circle&&!lockedLength&&!lockedAngle){
      const {center,diameter}=profile.circle,angle=Math.atan2(raw[1]-center[1],raw[0]-center[0]);
      consider([center[0]+diameter*Math.cos(angle)/2,center[1]+diameter*Math.sin(angle)/2],'On line');
      continue;
     }
     const vertices=profile.points;
     for(let i=1;i<vertices.length+(profile.closed?1:0);i++){
      const a=vertices[i-1],b=vertices[i%vertices.length],dx=b[0]-a[0],dy=b[1]-a[1];
      const squared=dx*dx+dy*dy;if(!squared)continue;
      const t=Math.max(0,Math.min(1,((raw[0]-a[0])*dx+(raw[1]-a[1])*dy)/squared));
      consider([a[0]+t*dx,a[1]+t*dy],'On line');
      if(constraintBase&&lockedAngle){const cross=direction[0]*dy-direction[1]*dx;if(Math.abs(cross)>1e-10){const ax=a[0]-constraintBase[0],ay=a[1]-constraintBase[1],u=(ax*direction[1]-ay*direction[0])/cross;if(u>=0&&u<=1)consider([a[0]+u*dx,a[1]+u*dy],'On line');}}
      if(constraintBase&&lockedLength){const ax=a[0]-constraintBase[0],ay=a[1]-constraintBase[1],b=2*(ax*dx+ay*dy),c=ax*ax+ay*ay-constraintLength*constraintLength,discriminant=b*b-4*squared*c;if(discriminant>=0)for(const u of [(-b+Math.sqrt(discriminant))/(2*squared),(-b-Math.sqrt(discriminant))/(2*squared)])if(u>=0&&u<=1)consider([a[0]+u*dx,a[1]+u*dy],'On line');}

     }
    }
   }
   if(!best&&gridSpacing)consider(raw.map(v=>Math.round(v/gridSpacing)*gridSpacing),'Grid intersection');
   if(!best)return raw;
   snapMark.setAttribute('aria-label',best.kind);snapMark.title=best.kind;snapMark.dataset.snapKind=best.kind;
   snapMark.style.left=best.screen[0]+'px';snapMark.style.top=best.screen[1]+'px';snapMark.hidden=false;
   return best.candidate;
  }
  let circle=saved?.circle||null,arc=saved?.arc||null;
  let pendingRadial=null,radialHeading=null;
  function polygonPoints({center,radius,heading,sides}){
   return Array.from({length:sides},(_,i)=>{
    const theta=heading+2*Math.PI*i/sides;
    return [center[0]+radius*Math.cos(theta),center[1]+radius*Math.sin(theta)];
   });
  }
  function radialTool(){return tool==='Arc'||tool==='Polygon';}
  function arcPoints(curve){
   const count=Math.max(2,Math.ceil(Math.abs(curve.sweep)/3));
   return Array.from({length:count+1},(_,i)=>{
    const theta=curve.heading+THREE.MathUtils.degToRad(curve.sweep*i/count);
    return [curve.center[0]+curve.radius*Math.cos(theta),curve.center[1]+curve.radius*Math.sin(theta)];
   });
  }
  let arcEnd=null;
  function throughArc(a,b,p){
   const bx=b[0]-a[0],by=b[1]-a[1],px=p[0]-a[0],py=p[1]-a[1];
   const cross=bx*py-by*px,bb=bx*bx+by*by,pp=px*px+py*py;
   if(Math.abs(cross)<=1e-10*Math.max(bb,pp))return null;
   const cx=(bb*py-pp*by)/(2*cross),cy=(bx*pp-px*bb)/(2*cross);
   const heading=Math.atan2(-cy,-cx);
   const turn=2*Math.PI,direction=cross>0?-1:1;
   function sweep(x,y){
    const delta=direction*(Math.atan2(y-cy,x-cx)-heading);
    return direction*THREE.MathUtils.radToDeg((delta%turn+turn)%turn);
   }
   const curve={center:[a[0]+cx,a[1]+cy],radius:Math.hypot(cx,cy),heading,sweep:sweep(bx,by)};
   const firstSweep=sweep(px,py);
   const first=arcPoints({...curve,sweep:firstSweep});
   const second=arcPoints({...curve,heading:heading+THREE.MathUtils.degToRad(firstSweep),sweep:curve.sweep-firstSweep});
   first[0]=a;first[first.length-1]=p;second[second.length-1]=b;
   return {curve,vertices:first.concat(second.slice(1))};
  }
  function rectangle(a,b){return [a,[b[0],a[1]],b,[a[0],b[1]]];}
  function twoPointProfile(a,b){
   if(tool==='Circle'){
    const radius=Math.hypot(b[0]-a[0],b[1]-a[1]);
    return Array.from({length:128},(_,i)=>{
     const angle=i*Math.PI/64;
     return [a[0]+radius*Math.cos(angle),a[1]+radius*Math.sin(angle)];
    });
   }
   const opposite=[2*a[0]-b[0],2*a[1]-b[1]];
   if(tool==='Midpoint Line')return [opposite,b];
   return rectangle(tool==='Center Rectangle'?opposite:a,b);
  }
  function block(e){if(e.button===0&&(sketch||pickPlane(e)))e.stopImmediatePropagation();}
  const dimensionLayer=el('div','');dimensionLayer.className='line-dimensions';dimensionLayer.hidden=true;
  const centerLayer=el('div','');centerLayer.className='sketch-reference-centers';ctx.host.append(centerLayer);controls.addEventListener('change',showReferenceCenters);
  const snapMark=el('span','');snapMark.className='sketch-snap-marker';snapMark.hidden=true;
  ctx.host.append(dimensionLayer,snapMark);
  const hideSnap=()=>{snapMark.hidden=true;};
  canvas.addEventListener('pointerleave',hideSnap);
  function rebindSketchCamera(){controls.removeEventListener('change',showReferenceCenters);controls.removeEventListener('change',sizeChooser);camera=ctx.getCamera();controls=ctx.getControls();controls.addEventListener('change',showReferenceCenters);if(!sketch)controls.addEventListener('change',sizeChooser);showReferenceCenters();hideSnap();}
  document.addEventListener('studio-camera-controls-changed',rebindSketchCamera);
  function dimensionField(name){
   const label=el('label',''),input=el('input',''),suffix=el('span','');
   input.type='text';input.inputMode='decimal';input.setAttribute('aria-label',name);
   label.append(input,suffix);dimensionLayer.append(label);return {label,input,suffix};
  }
  const lengthBox=dimensionField('Line length'),angleBox=dimensionField('Line angle');
  angleBox.suffix.textContent='°';
  let cursorPoint=null,lockedLength=false,lockedAngle=false;
  function clearDimensions(){
   pendingRadial=null;radialHeading=null;snapMark.hidden=true;dimensionLayer.hidden=true;cursorPoint=null;lockedLength=false;lockedAngle=false;
  }
  function updateLiveValue(input,value){
   if(input.value===value)return;
   input.value=value;
   if(document.activeElement===input)input.select();
  }
  function isRectangle(){return tool==='2-Point Rectangle'||tool==='Center Rectangle';}
  function previewEndpoint(end){
   if(radialTool()){
    const vertices=pendingRadial?(tool==='Arc'?arcPoints(pendingRadial):polygonPoints(pendingRadial)):[];
    drawSketch(sketch,vertices,tool==='Polygon');
   }
   else if(start)drawSketch(sketch,twoPointProfile(start,end),tool!=='Midpoint Line');
   else drawSketch(sketch,[...points,end],false);
  }
  function sketchDimensions(raw,pointer){
   const rect=isRectangle(),round=tool==='Circle',arcing=tool==='Arc',polygon=tool==='Polygon',base=rect||round||radialTool()?start:points.at(-1);
   if(!base||closed||(!rect&&!round&&!radialTool()&&tool!=='Line'))return raw;
   cursorPoint=raw;
   const dx=raw[0]-base[0],dy=raw[1]-base[1];
   const unit=lengthUnit(ctx.getState().id),factor=unit==='in'?25.4:1;
   const span=tool==='Center Rectangle'?2:1;
   const first=rect?Math.abs(dx)*span/factor:Math.hypot(dx,dy)*(round?2:1)/factor;
   const second=polygon?6:arcing?90:rect?Math.abs(dy)*span/factor:THREE.MathUtils.radToDeg(Math.atan2(dy,dx));
   lengthBox.input.setAttribute('aria-label',polygon?'Polygon radius':arcing?'Arc radius':round?'Circle diameter':rect?'Rectangle width':'Line length');
   angleBox.input.setAttribute('aria-label',polygon?'Polygon sides':arcing?'Arc sweep angle':rect?'Rectangle height':'Line angle');
   angleBox.label.style.display=round?'none':'';
   lengthBox.suffix.textContent=radialTool()?'R '+unit:round?'Ø '+unit:unit;angleBox.suffix.textContent=polygon?'sides':rect?unit:'°';
   if(!lockedLength)updateLiveValue(lengthBox.input,first.toFixed(3));
   if(!lockedAngle)updateLiveValue(angleBox.input,second.toFixed(polygon?0:rect?3:1));
   const u=lockedLength?Number(lengthBox.input.value):first,v=lockedAngle?Number(angleBox.input.value):second;
   if(radialTool())pendingRadial=null;
   if(polygon){
    const valid=Number.isInteger(v)&&v>=3&&v<=1000;
    angleBox.input.setCustomValidity(valid?'':'Enter a whole number from 3 to 1000.');
    if(!valid)return null;
   }else angleBox.input.setCustomValidity('');
   if(!Number.isFinite(u)||!Number.isFinite(v)||!lengthBox.input.value.trim()||!angleBox.input.value.trim()||u<0||(rect&&v<0))return null;
   let end=raw;
   if(polygon){
    const heading=radialHeading??Math.atan2(dy,dx),radius=u*factor;
    if(radius>0)pendingRadial={center:base,radius,heading,sides:v};
    end=[base[0]+radius*Math.cos(heading),base[1]+radius*Math.sin(heading)];
   }else if(arcing){
    const heading=radialHeading??Math.atan2(dy,dx);
    pendingRadial={center:base,radius:u*factor,heading,sweep:v};
    if(!u||!v||Math.abs(v)>=360)pendingRadial=null;
    const theta=heading+THREE.MathUtils.degToRad(v);
    end=[base[0]+u*factor*Math.cos(theta),base[1]+u*factor*Math.sin(theta)];
   }else if(lockedLength||lockedAngle){
    if(rect)end=[base[0]+(Math.sign(dx)||1)*u*factor/span,base[1]+(Math.sign(dy)||1)*v*factor/span];
    else{
     const radians=THREE.MathUtils.degToRad(v);
     const distance=u*factor/(round?2:1);
     end=[base[0]+distance*Math.cos(radians),base[1]+distance*Math.sin(radians)];
    }
   }
   const a=project(rect?twoPointProfile(base,end)[0]:base),b=project(end);
   function place(label,x,y){
    label.style.left=Math.max(2,Math.min(canvas.clientWidth-100,x))+'px';
    label.style.top=Math.max(2,Math.min(canvas.clientHeight-25,y))+'px';
    if(!pointer)return;
    const box=label.getBoundingClientRect();
    if(pointer.clientX>=box.left-3&&pointer.clientX<=box.right+3&&pointer.clientY>=box.top-3&&pointer.clientY<=box.bottom+3){
     const py=pointer.clientY-canvas.getBoundingClientRect().top;
     label.style.top=(py>box.height+12?py-box.height-10:py+10)+'px';
    }
   }
   dimensionLayer.hidden=false;
   const lineTool=tool==='Line'||tool==='Midpoint Line';
   let lengthTop=Math.min(a[1],b[1])-32;
   if(lineTool){
    lengthTop=Math.min(a[1],b[1])-lengthBox.label.offsetHeight-24;
    if(lengthTop<2)lengthTop=Math.max(a[1],b[1])+18;
   }
   place(lengthBox.label,(a[0]+b[0])/2-42,lengthTop);
   place(angleBox.label,rect?Math.max(a[0],b[0])+10:b[0]+10,rect?(a[1]+b[1])/2:Math.max(a[1],b[1])+7);
   return lockedLength||lockedAngle?end:raw;
  }
  for(const field of [lengthBox,angleBox]){
   field.input.onfocus=()=>{
    field.input.select();
    if(radialTool()&&field===angleBox&&pendingRadial){
     radialHeading=pendingRadial.heading;lockedLength=true;
    }
   };
   field.input.oninput=()=>{
    if(radialTool()&&radialHeading===null&&pendingRadial)radialHeading=pendingRadial.heading;
    hideSnap();if(field===lengthBox)lockedLength=true;else lockedAngle=true;
    const end=cursorPoint&&sketchDimensions(cursorPoint);if(end)previewEndpoint(end);
   };
   field.input.onkeydown=e=>{
    if(e.key==='Tab'&&tool!=='Circle'){e.preventDefault();(field===lengthBox?angleBox:lengthBox).input.focus();return;}
    if(e.key!=='Enter')return;
    e.preventDefault();e.stopPropagation();
    const end=cursorPoint&&sketchDimensions(cursorPoint);
    if(tool==='Polygon'&&!angleBox.input.reportValidity())return;
    if(!end||Number(lengthBox.input.value)<=0)return;
    if(isRectangle()&&Number(angleBox.input.value)<=0)return;
    field.input.blur();commitPoint(end);
   };
  }
  function typeLength(e){
   if(dimensionLayer.hidden||e.ctrlKey||e.altKey||e.metaKey||e.target.closest('input,textarea,select,button'))return;
   if(e.key==='Tab'||/^[0-9.]$/.test(e.key)){
    e.preventDefault();lengthBox.input.focus();lengthBox.input.select();
    if(e.key!=='Tab'){lengthBox.input.value=e.key;lengthBox.input.dispatchEvent(new Event('input'));}
   }
  }
  document.addEventListener('keydown',typeLength);
  const readout=el('output','');readout.setAttribute('aria-label','Sketch coordinates');
  function hover(e){if(!sketch){
   const hit=pickPlane(e);canvas.style.cursor=hit?'pointer':'';
   for(const mesh of planeMeshes)mesh.material.opacity=mesh===hit?.5:.26;
   return;
  }if(!tool)return;
   if(readyForNext){point(e);return;}
   if(closed)return;
   const p=point(e);if(!p)return;
   const unit=lengthUnit(ctx.getState().id),format=v=>(unit==='in'?v/25.4:v).toFixed(unit==='in'?3:2);
   const from=start||points.at(-1);
   readout.textContent='X '+format(p[0])+'   Y '+format(p[1])+' '+unit+(from?'   Distance '+format(Math.hypot(p[0]-from[0],p[1]-from[1]))+' '+unit:'');
   if(tool==='3-Point Arc'&&start){
    const result=arcEnd&&throughArc(start,arcEnd,p);
    drawSketch(sketch,result?.vertices||[start,arcEnd||p],false);return;
   }
   if(start||points.length){
    const beginEntry=dimensionLayer.hidden;
    if(beginEntry&&p.every((v,i)=>v===(start||points.at(-1))[i]))return;
    const end=sketchDimensions(p,e);
    if(end)previewEndpoint(end);
    if(beginEntry&&!dimensionLayer.hidden)lengthBox.input.focus({preventScroll:true});
   }
  }
  function click(e){if(e.button!==0)return;
   if(!sketch){const hit=pickPlane(e);if(hit){e.stopImmediatePropagation();enter(hit.userData.sketchPlaneFrame||hit.userData.frame);}return;}
   e.stopImmediatePropagation();if(!tool||(closed&&!readyForNext))return;
   const raw=point(e);if(!raw)return;
   if(readyForNext)beginProfile();
   const p=sketchDimensions(raw);if(!p)return;
   commitPoint(p);
  }
  function commitPoint(p){const before=snapshot();commitSketchPoint(p);recordSketch(before);}
  function commitSketchPoint(p){
   if(tool==='3-Point Arc'){
    if(!start){start=p;arcEnd=null;hint.textContent='Click the end point of the arc.';return;}
    if(!arcEnd){
     if(Math.hypot(p[0]-start[0],p[1]-start[1])<1e-9)return;
     arcEnd=p;hint.textContent='Click a third point on the curve.';return;
    }
    const result=throughArc(start,arcEnd,p);
    if(!result){hint.textContent='Move the third point off the straight line between the endpoints.';return;}
    arc=result.curve;points=result.vertices;closed=false;
    shapePlaced();return;
   }
   if(radialTool()){
    if(!start){
     start=p;sketchDimensions(p);lengthBox.input.focus({preventScroll:true});return;
    }
    if(!pendingRadial)return;
    closed=tool==='Polygon';
    if(closed)points=polygonPoints(pendingRadial);
    else{arc=pendingRadial;points=arcPoints(arc);}
    shapePlaced();return;
   }
   const exact=lockedLength||lockedAngle;
   const typedDiameter=tool==='Circle'&&lockedLength?Number(lengthBox.input.value)*(lengthUnit(ctx.getState().id)==='in'?25.4:1):null;
   clearDimensions();
   if(tool!=='Line'){if(!start){start=p;return;}if(!isRectangle()?start.every((v,i)=>v===p[i]):start[0]===p[0]||start[1]===p[1])return;points=twoPointProfile(start,p);
    if(tool==='Circle')circle={center:start,diameter:typedDiameter??2*Math.hypot(p[0]-start[0],p[1]-start[1])};
    closed=tool!=='Midpoint Line';shapePlaced();return;}
   else if(!exact&&points.length>=3&&p.every((v,i)=>Math.abs(v-points[0][i])<1e-9)){closed=true;shapePlaced();return;}
   else if(!points.length||points.at(-1).some((v,i)=>Math.abs(v-p[i])>1e-9))points.push(p);
   drawSketch(sketch,points,closed,circle);
  }
  canvas.addEventListener('pointerdown',block,true);canvas.addEventListener('pointerup',click,true);canvas.addEventListener('pointermove',hover,true);
  function enter(frame){
   hideChooser();
   ctx.setFaces([]);ctx.setEdges([]);ctx.hideFaceHighlights();
   if(saved)tool=null;
   sketch={...frame,priorProfiles:structuredClone(saved?.priorProfiles||[])};points=structuredClone(saved?.points||[]);closed=!!saved?.closed;
   externalSnapProfiles=referenceLines();
   const origin=new THREE.Vector3(...frame.origin),distance=eye.distanceTo(target);
   // Clear any residual orbit motion before aligning the sketch exactly.
   const damping=controls.enableDamping;controls.enableDamping=false;controls.update();
   controls.target.copy(origin);camera.position.copy(origin).addScaledVector(new THREE.Vector3(...frame.normal).normalize(),Math.max(distance,1));
   camera.up.set(...frame.y);camera.lookAt(origin);controls.update();camera.updateMatrixWorld(true);controls.enableDamping=damping;
   closeGrid=sketchGrid(ctx,frame,step=>{gridSpacing=step;showReferenceCenters();},pointer=>{
    if(pointer.overCanvas)hover(pointer);
    else if(cursorPoint)sketchDimensions(cursorPoint);
   });
   dialog.replaceChildren();
   const name=el('input','');name.value=saved?.name||'Sketch '+(readSketches().length+1);name.setAttribute('aria-label','Sketch name');dialog.append(name);
   const status=el('p',toolHint());hint=status;dialog.append(status,readout);
   dialog.append(button('Undo point',()=>travelSketch()),button('Close profile',()=>{if(points.length>=3){const before=snapshot();closed=true;shapePlaced();recordSketch(before);}}));syncSketchHistory();
   const extrudeRing=button('Extrude selected area',()=>{
    const operation=selectedRing?.userData.extrusion;
    if(operation){finish.click();clearSketchDrawing();edit=null;editor(operation);}
   });
   function onRingSelected(){extrudeRing.hidden=false;status.textContent='Sketch area selected.';}
   document.addEventListener('studio-ring-selected',onRingSelected);
   dialog.addEventListener('studio-sketch-dispose',()=>document.removeEventListener('studio-ring-selected',onRingSelected),{once:true});
   extrudeRing.dataset.ringAction='';extrudeRing.hidden=true;dialog.append(extrudeRing);
   const finish=button('Finish Sketch',()=>{
    if(points.length<2 && sketch.priorProfiles.length){
     const previous=sketch.priorProfiles.pop();points=previous.points;closed=previous.closed;circle=previous.circle||null;arc=previous.arc||null;
    }
    if(points.length<2){status.textContent='Draw at least one line.';return;}
    const items=readSketches(),item={...sketch,component_id:sketchComponent,id:saved?.id||uid(),name:name.value.trim()||'Sketch',points,closed,circle,arc};
    const index=items.findIndex(v=>v.id===item.id);if(index<0)items.push(item);else items[index]=item;
    localStorage.setItem(sketchKey(),JSON.stringify(items));hiddenSketches.delete(item.id);document.dispatchEvent(new Event('studio-manual-close'));listSketches();drawSketch(item,item.points,item.closed,item.circle);showRingRegions(item);
   });dialog.append(finish);finishSketchForExtrude=()=>finish.click();
   if(saved?.closed)dialog.append(button('Extrude profile',()=>{
    if(selectedRing){extrudeRing.click();return;}
    if(!closed)return;
    const rotation=new THREE.Euler().setFromRotationMatrix(new THREE.Matrix4().makeBasis(...[frame.x,frame.y,frame.normal].map(v=>new THREE.Vector3(...v))),'ZYX');
    const profile=circle?{profile:'circle',width:circle.diameter,origin:frame.origin.map((v,i)=>v+frame.x[i]*circle.center[0]+frame.y[i]*circle.center[1])}:{profile:'polygon',points,origin:frame.origin};
    clean();edit=null;editor({type:'extrude',...profile,rotation:[rotation.x,rotation.y,rotation.z].map(THREE.MathUtils.radToDeg)});
   }));
   drawSketch(sketch,points,closed,circle);if(saved)showRingRegions({...sketch,points,closed,circle,arc});
  }
  function useFace(f=ctx.getSelectedFace()){const normal=f?.normal||f?.sketch_normal;if(!normal||!f.point)return false;
   const n=new THREE.Vector3(...normal).normalize();
   // Use model-up, not a rolled perspective camera, to define the sketch axes.
   const viewDirection=camera.getWorldDirection(new THREE.Vector3()).negate();if(n.dot(viewDirection)<0)n.negate();
   const y=new THREE.Vector3(...(Math.abs(n.z)>.99?[0,1,0]:[0,0,1]));y.addScaledVector(n,-y.dot(n)).normalize();
   const x=y.clone().cross(n).normalize();
   enter({origin:f.sketch_point||f.point,x:x.toArray(),y:y.toArray(),normal:n.toArray(),support_face:f.face,support_body:f.body,tangent:!f.normal});if(!f.normal)ctx.notice('Sketching on a tangent plane at the selected point on the curved face.');return true;}
  if(saved){enter(saved);return;}
  ctx.selectFaces();if(useFace(startingFace))return;
  const selectSketchFace=e=>{if(!sketch)useFace(e.detail);};
  document.addEventListener('cad-face-selected',selectSketchFace);
  dialog.addEventListener('studio-sketch-dispose',()=>document.removeEventListener('cad-face-selected',selectSketchFace),{once:true});
  dialog.append(el('p','Choose an origin plane, a visible construction plane, or a model face. Curved faces use a tangent plane.'));
  for(const [label,x,y,n] of [['XY',[1,0,0],[0,1,0],[0,0,1]],['XZ',[1,0,0],[0,0,1],[0,-1,0]],['YZ',[0,1,0],[0,0,1],[1,0,0]]]){
   const frame={origin:[0,0,0],x,y,normal:n};
   const geometry=new THREE.PlaneGeometry(.86,.86);geometry.translate(.53,.53,0);
   const mesh=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:0xffad32,transparent:true,opacity:.26,side:THREE.DoubleSide,depthWrite:false}));
   mesh.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(...[x,y,n].map(v=>new THREE.Vector3(...v))));
   mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry),new THREE.LineBasicMaterial({color:0xffb750})));
   mesh.name=label;mesh.userData.frame=frame;planeMeshes.push(mesh);chooser.add(mesh);
   dialog.append(button(label,()=>enter(frame)));
  }
  for(const [axis,color] of [[[1,0,0],0xe55342],[[0,1,0],0x38af43],[[0,0,1],0x4141ea]]){
   chooser.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(),new THREE.Vector3(...axis)]),new THREE.LineBasicMaterial({color})));
  }
  ctx.scene.add(chooser);sizeChooser();
  controls.addEventListener('change',sizeChooser);

  dialog.append(button('Use selected face',()=>{if(!useFace())ctx.notice('Select a model face first.',true);}));
 }
 return {render,setView,listSketches,deleteFeature,openParameters,prepareCommand:type=>{if(type==='sketch')preparedSketchFace=ctx.getSelectedFace();if(type==='extrude'&&finishSketchForExtrude){preparedExtrude=selectedRing?.userData.extrusion||null;finishSketchForExtrude();}},usePlane:frame=>{activePlane=frame;if(!inputs.plane){edit=null;kind.value='extrude';editor();}inputs.plane.value='XY';for(let i=0;i<3;i++){inputs['origin'+i].value=frame.origin[i];inputs['rotation'+i].value=frame.rotation[i];}document.dispatchEvent(new CustomEvent('cad-command',{detail:'Sketch on construction plane'}));},ui:{panel,inspector,history,bodies,undo,redo,keep,reject},getOperations:()=>structuredClone(draft),command:type=>{edit=null;if(type==='extrude'){sketchGroup.visible=true;for(const mesh of ringTargets)mesh.visible=true;}if(type==='extrude'&&preparedExtrude){const operation=preparedExtrude;preparedExtrude=null;clearSketchDrawing();editor(operation);return;}if(type==='extrude'&&ringTargets.length&&!selectedRing&&ringProject===ctx.getState().id){awaitingExtrudeArea=true;form.replaceChildren(el('p','Click a closed sketch area, then type the extrusion distance and press Enter.'));document.dispatchEvent(new CustomEvent('cad-command',{detail:'Extrude · select sketch area'}));ctx.notice('Click the sketch area to extrude.');render();return;}if(type==='extrude'&&selectedRing&&ringProject===ctx.getState().id){const operation=selectedRing.userData.extrusion;clearSketchDrawing();editor(operation);return;}if(type==='sketch'){const face=preparedSketchFace;preparedSketchFace=null;openSketch(undefined,face);return;}else if(type==='extrude'&&ctx.getState()?.current)type='face_extrude';kind.value=type;editor();},edit:id=>{const op=draft.find(o=>o.id===id);if(op)beginEdit(op);},featureAction:(id,index)=>{const n=draft.findIndex(o=>o.id===id);history.children[n]?.querySelectorAll('button')[index]?.click();},open:()=>{panel.open=true;document.dispatchEvent(new CustomEvent('cad-command',{detail:kind.options[kind.selectedIndex].text}));if(!document.body.classList.contains('cad-desktop'))panel.scrollIntoView({behavior:'smooth',block:'start'});}};
}
