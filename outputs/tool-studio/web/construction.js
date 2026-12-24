import {attachParameterSuggestions,bindDimension,dimensionText,dimensionExpressions} from '/dimension-expression.js';
import {browserRow,browserHistory,activeComponent,componentVisible} from '/command-session.js';
import {freeMoveGizmo} from '/free-move-gizmo.js';
import * as THREE from 'three';

const labels={ucs:'User Coordinate System (UCS)',offset:'Offset Plane',angle:'Plane at Angle',tangent:'Tangent Plane',midplane:'Midplane'};

const vector=a=>new THREE.Vector3(...a);

const world={XY:{origin:[0,0,0],x:[1,0,0],y:[0,1,0],normal:[0,0,1]},XZ:{origin:[0,0,0],x:[1,0,0],y:[0,0,1],normal:[0,-1,0]},YZ:{origin:[0,0,0],x:[0,1,0],y:[0,0,1],normal:[1,0,0]}};

export function installConstruction(ctx){

 const make=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};

 const button=(text,fn)=>{const b=make('button',text);b.type='button';b.onclick=()=>['Cancel','×'].includes(text)?fn():run(fn);return b;};

 let key=null,doc={version:0,references:[],active:null},draft=null,pending=null,disposed=false,loading=0,busy=false,previewTimer=null,editorVersion=0,previewVersion=0,queuePreview=()=>{},axisSignature='',previousSelectionMode=null,ucsGizmo=null;

 const root=make('div');root.className='construction-tools';root.setAttribute('aria-label','Construction tools');

 const toggle=button('Construct ▾',()=>{panel.hidden=!panel.hidden;menu.hidden=false;});toggle.disabled=true;root.append(toggle);

 const panel=make('section');panel.className='construction-panel';panel.hidden=true;const heading=make('div');heading.className='construction-heading';heading.append(make('strong','Construction'),button('×',()=>finish()));panel.append(heading);

 const menu=make('div');menu.className='construction-menu';for(const [kind,label]of Object.entries(labels))menu.append(button(label,()=>begin(kind)));

 const form=make('div');form.className='construction-form';const list=make('div');list.className='construction-list';const status=make('p');status.className='construction-status';status.setAttribute('role','status');const help=make('p','References save with this design. Face picking uses STEP models; picked faces keep their saved positions.');help.className='construction-help';panel.append(menu,form,list,help,status);root.append(panel);ctx.host.append(root);

 const inRibbon=ctx.host.id==='viewer'&&!!document.querySelector('.cad-ribbon');

 if(inRibbon){toggle.hidden=true;root.classList.add('construction-from-ribbon');const tree=make('details');tree.className='construction-tree';tree.open=true;tree.append(make('summary','Construction'),list);document.querySelector('#cad-browser').append(tree);}

 function openFromRibbon(){if(!inRibbon)return;if(draft)finish();panel.classList.remove('construction-command');heading.hidden=true;form.hidden=true;help.hidden=true;status.hidden=true;const anchor=document.querySelector('.cad-ribbon button[title="Construct ▾"]');if(anchor){const r=anchor.getBoundingClientRect();panel.style.left=Math.max(8,Math.min(r.left,innerWidth-330))+'px';panel.style.top=document.querySelector('.cad-ribbon').getBoundingClientRect().bottom+'px';}panel.hidden=!panel.hidden;menu.hidden=false;if(!panel.hidden&&!key)message('Wait for the current model preview to finish before adding references.');}

 document.addEventListener('studio-open-construct',openFromRibbon);document.addEventListener('cad-command',finish);document.addEventListener('studio-construction-close',finish);const dismiss=e=>{if(!draft&&!root.contains(e.target)&&!e.target.closest('.cad-command'))panel.hidden=true;};document.addEventListener('pointerdown',dismiss);

 function finish(){ucsGizmo?.dispose();ucsGizmo=null;document.dispatchEvent(new Event('studio-angle-close'));busy=false;if(previousSelectionMode!==null){ctx.setSelectionMode?.(previousSelectionMode);previousSelectionMode=null;}++editorVersion;++previewVersion;clearTimeout(previewTimer);cancelPick();document.dispatchEvent(new Event('studio-distance-close'));draft=null;axisSignature='';queuePreview=()=>{};form.replaceChildren();panel.hidden=true;renderGeometry(doc.references);}

 async function begin(kind){if(!key)throw Error('Finish reviewing the current model preview first');finish();document.dispatchEvent(new Event('studio-manual-close'));document.dispatchEvent(new Event('face-extrude-close'));const selection=ctx.getSelection?.();const params={};if(selection?.normal&&['offset','angle'].includes(kind))params.base={origin:selection.point,normal:selection.normal};if(kind==='angle')delete params.base;if(selection?.normal&&kind==='midplane')params.first={origin:selection.point,normal:selection.normal};editor({id:crypto.randomUUID(),component_id:activeComponent(),type:kind,name:labels[kind],params,visible:true});}

 const group=new THREE.Group();group.name='Construction references';ctx.scene.add(group);
 const originGroup=new THREE.Group();originGroup.name='Origin references';ctx.scene.add(originGroup);const originVisibility=new Set();
 function originDisplayScale(camera=ctx.getCamera()){const height=ctx.renderer.domElement.clientHeight||1,depth=Math.abs(new THREE.Vector3().applyMatrix4(camera.matrixWorldInverse).z);const units=camera.isOrthographicCamera?(camera.top-camera.bottom)/(camera.zoom*height):2*depth*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))/(camera.zoom*height);return Math.max(1e-8,110*units);}
 function originPlaneSelection(id){const size=originDisplayScale();return {...world[id],surface:'PLANE',origin_entity:id,display_bounds:[[size/8,size/8],[size,size]]};}
 const temporaryOriginPlanes=()=>draft?.type==='offset'&&pending?.mode==='plane';
 function drawOrigin(){for(const child of [...originGroup.children]){child.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});originGroup.remove(child);}const size=1;
  for(const id of new Set([...originVisibility,...(temporaryOriginPlanes()?['XY','XZ','YZ']:[])])){let item;if(id==='O'){item=new THREE.Points(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3()]),new THREE.PointsMaterial({color:0xf2a53c,size:7,sizeAttenuation:false,depthTest:false}));}
   else if(id.length===1){const v=new THREE.Vector3(...[...'XYZ'].map(a=>a===id?1:0));item=new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(),v.clone().multiplyScalar(size)]),new THREE.LineBasicMaterial({color:{X:0xdc4b40,Y:0x32934d,Z:0x397bd8}[id],transparent:true,opacity:.8}));}
   else{const f=world[id];item=new THREE.Mesh(new THREE.PlaneGeometry(size*7/8,size*7/8),new THREE.MeshBasicMaterial({color:0xe7a233,transparent:true,opacity:.16,side:THREE.DoubleSide,depthWrite:false,depthTest:!temporaryOriginPlanes()}));item.geometry.translate(size*9/16,size*9/16,0);item.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(vector(f.x),vector(f.y),vector(f.normal)));item.add(new THREE.LineSegments(new THREE.EdgesGeometry(item.geometry),new THREE.LineBasicMaterial({color:0xe7a233,depthTest:!temporaryOriginPlanes()})));}item.userData.originEntity=id;
   item.onBeforeRender=(_renderer,_scene,camera)=>{item.scale.setScalar(originDisplayScale(camera));item.updateMatrixWorld(true);};originGroup.add(item);
  }ctx.paint();
 }
 const originVisibilityChanged=e=>{if(!['O','X','Y','Z','XY','XZ','YZ'].includes(e.detail?.id))return;if(e.detail.visible)originVisibility.add(e.detail.id);else originVisibility.delete(e.detail.id);drawOrigin();};document.addEventListener('cad-origin-visibility',originVisibilityChanged);
 const originPicked=e=>{if(!pending)return;const id=e.detail?.id,task=pending;let value;
  if(task.mode==='axis'&&['X','Y','Z'].includes(id))value={direction:[...'XYZ'].map(a=>a===id?1:0)};
  else if(task.mode==='ucs_snap'&&id==='O')value={...world.XY,kind:'origin',label:'Origin'};
  else if(['point','vertex'].includes(task.mode)&&id==='O')value=[0,0,0];
  else if(['plane','surface'].includes(task.mode)&&world[id])value=originPlaneSelection(id);
  if(value===undefined){message('Choose an origin entity supported by this selection.');return;}
  try{task.handler(value);cancelPick();queuePreview();}catch(error){message(error.message);}
 };document.addEventListener('cad-origin-selected',originPicked);


 const token=()=>document.querySelector('meta[name="design-session"]').content;

 async function request(action,extra){const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':token()},body:JSON.stringify({action,key,...extra})});const d=await r.json();if(!r.ok)throw Error(d.error||'Construction operation failed');return d;}

 const snapPreview=ucsSnapPreview({ctx,isActive:()=>pending?.mode==='ucs_snap',epoch:()=>editorVersion,resolve:hit=>request('construction_surface',{point:hit.point.toArray(),face:hit.object.userData.face,face_kind:hit.object.userData.descriptor?.kind,ucs:true})});

 async function run(fn){if(busy)return;try{await fn();}catch(e){status.textContent=e.message;status.classList.add('error');}}

 function message(text){status.textContent=text;status.classList.remove('error');}

 function clearGeometry(){for(const child of [...group.children]){child.traverse(o=>{o.geometry?.dispose();if(Array.isArray(o.material))o.material.forEach(m=>m.dispose());else o.material?.dispose();});group.remove(child);}}

 document.addEventListener('studio-components-changed',()=>renderGeometry(doc.references));
 let browserReference=null;
 document.addEventListener('studio-browser-selected',e=>{browserReference=e.detail.kind==='Construction'?e.detail.id:null;renderGeometry(doc.references);});
 function renderGeometry(refs){if(disposed)return;clearGeometry();const b=ctx.getBounds?.();const size=b?Math.max(b[3]-b[0],b[4]-b[1],b[5]-b[2],20)*1.2:100;

  for(const ref of refs){if(!ref.visible||!componentVisible(ref.component_id))continue;const f=ref.frame;if(!f)continue;const origin=vector(f.origin),color=browserReference===ref.id?0x1689ce:doc.active?.split(':')[0]===ref.id?0x139b7a:0xe7a233;

   if(ref.type==='ucs'){for(const [axis,c]of [['x',0xdc4b40],['y',0x32934d],['normal',0x397bd8]])group.add(new THREE.ArrowHelper(vector(f[axis]),origin,size*.45,c,size*.07,size*.035));}

   else{const bounds=ref.display_bounds||[[-size/2,-size/2],[size/2,size/2]],geometry=new THREE.PlaneGeometry(bounds[1][0]-bounds[0][0],bounds[1][1]-bounds[0][1]);geometry.translate((bounds[0][0]+bounds[1][0])/2,(bounds[0][1]+bounds[1][1])/2,0);const plane=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color,transparent:true,opacity:.16,side:THREE.DoubleSide,depthWrite:false}));plane.userData.constructionReference=ref.id;plane.userData.sketchPlaneFrame=structuredClone(f);plane.position.copy(origin);plane.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(vector(f.x),vector(f.y),vector(f.normal)));const edges=new THREE.LineSegments(new THREE.EdgesGeometry(plane.geometry),new THREE.LineBasicMaterial({color,transparent:true,opacity:.9}));plane.add(edges);group.add(plane);}

  }ctx.paint();

 }

 function resolved(id){if(world[id])return world[id];const [base,plane]=id.split(':');const r=doc.references.find(x=>x.id===base);if(!r)return null;const f=r.frame;if(!plane||plane==='XY')return f;if(plane==='XZ')return {...f,y:f.normal,normal:f.y.map(x=>-x)};return {...f,x:f.y,y:f.normal,normal:f.x};}

 function options(){const out=Object.keys(world).map(x=>[x,'World '+x]);for(const r of doc.references){if(r.id===draft?.id)break;if(r.type==='ucs')for(const axis of ['XY','XZ','YZ'])out.push([r.id+':'+axis,r.name+' · '+axis]);else out.push([r.id,r.name]);}return out;}

 function use(id){if(pending&&['plane','surface'].includes(pending.mode)){pending.handler(id);cancelPick();queuePreview();return Promise.resolve();}return persist(doc.references,id).then(()=>{const f=resolved(id);if(ctx.usePlane&&f)ctx.usePlane(f,id);message(ctx.usePlane?'Sketch plane selected.':'Active construction plane selected.');});}

 const planeVisibility=make('button');
 planeVisibility.type='button';
 planeVisibility.hidden=true;
 root.insertBefore(planeVisibility,panel);
 let changingVisibility=false;
 function syncPlaneVisibility(){
  const planes=doc.references.filter(ref=>ref.type!=='ucs');
  planeVisibility.hidden=!key||!planes.length;
  planeVisibility.disabled=changingVisibility;
  planeVisibility.textContent=planes.some(ref=>ref.visible)?'Hide planes':'Show planes';
  planeVisibility.title='Toggle saved construction planes in this design';
 }
 planeVisibility.onclick=async()=>{
  if(changingVisibility||!key)return;
  changingVisibility=true;
  const visible=!doc.references.some(ref=>ref.type!=='ucs'&&ref.visible);
  syncPlaneVisibility();
  try{
   await persist(doc.references.map(ref=>ref.type==='ucs'?ref:{...ref,visible}));
   if(draft){if(doc.references.some(ref=>ref.id===draft.id)&&draft.type!=='ucs')draft.visible=visible;queuePreview();}
  }catch(error){planeVisibility.title=error.message;message(error.message);}
  finally{changingVisibility=false;syncPlaneVisibility();}
 };
 function renderList(){syncPlaneVisibility();document.querySelectorAll('#cad-browser .studio-browser-row[data-kind=Construction]').forEach(row=>row.remove());list.replaceChildren();if(!doc.references.length)list.append(make('p','No construction references yet.'));

  for(const r of doc.references){
    const change=async(refs,active=doc.active)=>{const before=structuredClone(doc.references),oldActive=doc.active;await browserHistory.perform(()=>persist(before,oldActive),()=>persist(refs,active));};
    const planes=r.type==='ucs'?['XY','XZ','YZ']:[null];
    const row=browserRow({kind:'Construction',id:r.id,name:r.name,visible:r.visible,onVisibility:visible=>persist(doc.references.map(x=>x.id===r.id?{...x,visible}:x)),onSelect:()=>{if(pending&&['plane','surface'].includes(pending.mode)&&r.type!=='ucs')use(r.id);},onRename:name=>change(doc.references.map(x=>x.id===r.id?{...x,name}:x)),onDelete:()=>change(doc.references.filter(x=>x.id!==r.id),doc.active?.split(':')[0]===r.id?null:doc.active),actions:[{label:'Edit plane',run:()=>editor(structuredClone(r))},...planes.map(p=>({label:'Sketch on '+(p||'plane'),run:()=>use(r.id+(p?':'+p:''))}))],onError:e=>message(e.message)});row.dataset.componentId=r.component_id||'component-1';list.append(row);


  }

 }

 async function persist(refs=doc.references,active=doc.active){const scope=key;const result=await request('construction_save',{version:doc.version,references:refs,active});if(disposed||key!==scope)return result;doc=result;renderList();renderGeometry(doc.references);return result;}

 function cancelPick(){snapPreview.clear();if(pending){ctx.getControls().enabled=pending.wasEnabled;pending=null;drawOrigin();}ctx.renderer.domElement.style.cursor='';}

 function pick(label,handler,mode='point'){cancelPick();pending={handler,mode,wasEnabled:ctx.getControls().enabled};drawOrigin();ctx.renderer.domElement.style.cursor='crosshair';message(label+' — click the model. Escape cancels.');}

 function pickOrigin(e,rect,ray,mode,solidHit){
  const camera=ctx.getCamera(),screen=p=>{const v=p.clone().project(camera);return new THREE.Vector2(rect.left+(v.x+1)*rect.width/2,rect.top+(1-v.y)*rect.height/2);},mouse=new THREE.Vector2(e.clientX,e.clientY),candidates=[];
  for(const o of originGroup.children){const id=o.userData.originEntity;if(!o.visible)continue;let point;
   if(id==='O'&&['ucs_snap','point','vertex'].includes(mode)){point=new THREE.Vector3();if(screen(point).distanceTo(mouse)>7)continue;}
   else if(id.length===1&&id!=='O'&&mode==='axis'){const a=new THREE.Vector3(),b=new THREE.Vector3(...[...'XYZ'].map(v=>v===id?1:0)).applyMatrix4(o.matrixWorld),sa=screen(a),sb=screen(b),ab=sb.clone().sub(sa),t=Math.max(0,Math.min(1,mouse.clone().sub(sa).dot(ab)/Math.max(ab.lengthSq(),1e-12)));if(sa.clone().addScaledVector(ab,t).distanceTo(mouse)>6)continue;point=a.lerp(b,t);}
   else if(id.length===2&&['plane','surface'].includes(mode)){const hit=ray.intersectObject(o,false)[0];if(!hit)continue;point=hit.point;}
   else continue;
   const depth=point.clone().sub(ray.ray.origin).dot(ray.ray.direction);if(depth<0||solidHit&&!temporaryOriginPlanes()&&depth>solidHit.distance+1e-5)continue;candidates.push({id,depth});
  }return candidates.sort((a,b)=>a.depth-b.depth)[0]?.id;
 }
 function effectivelyVisible(o){for(let n=o;n;n=n.parent)if(!n.visible)return false;return true;}
 async function picked(e){if(!pending||pending.mode==='edge'||e.button!==0)return;e.preventDefault();e.stopImmediatePropagation();const epoch=editorVersion,task=pending,rect=ctx.renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),ctx.getCamera());const meshes=ctx.getMeshes();const hit=ray.intersectObjects(meshes,true).find(h=>h.object.isMesh&&effectivelyVisible(h.object));const originId=pickOrigin(e,rect,ray,task.mode,hit);if(originId){originPicked({detail:{id:originId}});return;}

  if(task.mode==='axis'){
   const edge=ctx.pickEdge?.(e,rect);
   if(edge){try{const points=edge.points||[],a=points[0],b=points.at(-1);if(!a||!b)throw Error('Select a straight axis edge');const d=vector(b).sub(vector(a));if(d.length()<1e-8||points.some(p=>vector(p).sub(vector(a)).cross(d.clone().normalize()).length()>1e-5))throw Error('Select a straight axis edge');task.handler({direction:d.normalize().toArray()});cancelPick();queuePreview();}catch(error){message(error.message+' Choose another edge or face.');}return;}
  }

  if(task.mode==='ucs_snap'&&!hit){const vertex=ctx.pickVertex?.(e,rect);if(vertex){cancelPick();task.handler({origin:vertex.point,x:[1,0,0],y:[0,1,0],normal:[0,0,1],kind:'vertex',label:'Vertex'});queuePreview();return;}}
  if(task.mode==='vertex'){const vertex=ctx.pickVertex?.(e,rect);if(!vertex){message('Select a visible model vertex.');return;}cancelPick();task.handler(vertex.point);queuePreview();return;}

  if(!hit){message('No model hit. Click the surface or press Escape.');return;}

  cancelPick();busy=true;try{let value=hit.point.toArray();if(task.mode!=='point'){message('Resolving the exact CAD surface…');value=await request('construction_surface',{point:value,face:hit.object.userData.face,face_kind:hit.object.userData.descriptor?.kind,ucs:task.mode==='ucs_snap'});if(task.mode==='plane'&&value.surface!=='PLANE')throw Error('Select a flat face for this plane.');}if(disposed||epoch!==editorVersion)return;if(task.mode==='ucs_snap'){const candidates=value.ucs_snaps||[];const screen=point=>{const v=vector(point).project(ctx.getCamera());return Math.hypot(rect.left+(v.x+1)*rect.width/2-e.clientX,rect.top+(1-v.y)*rect.height/2-e.clientY);};value=candidates.reduce((best,c)=>!best||screen(c.origin)<screen(best.origin)-1e-6?c:best,null);if(!value)throw Error('Select a supported UCS snap point.');}task.handler(value);queuePreview();if(!pending)message('Selection captured. Adjust the preview, then click OK.');}catch(error){if(!disposed&&epoch===editorVersion&&draft){pending=task;ctx.renderer.domElement.style.cursor='crosshair';message(error.message+' Choose another surface.');}}finally{busy=false;}

 }

 const block=e=>{if(pending&&pending.mode!=='edge'&&e.button===0){e.preventDefault();e.stopImmediatePropagation();}};ctx.renderer.domElement.addEventListener('pointerdown',block,true);ctx.renderer.domElement.addEventListener('pointerup',picked,true);

 const edgeSelected=e=>{if(pending?.mode!=='edge')return;try{const task=pending;task.handler(e.detail);cancelPick();queuePreview();}catch(error){message(error.message);}};document.addEventListener('cad-edge-selected',edgeSelected);

 const escape=e=>{if(e.key==='Escape')finish();};document.addEventListener('keydown',escape);

 function editor(ref){document.dispatchEvent(new Event('studio-angle-close'));cancelPick();document.dispatchEvent(new Event('studio-distance-close'));const epoch=++editorVersion;draft=ref;axisSignature='';form.replaceChildren();const type=ref.type,p=ref.params||{},readers={},pickers={},dimensionInputs={};let distanceField=null,offsetHandle=null,angleField=null,ucsControls=null,ucsFrame=null,ucsBase=null,ucsGizmoKey=null,resizeRow=null,resizeFrame=null,resizeButtons=[];

 panel.classList.add('construction-command');panel.style.left='auto';panel.style.right='8px';panel.style.top=(document.querySelector('.cad-ribbon')?.getBoundingClientRect().bottom||80)+'px';heading.hidden=false;heading.querySelector('strong').textContent=labels[type];menu.hidden=true;form.hidden=false;help.hidden=false;status.hidden=false;message('');

 

  function field(label,value,type='number'){const l=make('label',label),input=make('input');input.type=type;input.value=value??'';input.setAttribute('aria-label',label);if(type==='number')input.step='any';l.append(input);form.append(l);if(type==='number'){bindDimension(input);let path=label.startsWith('Object offset')?'offset':label.startsWith('Offset distance')?(ref.type==='tangent'?'offset':'distance'):label.startsWith('Angle')?'angle':null;const axis=/^([XYZ]) (Angle|Offset)/.exec(label);if(axis)path=(axis[2]==='Angle'?'angles.':'offsets.')+'XYZ'.indexOf(axis[1]);if(path){dimensionInputs['params.'+path]=input;if(ref.expressions?.['params.'+path])input.value=ref.expressions['params.'+path];}}return input;}

  const name=field('Reference name',ref.name,'text');

  function vectorField(key,label,value){const fieldset=make('fieldset');fieldset.append(make('legend',label));const row=make('div');row.className='construction-vector';const inputs=['X','Y','Z'].map((axis,i)=>{const l=make('label',axis),v=make('input');v.type='number';v.step='any';v.value=(value||[0,0,0])[i];v.setAttribute('aria-label',label+' '+axis);l.append(v);row.append(l);return v;});fieldset.append(row,button('Select '+label,()=>pickers[key]()));form.append(fieldset);readers[key]=()=>inputs.map(i=>Number(i.value));pickers[key]=()=>pick(label,point=>{inputs.forEach((input,i)=>input.value=point[i].toFixed(6));if(type==='ucs'&&key==='origin')pickers.x_point();else if(type==='ucs'&&key==='x_point')pickers.xy_point();});return inputs;}

  function planeField(key,label,value){const l=make('label',label),select=make('select');select.setAttribute('aria-label',label);select.append(new Option('Select a plane or face',''));for(const [id,text]of options())select.append(new Option(text,id));let selected=typeof value==='object'?value:null;if(selected){select.append(new Option('Selected model face','face'));select.value='face';}else select.value=value||'';l.append(select);pickers[key]=()=>pick(label,f=>{selected=f;if(![...select.options].some(o=>o.value==='face'))select.append(new Option('Selected model face','face'));select.value='face';if(type==='midplane'&&key==='first')pickers.second();},'plane');form.append(l,button('Select '+label,()=>pickers[key]()));select.addEventListener('change',()=>cancelPick());readers[key]=()=>{if(!select.value)throw Error('Select '+label.toLowerCase());return select.value==='face'?selected:select.value;};}

  if(type==='ucs'){
   let snap=p.snap||null,zAxis=p.z_axis||null,xAxis=p.x_axis||null;
   if(!snap&&p.origin&&ref.frame)snap={...ref.frame,kind:'legacy',label:'Saved coordinate system'};
   const snapRow=make('div'),snapLabel=make('span','Snap'),snapButton=button(snap?'1 selected':'Select',()=>pickers.snap()),clear=button('×',()=>{snap=null;update();queuePreview();});snapButton.setAttribute('aria-label','Select UCS snap');clear.setAttribute('aria-label','Clear UCS snap');snapRow.append(snapLabel,snapButton,clear);form.append(snapRow);
   const alignment=make('fieldset');alignment.className='ucs-alignment';alignment.append(make('legend','Alignment'));form.append(alignment);
   const angles=['X','Y','Z'].map((axis,i)=>{const v=field(axis+' Angle · °',p.angles?.[i]??0);alignment.append(v.parentElement);return v;});
   const offsets=['X','Y','Z'].map((axis,i)=>{const v=field(axis+' Offset · mm',p.offsets?.[i]??0);alignment.append(v.parentElement);return v;});
   const axes=make('details');axes.append(make('summary','Axis Alignment'));form.append(axes);
   for(const axis of ['Z','X']){
    const axisRow=make('div');Object.assign(axisRow.style,{display:'flex',alignItems:'center',gap:'6px',margin:'8px 0'});axes.append(axisRow);const label=make('span',axis+' Axis');label.style.flex='1';axisRow.append(label);
    const set=value=>{if(axis==='Z')zAxis=value;else xAxis=value;syncAxis();update();};
    const pickAxis=button('Select',()=>{if(previousSelectionMode===null)previousSelectionMode=ctx.getSelectionMode?.()||'faces';ctx.setSelectionMode?.('faces_edges');pick(axis+' Axis',value=>{if(value.surface&&!['PLANE','CYLINDER','CONE'].includes(value.surface))throw Error('Select a planar face, cylinder, cone, or straight edge');set(value.direction||value.axis?.direction||value.normal);},'axis');});pickAxis.setAttribute('aria-label','Select '+axis+' Axis');axisRow.append(pickAxis);
    const clearAxis=button('×',()=>{cancelPick();set(null);queuePreview();});clearAxis.setAttribute('aria-label','Clear '+axis+' Axis');axisRow.append(clearAxis);
    function syncAxis(){const selected=!!(axis==='Z'?zAxis:xAxis);pickAxis.textContent=selected?'1 selected':'Select';clearAxis.hidden=!selected;}syncAxis();
   }
   function update(){ucsGizmo?.dispose();ucsGizmo=null;ucsFrame=null;ucsGizmoKey=null;snapButton.textContent=snap?'1 selected':'Select';snapButton.title=snap?.label||'Select a model snap';clear.hidden=!snap;alignment.hidden=axes.hidden=!snap;}
   pickers.snap=()=>{if(previousSelectionMode===null)previousSelectionMode=ctx.getSelectionMode?.()||'faces';ctx.setSelectionMode?.('faces');pick('Snap',value=>{snap=value;update();},'ucs_snap');};
   readers.snap=()=>{if(!snap)throw Error('Select a UCS snap point');return snap;};
   const numbers=fields=>fields.map(v=>{if(!v.value.trim()||!Number.isFinite(Number(v.value)))throw Error('Enter finite UCS angles and offsets');return Number(v.value);});
   readers.angles=()=>numbers(angles);readers.offsets=()=>numbers(offsets);readers.z_axis=()=>zAxis;readers.x_axis=()=>xAxis;ucsControls={angles,offsets};update();
  }

  if(type==='offset'){
   let base=p.base||null;
   const baseRow=make('div');baseRow.className='construction-selection-row';const baseLabel=make('span','Plane'),baseSelect=button('Select',()=>pickers.base()),baseClear=button('×',()=>{base=null;cancelPick();syncBase();queuePreview();});baseSelect.setAttribute('aria-label','Select plane');baseClear.setAttribute('aria-label','Clear plane');baseRow.append(baseLabel,baseSelect,baseClear);form.append(baseRow);
   pickers.base=()=>pick('Plane',value=>{base=value;syncBase();},'plane');readers.base=()=>{if(!base)throw Error('Select a plane or planar face');return base;};
   function syncBase(){baseSelect.textContent=base?'1 selected':'Select';baseClear.hidden=!base;update();}

   const extent=make('select');extent.setAttribute('aria-label','Extent');extent.append(new Option('Distance','distance'),new Option('To Object','object'));extent.value=p.extent||'distance';const label=make('label','Extent');label.append(extent);form.append(label);
   const distance=field('Offset distance · mm',p.distance??0);distanceField=distance;distance.type='hidden';distance.removeAttribute('aria-label');distance.parentElement.hidden=true;
   let objectPoint=p.object_point||null;
   const objectRow=make('div');objectRow.className='construction-selection-row';const objectLabel=make('span','Object'),selectPoint=button('Select',()=>pickers.object()),clearPoint=button('×',()=>{objectPoint=null;update();queuePreview();pickers.object();});selectPoint.setAttribute('aria-label','Select object');clearPoint.setAttribute('aria-label','Clear object');objectRow.append(objectLabel,selectPoint,clearPoint);form.append(objectRow);
   const toDistance=field('Distance','(To)','text');attachParameterSuggestions(toDistance);toDistance.step='any';toDistance.setAttribute('aria-label','To Object distance');
   const offset=field('Object offset · mm',p.offset??0);
   pickers.object=()=>pick('Object',point=>{objectPoint=point;update();},'vertex');
   const update=(keepHandle=false)=>{cancelPick();distance.parentElement.hidden=true;objectRow.hidden=!base||extent.value!=='object';offset.parentElement.hidden=!base||extent.value!=='object'||!objectPoint;toDistance.parentElement.hidden=!base||(extent.value==='object'&&!objectPoint);toDistance.type='text';toDistance.setAttribute('aria-label',extent.value==='object'?'To Object distance':'Offset distance · mm');if(document.activeElement!==toDistance)toDistance.value=extent.value==='object'?'(To)':dimensionText(distance);selectPoint.textContent=objectPoint?'1 selected':'Select';clearPoint.hidden=!objectPoint;if(!keepHandle){document.dispatchEvent(new Event('studio-distance-close'));axisSignature='';}};extent.onchange=()=>{update();queuePreview();if(base&&extent.value==='object'&&!objectPoint)pickers.object();};syncBase();
   offsetHandle={extent,displayValue:()=>extent.value==='object'?'(To)':null,convert:value=>{if(extent.value!=='object')return;extent.value='distance';distance.value=String(value);update(true);const b=readers.base(),f=typeof b==='string'?resolved(b):b;axisSignature=JSON.stringify(f);}};
   distance.addEventListener('input',()=>{if(extent.value==='distance'&&document.activeElement!==toDistance)toDistance.value=dimensionText(distance);});
   const panelDistanceValid=()=>extent.value==='object'&&toDistance.value==='(To)'||!!toDistance.value.trim()&&Number.isFinite(Number(distance.value));
   toDistance.oninput=e=>{e.stopPropagation();toDistance.setCustomValidity('');if(toDistance.value!=='(To)')distance.value=toDistance.value;if(!panelDistanceValid()){ok.disabled=true;++previewVersion;clearTimeout(previewTimer);return;}if(extent.value==='object'&&toDistance.value==='(To)'){queuePreview();return;}const value=toDistance.value;offsetHandle.convert(Number(distance.value));distance.value=value;distance.dispatchEvent(new Event('input',{bubbles:true}));};
   toDistance.onkeydown=e=>{if(e.key!=='Enter')return;e.preventDefault();e.stopPropagation();if(!panelDistanceValid()){toDistance.setCustomValidity('Enter a valid distance.');toDistance.reportValidity();return;}confirmPreview();};
   const finite=input=>{if(!input.value.trim()||!Number.isFinite(Number(input.value)))throw Error('Enter a finite distance');return Number(input.value);};readers.extent=()=>{if(!panelDistanceValid())throw Error('Enter a finite distance');return extent.value;};readers.distance=()=>extent.value==='distance'?finite(distance):Number(distance.value)||0;readers.offset=()=>extent.value==='object'?finite(offset):Number(offset.value)||0;readers.object_point=()=>{if(extent.value==='object'&&!objectPoint)throw Error('Select an object vertex or origin point');return objectPoint;};
  }

  if(type==='angle'){

   let axis=p.point_a&&p.point_b?{point_a:p.point_a,point_b:p.point_b}:null;

   const summary=make('p',axis?'Axis selected.':'Select a straight edge or an origin axis.');

   const select=make('select');select.setAttribute('aria-label','Rotation axis');select.append(new Option('Select edge or axis',''));for(const a of ['X','Y','Z'])select.append(new Option('Origin '+a+' axis',a));

   pickers.edge=()=>{cancelPick();if(previousSelectionMode===null)previousSelectionMode=ctx.getSelectionMode?.()||'faces';ctx.selectEdges?.();pending={mode:'edge',wasEnabled:ctx.getControls().enabled,handler:edge=>{

    const points=edge.points||[],a=points[0],b=points.at(-1);if(!a||!b)throw Error('Select a straight edge');const direction=vector(b).sub(vector(a));if(direction.length()<1e-6||points.some(p=>vector(p).sub(vector(a)).cross(direction.clone().normalize()).length()>1e-5))throw Error('Select a straight edge, not a curved edge');axis={point_a:a,point_b:b};select.value='';summary.textContent='Straight edge selected.';

   }};message('Select a straight edge in the model.');};

   select.onchange=()=>{cancelPick();if(select.value){const b=[0,0,0];b['XYZ'.indexOf(select.value)]=1;axis={point_a:[0,0,0],point_b:b};summary.textContent='Origin '+select.value+' axis selected.';}else axis=null;queuePreview();};

   form.append(make('label','Edge / axis'),select,button('Select edge',()=>pickers.edge()),summary);

   readers.point_a=()=>{if(!axis)throw Error('Select a straight edge or axis');return axis.point_a;};readers.point_b=()=>axis.point_b;

   if(p.base){planeField('base','Base plane',p.base);form.append(make('p','This existing reference retains its original base plane.'));}

   const angle=field('Angle · degrees',p.angle??0);angleField=angle;readers.angle=()=>Number(angle.value);

  }

  if(type==='tangent'){

   let selected=p.point&&p.normal?{origin:p.point,normal:p.normal,axis:p.axis}:null;

   const summary=make('p',selected?'Saved surface selected.':'Select a cylindrical or conical face.');

   const angle=field('Angle · degrees',p.angle??0),offset=field('Offset distance · mm',p.offset??0);angleField=angle;

   const reference=make('select');reference.setAttribute('aria-label','Reference plane');reference.append(new Option('Selected surface position',''));for(const [id,text] of options())reference.append(new Option(text,id));reference.value=typeof p.reference==='string'?p.reference:'';

   let referenceFace=typeof p.reference==='object'?p.reference:null;if(referenceFace){reference.append(new Option('Selected reference face','face'));reference.value='face';}

   const availability=()=>{angle.disabled=reference.disabled=!selected?.axis;};

   pickers.tangent=()=>pick('Tangent face',value=>{if(!['CYLINDER','CONE'].includes(value.surface))throw Error('Select a cylindrical or conical face for Tangent Plane.');selected=value;summary.textContent=value.surface+' face selected.';availability();},'surface');

   form.append(button('Select tangent face',()=>pickers.tangent()),summary,make('label','Reference'),reference,button('Select reference face',()=>pick('Reference plane',value=>{referenceFace=value;if(![...reference.options].some(o=>o.value==='face'))reference.append(new Option('Selected reference face','face'));reference.value='face';},'plane')));

   readers.point=()=>{if(!selected)throw Error('Select a tangent face first');return selected.origin;};readers.normal=()=>selected.normal;readers.axis=()=>selected.axis||null;readers.angle=()=>Number(angle.value);readers.offset=()=>Number(offset.value);readers.reference=()=>reference.value==='face'?referenceFace:reference.value||null;

   const flip=make('input');flip.type='checkbox';flip.checked=!!p.flip;const l=make('label','Reverse normal');l.prepend(flip);form.append(l);readers.flip=()=>flip.checked;availability();

  }

  if(type==='midplane'){planeField('first','First plane',p.first);planeField('second','Second plane',p.second);form.append(make('p','Select two planes or flat faces. Parallel planes produce a midpoint; intersecting planes produce an angle bisector.'));}

  if(type==='offset'){
   resizeRow=make('div');resizeRow.className='construction-selection-row';resizeRow.hidden=true;resizeRow.append(make('span','Resize'));form.append(resizeRow);
   for(const [mode,title,icon]of [['default','Default — fit selection','▱'],['extended','Extended — fit current view','⤢']]){
    const control=button(icon,()=>{
     if(!resizeFrame)return;
     draft={...draft,resize:mode};delete draft.display_bounds;
     if(mode==='extended'){
      const base=readers.base(),source=typeof base==='string'?doc.references.find(r=>r.id===base):base,bounds=source?.display_bounds;
      const center=bounds?[(bounds[0][0]+bounds[1][0])/2,(bounds[0][1]+bounds[1][1])/2]:[0,0];
      const origin=vector(resizeFrame.origin).addScaledVector(vector(resizeFrame.x),center[0]).addScaledVector(vector(resizeFrame.y),center[1]),camera=ctx.getCamera();camera.updateMatrixWorld(true);
      const depth=Math.abs(origin.clone().applyMatrix4(camera.matrixWorldInverse).z),height=camera.isOrthographicCamera?(camera.top-camera.bottom)/camera.zoom:2*depth*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))/camera.zoom;
      const half=Math.max(1e-6,height/Math.SQRT2)/2;draft.display_bounds=[[center[0]-half,center[1]-half],[center[0]+half,center[1]+half]];
     }
     syncResize();queuePreview();
    });control.innerHTML=mode==='default'?'<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M8 5L15 2V19L8 22Z" fill="#74b58d" stroke="#427b63"/><path d="M3 8V4H7M17 20H21V16" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>':'<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M3 8V3H8M3 3L9 9M16 3H21V8M21 3L15 9M3 16V21H8M3 21L9 15M16 21H21V16M21 21L15 15" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>';control.title=title;control.setAttribute('aria-label',mode==='default'?'Default plane size':'Extended plane size');resizeButtons.push([mode,control]);resizeRow.append(control);
   }
   syncResize();
  }
  function syncResize(){for(const [mode,control]of resizeButtons)control.setAttribute('aria-pressed',String((draft.resize||'default')===mode));}
  const collect=()=>({...draft,...(type==='offset'?{resize:draft.resize||'default'}:{}),name:name.value.trim()||labels[type],expressions:dimensionExpressions(dimensionInputs),params:Object.fromEntries(Object.entries(readers).map(([k,read])=>[k,read()]))});

  const next=()=>{const r=collect();return doc.references.some(x=>x.id===r.id)?doc.references.map(x=>x.id===r.id?r:x):[...doc.references,r];};

  const actions=make('div');actions.className='construction-actions';const ok=button('OK',async()=>{const result=next();await persist(result);finish();});ok.disabled=true;actions.append(ok,button('Cancel',()=>finish()));form.append(actions);panel.hidden=false;renderList();

  let confirming=false;
  async function confirmPreview(){
   if(confirming||busy||pending||disposed||epoch!==editorVersion)return;
   confirming=true;clearTimeout(previewTimer);const expected=previewVersion+1;
   try{await livePreview();if(!disposed&&epoch===editorVersion&&previewVersion===expected&&!pending&&!ok.disabled)ok.click();}finally{confirming=false;}
  }
  async function livePreview(){if(busy||pending?.mode==='ucs_snap')return;const requestId=++previewVersion;ok.disabled=true;try{const refs=next();const result=await request('construction_preview',{references:refs});if(disposed||epoch!==editorVersion||requestId!==previewVersion)return;if(resizeRow){const current=result.references.find(r=>r.id===draft.id);resizeFrame=current?.frame;resizeRow.hidden=!current?.resize;syncResize();}renderGeometry(result.references);ok.disabled=false;message('Preview ready. Click OK to create the reference.');
   if(type==='ucs'){
    const current=result.references.find(r=>r.id===draft.id);ucsFrame=current.frame;ucsBase=current.base_frame;
    const params=collect().params,signature=JSON.stringify([params.snap,params.z_axis,params.x_axis]);
    if(ucsBase&&signature!==ucsGizmoKey){ucsGizmo?.dispose();ucsGizmoKey=signature;
     const matrix=f=>new THREE.Matrix4().makeBasis(vector(f.x),vector(f.y),vector(f.normal)).setPosition(vector(f.origin));
     ucsGizmo=freeMoveGizmo({ctx,labelPrefix:'UCS',getState:()=>!draft||!ucsFrame||pending?null:{transform:matrix(ucsFrame),pivot:vector(ucsFrame.origin),frame:new THREE.Matrix4().extractRotation(matrix(ucsFrame)),editing:false,numericValues:[...ucsControls.offsets,...ucsControls.angles].map(v=>Number(v.value))},onTransform:m=>{
      const local=matrix(ucsBase).invert().multiply(m),rotation=new THREE.Euler().setFromRotationMatrix(local,'XYZ'),offset=new THREE.Vector3().setFromMatrixPosition(local);
      [rotation.x,rotation.y,rotation.z].forEach((v,i)=>{let degrees=THREE.MathUtils.radToDeg(v),prior=Number(ucsControls.angles[i].value)||0;degrees+=Math.round((prior-degrees)/360)*360;ucsControls.angles[i].value=Number(degrees.toFixed(8));});offset.toArray().forEach((v,i)=>ucsControls.offsets[i].value=Number(v.toFixed(8)));
      const axes=[new THREE.Vector3(),new THREE.Vector3(),new THREE.Vector3()];m.extractBasis(...axes);ucsFrame={origin:new THREE.Vector3().setFromMatrixPosition(m).toArray(),x:axes[0].toArray(),y:axes[1].toArray(),normal:axes[2].toArray()};renderGeometry([...doc.references.filter(r=>r.id!==draft.id),{...draft,frame:ucsFrame}]);queuePreview();
     }});
    }
   }

   if(angleField&&['angle','tangent'].includes(type)){
    const ref=result.references.find(r=>r.id===draft.id),params=collect().params;
    const signature=JSON.stringify({...params,angle:0});
    if(signature!==axisSignature){
     const axis=type==='angle'?vector(params.point_b).sub(vector(params.point_a)).normalize():vector(params.axis.direction).normalize();
     const origin=type==='angle'?vector(params.point_a):vector(params.axis.origin);const f=ref.frame;
     origin.addScaledVector(axis,vector(f.origin).sub(origin).dot(axis));
     const radial=type==='angle'?vector(f.normal).cross(axis):vector(f.origin).sub(origin);
     radial.applyAxisAngle(axis,-Number(angleField.value)*Math.PI/180);radial.addScaledVector(axis,-radial.dot(axis));
     const b=ctx.getBounds(),span=b?Math.max(b[3]-b[0],b[4]-b[1],b[5]-b[2],10):50;
     if(radial.lengthSq()>1e-9){axisSignature=signature;document.dispatchEvent(new CustomEvent('studio-angle-start',{detail:{origin:origin.toArray(),axis:axis.toArray(),radial:radial.toArray(),radius:type==='tangent'?Math.max(10,radial.length()):span*.45,input:angleField,min:-360,max:360}}));}
    }
   }
   if(type==='offset'&&distanceField){const b=readers.base(),f=typeof b==='string'?resolved(b):b,isObject=readers.extent()==='object';if(isObject){const current=result.references.find(r=>r.id===draft.id);distanceField.value=String(vector(current.frame.origin).sub(vector(f.origin)).dot(vector(f.normal).normalize()));}const signature=JSON.stringify(isObject?{frame:f,object:readers.object_point(),offset:readers.offset()}:f);if(signature!==axisSignature){axisSignature=signature;document.dispatchEvent(new CustomEvent('studio-distance-start',{detail:{selection:{point:f.origin,normal:f.normal},distance:distanceField,displayValue:offsetHandle.displayValue,onValue:offsetHandle.convert,handleLabel:'Drag plane offset',inputLabel:'Plane offset on model',onConfirm:confirmPreview}}));}}}catch(e){if(epoch!==editorVersion||requestId!==previewVersion)return;renderGeometry(doc.references);message(e.message);}}

  queuePreview=()=>{if(type==='offset'&&offsetHandle.extent.value==='distance'){try{const b=readers.base(),f=typeof b==='string'?resolved(b):b,n=vector(f.normal).normalize(),x=f.x?vector(f.x):new THREE.Vector3(Math.abs(n.x)<.9?1:0,Math.abs(n.x)<.9?0:1,0);x.addScaledVector(n,-x.dot(n)).normalize();const r=collect();r.frame={origin:vector(f.origin).addScaledVector(n,readers.distance()).toArray(),normal:n.toArray(),x:x.toArray(),y:n.clone().cross(x).toArray()};renderGeometry([...doc.references.filter(v=>v.id!==r.id),r]);}catch{}}ok.disabled=true;++previewVersion;clearTimeout(previewTimer);previewTimer=setTimeout(livePreview,100);};

  form.oninput=()=>{if(type==='ucs')ucsGizmo?.reset();queuePreview();};form.onchange=null;queuePreview();

  if(!doc.references.some(r=>r.id===ref.id)){

   if(type==='offset'&&!p.base)pickers.base();

   else if(type==='angle'&&!p.point_a)pickers.edge();

   else if(type==='midplane')pickers[p.first?'second':'first']();

   else if(type==='tangent')pickers.tangent();

   else if(type==='ucs'&&!p.snap)pickers.snap();

  }



 }

 let modelRevision=null;async function refresh(){const next=ctx.getKey(),revision=ctx.getRevision?.();if(next===key&&revision===modelRevision)return;modelRevision=revision;const requestId=++loading;finish();key=next;planeVisibility.hidden=true;form.replaceChildren();draft=null;clearGeometry();toggle.disabled=!key;if(!key)return;try{const r=await fetch('/api/construction?key='+encodeURIComponent(key));const d=await r.json();if(disposed||requestId!==loading)return;if(!r.ok)throw Error(d.error);doc=d;renderList();renderGeometry(doc.references);}catch(e){message(e.message);}}

 refresh();return {refresh,dispose:()=>{finish();disposed=true;snapPreview.dispose();document.removeEventListener('cad-origin-visibility',originVisibilityChanged);document.removeEventListener('cad-origin-selected',originPicked);originVisibility.clear();drawOrigin();originGroup.removeFromParent();++loading;document.removeEventListener('studio-open-construct',openFromRibbon);document.removeEventListener('cad-command',finish);document.removeEventListener('studio-construction-close',finish);document.removeEventListener('cad-edge-selected',edgeSelected);document.removeEventListener('pointerdown',dismiss);cancelPick();clearGeometry();ctx.scene.remove(group);ctx.renderer.domElement.removeEventListener('pointerdown',block,true);ctx.renderer.domElement.removeEventListener('pointerup',picked,true);document.removeEventListener('keydown',escape);root.remove();}};

}





// UCS hover targets use exact CAD candidates, shared with the click resolver.
function ucsSnapPreview({ctx,isActive,epoch,resolve}){
 const canvas=ctx.renderer.domElement,svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.classList.add('ucs-snap-preview');svg.setAttribute('aria-label','UCS snap targets');Object.assign(svg.style,{position:'absolute',inset:'0',width:'100%',height:'100%',pointerEvents:'none',overflow:'hidden',zIndex:'4'});svg.style.display='none';ctx.host.append(svg);
 let disposed=false,timer=null,version=0,currentFace=null,candidates=[],pointer=null,raf=null;
 const element=(name,attrs)=>{const e=document.createElementNS(svg.namespaceURI,name);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,v);svg.append(e);return e;};
 function clear(){++version;clearTimeout(timer);currentFace=null;candidates=[];pointer=null;svg.replaceChildren();svg.style.display='none';}
 function paint(){
  if(disposed)return;
  if(!isActive()){if(pointer||candidates.length)clear();raf=requestAnimationFrame(paint);return;}
  svg.replaceChildren();svg.style.display=candidates.length?'block':'none';
  if(pointer&&candidates.length){
   const r=canvas.getBoundingClientRect(),h=ctx.host.getBoundingClientRect(),camera=ctx.getCamera(),project=p=>{const v=new THREE.Vector3(...p).project(camera);return{x:r.left-h.left+(v.x+1)*r.width/2,y:r.top-h.top+(1-v.y)*r.height/2,z:v.z};};
   let nearest=null,distance=Infinity;const seen=new Set();
   for(const c of candidates){const p=project(c.origin),d=Math.hypot(p.x+h.left-pointer.x,p.y+h.top-pointer.y);if(p.z< -1||p.z>1)continue;if(d<distance-1e-6){distance=d;nearest=c;}const key=c.origin.map(v=>v.toFixed(6)).join(',');if(seen.has(key))continue;seen.add(key);
    const attrs={fill:'white',stroke:'#59636b','stroke-width':'.6','data-snap-kind':c.kind};
    if(c.kind.includes('midpoint'))element('path',{...attrs,d:`M ${p.x} ${p.y-3} L ${p.x+3} ${p.y+3} L ${p.x-3} ${p.y+3} Z`});
    else if(c.kind.includes('center')||c.kind.includes('middle'))element('rect',{...attrs,x:p.x-2.5,y:p.y-2.5,width:5,height:5});
    else element('circle',{...attrs,cx:p.x,cy:p.y,r:2.5});
   }
   if(nearest){const p=project(nearest.origin);svg.dataset.snapKind=nearest.kind;svg.dataset.snapOrigin=JSON.stringify(nearest.origin);
    for(const [axis,color]of [['x','#dc4b40'],['y','#32934d'],['normal','#397bd8']]){const q=project(nearest.origin.map((v,i)=>v+nearest[axis][i])),dx=q.x-p.x,dy=q.y-p.y,length=Math.hypot(dx,dy);if(length<1e-7)continue;const x=p.x+dx/length*18,y=p.y+dy/length*18;element('line',{x1:p.x,y1:p.y,x2:x,y2:y,stroke:color,'stroke-width':1.5});const ux=dx/length,uy=dy/length;element('path',{d:`M ${x} ${y} L ${x-ux*4-uy*2} ${y-uy*4+ux*2} L ${x-ux*4+uy*2} ${y-uy*4-ux*2} Z`,fill:color});}
    element('circle',{cx:p.x,cy:p.y,r:4,fill:'none',stroke:'#4d687b','stroke-width':1});
   }
  }
  raf=requestAnimationFrame(paint);
 }
 function move(e){
  if(!isActive()||e.buttons){clear();return;}
  const r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),ctx.getCamera());const hit=ray.intersectObjects(ctx.getMeshes(),true).find(h=>h.object.isMesh&&h.object.visible);
  if(!hit){clear();return;}pointer={x:e.clientX,y:e.clientY};
  if(currentFace===hit.object)return;
  ++version;clearTimeout(timer);currentFace=hit.object;candidates=[];const requestVersion=version,editorEpoch=epoch();
  timer=setTimeout(async()=>{try{const result=await resolve(hit);if(!disposed&&isActive()&&epoch()===editorEpoch&&version===requestVersion)candidates=result.ucs_snaps||[];}catch{if(version===requestVersion){currentFace=null;candidates=[];}}},70);
 }
 canvas.addEventListener('pointermove',move);canvas.addEventListener('pointerleave',clear);paint();
 return {clear,dispose(){disposed=true;clear();cancelAnimationFrame(raf);canvas.removeEventListener('pointermove',move);canvas.removeEventListener('pointerleave',clear);svg.remove();}};
}
