import * as THREE from 'three';

// Each deposited segment is a flattened bead in the printer's XY plane.
const bead=new THREE.CylinderGeometry(1,1,1,8);
bead.rotateZ(Math.PI/2);
const plastic=new THREE.MeshStandardMaterial({vertexColors:false,roughness:.82});
function buildLayer(paths,z,height){
  const pieces=[];
  const curve=document.createElementNS('http://www.w3.org/2000/svg','path');
  for(const [feature,path] of Object.entries(paths)){
    const color=new THREE.Color(feature==='Painted support'?0xe28a18:feature.toLowerCase().includes('wall')?0x267681:0x5cb2aa);
    for(const move of path.match(/M[^M]+/g)||[]){
      const [x,y]=move.slice(1).split(/[LA]/)[0].split(' ').map(Number);
      const [endX,endY]=move.split(/[LA]/)[1].split(' ').slice(-2).map(Number);
      let px=x,py=y;
      function add(nx,ny){pieces.push([px,-py,nx,-ny,color]);px=nx;py=ny}
      if(move.includes('A')){
        curve.setAttribute('d',move);
        const length=curve.getTotalLength(),steps=Math.min(4096,Math.ceil(length/.5));
        for(let i=1;i<steps;i++){const p=curve.getPointAtLength(length*i/steps);add(p.x,p.y)}
      }
      add(endX,endY);
    }
  }
  const result=new THREE.InstancedMesh(bead,plastic,pieces.length);
  const instance=new THREE.Object3D();
  pieces.forEach(([x,y,nx,ny,color],i)=>{
    const dx=nx-x,dy=ny-y;
    instance.position.set((x+nx)/2,(y+ny)/2,z-height/2);
    instance.rotation.z=Math.atan2(dy,dx);
    instance.scale.set(Math.hypot(dx,dy)+.04,.30,height/2);
    instance.updateMatrix();
    result.setMatrixAt(i,instance.matrix);result.setColorAt(i,color);
  });
  return result;
}

// Plate and deposited paths share the shop P1S preset's printer coordinates.
function createShopPlate(){
  const size=256, canvas=document.createElement('canvas');
  canvas.width=canvas.height=1024;
  const grid=canvas.getContext('2d');
  grid.scale(4,4);
  grid.fillStyle='#434b50';grid.fillRect(0,0,size,size);
  grid.fillStyle='#685952';grid.fillRect(0,size-28,18,28);
  for(let mm=0;mm<=size;mm+=10){
    grid.strokeStyle=mm%50===0?'#899196':'#616b70';
    grid.lineWidth=mm%50===0?.42:.22;
    grid.beginPath();grid.moveTo(mm,0);grid.lineTo(mm,size);
    grid.moveTo(0,size-mm);grid.lineTo(size,size-mm);grid.stroke();
  }
  const texture=new THREE.CanvasTexture(canvas);
  texture.colorSpace=THREE.SRGBColorSpace;
  const surface=new THREE.MeshBasicMaterial({map:texture});
  const edge=new THREE.MeshStandardMaterial({color:0x363c41});
  const geometry=new THREE.BoxGeometry(size,size,2);
  const plate=new THREE.Mesh(geometry,[edge,edge,edge,edge,surface,edge]);
  plate.position.set(size/2,size/2,-1);
  return {plate,dispose(){texture.dispose();surface.dispose();edge.dispose();geometry.dispose()}};
}

export function createLayerScene(meta,ctx,load){
  const scene=new THREE.Scene(),stack=new THREE.Group();
  scene.background=new THREE.Color(0xf5f8f9);
  scene.add(new THREE.HemisphereLight(0xffffff,0xc4d4d7,2));
  const sun=new THREE.DirectionalLight(0xffffff,2);sun.position.set(-3,-4,8);scene.add(sun,stack);
  const [x,y,right,bottom]=meta.bounds;
  const center=ctx.sliceCenter();
  stack.position.set(center[0]-(x+right)/2,center[1]+(y+bottom)/2,center[2]-meta.heights.at(-1)/2);
  const bed=createShopPlate();
  stack.add(bed.plate);
  let selected=meta.heights.length,closed=false;
  const layers=new Map(),pending=new Map();
  async function ensure(i){
    if(layers.has(i))return;
    if(pending.has(i))return pending.get(i);
    const promise=load(i).then(paths=>{
      if(closed)return;
      const z=meta.heights[i-1],mesh=buildLayer(paths,z,z-(meta.heights[i-2]||0));
      layers.set(i,mesh);mesh.visible=i<=selected;stack.add(mesh);
    }).finally(()=>pending.delete(i));
    pending.set(i,promise);return promise;
  }
  ctx.showSliceScene(scene);
  return {
    fitPlate(){
      const bounds=new THREE.Box3().setFromObject(bed.plate);
      bounds.max.z+=meta.heights.at(-1);
      ctx.fitSliceBounds([...bounds.min.toArray(),...bounds.max.toArray()]);
    },
    async show(index){
      selected=index;
      for(const [i,mesh] of layers)mesh.visible=i<=index;
      await ensure(index);
      for(let i=index-1;i>0&&!closed&&index===selected;i-=3){
        await Promise.all([i,i-1,i-2].filter(n=>n>0).map(ensure));
      }
    },
    dispose(){closed=true;ctx.showSliceScene(null);for(const mesh of layers.values())mesh.dispose?.();stack.clear();bed.dispose()}
  };
}

function installSupportBrush(ctx, quick, slice) {
  const launch=document.createElement('button');
  launch.textContent='Paint supports';quick.append(launch);
  const bar=document.createElement('section');
  bar.setAttribute('aria-label','Paint supports');bar.hidden=true;
  bar.style.cssText='position:absolute;top:12px;left:12px;max-width:90%;padding:10px;background:white;border:1px solid #a4b1bb;border-radius:5px;z-index:12;color:#203440';
  bar.innerHTML='<label>Brush diameter <input type="number" min="0.1" max="30" step="0.1" value="2.5" style="width:5em"> mm</label> <button data-orbit>Orbit</button> <button data-bottom>Bottom view</button> <button data-undo>Undo stroke</button> <button data-clear>Clear</button> <button data-done>Done</button> <button data-slice>Print preview</button><div role="status"></div>';
  document.getElementById('viewer').append(bar);
  const status=bar.querySelector('[role=status]'),size=bar.querySelector('input');
  const ray=new THREE.Raycaster(),circle=new THREE.CircleGeometry(.5,64);
  const ink=new THREE.MeshBasicMaterial({color:0xe28a18,side:THREE.DoubleSide,transparent:true,opacity:.84,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4});
  let key,strokes=[],overlay,canvas,painting=false,orbit=false,stroke=null;
  const revisionKey=()=>JSON.stringify([ctx.getState().id,ctx.getSliceRevision()]);
  function read(k){try{return JSON.parse(localStorage.getItem('support-paint:'+k)||'[]')}catch{return []}}
  function saved(){return read(revisionKey()).flat().map(point=>point.slice(0,4))}
  function showMark([x,y,z,d,sx=0,sy=0]){
    const disk=new THREE.Mesh(circle,ink);
    disk.matrixAutoUpdate=false;
    disk.matrix.set(d,0,0,x, 0,d,0,y, d*sx,d*sy,1,z-.012, 0,0,0,1);
    overlay.add(disk);
  }
  function refresh(){
    overlay.clear();
    for(const mark of strokes.flat())showMark(mark);
    bar.querySelector('[data-undo]').disabled=bar.querySelector('[data-clear]').disabled=!strokes.length;
    status.textContent=orbit?'Rotate to the underside, then select Paint.':'Paint an underside above the plate or a level landing. Orange shows the allowed footprint.';
  }
  function persist(){localStorage.setItem('support-paint:'+key,JSON.stringify(strokes))}
  function paint(e){
    if(key!==revisionKey()){close();return}
    const d=size.valueAsNumber;
    if(!(d>=.1&&d<=30)){status.textContent='Enter a diameter from 0.1 to 30 mm.';return}
    const {camera,group}=ctx.paintScene(),r=canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera);
    const hit=ray.intersectObjects(group.children,true).find(h=>{
      if(!h.object.userData.selectable)return false;
      for(let obj=h.object;obj;obj=obj.parent)if(!obj.visible)return false;
      return true;
    });
    if(!hit||hit.face.normal.z>=-.01){status.textContent='Point at a downward-facing surface.';return}
    const point=group.worldToLocal(hit.point.clone()),last=stroke.at(-1);
    if(last&&Math.hypot(point.x-last[0],point.y-last[1],point.z-last[2])<d/5)return;
    if(strokes.reduce((n,s)=>n+s.length,0)>=2000){status.textContent='Brush point limit reached.';return}
    const n=hit.face.normal,mark=[point.x,point.y,point.z,d,-n.x/n.z,-n.y/n.z];
    stroke.push(mark);showMark(mark);
    bar.querySelector('[data-undo]').disabled=bar.querySelector('[data-clear]').disabled=false;
  }
  function block(e){e.preventDefault();e.stopImmediatePropagation()}
  function down(e){
    if(orbit||e.button!==0)return;
    block(e);painting=true;stroke=[];strokes.push(stroke);canvas.setPointerCapture(e.pointerId);paint(e);
  }
  function drag(e){
    if(!painting)return;block(e);
    const samples=e.getCoalescedEvents?.()||[];
    for(const sample of samples.length?samples:[e])paint(sample);
  }
  function up(e){if(!painting)return;block(e);painting=false;if(!stroke.length)strokes.pop();persist();stroke=null}
  function close(){
    if(bar.hidden)return;
    if(painting){painting=false;if(stroke&&!stroke.length)strokes.pop();persist()}
    overlay.removeFromParent();overlay.clear();bar.hidden=true;
    for(const [event,fn] of events)canvas.removeEventListener(event,fn,true);
  }
  const events=[['pointerdown',down],['pointermove',drag],['pointerup',up],['pointercancel',up]];
  function open(){
    close();
    if(!ctx.getSliceRevision()||ctx.getState().proposal){ctx.notice('Keep the current revision before painting supports.');return}
    key=revisionKey();strokes=read(key);orbit=false;bar.hidden=false;
    bar.querySelector('[data-orbit]').textContent='Orbit';
    const view=ctx.paintScene();canvas=view.canvas;overlay=new THREE.Group();view.group.add(overlay);refresh();
    for(const [event,fn] of events)canvas.addEventListener(event,fn,true);
  }
  launch.onclick=open;
  bar.querySelector('[data-bottom]').onclick=()=>{const view=document.getElementById('view-angle');view.value='bottom';view.dispatchEvent(new Event('change'))};
  bar.querySelector('[data-orbit]').onclick=e=>{orbit=!orbit;ctx.navigation(orbit?'orbit':'select');e.target.textContent=orbit?'Paint':'Orbit';refresh()};
  bar.querySelector('[data-undo]').onclick=()=>{strokes.pop();persist();refresh()};
  bar.querySelector('[data-clear]').onclick=()=>{strokes=[];persist();refresh()};
  bar.querySelector('[data-done]').onclick=close;
  bar.querySelector('[data-slice]').onclick=()=>{close();slice()};
  return {open,close,saved,launch};
}

export function installSliceMode(ctx, quick) {
  const panel=document.createElement('section');
  panel.id='studio-slice';
  panel.hidden=true;
  panel.setAttribute('aria-label','Slice workspace');
  panel.innerHTML='<header><strong>Print preview</strong><button type="button" data-back>Back to design</button></header><p data-profile></p><p role="status"></p><div class="slice-space"></div><footer hidden><label><span></span><input type="range" min="1" aria-label="Preview layer"></label><button type="button" data-send>Send to Print Command</button></footer>';
  document.getElementById('viewer').append(panel);
  const status=panel.querySelector('[role=status]'),slider=panel.querySelector('input');
  const footer=panel.querySelector('footer'),send=panel.querySelector('[data-send]');
  const save=document.createElement('button');save.textContent='Save sliced 3MF';footer.insertBefore(save,send);
  const fit=document.createElement('button');fit.textContent='Fit plate';footer.prepend(fit);
  fit.onclick=()=>stack?.fitPlate();
  const supports=document.createElement('button');
  supports.textContent='Show supports';supports.hidden=true;fit.after(supports);
  function showSupports(){
    const levels=meta?.support_layers||[];
    if(levels.length)return layer(levels[Math.floor(levels.length/2)]);
  }
  supports.onclick=showSupports;
  const move=document.createElement('button');move.textContent='Move on plate';fit.after(move);
  const placement=document.createElement('dialog');
  placement.innerHTML='<form><h3>Position on plate</h3><label>Center X · mm <input name="x" type="number" step="any" required></label> <label>Center Y · mm <input name="y" type="number" step="any" required></label><p><button type="button" data-center>Center on plate</button> <button type="button" data-cancel>Cancel</button> <button>Apply</button></p></form>';
  document.body.append(placement);
  const fields=placement.querySelector('form').elements;
  move.onclick=()=>{
    [fields.x.value,fields.y.value]=target.position||[128,128];
    placement.showModal();
  };
  placement.querySelector('[data-cancel]').onclick=()=>placement.close();
  placement.querySelector('[data-center]').onclick=()=>{fields.x.value=128;fields.y.value=128};
  placement.querySelector('form').onsubmit=event=>{
    event.preventDefault();
    const point=[fields.x.valueAsNumber,fields.y.valueAsNumber];
    placement.close();open(point.every(v=>v===128)?null:point);
  };
  const button=document.createElement('button');
  button.textContent='Print preview';button.className='studio-print-preview';quick.append(button);
  let version=0, frame=0, meta, target, stack;
  const brush=installSupportBrush(ctx,quick,()=>open());
  brush.launch.onclick=()=>{close();brush.open()};
  const editPaint=document.createElement('button');editPaint.textContent='Paint supports';
  panel.querySelector('header').append(editPaint);editPaint.onclick=brush.launch.onclick;
  function close(){stack?.dispose();stack=null;version++;frame++;panel.hidden=true;document.body.classList.remove('studio-slicing');button.setAttribute('aria-pressed','false')}
  async function request(action,extra={}){
    const response=await fetch('/api/studio-slice',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':document.querySelector('meta[name=design-session]').content},body:JSON.stringify({...target,action,...extra})});
    if(action==='download'&&response.ok)return response.blob();
    const result=await response.json();if(!response.ok)throw Error(result.error||'Slice request failed');return result;
  }
  async function layer(number){
    if(!meta||panel.hidden)return;
    const seq=++frame,index=Math.max(1,Math.min(meta.heights.length,number));
    slider.value=index;
    try{
      panel.querySelector('label span').textContent='Layer '+index+' of '+meta.heights.length+' · Z '+meta.heights[index-1]+' mm';
      await stack.show(index); if(seq===frame)panel.dataset.renderedLayer=String(index);
    }catch(e){if(seq===frame)status.textContent=e.message}
  }
  async function open(position){
    brush.close();
    const seq=++version;frame++;meta=null;footer.hidden=true;stack?.dispose();stack=null;panel.hidden=false;
    button.setAttribute('aria-pressed','true');document.body.classList.add('studio-slicing');
    const state=ctx.getState();target={project:state.id,revision:ctx.getSliceRevision(),support_paint:brush.saved()};
    const placementKey='studio-plate-position:'+state.id;
    const explicit=position===null||Array.isArray(position);
    target.position=explicit?position:JSON.parse(localStorage.getItem(placementKey)||'null');
    panel.querySelector('[data-profile]').textContent=state.identity.name;
    status.textContent='Slicing with your shop profile…';
    try{
      if(!target.revision||state.proposal||['queued','running'].includes(state.work?.status))throw Error('Finish the current edit and keep the revision before slicing.');
      const result=await request('slice');if(seq!==version)return;if(target.support_paint.length&&!result.painted_supports)throw Error('Studio did not verify the painted supports. Reload Studio before slicing.');meta=result;
      if(explicit){
        if(position)localStorage.setItem(placementKey,JSON.stringify(position));
        else localStorage.removeItem(placementKey);
      }
      stack=createLayerScene(meta,ctx,i=>request('layer',{layer:i}));
      panel.querySelector('[data-profile]').textContent=[state.identity.name,meta.printer,meta.process,meta.filament].join(' · ');
      status.textContent=meta.time+' · '+meta.grams+' g'+(meta.painted_supports?' · Painted supports verified (orange)':'');
      slider.max=meta.heights.length;footer.hidden=false;send.disabled=!meta.queue_available;
      save.disabled=false;fit.disabled=false;slider.disabled=false;
      send.title=send.disabled?'Shop Floor Signal connection required':'';
      stack.fitPlate();
      supports.hidden=!meta.support_layers?.length;
      if(supports.hidden)await layer(meta.heights.length);else await showSupports();
    }catch(e){if(seq===version){status.textContent=e.message;if(explicit){footer.hidden=false;send.disabled=true;save.disabled=true;fit.disabled=true;slider.disabled=true;}}}
  }
  async function queue(){
    if(meta&&!meta.queue_available){status.textContent='Shop Floor Signal connection required. You can save the sliced 3MF here.';return}
    if(panel.hidden||!meta||send.disabled)return;
    const seq=version;send.disabled=true;
    try{const res=await request('queue');if(seq===version)status.textContent='Print Command · '+res.status}
    catch(e){if(seq===version){status.textContent=e.message;send.disabled=false}}
  }
  async function speak(raw){
    const text=raw.toLowerCase().trim().replace(/[.!?]+$/,'');
    if(/^(paint supports?|add supports?|i need to add supports?)$/.test(text)){close();brush.open()}
    else if(/^(print preview|show print preview|slice|slice it|slice this|slice plate)$/.test(text))await open();
    else if(panel.hidden)return false;
    else if(text==='back to design')close();
    else if(/^(show (me )?(the )?)?first layer$/.test(text))await layer(1);
    else if(/^(show (me )?(the )?)?(last|top) layer$/.test(text)&&meta)await layer(meta.heights.length);
    else if(/^(show (me )?)?layer (\d+)$/.test(text))await layer(Number(text.match(/\d+$/)[0]));
    else if(/^send (it )?to print command$/.test(text))await queue();
    else return false;
    return true;
  }
  save.onclick=async()=>{
    try{
      const name=ctx.getState().identity.name,revision=target.revision,blob=await request('download');
      const url=URL.createObjectURL(blob),link=document.createElement('a');
      link.href=url;link.download=name+' - '+revision.slice(0,8)+'.gcode.3mf';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(e){status.textContent=e.message}
  };
  panel.querySelector('[data-back]').onclick=close;button.onclick=()=>open();send.onclick=queue;slider.oninput=()=>layer(Number(slider.value));
  return {speak,open};
}

