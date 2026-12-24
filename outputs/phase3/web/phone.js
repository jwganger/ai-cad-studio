'use strict';

const $=id=>document.getElementById(id),token=document.querySelector('meta[name="design-session"]').content,isDesktop=document.querySelector('meta[name="desktop"]').content==='true';

const modelLinks=[...document.querySelectorAll('a[href="/model"]')];
let state=null,recorder=null,recordingStarting=false,stream=null,recorded=[],recordingContext=null,stopTimer=null,lastCapture=null,uploadBusy=false,library=[];

const newId=()=>crypto.randomUUID().replaceAll('-','');

function notice(text,error=false){$('notice').textContent=text;$('notice').classList.toggle('error',error);}

function node(tag,text){const e=document.createElement(tag);e.textContent=text;return e;}

function button(text,fn){const b=node('button',text);b.className='secondary';b.onclick=()=>Promise.resolve().then(fn).catch(e=>notice(e.message,true));return b;}

async function read(url){const r=await fetch(url),d=await r.json();if(!r.ok)throw Error(d.error);return d;}

async function action(d){const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':token},body:JSON.stringify(d)});const data=await r.json();if(!r.ok)throw Error(data.error);return data;}

function bind(id,fn){$(id).onclick=()=>Promise.resolve().then(fn).catch(e=>notice(e.message,true));}

bind('forget-phones',async()=>{if(!confirm('Sign out all saved phones? Each browser will need a new pairing code.'))return;const r=await action({action:'forget_phones'});$('pair-instructions').textContent=r.message;});

bind('enable-phone',async()=>{const r=await action({action:'enable_phone'});$('network-status').textContent=r.message;});

function askNote(title){$('note-title').textContent=title;$('note-input').value='';$('note-dialog').showModal();return new Promise(resolve=>$('note-dialog').addEventListener('close',()=>resolve($('note-dialog').returnValue==='ok'?$('note-input').value:null),{once:true}));}

function panel(id){document.querySelectorAll('.panel').forEach(e=>e.hidden=e.id!==id);if(id==='library')loadLibrary().catch(e=>notice(e.message,true));}

document.querySelectorAll('[data-panel]').forEach(b=>b.onclick=()=>panel(b.dataset.panel));

function context(){if(!state)throw Error('Choose a project first');return {project:state.project,project_name:state.name,version:state.version,region:$('region').value,kind:$('kind').value,stage:$('stage').value||null};}

async function refresh(){if(!state)return;const pid=state.project;const next=await read('/api/phase3?id='+pid);if(state.project!==pid||JSON.stringify(next)===JSON.stringify(state))return;state=next;render();}

async function choose(pid){if(!pid)return;if(recorder||recordingStarting||uploadBusy)throw Error('Finish this recording before switching projects');state=await read('/api/phase3?id='+pid);localStorage.setItem('design-project',pid);render();await lookup();await pending();}

function render(){for(const link of modelLinks)link.href=state.release_workspace?'/release?project='+state.project:state.family_workspace?'/families?project='+state.project:'/model';

 const latest=state.captures.find(c=>!c.detached&&!c.mime.startsWith('image/')),play=$('play-latest');play.hidden=!latest;if(latest){play.href='/api/recording?id='+encodeURIComponent(latest.id);play.setAttribute('aria-label','Play latest recording for '+state.name);}else{play.removeAttribute('href');}

 $('resume').textContent=state.name+' · saved version '+state.version.slice(0,8);$('checklist').replaceChildren(...state.checklist.map(t=>node('li',t)));

 const b=state.budget,used=b.spent_usd+b.reserved_usd;$('budget').textContent='$'+used.toFixed(2)+' of $20 committed';$('budget-bar').value=used;$('budget-detail').textContent='$'+b.spent_usd.toFixed(3)+' accounted · $'+b.reserved_usd.toFixed(3)+' reserved · $'+b.remaining_usd.toFixed(2)+' available'+(b.warning?' · '+b.warning+'% warning':'');

 $('ai-status').textContent=state.ai_connected?'Protected API key saved; calls use the spending gate.':'Connect AI on the PC to process speech and prepare AI proposals.';$('setup').hidden=!isDesktop;$('pair').hidden=!isDesktop||Boolean(document.getElementById('hosted-phone'));

 $('cost-records').replaceChildren(...b.calls.map(c=>node('p',c.model+' · '+c.status+' · $'+((c.charged??c.reserved)/1e6).toFixed(4))));

 const stage=$('stage').value;$('stage').replaceChildren(new Option('Current full design',''));for(const s of state.stages.filter(s=>s.base_version===state.version))$('stage').add(new Option('Minimum interface coupon '+s.id.slice(0,8),s.id));$('stage').value=stage;

 $('measurements').replaceChildren(...state.measurements.map(g=>{const div=node('div',g.dimension+' · '+g.region);div.className='observation'+(g.blocked?' blocked':'');div.append(node('p',g.blocked?g.reason:g.selected?'Selected: '+g.selected.value_mm+' mm ('+g.selected.source+')':'No confirmed value'));for(const m of g.observations){const p=node('p',m.value_mm+' mm · '+m.source+(m.seconds!=null?' · '+m.seconds.toFixed(1)+'s':'')+' · '+m.note);if(['typed','spoken'].includes(m.source)&&g.blocked)p.append(button('Use this measurement',async()=>{const note=await askNote('Confirm this value and area. Why is this correct?');if(note){await action({action:'resolve',project:state.project,version:state.version,selected:m.id,note,confirmed:true});await refresh();}}));div.append(p);}return div;}));

 $('work').replaceChildren(...state.work.filter((w,i,all)=>w.kind!=='capture'||w.status!=='ready'||!all.slice(0,i).some(n=>n.kind==='capture'&&n.status==='ready'&&JSON.parse(n.input).capture===JSON.parse(w.input).capture)).map(w=>{const div=node('div',w.kind+' · '+w.status);div.className='job';if(w.error)div.append(node('p',w.error));if(w.result){const r=JSON.parse(w.result);div.append(node('p',r.summary||r.explanation||r.message||''));if(r.subject)div.append(node('strong','Recorded object: '+r.subject),node('p','Evidence for review; not automatically applied to the current model.'));for(const m of r.measurements||[]){if(!m.contacts)continue;const card=node('section',m.value_mm+' mm - '+m.dimension);card.append(node('p',m.region),node('p',m.contacts),node('small',m.certainty==='visible'?'AI proposal - review before use':'Needs clarification'));const f=(r.frames||[]).find(f=>f.seconds===m.frame_seconds);if(f){const img=document.createElement('img');img.src='/api/evidence?id='+encodeURIComponent(f.evidence);img.alt='Caliper contacts at '+f.seconds+' seconds';img.style.maxWidth='100%';img.style.maxHeight='320px';card.append(img);}div.append(card);}if(r.question)div.append(node('strong',r.question));if(r.intent)div.append(button('Use this voice request',()=>{panel('design');$('intent').value=r.intent;notice('Review the spoken request and choose its area.');}));if(r.job){const a=node('a','Review model proposal');a.href='/model';div.append(a);}}if(['running','queued'].includes(w.status))div.append(button('Cancel processing',async()=>{await action({action:'cancel_work',id:w.id});await refresh();}));return div;}));

 $('recordings').replaceChildren(...state.captures.map(c=>{const div=node('div',c.name+(c.detached?' · detached (original retained)':''));div.className='recording';div.append(node('small','Saved to '+state.name+' · version '+c.version_id.slice(0,8)));if(!c.detached){const a=node('a',c.mime.startsWith('image/')?'View photo':'Play original');a.href='/api/recording?id='+c.id+(c.mime.startsWith('image/')?'&preview=1':'');a.target='_blank';div.append(document.createElement('br'),a);const frames=node('div','');frames.className='frames';for(const e of c.evidence.filter(e=>e.kind==='frame').filter(e=>{const latest=state.work.find(w=>w.kind==='capture'&&w.status==='ready'&&JSON.parse(w.input).capture===c.id);return !latest||(JSON.parse(latest.result).frames||[]).some(f=>f.evidence===e.id);})){const f=node('figure',''),img=document.createElement('img');img.src='/api/evidence?id='+e.id;img.alt='Recording at '+e.seconds.toFixed(1)+' seconds';f.append(img,node('figcaption',e.seconds.toFixed(1)+'s'));frames.append(f);}div.append(frames);for(const e of c.evidence.filter(e=>['transcript','alignment','analysis'].includes(e.kind))){const detail=node('details','');detail.append(node('summary',e.kind));detail.ontoggle=async()=>{if(detail.open&&detail.children.length===1){try{const data=await read('/api/evidence?id='+e.id);detail.append(node('pre',JSON.stringify(data,null,2)));}catch(err){detail.append(node('p',err.message));}}};div.append(detail);}div.append(button('Process recording',async()=>{await action({action:'process',capture:c.id});await refresh();}),button('Undo attachment',async()=>{await action({action:'detach',id:c.id});await refresh();}));}return div;}));

}

// IndexedDB preserves the recording through page reloads until server acknowledgement.

const dbPromise=new Promise((resolve,reject)=>{const req=indexedDB.open('design-capture',1);req.onupgradeneeded=()=>req.result.createObjectStore('pending',{keyPath:'id'});req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(Error('Local recording storage unavailable'));});

async function dbOp(mode,fn){const db=await dbPromise;return new Promise((resolve,reject)=>{const tx=db.transaction('pending',mode),req=fn(tx.objectStore('pending'));tx.oncomplete=()=>resolve(req.result);tx.onerror=()=>reject(tx.error);});}

async function pending(){const rows=await dbOp('readonly',s=>s.getAll());$('pending').replaceChildren(...rows.map(r=>{const p=node('p','Unfinished upload: '+r.name);p.append(button('Resume upload',()=>upload(r)));return p;}));}

async function saveRecording(blob,ctx){if(!blob.size)throw Error('Recording is empty');if(blob.size>100*1024*1024)throw Error('Recording exceeds 100 MB; choose a shorter recording');const row={...ctx,id:newId(),name:ctx.project_name+' · '+new Date().toLocaleString(),mime:blob.type||'video/mp4',total:blob.size,blob};await dbOp('readwrite',s=>s.put(row));await upload(row);}

async function upload(row){if(uploadBusy)throw Error('An upload is already in progress');uploadBusy=true;$('project').disabled=true;try{let status=await action({action:'upload_begin',...row,blob:undefined});while(status.offset<row.total){const part=row.blob.slice(status.offset,status.offset+1024*1024);const r=await fetch('/api/chunk?id='+row.id+'&offset='+status.offset,{method:'POST',headers:{'X-Design-Session':token,'Content-Type':'application/octet-stream'},body:part});const d=await r.json();if(!r.ok)throw Error(d.error);status=d;$('upload-status').textContent='Uploading '+Math.round(status.offset/row.total*100)+'% — keep this page open';}const done=await action({action:'upload_finish',id:row.id});lastCapture=done.capture.id;await dbOp('readwrite',s=>s.delete(row.id));$('upload-status').textContent='Safely saved to the recording’s original project. Processing continues on the PC.';$('undo').hidden=false;notice('Recording saved. You can return to the model while processing continues.');await refresh();await pending();}catch(e){$('upload-status').textContent='Upload paused. Recording remains on this device; choose Resume upload.';await pending();throw e;}finally{uploadBusy=false;$('project').disabled=false;}}

async function startRecord(audioOnly=false){if(recorder||recordingStarting)throw Error('A recording is already running');recordingContext=context();recordingStarting=true;$('project').disabled=true;if(audioOnly)recordingContext.kind='voice';try{stream=await navigator.mediaDevices.getUserMedia({audio:true,video:audioOnly?false:{facingMode:{ideal:'environment'},width:{ideal:1280}}});}catch(e){$('project').disabled=false;throw e;}finally{recordingStarting=false;}recorded=[];const types=audioOnly?['audio/mp4','audio/webm;codecs=opus','audio/webm']:['video/mp4','video/webm;codecs=vp8,opus','video/webm'];const mimeType=types.find(t=>MediaRecorder.isTypeSupported(t));recorder=new MediaRecorder(stream,mimeType?{mimeType}:{});const activeRecorder=recorder;recorder.ondataavailable=e=>{if(e.data.size)recorded.push(e.data);};recorder.onstop=async()=>{clearTimeout(stopTimer);stream.getTracks().forEach(t=>t.stop());$('camera').hidden=true;$('finish').hidden=true;$('record').hidden=false;$('project').disabled=false;recorder=null;try{await saveRecording(new Blob(recorded,{type:activeRecorder.mimeType}),recordingContext);}catch(e){notice(e.message,true);}};recorder.start(1000);$('camera').srcObject=stream;$('camera').hidden=audioOnly;if(!audioOnly)await $('camera').play();$('finish').hidden=false;$('record').hidden=true;$('project').disabled=true;let elapsed=0;stopTimer=setInterval(()=>{elapsed++;$('guide').textContent=elapsed+'s · '+(elapsed<10?'Show the label':elapsed<25?'Show the left side and underside':'Show the calipers and name the measured area');if(elapsed>=175)recorder?.stop();},1000);}

bind('record',()=>startRecord());bind('voice',()=>startRecord(true));bind('finish',()=>recorder?.stop());bind('undo',async()=>{if(lastCapture){await action({action:'detach',id:lastCapture});$('undo').hidden=true;await refresh();}});

$('file').onchange=async()=>{try{const file=$('file').files[0];if(file)await saveRecording(file,context());}catch(e){notice(e.message,true);}finally{$('file').value='';}};

$('project').onchange=()=>choose($('project').value).catch(e=>notice(e.message,true));

$('measurement').onsubmit=async e=>{e.preventDefault();try{await action({action:'measure',project:state.project,version:state.version,dimension:$('dimension').value,region:$('measure-region').value,value_mm:Number($('value').value),note:$('measure-note').value,confirmed:true});await refresh();notice('Physical measurement saved.');}catch(err){notice(err.message,true);}};

bind('design-submit',async()=>{if(!$('design-region').value)throw Error('Select the intended area');await action({action:'ai_design',id:newId(),project:state.project,version:state.version,selection:{version:state.version,region:$('design-region').value},text:$('intent').value});notice('AI is preparing a proposal. Your saved geometry stays unchanged until approval.');await refresh();});

bind('continue',()=>{panel(state.measurements.some(g=>g.blocked)?'measure':'capture');notice(state.checklist[0]);});

bind('milestone',async()=>{const label=await askNote('Name this milestone');if(label){await action({action:'milestone',project:state.project,label});notice('Milestone saved.');}});

async function lookup(){const d=await read('/api/reference?id='+state.project);$('reference-status').textContent=d.message;$('references').replaceChildren(...d.links.map(l=>{const a=node('a',l.title);a.href=l.url;a.target='_blank';a.rel='noopener';const p=node('p','');p.append(a);return p;}));}

bind('skip',async()=>{await action({action:'lookup_skip',project:state.project,version:state.version});$('lookup').hidden=true;});

async function loadLibrary(){library=await read('/api/library');renderLibrary();}function renderLibrary(){const q=$('library-search').value.toLowerCase();$('library-list').replaceChildren(...library.filter(r=>r.source_name.toLowerCase().includes(q)).map(r=>node('p',r.source_name+' · '+r.source_format+' · '+r.classification)));}$('library-search').oninput=renderLibrary;

bind('pair',async()=>{const p=await action({action:'pairing'});$('pair-instructions').replaceChildren(node('p','One-time code: '+p.code),node('p','1. On home Wi-Fi, open Safari: '+p.certificate_url),node('p','2. Download the local phone certificate. In iPhone Settings → General → VPN & Device Management, install the downloaded profile.'),node('p','3. Settings → General → About → Certificate Trust Settings: enable trust for AI CAD Studio local phone access.'),node('p','4. Open '+p.url+' and enter the code above. Code expires in 10 minutes.'),node('p','Certificate fingerprint: '+p.fingerprint),node('p','Trust is restricted to this PC’s address. Do not bypass a browser security warning.'));$('pair-dialog').showModal();});bind('close-pair',()=>$('pair-dialog').close());

async function init(){const list=await read('/api/projects');$('project').replaceChildren(...list.map(p=>new Option(p.name,p.id)));const query=new URLSearchParams(location.search),saved=query.get('project')||localStorage.getItem('design-project'),chosen=list.find(p=>p.id===saved)||list[0];if(!chosen){notice('Create a project in Model & approvals first.');return;}$('project').value=chosen.id;await choose(chosen.id);const target=query.get('panel');if(['capture','measure','design','library'].includes(target))panel(target);if(target==='library'&&query.get('q')){$('library-search').value=query.get('q');await loadLibrary();}notice('Saved project resumed. Capture a part or continue from the checklist.');}

init().catch(e=>notice(e.message,true));setInterval(()=>{if(!document.hidden)refresh().catch(e=>notice(e.message,true));},5000);


$('photo').onclick=()=>$('quick-photo').click();
$('quick-photo').onchange=async()=>{try{const file=$('quick-photo').files[0];if(file)await saveRecording(file,context());}catch(e){notice(e.message,true);}finally{$('quick-photo').value='';}};
