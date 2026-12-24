import {installConstruction} from '/construction.js';
import * as THREE from 'three';
import {OrbitControls} from '/vendor/OrbitControls.js';

const customFoldersKey='studio-library-folders-v1';
export function customLibraryFolders(){
 const folders=JSON.parse(localStorage.getItem(customFoldersKey)||'[]');
 return folders.filter(path=>Array.isArray(path)&&path.length>1&&path.every(part=>typeof part==='string'));
}

const removedFoldersKey='studio-removed-library-folders-v1';
const below=(path,parent)=>parent.every((part,i)=>path[i]===part);
export function applyFolderLayout(data){
 const removed=JSON.parse(localStorage.getItem(removedFoldersKey)||'[]');
 data.folders=data.folders.filter(path=>!removed.some(parent=>below(path,parent)));
 for(const item of data.items){
  const parent=removed.filter(path=>below(item.folder,path)).sort((a,b)=>a.length-b.length)[0];
  if(parent)item.folder=parent.slice(0,-1);
  if(item.kind==='project'){
   const saved=localStorage.getItem('studio-project-folder:'+item.project);
   if(saved)item.folder=JSON.parse(saved);
  }
 }
 return data;
}

// The library reads preserved originals. Opening a product never edits its source.
export async function installProductLibrary(){
 const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
 const button=(text,action)=>{const b=make('button',text);b.type='button';b.onclick=action;return b;};
 const api=async(path)=>{const r=await fetch(path);const d=await r.json();if(!r.ok||d.error)throw Error(d.error||'Could not load designs');return d;};
 const url=(route,id)=>'/api/product_'+route+'?id='+encodeURIComponent(id);
 let data={items:[],folders:[]},folder=['3d Printing'],active=null,revision=0,dispose=()=>{},filter='',thumbEpoch=0;
 const poses=new Map();const tabs=new Map();const legacyKey='product-library:'+location.search;const storageKey='product-library:editor';const migratePreview=!sessionStorage.getItem(storageKey)&&!!sessionStorage.getItem(legacyKey);let remembered={};try{remembered=JSON.parse(sessionStorage.getItem(storageKey)||sessionStorage.getItem(legacyKey)||'{}');if(Array.isArray(remembered.folder)&&remembered.folder.length)folder=remembered.folder;}catch{}const remember=()=>{try{sessionStorage.setItem(storageKey,JSON.stringify({folder,active,tabs:[...tabs.keys()]}));}catch{}};
 document.body.classList.toggle('product-library-open',sessionStorage.getItem('studio-data-open')==='yes'||(!document.body.classList.contains('cad-empty-design')&&sessionStorage.getItem('studio-data-open')!=='no'));
 const panel=make('aside',null,'product-library');panel.setAttribute('aria-label','Product library');
 const head=make('div',null,'product-library-head');const refreshButton=button('↻',()=>refresh());refreshButton.setAttribute('aria-label','Refresh library');head.append(make('strong','Data'),button('New folder',newFolder),refreshButton,button('«',()=>{sessionStorage.setItem('studio-data-open','no');document.body.classList.remove('product-library-open');}));
 const reveal=button('▦ Products',()=>{sessionStorage.setItem('studio-data-open','yes');document.body.classList.add('product-library-open');});reveal.className='product-library-reveal';document.body.append(reveal);
 const collection=make('select');collection.setAttribute('aria-label','Design collection');for(const name of ['3d Printing','Studio projects']){const o=make('option',name);o.value=name;collection.append(o);}if(!['3d Printing','Studio projects'].includes(folder[0]))folder=['3d Printing'];collection.value=folder[0];collection.onchange=()=>{folder=[collection.value];search.value='';filter='';render();};
 const search=make('input');search.type='search';search.placeholder='Search designs and folders';search.setAttribute('aria-label','Search designs');search.oninput=()=>{filter=search.value.trim().toLowerCase();render();};
 const crumbs=make('nav',null,'product-breadcrumbs');crumbs.setAttribute('aria-label','Design folders');
 const list=make('div',null,'product-list');const status=make('div',null,'product-library-status');status.setAttribute('role','status');
 panel.append(head,collection,search,crumbs,list,status);document.body.append(panel);
 const bar=make('div',null,'product-tabs');bar.setAttribute('role','tablist');const home=button(document.querySelector('.cad-document')?.textContent||'Design workspace',()=>activate(null));home.setAttribute('role','tab');bar.append(home);document.body.append(bar);const quick=document.querySelector('.cad-quick');if(quick)bar.append(quick);const newDesign=make('a','＋ New design');newDesign.href='/tool';newDesign.className='product-new';bar.append(newDesign);
 const viewer=make('section',null,'product-viewer');viewer.hidden=true;viewer.setAttribute('aria-label','Product workspace');const heading=make('div',null,'product-view-heading'),title=make('strong'),info=make('span'),download=make('a','Download STEP');const native=make('a','Download Fusion original');heading.append(title,info,download,native);const canvas=make('div',null,'product-canvas');const message=make('div',null,'product-view-message');message.setAttribute('role','status');viewer.append(heading,canvas,message);document.body.append(viewer);
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const within=(p,base)=>base.every((v,i)=>p[i]===v);
 function newFolder(){
  const parent=folder.slice();
  const dialog=make('dialog'),form=make('form'),label=make('label','Folder name');
  const name=make('input');name.required=true;name.maxLength=120;label.append(name);
  const error=make('p');error.setAttribute('role','alert');
  const create=make('button','Create');create.type='submit';
  form.append(make('h2','New folder'),make('p',parent.join(' / ')),label,error,button('Cancel',()=>dialog.close()),create);
  dialog.append(form);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});
  form.onsubmit=e=>{
   e.preventDefault();const part=name.value.trim();
   if(!part||part==='.'||part==='..'||part.includes('/')||part.includes(String.fromCharCode(92))){error.textContent='Enter a folder name without slashes.';return;}
   const path=[...parent,part],custom=customLibraryFolders();
   const exists=[...data.folders,...data.items.map(item=>item.folder),...custom].some(other=>
    other.length>=path.length&&path.every((value,i)=>value.toLowerCase()===other[i].toLowerCase()));
   if(exists){error.textContent='A folder with that name already exists here.';return;}
   try{localStorage.setItem(customFoldersKey,JSON.stringify([...custom,path]));}
   catch{error.textContent='Could not save the folder in this browser.';return;}
   folder=path;search.value='';filter='';render();dialog.close();
  };
  dialog.showModal();name.focus();
 }
 function folderActions(path){
  const dialog=make('dialog'),heading=make('h2','Delete folder?');
  const parent=path.slice(0,-1);
  const description=make('p','Remove '+path.join(' / ')+' and its subfolders from this Studio library? Designs inside will appear in '+parent.join(' / ')+'.');
  const cancel=button('Cancel',()=>dialog.close());
  const remove=button('Delete folder',async()=>{
   remove.disabled=true;
   try{
    const fresh=applyFolderLayout(await api('/api/products'));
    for(const item of fresh.items){
     if(item.kind==='project'&&below(item.folder,path))localStorage.setItem('studio-project-folder:'+item.project,JSON.stringify(parent));
    }
    const removed=JSON.parse(localStorage.getItem(removedFoldersKey)||'[]');
    if(!removed.some(ancestor=>below(path,ancestor)))removed.push(path);
    localStorage.setItem(removedFoldersKey,JSON.stringify(removed));
    localStorage.setItem(customFoldersKey,JSON.stringify(customLibraryFolders().filter(other=>!below(other,path))));
    folder=parent;search.value='';filter='';await refresh();render();dialog.close();
   }catch(error){description.textContent=error.message;remove.disabled=false;}
  });
  dialog.append(heading,description,cancel,remove);document.body.append(dialog);
  dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();cancel.focus();
 }
 function render(){
  remember();const scroll=list.scrollTop;const epoch=++thumbEpoch;list.replaceChildren();crumbs.replaceChildren();folder.forEach((part,i)=>{if(i)crumbs.append(make('span','›'));crumbs.append(button(part,()=>{folder=folder.slice(0,i+1);search.value='';filter='';render();}));});
  const paths=new Map();for(const p of [...data.folders,...customLibraryFolders(),...data.items.map(x=>x.folder)])for(let i=1;i<=p.length;i++)paths.set(JSON.stringify(p.slice(0,i)),p.slice(0,i));
  const dirs=[...paths.values()].filter(p=>filter?p[0]===folder[0]&&p.at(-1).toLowerCase().includes(filter):p.length===folder.length+1&&within(p,folder)).sort((a,b)=>a.at(-1).localeCompare(b.at(-1),undefined,{numeric:true}));
  for(const path of dirs){const row=button('',()=>select(row));row.className='product-row product-folder';row.append(make('span','📁','product-folder-icon'),make('span',path.at(-1)));row.title=path.join(' / ');row.setAttribute('aria-label',path.at(-1));const open=()=>{folder=path;search.value='';filter='';render();};row.ondblclick=open;row.oncontextmenu=e=>{e.preventDefault();select(row);folderActions(path);};row.onkeydown=e=>{if(e.key==='Delete'){e.preventDefault();folderActions(path);return;}if(e.key==='Enter'){e.preventDefault();open();}};list.append(row);}
  const items=data.items.filter(x=>filter?x.folder[0]===folder[0]&&x.name.toLowerCase().includes(filter):same(x.folder,folder)).sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
  const pictures=[];
  for(const item of items){const row=button('',()=>select(row));row.className='product-row';row.dataset.productId=item.id;row.title=item.name+'\n'+item.folder.join(' / ');const pic=make('div',null,'product-thumb');pic.append(make('span',item.format.toUpperCase()));const label=make('span',null,'product-label');label.append(make('strong',item.name),make('small',item.kind==='project'?'Studio design':(item.source_state?item.source_state+' · ':(item.version?'V'+item.version+' · ':''))+(item.status&&item.status!=='ready'?'Copy '+item.status:item.format.toUpperCase())));row.append(pic,label);row.ondblclick=()=>open(item);row.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();open(item);}};list.append(row);if(item.kind!=='project'&&(!item.status||item.status==='ready'))pictures.push({item,pic});}
  if(!list.children.length)list.append(make('p',filter?'No matching designs.':'This folder is empty.'));
  status.textContent=items.length+' designs · Double-click to open'+(data.copy_status==='exporting'?' · '+data.items.filter(x=>x.id.startsWith('fusion:')&&x.status==='ready').length+'/'+data.items.filter(x=>x.id.startsWith('fusion:')).length+' copied':'');
  // Two thumbnail workers at a time, limited to this folder. Stale navigation stops the queue.
  list.scrollTop=scroll;const fill=async()=>{while(pictures.length&&epoch===thumbEpoch){const {item,pic}=pictures.shift();try{for(let tries=0;tries<25&&epoch===thumbEpoch;tries++){const r=await fetch(url('thumbnail',item.id));if(r.status===202){await new Promise(r=>setTimeout(r,1200));continue;}if(!r.ok)break;const blob=await r.blob();if(epoch!==thumbEpoch)break;const img=make('img');img.alt='';const u=URL.createObjectURL(blob);img.onload=()=>URL.revokeObjectURL(u);img.onerror=()=>URL.revokeObjectURL(u);img.src=u;pic.replaceChildren(img);break;}}catch{}}};fill();fill();
 }
 function select(row){for(const n of list.children)n.classList.toggle('selected',n===row);}
 let opening=false;
 function addTab(item){
  if(tabs.has(item.id))return;
  const wrapper=make('div',null,'product-tab'),tab=button(item.name,()=>open(item)),close=button('×',()=>{wrapper.remove();tabs.delete(item.id);remember();if(new URLSearchParams(location.search).get('product')===item.id)location.assign('/tool');});tab.setAttribute('role','tab');tab.setAttribute('aria-selected',String(new URLSearchParams(location.search).get('product')===item.id));close.setAttribute('aria-label','Close '+item.name);wrapper.append(tab,close);bar.insertBefore(wrapper,quick||newDesign);tabs.set(item.id,{item,tab});
 }
 async function open(item){
  if(opening)return;
  if(item.kind==='project'){location.assign('/tool?project='+encodeURIComponent(item.project));return;}
  opening=true;status.textContent='Opening '+item.name+' in the editor…';
  try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':document.querySelector('meta[name="design-session"]').content},body:JSON.stringify({action:'product_open',id:item.id})});const d=await r.json();if(!r.ok)throw Error(d.error||'Could not open design');addTab(item);active=item.id;remember();location.assign('/tool?project='+encodeURIComponent(d.project)+'&editor=manual&product='+encodeURIComponent(item.id));}catch(e){status.textContent=e.message;opening=false;}
 }
 async function activate(id){
  active=id;remember();const request=++revision;dispose();dispose=()=>{};canvas.replaceChildren();message.textContent='';
  document.body.classList.toggle('product-view-active',!!id);viewer.hidden=!id;home.setAttribute('aria-selected',String(!id));for(const [key,t]of tabs)t.tab.setAttribute('aria-selected',String(key===id));if(!id)return;
  const item=tabs.get(id).item;title.textContent=item.name;info.textContent=item.folder.join(' / ')+(item.source_state?' · '+item.source_state:(item.version?' · V'+item.version:''));download.textContent='Download '+item.format.toUpperCase();download.href=url('original',id);download.download=item.name.replace(/\.(step|stp|stl|3mf|f3d|f3z)$/i,'')+'.'+item.format;download.hidden=!!item.status&&item.status!=='ready';native.hidden=!id.startsWith('fusion:')||download.hidden;native.href=url('archive',id);native.download=item.name+'.'+(item.native_format||'f3d');message.textContent='Opening design…';
  try{for(let tries=0;tries<130&&request===revision;tries++){const view=await api(url('view',id));if(request!==revision)return;if(view.status==='loading'){await new Promise(r=>setTimeout(r,1000));continue;}if(view.status!=='ready'){message.textContent=view.message||'This design is not ready to display.';return;}message.textContent='';draw(view);return;}if(request===revision)message.textContent='This preview is taking longer than usual. Reopen the tab to try again.';}catch(e){if(request===revision)message.textContent=e.message;}
 }
 function draw(view){
  const designId=active;const scene=new THREE.Scene();scene.background=new THREE.Color('#e9eef2');const camera=new THREE.PerspectiveCamera(38,1,.01,100000);camera.up.set(0,0,1);const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));canvas.append(renderer.domElement);const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=false;
  const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(view.positions.flat(),3));geometry.setIndex(view.triangles.flat());geometry.computeVertexNormals();const material=new THREE.MeshStandardMaterial({color:'#91a8bb',roughness:.65,metalness:.12,side:THREE.DoubleSide});const productMesh=new THREE.Mesh(geometry,material);scene.add(productMesh);scene.add(new THREE.HemisphereLight(0xffffff,0x5c6674,2.4));const light=new THREE.DirectionalLight(0xffffff,2.5);light.position.set(200,-300,500);scene.add(light);
  const bounds=new THREE.Box3().setFromBufferAttribute(geometry.getAttribute('position'));const center=bounds.getCenter(new THREE.Vector3()),size=bounds.getSize(new THREE.Vector3()),radius=Math.max(size.length()/2,1);
  let cube=null;const paint=()=>{renderer.render(scene,camera);cube?.update();};const fit=()=>{const angle=Math.min(camera.fov*Math.PI/360,Math.atan(Math.tan(camera.fov*Math.PI/360)*camera.aspect));const distance=radius/Math.sin(angle)*1.12;camera.position.copy(center).add(new THREE.Vector3(1,-1,.8).normalize().multiplyScalar(distance));camera.near=Math.max(.01,radius/1000);camera.far=distance+radius*20;camera.updateProjectionMatrix();controls.target.copy(center);controls.update();paint();};
  cube=productViewCube(canvas,camera,controls,fit);
  const footer=make('div',null,'product-view-controls');footer.append(button('Fit',fit),make('span','Drag to orbit · Right-drag to pan · Scroll to zoom'),make('span',size.toArray().map(x=>x.toFixed(1)).join(' × ')+(view.format==='step'?' mm':'')));canvas.append(footer);const resize=()=>{const w=canvas.clientWidth,h=canvas.clientHeight;if(w&&h){renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();paint();}};const observer=new ResizeObserver(resize);observer.observe(canvas);controls.addEventListener('change',paint);resize();fit();const pose=poses.get(designId);if(pose){camera.position.fromArray(pose.position);if(pose.up)camera.up.fromArray(pose.up);controls.target.fromArray(pose.target);controls.update();paint();}const construction=installConstruction({host:canvas,scene,renderer,getCamera:()=>camera,getControls:()=>controls,getMeshes:()=>[productMesh],getBounds:()=>view.bounds,getKey:()=>"product:"+designId,paint});dispose=()=>{construction.dispose();poses.set(designId,{position:camera.position.toArray(),target:controls.target.toArray(),up:camera.up.toArray()});cube.dispose();observer.disconnect();controls.dispose();geometry.dispose();material.dispose();renderer.dispose();renderer.forceContextLoss();};
 }
 async function refresh(){try{const next=applyFolderLayout(await api('/api/products'));
  const changed=JSON.stringify(data)!==JSON.stringify(next);data=next;if(![...data.folders,...customLibraryFolders(),...data.items.map(x=>x.folder)].some(p=>within(p,folder)))folder=[folder[0]];if(changed)render();if(active&&tabs.has(active)){const current=tabs.get(active),updated=next.items.find(x=>x.id===active);if(updated&&current.item.status!=='ready'&&updated.status==='ready'){current.item=updated;activate(active);}}}catch(e){status.textContent=e.message;}}
 document.addEventListener('studio-library-filed',async e=>{
  folder=e.detail.folder;collection.value=folder[0];search.value='';filter='';
  await refresh();render();
 });
 await refresh();const currentProduct=new URLSearchParams(location.search).get('product');for(const id of (remembered.tabs||[]).slice(0,12)){const item=data.items.find(x=>x.id===id);if(item)addTab(item);}if(currentProduct){const item=data.items.find(x=>x.id===currentProduct);if(item){addTab(item);active=item.id;home.hidden=true;}remember();}else if(migratePreview&&remembered.active){const item=data.items.find(x=>x.id===remembered.active);if(item)await open(item);}
 setInterval(()=>{if(data.copy_status!=='complete')refresh();},10000);
}

function productViewCube(parent,camera,controls,home){
 const root=document.createElement('div');root.className='product-view-cube';root.setAttribute('aria-label','Product navigation cube');
 const tools=document.createElement('div');tools.className='cube-tools';root.append(tools);
 const add=(label,title,fn,container=tools)=>{const b=document.createElement('button');b.textContent=label;b.title=title;b.setAttribute('aria-label',title);b.onclick=fn;container.append(b);return b;};
 const scene=new THREE.Scene(),viewCamera=new THREE.OrthographicCamera(-1.8,1.8,1.8,-1.8,.1,30),renderer=new THREE.WebGLRenderer({alpha:true,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setSize(120,120);root.append(renderer.domElement);
 renderer.domElement.setAttribute('aria-label','Navigation cube: click a face, edge or corner; drag to orbit');
 const caption=document.createElement('div');caption.className='cube-caption';caption.textContent='ViewCube';root.append(caption);
 const menu=document.createElement('div');menu.className='cube-menu';menu.hidden=true;root.append(menu);
 const names=['Right','Left','Front','Back','Top','Bottom'],directions=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
 const materials=names.map(name=>{const c=document.createElement('canvas');c.width=c.height=256;const x=c.getContext('2d');x.fillStyle='#eff5f5';x.fillRect(0,0,256,256);x.strokeStyle='#59717a';x.lineWidth=8;x.strokeRect(4,4,248,248);x.fillStyle='#173f49';x.font='bold 40px system-ui';x.textAlign='center';x.textBaseline='middle';x.fillText(name.toUpperCase(),128,128);return new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(c)});});
 const geometry=new THREE.BoxGeometry(2,2,2);
 for(let i=0;i<geometry.attributes.position.count;i++){const n=new THREE.Vector3().fromBufferAttribute(geometry.attributes.normal,i),p=new THREE.Vector3().fromBufferAttribute(geometry.attributes.position,i),up=Math.abs(n.z)>.99?new THREE.Vector3(0,1,0):new THREE.Vector3(0,0,1),right=up.clone().cross(n);geometry.attributes.uv.setXY(i,(p.dot(right)+1)/2,(p.dot(up)+1)/2);}
 const mesh=new THREE.Mesh(geometry,materials);scene.add(mesh);
 const update=()=>{viewCamera.position.copy(camera.position).sub(controls.target).normalize().multiplyScalar(6);viewCamera.up.copy(new THREE.Vector3(0,1,0).applyQuaternion(camera.quaternion));viewCamera.lookAt(0,0,0);renderer.render(scene,viewCamera);};
 const sync=()=>{camera.lookAt(controls.target);controls.update();update();};
 const snap=v=>{const distance=camera.position.distanceTo(controls.target),direction=new THREE.Vector3(...v).normalize();camera.position.copy(controls.target).addScaledVector(direction,distance);camera.up.set(0,0,1);if(Math.abs(direction.z)>.999)camera.up.set(0,1,0);caption.textContent=v.map((n,i)=>n?names[i*2+(n>0?0:1)]:'').filter(Boolean).join(' · ');sync();menu.hidden=true;};
 add('⌂','Go Home',()=>{camera.up.set(0,0,1);home();caption.textContent='Home';update();});
 const roll=sign=>{camera.up.applyAxisAngle(controls.target.clone().sub(camera.position).normalize(),sign*Math.PI/2);sync();};
 add('↶','Roll left 90 degrees',()=>roll(-1));add('↷','Roll right 90 degrees',()=>roll(1));add('⋮','ViewCube menu',()=>menu.hidden=!menu.hidden);
 names.forEach((name,i)=>add(name,name+' view',()=>snap(directions[i]),menu));
 let down=null;const c=renderer.domElement;
 c.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();menu.hidden=true;down={x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,dragged:false};c.setPointerCapture(e.pointerId);};
 c.onpointermove=e=>{if(!down)return;const dx=e.clientX-down.lastX,dy=e.clientY-down.lastY;if(Math.hypot(e.clientX-down.x,e.clientY-down.y)>4)down.dragged=true;if(down.dragged){const offset=camera.position.clone().sub(controls.target),up=camera.up.clone().normalize(),right=new THREE.Vector3(1,0,0).applyQuaternion(camera.quaternion);const q=new THREE.Quaternion().setFromAxisAngle(up,-dx*.01).multiply(new THREE.Quaternion().setFromAxisAngle(right,-dy*.01));offset.applyQuaternion(q);camera.up.applyQuaternion(q);camera.position.copy(controls.target).add(offset);caption.textContent='Orbit';sync();}down.lastX=e.clientX;down.lastY=e.clientY;};
 c.onpointerup=e=>{if(!down)return;const dragged=down.dragged;down=null;if(c.hasPointerCapture(e.pointerId))c.releasePointerCapture(e.pointerId);if(dragged)return;const rect=c.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),viewCamera);const hit=ray.intersectObject(mesh)[0];if(hit)snap(hit.point.toArray().map(n=>Math.abs(n)>.72?Math.sign(n):0));};
 c.onpointercancel=()=>down=null;c.oncontextmenu=e=>{e.preventDefault();menu.hidden=false;};
 const outside=e=>{if(!root.contains(e.target))menu.hidden=true;},escape=e=>{if(e.key==='Escape')menu.hidden=true;};document.addEventListener('pointerdown',outside);document.addEventListener('keydown',escape);root.addEventListener('pointerdown',e=>e.stopPropagation());
 parent.append(root);update();return {update,dispose:()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape);geometry.dispose();for(const m of materials){m.map.dispose();m.dispose();}renderer.dispose();renderer.forceContextLoss();root.remove();}};
}
