let checkView=null, checkRevision=null;
function designChecks(){
 const key=viewKey;
 openChecks({state, token, group, renderer, scene, view:checkView, revision:checkRevision,
 valid:()=>!historyView && !sliceScene && viewKey===key && checkRevision?.key===key,
 selected:()=>[...selectedFaces.keys()].map(id=>id.slice(5)), angle});
}
import {setDimensionParameters} from '/dimension-expression.js';
import {installCombinePreview} from '/combine-preview.js';
import {installAngularGizmo} from '/angular-gizmo.js';
import {installPatternPreview} from '/pattern-cad.js';
import {installFaceExtrude} from '/face-extrude.js';
let faceExtrude=null,angularGizmo=null;const edgeDistanceGizmos=[];
import {installConstruction} from '/construction.js';
let construction=null;
import {installProductLibrary,customLibraryFolders,applyFolderLayout} from '/product-library.js';
import {installCADShell,lengthUnit,unitControls} from '/cad-shell.js';
import {installManualCAD} from '/manual-cad.js';
import * as THREE from 'three';
import {OrbitControls} from '/vendor/OrbitControls.js';
import {TransformControls} from '/vendor/TransformControls.js';
const $=id=>document.getElementById(id),token=document.querySelector('meta[name="design-session"]').content,params=new URLSearchParams(location.search);
const angles=['front','back','left','right','top','bottom','front-left','front-right','back-left','back-right','underside-angle','detail'];
let state=null,busy=false,source=null,points=[],modelPoints=[],picking=false,viewKey='',shown='current',selectedCorrection=null,voiceRecorder=null,modelSelection=null;
const el=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;},uid=()=>crypto.randomUUID().replaceAll('-','');
let chatRendered='',cadShell=null,cadNavigation='select';
const chatDraftKey='studio-chat-draft:'+params.get('project');
$('chat-text').value=localStorage.getItem(chatDraftKey)||'';
$('chat-text').oninput=()=>localStorage.setItem(chatDraftKey,$('chat-text').value);
let budgetRequestPending=false;
async function refreshChatBudget(){
 const counter=$('chat-budget');
 if(budgetRequestPending||!counter?.getClientRects().length)return;
 budgetRequestPending=true;
 try{
  const usage=await read('/api/studio-ai-budget');
  counter.textContent='Estimated tokens left this month: '+usage.estimated_tokens.toLocaleString()+' · $'+usage.remaining_usd.toFixed(2)+' remaining.';
  counter.title='Studio spending estimate for '+usage.model+' assuming four input tokens per output token, using Studio rates dated '+usage.price_date+'. Actual capacity depends on the request.';
  if(usage.pricing_expired)counter.textContent+=' Paid calls paused pending a pricing update.';
 }catch{counter.textContent='Monthly token estimate unavailable.';}
 finally{budgetRequestPending=false;}
}
new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))refreshChatBudget();}).observe($('chat-budget'));
setInterval(refreshChatBudget,30000);
function renderChat(){
 const messages=state.chat||[],key=JSON.stringify(messages);
 if(key!==chatRendered){refreshChatBudget();chatRendered=key;const box=$('chat-messages');box.replaceChildren();
  if(!messages.length)box.append(el('p','Ask me about your model, positioning the holder, or your next step.'));
  for(const m of messages){const row=el('div','');row.className='chat-message '+m.role;row.append(el('strong',m.role==='user'?'You':'Studio AI'),el('span',m.text));
   if(m.suggested_change){row.append(button(state.target_tool?'Use in Adapt with AI':'Use in Build & Correct',async()=>{if(state.target_tool&&$('adapt-instruction')){$('adapt-instruction').value=m.suggested_change;$('adapt-instruction').dispatchEvent(new Event('input'));openWorkPanel('adapt');$('adapt-instruction').scrollIntoView({block:'center'});$('adapt-instruction').focus();return;}$('correction-text').value=m.suggested_change;document.querySelector('[data-tab="build"]').click();$('correction-text').scrollIntoView({behavior:'smooth',block:'center'});$('correction-text').focus();}));}box.append(row);}
  box.scrollTop=box.scrollHeight;
 }
 const running=['queued','running'].includes(state.work?.status);$('chat-send').disabled=running;
 $('chat-status').textContent=running?(state.work.kind==='tool_chat'?'AI is replying…':'Wait for the current operation to finish.'):(state.work?.kind==='tool_chat'&&state.work.status==='failed'?'Could not reply: '+state.work.error:'Conversation saved with this project.');
}
$('chat-form').onsubmit=run(async()=>{
 const text=$('chat-text').value.trim();if(!text)return;
 const fit=text.match(/^(?:make (?:the pocket|it) |(?:adjust fit )?)(\d*\.?\d+)\s*mm\s+(tighter|looser)(?: on each side| per side)?(?:,? and keep the outside the same)?[.!]?$/i);
 const notch=/^(?:add|make) (?:a )?(?:thumb|finger) notch(?: on the front)?(?: so i can lift the block out)?[.!]?$/i.test(text);
 const check=/^check (?:the )?layout[.!]?$/i.test(text);
 if(fit||notch||check){
  $('insert-tools').open=true;
  await insertAction(()=>check?inspectLayout(state.proposal?.revision?.manual?.operations||insertHistory(),wallLimit()):holderChange(notch?'notch':fit[2].toLowerCase()==='tighter'?'tight':'loose',fit?Number(fit[1]):0));
  $('chat-text').value='';localStorage.removeItem(chatDraftKey);return;
 }
 const sheathRequest=/^(?:please )?(?:make|build|create|design)(?: me)? (?:a |an )?(?:slide[- ]in )?(?:sheath|sheeth)(?: for (?:the |this |my )?(?:modified )?block| (?:that )?(?:the |this |my )?(?:modified )?block can slide into)?[.!]?$/i;
 if(sheathRequest.test(text)){
  await previewSlideInSheath();
  $('chat-text').value='';localStorage.removeItem(chatDraftKey);return;
 }
 const holderRequest=/^(?:please )?(?:(?:make|create|build|design)(?: me)? (?:a |an )?|i want (?:to (?:build|make) )?a )(?:very )?(?:simple )?(?:open[- ]top )?(?:holder|tray)(?: for (?:it|(?:this|the|my) block))?[.!]?$/i;
 if(holderRequest.test(text)){
  await previewBlockHolder();
  $('chat-text').value='';localStorage.removeItem(chatDraftKey);
  return;
 }
 state=await post({action:'tool_chat',project:state.id,serial:state.serial,text,selection:{face:modelSelection,edges:[...selectedEdges.values()]},viewer:{shown,holder_position:state.holder_position}});
 $('chat-text').value='';localStorage.removeItem(chatDraftKey);renderChat();
});
async function previewSlideInSheath(){
 if(state.proposal)throw Error('Keep or reject the pending preview before creating the sheath.');
 const view=await read('/api/tool_view?project='+state.id);
 const blocks=(view.bodies||[]).filter(b=>/^Block\b/i.test(b.name));
 if(blocks.length!==1)throw Error('This command needs one saved body named Block.');
 const revision=state.revisions.find(r=>r.id===state.current);
 if(!revision?.manual)throw Error('Open the editable block design first.');
 const block=blocks[0],bounds=block.bounds,ops=revision.manual.operations;
 const base=ops.find(op=>op.id===block.id&&op.profile==='rectangle');
 if(!base)throw Error('Choose a block created from a rectangular extrusion.');
 const sizes=[base.width,base.height,Math.abs(base.length)].sort((a,b)=>a-b);
 const faces=view.faces.filter(face=>face.body===block.id).map(face=>face.descriptor);
 const epsilon=1e-5;
 // Identify the original rectangular end by its area and dimensions. A side tab
 // can increase the bounding box or split the opposite end into several faces.
 let end,axis;
 for(const face of faces){
  if(face.kind!=='PLANE'||Math.abs(face.area-sizes[0]*sizes[1])>epsilon)continue;
  const span=face.bounds.slice(3).map((v,i)=>v-face.bounds[i]);
  const i=span.findIndex(v=>v<epsilon);
  if(i<0||Math.abs(bounds[i+3]-bounds[i]-sizes[2])>epsilon)continue;
  const cross=span.filter((_,j)=>j!==i).sort((a,b)=>a-b);
  if(cross.every((v,j)=>Math.abs(v-sizes[j])<epsilon)){end=face.bounds;axis=i;break;}
 }
 if(!end)throw Error('Could not identify an axis-aligned rectangular block end for the sheath.');
 const wall=2,clearance=.4;
 const span=end.slice(3).map((v,i)=>i===axis?bounds[i+3]-bounds[i]:v-end[i]);
 const inside=span.map(d=>d+2*clearance);
 inside[axis]=span[axis]-Math.min(4,span[axis]/10);
 const outside=inside.map((d,i)=>d+(i===axis?wall:2*wall));
 const origin=bounds.slice(0,3);
 origin[0]=Math.max(...view.bodies.map(b=>b.bounds[3]))+10;
 const pocketOrigin=origin.map(v=>v+wall);
 const toolSize=[...inside];toolSize[axis]+=1;
 const prism=(name,at,dims)=>({id:uid(),type:'extrude',profile:'rectangle',name,component_id:state.active_component,origin:at,width:dims[0],height:dims[1],length:dims[2]});
 const shell={...prism('Slide-in block sheath',origin,outside),mode:'new'};
 const pocket={...prism('Sheath opening',pocketOrigin,toolSize),mode:'cut',target:shell.id};
 const slots=[];
 for(const side of [0,1,2].filter(i=>i!==axis)){
  const across=3-axis-side;
  for(const sign of [-1,1]){
   const sideIndex=side+(sign>0?3:0),plane=end[sideIndex];
   if(sign*(bounds[sideIndex]-plane)<=epsilon)continue;
   const protruding=faces.filter(f=>sign*(f.bounds[sideIndex]-plane)>epsilon);
   const lo=Math.min(...protruding.map(f=>f.bounds[across]));
   const hi=Math.max(...protruding.map(f=>f.bounds[across+3]));
   if(lo<end[across]-epsilon||hi>end[across+3]+epsilon)throw Error('This corner feature needs a custom slot.');
   const at=[...pocketOrigin],dims=[...toolSize];
   at[across]=pocketOrigin[across]+lo-end[across];
   dims[across]=hi-lo+2*clearance;
   at[side]=sign>0?origin[side]+outside[side]-wall-1:origin[side]-1;
   dims[side]=wall+2;
   slots.push({...prism('Slide slot for side tab',at,dims),mode:'cut',target:shell.id});
  }
 }
 await act('manual',{operations:[...ops,shell,pocket,...slots]});
 notice('Sheath preview requested with 0.4 mm clearance per side. Click Keep change to save.');
}
async function previewBlockHolder(){
 const revision=state.revisions.find(item=>item.id===state.current);
 if(!revision||state.proposal)throw Error('Keep the block first, then ask for its holder.');
 const model=await read('/api/tool_view?project='+state.id);
 const body=model.bodies?.length===1?model.bodies[0]:null;
 if(!body)throw Error('This tray command needs one rectangular block in the project.');
 const [x,y,z,xMax,yMax,zMax]=body.bounds;
 const width=xMax-x,depth=yMax-y,height=zMax-z;
 if(Math.abs(width*depth*height-body.volume)>Math.max(.001,body.volume*.00001))throw Error('This tray command fits an axis-aligned rectangular block.');
 const clearance=.4,wall=2,base=2,lip=Math.min(5,height*.6);
 const pocketWidth=width+2*clearance,pocketDepth=depth+2*clearance;
 const holder=uid(),component_id=state.active_component;
 const operations=[...(revision.manual?.operations||[]),
  {id:holder,type:'extrude',name:'Open-top block holder',component_id,mode:'new',profile:'rectangle',width:pocketWidth+2*wall,height:pocketDepth+2*wall,length:base+lip,origin:[x-clearance-wall,y-clearance-wall,z-base]},
  {id:uid(),type:'extrude',name:'Holder pocket',component_id,mode:'cut',target:holder,profile:'rectangle',width:pocketWidth,height:pocketDepth,length:lip+1,origin:[x-clearance,y-clearance,z]}];
 await act('manual',{operations});
 notice('Preparing holder preview with 0.4 mm clearance per side. Review it and click Keep change.');
}
function workMessage(d){if(d.work?.phase)return d.work.phase+' · Started '+new Date(d.work.started||d.work.created||d.updated).toLocaleTimeString()+'.';if(d.work?.kind==='tool_demo')return 'Listening to your explanation and reviewing video frames. Your model is unchanged.';if(d.work?.kind==='tool_adapt')return (d.work.phase||'AI is analyzing both parts…')+' Original holder preserved.';if(d.work?.kind==='tool_chat')return 'Studio AI is replying. Your model stays in place.';const seconds=Math.max(0,Math.floor((Date.now()-new Date(d.updated).getTime())/1000));const elapsed=Math.floor(seconds/60)+'m '+seconds%60+'s';const action=d.work?.kind==='tool_import'?'Importing hanger — converting and validating editable geometry. Dense STL files can take several minutes.':d.work?.kind==='tool_find_starting_design'?'Comparing saved hangers.':'Processing your change.';return action+' Elapsed: '+elapsed+'. The preview will appear automatically; no need to click again.';}
function notice(t,error=false){$('notice').textContent=t;$('notice').classList.toggle('error',error);}
async function read(url){const r=await fetch(url,{cache:'no-store'}),d=await r.json();if(!r.ok)throw Error(d.error||'Unable to reach the studio');return d;}
async function post(a){const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':token},body:JSON.stringify(a)}),d=await r.json();if(!r.ok)throw Error(d.error||'Could not save');return d;}
function run(fn){return async e=>{e?.preventDefault();if(busy)return;busy=true;try{await fn();}catch(e){notice(e.message,true);}finally{busy=false;}};}
function bind(id,fn){$(id).onclick=run(fn);}
function button(text,fn){const b=el('button',text);b.className='secondary';b.onclick=run(fn);return b;}
async function act(action,extra={}){if(action==='holder_position')extra={settings:workspaceSettings(),...extra};state=await post({action:'tool_'+action,project:state.id,serial:state.serial,...extra});await load(true);}
const settingIDs=['view-angle','target-visible','hanger-visible','holder-gizmo-space','holder-lock-view','holder-gizmo-snap','holder-gizmo-step','holder-gizmo-angle','selection-mode'];
function workspaceSettings(){return Object.fromEntries(settingIDs.filter(id=>$(id)).map(id=>[id,$(id).type==='checkbox'?$(id).checked:$(id).value]));}
function applyWorkspaceSettings(){for(const [id,value] of Object.entries(state.viewer_settings||{})){const n=$(id);if(!n)continue;if(n.type==='checkbox')n.checked=value;else n.value=value;}angle();if(state.target_tool){syncHolderGizmo();if(targetGroup)targetGroup.visible=$('target-visible').checked;group.visible=$('hanger-visible').checked;}}
async function recoverWorkspace(direction){await act(direction+'_workspace');gizmoUndo=[];gizmoRedo=[];gizmoSessionPose=poseNow();applyWorkspaceSettings();renderReliability();}
function renderReliability(){
 let panel=$('workspace-reliability');if(!panel){panel=el('details','');panel.id='workspace-reliability';panel.className='workspace-reliability';panel.append(el('summary','Workspace checks & recovery'));const body=el('div','');body.id='workspace-reliability-body';panel.append(body);$('model-title').closest('.model-card').prepend(panel);}
 const body=$('workspace-reliability-body');body.replaceChildren();const running=['queued','running'].includes(state.work?.status),p=state.preflight||{};
 const label=state.proposal?(state.current?'Proposal available · current saved model preserved':'Imported model preview · not yet kept'):'Current saved model';
 body.append(el('p',label+' · Saved '+new Date(state.updated).toLocaleString()));
 const actions=el('div','');actions.className='row';
 for(const [label,fn,disabled] of [
 ['Undo saved change',()=>recoverWorkspace('undo'),!state.undo_states?.length],['Redo saved change',()=>recoverWorkspace('redo'),!state.redo_states?.length],
 ['Save view settings',()=>act('viewer_settings',{settings:workspaceSettings()}),false],['Check AI connection',()=>act('health'),false],
 ['Protect mounting holes',()=>act('protect_mounts'),!(state.current||state.proposal)]]){const b=button(label,fn);b.disabled=running||disabled;actions.append(b);}body.append(actions);
 body.append(el('p','Saved undo restores geometry, placement, connection and settings together. Move Undo in the toolbar handles unsaved moves.'));
 if(state.recovery_points?.length){const row=el('div','');row.className='row';const choice=el('select','');choice.setAttribute('aria-label','Saved workspace');for(const p of state.recovery_points){const option=el('option',new Date(p.created).toLocaleString()+' · save '+p.serial+' · '+p.model);option.value=p.serial;choice.append(option);}const restore=button('Restore saved workspace',async()=>{await act('restore_workspace',{checkpoint:Number(choice.value)});gizmoUndo=[];gizmoRedo=[];gizmoSessionPose=poseNow();applyWorkspaceSettings();});restore.disabled=running;row.append(choice,restore);body.append(row);}
 body.append(el('p',(p.ai_configured?'AI configured; connection can be checked above.':'AI is not configured.')+' '+(p.missing_files?.length?'Missing files: '+p.missing_files.join(', '):'Project files available.')));
 for(const warning of p.warnings||[])body.append(el('p',warning));
 if(state.health)body.append(el('p',state.health.message+' · Checked '+new Date(state.health.checked).toLocaleString()));
 body.append(el('strong','Protected regions: '+(p.protected_regions||0)));
 for(const protection of state.protections||[]){const line=el('div',protection.text+' ');const b=button('Remove protection',()=>act('remove_protection',{protection:protection.id}));b.disabled=running;line.append(b);body.append(line);}
 body.append(el('p','Recent operations'));
 for(const job of state.recent_jobs||[]){body.append(el('div',job.kind.replace('tool_','').replaceAll('_',' ')+' · '+job.status+' · '+(job.error||job.outcome||job.phase||'')+(job.finished?' · '+new Date(job.finished).toLocaleString():'')));}
 const w=state.work;panel.querySelector('summary').textContent='Workspace checks & recovery'+(running?' · '+(w.phase||'Working'):w?.status==='failed'?' · Last operation failed':'');
}
function options(id,list,value){$(id).replaceChildren(...list.map(x=>{const o=el('option',x.label||x);o.value=x.value||x;return o;}));if(value&&list.some(x=>(x.value||x)===value))$(id).value=value;}
for(const id of ['capture-angle','source-angle'])options(id,angles);
options('view-angle',['perspective',...angles.filter(a=>a!=='detail')]);
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>{document.querySelector('.layout').dataset.active=b.dataset.tab;document.querySelectorAll('[data-tab]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));document.querySelectorAll('[data-panel]').forEach(x=>x.hidden=x.dataset.panel!==b.dataset.tab);};

const draftKey='tool-draft-'+(params.get('project')||'new');
try{$('correction-text').value=localStorage.getItem(draftKey)||'';}catch{}
$('correction-text').addEventListener('input',()=>{try{localStorage.setItem(draftKey,$('correction-text').value);}catch{}});
let identityTimer;
for(const id of ['name','brand','model','orientation','identity-confirmed'])$(id).addEventListener('change',()=>{clearTimeout(identityTimer);identityTimer=setTimeout(()=>{if(state&&!busy&&!['running','queued'].includes(state.work?.status)&&$('name').value.trim())$('identity').requestSubmit();},800);});

const newDesignUnits=unitControls(null);$('new-name').closest('label').after(newDesignUnits.row);
$('new-tool').onsubmit=run(async()=>{const d=await post({action:'tool_create',request_id:sessionStorage.getItem('new-tool-request')||(()=>{const id=uid();sessionStorage.setItem('new-tool-request',id);return id;})(),name:$('new-name').value});sessionStorage.removeItem('new-tool-request');localStorage.setItem('studio-length-unit:'+d.id,newDesignUnits.select.value);location.assign('/tool?project='+d.id);});
$('identity').onsubmit=run(()=>act('identity',{name:$('name').value,brand:$('brand').value,model:$('model').value,orientation:$('orientation').value||'Front not established',confirmed:$('identity-confirmed').checked}));
bind('compare',async()=>{document.querySelector('.main-view').classList.toggle('comparison');});
bind('find-photos',()=>act('references'));bind('build-shape',()=>act('build'));bind('retry-cad',()=>act('retry_geometry'));bind('approve-shape',()=>act('shape_approve'));
bind('keep',()=>act('decide',{decision:'keep'}));bind('reject',()=>act('decide',{decision:'reject'}));
bind('complete',()=>act('complete',{details_reviewed:$('details-reviewed').checked}));
bind('save-source',()=>act('review_source',{source:source.id,view:$('source-angle').value,confirmed:$('source-confirmed').checked,note:source.note||''}));
bind('analyze-source',()=>act('analyze',{source:source.id}));bind('read-measurements',()=>act('analyze',{source:source.id}));bind('import-cad',async()=>{if(source.mesh_view_asset)await showReference();else await act('import',{source:source.id});});
bind('lock',()=>act('lock',{feature:$('feature').value}));bind('unlock',()=>act('unlock',{feature:$('feature').value}));
bind('clear-mark',async()=>{points=[];draw();});

bind('fetch-reference',()=>act('fetch_reference',{url:$('reference-url').value}));
function openExportDialog(){
 const dialog=el('dialog',''),form=el('form',''),format=el('select',''),label=el('label','File format'),status=el('p','');
 format.setAttribute('aria-label','File format');
 format.append(new Option('STEP (.step) — editable CAD','step'),new Option('STL (.stl) — print mesh','stl'));label.append(format);
 const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>dialog.close();
 const save=el('button','Choose folder & save…');save.type='submit';
 form.append(el('h2','Export model'),label,el('p','Choose the destination folder and file name in the Save As window.'),status,cancel,save);dialog.append(form);document.body.append(dialog);
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 form.onsubmit=async e=>{
  e.preventDefault();let handle,writer;
  const revision=state.current,project=state.id,extension=format.value;
  try{
   if(state.proposal)throw Error('Save your current change first, then export the saved body.');
   if(!revision)throw Error('Create a solid body before exporting.');
   if(!window.showSaveFilePicker)throw Error('Folder selection requires opening Studio in Microsoft Edge or Chrome on this computer.');
   handle=await window.showSaveFilePicker({id:'studio-export',suggestedName:(state.identity.name.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').trim()||'Design')+'.'+extension,excludeAcceptAllOption:true,types:[{description:extension==='step'?'STEP CAD model':'STL print mesh',accept:{'application/octet-stream':['.'+extension]}}]});
   save.disabled=true;cancel.disabled=true;status.textContent='Exporting…';
   const response=await fetch('/api/tool_export?project='+encodeURIComponent(project)+'&revision='+encodeURIComponent(revision)+'&file=model.'+extension);
   if(!response.ok)throw Error('Could not export this model.');
   const data=await response.blob();if(!data.size)throw Error('Export was empty.');
   writer=await handle.createWritable();await writer.write(data);await writer.close();writer=null;
   status.textContent='Exported '+handle.name+' to your chosen folder.';save.hidden=true;cancel.textContent='Done';
  }catch(error){if(writer)await writer.abort().catch(()=>{});status.textContent=error.name==='AbortError'?'Export cancelled.':error.message;}
  finally{save.disabled=false;cancel.disabled=false;}
 };
 dialog.showModal();
}
function openLibrarySave(){
 const dialog=el('dialog','');
 const form=el('form','');
 const title=el('h2','Save to library');
 const label=el('label','Design name');
 const name=el('input','');
 name.value=state.identity.name;name.required=true;name.maxLength=120;
 label.append(name);
 const folderLabel=el('label','Folder');
 const folder=el('select','');folderLabel.append(folder);folder.required=true;
 let catalog;
 const offeredRevision=state.proposal?.revision?.id;
 const status=el('p',offeredRevision?'This design has a pending change. Keep it and save this revision to the selected folder.':'');status.setAttribute('role','status');
 const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>dialog.close();
 const save=el('button',offeredRevision?'Keep change and save':'Save');save.type='submit';
 form.append(title,label,folderLabel,status,cancel,save);save.disabled=true;
 read('/api/products').then(data=>{
  catalog=applyFolderLayout(data);
  const project=data.items.find(item=>item.project===state.id);
  const locations=[['3d Printing'],['Studio projects'],...data.folders,...customLibraryFolders(),...data.items.map(item=>item.folder)];
  const paths=[...new Set(locations.map(path=>JSON.stringify(path)))].sort((a,b)=>a.localeCompare(b));
  for(const path of paths)folder.add(new Option(JSON.parse(path).join(' / '),path));
  const stored=localStorage.getItem('studio-project-folder:'+state.id);
  const browsing=JSON.parse(sessionStorage.getItem('product-library:editor')||'{}').folder;
  folder.value=[customLibraryFolders().some(path=>JSON.stringify(path)===stored)?stored:null,JSON.stringify(state.library_folder),stored,JSON.stringify(browsing),JSON.stringify(project?.folder),paths[0]].find(value=>paths.includes(value));
  save.disabled=false;
 }).catch(error=>{status.textContent='Could not load library folders. '+error.message;});
 dialog.append(form);document.body.append(dialog);
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 form.onsubmit=async event=>{
  event.preventDefault();
  if(!name.value.trim()){name.focus();return;}
  save.disabled=true;cancel.disabled=true;status.textContent='Saving to library…';
  try{
   await load();
   if(['queued','running'].includes(state.work?.status))throw Error('Wait for the current operation to finish, then save.');
   if(state.proposal){
    if(!offeredRevision||offeredRevision!==state.proposal.revision?.id)throw Error('The preview has changed. Close this dialog and review it before saving.');
    const manual=state.proposal.kind==='manual';
    status.textContent='Keeping the change and saving to library…';await act('decide',{decision:'keep'});
    if(manual)document.dispatchEvent(new Event('studio-manual-close'));
   }
   const path=JSON.parse(folder.value);
   if(catalog.folder_save&&!customLibraryFolders().some(folder=>JSON.stringify(folder)===JSON.stringify(path))){
    await act('save_library',{name:name.value.trim(),folder:path});
    localStorage.removeItem('studio-project-folder:'+state.id);
   }else{
   if(!state.current||name.value.trim()!==state.identity.name){
    await act('identity',{...state.identity,name:name.value.trim(),orientation:state.orientation});
   }
   if(state.current)await act('save_library');
   localStorage.setItem('studio-project-folder:'+state.id,folder.value);
   }
   document.dispatchEvent(new CustomEvent('studio-library-filed',{detail:{folder:path}}));
   folder.disabled=true;
   status.textContent='Saved '+state.identity.name+' in '+path.join(' / ')+'.';
   name.disabled=true;save.hidden=true;cancel.textContent='Done';
  }catch(error){status.textContent=error.message;save.disabled=false;}
  finally{cancel.disabled=false;}
 };
 dialog.showModal();name.focus();name.select();
}
bind('save-library',openLibrarySave);
bind('plan-change',()=>act('assist_plan',{text:$('correction-text').value,selection:{face:modelSelection,edges:[...selectedEdges.values()]}}));
bind('check-model',()=>act('compare'));
bind('use-pdf-page',()=>act('pdf_page',{source:source.id,page:Number($('pdf-page').value)}));
function renderAssistant(){
 if(planTarget){scene.remove(planTarget);planTarget.geometry.dispose();planTarget.material.dispose();planTarget=null;}
 const target=$('edit-plan');target.replaceChildren();const e=state.edit_plan;
 if(e){target.append(el('p',e.plan.description));if(!e.plan.question&&e.base===state.current&&!state.proposal){const b=e.plan.target_bounds;planTarget=new THREE.Box3Helper(new THREE.Box3(new THREE.Vector3(...b.slice(0,3)),new THREE.Vector3(...b.slice(3))),0xffb000);scene.add(planTarget);target.append(el('p','The amber box marks the planned edit area.'));}if(e.plan.question)target.append(el('p',e.plan.question));else if(e.base===state.current&&!state.proposal)target.append(button('Build and check this change',()=>act('assist_run')));else target.append(el('p','This plan is no longer current. Plan the change again.'));}
 const panel=$('visual-review');panel.replaceChildren();const r=state.visual_review;
 if(!r){panel.append(el('p','Run a reference check to see visible differences.'));return;}
 const active=state.proposal?.revision.id||state.current;
 panel.append(el('p',(r.revision!==active?'Previous revision review: ':'')+r.summary));
 panel.append(el('p','Visual review: '+r.status.replaceAll('_',' ')+'. This is not a dimensional or physical fit check.'));
 const issues=el('details','');issues.append(el('summary',(r.issues||[]).length+' visible differences'));for(const issue of r.issues||[])issues.append(el('p',issue));panel.append(issues);
 for(const p of r.pairs||[]){const detail=el('details','');detail.append(el('summary',p.view+' · '+p.confidence+' confidence'));const im=el('img','');im.alt='Reference and closest model view';im.style.width='100%';im.src='/api/tool_source?project='+state.id+'&source='+p.source_id+'&format=comparison&revision='+r.revision;detail.append(im,el('p',p.note));panel.append(detail);}
 if(r.revision===state.current&&r.status==='needs_changes'&&!state.proposal)panel.append(button('Plan fixes for these differences',()=>act('assist_plan',{text:'Correct these visible differences: '+r.issues.join('; ')})));
}

bind('interpret',async()=>{if(!source?.mime.startsWith('image/'))throw Error('Choose a photo or save a video frame first');await act('mark',{source:source.id,points,text:$('correction-text').value,model_selection:modelSelection});selectedCorrection=state.corrections.at(-1).id;await act('interpret',{correction:selectedCorrection});});
$('measurement').onsubmit=run(()=>act('measurement',{source:source.id,value_mm:Number($('measure-value').value),feature:$('measure-feature').value,axis:$('measure-axis').value,model_span:modelPoints.length===2?modelPoints[0].distanceTo(modelPoints[1]):null,points:modelPoints.map(x=>x.toArray()),confirmed:true}));
bind('pick-span',async()=>{picking=true;modelPoints=[];$('measure-axis').value='selected';$('span-status').textContent='Click the two contact points on the current model.';await show('current');});
let sliceScene=null,previousNav='select';
const scene=new THREE.Scene();let camera=new THREE.PerspectiveCamera(40,1,.01,20000);const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});camera.up.set(0,0,1);renderer.setPixelRatio(Math.min(devicePixelRatio,2));$('viewer').append(renderer.domElement);let controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;scene.add(new THREE.HemisphereLight(0xfffcf6,0xb8b6b2,1.25));
const light=new THREE.DirectionalLight(0xfffaf2,2.1);
const viewLightOffset=new THREE.Vector3(-.55,.85,.65).normalize();
scene.add(light,light.target);
function updateViewLight(){
 light.target.position.copy(controls.target);
 light.position.copy(viewLightOffset).applyQuaternion(camera.quaternion).multiplyScalar(300).add(controls.target);
}let group=new THREE.Group(),box=null,planTarget=null;scene.add(group);
function visualLabel(label){
 const canvas=document.createElement('canvas');canvas.width=1024;canvas.height=256;const c=canvas.getContext('2d');c.fillStyle='#111315';c.fillRect(0,0,1024,256);
 if(label.kind==='bauer_side'){c.fillStyle='#fff';c.font='italic 900 138px Arial';c.fillText('2',30,163);c.font='bold 32px Arial';c.fillText('AH',75,211);c.fillRect(212,34,5,184);c.font='italic 900 107px Arial';c.fillText('Bauer',254,129);c.font='bold 43px Arial';c.fillText('LITHIUM-ION  20V',253,205);}
 else{c.fillStyle='#a5a6a5';for(let i=0;i<3;i++)c.fillRect(85+i*172,62,67,132);c.strokeStyle='#eee';c.lineWidth=16;c.strokeRect(700,62,182,132);c.fillStyle='#eee';c.fillRect(882,100,24,54);}
 const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;
 const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(label.corners.flat(),3));g.setAttribute('uv',new THREE.Float32BufferAttribute([0,0,1,0,1,1,0,1],2));g.setIndex([0,1,2,0,2,3]);g.computeVertexNormals();return new THREE.Mesh(g,new THREE.MeshStandardMaterial({map:texture,roughness:.8,side:THREE.DoubleSide}));
}

// Build visible creases across the whole body so coplanar triangle seams disappear.
function addBodyOutlines(group){
 const bodies=new Map();
 for(const face of group.children){
  const key=face.userData.body;
  if(!bodies.has(key))bodies.set(key,{positions:[],indices:[]});
  const body=bodies.get(key),geometry=face.geometry,offset=body.positions.length/3;
  for(const value of geometry.attributes.position.array)body.positions.push(value);
  for(const index of geometry.index.array)body.indices.push(offset+index);
  face.material.polygonOffset=true;
  face.material.polygonOffsetFactor=1;
  face.material.polygonOffsetUnits=1;
 }
 for(const [body,data] of bodies){
  const surface=new THREE.BufferGeometry();
  surface.setAttribute('position',new THREE.Float32BufferAttribute(data.positions,3));
  surface.setIndex(data.indices);
  const outline=new THREE.LineSegments(new THREE.EdgesGeometry(surface,18),
   new THREE.LineBasicMaterial({color:0x292724,depthTest:true,depthWrite:false}));
  surface.dispose();
  outline.userData.body=body;
  outline.raycast=()=>{};
  group.add(outline);
 }
}
function mesh(v,color,id,selectable=false){const g=new THREE.Group();for(const f of v.faces){const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(f.positions.flat(),3));geo.setIndex(f.triangles.flat());geo.computeVertexNormals();const m=new THREE.Mesh(geo,new THREE.MeshStandardMaterial({color,roughness:.65,side:THREE.DoubleSide}));m.userData.selectable=selectable;m.userData.feature=id;m.userData.face=f.id;m.userData.descriptor=f.descriptor;m.userData.body=f.body;m.userData.normal=f.normal;g.add(m);}if((id==='base'&&(!selectable||!v.appearance_regions))||id==='battery-reference')addBodyOutlines(g);return g;}
function angle(){if(!box)return;const center=new THREE.Vector3(...[0,1,2].map(i=>(box[i]+box[i+3])/2)),size=Math.max(...[0,1,2].map(i=>box[i+3]-box[i]));const dir={left:[-1,0,0],right:[1,0,0],front:[0,1,0],back:[0,-1,0],top:[0,0,1],bottom:[0,0,-1],'front-left':[-1,1,1],'front-right':[1,1,1],'back-left':[-1,-1,1],'back-right':[1,-1,1],'underside-angle':[1,1,-1],perspective:[1.2,1.5,1]}[$('view-angle').value];camera.up.set(0,['top','bottom'].includes($('view-angle').value)?1:0,['top','bottom'].includes($('view-angle').value)?0:1);controls.target.copy(center);camera.position.copy(center.add(new THREE.Vector3(...dir).normalize().multiplyScalar(size*2.3*Math.max(1,1/camera.aspect))));if(camera.isOrthographicCamera){const half=size*1.15*Math.max(1,1/camera.aspect);camera.top=half;camera.bottom=-half;camera.left=-half*camera.aspect;camera.right=half*camera.aspect;camera.zoom=1;camera.updateProjectionMatrix();}controls.update();}
// Wheel zoom remains available while orbit and part movement are locked.
$('viewer').addEventListener('wheel',e=>{
 const canvas=renderer.domElement,sketching=canvas.classList.contains('studio-grid-foreground');
 if(e.target!==canvas && !(sketching && e.target.closest('.line-dimensions')))return;
 e.preventDefault();e.stopImmediatePropagation();
 if(gizmoDrag)return;
 const pixels=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1);
 const factor=Math.exp(Math.max(-1,Math.min(1,pixels*.0015)));
 // Keep the sketch point beneath the pointer fixed as the view changes scale.
 const rect=canvas.getBoundingClientRect();
 const anchor=new THREE.Vector3((e.clientX-rect.left)*2/rect.width-1,1-(e.clientY-rect.top)*2/rect.height,controls.target.clone().project(camera).z);
 const before=sketching?anchor.clone().unproject(camera):null;
 if(camera.isOrthographicCamera){
  camera.zoom=Math.max(.02,Math.min(200,camera.zoom/factor));camera.updateProjectionMatrix();
 }else{
  const offset=camera.position.clone().sub(controls.target),distance=offset.length();
  if(distance>0)camera.position.copy(controls.target).add(offset.multiplyScalar(Math.max(.1,Math.min(15000,distance*factor))/distance));
 }
 camera.updateMatrixWorld(true);
 if(sketching){
  anchor.z=controls.target.clone().project(camera).z;
  const shift=before.sub(anchor.unproject(camera));camera.position.add(shift);controls.target.add(shift);camera.updateMatrixWorld(true);
  canvas.dispatchEvent(new CustomEvent('studio-sketch-zoom',{detail:{clientX:e.clientX,clientY:e.clientY,overCanvas:e.target===canvas}}));
 }
}, {capture:true,passive:false});
let emptyGrid,sketchGridActive=false;
document.addEventListener('studio-plane-grid',event=>{
 sketchGridActive=event.detail;
 setCADGrid(document.querySelector('[data-ground-grid]')?.checked??true);
});
function showEmptyWorkspace(visible,keepCamera=false){
 document.body.classList.toggle('cad-empty-design',visible);
 if(emptyGrid)emptyGrid.visible=!sketchGridActive&&visible&&(document.querySelector('#cad-browser input[type=checkbox][data-ground-grid]')?.checked??true);
 if(!visible||emptyGrid)return;
 emptyGrid=new THREE.Group();scene.add(emptyGrid);
 const line=(a,b,color)=>{
  const geometry=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...a),new THREE.Vector3(...b)]);
  emptyGrid.add(new THREE.Line(geometry,new THREE.LineBasicMaterial({color})));
 };
 const label=(value,x,y)=>{
  const canvas=document.createElement('canvas');canvas.width=96;canvas.height=32;
  const c=canvas.getContext('2d');c.font='24px Segoe UI';c.fillStyle='#707070';c.textAlign='center';c.fillText(String(value),48,25);
  const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(canvas),depthWrite:false}));
  sprite.position.set(x,y,.1);sprite.scale.set(12,4,1);emptyGrid.add(sprite);
 };
 const inches=lengthUnit(state?.id)==='in',step=inches?5.08:5,extent=step*50;
 for(let i=-50;i<=50;i++){
  const n=i*step,color=Math.abs(i)===50?0x969696:i%10===0?0xc6c6c6:0xe8e8e8;
  line([-extent,n,0],[extent,n,0],i===0?0xf18a8a:color);
  line([n,-extent,0],[n,extent,0],i===0?0x8adf89:color);
  if(i%10===0){const value=inches?i/5:n;label(value,n,-extent-4);label(value,extent+4,n);}
 }
 if(keepCamera){emptyGrid.visible=!sketchGridActive&&(document.querySelector('[data-ground-grid]')?.checked??true);return;}
 controls.target.set(0,0,0);camera.position.set(250,-250,250);camera.up.set(0,0,1);
 controls.update();cubeProjection(false,true);
 camera.top=145;camera.bottom=-145;camera.left=-145*camera.aspect;camera.right=145*camera.aspect;camera.updateProjectionMatrix();
}
document.addEventListener('studio-units-changed',()=>{
 if(!emptyGrid)return;
 emptyGrid.removeFromParent();emptyGrid.traverse(o=>{o.geometry?.dispose();o.material?.map?.dispose();o.material?.dispose();});emptyGrid=null;
 if(document.body.classList.contains('cad-empty-design'))showEmptyWorkspace(true,true);
});
let cadGrid=null;
function setCADGrid(visible){if(!cadGrid){cadGrid=new THREE.GridHelper(200,20,0xb6bdc5,0xd6dbe0);cadGrid.rotation.x=Math.PI/2;scene.add(cadGrid);}cadGrid.visible=!sketchGridActive&&visible&&!!box;if(emptyGrid)emptyGrid.visible=!sketchGridActive&&visible&&!box;if(box){const size=Math.max(box[3]-box[0],box[4]-box[1],box[5]-box[2],20);cadGrid.scale.setScalar(size/60);cadGrid.position.set((box[0]+box[3])/2,(box[1]+box[4])/2,box[2]-.05);}}
function setCADNavigation(mode){cadNavigation=mode;controls.enabled=true;controls.mouseButtons.LEFT=mode==='orbit'?THREE.MOUSE.ROTATE:mode==='pan'?THREE.MOUSE.PAN:null;controls.mouseButtons.MIDDLE=THREE.MOUSE.PAN;controls.mouseButtons.RIGHT=THREE.MOUSE.ROTATE;}
renderer.domElement.addEventListener('pointerdown',e=>{if(document.body.classList.contains('cad-desktop'))controls.mouseButtons.MIDDLE=e.shiftKey?THREE.MOUSE.ROTATE:THREE.MOUSE.PAN;},true);
const selectionLabel=el('label','Select '),selectionMode=el('select','');selectionMode.id='selection-mode';selectionMode.append(new Option('Faces','faces'),new Option('Edges','edges'),new Option('Faces & Edges','faces_edges'));selectionLabel.append(selectionMode);$('fit').after(selectionLabel);const cornerGuides=new THREE.Group();cornerGuides.visible=false;scene.add(cornerGuides);
$('view-angle').onchange=angle;bind('fit',async()=>angle());
async function showReference(){clearFaceHighlight();selectedFaces.clear();selectedCorners.clear();corners=[];clearEdges();modelSelection=null;const v=await read(sourceURL(source)+'&format=view');group.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});scene.remove(group);group=mesh(v,0x8b9298,'reference');scene.add(group);box=v.bounds;angle();viewKey='reference-'+source.id;shown='reference';$('empty').hidden=true;$('model-title').textContent='STL reference mesh';$('revision-status').textContent='Reference only. Your editable model is unchanged.';$('unknowns').textContent='A mesh does not retain editable CAD faces or feature history.';}
let historyView=null;
// Cache revision-specific display geometry so refreshing a project can redraw it immediately.
async function savedModelView(which,revision){
 const url='/api/tool_view?project='+state.id+'&revision='+encodeURIComponent(which);
 const key=url+'&snapshot='+encodeURIComponent(revision.assets['view.json'])+'&step='+encodeURIComponent(revision.assets['model.step']||'');
 let cache;
 try{
  cache=await window.caches.open('studio-model-views-v1');
  const hit=await cache.match(key);
  if(hit)return await hit.json();
 }catch{}
 const view=await read(url);
 if(cache)cache.put(key,new Response(JSON.stringify(view))).catch(()=>{});
 return view;
}
async function show(which='current',temporary=null){if(historyView&&which==='current'&&state.current===historyView.revision&&!temporary)return;if(historyView&&state.current!==historyView.revision)historyView=null;const rev=(which==='preview'?state.proposal?.revision:state.revisions.find(x=>x.id===(which==='current'?state.current:which)))||(temporary?{id:'working',manual:true,created:Date.now(),note:'',bounds:temporary.bounds}:null);showEmptyWorkspace(!rev&&!state.target_tool);if(!rev){checkView=null;checkRevision=null;document.dispatchEvent(new Event('checks-close'));manualCAD.setView({bodies:[],faces:[],edges:[]});group.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});group.clear();viewKey='';shown=which;$('empty').hidden=false;$('model-title').textContent='No saved model in this view';$('revision-status').textContent='';await showTarget();return;}const key=temporary?'history-'+rev.id+'-'+Date.now():which+'-'+rev.id;if(viewKey===key){shown=which;$('model-title').textContent=which==='preview'?'Proposed change — review before keeping':which==='current'?'Current tool model':'Original holder — feature review';await showTarget();return;}const v=temporary||await savedModelView(which,rev);clearFaceHighlight();selectedFaces.clear();selectedCorners.clear();corners=[];clearEdges();modelSelection=null;document.dispatchEvent(new Event('checks-close'));viewKey=key;shown=which;
checkView=temporary?null:v;checkRevision=temporary?null:{id:rev.id,key,preview:which==='preview'};group.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});scene.remove(group);group=new THREE.Group();scene.add(group);if(v.appearance_regions){const selectable=mesh(v,0x303030,'base',true);selectable.traverse(o=>{if(o.material){o.material.colorWrite=false;o.material.depthWrite=false;}});group.add(selectable);for(const region of v.appearance_regions)group.add(mesh(region.view,region.color,'base'));}else group.add(mesh(v,0xa0a0a0,'base',true));renderChangePreview(v,which==='preview');for(const label of v.visual_labels||[])group.add(visualLabel(label));for(const f of v.tool_features||[])group.add(mesh(f.view,/^#[0-9a-f]{6}$/i.test(f.color)?f.color:0x367f89,f.id));cadEdges=v.edges||[];buildEdgeGuides();corners=v.corners||[];for(const child of [...cornerGuides.children]){child.geometry.dispose();child.material.dispose();cornerGuides.remove(child);}const cornerGeo=new THREE.BufferGeometry().setFromPoints(corners.map(c=>new THREE.Vector3(...c.point)));cornerGuides.add(new THREE.Points(cornerGeo,new THREE.PointsMaterial({color:0x35d9ff,size:7,sizeAttenuation:false,depthTest:true,depthWrite:false})));box=v.bounds||rev.bounds;if(cadGrid&&box){const size=Math.max(box[3]-box[0],box[4]-box[1],box[5]-box[2],20);cadGrid.scale.setScalar(size/60);cadGrid.position.set((box[0]+box[3])/2,(box[1]+box[4])/2,box[2]-.05);}manualCAD.setView(v);angle();startLiftReview(v);$('empty').hidden=true;$('model-title').textContent=which==='preview'?'Proposed change — review before keeping':which==='current'?'Current tool model':'Original holder — feature review';$('revision-status').textContent=new Date(rev.created).toLocaleString()+' · '+(rev.manual?'Dimensioned CAD · millimetres':rev.scaled?'Scaled from reviewed measurements':'Proportions under review')+' · '+rev.note;$('unknowns').textContent=(rev.unknowns||[]).join(' · ');await showTarget();}
function renderChangePreview(v,enabled){
 document.getElementById('change-preview-legend')?.remove();
 if(!enabled||!v.change_preview)return;
 const delta=v.change_preview,legend=document.createElement('label');legend.id='change-preview-legend';legend.className='change-preview-legend';
 const toggle=document.createElement('input');toggle.type='checkbox';toggle.checked=true;
 const overlays=new THREE.Group();group.add(overlays);
 for(const [name,color] of [['added',0x24b36b],['removed',0xe45151]]){
  if(!delta[name]?.faces?.length)continue;
  const shape=mesh(delta[name],color,'change-'+name);
  shape.traverse(o=>{if(o.material){o.material.transparent=true;o.material.opacity=name==='removed'?.45:.8;o.material.depthWrite=false;o.material.polygonOffset=true;o.material.polygonOffsetFactor=-3;o.material.polygonOffsetUnits=-3;o.raycast=()=>{};}});overlays.add(shape);
 }
 toggle.onchange=()=>overlays.visible=toggle.checked;
 legend.append(toggle,document.createTextNode(delta.unavailable?'Change colors unavailable; inspect the result':'Show changes: green = added, red = removed'));
 if(delta.unavailable)toggle.hidden=true;
 $('viewer').append(legend);
}
bind('show-current',()=>show('current'));bind('show-preview',()=>show('preview'));
new ResizeObserver(()=>{const w=$('viewer').clientWidth,h=$('viewer').clientHeight;if(w&&h){renderer.setSize(w,h,false);camera.aspect=w/h;if(camera.isOrthographicCamera){const half=(camera.top-camera.bottom)/2;camera.left=-half*camera.aspect;camera.right=half*camera.aspect;}camera.updateProjectionMatrix();}}).observe($('viewer'));
renderer.setAnimationLoop(()=>{syncHolderGizmo();if(controls.enabled)controls.update();faceExtrude?.update();angularGizmo?.update();for(const gizmo of edgeDistanceGizmos)gizmo.update();updateViewLight();renderer.render(sliceScene||scene,camera);updateViewCube();});
function sketchSurface(hit){
 const point=group.worldToLocal(hit.point.clone()),normal=(hit.normal||hit.face.normal).clone().transformDirection(hit.object.matrixWorld).transformDirection(group.matrixWorld.clone().invert());
 if(hit.object.userData.descriptor?.kind==='CYLINDER'){
  let best=null;
  for(const edge of cadEdges){if(edge.body!==hit.object.userData.body||!edge.circle)continue;const c=edge.circle,axis=new THREE.Vector3(...c.normal).normalize(),center=new THREE.Vector3(...c.center),radial=point.clone().sub(center);radial.addScaledVector(axis,-radial.dot(axis));const error=Math.abs(radial.length()-c.radius);if(!best||error<best.error)best={error,c,radial,axis,center};}
  if(best&&best.radial.length()>1e-8&&best.error<.5){const radial=best.radial.normalize();normal.copy(radial);point.copy(best.center).addScaledVector(best.axis,group.worldToLocal(hit.point.clone()).sub(best.center).dot(best.axis)).addScaledVector(radial,best.c.radius);}
 }
 return {sketch_normal:normal.toArray(),sketch_point:point.toArray()};
}
let down=null;renderer.domElement.onpointerdown=e=>down=[e.clientX,e.clientY];renderer.domElement.onpointerup=e=>{if(document.body.classList.contains('cad-desktop')&&(e.button!==0||(cadNavigation!=='select'&&!matePick&&!picking)))return;if(batteryFacePicking||Date.now()<batteryFaceClickUntil)return;if(gizmoEnabled()||gizmoPick||Date.now()<gizmoClickUntil)return;if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;if(matePick){pickMate(e);return;}const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const hits=ray.intersectObjects(group.children,true).filter(h=>h.object.userData.selectable);if(!['current','preview'].includes(shown))return;if(!picking&&selectionMode.value==='edges'){selectEdge(e,r);return;}if(!picking&&selectionMode.value==='faces_edges'){const edge=edgeAt(e,r);if(edge){selectEdge(e,r,edge);return;}}if(!hits.length)return;if(shown==='preview'&&picking){notice('Select Current model before measuring.');return;}if(picking){modelPoints.push(hits[0].point.clone());$('span-status').textContent=modelPoints.length===1?'First point selected. Select the second.':'Selected span: '+modelPoints[0].distanceTo(modelPoints[1]).toFixed(3)+' model units';if(modelPoints.length===2)picking=false;}else{const hit=hits[0];modelSelection={revision:shown==='preview'?state.proposal.revision.id:state.current,face:hit.object.userData.face,descriptor:hit.object.userData.descriptor,body:hit.object.userData.body,normal:hit.object.userData.normal,...sketchSurface(hit),point:group.worldToLocal(hit.point.clone()).toArray()};const id='face:'+hit.object.userData.face;if(selectedFaces.has(id)){selectedFaces.delete(id);}else{if(!(e.ctrlKey||e.metaKey)){selectedCorners.clear();selectedFaces.clear();}selectedFaces.set(id,modelSelection);}modelSelection=Array.from(selectedFaces.values()).at(-1)||null;if(![...$('feature').options].some(o=>o.value===id))$('feature').append(new Option('Selected CAD face',id));$('feature').value=modelSelection?'face:'+modelSelection.face:'';highlight(true);document.dispatchEvent(new CustomEvent('cad-face-selected',{detail:modelSelection}));document.dispatchEvent(new CustomEvent('cad-face-picked',{detail:{face:hit.object.userData.face,body:hit.object.userData.body,additive:e.ctrlKey||e.metaKey}}));document.dispatchEvent(new CustomEvent('cad-body-picked',{detail:{body:hit.object.userData.body}}));}};
const edgeGuides=new THREE.Group(),edgeHighlights=new THREE.Group();scene.add(edgeGuides,edgeHighlights);const selectedEdges=new Map();let cadEdges=[];
try{selectionMode.value=localStorage.getItem('tool-selection-mode')==='edges'?'edges':'faces';}catch{}
selectionMode.onchange=()=>{edgeHighlights.visible=edgeGuides.visible=['edges','faces_edges'].includes(selectionMode.value);renderer.domElement.style.cursor='grab';try{localStorage.setItem('tool-selection-mode',selectionMode.value);}catch{}};
bind('preview-fillet',async()=>{if(shown!=='current')throw Error('Select Current model before applying a roundover');if(!selectedEdges.size)throw Error('Select one or more edges first');await act('fillet',{revision:state.current,edges:[...selectedEdges.keys()],radius:Number($('fillet-radius').value)});});
let faceHighlights=[];const selectedFaces=new Map(),selectedCorners=new Map();let corners=[];
function clearEdges(){for(const o of [...edgeHighlights.children]){o.geometry.dispose();o.material.dispose();edgeHighlights.remove(o);}selectedEdges.clear();cadEdges=[];for(const o of [...edgeGuides.children]){o.geometry.dispose();o.material.dispose();edgeGuides.remove(o);}$('edge-count').textContent='No edges selected.';}
function buildEdgeGuides(){for(const o of [...edgeGuides.children]){o.geometry.dispose();o.material.dispose();edgeGuides.remove(o);}for(const edge of cadEdges){const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints(edge.points.map(p=>new THREE.Vector3(...p))),new THREE.LineBasicMaterial({color:0x38c9e5,depthTest:true,transparent:true,opacity:0}));line.userData.edge=edge.id;edgeGuides.add(line);}edgeGuides.visible=['edges','faces_edges'].includes(selectionMode.value);}
document.addEventListener('studio-combine-preview',e=>{if(e.detail?.view)edgeGuides.visible=false;});
document.addEventListener('studio-combine-close',()=>{edgeGuides.visible=['edges','faces_edges'].includes(selectionMode.value);});
function edgeAt(e,r){
 camera.updateMatrixWorld();edgeGuides.updateMatrixWorld(true);group.updateMatrixWorld(true);
 const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);
 const distance=camera.position.distanceTo(controls.target),pixelWorld=camera.isOrthographicCamera?(camera.top-camera.bottom)/(camera.zoom*r.height):2*distance*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))/r.height;
 const hitRadius=selectionMode.value==='faces_edges'?6:14;ray.params.Line.threshold=pixelWorld*hitRadius;
 const candidates=ray.intersectObjects(edgeGuides.children,false);
 let best=null,score=Infinity;
 for(const hit of candidates){
  const p=hit.point.clone(),screen=p.clone().project(camera);
  const pixels=Math.hypot(r.left+(screen.x+1)*r.width/2-e.clientX,r.top+(1-screen.y)*r.height/2-e.clientY);if(pixels>hitRadius)continue;
  const visibility=new THREE.Raycaster();visibility.setFromCamera(new THREE.Vector2(screen.x,screen.y),camera);
  const face=visibility.intersectObjects(group.children,true).find(h=>h.object.userData.selectable);
  if(face&&face.distance+Math.max(.08,pixelWorld*.6)<p.distanceTo(visibility.ray.origin))continue;
  const rank=pixels+hit.distance*1e-7;
  if(rank<score){score=rank;best=cadEdges.find(edge=>edge.id===hit.object.userData.edge);}
 }
 return best;
}
let hoveredEdge=null;
renderer.domElement.addEventListener('pointermove',e=>{
 if(!['edges','faces_edges'].includes(selectionMode.value)||e.buttons)return;
 const previous=hoveredEdge?.id;hoveredEdge=edgeAt(e,renderer.domElement.getBoundingClientRect());renderer.domElement.style.cursor=hoveredEdge?'pointer':'grab';if(previous!==hoveredEdge?.id)drawEdgeHighlights();
 for(const line of edgeGuides.children){const selected=selectedEdges.has(line.userData.edge),hover=hoveredEdge?.id===line.userData.edge;line.material.color.set(selected?0xffbb32:hover?0xffffff:0x38c9e5);line.material.opacity=selected||hover?1:0;}
});
function drawEdgeHighlights(){
 for(const o of [...edgeHighlights.children]){o.geometry.dispose();o.material.dispose();edgeHighlights.remove(o);}
 const targets=new Map(selectedEdges);if(hoveredEdge&&!targets.has(hoveredEdge.id))targets.set(hoveredEdge.id,hoveredEdge);
 const width=box?Math.max(...[0,1,2].map(i=>box[i+3]-box[i]))*.005:0.4;
 for(const edge of targets.values()){
  const path=new THREE.CurvePath();for(let i=1;i<edge.points.length;i++){const a=new THREE.Vector3(...edge.points[i-1]),b=new THREE.Vector3(...edge.points[i]);if(a.distanceTo(b)>1e-7)path.add(new THREE.LineCurve3(a,b));}if(!path.curves.length)continue;
  const selected=selectedEdges.has(edge.id),overlay=new THREE.Mesh(new THREE.TubeGeometry(path,Math.max(24,edge.points.length*2),width,6,false),new THREE.MeshBasicMaterial({color:selected?0xffb000:0xffffff,depthTest:false,depthWrite:false}));overlay.renderOrder=40;edgeHighlights.add(overlay);
 }
 edgeHighlights.visible=['edges','faces_edges'].includes(selectionMode.value);
}
function selectEdge(e,r,candidate=null){
 const best=candidate||edgeAt(e,r);
 if(!best){notice("No visible edge at that spot. Zoom closer and click the edge line.");return;}
 if(selectedEdges.has(best.id))selectedEdges.delete(best.id);else{if(!(e.ctrlKey||e.metaKey))selectedEdges.clear();selectedEdges.set(best.id,best);}
 for(const line of edgeGuides.children){const picked=selectedEdges.has(line.userData.edge);line.material.color.set(picked?0xffbb32:0x38c9e5);line.material.opacity=picked?1:.65;line.material.depthTest=!picked;line.renderOrder=picked?25:0;}
 drawEdgeHighlights();$('edge-count').textContent=selectedEdges.size+' edge'+(selectedEdges.size===1?'':'s')+' selected.';notice($('edge-count').textContent);document.dispatchEvent(new CustomEvent('cad-edge-selected',{detail:{...best,additive:e.ctrlKey||e.metaKey}}));
}
function cornerAt(e,r){
 let best=null,distance=16;
 for(const c of corners){const world=new THREE.Vector3(...c.point),p=world.clone().project(camera);if(p.z < -1||p.z>1)continue;
 const d=Math.hypot(r.left+(p.x+1)*r.width/2-e.clientX,r.top+(1-p.y)*r.height/2-e.clientY);if(d>=distance)continue;
 const check=new THREE.Raycaster();check.setFromCamera(new THREE.Vector2(p.x,p.y),camera);
 const first=check.intersectObjects(group.children,true).find(h=>h.object.userData.selectable);
 if(first&&first.distance+Math.max(...[0,1,2].map(i=>box[i+3]-box[i]))*.003<world.distanceTo(check.ray.origin))continue;
 best=c;distance=d;
 }
 return best;
}

document.addEventListener('keydown',e=>{if(e.key!=='Escape'||document.querySelector('.studio-sketch-dialog'))return;clearFaceHighlight();selectedFaces.clear();selectedCorners.clear();selectedEdges.clear();hoveredEdge=null;drawEdgeHighlights();$('edge-count').textContent='No edges selected.';modelSelection=null;});
function clearFaceHighlight(){for(const overlay of faceHighlights){scene.remove(overlay);overlay.geometry.dispose();overlay.material.dispose();}faceHighlights=[];}
function highlight(keepSelection=false,faceColor=0xffbb32){
 clearFaceHighlight();const value=$('feature').value;
 if(keepSelection!==true){selectedCorners.clear();selectedFaces.clear();if(value.startsWith('face:'))selectedFaces.set(value,null);}
 group.traverse(o=>{if(o.material?.emissive)o.material.emissive.set(o.userData.feature===value?0x48330b:0x000000);
 if(o.userData.selectable&&selectedFaces.has('face:'+o.userData.face)){
  const overlay=new THREE.Mesh(o.geometry.clone(),new THREE.MeshBasicMaterial({color:faceColor,transparent:true,opacity:.78,side:THREE.DoubleSide,depthTest:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4}));
  overlay.position.copy(group.position);overlay.quaternion.copy(group.quaternion);overlay.renderOrder=20;overlay.raycast=()=>{};scene.add(overlay);faceHighlights.push(overlay);
 }});
 for(const c of selectedCorners.values()){const g=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...c.point)]);const dot=new THREE.Points(g,new THREE.PointsMaterial({color:0xffbb32,size:16,sizeAttenuation:false,depthTest:false,depthWrite:false}));dot.renderOrder=30;scene.add(dot);faceHighlights.push(dot);}
 notice(selectedCorners.size+' corner'+(selectedCorners.size===1?'':'s')+' and '+selectedFaces.size+' face'+(selectedFaces.size===1?'':'s')+' highlighted.');
}
$('feature').onchange=highlight;
function sourceURL(s){return '/api/tool_source?project='+state.id+'&source='+s.id+'&page='+(s.pdf_page||1);}
function selectSource(){source=state.sources.find(x=>x.id===$('source-select').value);if(!source)return;points=[];$('pdf-controls').hidden=source.mime!=='application/pdf';$('pdf-page').value=source.pdf_page||1;const image=source.mime.startsWith('image/')||source.mime==='application/pdf',video=source.mime.startsWith('video/');$('reference').hidden=!image;$('markup').hidden=!image;$('source-video').hidden=!video;$('frame').hidden=!video;$('import-cad').hidden=!['application/step','model/step','model/stl'].includes(source.mime);$('import-cad').textContent=source.mime==='model/stl'&&!state.target_tool?'View STL reference':'Preview imported STEP';$('source-confirmed').checked=source.identity_confirmed;$('source-angle').value=source.view;$('source-note').textContent=[source.quality,source.identity_result,source.note].filter(Boolean).join(' · ');if(image){$('reference').src=sourceURL(source);$('overlay').src=sourceURL(source);}if(video)$('source-video').src=sourceURL(source);$('source-link').replaceChildren();if(source.page){const a=el('a','Original reference page');if(/^https:\/\//.test(source.page)){a.href=source.page;a.target='_blank';a.rel='noopener';$('source-link').append(a);}}if(angles.includes(source.view)&&source.view!=='detail'){$('view-angle').value=source.view;angle();}}
$('source-select').onchange=selectSource;
function draw(){const c=$('markup'),im=$('reference');c.width=im.clientWidth;c.height=im.clientHeight;const ctx=c.getContext('2d');ctx.strokeStyle='#f04432';ctx.lineWidth=3;ctx.beginPath();points.forEach((p,i)=>i?ctx.lineTo(p[0]*c.width,p[1]*c.height):ctx.moveTo(p[0]*c.width,p[1]*c.height));ctx.stroke();if(points.length===1){ctx.beginPath();ctx.arc(points[0][0]*c.width,points[0][1]*c.height,6,0,7);ctx.stroke();}}
$('reference').onload=draw;new ResizeObserver(draw).observe($('photo-wrap'));let marking=false;
function mark(e){const r=$('markup').getBoundingClientRect();if(points.length<200)points.push([Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))]);draw();}
$('markup').onpointerdown=e=>{marking=true;$('markup').setPointerCapture(e.pointerId);mark(e);};$('markup').onpointermove=e=>{if(marking)mark(e);};$('markup').onpointerup=()=>marking=false;
bind('overlay-toggle',async()=>{if(!source?.mime.startsWith('image/'))throw Error('Select a photo for comparison');$('overlay').hidden=!$('overlay').hidden;});$('opacity').oninput=()=>$('overlay').style.opacity=Number($('opacity').value)/100;
function render(initial){updateLayoutWarning();setDimensionParameters(state);manualCAD.render();renderReliability();renderAdaptation();renderChat();renderAccessory();renderAssistant();const entry=state.library_entry;$('library-status').textContent=entry?'Saved as '+entry.name+' · '+new Date(entry.saved).toLocaleString()+(entry.revision!==state.current?' · Current edits are newer than the library version.':''):'Save a named version here so it is available when choosing a tool for an accessory.';$('title').textContent=state.identity.name;$('subtitle').textContent=(state.revisions.find(r=>r.id===state.current)?.manual||new URLSearchParams(location.search).get('editor')==='manual')?'Manual CAD · millimetres · editable history':state.status==='completed'?'Completed tool · physical fit untested':'Shape first · measurements last · revisions preserved';if(initial){for(const k of ['name','brand','model'])$(k).value=state.identity[k];$('orientation').value=state.orientation==='Front not established'?'':state.orientation;$('identity-confirmed').checked=state.identity.confirmed;}
const old=$('source-select').value;options('source-select',state.sources.map(x=>({value:x.id,label:x.view+' · '+x.name+(x.identity_confirmed?'':' · check identity')})),old);if(!source||source.id!==$('source-select').value)selectSource();else{source=state.sources.find(x=>x.id===source.id);$('source-note').textContent=[source.quality,source.identity_result,source.note].filter(Boolean).join(' · ');}
const results=$('reference-results');results.replaceChildren();
if(state.reference_search){const search=state.reference_search;results.append(el('p','References for '+search.identity.brand+' '+search.identity.model));if(search.identity.model!==state.identity.model||search.identity.brand!==state.identity.brand)results.append(el('p','Identity changed. Search again for the current model.'));results.append(el('p',search.note));for(const g of search.groups){const section=el('details','');section.append(el('summary',g.label+' · '+g.results.length+' results'));const link=(title,url)=>{const a=el('a',title);if(/^https:\/\//.test(url)){a.href=url;a.target='_blank';a.rel='noopener noreferrer';}return a;};section.append(link('Search this category on the web',g.search_url));if(g.status==='unavailable')section.append(el('p','Search provider unavailable. Use the category link to search directly.'));else if(!g.results.length)section.append(el('p','No candidates returned. Try the category link.'));for(const r of g.results){const item=el('div','');item.className='item';item.append(link(r.title,r.url),el('p',r.host+' · '+r.model_match),el('p',r.snippet),el('p','Dimensions unverified'));section.append(item);}results.append(section);}results.append(el('p','Download useful files from their source, then use Upload photos, video or CAD. Drawings and manuals are reference links; they are not automatically converted into geometry.'));}
$('coverage').replaceChildren(...angles.map(a=>{const n=el('span',a+(state.sources.some(x=>x.view===a&&x.identity_confirmed)?' ✓':' · missing'));n.className='badge'+(state.sources.some(x=>x.view===a&&x.identity_confirmed)?'':' missing');return n;}));
$('accepted-corrections').replaceChildren(...(state.accepted_corrections?.length?state.accepted_corrections.map(m=>{const row=el('div','');row.append(el('p',m.text),button('Remove protection',()=>act('forget_correction',{memory:m.id})));return row;}):[el('p','Corrections you keep will be remembered here.')]));
const rev=state.revisions.find(x=>x.id===state.current);const selectedFace=modelSelection?'face:'+modelSelection.face:null;options('feature',[...(rev?.features||[]).map(f=>({value:f.id,label:f.name+ (state.locks.includes(f.id)?' · protected':'')})),...(selectedFace&&!state.locks.includes(selectedFace)?[{value:selectedFace,label:'Selected CAD face'}]:[]),...state.locks.filter(k=>k.startsWith('face:')).map(k=>({value:k,label:'Protected CAD face '+k.slice(5,11)}))],$('feature').value);$('locks').textContent=state.locks.length?state.locks.length+' accepted features protected':'No features protected yet';
for(const id of ['keep','reject','show-preview'])$(id).disabled=!state.proposal;$('approve-shape').disabled=!rev||!!state.proposal;$('build-shape').disabled=!!state.proposal;$('step').disabled=$('stl').disabled=!rev;
$('readiness').replaceChildren(...(state.missing.length?state.missing:['Ready for your final approval.']).map(t=>el('li',t)));$('complete').disabled=!rev||!state.shape_approved||!state.scale||!!state.proposal;$('validation').textContent=rev?'CAD and STL geometry checks passed for this revision. Physical fit remains untested.':'Build or import a model before exporting.';
$('history').replaceChildren(...state.revisions.slice().reverse().map(r=>{const n=el('div',new Date(r.created).toLocaleString()+' · '+r.note);n.className='item';n.append(button('Preview restore',()=>act('restore',{revision:r.id})));return n;}));
$('measurements').replaceChildren(...state.measurements.map(m=>{const n=el('div',m.feature+' · '+m.value_mm+' mm · '+(m.confirmed?'confirmed':'AI reading — review'));n.className='item';if(m.contacts)n.append(el('p',m.contacts));const axis=el('select','');for(const [value,label] of [['x','Overall left-right'],['y','Overall front-back'],['z','Overall bottom-top'],['selected','Selected model span']])axis.append(new Option(label,value));axis.value=m.axis;const value=el('input','');value.type='number';value.step='any';value.value=m.value_mm;n.append(axis,value,button('Confirm reading & span',()=>act('confirm_measurement',{measurement:m.id,value_mm:Number(value.value),axis:axis.value,model_span:axis.value==='selected'&&modelPoints.length===2?modelPoints[0].distanceTo(modelPoints[1]):m.model_span,confirmed:true})));if(m.confirmed)n.append(button('Preview uniform scale',()=>act('scale',{measurement:m.id})));return n;}));
$('interpretation').replaceChildren();const c=state.corrections.find(x=>x.id===selectedCorrection)||state.corrections.at(-1);if(c?.interpretation){$('interpretation').append(el('p',c.interpretation.description),el('p',c.interpretation.question||''));if(!c.interpretation.question)$('interpretation').append(button(c.confirmed?'Preview correction':'Yes, that is the feature',()=>act(c.confirmed?'correct':'confirm_target',{correction:c.id})));}
$('preview-fillet').disabled=!!state.proposal||['running','queued'].includes(state.work?.status);$('radius-units').textContent=state.scale?'Radius in millimetres.':'Radius in current model units; measurements have not yet confirmed the scale.';const w=state.work;$('retry-cad').hidden=!(w?.status==='failed'&&w.answer_asset);for(const id of ['fetch-reference','plan-change','check-model','build-shape','interpret','find-photos','analyze-source','read-measurements','import-cad'])$(id).disabled=['running','queued'].includes(w?.status)||(id==='build-shape'&&!!state.proposal);if(w?.status==='failed'||w?.status==='interrupted')notice(w.error,true);else if(['running','queued'].includes(w?.status))notice(workMessage(state));else notice((w?.outcome?w.outcome+'. ':'')+(state.proposal?(state.proposal.kind==='import'?'Original imported holder is available. No AI design change has been applied.':'A proposal is ready. Compare it with the current model, then keep or reject it.'):'Saved · '+new Date(state.updated).toLocaleTimeString()));if(state.voice_text&&!$('correction-text').value)$('correction-text').value=state.voice_text;
}
function openProjectViewer(){
 if(state.view_cube_basis && JSON.stringify(cubePrefs.projectBasis)!==JSON.stringify(state.view_cube_basis)){
  cubeBasis.fromArray(state.view_cube_basis).normalize();
  cubePrefs.projectBasis=state.view_cube_basis;
  saveCubePrefs();
 }
 cadShell=installCADShell({designChecks,paintScene:()=>({group,canvas:renderer.domElement,camera,controls}),fitSliceBounds:bounds=>cubeAim(new THREE.Vector3(.65,-1,1.4),new THREE.Vector3(0,0,1),true,bounds),sliceCenter:()=>box?[0,1,2].map(i=>(box[i]+box[i+3])/2):controls.target.toArray(),showSliceScene:value=>{if(value&&!sliceScene)previousNav=cadNavigation;sliceScene=value;setCADNavigation(value?'orbit':previousNav);},getSliceRevision:()=>historyView?null:shown==="current"?state.current:state.revisions.find(r=>r.id===shown)?.id,$,el,button,manual:manualCAD,openLibrarySave,openExportDialog,saveComponents:(components,active_component)=>act('components',{components,active_component}),notice,getState:()=>state,grid:setCADGrid,navigation:mode=>{dragToggle.checked=false;$('holder-lock-view').checked=false;$('holder-gizmo-enabled').checked=false;syncHolderGizmo();setCADNavigation(mode);}});
 $('workspace').hidden=false;
}
async function load(force=false){const d=await read('/api/tool?project='+params.get('project'));const initial=!state;if(!force&&state?.serial===d.serial){if(['running','queued'].includes(d.work?.status))notice(workMessage(d));return;}if(!force&&d.work?.kind==='tool_chat'&&state){state=d;renderChat();notice(['running','queued'].includes(d.work?.status)?workMessage(d):'Conversation saved.');return;}const newPreview=d.proposal&&d.proposal.revision.id!==state?.proposal?.revision.id;state=d;if(state.target_tool&&!workbenchReady){setupWorkbench();workbenchReady=true;}render(initial);if(initial){
 if(state.proposal||state.current||state.target_tool)$('empty').textContent='Loading saved model'+(state.target_tool?' and linked battery':'')+'...';
 openProjectViewer();
 }if(state.work?.status==='running'&&state.work.visual_preview){const view=await read('/api/tool_view?project='+state.id+'&revision=working');await show('current',view);$('model-title').textContent='Calculated result — preparing exports';$('revision-status').textContent='Geometry is ready. Saving and export checks are still running.';}else await show(state.proposal&&(initial||newPreview||shown==='preview')?'preview':'current');construction?.refresh();if(initial){
 applyWorkspaceSettings();
 const face=cubeDirections[$('view-angle').value];
 if(state.view_cube_basis && face && box){
  cubeSnap(face);
  cubeAim(camera.position.clone().sub(controls.target),camera.up.clone(),true);
 }
}
 const pinned=initial && params.get('reviewRevision');
 let review=state.proposal?.revision;
 if(pinned && pinned!==review?.id){
  review=state.revisions.find(r=>r.id===pinned);
  if(review)await show(review.id===state.current?'current':review.id);
  else notice('The requested revision is no longer available.',true);
 }
 if((newPreview || pinned) && review?.edit_report){
  const report=review.edit_report, b=report.focus_bounds;
  if(b){
   const boundsBefore=box;box=b.slice();
   if(Math.max(...[0,1,2].map(i=>b[i+3]-b[i]))>0)angle();
   box=boundsBefore;
  }
  const checks=Object.entries(report.checks).map(([name,row])=>name+' '+(row.passed?'passed':'failed'));
  notice([report.measurement_status || report.bodies.length+' changed bodies',...checks,'Physical fit untested'].join(' · '),!!report.measurement_status || Object.values(report.checks).some(row=>!row.passed));
 }
 if(state.work?.status==='failed' && state.work.selection && shown==='current' && state.work.base===state.current){
 const pick=state.work.selection;
 if(pick.kind==='edge'){
  const edge=cadEdges.find(x=>x.id===pick.id && (!pick.body || x.body===pick.body));
  if(edge){selectedEdges.set(edge.id,edge);drawEdgeHighlights();edgeHighlights.visible=true;}
 } else if(pick.kind==='face'){
  selectedFaces.set('face:'+pick.id,null);highlight(true);
 }
 notice(pick.command+' failed at '+pick.mm+' mm. '+(state.work.error||'Review the selection.'),true);
}
 const diagnostic=state.operator_diagnostic;
 if(shown==='current' && diagnostic?.revision===state.current && diagnostic!==null && !state.proposal && !['queued','running','failed'].includes(state.work?.status)){
  const failed=Object.keys(diagnostic.failed);
  for(const id of failed){const edge=cadEdges.find(e=>e.id===id && e.body===diagnostic.body);if(edge)selectedEdges.set(id,edge);}
  if(failed.length){drawEdgeHighlights();edgeHighlights.visible=true;}
  notice('Fillet check: '+diagnostic.accepted.length+' fit together, '+failed.length+' failed, '+diagnostic.pending.length+' untested.');
 }
 if(newPreview&&!initial&&!cadShell)$('model-title').scrollIntoView({behavior:'smooth',block:'start'});if(!state.target_tool&&source?.mesh_view_asset&&state.work?.kind==='tool_import'&&state.work.status==='ready')await showReference();}
// Uploads remain on this device until the server has saved and attached them.
const db=new Promise((resolve,reject)=>{const r=indexedDB.open('tool-studio-uploads',1);r.onupgradeneeded=()=>r.result.createObjectStore('uploads',{keyPath:'id'});r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
async function dbop(mode,fn){const d=await db;return new Promise((resolve,reject)=>{const tx=d.transaction('uploads',mode),r=fn(tx.objectStore('uploads'));tx.oncomplete=()=>resolve(r?.result);tx.onerror=()=>reject(tx.error);});}
async function pending(){const rows=await dbop('readonly',s=>s.getAll());$('pending-uploads').replaceChildren(...rows.filter(x=>x.project===state?.id).map(r=>button('Resume: '+r.name,()=>upload(r))));}
async function upload(row){let status=await post({action:'upload_begin',...row,blob:undefined});while(status.offset<row.total){const r=await fetch('/api/chunk?id='+row.id+'&offset='+status.offset,{method:'POST',headers:{'X-Design-Session':token,'Content-Type':'application/octet-stream'},body:row.blob.slice(status.offset,status.offset+1048576)});status=await r.json();if(!r.ok)throw Error(status.error);notice('Uploading '+Math.round(status.offset/row.total*100)+'% · keep this page open');}await post({action:'upload_finish',id:row.id});await load(true);await act('source',{capture:row.id,view:row.view,purpose:row.purpose||'reference'});await dbop('readwrite',s=>s.delete(row.id));await pending();$('source-select').value=row.id;selectSource();if(row.purpose==='working_demo'){await act('demo');}else notice('Saved to this tool. Check the source identity and angle.');}
async function saveFile(blob,name,purpose='reference'){if(purpose==='working_demo'&&['running','queued'].includes(state?.work?.status))throw Error('Let the current operation finish before uploading a demonstration.');if(!state)throw Error('Create a tool first');if(!blob.size||blob.size>104857600)throw Error('Choose a file under 100 MB');let mime=blob.type.split(';')[0];if(!mime){if(/\.mp4$/i.test(name))mime='video/mp4';else if(/\.mov$/i.test(name))mime='video/quicktime';else if(/\.webm$/i.test(name))mime='video/webm';}if(/\.(step|stp)$/i.test(name))mime='application/step';else if(/\.stl$/i.test(name))mime='model/stl';else if(/\.pdf$/i.test(name))mime='application/pdf';const row={id:uid(),project:state.id,version:state.upload_version,name,mime,total:blob.size,kind:'tool',view:$('capture-angle').value,purpose,blob};await dbop('readwrite',s=>s.put(row));await pending();await upload(row);}
for(const [buttonId,inputId] of [['take-photo','photo-input'],['record-video','video-input']])$(buttonId).onclick=()=>$(inputId).click();
for(const id of ['photo-input','video-input','files'])$(id).onchange=run(async()=>{for(const file of $(id).files)await saveFile(file,file.name);$(id).value='';});
bind('frame',async()=>{const v=$('source-video');if(!v.videoWidth)throw Error('Play the video and pause at the desired view first');const c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);await saveFile(await new Promise(r=>c.toBlob(r,'image/jpeg',.9)),'Video frame '+v.currentTime.toFixed(2)+'s.jpg');});
bind('voice',async()=>{if(voiceRecorder){voiceRecorder.stop();return;}const stream=await navigator.mediaDevices.getUserMedia({audio:true});const chunks=[];const r=new MediaRecorder(stream);voiceRecorder=r;r.ondataavailable=e=>chunks.push(e.data);r.onstop=async()=>{stream.getTracks().forEach(t=>t.stop());voiceRecorder=null;$('voice').textContent='Record voice note';try{await saveFile(new Blob(chunks,{type:r.mimeType}),'Correction voice note','voice');await act('voice',{source:source.id});}catch(e){notice(e.message,true);}};r.start();$('voice').textContent='Finish voice note';setTimeout(()=>{if(r.state==='recording')r.stop();},175000);});
async function download(file){const chunks=[];let offset=0,total=Infinity;while(offset<total){const r=await fetch('/api/tool_export?project='+state.id+'&file='+file,{headers:{Range:'bytes='+offset+'-'+(offset+1048575)}});if(!r.ok)throw Error('Export unavailable');const blob=await r.blob();chunks.push(blob);const range=r.headers.get('Content-Range');if(!range){total=blob.size;}else total=Number(range.split('/')[1]);if(!blob.size)throw Error('Incomplete export');offset+=blob.size;}const u=URL.createObjectURL(new Blob(chunks));const a=el('a','');a.href=u;a.download=state.identity.name.replace(/[^\w -]/g,'_')+'-'+file;a.click();setTimeout(()=>URL.revokeObjectURL(u),10000);}
bind('step',()=>download('model.step'));bind('stl',()=>download('model.stl'));

let targetGroup=null,targetKey=null;

function renderDemonstration(){
 const box=$('demo-result');if(!box||!state)return;box.replaceChildren();for(const b of document.querySelectorAll('#demo-card button,#workpanel-adapt button'))b.disabled=['running','queued'].includes(state.work?.status);
 const src=[...state.sources].reverse().find(s=>s.kind==='working_demo'),r=state.demonstration;if(!src)return;
 box.append(el('p','Saved video: '+src.name));
 if(['running','queued'].includes(state.work?.status)){box.append(el('p',workMessage(state)));return;}
 if(!r||r.asset!==src.asset){box.append(el('p',state.work?.kind==='tool_demo'&&state.work.status==='failed'?state.work.error:'Video saved; explanation has not been analyzed.'),button('Analyze saved video',()=>act('demo')));return;}
 box.append(el('strong','Video explanation ready'),el('p',r.understanding.summary));if(!r.has_audio)box.append(el('p','No audio track found. Analysis uses pictures only.'));
 const details=el('details','');details.append(el('summary','What AI heard and saw'),el('h4','Your words'),el('p',r.transcript||'No speech transcribed.'),el('h4','Visible evidence'),el('p',r.understanding.visible_evidence),el('h4','Still uncertain'),el('p',r.understanding.uncertainties));
 const img=el('img','');img.src='/api/tool_source?project='+state.id+'&source='+src.id+'&format=demo';img.alt='Sampled video frames with timestamps';img.style.maxWidth='100%';details.append(img);box.append(details,el('p','The latest working-pair video is included when you run Adapt holder.'));
}
let functionalHighlight=null;
function clearFunctionalHighlight(){if(functionalHighlight){functionalHighlight.removeFromParent();functionalHighlight.geometry.dispose();functionalHighlight.material.dispose();functionalHighlight=null;}}
async function highlightFunction(feature){
 clearFunctionalHighlight();const d=state.holder_design;if(!feature.bounds)return notice('That feature needs more evidence before it can be highlighted.');
 if(feature.part==='holder'){viewKey='';await show(d.base_revision===state.proposal?.revision.id?'preview':d.base_revision===state.current?'current':d.base_revision);}
 const root=feature.part==='battery'?targetGroup:group;if(!root)return;
 const b=feature.bounds;functionalHighlight=new THREE.Box3Helper(new THREE.Box3(new THREE.Vector3(...b.slice(0,3)),new THREE.Vector3(...b.slice(3))),feature.part==='battery'?0x008dff:0xff43bb);
 functionalHighlight.material.depthTest=false;functionalHighlight.renderOrder=100;functionalHighlight.raycast=()=>{};root.add(functionalHighlight);
 notice('Highlighted '+feature.role.replaceAll('_',' ')+' region: '+feature.explanation);
}
function renderHolderDesign(){
 if(!$('design-start'))return;const busyJob=['queued','running'].includes(state.work?.status),blocked=!!state.proposal&&state.proposal.kind!=='import',d=state.holder_design;
 $('design-start').disabled=busyJob||blocked||!(state.current||state.proposal);$('design-analyze').disabled=$('design-start').disabled;
 $('design-status').textContent=state.work?.kind==='tool_holder_design'&&busyJob?(state.work.phase||'Analyzing the connection…'):state.work?.kind==='tool_holder_design'&&state.work.status==='failed'?state.work.error:d?.question||d?.status?.replaceAll('_',' ')||'Identify function, compare approaches, then preview a checked design.';
 const report=$('holder-design-report');report.replaceChildren(el('h3','Functional holder design'));
 if(!d){report.append(el('p','Studio will identify the guides, backing, stop and release, then compare adjusting the rails with rebuilding the fitting section. The existing mounting plate stays protected.'),el('p','First supported family: straight, parallel sliding rails. Upload your working-pair video, then choose Design holder automatically.'));return;}
 report.append(el('p',d.status.replaceAll('_',' ')),el('p',d.spec?.summary||''));
 if(d.question)report.append(el('p',d.question));
 if(d.status==='analyzed'){const build=button('Build from this analysis',()=>act('holder_design',{reuse:true,clearance:Number($('adapt-clearance').value)}));build.disabled=busyJob;report.append(build);}
 if(d.spec?.operation_explanation)report.append(el('p',d.spec.operation_explanation),el('p','Release: '+d.spec.release_explanation));
 if(d.selection_reason)report.append(el('p',d.strategy.replaceAll('_',' ')+': '+d.selection_reason));
 const features=el('details','');features.append(el('summary','How the connection works'));
 for(const f of d.spec?.features||[]){const row=el('div','');row.append(button('Show '+f.role.replaceAll('_',' '),()=>highlightFunction(f)),el('p',f.confidence+' confidence · '+f.explanation));features.append(row);}features.append(button('Return to model',async()=>{clearFunctionalHighlight();viewKey='';await show(state.proposal?'preview':'current');}));report.append(features);
 const dimensions=el('details','');dimensions.append(el('summary','Adjustable dimensions · '+(d.scale_confirmed?'millimetres':'provisional model units')));const inputs={};
 for(const [key,value] of Object.entries(d.spec?.parameters||{})){const label=el('label',key.replaceAll('_',' ')),input=el('input','');input.type='number';input.step='any';input.value=value;input.title=d.spec?.parameter_reasons?.[key]||'';inputs[key]=input;label.append(input);dimensions.append(label);}
 const rebuild=button('Rebuild with these dimensions',()=>act('holder_design',{reuse:true,parameters:Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,Number(v.value)])),clearance:Number($('adapt-clearance').value)}));rebuild.disabled=busyJob||d.status==='needs_information'||(blocked&&state.proposal.kind!=='holder_design');dimensions.append(rebuild,el('p','Every rebuild runs geometry and visual checks before replacing the preview.'));report.append(dimensions);
 const checks=el('details','');checks.append(el('summary','Compared approaches and checks'));
 for(const c of d.attempts||[]){checks.append(el('strong',c.strategy?.replaceAll('_',' ')+' · '+(c.passed?'passed':'rejected')));for(const issue of c.issues||[])checks.append(el('p',issue));if(c.metrics)checks.append(el('p','Changed material '+(100*c.metrics.changed_fraction).toFixed(1)+'%; insertion samples '+c.metrics.insertion_samples.length));}report.append(checks);
 if(d.fit_test&&['preview','kept'].includes(d.status)){const section=el('details','');section.append(el('summary','Small rail fit-test section'));const img=el('img','');img.alt='Generated rail fit-test section';img.src='/api/tool_fit_test?project='+state.id+'&file=preview.jpg&design='+d.id;img.style.width='100%';section.append(img,el('p',d.fit_test.purpose));if(d.scale_confirmed){for(const file of ['model.stl','model.step']){const a=el('a','Download fit test '+file.split('.')[1].toUpperCase());a.href='/api/tool_fit_test?project='+state.id+'&file='+file;a.download='holder-fit-test.'+file.split('.')[1];section.append(a,el('br',''));}}else section.append(el('p','Confirm the battery scale before exporting the fit test.'));report.append(section);}
 if(d.fit_test_error)report.append(el('p','Fit-test section unavailable: '+d.fit_test_error));
 report.append(el('p','These checks do not establish printed fit, load capacity or flexible latch behavior.'));
}
function renderAdaptation(){renderDemonstration();renderHolderDesign();
 if(!$('adapt-start')||!state)return;
 const running=['queued','running'].includes(state.work?.status),blocked=state.proposal&&state.proposal.kind!=='import';
 $('adapt-start').disabled=running||!!blocked||!(state.current||state.proposal);
 const r=state.adaptation;
 $('adapt-status').textContent=running&&state.work.kind==='tool_adapt'?(state.work.phase||'Analyzing…'):state.work?.kind==='tool_adapt'&&state.work.status==='failed'?state.work.error:blocked?'Review the preview with Keep or Reject.':r?.question||(r?.status==='no_acceptable_candidate'?'No candidate passed. See the AI adaptation report.':'AI aligns, edits, and checks both parts.');
 const panel=$('adapt-report');if(!panel)return;panel.replaceChildren();panel.hidden=!r||!!state.holder_design;if(!r||state.holder_design)return;
 panel.append(el('h3','Previous local-edit report'),el('p',r.summary),el('p',r.status.replaceAll('_',' ')));
 if(r.question)panel.append(el('p',r.question));
 const detail=el('details','');detail.append(el('summary','Features and candidate checks'));
 for(const f of r.features||[])detail.append(el('p',f.part+': '+f.role+' · '+f.confidence));
 for(const a of r.attempts||[]){detail.append(el('strong',a.name+' · '+(a.passed?'passed':'rejected')));for(const issue of a.issues||[])detail.append(el('p',issue));if(a.metrics)detail.append(el('p','Material changed: '+(100*a.metrics.changed_fraction).toFixed(1)+'%; insertion samples: '+a.metrics.insertion_samples.length));}
 panel.append(detail,el('p','Geometry checks do not establish physical fit, print strength, or elastic latch behavior.'));
}

function renderStartingDesigns(){
 const root=$('starting-designs');root.replaceChildren();const search=state.starting_designs;
 $('find-starting-design').disabled=['queued','running'].includes(state.work?.status);
 if(!search)return;root.append(el('p',search.note));
 search.results.forEach((r,i)=>{const row=el('details','');row.append(el('summary',(i===0?'Recommended for review: ':String(i+1)+'. ')+r.name+' · change index '+r.cost));row.append(el('p','Lower is better; this is an estimate, not verified fit.'));for(const reason of r.reasons)row.append(el('p',reason));if(r.editable){const preview=button('Preview this starting design',()=>act('choose_starting_design',{candidate:r.id}));preview.disabled=['queued','running'].includes(state.work?.status);row.append(preview);}else row.append(el('p','Obtain an editable STEP version to use this design.'));root.append(row);});
 if(!search.results.length)root.append(el('p','No comparable designs found. Import a STEP or STL hanger and run the comparison again.'));
 if(search.skipped.length){const skipped=el('details','');skipped.append(el('summary',search.skipped.length+' files could not be compared'));for(const r of search.skipped)skipped.append(el('p',r.name+': '+r.reason));root.append(skipped);}
}
function renderTray(){
 let panel=$('scratch-tray');if(!panel){panel=el('section','');panel.id='scratch-tray';panel.className='card';$('model-title').before(panel);}
 panel.hidden=state.accessory_mode!=='scratch';if(panel.hidden)return;
 if(!panel.children.length){
 panel.append(el('h3','Create accessory from scratch'),el('p','Start with a simple open tray around your rectangular object. Studio calculates the fit from its saved dimensions.'));
 const fields=el('div','');fields.className='row';
 for(const [key,label,value,min,max] of [['clearance','Clearance per side · mm',.5,.1,5],['wall','Wall thickness · mm',2,1,10],['base','Base thickness · mm',2,1,10],['height','Wall height · mm',15,2,200]]){
 const l=el('label',label),i=el('input','');i.type='number';i.id='tray-'+key;i.value=state.tray_design?.parameters?.[key]??value;i.min=min;i.max=max;i.step=.1;l.append(i);fields.append(l);}
 panel.append(fields);const build=button('Build tray preview',()=>act('tray',Object.fromEntries(['clearance','wall','base','height'].map(k=>[k,Number($('tray-'+k).value)]))));build.id='tray-build';panel.append(build,el('p','No existing accessory file needed. Review the preview, then use Keep or Reject. This is a dimension-based template; physical fit still needs testing.'));const status=el('p','');status.id='tray-status';status.setAttribute('role','status');panel.append(status);
 }
 $('tray-build').disabled=!!state.proposal||['queued','running'].includes(state.work?.status)||!state.target_tool?.scale_confirmed;
 $('tray-status').textContent=!state.target_tool?.scale_confirmed?'Confirm the reference object scale first.':state.proposal?'Review the preview. Keep or reject it before building another version.':state.tray_design?'Saved tray settings are ready for another preview.':'Defaults are ready. Click Build tray preview.';
}
function renderAccessory(){renderTray();renderStartingDesigns();if(typeof matePanel!=='undefined'){matePanel.hidden=!state.target_tool;connectBar.hidden=!state.target_tool;$('restore-holder').hidden=!!(state.current||state.proposal);}
 motionUI();dragLabel.hidden=!state.target_tool;quickSave.hidden=!state.target_tool;controls.enabled=!state.target_tool||!dragToggle.checked;const target=state.target_tool;$('accessory-controls').hidden=!target;if(!target)return;document.querySelector('#identity').previousElementSibling.textContent='Accessory project';$('save-library').hidden=true;if(state.accessory_mode!=='scratch'&&!$('quick-hanger')){const quick=button('Import hanger STEP or STL',()=>$('hanger-file').click());quick.id='quick-hanger';$('title').after(quick);quick.after(button('Find Best Starting Design',()=>act('find_starting_design')));}
 $('target-name').textContent=(state.accessory_mode==='scratch'?'Reference object: ':'Linked battery: ')+target.name+' · saved version '+target.revision.slice(0,8)+(target.scale_confirmed?'':' · scale not yet confirmed');
 for(const [i,axis] of [...'xyz'].entries()){ $('offset-'+axis).value=(state.holder_position?.translation||[0,0,0])[i];$('rotate-'+axis).value=(state.holder_position?.rotation||[0,0,0])[i]; }
 const c=state.clearance_check;$('fit-result').textContent=c?'Overlap: '+c.overlap.toFixed(3)+' cubic model units. '+c.note:'Check overlap after positioning. This is not a physical fit test.';
}
function showSlideStudy(study){
 let slider=$('study-slide');
 if(!slider){
  const label=el('label',study.label+' ');slider=el('input','');slider.type='range';slider.min='0';slider.max='100';slider.value=String(study.initial_percent??30);slider.id='study-slide';label.title=study.note;label.append(slider);
  const play=button('Watch slide',async()=>{
   const start=performance.now();function frame(now){if(!slider.isConnected)return;slider.value=Math.min(100,(now-start)/50);slider.oninput();if(Number(slider.value)<100)requestAnimationFrame(frame);}requestAnimationFrame(frame);
  });label.append(play);Object.assign(label.style,{position:'absolute',top:'12px',left:'12px',zIndex:'6',padding:'6px',background:'#fff',display:'flex',alignItems:'center',gap:'6px'});$('viewer').append(label);
 }
 slider.oninput=()=>targetGroup.position.set(...study.start.map((x,i)=>x+(study.end[i]-x)*Number(slider.value)/100));
 slider.oninput();
}
async function showTarget(){
 const target=state.target_tool;if(!target)return;const firstTargetView=!targetGroup;
 if(targetKey!==target.revision){if(targetGroup)scene.remove(targetGroup);const v=await savedModelView('target',target);targetGroup=mesh(v,0xe4af47,'battery-reference');targetGroup.traverse(o=>{if(o.material){o.material.transparent=true;o.material.opacity=.42;o.material.depthWrite=false;}});scene.add(targetGroup);targetKey=target.revision;}
 if(['adapt','holder_design','tray'].includes(state.proposal?.kind)){const hp=shown==='preview'?state.proposal.holder_position:state.holder_position;for(const [i,a] of [...'xyz'].entries()){$('offset-'+a).value=(hp?.translation||[0,0,0])[i];$('rotate-'+a).value=(hp?.rotation||[0,0,0])[i];}}const placement=shown==='preview'&&state.proposal?.starting_position?state.proposal.starting_position:target.position;targetGroup.rotation.set(...placement.rotation.map(x=>x*Math.PI/180),'ZYX');targetGroup.position.set(...placement.translation);applyHolderPosition();targetGroup.visible=$('target-visible').checked;group.visible=$('hanger-visible').checked;
 const b=new THREE.Box3().setFromObject(targetGroup);if(state.current||state.proposal){const hb=new THREE.Box3().setFromObject(group);b.union(hb);}box=[...b.min.toArray(),...b.max.toArray()];if(state.slide_study)showSlideStudy(state.slide_study);if(!state.current){if(firstTargetView)angle();$('empty').textContent=state.accessory_mode==='scratch'?'Reference object loaded. Choose Build tray preview above.':'Battery reference loaded. Upload the hanger to begin.';}showCollision();if(!(shown==='preview'&&['adapt','holder_design','tray'].includes(state.proposal?.kind)))restoreMate();
}
const dragLabel=el('label','Control holder — battery frozen '),dragToggle=el('input','');dragToggle.type='checkbox';dragToggle.id='drag-holder';dragToggle.checked=true;dragLabel.prepend(dragToggle);$('fit').after(dragLabel);dragLabel.hidden=true;
const motionLabel=el('label','Holder control '),motionMode=el('select','');motionMode.id='holder-motion-mode';motionMode.append(new Option('Move holder','move'),new Option('Rotate holder','rotate'));motionLabel.append(motionMode);dragLabel.after(motionLabel);
const axisLabel=el('label','Rotation axis '),rotationAxis=el('select','');rotationAxis.id='holder-rotation-axis';for(const axis of ['Free','X','Y','Z'])rotationAxis.append(new Option(axis,axis.toLowerCase()));axisLabel.append(rotationAxis);motionLabel.after(axisLabel);
const rotateTools=el('span','');axisLabel.after(rotateTools);
for(const amount of [-90,-5,5,90])rotateTools.append(button((amount>0?'+':'')+amount+'°',()=>{const center=new THREE.Box3().setFromObject(group).getCenter(new THREE.Vector3());rotateHolder(group.quaternion.clone(),center,group.worldToLocal(center.clone()),amount,0);}));
function motionUI(){const active=!!state?.target_tool;motionLabel.hidden=!active;axisLabel.hidden=rotateTools.hidden=!active||motionMode.value!=='rotate';}
motionMode.onchange=()=>{dragToggle.checked=true;dragToggle.onchange();motionUI();};
let holderDrag=null;
dragToggle.onchange=()=>{controls.enabled=!dragToggle.checked;renderer.domElement.style.cursor=dragToggle.checked?'move':'grab';notice(dragToggle.checked?motionMode.value==='rotate'?'Rotate holder: drag in the viewer; hold Shift for fine adjustment. Battery stays fixed.':'Move holder: drag anywhere in the viewer. Battery stays fixed.':'Rotate view mode: drag to orbit both models.');};
renderer.domElement.addEventListener('pointerdown',e=>{
 if(gizmoEnabled()||gizmoPick||matePick||mateLocked||!state?.target_tool||!dragToggle.checked||e.button!==0)return;
 const rect=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),camera);
 if(!group.children.length||!group.visible)return;group.updateMatrixWorld(true);
 const center=new THREE.Box3().setFromObject(group).getCenter(new THREE.Vector3());
 const plane=new THREE.Plane().setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()),center);
 const start=ray.ray.intersectPlane(plane,new THREE.Vector3());if(!start)return;
 holderDrag={plane,start,position:group.position.clone(),mode:motionMode.value,pixel:[e.clientX,e.clientY],quaternion:group.quaternion.clone(),center,localCenter:group.worldToLocal(center.clone())};controls.enabled=false;down=null;renderer.domElement.setPointerCapture(e.pointerId);e.stopImmediatePropagation();e.preventDefault();
},true);
renderer.domElement.addEventListener('pointermove',e=>{
 if(!holderDrag)return;if(holderDrag.mode==='rotate'){const speed=e.shiftKey?.1:.5;rotateHolder(holderDrag.quaternion,holderDrag.center,holderDrag.localCenter,(e.clientX-holderDrag.pixel[0])*speed,(e.clientY-holderDrag.pixel[1])*speed);e.stopImmediatePropagation();return;}const rect=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),camera);const point=ray.ray.intersectPlane(holderDrag.plane,new THREE.Vector3());
 if(point){const pos=holderDrag.position.clone().add(point.sub(holderDrag.start));[...'xyz'].forEach((a,i)=>$('offset-'+a).value=pos.getComponent(i).toFixed(3));applyHolderPosition();}e.stopImmediatePropagation();
},true);
function rotateHolder(original,center,localCenter,horizontal,vertical){
 const axis=rotationAxis.value;let delta;
 if(axis==='free'){
  const right=new THREE.Vector3(1,0,0).applyQuaternion(camera.quaternion),up=new THREE.Vector3(0,1,0).applyQuaternion(camera.quaternion);
  delta=new THREE.Quaternion().setFromAxisAngle(up,THREE.MathUtils.degToRad(horizontal));delta.premultiply(new THREE.Quaternion().setFromAxisAngle(right,THREE.MathUtils.degToRad(vertical)));
 }else{const vector=new THREE.Vector3(axis==='x'?1:0,axis==='y'?1:0,axis==='z'?1:0);delta=new THREE.Quaternion().setFromAxisAngle(vector,THREE.MathUtils.degToRad(horizontal));}
 const q=delta.multiply(original),position=center.clone().sub(localCenter.clone().applyQuaternion(q)),euler=new THREE.Euler().setFromQuaternion(q,'ZYX');
 for(const [i,axis] of [...'xyz'].entries()){$('offset-'+axis).value=position.getComponent(i).toFixed(5);$('rotate-'+axis).value=THREE.MathUtils.radToDeg(euler[axis]).toFixed(5);}
 applyHolderPosition();notice('Holder rotated about its center; battery stayed fixed. Save holder position to keep it.');
}
function endHolderDrag(e){if(!holderDrag)return;holderDrag=null;controls.enabled=!dragToggle.checked;down=null;e.stopImmediatePropagation();notice('Holder moved; battery stayed fixed. Click Save holder position to keep this placement.');}
renderer.domElement.addEventListener('pointerup',endHolderDrag,true);renderer.domElement.addEventListener('pointercancel',endHolderDrag,true);
const quickSave=button('Save holder position',()=>act('holder_position',{translation:[...'xyz'].map(a=>Number($('offset-'+a).value)),rotation:[...'xyz'].map(a=>Number($('rotate-'+a).value))}));quickSave.id='save-holder-below';$('keep').after(quickSave);

function applyHolderPosition(){
 if(collisionGroup){scene.remove(collisionGroup);collisionGroup=null;}const translation=[...'xyz'].map(a=>Number($('offset-'+a).value)),rotation=[...'xyz'].map(a=>Number($('rotate-'+a).value));
 if(![...translation,...rotation].every(Number.isFinite))return;
 for(const object of [group,edgeGuides,edgeHighlights,cornerGuides,...faceHighlights]){object.position.set(...translation);object.rotation.set(...rotation.map(v=>v*Math.PI/180),'ZYX');object.updateMatrixWorld(true);}
}
for(const axis of 'xyz')for(const prefix of ['offset','rotate'])$(prefix+'-'+axis).oninput=()=>{applyHolderPosition();notice('Battery frozen. Holder placement preview — click Save holder position to keep it.');};
$('upload-hanger').onclick=()=>$('hanger-file').click();$('hanger-file').onchange=run(async()=>{const f=$('hanger-file').files[0];if(!f)return;await saveFile(f,f.name);await act('import',{source:$('source-select').value});$('hanger-file').value='';});
$('target-visible').onchange=()=>{if(targetGroup)targetGroup.visible=$('target-visible').checked;};$('hanger-visible').onchange=()=>group.visible=$('hanger-visible').checked;
bind('save-position',()=>act('holder_position',{translation:[...'xyz'].map(a=>Number($('offset-'+a).value)),rotation:[...'xyz'].map(a=>Number($('rotate-'+a).value))}));
bind('find-starting-design',()=>act('find_starting_design'));
bind('check-fit',()=>act('accessory_check'));bind('cut-fit',()=>act('accessory_cut',{clearance:Number($('accessory-gap').value)}));

let matePick=null,mateLocked=false,mateData=null,mateBefore=null,collisionGroup=null,mateRestored='',mateMarkers=new THREE.Group();scene.add(mateMarkers);
const matePanel=el('section','');matePanel.className='roundover-controls';matePanel.id='mate-panel';matePanel.innerHTML=`<h3>Mate faces</h3><p>Select the battery mounting face (blue), then the holder face (pink). Mate faces centers and aligns these surfaces while the battery stays fixed.</p><div class="row"><button id="connect-start">Select battery face</button><button id="connect-now" disabled>Mate faces</button><button id="connect-cancel" class="secondary">Cancel selection</button></div><label>Rotate faces (degrees)<input id="connect-angle" type="number" value="0" step="5"></label><div class="holder-nudge"><h3>Move holder across face</h3><label>Step size<input id="mate-nudge-step" type="number" value="1" min="0.001" max="1000" step="0.1"></label><div class="row"><button id="mate-up">↑ Up</button><button id="mate-down">↓ Down</button><button id="mate-left">← Left</button><button id="mate-right">Right →</button></div><p class="muted">Directions follow your current view. Battery stays fixed; the faces stay aligned. Step size uses current model units.</p><p id="mate-nudge-status" role="status"></p></div><details><summary>More alignment controls</summary><div class="row"><button id="mate-suggest">Suggest surface pair</button><button id="mate-battery" class="secondary">Select battery face</button><button id="mate-holder" class="secondary">Select holder face</button></div><p id="mate-status" role="status">Choose mounting surfaces to start. Blue marks the battery; pink marks the holder.</p><div class="row"><label>Insertion direction<select id="mate-axis"><option value="y">Battery front / back</option><option value="x">Battery left / right</option><option value="z">Battery up / down</option></select></label><label>Gap<input id="mate-gap" type="number" value="0" step="0.1"></label><label>Slide<input id="mate-slide" type="number" value="0" step="1"></label><label>Side offset<input id="mate-side" type="number" value="0" step="0.1"></label></div><div class="row"><button id="mate-align">Preview mate</button><button id="mate-flip" class="secondary">Flip direction</button><button id="mate-quarter" class="secondary">Turn 90°</button><button id="mate-back" class="secondary">Slide −1</button><button id="mate-forward" class="secondary">Slide +1</button></div><div class="row"><button id="mate-save">Save mate</button><button id="mate-check" class="secondary">Check collision</button><button id="mate-undo" class="secondary">Undo placement</button><button id="mate-release" class="secondary">Release mate</button></div><p class="muted">Gap, slide and side offset use current model units. Red shows solid interference at the saved position, not an insertion-path or physical-fit test.</p></details>`;
$('viewer').after(matePanel);const connectBar=el('div','');connectBar.className='row';connectBar.style.marginBottom='12px';const connectStartTop=button('Mate faces',startConnect);connectStartTop.id='connect-start-top';connectStartTop.textContent='Select battery face';connectBar.append(connectStartTop,button('Select holder face',()=>chooseMate('holder')));const connectTop=button('Mate faces',connectPoints);connectTop.id='connect-top';connectTop.disabled=true;connectBar.append(connectTop,button('Reopen saved holder',()=>act('restore_holder')));connectBar.lastChild.id='restore-holder';const connectHint=el('span','Select a battery face, then a holder face.');connectHint.id='connect-hint';connectBar.append(connectHint);$('viewer').before(connectBar);
function poseNow(){return {translation:[...'xyz'].map(a=>Number($('offset-'+a).value)),rotation:[...'xyz'].map(a=>Number($('rotate-'+a).value))};}
function setPose(p){for(const [i,a] of [...'xyz'].entries()){$('offset-'+a).value=p.translation[i];$('rotate-'+a).value=Number(p.rotation[i].toFixed(6));}applyHolderPosition();}

let connectionDown=null;
renderer.domElement.addEventListener('pointerdown',e=>{if(matePick&&e.button===0)connectionDown={x:e.clientX,y:e.clientY,id:e.pointerId};},true);
renderer.domElement.addEventListener('pointerup',e=>{if(!matePick||!connectionDown||connectionDown.id!==e.pointerId)return;const start=connectionDown;connectionDown=null;if(Math.hypot(e.clientX-start.x,e.clientY-start.y)>8)return;down=null;try{pickMate(e);}catch(error){connectionStatus('Unable to select that face: '+error.message);}},true);
renderer.domElement.addEventListener('pointercancel',()=>{connectionDown=null;},true);

const facePatchCache=new WeakMap();
function planarPatch(hit,root){
 root.updateMatrixWorld(true);const inverse=root.matrixWorld.clone().invert(),toLocal=new THREE.Matrix4().multiplyMatrices(inverse,hit.object.matrixWorld);
 const normal=hit.face.normal.clone().applyNormalMatrix(new THREE.Matrix3().getNormalMatrix(toLocal)).normalize(),point=hit.point.clone().applyMatrix4(inverse),distance=normal.dot(point);
 const extent=new THREE.Box3().setFromObject(root).getSize(new THREE.Vector3()).length(),eps=Math.max(1e-5,extent*1e-6),triangles=[],edges=new Map();let selected=-1,hasSelectable=false;
 root.traverse(o=>{if(o.userData.selectable)hasSelectable=true;});
 const key=v=>v.toArray().map(n=>Math.round(n/eps)).join(',');
 root.traverse(o=>{if(!o.isMesh||!o.geometry||(hasSelectable&&!o.userData.selectable))return;
  const transform=new THREE.Matrix4().multiplyMatrices(inverse,o.matrixWorld),p=o.geometry.attributes.position,ix=o.geometry.index,count=ix?ix.count:p.count;
  for(let i=0;i<count;i+=3){const vs=[0,1,2].map(j=>new THREE.Vector3().fromBufferAttribute(p,ix?ix.getX(i+j):i+j).applyMatrix4(transform));
   if(vs.some(v=>Math.abs(normal.dot(v)-distance)>eps))continue;
   const cross=vs[1].clone().sub(vs[0]).cross(vs[2].clone().sub(vs[0])),area=cross.length()/2;if(area<eps*eps||Math.abs(cross.normalize().dot(normal))<.99999)continue;
   const id=triangles.length,keys=vs.map(key),edgeKeys=keys.map((k,j)=>[k,keys[(j+1)%3]].sort().join('|'));triangles.push({vs,area,edgeKeys});
   if(o===hit.object&&i/3===hit.faceIndex)selected=id;
   for(const k of edgeKeys){if(!edges.has(k))edges.set(k,[]);edges.get(k).push(id);}
  }
 });
 if(selected<0)throw Error('Select a flat mounting surface. Rotate the view to expose it.');
 const seen=new Set([selected]),queue=[selected];for(let at=0;at<queue.length;at++)for(const k of triangles[queue[at]].edgeKeys)for(const id of edges.get(k))if(!seen.has(id)){seen.add(id);queue.push(id);}
 let area=0;const center=new THREE.Vector3(),positions=[];for(const id of seen){const t=triangles[id];area+=t.area;center.add(t.vs[0].clone().add(t.vs[1]).add(t.vs[2]).multiplyScalar(t.area/3));for(const v of t.vs)positions.push(...v.toArray());}center.divideScalar(area);
 const connector={point:center.toArray(),normal:normal.toArray(),face:hit.object.userData.face||'',triangle:hit.faceIndex};facePatchCache.set(connector,positions);return connector;
}
function highlightMateFace(c,root,color){if(!facePatchCache.has(c)&&Number.isInteger(c.triangle)){let face;root.traverse(o=>{if(o.isMesh&&o.userData.face===c.face&&(!face||o.userData.selectable))face=o;});if(face){root.updateMatrixWorld(true);const g=face.geometry,p=g.attributes.position,ix=g.index,i=c.triangle*3;if(i+2<(ix?ix.count:p.count)){const vs=[0,1,2].map(j=>new THREE.Vector3().fromBufferAttribute(p,ix?ix.getX(i+j):i+j)),normal=vs[1].clone().sub(vs[0]).cross(vs[2].clone().sub(vs[0])).normalize(),point=vs[0].clone().add(vs[1]).add(vs[2]).divideScalar(3).applyMatrix4(face.matrixWorld);try{const rebuilt=planarPatch({object:face,face:{normal},faceIndex:c.triangle,point},root);facePatchCache.set(c,facePatchCache.get(rebuilt));}catch{}}}}const positions=facePatchCache.get(c);if(!positions)return;const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));const overlay=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color,side:THREE.DoubleSide,transparent:true,opacity:.7,depthTest:false,depthWrite:false}));root.updateMatrixWorld(true);overlay.matrixAutoUpdate=false;overlay.matrix.copy(root.matrixWorld);overlay.renderOrder=29;overlay.raycast=()=>{};mateMarkers.add(overlay);}

function connector(hit,root){const normal=hit.face.normal.clone().transformDirection(hit.object.matrixWorld);const point=hit.point.clone();return {point:root.worldToLocal(point).toArray(),normal:normal.applyQuaternion(root.quaternion.clone().invert()).normalize().toArray(),face:hit.object.userData.face||''};}
function marker(c,root,color){highlightMateFace(c,root,color);const p=root.localToWorld(new THREE.Vector3(...c.point)),n=new THREE.Vector3(...c.normal).applyQuaternion(root.quaternion);const len=Math.max(2,new THREE.Box3().setFromObject(root).getSize(new THREE.Vector3()).length()*.09);const arrow=new THREE.ArrowHelper(n,p,len,color);arrow.traverse(o=>{if(o.material){o.material.depthTest=false;o.renderOrder=30;}});mateMarkers.add(arrow);const dot=new THREE.Mesh(new THREE.SphereGeometry(len*.1,12,8),new THREE.MeshBasicMaterial({color,depthTest:false}));dot.position.copy(p);dot.renderOrder=31;dot.raycast=()=>{};mateMarkers.add(dot);}
function markMates(){mateMarkers.clear();if(mateData?.battery)marker(mateData.battery,targetGroup,0x00bfff);if(mateData?.holder)marker(mateData.holder,group,0xff45ca);}
function mateLockUI(){for(const axis of 'xyz')for(const prefix of ['offset','rotate'])$(prefix+'-'+axis).disabled=mateLocked;dragToggle.disabled=motionMode.disabled=rotationAxis.disabled=mateLocked;for(const b of rotateTools.querySelectorAll('button'))b.disabled=mateLocked;}
function connectionStatus(text){notice(text);$('mate-status').textContent=text;$('connect-hint').textContent=text;const ready=!!(mateData?.battery&&mateData?.holder)&&!matePick;$('connect-now').disabled=$('connect-top').disabled=!ready;}
async function startConnect(){if(!targetGroup||!group.children.length){notice('Loading models for face selection…');await show(state.proposal?'preview':'current');}if(!targetGroup||!group.children.length)throw Error('Load both models before connecting them');holderDrag=null;down=null;mateBefore ||= poseNow();mateData={axis:'y',turn:0};mateMarkers.clear();for(const k of ['gap','slide','side'])$('mate-'+k).value=0;$('connect-angle').value=0;chooseMate('battery');connectionStatus('1 of 2: click a flat face on the gold battery. It will highlight blue.');}
function connectPoints(){if(!mateData?.battery||!mateData?.holder)throw Error('Select both faces first');for(const k of ['gap','slide','side'])$('mate-'+k).value=0;const n=new THREE.Vector3(...mateData.battery.normal);if(Math.abs(n[$('mate-axis').value])>.99)$('mate-axis').value=['x','y','z'].sort((a,b)=>Math.abs(n[a])-Math.abs(n[b]))[0];previewMate();connectionStatus('Connected. Flip or rotate around the connection; Save connection keeps this placement.');}
function chooseMate(which){$('holder-gizmo-enabled').checked=false;syncHolderGizmo();if(!targetGroup||!group.children.length)throw Error('Load a battery and holder first');matePick=which;controls.enabled=true;dragToggle.checked=false;mateLocked=false;mateLockUI();connectionStatus('Click the '+which+' mounting face in the viewer. Drag to rotate the view if needed.');}
function pickMate(e){const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const root=matePick==='battery'?targetGroup:group;root.updateMatrixWorld(true);let selectable=false;root.traverse(o=>{if(o.userData.selectable)selectable=true;});const hit=ray.intersectObjects(root.children,true).find(h=>h.face&&h.object.isMesh&&(!selectable||h.object.userData.selectable));if(!hit){connectionStatus('No face selected. Click a flat surface on the '+(matePick==='battery'?'gold battery':'dark holder')+'.');return;}mateData ||= {axis:'y',turn:0};const chosen=matePick;mateData[chosen]=planarPatch(hit,root);matePick=null;markMates();if(chosen==='battery'&&!mateData.holder){chooseMate('holder');connectionStatus('2 of 2: click the matching holder face. It will highlight pink.');}else connectionStatus(mateData.battery&&mateData.holder?'Both faces selected. Click Mate faces.':'Select the battery face next.');}
function surfaces(root){const out=[];root.updateMatrixWorld(true);root.traverse(o=>{if(!o.isMesh||!o.geometry||o.material.colorWrite===false)return;const g=o.geometry,p=g.attributes.position,idx=g.index;let total=0,center=new THREE.Vector3(),normal=new THREE.Vector3();for(let i=0;i<(idx?idx.count:p.count);i+=3){const a=new THREE.Vector3().fromBufferAttribute(p,idx?idx.getX(i):i),b=new THREE.Vector3().fromBufferAttribute(p,idx?idx.getX(i+1):i+1),c=new THREE.Vector3().fromBufferAttribute(p,idx?idx.getX(i+2):i+2),cross=b.clone().sub(a).cross(c.clone().sub(a)),area=cross.length()/2;total+=area;center.add(a.add(b).add(c).multiplyScalar(area/3));normal.add(cross);}if(total>1e-5&&normal.length()/(total*2)>.995){center.divideScalar(total);normal.normalize();out.push({point:center.toArray(),normal:normal.toArray(),face:o.userData.face||'',area:total});}});return out.sort((a,b)=>b.area-a.area);}
function suggestMate(){if(!targetGroup||!group.children.length)throw Error('Load both models first');const bs=surfaces(targetGroup),hs=surfaces(group);const battery=bs.filter(x=>x.normal[2]>.7).sort((a,b)=>b.point[2]-a.point[2]||b.area-a.area).slice(0,12).sort((a,b)=>b.area-a.area)[0]||bs[0];const holder=hs[0];if(!battery||!holder)throw Error('No planar surface pair found. Choose surfaces manually.');mateBefore ||= poseNow();mateData={battery,holder,axis:'y',turn:0};markMates();$('mate-status').textContent='Suggested planar surfaces marked. This is a geometric guess—choose different surfaces if these are not the mounting contacts.';}
function tangent(n,axis){const t=axis.clone().addScaledVector(n,-axis.dot(n));if(t.length()<.01)throw Error('That insertion direction is perpendicular to the surface. Choose another direction.');return t.normalize();}
function previewMate(){if(!mateData?.battery||!mateData?.holder)throw Error('Choose a battery surface and a holder surface first');mateBefore ||= poseNow();const gap=Number($('mate-gap').value),slide=Number($('mate-slide').value),side=Number($('mate-side').value);if(![gap,slide,side].every(x=>Number.isFinite(x)&&Math.abs(x)<=10000))throw Error('Use finite offsets within 10,000 model units');const bn=new THREE.Vector3(...mateData.battery.normal).normalize().applyQuaternion(targetGroup.quaternion),hn=new THREE.Vector3(...mateData.holder.normal).normalize();const axis=$('mate-axis').value,desired=tangent(bn,new THREE.Vector3(axis==='x'?1:0,axis==='y'?1:0,axis==='z'?1:0).applyQuaternion(targetGroup.quaternion));let localAxis=new THREE.Vector3(0,1,0);if(Math.abs(localAxis.dot(hn))>.95)localAxis.set(1,0,0);const ht=tangent(hn,localAxis);const targetNormal=bn.clone().negate(),targetT=desired.clone().applyAxisAngle(bn,(mateData.turn||0)*Math.PI/180);const basisH=new THREE.Matrix4().makeBasis(ht.clone().cross(hn),ht,hn),basisB=new THREE.Matrix4().makeBasis(targetT.clone().cross(targetNormal),targetT,targetNormal);const q=new THREE.Quaternion().setFromRotationMatrix(basisB.multiply(basisH.invert()));const sideAxis=desired.clone().cross(bn).normalize(),seat=targetGroup.localToWorld(new THREE.Vector3(...mateData.battery.point)).addScaledVector(bn,gap).addScaledVector(desired,slide).addScaledVector(sideAxis,side);const position=seat.sub(new THREE.Vector3(...mateData.holder.point).applyQuaternion(q)),euler=new THREE.Euler().setFromQuaternion(q,'ZYX');setPose({translation:position.toArray(),rotation:[euler.x,euler.y,euler.z].map(THREE.MathUtils.radToDeg)});Object.assign(mateData,{axis,gap,slide,side});mateLocked=true;mateLockUI();matePick=null;dragToggle.checked=false;controls.enabled=true;markMates();$('mate-status').textContent='Mate preview: faces aligned. Use Slide to move along the insertion direction; dragging now rotates the view. Save mate when ready.';}
function nudgeVector(normal,right,up,direction,step){
 const horizontal=direction==='left'||direction==='right';const intended=horizontal?right:up;
 const vector=horizontal?new THREE.Vector3().crossVectors(up,normal):new THREE.Vector3().crossVectors(normal,right);
 if(vector.length()<1e-6||Math.abs(normal.dot(new THREE.Vector3().crossVectors(right,up)))<.04)throw Error('Rotate the view toward the selected face to use the direction buttons.');
 vector.normalize();if(vector.dot(intended)<0)vector.negate();return vector.multiplyScalar(step*(direction==='left'||direction==='down'?-1:1));
}
function nudgeHolder(direction){
 if(!mateData?.battery||!mateData?.holder)throw Error('Select both mounting faces and click Mate faces first.');
 const step=Number($('mate-nudge-step').value);if(!Number.isFinite(step)||step<=0||step>1000)throw Error('Use a step size greater than 0 and no larger than 1,000.');
 if(!mateLocked)connectPoints();
 const n=new THREE.Vector3(...mateData.battery.normal).applyQuaternion(targetGroup.quaternion).normalize();
 const right=new THREE.Vector3(1,0,0).applyQuaternion(camera.quaternion),up=new THREE.Vector3(0,1,0).applyQuaternion(camera.quaternion),delta=nudgeVector(n,right,up,direction,step);
 const axis=$('mate-axis').value,slideAxis=tangent(n,new THREE.Vector3(axis==='x'?1:0,axis==='y'?1:0,axis==='z'?1:0).applyQuaternion(targetGroup.quaternion)),sideAxis=slideAxis.clone().cross(n).normalize();
 $('mate-slide').value=Number($('mate-slide').value)+delta.dot(slideAxis);$('mate-side').value=Number($('mate-side').value)+delta.dot(sideAxis);previewMate();
 $('mate-nudge-status').textContent='Moved '+direction+' by '+step+' model units. Save connection to keep this position.';notice($('mate-nudge-status').textContent);
}
for(const direction of ['up','down','left','right'])bind('mate-'+direction,()=>nudgeHolder(direction));
function restoreMate(){const m=state.mate;if(!m){mateData=null;mateLocked=false;mateRestored='';mateLockUI();mateMarkers.clear();return;}if(mateRestored===state.id+JSON.stringify(m))return;mateRestored=state.id+JSON.stringify(m);mateData=m;mateLocked=true;mateLockUI();$('mate-axis').value=m.axis;for(const key of ['gap','slide','side'])$('mate-'+key).value=m[key]||0;dragToggle.checked=false;controls.enabled=true;markMates();$('mate-status').textContent='Saved mate loaded. Adjust Slide or Gap to preview a new position.';}
function showCollision(){if(collisionGroup){scene.remove(collisionGroup);collisionGroup=null;}const check=state.clearance_check;if(!check?.view)return;collisionGroup=mesh(check.view,0xff2020,'interference');collisionGroup.position.copy(group.position);collisionGroup.quaternion.copy(group.quaternion);collisionGroup.traverse(o=>{if(o.material){o.material.depthTest=false;o.material.transparent=true;o.material.opacity=.85;o.renderOrder=25;}});scene.add(collisionGroup);}
bind('connect-start',startConnect);bind('connect-now',connectPoints);bind('connect-cancel',()=>{matePick=null;mateLocked=false;mateLockUI();mateData=null;mateMarkers.clear();connectionStatus('Selection cancelled. Select battery face to start again.');});$('connect-angle').onchange=run(()=>{if(!mateData?.battery||!mateData?.holder)throw Error('Select battery face first');const turn=Number($('connect-angle').value);if(!Number.isFinite(turn))throw Error('Enter an angle in degrees');mateData.turn=turn%360;previewMate();});bind('mate-suggest',suggestMate);bind('mate-battery',()=>chooseMate('battery'));bind('mate-holder',()=>chooseMate('holder'));bind('mate-align',previewMate);
for(const [id,amount] of [['mate-flip',180],['mate-quarter',90]])bind(id,()=>{if(!mateData)throw Error('Select mating surfaces first');mateData.turn=((mateData.turn||0)+amount)%360;previewMate();});
for(const [id,amount] of [['mate-back',-1],['mate-forward',1]])bind(id,()=>{$('mate-slide').value=Number($('mate-slide').value)+amount;previewMate();});
for(const id of ['mate-gap','mate-slide','mate-side','mate-axis'])$(id).onchange=run(()=>{if(mateData?.holder&&mateData?.battery)previewMate();});
matePanel.append(button('Center faces',connectPoints),button('Flip',()=>{if(!mateData?.holder)throw Error('Select battery face first');mateData.turn=((mateData.turn||0)+180)%360;$('connect-angle').value=mateData.turn;previewMate();}),button('Save connection',async()=>{previewMate();await act('holder_position',{...poseNow(),mate:mateData});}));
bind('mate-save',async()=>{previewMate();await act('holder_position',{...poseNow(),mate:mateData});});
bind('mate-check',async()=>{await act('holder_position',{...poseNow(),...(mateLocked?{mate:mateData}:{})});await act('accessory_check');});
bind('mate-undo',()=>{if(mateBefore)setPose(mateBefore);mateBefore=null;mateLocked=false;mateLockUI();mateData=null;mateMarkers.clear();$('mate-status').textContent='Previous placement restored as a preview. Save holder position to keep it.';});
bind('mate-release',async()=>{await act('holder_position',{...poseNow(),mate:null});mateLocked=false;mateLockUI();mateData=null;matePick=null;mateMarkers.clear();dragToggle.checked=true;dragToggle.onchange();$('mate-status').textContent='Mate released. Free holder movement restored.';});

// Camera-only navigation cube. All directions are independent of CAD coordinates.
const cubePrefsKey='studio-viewcube:'+params.get('project');let cubePrefs={mode:'hybrid',size:'automatic',basis:[0,0,0,1],home:null};try{Object.assign(cubePrefs,JSON.parse(localStorage.getItem(cubePrefsKey)||'{}'));}catch{}
const cubeBasis=new THREE.Quaternion().fromArray(cubePrefs.basis),cubeRoot=el('div','');cubeRoot.id='view-cube';cubeRoot.innerHTML='<div class="cube-tools"><button id="cube-home" title="Go Home" aria-label="Go Home">⌂</button><button id="cube-roll-left" title="Roll left 90 degrees" aria-label="Roll left 90 degrees">↶</button><button id="cube-roll-right" title="Roll right 90 degrees" aria-label="Roll right 90 degrees">↷</button><button id="cube-menu-button" aria-label="ViewCube menu" title="View and camera settings">⋮</button></div><div id="cube-canvas" title="Click a face, edge, or corner. Drag to orbit." aria-label="Navigation cube"></div><div id="cube-caption" aria-live="polite">ViewCube</div><div id="cube-menu" hidden></div>';$('viewer').append(cubeRoot);
const cubeScene=new THREE.Scene(),cubeCamera=new THREE.OrthographicCamera(-1.8,1.8,1.8,-1.8,.1,30),cubeRenderer=new THREE.WebGLRenderer({alpha:true,antialias:true});cubeRenderer.setPixelRatio(Math.min(devicePixelRatio,2));$('cube-canvas').append(cubeRenderer.domElement);
const cubeNames=['Right','Left','Front','Back','Top','Bottom'];const cubeMaterials=cubeNames.map(name=>{const c=document.createElement('canvas');c.width=c.height=256;const x=c.getContext('2d');x.fillStyle='#eff5f5';x.fillRect(0,0,256,256);x.strokeStyle='#59717a';x.lineWidth=8;x.strokeRect(4,4,248,248);x.fillStyle='#173f49';x.font='bold 40px system-ui';x.textAlign='center';x.textBaseline='middle';x.fillText(name.toUpperCase(),128,128);return new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(c)});});
const cubeGeometry=new THREE.BoxGeometry(2,2,2);for(let i=0;i<cubeGeometry.attributes.position.count;i++){const n=new THREE.Vector3().fromBufferAttribute(cubeGeometry.attributes.normal,i),p=new THREE.Vector3().fromBufferAttribute(cubeGeometry.attributes.position,i),up=Math.abs(n.z)>.99?new THREE.Vector3(0,1,0):new THREE.Vector3(0,0,1),right=up.clone().cross(n);cubeGeometry.attributes.uv.setXY(i,(p.dot(right)+1)/2,(p.dot(up)+1)/2);}const cubeMesh=new THREE.Mesh(cubeGeometry,cubeMaterials);cubeScene.add(cubeMesh);const cubeDirections={front:[0,1,0],back:[0,-1,0],left:[-1,0,0],right:[1,0,0],top:[0,0,1],bottom:[0,0,-1]};let cubeFace=false,cubeDown=null;
function saveCubePrefs(){cubePrefs.basis=cubeBasis.toArray();localStorage.setItem(cubePrefsKey,JSON.stringify(cubePrefs));}
function cubeSize(){const sizes={tiny:76,small:96,normal:120,large:160,automatic:$('viewer').clientWidth<650?90:120};const size=sizes[cubePrefs.size]||120;cubeRenderer.setSize(size,size);cubeRoot.style.width=size+'px';}
function cameraHalfHeight(){return camera.isOrthographicCamera?(camera.top-camera.bottom)/2/camera.zoom:camera.position.distanceTo(controls.target)*Math.tan(THREE.MathUtils.degToRad(camera.fov/2));}
function cubeProjection(face=false,forceOrthographic=false,override=null){const ortho=override??(forceOrthographic||cubePrefs.mode==='orthographic'||(cubePrefs.mode==='hybrid'&&face));if(!!camera.isOrthographicCamera===ortho)return;const old=camera,target=controls.target.clone(),enabled=controls.enabled,aspect=$('viewer').clientWidth/$('viewer').clientHeight,half=cameraHalfHeight();camera=ortho?new THREE.OrthographicCamera(-half*aspect,half*aspect,half,-half,.01,20000):new THREE.PerspectiveCamera(40,aspect,.01,20000);camera.aspect=aspect;camera.position.copy(old.position);camera.up.copy(old.up);if(!ortho)camera.position.copy(target).add(old.position.clone().sub(target).normalize().multiplyScalar(half/Math.tan(THREE.MathUtils.degToRad(20))));camera.lookAt(target);controls.dispose();controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.enabled=enabled;controls.target.copy(target);controls.update();if(document.body.classList.contains('cad-desktop'))setCADNavigation(cadNavigation);document.dispatchEvent(new Event('studio-camera-controls-changed'));}
function refreshCameraControls(){const target=controls.target.clone(),enabled=controls.enabled;controls.dispose();controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.enabled=enabled;controls.target.copy(target);controls.update();if(document.body.classList.contains('cad-desktop'))setCADNavigation(cadNavigation);document.dispatchEvent(new Event('studio-camera-controls-changed'));}
function cubeAim(direction,up,fit=false,bounds=box){let distance=camera.position.distanceTo(controls.target);if(fit&&bounds){controls.target.set(...[0,1,2].map(i=>(bounds[i]+bounds[i+3])/2));const radius=new THREE.Vector3(bounds[3]-bounds[0],bounds[4]-bounds[1],bounds[5]-bounds[2]).length()/2;const aspect=$('viewer').clientWidth/$('viewer').clientHeight;const half=Math.max(.01,radius*1.12/Math.min(1,aspect));distance=half/Math.tan(THREE.MathUtils.degToRad(20));if(camera.isOrthographicCamera){camera.top=half;camera.bottom=-half;camera.left=-half*aspect;camera.right=half*aspect;camera.zoom=1;camera.updateProjectionMatrix();}}camera.position.copy(controls.target).add(direction.clone().normalize().multiplyScalar(Math.max(distance,.01)));camera.up.copy(up);camera.lookAt(controls.target);refreshCameraControls();}
function cubeSnap(v){cubeFace=v.filter(x=>x!==0).length===1;cubeProjection(cubeFace);const local=new THREE.Vector3(...v).normalize(),up=Math.abs(local.z)>.99?new THREE.Vector3(0,1,0):new THREE.Vector3(0,0,1);cubeAim(local.applyQuaternion(cubeBasis),up.applyQuaternion(cubeBasis));$('cube-caption').textContent=v.map((x,i)=>x?(i===0?(x>0?'Right':'Left'):i===1?(x>0?'Front':'Back'):(x>0?'Top':'Bottom')):'').filter(Boolean).join(' · ');}
function cubeHome(){const h=cubePrefs.home;cubeFace=false;cubeProjection(false);if(h){if(h.fit)cubeAim(new THREE.Vector3(...h.direction),new THREE.Vector3(...h.up),true);else{controls.target.fromArray(h.target);cubeAim(new THREE.Vector3(...h.direction),new THREE.Vector3(...h.up));camera.position.copy(controls.target).add(new THREE.Vector3(...h.direction).multiplyScalar(h.distance));if(camera.isOrthographicCamera){const half=h.half,aspect=camera.aspect;camera.top=half;camera.bottom=-half;camera.left=-half*aspect;camera.right=half*aspect;camera.zoom=1;camera.updateProjectionMatrix();}controls.update();}}else cubeAim(new THREE.Vector3(1.2,1.5,1).normalize().applyQuaternion(cubeBasis),new THREE.Vector3(0,0,1).applyQuaternion(cubeBasis),true);$('cube-caption').textContent='Home';}
function cubeSaveHome(fit){cubePrefs.home={fit,direction:camera.position.clone().sub(controls.target).normalize().toArray(),up:camera.up.toArray(),target:controls.target.toArray(),distance:camera.position.distanceTo(controls.target),half:cameraHalfHeight()};saveCubePrefs();notice('Home view saved ('+(fit?'fit to model':'fixed distance')+').');}
function cubeRoll(sign){const forward=controls.target.clone().sub(camera.position).normalize();camera.up.applyAxisAngle(forward,sign*Math.PI/2);camera.lookAt(controls.target);refreshCameraControls();}
function cubeSetFace(name){const dir=camera.position.clone().sub(controls.target).normalize(),up=camera.up.clone().addScaledVector(dir,-camera.up.dot(dir)).normalize();const canonicalDir=new THREE.Vector3(...cubeDirections[name]),canonicalUp=Math.abs(canonicalDir.z)>.99?new THREE.Vector3(0,1,0):new THREE.Vector3(0,0,1);const from=new THREE.Matrix4().makeBasis(canonicalUp.clone().cross(canonicalDir),canonicalUp,canonicalDir),to=new THREE.Matrix4().makeBasis(up.clone().cross(dir),up,dir);cubeBasis.setFromRotationMatrix(to.multiply(from.invert()));saveCubePrefs();notice('Current camera view is now '+name+'. Model coordinates are unchanged.');}
const cubeMenu=$('cube-menu');function cubeAction(label,fn){const b=document.createElement('button');b.textContent=label;b.onclick=e=>{e.stopPropagation();fn();cubeMenu.hidden=true;};cubeMenu.append(b);}
cubeAction('Go Home',cubeHome);cubeAction('Fit model',()=>cubeAim(camera.position.clone().sub(controls.target),camera.up.clone(),true));
const projectionLabel=el('label','Camera projection'),projectionSelect=el('select','');projectionSelect.id='cube-projection';for(const [value,label] of [['orthographic','Orthographic'],['perspective','Perspective'],['hybrid','Perspective with Ortho Faces']])projectionSelect.append(new Option(label,value));projectionSelect.value=cubePrefs.mode;projectionLabel.append(projectionSelect);cubeMenu.append(projectionLabel);projectionSelect.onchange=()=>{cubePrefs.mode=projectionSelect.value;cubeProjection(cubeFace);saveCubePrefs();};
cubeAction('Set Home — Fit to View',()=>cubeSaveHome(true));cubeAction('Set Home — Fixed Distance',()=>cubeSaveHome(false));cubeAction('Reset Home',()=>{cubePrefs.home=null;saveCubePrefs();cubeHome();});
const faceLabel=el('label','Set current view as'),faceSelect=el('select','');faceSelect.id='cube-face-name';for(const name of Object.keys(cubeDirections))faceSelect.append(new Option(name[0].toUpperCase()+name.slice(1),name));faceLabel.append(faceSelect);cubeMenu.append(faceLabel);cubeAction('Set selected face direction',()=>cubeSetFace(faceSelect.value));cubeAction('Reset face directions',()=>{cubeBasis.identity();saveCubePrefs();cubeSnap(cubeDirections[faceSelect.value]);});
const sizeLabel=el('label','ViewCube size'),sizeSelect=el('select','');sizeSelect.id='cube-size';for(const name of ['automatic','large','normal','small','tiny'])sizeSelect.append(new Option(name[0].toUpperCase()+name.slice(1),name));sizeSelect.value=cubePrefs.size;sizeLabel.append(sizeSelect);cubeMenu.append(sizeLabel);sizeSelect.onchange=()=>{cubePrefs.size=sizeSelect.value;cubeSize();saveCubePrefs();};
const viewsLabel=el('label','Face / edge / corner view'),viewsSelect=el('select','');viewsSelect.id='cube-standard-view';for(let x=-1;x<=1;x++)for(let y=-1;y<=1;y++)for(let z=-1;z<=1;z++){if(!x&&!y&&!z)continue;const v=[x,y,z],name=[x?(x>0?'Right':'Left'):'',y?(y>0?'Front':'Back'):'',z?(z>0?'Top':'Bottom'):''].filter(Boolean).join(' / ');viewsSelect.append(new Option(name,JSON.stringify(v)));}viewsLabel.append(viewsSelect);cubeMenu.append(viewsLabel);cubeAction('Go to selected view',()=>cubeSnap(JSON.parse(viewsSelect.value)));
const help=el('p','Click a face, edge or corner to orient the camera. Drag the cube to orbit; use ↶ / ↷ to roll 90°. Right-click for projection, Home and direction settings. These controls never move parts.');help.className='muted';cubeMenu.append(help);
$('cube-menu-button').onclick=()=>cubeMenu.hidden=!cubeMenu.hidden;$('cube-home').onclick=cubeHome;$('cube-roll-left').onclick=()=>cubeRoll(-1);$('cube-roll-right').onclick=()=>cubeRoll(1);cubeRenderer.domElement.oncontextmenu=e=>{e.preventDefault();cubeMenu.hidden=false;};
cubeRenderer.domElement.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();cubeMenu.hidden=true;cubeDown={x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,dragged:false};cubeRenderer.domElement.setPointerCapture(e.pointerId);};
cubeRenderer.domElement.onpointermove=e=>{if(!cubeDown)return;const dx=e.clientX-cubeDown.lastX,dy=e.clientY-cubeDown.lastY;if(Math.hypot(e.clientX-cubeDown.x,e.clientY-cubeDown.y)>4)cubeDown.dragged=true;if(cubeDown.dragged){cubeFace=false;cubeProjection(false);const offset=camera.position.clone().sub(controls.target),up=camera.up.clone().normalize(),right=new THREE.Vector3(1,0,0).applyQuaternion(camera.quaternion);const q=new THREE.Quaternion().setFromAxisAngle(up,-dx*.01).multiply(new THREE.Quaternion().setFromAxisAngle(right,-dy*.01));offset.applyQuaternion(q);camera.up.applyQuaternion(q);camera.position.copy(controls.target).add(offset);camera.lookAt(controls.target);refreshCameraControls();$('cube-caption').textContent='Orbit';}cubeDown.lastX=e.clientX;cubeDown.lastY=e.clientY;};
cubeRenderer.domElement.onpointerup=e=>{if(!cubeDown)return;const dragged=cubeDown.dragged;cubeDown=null;if(dragged)return;const rect=cubeRenderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),cubeCamera);const hit=ray.intersectObject(cubeMesh)[0];if(hit){const v=hit.point.toArray().map(n=>Math.abs(n)>.72?Math.sign(n):0);cubeSnap(v);}};cubeRenderer.domElement.onpointercancel=()=>cubeDown=null;
function updateViewCube(){if(typeof cubeRenderer==='undefined')return;if(cubePrefs.mode==='hybrid'&&cubeFace){const d=camera.position.clone().sub(controls.target).normalize().applyQuaternion(cubeBasis.clone().invert());if(Math.max(Math.abs(d.x),Math.abs(d.y),Math.abs(d.z))<.99999){cubeFace=false;cubeProjection(false);}}const inverse=cubeBasis.clone().invert(),dir=camera.position.clone().sub(controls.target).normalize().applyQuaternion(inverse);cubeCamera.position.copy(dir.multiplyScalar(6));cubeCamera.up.copy(new THREE.Vector3(0,1,0).applyQuaternion(camera.quaternion).applyQuaternion(inverse));cubeCamera.lookAt(0,0,0);cubeRenderer.render(cubeScene,cubeCamera);}
cubeRoot.addEventListener('pointerdown',e=>e.stopPropagation());document.addEventListener('pointerdown',e=>{if(!cubeRoot.contains(e.target))cubeMenu.hidden=true;});document.addEventListener('keydown',e=>{if(e.key==='Escape')cubeMenu.hidden=true;});new ResizeObserver(cubeSize).observe($('viewer'));cubeSize();cubeProjection(false);$('fit').onclick=()=>cubeAim(camera.position.clone().sub(controls.target),camera.up.clone(),true);$('view-angle').onchange=()=>{const v=$('view-angle').value;if(cubeDirections[v])cubeSnap(cubeDirections[v]);else if(v==='perspective')cubeHome();else angle();};

// Holder manipulator: a pivot proxy keeps camera, battery and holder transforms separate.
const gizmoPanel=el('section','');gizmoPanel.id='holder-gizmo-panel';gizmoPanel.className='roundover-controls';gizmoPanel.innerHTML=`<h3>Move & rotate holder</h3><div class="row"><button id="lock-battery-move-holder">Lock battery & move holder</button><button id="holder-quick-move" class="secondary">Move holder</button><button id="holder-quick-rotate" class="secondary">Rotate holder</button><strong class="battery-lock-status">Battery locked</strong><label><input id="holder-lock-view" type="checkbox" checked> Keep view fixed</label><label><input id="holder-gizmo-enabled" type="checkbox"> Show holder handles</label><label>Action<select id="holder-gizmo-mode"><option value="free">Free move</option><option value="translate">Move</option><option value="rotate">Rotate</option></select></label><label>Axes<select id="holder-gizmo-space"><option value="world">World</option><option value="local">Holder</option></select></label><label>Handle size<input id="holder-gizmo-size" type="range" min="0.5" max="2" step="0.1" value="1"></label></div><p>Drag arrows along an axis, squares across a plane, the center to move freely, or rings to rotate. Battery stays fixed. Uncheck Keep view fixed to orbit the camera; use the arrows and rings to move only the holder.</p><div class="row"><label><input id="holder-gizmo-snap" type="checkbox"> Snap</label><label>Move increment<input id="holder-gizmo-step" type="number" value="1" min="0.001" step="0.1"></label><label>Angle increment °<input id="holder-gizmo-angle" type="number" value="15" min="0.1" max="180" step="1"></label></div><div class="row"><button id="holder-gizmo-save">Save holder position</button><button id="holder-gizmo-undo" class="secondary">Undo move</button><button id="holder-gizmo-redo" class="secondary">Redo move</button><button id="holder-gizmo-cancel" class="secondary">Cancel unsaved moves</button></div><details><summary>Exact moves, pivot & point alignment</summary><div class="row"><label>X<input id="gizmo-value-x" type="number" value="0" step="0.1"></label><label>Y<input id="gizmo-value-y" type="number" value="0" step="0.1"></label><label>Z<input id="gizmo-value-z" type="number" value="0" step="0.1"></label></div><div class="row"><button id="gizmo-move-exact">Move by X/Y/Z</button><button id="gizmo-rotate-exact">Rotate by X/Y/Z °</button><button id="gizmo-point-position">Move selected point to X/Y/Z</button></div><div class="row"><button id="gizmo-pivot">Pick pivot on holder</button><button id="gizmo-edit-pivot">Adjust pivot with handles</button><button id="gizmo-reset-pivot">Reset pivot</button><button id="gizmo-point">Point to point</button></div><p>Exact moves use the selected axes. Point positions use world coordinates. Set a pivot by clicking the holder or move and rotate the pivot handles, then finish. Escape cancels a point selection.</p></details><p id="holder-gizmo-status" role="status">Arrows move the holder; rings rotate it. Distances use current model units.</p>`; $('viewer').after(gizmoPanel);const gizmoQuickbar=gizmoPanel.querySelector('.row');gizmoQuickbar.id='holder-gizmo-toolbar';$('viewer').before(gizmoQuickbar);$('lock-battery-move-holder').after($('holder-gizmo-undo'),$('holder-gizmo-redo'));$('holder-gizmo-undo').textContent='↶ Undo';$('holder-gizmo-redo').textContent='↷ Redo';$('holder-gizmo-undo').title='Undo the last holder move or rotation';$('holder-gizmo-redo').title='Redo the last undone holder move or rotation';dragToggle.checked=false;
const gizmoProxy=new THREE.Object3D();scene.add(gizmoProxy);const holderTranslate=new TransformControls(camera,renderer.domElement),holderRotate=new TransformControls(camera,renderer.domElement);holderTranslate.setMode('translate');holderRotate.setMode('rotate');scene.add(holderTranslate.getHelper(),holderRotate.getHelper());
let gizmoPivot=null,gizmoPivotFrame=new THREE.Quaternion(),gizmoPivotEditing=false,gizmoDrag=null,gizmoPick=null,gizmoClickUntil=0,gizmoModel='',gizmoUndo=[],gizmoRedo=[],gizmoSessionPose=null,gizmoPointer=null,gizmoPoint=null;
function gizmoEnabled(){return !!state?.target_tool&&!!group.children.length&&$('holder-gizmo-enabled').checked&&!matePick&&!gizmoPick;}
function gizmoStatus(t){$('holder-gizmo-status').textContent=t;}
function holderLocalCenter(){group.updateMatrixWorld(true);return group.worldToLocal(new THREE.Box3().setFromObject(group).getCenter(new THREE.Vector3()));}
function syncHolderGizmo(){
 document.body.classList.toggle('accessory-workbench',!!state?.target_tool);gizmoPanel.hidden=gizmoQuickbar.hidden=!state?.target_tool;dragLabel.hidden=motionLabel.hidden=axisLabel.hidden=rotateTools.hidden=true;if(!state?.target_tool){holderTranslate.detach();holderRotate.detach();return;}
 if(gizmoModel!==viewKey){gizmoModel=viewKey;gizmoPivot=null;gizmoPivotFrame.identity();gizmoUndo=[];gizmoRedo=[];gizmoSessionPose=null;}
 $('holder-gizmo-undo').disabled=!gizmoUndo.length||!!gizmoDrag;$('holder-gizmo-redo').disabled=!gizmoRedo.length||!!gizmoDrag;controls.enabled=!$('holder-lock-view').checked&&!gizmoDrag;if(!gizmoSessionPose&&group.children.length)gizmoSessionPose=poseNow();const active=gizmoEnabled()&&group.visible;holderTranslate.camera=holderRotate.camera=camera;
 if(!active){holderTranslate.detach();holderRotate.detach();holderTranslate.enabled=holderRotate.enabled=false;return;}
 if(!gizmoSessionPose)gizmoSessionPose=poseNow();
 if(!gizmoDrag){if(!gizmoPivot)gizmoPivot=holderLocalCenter();group.updateMatrixWorld(true);gizmoProxy.position.copy(group.localToWorld(gizmoPivot.clone()));gizmoProxy.quaternion.copy(group.quaternion).multiply(gizmoPivotFrame);gizmoProxy.updateMatrixWorld(true);}
 const mode=$('holder-gizmo-mode').value,space=$('holder-gizmo-space').value,size=Number($('holder-gizmo-size').value);
 const snap=$('holder-gizmo-snap').checked,step=Number($('holder-gizmo-step').value),angle=Number($('holder-gizmo-angle').value);
 for(const [control,visible] of [[holderTranslate,mode!=='rotate'],[holderRotate,mode!=='translate']]){control.setSpace(space);control.setSize(size*(control===holderRotate&&mode==='free'?1.25:1));control.setTranslationSnap(snap&&step>0?step:null);control.setRotationSnap(snap&&angle>0?THREE.MathUtils.degToRad(angle):null);if(visible){if(control.object!==gizmoProxy)control.attach(gizmoProxy);}else control.detach();if(!gizmoDrag)control.enabled=visible;}
 controls.enabled=!gizmoDrag&&!$('holder-lock-view').checked;renderer.domElement.style.cursor='auto';$('holder-gizmo-undo').disabled=!gizmoUndo.length;$('holder-gizmo-redo').disabled=!gizmoRedo.length;
}
function poseFromPivot(current,start,holder){const m=new THREE.Matrix4().multiplyMatrices(current,start.clone().invert()).multiply(holder),position=new THREE.Vector3(),quaternion=new THREE.Quaternion(),scale=new THREE.Vector3();m.decompose(position,quaternion,scale);const e=new THREE.Euler().setFromQuaternion(quaternion,'ZYX');return {translation:position.toArray(),rotation:[e.x,e.y,e.z].map(THREE.MathUtils.radToDeg)};}
function rememberGizmo(before){gizmoPoint=null;if(JSON.stringify(before)!==JSON.stringify(poseNow())){gizmoUndo.push(before);gizmoRedo=[];}gizmoStatus('Placement preview. Save holder position to keep it; Undo restores the previous move.');}
function clearGizmoMate(){mateLocked=false;mateData=null;mateMarkers.clear();mateLockUI();}
for(const control of [holderTranslate,holderRotate]){
 control.addEventListener('mouseDown',()=>{group.updateMatrixWorld(true);gizmoProxy.updateMatrixWorld(true);gizmoDrag={control,start:gizmoProxy.matrixWorld.clone(),holder:group.matrixWorld.clone(),pose:poseNow()};controls.enabled=false;down=null;gizmoClickUntil=Date.now()+500;});
 control.addEventListener('objectChange',()=>{if(!gizmoDrag)return;gizmoProxy.updateMatrixWorld(true);if(gizmoPivotEditing){gizmoPivot=group.worldToLocal(gizmoProxy.position.clone());gizmoPivotFrame.copy(group.quaternion).invert().multiply(gizmoProxy.quaternion);gizmoStatus('Only the pivot is moving. Click Finish pivot when ready.');}else{clearGizmoMate();setPose(poseFromPivot(gizmoProxy.matrixWorld,gizmoDrag.start,gizmoDrag.holder));gizmoStatus('Holder moving. Battery fixed.');}});
 control.addEventListener('mouseUp',()=>{if(!gizmoDrag)return;if(!gizmoPivotEditing)rememberGizmo(gizmoDrag.pose);gizmoDrag=null;gizmoClickUntil=Date.now()+300;down=null;controls.enabled=!$('holder-lock-view').checked;});
}
renderer.domElement.addEventListener('pointerdown',e=>{if(e.button!==0)return;if(gizmoPick){gizmoPointer=[e.clientX,e.clientY];return;}if(!gizmoEnabled())return;const r=renderer.domElement.getBoundingClientRect(),p={x:(e.clientX-r.left)/r.width*2-1,y:-(e.clientY-r.top)/r.height*2+1,button:0};for(const c of [holderTranslate,holderRotate])if(c.object)c.pointerHover(p);const chosen=holderTranslate.object&&holderTranslate.axis?holderTranslate:holderRotate.object&&holderRotate.axis?holderRotate:null;holderTranslate.enabled=chosen===holderTranslate;holderRotate.enabled=chosen===holderRotate;controls.enabled=!chosen&&!$('holder-lock-view').checked;},true);
renderer.domElement.addEventListener('pointerup',e=>{if(!gizmoPick||!gizmoPointer)return;const moved=Math.hypot(e.clientX-gizmoPointer[0],e.clientY-gizmoPointer[1]);gizmoPointer=null;if(moved>5)return;const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const root=gizmoPick==='destination'?targetGroup:group;root.updateMatrixWorld(true);const hit=ray.intersectObjects(root.children,true).find(h=>h.face&&h.object.isMesh);if(!hit){gizmoStatus('Click a visible surface on the '+(gizmoPick==='destination'?'battery':'holder')+'.');return;}if(gizmoPick==='pivot'){gizmoPivot=group.worldToLocal(hit.point.clone());gizmoPick=null;gizmoStatus('Pivot set. Rings rotate around this point.');}else if(gizmoPick==='source'){gizmoPoint=hit.point.clone();gizmoPick='destination';gizmoStatus('Now click the destination point on the battery.');}else if(gizmoPick==='position'){gizmoPoint=hit.point.clone();gizmoPick=null;gizmoStatus('Point selected. Enter world X/Y/Z and click Move selected point to X/Y/Z.');}else{const before=poseNow(),p=group.position.clone().add(hit.point.clone().sub(gizmoPoint));clearGizmoMate();setPose({translation:p.toArray(),rotation:before.rotation});gizmoPick=null;rememberGizmo(before);}gizmoClickUntil=Date.now()+300;down=null;},true);
function beginGizmoPick(kind){gizmoPick=kind;gizmoPivotEditing=false;$('gizmo-edit-pivot').textContent='Adjust pivot with handles';matePick=null;syncHolderGizmo();gizmoStatus(kind==='pivot'?'Click the pivot point on the holder.':'Click a source point on the holder.');}
$('lock-battery-move-holder').onclick=()=>{matePick=null;gizmoPick=null;gizmoPivotEditing=false;$('gizmo-edit-pivot').textContent='Adjust pivot with handles';$('holder-lock-view').checked=true;dragToggle.checked=false;syncHolderGizmo();gizmoStatus('Battery and view locked. Drag the holder arrows to move it, or its rings to rotate. Save holder position when ready.');};
for(const [id,mode] of [['holder-quick-move','translate'],['holder-quick-rotate','rotate']])$(id).onclick=()=>{clearGizmoMate();$('lock-battery-move-holder').click();$('holder-gizmo-mode').value=mode;syncHolderGizmo();gizmoStatus(mode==='rotate'?'Drag a colored ring to rotate only the holder. Battery and view are locked.':'Drag an arrow or plane handle to move only the holder. Battery and view are locked.');};
$('holder-lock-view').onchange=()=>{refreshCameraControls();syncHolderGizmo();};
$('holder-gizmo-enabled').onchange=()=>{dragToggle.checked=false;controls.enabled=true;syncHolderGizmo();};
for(const id of ['holder-gizmo-mode','holder-gizmo-space','holder-gizmo-size','holder-gizmo-snap','holder-gizmo-step','holder-gizmo-angle'])$(id).oninput=syncHolderGizmo;
$('gizmo-pivot').onclick=()=>beginGizmoPick('pivot');$('gizmo-point').onclick=()=>beginGizmoPick('source');
$('gizmo-reset-pivot').onclick=()=>{gizmoPivot=null;gizmoPivotFrame.identity();gizmoPivotEditing=false;$('gizmo-edit-pivot').textContent='Adjust pivot with handles';gizmoStatus('Pivot returned to the holder center.');};
$('gizmo-edit-pivot').onclick=()=>{gizmoPivotEditing=!gizmoPivotEditing;gizmoPick=null;$('holder-gizmo-enabled').checked=true;$('gizmo-edit-pivot').textContent=gizmoPivotEditing?'Finish pivot':'Adjust pivot with handles';gizmoStatus(gizmoPivotEditing?'Move or rotate the handles to set the pivot. The holder will stay still.':'Pivot saved for this editing session.');};
function exactGizmo(rotate,requestedValues=null){const values=requestedValues||[...'xyz'].map(a=>Number($('gizmo-value-'+a).value));if(!values.every(Number.isFinite))return gizmoStatus('Enter finite X/Y/Z values.');const before=poseNow(),frame=$('holder-gizmo-space').value==='local'?group.quaternion.clone().multiply(gizmoPivotFrame):new THREE.Quaternion();clearGizmoMate();if(rotate){const q=new THREE.Quaternion().setFromEuler(new THREE.Euler(...values.map(THREE.MathUtils.degToRad),'ZYX'));q.premultiply(frame).multiply(frame.clone().invert());const pivot=group.localToWorld((gizmoPivot||holderLocalCenter()).clone()),pos=group.position.clone().sub(pivot).applyQuaternion(q).add(pivot),e=new THREE.Euler().setFromQuaternion(q.multiply(group.quaternion),'ZYX');setPose({translation:pos.toArray(),rotation:[e.x,e.y,e.z].map(THREE.MathUtils.radToDeg)});}else setPose({translation:group.position.clone().add(new THREE.Vector3(...values).applyQuaternion(frame)).toArray(),rotation:before.rotation});rememberGizmo(before);}
$('gizmo-move-exact').onclick=()=>exactGizmo(false);$('gizmo-rotate-exact').onclick=()=>exactGizmo(true);
$('gizmo-point-position').onclick=()=>{if(!gizmoPoint){beginGizmoPick('position');return;}const values=[...'xyz'].map(a=>Number($('gizmo-value-'+a).value));if(!values.every(Number.isFinite))return;const before=poseNow();clearGizmoMate();setPose({translation:group.position.clone().add(new THREE.Vector3(...values).sub(gizmoPoint)).toArray(),rotation:before.rotation});gizmoPoint=null;rememberGizmo(before);};
$('holder-gizmo-undo').onclick=()=>{if(!gizmoUndo.length)return;gizmoRedo.push(poseNow());setPose(gizmoUndo.pop());gizmoStatus('Move undone.');};$('holder-gizmo-redo').onclick=()=>{if(!gizmoRedo.length)return;gizmoUndo.push(poseNow());setPose(gizmoRedo.pop());gizmoStatus('Move redone.');};
$('holder-gizmo-cancel').onclick=()=>{if(gizmoSessionPose)setPose(gizmoSessionPose);gizmoUndo=[];gizmoRedo=[];gizmoPick=null;gizmoStatus('Returned to the placement loaded or last saved.');};
$('holder-gizmo-save').onclick=run(async()=>{await act('holder_position',poseNow());gizmoSessionPose=poseNow();gizmoUndo=[];gizmoRedo=[];gizmoStatus('Holder position saved. Battery unchanged.');});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&gizmoPick){gizmoPick=null;gizmoStatus('Point selection cancelled.');}});


let batteryFacePicking=false,batteryFaceDown=null,batteryFaceClickUntil=0,batteryFaceOnly=null,batteryFaceRoot=null,batteryFaceVisibility=new Map();
function restoreBatteryFaces(){batteryFacePicking=false;batteryFaceDown=null;for(const [o,visible] of batteryFaceVisibility)o.visible=visible;batteryFaceVisibility.clear();if(batteryFaceOnly){batteryFaceOnly.removeFromParent();batteryFaceOnly.geometry.dispose();batteryFaceOnly.material.dispose();batteryFaceOnly=null;}batteryFaceRoot=null;const b=$('show-full-battery');if(b)b.disabled=true;}
function beginBatteryFaceIsolation(){if(!targetGroup)return notice('Load the battery first.');restoreBatteryFaces();matePick=null;gizmoPick=null;dragToggle.checked=false;$('holder-gizmo-enabled').checked=false;$('target-visible').checked=true;targetGroup.visible=true;batteryFacePicking=true;notice('Click the battery face to keep visible. The rest of the battery will be hidden.');}
renderer.domElement.addEventListener('pointerdown',e=>{if(batteryFacePicking&&e.button===0)batteryFaceDown=[e.clientX,e.clientY];},true);
renderer.domElement.addEventListener('pointerup',e=>{if(!batteryFacePicking||!batteryFaceDown)return;const d=batteryFaceDown;batteryFaceDown=null;if(Math.hypot(e.clientX-d[0],e.clientY-d[1])>5)return;batteryFaceClickUntil=Date.now()+400;down=null;const rect=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),camera);targetGroup.updateMatrixWorld(true);const hit=ray.intersectObjects(targetGroup.children,true).find(h=>h.face&&h.object.isMesh&&h.object.visible);if(!hit)return notice('Click a visible face on the gold battery.');try{const face=planarPatch(hit,targetGroup),positions=facePatchCache.get(face),geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.computeVertexNormals();const material=new THREE.MeshStandardMaterial({color:0xe4af47,side:THREE.DoubleSide,roughness:.65});batteryFaceOnly=new THREE.Mesh(geometry,material);batteryFaceOnly.userData.face=face.face;batteryFaceOnly.userData.isolatedBatteryFace=true;batteryFaceRoot=targetGroup;targetGroup.traverse(o=>{if(o.isMesh){batteryFaceVisibility.set(o,o.visible);o.visible=false;}});targetGroup.add(batteryFaceOnly);batteryFacePicking=false;$('show-full-battery').disabled=false;notice('Battery face isolated. Show full battery restores the rest.');}catch(error){notice(error.message,true);}},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&batteryFacePicking){batteryFacePicking=false;notice('Battery face selection cancelled.');}});

let workbenchReady=false;
function setupWorkbench(){
// One workstation toolbar; move existing controls so their handlers and saved state stay intact.
const workbar=el('div','');workbar.id='studio-workbar';workbar.setAttribute('aria-label','Model controls');
const worktools=el('div','');worktools.className='workbar-buttons';const workpop=el('div','');workpop.id='studio-workpop';workpop.hidden=true;workbar.append(worktools,workpop);$('viewer').before(workbar);
const workpanels={};for(const name of ['move','rotate','mate','view','settings','adapt']){const panel=el('section','');panel.id='workpanel-'+name;panel.hidden=true;workpanels[name]=panel;workpop.append(panel);}
const workclose=el('button','Close ×');workclose.className='secondary workpanel-close';workclose.onclick=()=>closeWorkPanel();workpop.prepend(workclose);
function closeWorkPanel(){workpop.hidden=true;for(const b of worktools.querySelectorAll('[data-workpanel]'))b.setAttribute('aria-expanded','false');}
function openWorkPanel(name){closeWorkPanel();for(const [key,p] of Object.entries(workpanels))p.hidden=key!==name;workpop.hidden=false;for(const b of worktools.querySelectorAll('[data-workpanel]'))b.setAttribute('aria-expanded',String(b.dataset.workpanel===name));}
function workButton(label,name,action){const b=el('button',label);b.className='secondary';b.dataset.workpanel=name;b.setAttribute('aria-expanded','false');b.onclick=()=>{action?.();openWorkPanel(name);};worktools.append(b);return b;}
function moveControl(panel,id,label=false){const n=$(id);if(n)panel.append(label?n.closest('label'):n);}
worktools.append($('holder-gizmo-undo'),$('holder-gizmo-redo'));
for(const prefix of ['offset','rotate'])for(const a of 'xyz'){const input=$(prefix+'-'+a),original=input.oninput;let recorded=false;input.addEventListener('focus',()=>recorded=false);input.addEventListener('blur',()=>recorded=false);input.oninput=e=>{const angles=new THREE.Euler().setFromQuaternion(group.quaternion,'ZYX'),before={translation:group.position.toArray(),rotation:[angles.x,angles.y,angles.z].map(THREE.MathUtils.radToDeg)};original(e);if(!recorded){rememberGizmo(before);recorded=true;}else gizmoRedo=[];};}
selectionMode.addEventListener('change',()=>{$('holder-gizmo-enabled').checked=false;syncHolderGizmo();closeWorkPanel();});
workButton('Move','move',()=>{$('holder-quick-move').click();});workButton('Rotate','rotate',()=>{$('holder-quick-rotate').click();});workButton('Mate','mate',()=>{$('holder-gizmo-enabled').checked=false;syncHolderGizmo();});workButton('View','view');workButton('Settings','settings');workButton('Adapt with AI','adapt');
const adaptPanel=workpanels.adapt;
const adaptText=el('label','What should change?'),adaptInput=el('input','');adaptInput.id='adapt-instruction';adaptInput.placeholder='Fit this holder; preserve its design';adaptInput.maxLength=2000;adaptInput.value=localStorage.getItem('adapt-text:'+state.id)||'';adaptInput.oninput=()=>localStorage.setItem('adapt-text:'+state.id,adaptInput.value);adaptText.append(adaptInput);
const gapLabel=el('label','Clearance · model units'),gapInput=el('input','');gapInput.id='adapt-clearance';gapInput.type='number';gapInput.min='.05';gapInput.max='2';gapInput.step='.05';gapInput.value='.3';gapLabel.append(gapInput);
const adaptStart=button('Adapt holder',()=>act('adapt',{text:adaptInput.value,clearance:Number(gapInput.value)}));adaptStart.id='adapt-start';
const adaptStatus=el('span','');adaptStatus.id='adapt-status';adaptStatus.setAttribute('role','status');adaptPanel.append(adaptText,gapLabel,adaptStart,adaptStatus);
const designStart=button('Design holder automatically',()=>act('holder_design',{text:adaptInput.value,clearance:Number(gapInput.value)}));designStart.id='design-start';
const designAnalyze=button('Analyze connection first',()=>act('holder_design',{text:adaptInput.value,clearance:Number(gapInput.value),analyze_only:true}));designAnalyze.id='design-analyze';adaptPanel.prepend(designStart,designAnalyze);
const designStatus=el('span','');designStatus.id='design-status';designStatus.setAttribute('role','status');adaptPanel.append(designStatus);
const advancedAdapt=el('details','');advancedAdapt.append(el('summary','Previous local-edit workflow'),adaptStart,adaptStatus);adaptPanel.append(advancedAdapt);adaptStart.textContent='Try primitive edits';
const demoFile=el('input','');demoFile.id='demo-file';demoFile.type='file';demoFile.accept='video/*,.mp4,.mov,.webm';demoFile.hidden=true;demoFile.onchange=run(async()=>{const f=demoFile.files[0];if(f)await saveFile(f,f.name,'working_demo');demoFile.value='';});adaptPanel.append(demoFile);adaptPanel.prepend(button('Upload working-pair video',()=>demoFile.click()));
const demoCard=el('section','');demoCard.id='demo-card';demoCard.className='card';demoCard.append(el('h3','Show how the original pair works'),el('p','Show the DeWalt battery sliding into its holder and explain the rails, stop, retention, and release. Your speech and timestamped pictures become evidence for the Bauer adaptation. Up to 3 minutes and 100 MB.'),button('Upload working-pair video',()=>demoFile.click()));const demoResult=el('div','');demoResult.id='demo-result';demoCard.append(demoResult);$('chat-form').closest('section').before(demoCard);
const adaptReport=el('section','');adaptReport.id='adapt-report';adaptReport.className='card';$('chat-form').closest('section').after(adaptReport);
const designReport=el('section','');designReport.id='holder-design-report';designReport.className='card holder-design-report';adaptReport.before(designReport);
renderAdaptation();
const workSave=$('holder-gizmo-save');workSave.textContent='Save';worktools.append(workSave,$('keep'),$('reject'));$('keep').textContent='Keep';$('reject').textContent='Reject';
const batteryBadge=el('span','Battery locked');batteryBadge.className='workbar-lock';worktools.append(batteryBadge);
for(const [name,prefix] of [['move','offset'],['rotate','rotate']]){const p=workpanels[name];p.append(el('h3',name==='move'?'Move holder':'Rotate holder'));const row=el('div','');row.className='row';for(const a of 'xyz')moveControl(row,prefix+'-'+a,true);p.append(row,el('p',name==='move'?'Drag an arrow or plane handle, or enter the holder position. Battery and camera stay fixed.':'Drag a colored ring, or enter the holder angle in degrees. Battery and camera stay fixed.'));}
moveControl(workpanels.move,'holder-gizmo-step',true);for(const [label,vector] of [['← Left',[-1,0,0]],['Right →',[1,0,0]],['↑ Up',[0,1,0]],['↓ Down',[0,-1,0]],['In',[0,0,-1]],['Out',[0,0,1]]]){const b=el('button',label);b.onclick=()=>{const step=Number($('holder-gizmo-step').value);if(!Number.isFinite(step)||step<=0)return gizmoStatus('Enter a positive move increment.');$('holder-quick-move').click();const before=poseNow(),delta=new THREE.Vector3(...vector).applyQuaternion(camera.quaternion).multiplyScalar(step);setPose({translation:group.position.clone().add(delta).toArray(),rotation:before.rotation});rememberGizmo(before);};workpanels.move.append(b);}
moveControl(workpanels.rotate,'holder-gizmo-angle',true);
const rotateSteps=el('div','');rotateSteps.id='rotate-card-controls';rotateSteps.className='row';for(const [index,axis] of ['X','Y','Z'].entries()){const pair=el('div','');pair.className='rotation-axis-buttons';pair.append(el('strong',axis+' axis'));for(const sign of [-1,1]){const b=el('button',(sign<0?'− ':'+ ')+axis);b.id='rotate-step-'+axis.toLowerCase()+(sign<0?'-minus':'-plus');b.title='Rotate '+axis+' by the angle increment';b.onclick=()=>{const amount=Number($('holder-gizmo-angle').value);if(!Number.isFinite(amount)||amount<=0||amount>360){gizmoStatus('Enter an angle increment greater than 0 and no more than 360 degrees.');return;}$('holder-quick-rotate').click();const values=[0,0,0];values[index]=sign*amount;exactGizmo(true,values);gizmoStatus('Holder rotated '+(sign*amount)+'° around '+axis+'. Battery fixed. Undo is available.');};pair.append(b);}rotateSteps.append(pair);}workpanels.rotate.append(rotateSteps,el('p','Each − / + button rotates by the angle increment around the current pivot. Axes follow World / Holder in Settings.'));
const rotateExtra=el('div','');rotateExtra.className='row';for(const id of ['gizmo-pivot','gizmo-edit-pivot','gizmo-reset-pivot'])moveControl(rotateExtra,id);workpanels.rotate.append(rotateExtra);
workpanels.mate.append(matePanel);const mateMore=matePanel.querySelector('details'),mateInline=el('div','');mateInline.className='row';for(const child of [...mateMore.children])if(child.tagName!=='SUMMARY')mateInline.append(child);mateMore.replaceWith(mateInline);
const viewp=workpanels.view;viewp.append(el('h3','View'));const isolateButton=el('button','Isolate battery face');isolateButton.id='isolate-battery-face';isolateButton.onclick=beginBatteryFaceIsolation;const restoreButton=el('button','Show full battery');restoreButton.id='show-full-battery';restoreButton.disabled=true;restoreButton.onclick=()=>{restoreBatteryFaces();$('target-visible').checked=true;if(targetGroup)targetGroup.visible=true;notice('Full battery restored.');};viewp.append(isolateButton,restoreButton);const orbit=el('button','Orbit view');orbit.id='work-orbit';orbit.onclick=()=>{$('holder-lock-view').checked=false;$('holder-gizmo-enabled').checked=false;dragToggle.checked=false;controls.enabled=true;closeWorkPanel();gizmoStatus('Orbit view mode. Click Move or Rotate in the toolbar to return to moving the holder.');};viewp.append(orbit);
for(const id of ['view-angle','target-visible','hanger-visible'])moveControl(viewp,id,true);for(const id of ['fit','compare','show-current','show-preview'])moveControl(viewp,id);
const transparency=el('label','Battery transparency'),opacityInput=el('input','');opacityInput.id='work-battery-opacity';opacityInput.type='range';opacityInput.min='10';opacityInput.max='100';opacityInput.value='42';opacityInput.oninput=()=>targetGroup?.traverse(o=>{if(o.material){o.material.opacity=Number(opacityInput.value)/100;o.material.transparent=o.material.opacity<1;}});transparency.append(opacityInput);viewp.append(transparency);
const settingsp=workpanels.settings;settingsp.append(el('h3','Settings'));for(const id of ['holder-gizmo-space','holder-gizmo-size','holder-gizmo-enabled','holder-gizmo-snap','selection-mode'])moveControl(settingsp,id,true);
const exactDetails=gizmoPanel.querySelector('details');exactDetails.querySelector('summary').textContent='Relative moves & point alignment';settingsp.append(exactDetails);
const fitDetails=el('details','');fitDetails.append(el('summary','Fit & clearance'));for(const id of ['check-fit','accessory-gap','cut-fit','fit-result'])moveControl(fitDetails,id,id==='accessory-gap');settingsp.append(fitDetails);
const roundDetails=el('details','');roundDetails.append(el('summary','Roundover'));roundDetails.append($('preview-fillet').closest('section'));settingsp.append(roundDetails);
const importDetails=el('details','');importDetails.append(el('summary','Import & starting designs'),$('accessory-controls'));settingsp.append(importDetails);
const recovery=el('div','');recovery.className='row';for(const id of ['holder-gizmo-cancel'])moveControl(recovery,id);settingsp.append(recovery);
workbar.append($('holder-gizmo-status'));$('holder-gizmo-status').className='workbar-status';
const legacyRows=[$('save-position'),$('save-holder-below'),gizmoPanel,gizmoQuickbar,connectBar];for(const n of legacyRows)n.classList.add('workbench-legacy');
const viewHeading=document.querySelector('.view-heading');for(const n of [...viewHeading.children])if(n.id!=='model-title')n.classList.add('workbench-legacy');
const workTitle=$('model-title');workTitle.classList.add('workbench-title');
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeWorkPanel();});
openWorkPanel('move');
new ResizeObserver(()=>{workbar.style.setProperty('--toolbar-height',worktools.getBoundingClientRect().height+'px');}).observe(worktools);
}

// Read-only viewport measurement. Selection and graphics are private to this command.
{
 let panel=null,items=[],mode,units,results,priorMode,revision;
 const graphics=new THREE.Group();scene.add(graphics);
 const snapCue=el('span','');snapCue.id='measure-snap-cue';snapCue.hidden=true;snapCue.style.cssText='position:fixed;pointer-events:none;z-index:10000;background:white;color:#007d83;border:1px solid #007d83;border-radius:4px;padding:3px 6px;font-size:12px';document.body.append(snapCue);
 let outlineKey='',outlineSegments=[];
 function measureOutlines(){
  const meshes=[];group.traverse(o=>{if(o.userData.selectable&&visible(o))meshes.push(o);});
  const key=viewKey+camera.position.toArray().join(',')+camera.quaternion.toArray().join(',')+meshes.map(o=>o.uuid).join(',');if(key===outlineKey)return outlineSegments;outlineKey=key;outlineSegments=[];
  const viewDirection=camera.getWorldDirection(new THREE.Vector3()).negate();
  for(const mesh of meshes){mesh.updateMatrixWorld(true);const attr=mesh.geometry.attributes.position,idx=mesh.geometry.index,vertices=Array.from({length:attr.count},(_,i)=>new THREE.Vector3().fromBufferAttribute(attr,i).applyMatrix4(mesh.matrixWorld)),edges=new Map();const keyOf=p=>p.toArray().map(v=>v.toFixed(5)).join(',');
   for(let i=0;i<(idx?idx.count:attr.count);i+=3){const v=[0,1,2].map(j=>vertices[idx?idx.getX(i+j):i+j]);const normal=v[1].clone().sub(v[0]).cross(v[2].clone().sub(v[0]));const facing=normal.dot(camera.isOrthographicCamera?viewDirection:camera.position.clone().sub(v[0]));const sign=Math.sign(facing);
    for(let j=0;j<3;j++){const a=v[j],b=v[(j+1)%3],key=[keyOf(a),keyOf(b)].sort().join('|'),entry=edges.get(key);if(entry){entry.count++;if(entry.sign!==sign)entry.silhouette=true;}else edges.set(key,{a,b,count:1,sign,silhouette:false});}
   }
   for(const edge of edges.values())if(edge.count===1||edge.silhouette)outlineSegments.push([edge.a,edge.b]);
  }return outlineSegments;
 }
 function snapPoint(e,r,ray){
  const bodies=new Set();group.traverse(o=>{if(o.userData.selectable&&visible(o))bodies.add(o.userData.body);});
  let best=null;
  const candidate=(point,type,priority=1,overlay=false)=>{const q=point.clone().project(camera);if(q.z< -1||q.z>1)return;const x=r.left+(q.x+1)*r.width/2,y=r.top+(1-q.y)*r.height/2,d=Math.hypot(x-e.clientX,y-e.clientY);if(d>16)return;
   const check=new THREE.Raycaster();check.setFromCamera(new THREE.Vector2(q.x,q.y),camera);const hit=check.intersectObjects(group.children,true).find(h=>h.object.userData.selectable&&visible(h.object));if(!overlay&&hit&&hit.distance+.15<point.distanceTo(check.ray.origin))return;
   if(!best||priority<best.priority||priority===best.priority&&d<best.d)best={point,type,priority,d,x,y};};
  for(const edge of cadEdges){if(!bodies.has(edge.body))continue;const pts=edge.points.map(p=>new THREE.Vector3(...p).applyMatrix4(group.matrixWorld));if(!pts.length)continue;candidate(pts[0],'Endpoint',0);candidate(pts.at(-1),'Endpoint',0);
   if(edge.circle)candidate(new THREE.Vector3(...edge.circle.center).applyMatrix4(group.matrixWorld),'Center',0);
   if(edge.curve_type?.includes('Line'))candidate(pts[0].clone().add(pts.at(-1)).multiplyScalar(.5),'Midpoint',0);
   for(let i=1;i<pts.length;i++){const point=new THREE.Vector3();ray.ray.distanceSqToSegment(pts[i-1],pts[i],new THREE.Vector3(),point);
    if(edge.circle){const center=new THREE.Vector3(...edge.circle.center).applyMatrix4(group.matrixWorld),normal=new THREE.Vector3(...edge.circle.normal).transformDirection(group.matrixWorld),v=point.clone().sub(center);v.addScaledVector(normal,-v.dot(normal));if(v.length()>1e-9)point.copy(center).add(v.normalize().multiplyScalar(edge.circle.radius));}
    candidate(point,'On edge');
   }
  }
  // Visible sketch geometry is separate from the solid's CAD edges.
  scene.traverse(o=>{if(!o.userData.measureSketch||!visible(o))return;o.updateMatrixWorld(true);const attr=o.geometry?.attributes.position;if(!attr)return;const points=Array.from({length:attr.count},(_,i)=>new THREE.Vector3().fromBufferAttribute(attr,i).applyMatrix4(o.matrixWorld));
   for(const p of points)candidate(p,o.isPoints?'Center':'Sketch point',0,true);
   if(o.isLine)for(let i=1;i<points.length;i++){candidate(points[i-1].clone().add(points[i]).multiplyScalar(.5),'Midpoint',0,true);const point=new THREE.Vector3();ray.ray.distanceSqToSegment(points[i-1],points[i],new THREE.Vector3(),point);candidate(point,'On sketch line',1,true);}
  });
  for(const [a,b] of measureOutlines()){const point=new THREE.Vector3();ray.ray.distanceSqToSegment(a,b,new THREE.Vector3(),point);candidate(point,'On outline',2);}
  return best;
 }
 renderer.domElement.addEventListener('pointermove',e=>{snapCue.hidden=true;if(!panel||mode.value!=='points'||e.buttons)return;const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera);const snap=snapPoint(e,r,ray);if(snap){snapCue.textContent='⊕ '+snap.type;snapCue.style.left=(snap.x+12)+'px';snapCue.style.top=(snap.y+12)+'px';snapCue.hidden=false;}});
 renderer.domElement.addEventListener('pointerleave',()=>snapCue.hidden=true);

 const visible=o=>{for(let n=o;n;n=n.parent)if(!n.visible)return false;return true;};
 function wipe(){for(const o of [...graphics.children]){o.geometry?.dispose();o.material?.dispose();graphics.remove(o);}}
 function clear(){items=[];snapCue.hidden=true;wipe();draw();}
 function close(){if(!panel)return;panel.remove();panel=null;document.body.classList.remove('cad-measuring');items=[];snapCue.hidden=true;wipe();selectionMode.value=priorMode;selectionMode.dispatchEvent(new Event('change'));}
 function draw(){if(!panel)return;results.replaceChildren();const scale=units.value==='in'?25.4:1,unit=units.value;
  const row=(label,value,power=1)=>{const p=el('p','');p.append(el('strong',label+': '),document.createTextNode((value/scale**power).toFixed(3)+' '+unit+(power===2?'²':'')));results.append(p);};
  if(!items.length){results.append(el('p','Click an item on the model to measure.'));return;}
  items.forEach((item,i)=>{results.append(el('h4','Selection '+(i+1)+' · '+item.type));if(item.edge){const e=item.edge;if(e.circle){row('Radius',e.circle.radius);row('Diameter',e.circle.radius*2);}let length=0;for(let j=1;j<e.points.length;j++)length+=new THREE.Vector3(...e.points[j]).distanceTo(new THREE.Vector3(...e.points[j-1]));row('Edge length (sampled)',length);}if(item.descriptor?.area!=null)row('Face area',item.descriptor.area,2);});
  if(items.length===2){const [a,b]=items,d=b.point.clone().sub(a.point);row(items.some(i=>i.edge)?'Reference-point distance':'Picked-point distance',d.length());row('Δ X',Math.abs(d.x));row('Δ Y',Math.abs(d.y));row('Δ Z',Math.abs(d.z));if(a.normal&&b.normal){const n=new THREE.Vector3(...a.normal).normalize(),m=new THREE.Vector3(...b.normal).normalize(),dot=Math.min(1,Math.abs(n.dot(m)));results.append(el('p','Angle between planes: '+(Math.acos(dot)*180/Math.PI).toFixed(3)+'°'));if(dot>1-1e-7)row('Parallel plane spacing',Math.abs(d.dot(n)));}if(a.edge?.circle&&b.edge?.circle)row('Circle center distance',new THREE.Vector3(...a.edge.circle.center).distanceTo(new THREE.Vector3(...b.edge.circle.center)));}
 }
 function paint(){wipe();items.forEach((item,i)=>{const color=i?0xf2a900:0x168bd1;if(item.edge){const g=new THREE.BufferGeometry().setFromPoints(item.edge.points.map(p=>new THREE.Vector3(...p)));graphics.add(new THREE.Line(g,new THREE.LineBasicMaterial({color,depthTest:false})));}if(item.mesh){const m=new THREE.Mesh(item.mesh.geometry.clone(),new THREE.MeshBasicMaterial({color,transparent:true,opacity:.35,depthTest:false,depthWrite:false,side:THREE.DoubleSide}));m.applyMatrix4(item.mesh.matrixWorld);graphics.add(m);}const g=new THREE.BufferGeometry().setFromPoints([item.point]);graphics.add(new THREE.Points(g,new THREE.PointsMaterial({color,size:10,sizeAttenuation:false,depthTest:false})));});if(items.length===2)graphics.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(items.map(i=>i.point)),new THREE.LineBasicMaterial({color:0xe59b00,depthTest:false})));graphics.traverse(o=>o.renderOrder=100);draw();}
 document.addEventListener('studio-measure-open',e=>{close();priorMode=selectionMode.value;revision=viewKey;panel=el('section','');panel.id='cad-measure-panel';document.body.classList.add('cad-measuring');panel.style.padding='16px';const instructions=el('p','Choose Points, Edges, or Faces. Points snap to endpoints, midpoints, circle centers, and edges. Click up to two items; the next click starts a new measurement. Orbit and zoom remain available.');panel.append(instructions);mode=el('select','');mode.setAttribute('aria-label','Measure selection');for(const [v,t] of [['points','Points'],['edges','Edges'],['faces','Faces']])mode.add(new Option(t,v));units=el('select','');units.setAttribute('aria-label','Measurement units');for(const u of ['mm','in'])units.add(new Option(u,u));panel.append(mode,units);results=el('div','');results.setAttribute('aria-live','polite');panel.append(results,el('p','Surface points follow the displayed mesh. Edges use circle centers or sampled midpoints for distances. Circle dimensions and face areas come from CAD geometry.'),button('Clear measurement',clear),button('Close Measure',()=>document.dispatchEvent(new Event('studio-manual-close'))));e.detail.dock.append(panel);mode.onchange=()=>{selectionMode.value=mode.value==='edges'?'edges':'faces';selectionMode.dispatchEvent(new Event('change'));clear();};units.onchange=draw;mode.onchange();});
 for(const name of ['studio-command-cancel','cad-command','studio-open-construct'])document.addEventListener(name,close);
 document.addEventListener('keydown',e=>{if(panel&&e.key==='Escape')document.dispatchEvent(new Event('studio-manual-close'));});
 renderer.domElement.addEventListener('pointerup',e=>{if(!panel||e.button!==0)return;e.stopImmediatePropagation();if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;if(revision!==viewKey){revision=viewKey;clear();}const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera);const hit=ray.intersectObjects(group.children,true).find(h=>h.object.userData.selectable&&visible(h.object));let item;
  if(mode.value==='edges'){const edge=edgeAt(e,r);if(!edge)return;item={type:'Edge',edge,point:new THREE.Vector3(...(edge.circle?.center||edge.points[Math.floor(edge.points.length/2)]))};}
  else if(mode.value==='points'){const snap=snapPoint(e,r,ray);if(snap)item={type:snap.type,point:snap.point};else if(hit)item={type:'Surface point',point:hit.point.clone()};}
  else if(hit)item={type:'Face',point:hit.point.clone(),normal:hit.object.userData.normal,descriptor:hit.object.userData.descriptor,mesh:hit.object};
  if(!item)return;if(items.length===2)items=[];items.push(item);paint();
 },true);
 setInterval(()=>{if(panel&&revision!==viewKey){revision=viewKey;clear();}},500);
}

const manualCAD=installManualCAD({$,el,button,uid,act,renderer,scene,host:$('viewer'),getCamera:()=>camera,getControls:()=>controls,beginSketchView:()=>{const saved={ortho:!!camera.isOrthographicCamera,position:camera.position.clone(),up:camera.up.clone(),target:controls.target.clone(),zoom:camera.zoom};cubeProjection(false,true);return ()=>{cubeProjection(false,false,saved.ortho);const damping=controls.enableDamping;controls.enableDamping=false;controls.update();camera.position.copy(saved.position);camera.up.copy(saved.up);camera.zoom=saved.zoom;camera.updateProjectionMatrix();controls.target.copy(saved.target);controls.update();controls.enableDamping=damping;};},pickVertex:(e,r)=>{const c=cornerAt(e,r);if(!c)return null;return {...c,bodies:[...new Set(cadEdges.filter(edge=>edge.points.some(p=>Math.hypot(...p.map((v,i)=>v-c.point[i]))<1e-6)).map(edge=>edge.body).filter(Boolean))]};},previewCommand:operations=>post({action:"tool_command_preview",project:state.id,revision:state.current,operations}),showHistory:async(view,label)=>{historyView={revision:state.current};await show('current',view);$('revision-status').textContent='Editing '+label+' · geometry before this feature';},restoreHistory:async()=>{if(!historyView)return;historyView=null;viewKey='';await show(state.proposal?'preview':'current');},refresh:()=>load(),notice,getState:()=>state,getSelectedFace:()=>shown==='current'?modelSelection:null,getFace:()=>{if(!modelSelection?.normal)throw Error('Select a planar face on a manual CAD body first.');const q=new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,0,1),new THREE.Vector3(...modelSelection.normal));const e=new THREE.Euler().setFromQuaternion(q,'ZYX');return {...modelSelection,rotation:[e.x,e.y,e.z].map(x=>x*180/Math.PI)};},hideFaceHighlights:()=>clearFaceHighlight(),setFaces:(faces,color=0xffbb32)=>{selectedFaces.clear();for(const face of faces)selectedFaces.set('face:'+face.id,{face:face.id,body:face.body,normal:face.normal,descriptor:face.descriptor});modelSelection=[...selectedFaces.values()].at(-1)||null;highlight(true,color);},setEdges:edges=>{selectedEdges.clear();for(const edge of edges)selectedEdges.set(edge.id,edge);drawEdgeHighlights();},getEdges:()=>[...selectedEdges.values()],getSelectionMode:()=>selectionMode.value,setSelectionMode:value=>{if(['faces','edges','faces_edges'].includes(value)){selectionMode.value=value;selectionMode.dispatchEvent(new Event('change'));}},selectEdgesAndFaces:()=>{setCADNavigation('select');selectionMode.value='faces_edges';selectionMode.dispatchEvent(new Event('change'));},selectFaces:()=>{setCADNavigation('select');selectionMode.value='faces';selectionMode.dispatchEvent(new Event('change'));},selectEdges:()=>{setCADNavigation('select');selectionMode.value='edges';selectionMode.dispatchEvent(new Event('change'));},setBodyVisible:(id,visible)=>{group.traverse(o=>{if(o.userData.body===id)o.visible=visible;});}});
const manualOpen=button('Manual CAD',()=>manualCAD.open());$('title').after(manualOpen);manualOpen.hidden=!params.get('project');
const manualNew=button('Create manual CAD project',async()=>{const name=$('new-name').value.trim();if(!name){$('new-name').reportValidity();return;}const d=await post({action:'tool_create',name,request_id:uid()});localStorage.setItem('studio-length-unit:'+d.id,newDesignUnits.select.value);location.assign('/tool?project='+d.id+'&editor=manual');});manualNew.type='button';manualNew.hidden=true;$('new-tool').append(manualNew);
try{if(params.get('project')){$('start').hidden=true;
 try{await load(true);}catch(firstError){
  if(!state||!cadShell)throw firstError;
  $('empty').hidden=false;
  $('empty').textContent='Retrying the saved model preview...';
  await new Promise(resolve=>setTimeout(resolve,600));
  try{await show(state.proposal?'preview':'current');applyWorkspaceSettings();
   const face=cubeDirections[$('view-angle').value];if(state.view_cube_basis&&face)cubeSnap(face);
  }catch(error){$('empty').textContent='Could not display the saved model: '+error.message;throw error;}
 }
 await pending();setInterval(()=>{if(!busy&&(!document.querySelector('input:focus,textarea:focus,select:focus')||document.activeElement?.id==='chat-text'))load().catch(e=>notice(e.message,true));},4000);}else{const tools=await read('/api/tools');const accessory=['accessory','library'].includes(params.get('mode'));$('start').hidden=accessory;$('accessory').hidden=!accessory;if(accessory){$('title').textContent='Saved tools';$('subtitle').textContent='Your reusable models for accessory design.';}const target=$(accessory?'completed-list':'tool-list');for(const t of tools.filter(t=>params.get('mode')==='library'||!accessory||t.library_entry||t.status==='completed'||t.kind==='accessory')){const row=el('div','');const entry=t.library_entry;const a=el('a',entry?.name||t.name);a.href='/tool?project='+t.id;row.append(a);if(accessory&&t.kind==='accessory'){row.append(el('p','Accessory for '+(t.target_tool?.name||'saved tool')));}else if(accessory&&(!entry||!entry.revision)&&t.status!=='completed'){row.append(el('p','Design project'));}else if(accessory){row.append(el('p',entry?.scale_confirmed?'Scale confirmed · physical fit untested':'Saved reference · scale still needs confirmation'));const file=el('a','Download saved STEP');file.href='/api/tool_export?project='+t.id+'&revision='+(entry?.revision||t.revision)+'&file=model.step';file.download=(entry?.name||t.name)+'.step';row.append(file);row.append(button('Create accessory from scratch',async()=>{const d=await post({action:'tool_create_accessory',tool:t.id,mode:'scratch',request_id:uid()});location.assign('/tool?project='+d.id);}));row.append(button('Import accessory to adapt',async()=>{const d=await post({action:'tool_create_accessory',tool:t.id,request_id:uid()});location.assign('/tool?project='+d.id);}));}target.append(row);}if(!target.children.length)target.append(el('p',accessory?'No saved tools yet. Open a tool and save a version from Review & Finish.':'Your saved tools will appear here.'));if(!accessory){$('title').textContent='Design workspace';$('subtitle').textContent='Create a design or continue a saved project.';}notice(accessory?'Choose a saved tool below.':'Create a design to open the CAD workspace.');}}catch(e){notice(e.message,true);}

await installProductLibrary();

if(params.get('project'))construction=installConstruction({host:$('viewer'),scene,renderer,getCamera:()=>camera,getControls:()=>controls,getMeshes:()=>[group],pickEdge:(e,r)=>edgeAt(e,r),pickVertex:(e,r)=>cornerAt(e,r),getBounds:()=>box,getRevision:()=>state?.current,getKey:()=>state&&!state.proposal?'project:'+state.id:null,getSelection:()=>modelSelection,getSelectionMode:()=>selectionMode.value,setSelectionMode:value=>{selectionMode.value=value;selectionMode.dispatchEvent(new Event('change'));},selectEdges:()=>{setCADNavigation('select');selectionMode.value='edges';selectionMode.dispatchEvent(new Event('change'));},paint:()=>renderer.render(scene,camera),usePlane:f=>{const matrix=new THREE.Matrix4().makeBasis(new THREE.Vector3(...f.x),new THREE.Vector3(...f.y),new THREE.Vector3(...f.normal));const angles=new THREE.Euler().setFromRotationMatrix(matrix,'ZYX');manualCAD.usePlane({origin:f.origin,rotation:[angles.x,angles.y,angles.z].map(THREE.MathUtils.radToDeg)});}});

document.addEventListener('studio-combine-preview',clearFaceHighlight);
const combinePreview=installCombinePreview({scene,getModel:()=>group});
const patternPreview=installPatternPreview({scene,getModel:()=>group});
angularGizmo=installAngularGizmo({host:$('viewer'),scene,getCamera:()=>camera,getControls:()=>controls,renderer});
faceExtrude=installFaceExtrude({host:$('viewer'),scene,getCamera:()=>camera,getControls:()=>controls,renderer,getBounds:()=>box});
for(const index of [1,2])edgeDistanceGizmos.push(installFaceExtrude({host:$('viewer'),scene,getCamera:()=>camera,getControls:()=>controls,renderer,getBounds:()=>box,startEvents:['studio-edge-distance-'+index],closeEvents:['studio-edge-handles-close','face-extrude-close','studio-manual-close']}));
for(const axis of ['X','Y','Z'])edgeDistanceGizmos.push(installFaceExtrude({host:$('viewer'),scene,getCamera:()=>camera,getControls:()=>controls,renderer,getBounds:()=>box,startEvents:['studio-move-distance-'+axis],closeEvents:['studio-move-handles-close','face-extrude-close','studio-manual-close']}));

let fastWorkPoll=false;setInterval(async()=>{if(fastWorkPoll||state?.work?.status!=='running')return;fastWorkPoll=true;try{await load();}catch{}finally{fastWorkPoll=false;}},350);

function insertHistory(){
 return state.revisions.find(r=>r.id===state.current)?.manual?.operations||[];
}
function holderFeatures(ops){
 const candidates=ops.filter(op=>!op.suppressed&&op.type==='extrude'&&op.profile==='rectangle'&&
  (op.name==='Open-top block holder'||op.case_blank===true));
 if(candidates.length!==1)throw Error('Choose a design with one Studio rectangular holder or case blank.');
 const blank=candidates[0],pocket=ops.find(op=>!op.suppressed&&op.target===blank.id&&op.name==='Holder pocket');
 return {blank,pocket};
}
function wallLimit(){
 const value=$('insert-wall').valueAsNumber;
 if(!(value>0))throw Error('Enter a positive minimum wall thickness.');
 return value;
}
function updateLayoutWarning(){
 const ops=state.proposal?.revision?.manual?.operations;
 let result='';
 if(ops?.some(o=>o.case_blank||o.name==='Open-top block holder')){
  try{const report=inspectLayout(ops,wallLimit());if(!report.startsWith('Layout check passed'))result=report;}
  catch(error){result=error.message;}
 }
 let banner=$('insert-layout-warning');
 if(!banner&&!result)return;
 if(!banner){banner=el('div','');banner.id='insert-layout-warning';banner.setAttribute('role','status');
  Object.assign(banner.style,{position:'absolute',top:'52px',left:'12px',maxWidth:'60%',padding:'6px 10px',background:'#fff3cf',color:'#513b16',zIndex:'4',pointerEvents:'none'});
  $('viewer').append(banner);
 }
 banner.hidden=!result;banner.textContent=result;
}
function footprintGap(a,b){
 if(a.radius&&b.radius)return Math.hypot(a.x-b.x,a.y-b.y)-a.radius-b.radius;
 if(a.radius||b.radius){
  const c=a.radius?a:b,r=a.radius?b:a;
  return Math.hypot(Math.max(r.x-c.x,0,c.x-r.right),Math.max(r.y-c.y,0,c.y-r.back))-c.radius;
 }
 return Math.hypot(Math.max(a.x-b.right,b.x-a.right,0),Math.max(a.y-b.back,b.y-a.back,0));
}
function inspectLayout(ops,minimum){
 const {blank}=holderFeatures(ops),[x,y,z]=blank.origin||[0,0,0];
 const findings=[],cuts=[];
 for(const op of ops.filter(o=>!o.suppressed&&o.target===blank.id)){
  if(op.insert_notch)continue;
  if(op.mode!=='cut'||op.type!=='extrude'||!['rectangle','circle'].includes(op.profile)||
     op.rotation?.some(Boolean)||(op.plane&&op.plane!=='XY')||op.reverse||op.extent==='to_face'||Object.keys(op.expressions||{}).length){
   findings.push(op.name+': geometry needs individual review.');continue;
  }
  const [cx,cy,cz]=op.origin||[0,0,0],radius=op.profile==='circle'?op.width/2:0;
  const left=cx-radius,front=cy-radius,right=radius?cx+radius:cx+op.width,back=radius?cy+radius:cy+op.height;
  const low=Math.min(cz,cz+op.length),high=Math.max(cz,cz+op.length);
  const shellGap=Math.min(left-x,front-y,x+blank.width-right,y+blank.height-back);
  const check=(gap,label)=>{if(gap<minimum-1e-6)findings.push(label+' ('+gap.toFixed(2)+' mm remaining).');};
  check(shellGap,op.name+' to outer wall');check(low-z,op.name+' to floor');
  const shape={x:cx,y:cy,right,back,radius,low,high,name:op.name};
  for(const previous of cuts){
   const dz=Math.max(0,previous.low-high,low-previous.high);
   check(Math.hypot(Math.max(0,footprintGap(previous,shape)),dz),previous.name+' to '+op.name);
  }
  cuts.push(shape);
 }
 return findings.length?findings.join(' '):'Layout check passed for '+cuts.length+' pocket or hole cuts at '+minimum+' mm minimum. Intentional thumb openings are excluded.';
}
async function holderChange(kind,delta){
 if(state.proposal)throw Error('Keep or reject the current preview first.');
 const ops=structuredClone(insertHistory()),{blank,pocket}=holderFeatures(ops);
 if(!pocket)throw Error('This holder needs a Holder pocket first.');
 const [x,y,z]=blank.origin,top=z+blank.length;
 if(kind==='notch'){
  if(ops.some(o=>o.insert_notch&&o.target===blank.id&&!o.suppressed))throw Error('This holder already has a front thumb notch.');
  const lip=top-pocket.origin[2],radius=Math.min(8,lip*.8,pocket.width/4);
  ops.push({id:uid(),target:blank.id,component_id:blank.component_id,type:'extrude',mode:'cut',profile:'circle',name:'Front thumb notch',insert_notch:true,width:2*radius,length:pocket.origin[1]-y+1,rotation:[-90,0,0],origin:[pocket.origin[0]+pocket.width/2,y-.5,top]});
 }else{
  if(!Number.isFinite(delta)||!delta)throw Error('Enter a positive clearance change.');
  const change=kind==='tight'?-delta:delta;
  if(delta<0)throw Error('Enter a positive clearance change.');
  const view=await read('/api/tool_view?project='+state.id);
  const block=view.bodies.find(b=>b.name.startsWith('Block ')&&b.id!==blank.id);
  if(!block)throw Error('A reference block is needed to check the clearance.');
  pocket.width+=2*change;pocket.height+=2*change;pocket.origin[0]-=change;pocket.origin[1]-=change;
  const [px,py]=pocket.origin,[bx,by,,bx2,by2]=block.bounds;
  if(Math.min(bx-px,by-py,px+pocket.width-bx2,py+pocket.height-by2)<-1e-6)throw Error('That adjustment would make the pocket smaller than the block.');
  if(Math.min(px-x,py-y,x+blank.width-px-pocket.width,y+blank.height-py-pocket.height)<wallLimit())throw Error('That adjustment would leave less than the minimum wall.');
  const notch=ops.find(o=>o.insert_notch&&o.target===blank.id);
  if(notch)notch.length=pocket.origin[1]-y+1;
 }
 const report=inspectLayout(ops,wallLimit());
 await act('manual',{operations:ops});return 'Preview requested. '+report;
}
async function insertCatalog(){
 const model=state.current?await read('/api/tool_view?project='+state.id):{bodies:[]};
 const bodies=model.bodies||[];$('insert-body').replaceChildren(...bodies.map(b=>new Option(b.name,b.id)));
 const holder=bodies.find(b=>b.name==='Open-top block holder');if(holder)$('insert-body').value=holder.id;
 const entries=(await read('/api/tools')).flatMap(project=>project.case_templates||[]);
 $('insert-template').replaceChildren(...entries.map(item=>new Option(item.name,JSON.stringify(item))));
}
async function useInsertTemplate(){
 if(state.current||state.proposal)throw Error('Open a new empty design to use a case template.');
 if(!$('insert-template').value)throw Error('Save a case template first.');
 const t=JSON.parse($('insert-template').value),sourceProject=await read('/api/tool?project='+t.project);
 const rev=sourceProject.revisions.find(r=>r.id===t.revision),ops=rev?.manual?.operations||[];
 const blank=ops.find(o=>o.id===t.body&&o.type==='extrude'&&(o.name==='Open-top block holder'||o.case_blank));
 const customOuter=ops.some(o=>!o.suppressed&&o.target===t.body&&o.name!=='Holder pocket'&&!o.insert_notch);
 if(blank&&!customOuter){
  await act('manual',{operations:[{...blank,id:uid(),case_blank:true,name:t.name,component_id:state.active_component}]});
 }else{
  const url='/api/tool_export?'+new URLSearchParams({project:t.project,revision:t.revision,body:t.body,file:'model.step'});
  const response=await fetch(url);if(!response.ok)throw Error('Could not read the saved template body.');
  await saveFile(await response.blob(),t.name+'.step');
  await act('import',{source:$('source-select').value});
 }
 return 'Template preview requested. Click Keep change to start this layout.';
}
async function insertAction(fn){
 try{$('insert-status').textContent=await fn();}catch(error){$('insert-status').textContent=error.message;throw error;}
}
$('insert-tools').ontoggle=()=>{if($('insert-tools').open)insertCatalog().catch(e=>$('insert-status').textContent=e.message);};
for(const [id,fn] of Object.entries({
 tight:()=>holderChange('tight',$('insert-delta').valueAsNumber),
 loose:()=>holderChange('loose',$('insert-delta').valueAsNumber),
 notch:()=>holderChange('notch'),check:()=>inspectLayout(state.proposal?.revision?.manual?.operations||insertHistory(),wallLimit()),
 save:async()=>{await act('save_case_template',{body:$('insert-body').value,name:$('insert-name').value.trim()});await insertCatalog();return 'Case template saved from this revision.';},use:useInsertTemplate
}))bind('insert-'+id,()=>insertAction(fn));

function startLoadingStudy(view) {
 const study=view.loadingStudy, assembly=group;
 const names={left:'plate-side insert half',right:'router-side insert half',small:'4-inch sub-base',large:'5¾-inch template plate',guide:'straight edge guide',router:'router with fixed base, collet and screws','7-16':'7/16-inch spindle wrench','11-16':'11/16-inch collet wrench',tray:'lift-out bit and accessory tray',shelf:'removable shroud shelf',hood:'dust hood and thumb screw',bigbits:'four wide-spaced cutters',smallbits:'seven small cutters',pack:'XC5.0 battery',...study.labels};
 const objects=new Map();
 assembly.traverse(o=>{
  const id=o.userData.body;
  if(!id)return;
  if(!objects.has(id))objects.set(id,[]);
  objects.get(id).push(o);
  if(o.isMesh&&study.colors[id])o.material.color.set(study.colors[id]);
 });
 const panel=document.createElement('aside');
 panel.className='motion-dropdown';
 panel.popover='auto';
 document.body.append(panel);
 let unmount;
 if(cadShell?.mountMotion){
  unmount=cadShell.mountMotion(panel);
 }else{
  const trigger=document.createElement('button');
  trigger.className='motion-trigger';
  trigger.textContent='Playback \u25be';
  trigger.popoverTargetElement=panel;
  $('viewer').append(trigger);
  unmount=()=>trigger.remove();
 }
 panel.setAttribute('aria-label','Reference model loading study');
 const title=document.createElement('strong'), bar=document.createElement('div');
 bar.className='motion-options';
 const slider=document.createElement('input');
 slider.type='range';slider.min=0;slider.max=study.steps.length;slider.step=.01;
 slider.setAttribute('aria-label','Assembly playback position');
 const btn=(name,fn)=>{const b=document.createElement('button');b.textContent=name;
  b.onclick=()=>{
   fn();
   if(!['Previous','Next','Resume','Pause'].includes(name))panel.hidePopover();
  };
  bar.append(b);return b};
 let position=0,playing=false,last=0;
 const length=study.steps.length;
 const durations=study.steps.map(([name])=>name.endsWith('bits')?3000:1500);
 const startTimes=[0];
 for(const duration of durations)startTimes.push(startTimes.at(-1)+duration);
 function playFrom(step){
  position=step;
  const index=Math.min(Math.floor(step),length-1);
  last=performance.now()-startTimes[index]-(step-index)*durations[index];
  playing=true;toggle.textContent='Pause';render();
 }
 const all=btn('▶ Play all '+length+' motions',()=>playFrom(0));
 all.style.cssText='background:#195e51;color:white;font-weight:650;border:0;border-radius:5px;padding:7px 12px;cursor:pointer';
 const toggle=btn('Resume',()=>{if(playing){seek(position);}else{playFrom(position>=length?0:position);}});
 function seek(value){position=Math.max(0,Math.min(study.steps.length,value));playing=false;toggle.textContent='Resume';render();}
 btn('Previous',()=>seek(Math.ceil(position)-1));btn('Next',()=>seek(Math.floor(position)+1));
 if(study.turnover)btn('Packed for transport',()=>seek(study.steps.findIndex(([k])=>k==='invert')));
 else {btn('Accessory kit',()=>seek(study.steps.findIndex(([k,on])=>k==='smallbits'&&on)+1));
 btn('Battery kit',()=>seek(study.steps.findIndex(([k,on])=>k==='pack'&&on)+1));}
 if(study.rackGroups){
  btn('Lift loaded rack',()=>playFrom(study.steps.findIndex(([k])=>k==='rackLift')));
  btn('Upside down',()=>seek(study.steps.findIndex(([k])=>k==='invert')+1));
 }
 if(study.trayLifts){
  btn('Lift both trays',()=>playFrom(study.steps.findIndex(([k])=>k==='upperLift')));
  btn('Wrench tray',()=>seek(study.steps.findIndex(([k])=>k==='lowerLift')));
  btn('Router pocket',()=>seek(study.steps.findIndex(([k])=>k==='router')));
 }
 slider.oninput=()=>seek(Number(slider.value));bar.append(slider);
 const caption=document.createElement('small');caption.textContent=study.caption||'Reference shapes · accessory contours and mounting details estimated';caption.style.display='block';panel.append(title,bar,caption);
 camera.up.set(0,0,1);controls.target.set(-10,0,43);camera.position.copy(controls.target).add(new THREE.Vector3(160,-310,480).normalize().multiplyScalar(580*Math.max(1,1/camera.aspect)));
 if(camera.isOrthographicCamera){const h=185*Math.max(1,1/camera.aspect);camera.top=h;camera.bottom=-h;camera.left=-h*camera.aspect;camera.right=h*camera.aspect;camera.zoom=1;camera.updateProjectionMatrix();}
 controls.update();
 function render(){
  const step=Math.min(Math.floor(position),study.steps.length-1),t=position-step;
  const loaded=new Set();
  for(const [k,on] of study.steps.slice(0,step))if(on)loaded.add(k);else loaded.delete(k);
  const [active,on]=study.steps[step];
  const rackPhase=Math.max(0,Math.min(1,(t-.07)/.76));
  const lift=rackPhase*rackPhase*(3-2*rackPhase);
  const rackHeight=active==='rackLift'?(on?1-lift:lift)*study.travel:0;
  const trayActions=Object.entries(study.trayLifts||{});
  const removed=new Set();
  for(const [key,seated] of study.steps.slice(0,step)){
   if(study.trayLifts?.[key]){
    if(seated)removed.delete(key);else removed.add(key);
   }
  }
  for(const [k,ids] of Object.entries(study.groups)){
   const trayKey=trayActions.find(([,members])=>members.includes(k))?.[0];
   const moving=trayKey===active;
   const trayOffset=moving?study.travel*(on?1-lift:lift):0;
   const showTray=moving?(on?lift>0:lift<1):!removed.has(trayKey);
   ids.forEach((id,index)=>{
    const stagger=k==='bigbits'||k==='smallbits';
    const frac=stagger?Math.max(0,Math.min(1,(t-.05)*(ids.length+1.8)-index)):Math.max(0,Math.min(1,(t-.07)/.76));
    const f=frac*frac*(3-2*frac),up=k===active?(on?1-f:f):0;
    const visible=k===active?(on?frac>0:frac<1):loaded.has(k);
    for(const o of objects.get(id)||[]){
     o.visible=visible&&showTray;o.position.z=study.travel*up+trayOffset+(study.rackGroups?.includes(k)?rackHeight:0);o.position.x=study.seatedOffsetX?.[k]??(k==='pack'?200:0);
    }
   });
  }
  if(study.turnover){
   const fraction=active==='invert'?(on?t:1-t):0;
   const angle=Math.PI*fraction*fraction*(3-2*fraction);
   assembly.rotation.x=angle;
   assembly.position.set(0,45*Math.sin(angle),45*(1-Math.cos(angle)));
  }
  title.textContent=(step+1)+' / '+study.steps.length+'  ·  '+(active==='invert'?(on?'Turn packed insert upside down':'Return packed insert upright'):(on?'Load ':'Remove ')+names[active]);
  if(active==='rackLift')title.textContent=(step+1)+' / '+length+'  ·  '+(on?'Reseat loaded rack':'Lift rack with all tools retained');
  if(study.trayLifts?.[active]){
   const trayName=active==='upperLift'?'sub-base and hood tray':'guide and wrench tray';
   title.textContent=(step+1)+' / '+length+'  ·  '+(on?'Reseat loaded ':'Lift loaded ')+trayName;
  }
  slider.value=position;
 }
 function tick(now){
  if(group!==assembly||!assembly.children.length){unmount();panel.remove();return;}
  if(playing){
   const elapsed=Math.max(0,now-last);
   if(elapsed>=startTimes[length]){
    seek(study.trayLifts?study.steps.findIndex(([k])=>k==='invert'):length);title.textContent='Complete · All '+length+' motions';
   }else{
    const index=startTimes.findIndex(t=>t>elapsed)-1;
    position=index+(elapsed-startTimes[index])/durations[index];render();
   }
  }
  requestAnimationFrame(tick);
 }
 if(study.autoplay)playFrom(0);else render();requestAnimationFrame(tick);
}


function startLiftReview(view) {
 if(view.loadingStudy){startLoadingStudy(view);return;}
 const query = new URLSearchParams(location.search);
 const requested = query.get('liftReview');
 if (!requested) return;
 const body = view.bodies?.find(item => item.id === requested);
 if (!body) return;
 const moving = [];
 group.traverse(object => {
  if (object.userData.body === body.id) moving.push(object);
 });
 if (!moving.length) return;
 const travel = Math.max(0, view.bounds[5] - body.bounds[2]) + 35;
 const activeGroup = group;
 const panel = document.createElement('div');
 panel.style.cssText = 'position:absolute;left:10px;top:10px;z-index:8;background:white;padding:5px;border-radius:6px;display:flex;gap:6px;align-items:center';
 const label = document.createElement('span');
 const pause = document.createElement('button');
 const close = document.createElement('button');
 pause.textContent = 'Pause';
 close.textContent = 'End preview';
 panel.append(label,pause,close);
 $('viewer').append(panel);
 let paused = false, elapsed = 0, last = performance.now(), frame;
 pause.onclick = () => { paused = !paused; pause.textContent = paused ? 'Play' : 'Pause'; };
 function finish() {
  cancelAnimationFrame(frame);
  for (const object of moving) object.position.z = 0;
  panel.remove();
 }
 close.onclick = () => {
  finish();
  const url = new URL(location.href);
  url.searchParams.delete('liftReview');
  history.replaceState(null,'',url);
 };
 const center = new THREE.Vector3(...[0,1,2].map(i => (view.bounds[i]+view.bounds[i+3])/2));
 center.z += travel*.35;
 const span = Math.max(view.bounds[3]-view.bounds[0],view.bounds[4]-view.bounds[1]);
 camera.up.set(0,0,1);
 controls.target.copy(center);
 camera.position.copy(center).add(new THREE.Vector3(.9,-1.25,1.15).normalize().multiplyScalar(span*1.95));
 camera.lookAt(center); controls.update();
 function tick(now) {
  if (activeGroup !== group) { finish(); return; }
  if (!paused) elapsed += Math.min(100,now-last);
  last = now;
  const t = elapsed % 8500;
  const u = t<800 ? 0 : t<3300 ? (t-800)/2500 : t<5100 ? 1 : t<7600 ? (7600-t)/2500 : 0;
  const height = travel*u*u*(3-2*u);
  for (const object of moving) object.position.z = height;
  label.textContent = 'Tray lift · '+Math.round(height)+' mm';
  frame = requestAnimationFrame(tick);
 }
 frame = requestAnimationFrame(tick);
}
// Publish picks from the actual viewer for local CAD clients. Each tab owns its selection.
if (params.get('project') && ['localhost','127.0.0.1'].includes(location.hostname)) {
 const tab = uid();
 let sending = false, viewResult = null;
 async function publishViewer() {
  if (!state || sending) return;
  sending = true;
  const selection = [
   ...Array.from(selectedEdges.values(), e => ({kind:'edge', id:e.id, body:e.body})),
   ...Array.from(selectedFaces.values()).filter(Boolean).map(f => ({kind:'face',id:f.face,body:f.body}))
  ].slice(-64);
  try {
   const response=await fetch('/api/operator-presence', {method:'POST', headers:{'Content-Type':'application/json','X-Design-Session':token},
    body:JSON.stringify({tab,project:state.id,revision:shown==='preview'?state.proposal?.revision.id:shown==='current'?state.current:shown,
          shown,visible:document.visibilityState==='visible',selection,view_result:viewResult})});
   const {request}=await response.json();
   if(request && request.id!==viewResult?.id){
    try{
     const revision=shown==='preview'?state.proposal?.revision.id:shown==='current'?state.current:shown;
     if(revision!==request.revision)throw Error('The displayed revision changed');
     const action=request.action;
     if(cubeDirections[action])cubeSnap(cubeDirections[action]);
     else if(action==='home')cubeHome();
     else if(action==='fit')$('fit').click();
     else if(action==='zoom_in'||action==='zoom_out'){
      const factor=action==='zoom_in'?1.35:1/1.35;
      if(camera.isOrthographicCamera){camera.zoom*=factor;camera.updateProjectionMatrix();}
      else camera.position.sub(controls.target).multiplyScalar(1/factor).add(controls.target);
      controls.update();
     }else{
      selectedEdges.clear();selectedFaces.clear();selectedCorners.clear();modelSelection=null;
      if(action==='highlight'){
       const ref=request.reference;
       if(ref.kind==='edge'){
        const edge=cadEdges.find(item=>item.id===ref.id && item.body===ref.body);
        if(!edge)throw Error('Edge unavailable in the viewer');
        selectedEdges.set(edge.id,edge);
       }else{
        let found=false;
        group.traverse(o=>{if(o.userData.selectable && o.userData.body===ref.body && o.userData.face===ref.id)found=true;});
        if(!found)throw Error('Face unavailable in the viewer');
        modelSelection={face:ref.id,body:ref.body};selectedFaces.set('face:'+ref.id,modelSelection);
       }
      }
      drawEdgeHighlights();edgeHighlights.visible=selectedEdges.size>0;highlight(true);
     }
     viewResult={id:request.id,status:'shown'};
    }catch(error){viewResult={id:request.id,status:'failed',error:String(error)};}
    setTimeout(publishViewer,0);
   }
  } catch { /* Offline viewers resume reporting on the next heartbeat. */ }
  finally { sending=false; }
 }
 renderer.domElement.addEventListener('pointerup',()=>queueMicrotask(publishViewer));
 document.addEventListener('visibilitychange',publishViewer);
 setInterval(publishViewer,4000);
}

// Studio design checks module
const openChecks=(()=>{

const checkPages=['Fit & clearance','Physical tests','Reference models','Packout layouts','Section view','PETG flex','Print orientation','Design assistant'];
let dismiss;
const el=(tag,text='',cls='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
const fmt=n=>Number(n.toFixed(3)).toLocaleString('en-US',{maximumFractionDigits:3});
const dims=b=>[0,1,2].map(i=>b[i+3]-b[i]);
const xyz=v=>v.map(fmt).join(' × ');
const css=`
:host{position:fixed;right:16px;top:clamp(96px,16vh,166px);max-height:78vh;width:min(354px,94vw);z-index:5001;color:#21374a;background:white;box-shadow:0 8px 34px #18354d38;border:1px solid #aec1d0;border-radius:12px;overflow:auto;font:14px/1.43 "Segoe UI",sans-serif}
*{box-sizing:border-box}header{background:#142f44;color:#fff;padding:12px 16px;display:flex;align-items:center;justify-content:space-between;cursor:move}header strong{font-size:16px}header button{font-size:22px;background:transparent;color:white;padding:0 4px}small{display:block;color:#a9dcd9;margin-top:3px}
main{padding:0 16px 15px}nav{padding:14px 16px 8px}article{background:#eef5f9;border-radius:7px;padding:11px;margin:9px 0;overflow-wrap:anywhere;white-space:pre-line}p{margin:6px 0 11px;color:#536475;font-size:13px}h4{margin:10px 0 5px}label{display:block;color:#33495b;font-size:13px;font-weight:600;margin-bottom:8px}
input,select,textarea,button{font:inherit;width:100%;padding:7px;border-radius:6px;border:1px solid #bdcbd6;color:#172e42;background:#fff;min-width:0}select,input,textarea{margin-top:3px}textarea{min-height:72px}button{cursor:pointer;font-weight:600;color:#075f66;background:#e3f3f2;border:0;margin:4px 0;width:auto;padding:8px 11px}button:hover{filter:brightness(.93)}button:disabled{opacity:.55;cursor:wait}button.main{background:#06665f;color:white;width:100%}nav select{font-weight:650;font-size:15px}section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}input[type=range]{padding:0;accent-color:#06665f}.bad{background:#ffede4;color:#973515}.good{background:#e1f6ec;color:#105642}svg{width:100%;max-height:200px;display:block}hr{border:0;border-top:1px solid #dde6ed}
`;
function openChecks(ctx){
 dismiss?.();
 const {view,state,group,renderer,revision}=ctx;
 const host=el('aside');host.id='studio-design-checks';
 const root=host.attachShadow({mode:'open'}), header=el('header'),caption=el('strong','Design checks'),nav=el('nav'),main=el('main');
 document.body.append(host);root.append(el('style',css),header,nav,main);
 const layer=new THREE.Group();group.add(layer);
 let clean=()=>{},finished=false,version=0,last=null,refs=[],savedRequest=null;
 const bodies=view?.bodies||[], id=state.id, rid=revision?.id;
 const reset=()=>{clean();clean=()=>{};layer.traverse(o=>{o.geometry?.dispose();o.material?.dispose()});layer.clear()};
 function close(){if(finished)return;finished=true;version++;reset();layer.removeFromParent();host.remove();document.removeEventListener('checks-close',close);document.removeEventListener('keydown',esc,true);clearInterval(watch)}
 function esc(e){if(e.key==='Escape'){e.stopPropagation();close()}}
 const watch=setInterval(()=>{if(rid&&!ctx.valid())close()},700);
 dismiss=close;document.addEventListener('checks-close',close);document.addEventListener('keydown',esc,true);
 host.addEventListener('keydown',e=>e.stopPropagation());
 function button(title,fn,primary=false){
  const b=el('button',title,primary?'main':'');b.type='button';
  b.onclick=async()=>{const v=version;b.disabled=true;try{await fn()}catch(e){if(v===version)main.prepend(el('article',e.message,'bad'))}finally{b.disabled=false}};return b
 }
 caption.append(el('small',(revision?.preview?'Preview · ':'Revision · ')+(rid?.slice(0,8)||'No solid')));header.append(caption,button('×',close));
 header.onpointerdown=e=>{if(e.target.closest('button'))return;const r=host.getBoundingClientRect();header.setPointerCapture(e.pointerId);
 header.onpointermove=m=>{host.style.left=Math.max(0,Math.min(innerWidth-r.width,r.left+m.clientX-e.clientX))+'px';host.style.top=Math.max(0,Math.min(innerHeight-110,r.top+m.clientY-e.clientY))+'px';host.style.maxHeight='calc(100vh - '+host.style.top+' - 8px)'};
 header.onlostpointercapture=()=>header.onpointermove=null};
 const info=t=>main.append(el('p',t)),card=(t,cls='')=>el('article',t,cls);
 function pick(items,index=0){const n=el('select');items.forEach(x=>n.add(new Option(x)));n.selectedIndex=index;return n}
 function field(text,input,parent=main){const l=el('label',text);l.append(input);parent.append(l);return input}
 function num(name,val,min=0,max=5000,parent=main){const n=el('input');Object.assign(n,{type:'number',step:'any',min,max,value:val,required:true});n.read=()=>{if(!n.checkValidity())throw Error('Check '+name+' ('+min+' to '+max+').');return n.valueAsNumber};return field(name,n,parent)}
 function pair(){const p=el('section');main.append(p);return p}
 function input(name){const n=field(name,el('input'));n.maxLength=90;return n}
 const body=(title,index=0)=>field(title,pick(bodies.map(x=>x.name||x.id),index));
 async function post(path,data){
  const v=version;
  const cacheKey='studio-reference-models:'+id;
  const cached=()=>JSON.parse(localStorage.getItem(cacheKey)||'[]');
  const payload=JSON.stringify({project:id,...data});
  const local=['design-checks','design-references'].includes(path);
  const request={method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':ctx.token},body:payload};
  if(path==='design-references'&&data.action==='remove'&&data.key.startsWith('local-')){
   localStorage.setItem(cacheKey,JSON.stringify(cached().filter(x=>x.key!==data.key)));
   return post(path,{action:'list'})
  }
  if(local&&!document.querySelector('meta[name="studio-checks"]')){
    if(v!==version || !ctx.valid())throw Error('View changed.');
    if(path==='design-checks')return sampleFit(view,data);
    let items=cached();
    if(data.action==='add'&&!items.some(x=>Object.keys(data.item).every(k=>x[k]===data.item[k]))){
     items.push({...data.item,key:'local-'+crypto.randomUUID(),revision:rid});
    }
    if(data.action==='remove')items=items.filter(x=>x.key!==data.key);
    if(data.action!=='list')localStorage.setItem(cacheKey,JSON.stringify(items));
    return items;
  }
  const res=await fetch('/api/'+path,request);
  const json=await res.json();if(!res.ok)throw Error(json.error||'Request failed');
  if(v!==version||!ctx.valid())throw Error('View changed.');return path==='design-references'?[...json,...cached()]:json
 }
 function overlay(o){o.raycast=()=>{};o.renderOrder=100;layer.add(o);return o}
 function drawFaces(rows,color){
  for(const f of rows){
   const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(f.positions.flat(),3));g.setIndex(f.triangles.flat());
   overlay(new THREE.Mesh(g,new THREE.MeshBasicMaterial({color,side:THREE.DoubleSide,depthTest:false,depthWrite:false,transparent:true,opacity:.9})))
  }
 }
 const menu=pick(checkPages.map((x,i)=>(i+1)+'   '+x));nav.append(menu);
 function go(i){menu.selectedIndex=i;version++;reset();main.oninput=null;main.replaceChildren();host.scrollTop=0;
 if(!view||!rid||!ctx.valid()){info('Open a saved solid or its preview in the 3D workspace first.');return}
 try{[fit,history,reference,layout,section,flex,print,assist][i]()}catch(e){main.append(card(e.message,'bad'))}}
 menu.onchange=()=>go(menu.selectedIndex);
 function fit(){
  const exact=!!document.querySelector('meta[name="studio-checks"]');
  info(exact?'STEP analysis · Hidden bodies are included. Distances in mm.':'Mesh analysis · Gaps along travel only. Side clearance is not measured. Distances in mm.');

  if(bodies.length<2){info('This view needs a second solid for a pair check.');main.append(button('Inspect a cross section',()=>go(4)));return}
  const a=body('Fixed body'),b=body('Moving body',Math.max(1,bodies.findIndex(x=>/tray/i.test(x.name))));
  const row=pair(), axis=field('Removal direction',pick(['+Z','-Z','+X','-X','+Y','-Y']),row), travel=num('Travel · mm',0,0,2000,row);
  const row2=pair(),steps=num('Intervals',4,1,24,row2),target=num('Min. gap · mm',0,0,100,row2);steps.step='1';
  const out=el('div');
  const run=button(exact?'Check solids':'Check mesh',async()=>{
   const fixed=bodies[a.selectedIndex].id,moving=bodies[b.selectedIndex].id;
   if(fixed===moving)throw Error('Choose different bodies.');
   const request={revision:rid,fixed,moving,travel:travel.read(),steps:steps.read(),axis:axis.value},min=target.read();
   reset();out.replaceChildren(card('Measuring the bodies…'));let r;
   try{r=await post('design-checks',request)}catch(e){out.replaceChildren();throw e}
   const hits=r.samples.filter(s=>s.overlap>1e-5),first=r.samples[0],low=Math.min(...r.samples.map(x=>x.gap));
   const sweep=request.travel?travelContact(view,request):null;
   last={r,request,min,sweep};out.replaceChildren(card(hits.length?'Interference at '+hits.length+' of '+r.samples.length+' positions':low+1e-6<min?'Below requested clearance':'No interference at checked positions',hits.length||low+1e-6<min?'bad':'good'));
   if(request.travel){
    if(sweep?.unavailable)out.append(card('Sweep unavailable. Check the body meshes.','bad'));
    else if(sweep){
     out.append(card('Possible contact at '+fmt(sweep.travel)+' mm of travel. Orange marks the fixed face.','bad'));
     drawFaces(view.faces.filter(f=>f.id===sweep.stationary&&f.body===fixed),0xf58316);
    }else out.append(card('No approaching surface contact found along this straight path.'));
    out.append(el('p','Continuous mesh sweep · Tangential touches and details below mesh resolution may be missed.'));
   }
   if(r.mesh)out.prepend(card('Mesh estimate · axial gaps only. Grid '+xyz([r.dx,r.dy])+' mm. Thin features may be missed.','bad'));
   else out.prepend(card('STEP solids · closest surface distances'));
   out.append(card('Seated gap  '+fmt(first.gap)+' mm\nBottom contact  '+(r.area===null?'Z checks only':fmt(r.area)+' mm²')+'\nMinimum gap  '+fmt(low)+' mm'));
   if(hits.length&&r.intersection.length){drawFaces(r.intersection,0xed4437);out.append(el('p','Red shows the first measured overlap.'))}
   else if(r.area>0){drawFaces(r.bearing,0x00c2a2);out.append(el('p','Teal shows flat contact at the bottom of the moving body.'))}
   else if(!hits.length&&first.gap>1e-6){overlay(new THREE.Line(new THREE.BufferGeometry().setFromPoints(first.points.map(p=>new THREE.Vector3(...p))),new THREE.LineBasicMaterial({color:0xff7722,depthTest:false,transparent:true})))}
   if(r.envelope_interval&&!hits.length)out.append(card('Travel envelopes overlap. No sampled collision was found. Check intermediate positions before trusting the fit.'));
   out.append(card('Lift   /   gap   /   overlap\n'+r.samples.map(x=>fmt(x.travel)+' mm   /   '+fmt(x.gap)+' mm   /   '+fmt(x.overlap)+' mm³').join('\n')));
   if(request.travel>0){
    const motion=el('div'),track=el('input'),label=el('p');
    track.type='range';track.min='0';track.max='1000';track.value='0';track.setAttribute('aria-label','Lift preview');
    const ghost=new THREE.Group(),mat=new THREE.MeshBasicMaterial({color:0x2586cc,transparent:true,opacity:.27,depthWrite:false,side:THREE.DoubleSide});
    for(const f of view.faces.filter(f=>f.body===moving)){
     const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(f.positions.flat(),3));g.setIndex(f.triangles.flat());
     const part=new THREE.Mesh(g,mat);part.raycast=()=>{};ghost.add(part);
    }
    layer.add(ghost);
    let frame=0;
    function pose(){
     const t=Number(track.value)/1000,length=request.travel*t;
     ghost.visible=t>0;ghost.position.setComponent('XYZ'.indexOf(request.axis[1]),request.axis[0]==='+'?length:-length);
     label.textContent='Blue copy · '+request.axis+'  '+fmt(length)+' mm · seated original stays in place';
    }
    const play=button('Play out and back',()=>{
     if(frame){stop();return}
     const start=performance.now();
     function tick(now){
      const t=Math.min(1,(now-start)/5200);
      track.value=500*(1-Math.cos(2*Math.PI*t));pose();
      if(t<1)frame=requestAnimationFrame(tick);else stop()
     }
     play.textContent='Stop';frame=requestAnimationFrame(tick)
    });
    function stop(){cancelAnimationFrame(frame);frame=0;play.textContent='Play out and back'}
    track.oninput=e=>{e.stopPropagation();stop();pose()};
    pose();motion.append(play,track,label);
    if(sweep?.point)motion.append(button('Jump to contact',()=>{stop();track.value=Math.round(1000*sweep.travel/request.travel);pose()}));
    out.prepend(motion);clean=stop;
   }
   out.append(el('p','Gap and volume use discrete positions. Contact area alone cannot establish stability or retention.'),button('Clear overlay',reset))
  },true);
  main.append(run,out);info('Use zero travel for a seated check. More intervals take longer.');
  main.oninput=()=>{version++;last=null;out.replaceChildren();reset()};
 }
 function history(){
  info('Physical observations stay with the saved revision that was printed.');
  const revisions=state.revisions.slice().reverse();
  const list=el('div');
  if(revisions.length){
   const choice=field('Printed revision',pick(['Choose a saved revision',...revisions.map(r=>r.id.slice(0,8)+' · '+new Date(r.created).toLocaleDateString())]));
   const result=field('Physical result',pick(['Select a result','Pass','Partial','Fail'])),note=field('What happened?',el('textarea'));note.maxLength=2000;
   const tool=input('Tested with'),job=input('Print job or filename');
   const settings=input('Print settings'),file=field('Optional sliced 3MF · fingerprint only',el('input'));
   file.type='file';file.accept='.3mf';job.maxLength=200;settings.maxLength=500;
   const evidence=el('p','The file stays on this PC. Select the printed revision independently.');main.append(evidence);
   let fingerprint=null;
   file.onchange=async()=>{
    const selected=file.files[0];fingerprint=null;evidence.textContent='';
    if(!selected)return;
    try{
     if(selected.size>256*1024*1024||!selected.size||!selected.name.toLowerCase().endsWith('.3mf'))throw Error('Choose a nonempty 3MF under 256 MB.');
     evidence.textContent='Reading print file…';
     const bytes=await selected.arrayBuffer();
     if(new DataView(bytes).getUint32(0)!==0x504b0304)throw Error('Invalid 3MF container.');
     const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
     if(file.files[0]!==selected)return;
     fingerprint={name:selected.name,hash};
     evidence.textContent='SHA-256 · '+hash.slice(0,16)+'… · File identity only. Verify the revision.'
    }catch(e){evidence.textContent=e.message}
   };
   main.append(button('Save physical observation',async()=>{
    const revision=revisions[choice.selectedIndex-1]?.id;
    if(!revision||!result.selectedIndex||!note.value.trim())throw Error('Choose the exact printed revision, result and a note.');
    if(file.files.length&&!fingerprint)throw Error('Finish checking the file, or clear it first.');
    const embedded=fingerprint?.name.match(/ - ([a-f0-9]{8}) - /i)?.[1];
    if(embedded&&!revision.startsWith(embedded.toLowerCase()))throw Error('Filename and printed revision disagree.');
    const data={revision,result:result.value.toLowerCase(),note:note.value.trim(),tested_with:tool.value,print_settings:settings.value,
      print_job:[job.value,fingerprint?.name,fingerprint?'SHA-256 '+fingerprint.hash:''].filter(Boolean).join(' · ')};
    const key=JSON.stringify(data);
    if(savedRequest?.key!==key)savedRequest={key,id:crypto.randomUUID()};
    await post('operator-command',{command:'record_fit',...data,request_id:savedRequest.id});note.value='';result.selectedIndex=0;file.value='';job.value='';fingerprint=null;evidence.textContent='Observation saved.';loadHistory()
   },true))
  }
  if(revision.preview)info('An unkept preview cannot receive a physical test record.');
  main.append(list);
  async function loadHistory(){list.textContent='Reading test history…';try{const rows=await post('operator-command',{command:'fit_history'});
   list.replaceChildren(el('h4','Project history · '+rows.length),...rows.reverse().map(x=>card([x.result.toUpperCase()+' · '+x.revision.slice(0,8),x.recorded?new Date(x.recorded).toLocaleDateString():'',x.note,x.tested_with,x.print_job,x.print_settings].filter(Boolean).join('\n'))))
  }catch(e){list.replaceChildren(card(e.message,'bad'),button('Retry history',loadHistory))}}
  loadHistory()
 }
 function reference(){
  info('Storage is shown beside each name. Browser references stay on this computer.');
  info('Create a size reference from a body or enter dimensions. These envelopes are for planning pockets. They do not change the CAD.');
  const source=field('Start from',pick(['Manual measurements',...bodies.map(x=>x.name)]));
  const name=input('Part name'),kind=field('Envelope',pick(['Box','Vertical cylinder']));
  const row=pair(),w=num('Width / Ø · mm',50,.01,5000,row),d=num('Depth · mm',30,.01,5000,row),h=num('Height · mm',20,.01);
  const quality=field('Dimension source',pick(['Estimated','Measured','Published','CAD bounds'])),note=input('Source or model number');
  const other=el('details');other.append(el('summary','Use another saved Studio model'));main.append(other);
  const project=field('Saved project',pick(['Select a project']),other),part=field('Source body',pick(['Select a body']),other);
  const status=el('p');other.append(status);
  let choices=[],library=[],remote=null;
  other.ontoggle=async()=>{
   if(!other.open||choices.length)return;
   try{choices=(await read('/api/tools')).filter(x=>x.revision&&x.id!==id);
    for(const x of choices)project.add(new Option(x.name))
   }catch(e){status.textContent=e.message}
  };
  project.onchange=async()=>{
   const item=choices[project.selectedIndex-1];part.length=1;library=[];remote=null;reset();
   if(!item)return;
   status.textContent='Loading the saved revision…';
   try{
    const model=await read('/api/tool_view?project='+encodeURIComponent(item.id)+'&revision='+encodeURIComponent(item.revision));
    if(choices[project.selectedIndex-1]!==item)return;
    library=model.bodies||[];remote=model;
    for(const b of library)part.add(new Option(b.name));
    status.textContent=library.length?'Saved revision '+item.revision.slice(0,8):'No separate bodies available.'
   }catch(e){status.textContent=e.message}
  };
  part.onchange=()=>{
   const b=library[part.selectedIndex-1],projectRow=choices[project.selectedIndex-1];if(!b)return;
   source.selectedIndex=0;kind.selectedIndex=0;d.disabled=false;
   [w.value,d.value,h.value]=dims(b.bounds).map(x=>x.toFixed(3));name.value=b.name.slice(0,90);
   quality.selectedIndex=3;note.value=(projectRow.name.slice(0,35)+' / '+projectRow.revision+' / '+b.id).slice(0,90);
   reset();
   const faces=remote.faces.filter(f=>f.body===b.id);
   drawFaces(faces,0x047b90);
   for(const o of layer.children){
    o.material.opacity=.32;
    o.position.set(...[0,1,2].map(i=>i===2?view.bounds[2]-b.bounds[2]:(view.bounds[i]+view.bounds[i+3]-b.bounds[i]-b.bounds[i+3])/2))
   }
   status.textContent='Teal shows the source mesh centered on the model. Saving keeps its dimensions and source only.'
  };
  for(const control of [w,d,h])control.addEventListener('input',()=>{if(quality.selectedIndex===3)quality.selectedIndex=0});
  source.onchange=()=>{const item=bodies[source.selectedIndex-1];if(!item)return;reset();kind.selectedIndex=0;d.disabled=false;
   const size=dims(item.bounds);[w.value,d.value,h.value]=size.map(x=>x.toFixed(3));name.value=item.name;quality.selectedIndex=3;note.value='Studio '+rid.slice(0,8)+' / '+item.id};
  kind.onchange=()=>d.disabled=!!kind.selectedIndex;
  function values(){return {name:name.value.trim(),kind:kind.value,w:w.read(),d:kind.selectedIndex?w.read():d.read(),h:h.read(),quality:quality.value,note:note.value.trim()}}
  const list=el('div');
  function showRef(item){
   reset();const cylinder=item.kind==='Vertical cylinder';
   const g=cylinder?new THREE.CylinderGeometry(item.w/2,item.w/2,item.h,48).rotateX(Math.PI/2):new THREE.BoxGeometry(item.w,item.d,item.h);
   const bb=bodies[source.selectedIndex-1]?.bounds||view.bounds;
   const center=[(bb[0]+bb[3])/2,(bb[1]+bb[4])/2,bb[2]+item.h/2];
   overlay(new THREE.Mesh(g,new THREE.MeshBasicMaterial({color:0x05adba,transparent:true,opacity:.2,depthTest:false,depthWrite:false}))).position.set(...center);
   overlay(new THREE.LineSegments(new THREE.EdgesGeometry(g),new THREE.LineBasicMaterial({color:0x068e9c,transparent:true,depthTest:false}))).position.set(...center);
  }
  function renderList(){list.replaceChildren(el('h4','Project references · '+refs.length));
   for(const r of refs){const line=card(r.name+' · '+r.quality+(r.key.startsWith('local-')?' · this browser':' · Studio')+'\n'+xyz([r.w,r.d,r.h])+' mm\n'+r.note+'\n');
    line.append(button('View',()=>showRef(r)),button('Remove',async()=>{refs=await post('design-references',{action:'remove',key:r.key,revision:rid});renderList();reset()}));list.append(line)}}
  main.append(button('Preview envelope',()=>showRef(values())),button(document.querySelector('meta[name=studio-checks]')?'Save to project':'Save in this browser',async()=>{
   const r=values();if(!r.name||!r.note)throw Error('Enter a part name and source.');
   refs=await post('design-references',{action:'add',item:r,revision:rid});renderList()
  },true),list,button('Plan layout',()=>go(3)));
  post('design-references',{action:'list'}).then(r=>{refs=r;renderList()}).catch(e=>list.textContent=e.message)
 }
 function layout(){
  info('Use the usable rectangular space inside your blank. Allow for ribs and corner radii. Pocket widths include clearance on each side.');
  const row=pair(),w=num('Inside width · mm',0,1,5000,row),d=num('Inside depth · mm',0,1,5000,row);
  const row2=pair(),h=num('Clear height · mm',0,1,5000,row2),gap=num('Clearance · mm',.5,0,20,row2);
  const wall=num('Wall · mm',2,.1,50);
  const list=el('div'),out=el('div');main.append(list);const parts=[];
  function add(r,checked){const x=el('input');x.type='checkbox';x.style.width='auto';x.checked=checked;
   const l=el('label');l.append(x,document.createTextNode(' '+r.name+' · '+xyz([r.w,r.d,r.h])));list.append(l);parts.push([r,x])}
  for(const b of bodies){const [w,d,h]=dims(b.bounds);add({name:b.name,w,d,h},false)}
  post('design-references',{action:'list'}).then(r=>r.forEach(x=>add(x,true))).catch(e=>list.append(card(e.message)));
  main.oninput=()=>{reset();out.replaceChildren()};
  main.append(button('Compare layouts',()=>{
   out.replaceChildren();const selected=parts.filter(x=>x[1].checked).map(x=>x[0]);
   if(!selected.length)throw Error('Select the parts to arrange.');
   const W=w.read(),D=d.read(),H=h.read(),c=gap.read(),t=wall.read();
   if(selected.some(x=>x.h>H))throw Error('Standing height exceeds available space. Check '+selected.find(x=>x.h>H).name+'.');
   const plans=arrange(selected,W,D,t,c);
   if(!plans.length)throw Error('No placement found with these search orders. Try fewer parts or a second tray.');
   for(const [i,plan] of plans.entries()){
    const item=card('Option '+(i+1)+' · clear rectangle '+xyz([plan.free.w,plan.free.d])+' mm');
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 '+W+' '+D);
    function shape(o,color,text){
     const r=document.createElementNS(svg.namespaceURI,'rect');
     for(const k of ['x','y','width','height','fill'])r.setAttribute(k,({x:o.x,y:o.y,width:o.w,height:o.d,fill:color})[k]);
     svg.append(r);
     if(text){const label=document.createElementNS(svg.namespaceURI,'text');label.textContent=text;
      label.setAttribute('x',o.x+o.w/2);label.setAttribute('y',o.y+o.d/2);label.setAttribute('text-anchor','middle');label.setAttribute('fill','white');label.setAttribute('font-size',Math.min(W/20,o.w/2,o.d/2));svg.append(label)}
    }
    shape({x:0,y:0,w:W,d:D},'#cdd9dd');shape(plan.free,'#96dac1');
    plan.boxes.forEach((b,n)=>shape(b,n%2?'#276e79':'#244963',n+1));
    const preview=button('Show in 3D',()=>{
     reset();
     const bb=view.bounds,X=(bb[0]+bb[3]-W)/2,Y=(bb[1]+bb[4]-D)/2,Z=bb[2];
     function drawBox(x,y,z,w,d,h,color,wire=false){
      const g=new THREE.BoxGeometry(w,d,h);
      const o=wire?new THREE.LineSegments(new THREE.EdgesGeometry(g),new THREE.LineBasicMaterial({color,transparent:true,depthTest:false})):new THREE.Mesh(g,new THREE.MeshBasicMaterial({color,transparent:true,opacity:.36,depthTest:false,depthWrite:false}));
      if(wire)g.dispose();overlay(o).position.set(X+x+w/2,Y+y+d/2,Z+z+h/2)
     }
     drawBox(0,0,0,W,D,H,0x21374a,true);
     for(const b of plan.boxes){
      drawBox(b.x+c,b.y+c,0,b.w-2*c,b.d-2*c,b.h,0x038e92);
      drawBox(b.x,b.y,0,b.w,b.d,b.h,0x145675,true)
     }
     preview.textContent='Showing option '+(i+1);
    });
    item.append(svg,preview,el('p',plan.boxes.map((b,n)=>(n+1)+'  '+b.name+' · '+xyz([b.w,b.d])+' mm'+(b.turn?' ↻':'')).join('\n')));out.append(item)
   }
   out.append(el('p','Green marks one contiguous free area. 3D boxes are centered on the model, not registered to a case. Rectangular estimates only. Verify real profiles and pickup clearance before cutting.'))
  },true),out)
 }
 let sectionTarget=null;
 function section(){
  info('Slide the cutting plane through the visible meshes. The solid and exports remain unchanged.');
  const axis=field('Plane normal',pick(['X','Y','Z'],2)),side=field('Keep',pick(['Lower coordinates','Higher coordinates']));
  const slider=field('Plane position',el('input'));slider.type='range';slider.min=0;slider.max=1000;slider.value=500;
  const exact=num('Position in mm',0,-1e6,1e6);
  const value=card('');main.append(value);
  const target=sectionTarget;sectionTarget=null;
  if(target)axis.selectedIndex=target.axis;
  const original=renderer.clippingPlanes;
  function clip(at){
   const i=axis.selectedIndex,lo=view.bounds[i],hi=view.bounds[i+3],z=Number.isFinite(at)?Math.max(lo,Math.min(hi,at)):lo+(hi-lo)*slider.value/1000,sign=side.selectedIndex?1:-1;
   exact.min=lo;exact.max=hi;exact.value=+z.toFixed(6);slider.value=1000*(z-lo)/(hi-lo||1);
   const plane=new THREE.Plane(new THREE.Vector3().setComponent(i,sign),-z*sign);
   group.updateWorldMatrix(true,false);plane.applyMatrix4(group.matrixWorld);renderer.clippingPlanes=[...original,plane];
   value.textContent=axis.value+' = '+fmt(z)+' mm\n'+fmt(z-lo)+' mm from minimum';
  }
  clean=()=>renderer.clippingPlanes=original;
  axis.onchange=slider.oninput=clip;side.onchange=exact.onchange=()=>clip(exact.valueAsNumber);clip(target?.at);info('This is an open cut. Edges at the plane are visual guides only.');
 }
 function flex(){
  info('Rectangular cantilever with an end load. Enter the force per arm and modulus from your printed PETG data.');
  const a=pair(),L=num('Free length · mm',25,.01,500,a),b=num('Width · mm',8,.01,500,a);
  const c=pair(),t=num('Thickness · mm',2,.01,100,c),F=num('Load · N',0,.001,5000,c);
  const E=num('Flexural modulus · MPa',0,1,50000);
  const allowable=num('Allowable stress · MPa (0 to skip)',0,0,5000);
  info('Use a tested allowable stress for the print direction, temperature and duration, including your safety margin.');
  const out=el('div');main.append(button('Calculate',()=>{
   const l=L.read(),w=b.read(),h=t.read(),f=F.read(),e=E.read();
   const delta=4*f*l**3/(e*w*h**3),stress=6*f*l/(w*h*h);
   out.replaceChildren(card('Tip deflection  '+fmt(delta)+' mm\nRoot stress  '+fmt(stress)+' MPa\nSurface strain  '+fmt(stress/e*100)+'%'));
   const max=allowable.read();
   if(max){
    const thick=Math.sqrt(6*f*l/(w*max));
    out.append(card('Minimum thickness for bending stress  '+(Math.ceil(thick*1000)/1000)+' mm\nLoad at stress limit  '+fmt(max*w*h*h/(6*l))+' N per arm'+(stress>max?'\nAbove your stress limit.':''),stress>max?'bad':''));
    if(l/thick<8||4*f*l**3/(e*w*thick**3)>l/10)out.append(card('Calculated thickness is outside the simple beam range.','bad'))
   }
   if(delta>l/10||l/h<8)out.append(card('Large deflection or short arm. Simple beam estimates may be unreliable.','bad'))
  },true),out);main.oninput=()=>out.replaceChildren();info('Linear estimate only. Layer adhesion, creep, notches and impacts need physical testing. No upside-down retention rating.')
 }
 function print(){
  const which=body('Solid to compare');const limit=num('Overhang from vertical · °',45,1,89);
  const margin=num('Edge clearance · mm',0,0,100);
  info('Shop P1S · 256 × 256 × 250 mm. Reserves the 18 × 28 mm front corner. Clearance applies to all bed edges and that corner.');
  const out=el('div');main.oninput=()=>out.replaceChildren();
  main.append(button('Compare six orientations',()=>{
   const b=bodies[which.selectedIndex];if(!b)throw Error('Choose a solid.');
   const rows=rank(view.faces.filter(f=>f.body===b.id),b.bounds,limit.read());out.replaceChildren();
   const pad=margin.read()*2;
   for(const r of rows){
    const [x,y]=dims(b.bounds).filter((v,i)=>i!==r.k).sort((a,b)=>a-b);
    r.size=fmt(x)+' × '+fmt(y);
    r.fits=r.height<=250&&y+pad<=256&&x+pad<=256-18;
   }
   rows.sort((a,b)=>Number(b.fits)-Number(a.fits));
   rows.forEach((r,i)=>out.append(card((r.fits?'Fits P1S':'Outside P1S limits')+' · '+r.size+' mm\n'+r.axis+' up · '+fmt(r.height)+' mm tall\nSteep underside  '+fmt(r.over)+' mm²\nBed contact  '+fmt(r.base)+' mm²',!r.fits?'bad':i===0&&r.base>0?'good':'')));
   infoOnce()
  },true),out);
  function infoOnce(){out.append(el('p','Rectangular bounds with quarter turns. Fits first, then flat bases, less steep underside and more contact. Verify brims, supports, stability and strength in the slicer. No rotation applied.'))}
 }
 function assist(){
  info('Select a face in Studio, then inspect it here. Suggestions use this model and the latest check in this panel.');
  const out=el('div');
  function review(){
   const ids=ctx.selected(),faces=view.faces.filter(f=>ids.includes(f.id));out.replaceChildren();
   if(faces.length)for(const f of faces.slice(0,5)){
    const d=f.descriptor||{},name=bodies.find(x=>x.id===f.body)?.name||'Selection';
    out.append(card(name+' · '+(d.kind||'Face')+(d.area?'\n'+fmt(d.area)+' mm²':'')+(d.bounds?'\nSpan  '+xyz(dims(d.bounds))+' mm':'')));
    if(d.bounds?.length===6){
     const span=dims(d.bounds),axis=span.indexOf(Math.max(...span));
     out.append(button('Section through '+name+' face center',()=>{sectionTarget={axis,at:(d.bounds[axis]+d.bounds[axis+3])/2};go(4)}))
    }
    if(d.kind==='CYLINDER')out.append(el('p','Measure the cylinder diameter and check radial clearance across the full insertion path.'));
    else if(d.kind==='PLANE')out.append(el('p','Use a section perpendicular to this face to inspect wall thickness and the floor joint.'));
   }else out.append(card('No face selected. Select a face and choose Refresh.'));
   if(last){const {r,min,sweep}=last;if(sweep?.point)out.append(card('Review the approaching faces at '+fmt(sweep.travel)+' mm before changing the pocket.','bad'));const hit=r.samples.find(x=>x.overlap>1e-5);
    out.append(card(hit?'First detected overlap at '+fmt(hit.travel)+' mm. Section that position before enlarging the pocket.':r.samples.some(x=>x.gap<min)?'A measured gap fell below your target. Inspect the nearest surfaces.':r.area?'Check contact on both sides of the load. An off-center support can still rock.':'No flat bottom contact was measured. Check the support height if this part should rest on the floor.'))}
   if(revision.preview)out.append(el('p','You are inspecting a preview. Record physical tests against the exact saved print revision.'));
  }
  main.append(button('Refresh selection',review,true),out,button('Open section',()=>go(4)),button('Check fit',()=>go(0)));review()
 }
 go(0)
}

function arrange(parts,W,D,t,c){
 const plans=[],seen=new Set();
 const overlap=(a,b)=>a.x<b.x+b.w&&a.x+a.w>b.x&&a.y<b.y+b.d&&a.y+a.d>b.y;
 const contains=(a,b)=>b.x>=a.x&&b.y>=a.y&&b.x+b.w<=a.x+a.w&&b.y+b.d<=a.y+a.d;
 for(const order of [p=>p.w*p.d,p=>p.w,p=>p.d,p=>-p.w*p.d])for(let mode=0;mode<4;mode++){
  let free=[{x:t,y:t,w:W-2*t,d:D-2*t}],boxes=[];
  for(const part of parts.slice().sort((a,b)=>order(b)-order(a))){
   const choices=[];
   for(const space of free)for(const turn of [false,true]){
    const w=(turn?part.d:part.w)+2*c,d=(turn?part.w:part.d)+2*c;
    if(w>space.w||d>space.d)continue;
    const {x,y}=space;
    const score=[y+d,x+w,Math.min(space.w-w,space.d-d),space.w*space.d-w*d][mode];
    choices.push({x,y,w,d,h:part.h,turn,score,name:part.name})
   }
   if(!choices.length)break;
   const b=choices.sort((a,b)=>a.score-b.score)[0];boxes.push(b);
   const cut={x:b.x-t,y:b.y-t,w:b.w+2*t,d:b.d+2*t};
   const next=free.flatMap(r=>{
    if(!overlap(r,cut))return [r];
    const X=cut.x+cut.w,Y=cut.y+cut.d;
    return [{...r,w:cut.x-r.x},{...r,d:cut.y-r.y},{...r,x:X,w:r.x+r.w-X},{...r,y:Y,d:r.y+r.d-Y}].filter(q=>q.w>0&&q.d>0)
   });
   free=next.filter((r,i)=>!next.some((f,j)=>i!==j&&contains(f,r)&&(i>j||!contains(r,f))));
  }
  const key=JSON.stringify(boxes.map(b=>[b.name,b.x,b.y,b.w,b.d]));
  if(boxes.length!==parts.length||seen.has(key))continue;seen.add(key);
  const best=free.sort((a,b)=>b.w*b.d-a.w*a.d)[0]||{x:0,y:0,w:0,d:0};
  plans.push({boxes,free:best,score:best.w*best.d})
 }
 return plans.sort((a,b)=>b.score-a.score).slice(0,3)
}

function rank(faces,bounds,angle){
 const limit=Math.sin(angle*Math.PI/180);
 const rows=['+X','-X','+Y','-Y','+Z','-Z'].map((axis,i)=>({axis,k:i>>1,sign:i%2?-1:1,base:0,over:0,height:dims(bounds)[i>>1]}));
 let count=0;
 for(const f of faces)for(const tri of f.triangles){
  const p=tri.map(i=>f.positions[i]),[a,b,c]=p.map(x=>new THREE.Vector3(...x));
  const cross=b.sub(a).cross(c.sub(a)),area=cross.length()/2;
  if(!area)continue;count++;cross.normalize();
  for(const row of rows){
   const {k,sign}=row,low=bounds[k+(sign===1?0:3)];
   if(p.every(q=>Math.abs(q[k]-low)<.005))row.base+=area;
   else if(sign*cross.getComponent(k)<-limit)row.over+=area
  }
 }
 if(!count)throw Error('No triangles found for this body.');
 return rows.sort((a,b)=>Number(!a.base)-Number(!b.base)||a.over-b.over||b.base-a.base)
}



// First approaching contact under straight translation. Clip projected facets in the
// transverse plane. The axial gap is affine on each clipped polygon, so its minimum
// occurs at a vertex. Exclude separating faces and zero-area grazing contacts.
function travelContact(view,request){
 const k='XYZ'.indexOf(request.axis[1]),u=(k+1)%3,v=(k+2)%3,sign=request.axis[0]==='+'?1:-1;
 const eps=1e-8;
 function facets(id,side){
  const result=[];
  for(const f of view.faces){
   if(f.body!==id)continue;
   for(const ids of f.triangles){
    const [a,b,c]=ids.map(i=>f.positions[i]);
    const x=b[u]-a[u],y=b[v]-a[v],z=b[k]-a[k],X=c[u]-a[u],Y=c[v]-a[v],Z=c[k]-a[k];
    const det=x*Y-y*X;
    if(det*side*sign<=eps)continue;
    result.push({p:[a,b,c],f:f.id,orientation:Math.sign(det),
     l:Math.min(a[u],b[u],c[u]),r:Math.max(a[u],b[u],c[u]),
     bottom:Math.min(a[v],b[v],c[v]),top:Math.max(a[v],b[v],c[v]),
     height:(px,py)=>a[k]+((px-a[u])*(z*Y-Z*y)+(py-a[v])*(x*Z-X*z))/det});
   }
  }
  return result
 }
 const fixed=facets(request.fixed,-1),moving=facets(request.moving,1);
 if(!fixed.length||!moving.length)return {unavailable:true};
 function tree(items){
  let l=Infinity,r=-Infinity,bottom=Infinity,top=-Infinity;
  for(const t of items){l=Math.min(l,t.l);r=Math.max(r,t.r);bottom=Math.min(bottom,t.bottom);top=Math.max(top,t.top)}
  const node={l,r,bottom,top};
  if(items.length<10)return {...node,items};
  items.sort(r-l>top-bottom?(a,b)=>a.l+a.r-b.l-b.r:(a,b)=>a.top+a.bottom-b.top-b.bottom);
  const h=items.length>>1;return {...node,left:tree(items.slice(0,h)),right:tree(items.slice(h))}
 }
 let first=null;
 const overlaps=(a,b)=>a.l<b.r-eps&&a.r>b.l+eps&&a.bottom<b.top-eps&&a.top>b.bottom+eps;
 function visit(node,m){
  if(!overlaps(node,m))return;
  if(!node.items){visit(node.left,m);visit(node.right,m);return}
  for(const f of node.items){
   if(!overlaps(f,m))continue;
   let poly=m.p.map(pt=>[pt[u],pt[v]]);
   for(let i=0;i<3&&poly.length;i++){
    const a=f.p[i],b=f.p[(i+1)%3],side=p=>f.orientation*((b[u]-a[u])*(p[1]-a[v])-(b[v]-a[v])*(p[0]-a[u]));
    const out=[];let prev=poly.at(-1),h=side(prev);
    for(const p of poly){
     const d=side(p);
     if((d>=0)!==(h>=0)){const t=h/(h-d);out.push([prev[0]+t*(p[0]-prev[0]),prev[1]+t*(p[1]-prev[1])])}
     if(d>=0)out.push(p);
     prev=p;h=d
    }
    poly=out
   }
   if(poly.length<3||Math.abs(poly.reduce((s,p,i)=>{const q=poly[(i+1)%poly.length];return s+p[0]*q[1]-p[1]*q[0]},0))<eps)continue;
   const gaps=poly.map(([x,y])=>sign*(f.height(x,y)-m.height(x,y)));
   const min=Math.min(...gaps);
   if(Math.max(...gaps)<-1e-6||min>request.travel+1e-6||(first&&min>=first.travel))continue;
   const [x,y]=poly[gaps.indexOf(min)],point=[];point[u]=x;point[v]=y;point[k]=f.height(x,y);
   first={travel:Math.max(0,min),point,stationary:f.f,moving:m.f}
  }
 }
 const index=tree(fixed);
 for(const m of moving)visit(index,m);
 return first
}

// Fast discrete sampling for an older Studio service. Distances follow the travel axis.
function sampleFit(view,request){
 const k='XYZ'.indexOf(request.axis[1]),u=(k+1)%3,v=(k+2)%3;
 const [a,b]=[request.fixed,request.moving].map(key=>view.bodies.find(x=>x.id===key).bounds);
 const x=Math.max(a[u],b[u]),y=Math.max(a[v],b[v]);
 const w=Math.min(a[u+3],b[u+3])-x,h=Math.min(a[v+3],b[v+3])-y;
 if(w<=0||h<=0)throw Error('No shared projected area along this axis. Try a different direction.');
 const n=160,dx=w/n,dy=h/n;
 function project(id){
  const rays=Array(n*n);
  for(const f of view.faces){
   if(f.body!==id)continue;
   for(const tri of f.triangles){
    const [p,q,r]=tri.map(i=>f.positions[i]);
    const ax=q[u]-p[u],ay=q[v]-p[v],bx=r[u]-p[u],by=r[v]-p[v],det=ax*by-bx*ay;
    if(Math.abs(det)<1e-10)continue;
    const lo=Math.max(0,Math.floor((Math.min(p[u],q[u],r[u])-x)/dx)),hi=Math.min(n-1,Math.floor((Math.max(p[u],q[u],r[u])-x)/dx));
    const bottom=Math.max(0,Math.floor((Math.min(p[v],q[v],r[v])-y)/dy)),top=Math.min(n-1,Math.floor((Math.max(p[v],q[v],r[v])-y)/dy));
    for(let j=bottom;j<=top;j++)for(let i=lo;i<=hi;i++){
     const X=x+dx*(i+.4997)-p[u],Y=y+dy*(j+.5003)-p[v];
     const s=(X*by-Y*bx)/det,t=(Y*ax-X*ay)/det;
     if(s< -1e-9||t< -1e-9||s+t>1+1e-9)continue;
     (rays[j*n+i]??=[]).push(p[k]+(q[k]-p[k])*s+(r[k]-p[k])*t)
    }
   }
  }
  return rays.map(row=>row.sort((a,b)=>a-b).filter((z,i)=>!i||z-row[i-1]>.00001))
 }
 const A=project(request.fixed),B=project(request.moving);
 const positions=[],triangles=[],samples=[];let first_hit=null,area=0;
 const sign=request.axis[0]==='+'?1:-1;
 for(let step=0;step<=(request.travel?request.steps:0);step++){
  const travel=request.travel*step/request.steps,delta=sign*travel;
  let gap=Infinity,overlap=0,points,shared=0;
  for(let j=0;j<A.length;j++){
   const l=A[j],r=B[j];if(!l||!r||l.length%2||r.length%2)continue;
   shared++;
   const X=x+dx*(j%n),Y=y+dy*Math.floor(j/n);
   for(let i=0;i<l.length;i+=2)for(let m=0;m<r.length;m+=2){
    const low=r[m]+delta,high=r[m+1]+delta;
    const cross=Math.min(l[i+1],high)-Math.max(l[i],low);
    if(cross>.0001)overlap+=cross*dx*dy;
    const dist=Math.max(0,-cross);
    if(dist<gap){
     gap=dist;points=(l[i+1]<low?[l[i+1],low]:[l[i],high]).map(z=>{const p=[];p[u]=X+dx/2;p[v]=Y+dy/2;p[k]=z;return p})
    }
    if(!step&&k===2&&Math.abs(low-b[2])<.0001&&Math.abs(low-l[i+1])<.0001){
     const start=positions.length;positions.push([X,Y,low],[X+dx,Y,low],[X+dx,Y+dy,low],[X,Y+dy,low]);
     triangles.push([start,start+1,start+2],[start,start+2,start+3]);area+=dx*dy
    }
   }
  }
  if(!shared||!Number.isFinite(gap))throw Error('No paired solid samples. Try another axis or the STEP check.');
  if(first_hit===null&&overlap>1e-5)first_hit=step;
  samples.push({gap,overlap,travel,points})
 }
 return {samples,first_hit,area:k===2?area:null,bearing:triangles.length?[{positions,triangles}]:[],intersection:[],mesh:true,dx,dy}
}

return openChecks;})();

// Allow a direct inspection link while leaving ordinary project opens unchanged.
if(params.get('checks')==='fit' && params.get('project')){
 const waitUntil=performance.now()+60000;
 const ready=setInterval(()=>{
  if(performance.now()>waitUntil){clearInterval(ready);return}
  if(!checkView||!checkRevision||!cadShell||historyView||sliceScene)return;
  if(params.get('reviewRevision')&&params.get('reviewRevision')!==checkRevision.id)return;
  clearInterval(ready);designChecks()
 },250)
}
