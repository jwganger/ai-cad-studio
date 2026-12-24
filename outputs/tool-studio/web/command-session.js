// Own only this command job. Normal cancellation rejects; a committed mode
// transition keeps the preceding step but suppresses its next-command callback.
export function commandSession({submit,getState,refresh,decide,close,onError,onSettled=()=>{},wait=ms=>new Promise(r=>setTimeout(r,ms))}) {
 let active=null;
 async function monitor(run) {
  try {
   for(let i=0;i<600;i++) {
    await refresh();const state=getState();
    if(state.work?.id!==run.job)throw Error('The project changed while this command was running.');
    if(state.work.status==='failed')throw Error(state.work.error||'The command could not create a valid solid.');
    if(state.work.status==='ready'&&!state.proposal)throw Error('This command result was already handled elsewhere.');
    if(state.proposal){
     if(state.proposal.kind!=='manual'||state.proposal.base!==run.base)throw Error('A different preview is open.');
     await decide(run.cancelled&&!run.preserveOnCancel?'reject':'keep');
     active=null;if(!run.cancelled){if(run.onAccepted)await run.onAccepted();else close();}return;
    }
    await wait(500);
   }
   throw Error('The command is still processing. Its result will remain a preview for review.');
  }catch(error){active=null;onError(error);}finally{onSettled();}
 }
 return {
  async start({onAccepted,preserveOnCancel=false}={}){
   if(active)throw Error('Wait for the current command to finish.');
   const state=getState();if(state.proposal||['queued','running'].includes(state.work?.status))throw Error('Finish the current preview first.');
   const run={base:state.current,cancelled:false,onAccepted,preserveOnCancel};active=run;
   try{await submit();run.job=getState().work?.id;if(!run.job)throw Error('The command did not start.');void monitor(run);}
   catch(error){active=null;onSettled();throw error;}
  },
  cancel(){if(active)active.cancelled=true;},
  get active(){return !!active;}
 };
}
// Browser actions share a small undo stack for non-geometric items.
const browserPast=[],browserFuture=[];
let browserScope='',browserBusy=false;
const historyChanged=()=>document.dispatchEvent(new Event('studio-browser-history'));
export const browserHistory={
 scope(key){if(browserScope!==key){browserScope=key;browserPast.length=browserFuture.length=0;historyChanged();}},
 get canUndo(){return !browserBusy&&browserPast.length>0;},get canRedo(){return !browserBusy&&browserFuture.length>0;},
 async perform(undo,redo){await redo();browserPast.push({undo,redo});browserFuture.length=0;historyChanged();},
 async travel(direction){const from=direction==='undo'?browserPast:browserFuture,to=direction==='undo'?browserFuture:browserPast;if(!from.length||browserBusy)return false;browserBusy=true;const action=from.at(-1);try{await action[direction]();from.pop();to.push(action);return true;}finally{browserBusy=false;historyChanged();}}
};
let selectedBrowserRow=null,browserMenu=null;
function closeBrowserMenu(){browserMenu?.remove();browserMenu=null;}
document.addEventListener('pointerdown',e=>{if(!browserMenu?.contains(e.target))closeBrowserMenu();});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeBrowserMenu();if(e.key==='Delete'&&!e.target.closest('input,textarea,select,[contenteditable=true]')&&selectedBrowserRow?.isConnected&&document.activeElement?.closest('#cad-browser')){e.preventDefault();selectedBrowserRow.removeItem?.();}});
export function browserRow({kind,id,name,visible=true,onVisibility,onSelect,onRename,onDelete,actions=[],onError=console.error}){
 const row=document.createElement('div');row.className='studio-browser-row';row.dataset.kind=kind;row.dataset.itemId=id;row.tabIndex=0;row.setAttribute('aria-label',kind+' '+name);
 const run=fn=>Promise.resolve().then(fn).catch(onError);
 const select=()=>{document.querySelectorAll('.studio-browser-row.selected').forEach(r=>r.classList.remove('selected'));selectedBrowserRow=row;row.classList.add('selected');row.focus({preventScroll:true});document.dispatchEvent(new CustomEvent('studio-browser-selected',{detail:{kind,id}}));run(async()=>{if(!visible){await onVisibility?.(true);visible=true;eye.setAttribute('aria-pressed','true');eye.setAttribute('aria-label','Hide '+name);}onSelect?.();});};
 const eye=document.createElement('button');eye.className='studio-browser-eye';eye.type='button';eye.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path class="eye-slash" d="m3 3 18 18"/></svg>';eye.setAttribute('aria-label',(visible?'Hide ':'Show ')+name);eye.setAttribute('aria-pressed',String(visible));eye.onclick=e=>{e.stopPropagation();run(async()=>{await onVisibility?.(!visible);visible=!visible;eye.setAttribute('aria-pressed',String(visible));eye.setAttribute('aria-label',(visible?'Hide ':'Show ')+name);});};
 const label=document.createElement('span');label.className='studio-browser-name';label.textContent=name;row.append(eye,label);
 function rename(){closeBrowserMenu();const input=document.createElement('input');input.value=name;input.maxLength=100;input.setAttribute('aria-label','Rename '+name);label.replaceWith(input);input.focus();input.select();let done=false;const finish=async save=>{if(done)return;done=true;const value=input.value.trim();if(save&&value&&value!==name){try{await onRename(value);name=value;label.textContent=name;row.setAttribute('aria-label',kind+' '+name);eye.setAttribute('aria-label',(visible?'Hide ':'Show ')+name);}catch(e){onError(e);}}input.replaceWith(label);};input.onkeydown=e=>{e.stopPropagation();if(e.key==='Enter'){e.preventDefault();finish(true);}if(e.key==='Escape')finish(false);};input.onblur=()=>finish(true);}
 row.onclick=e=>{if(!e.target.closest('input,button'))select();};label.ondblclick=e=>{e.preventDefault();e.stopPropagation();rename();};
 row.removeItem=()=>run(onDelete);row.onkeydown=e=>{if(e.target!==row)return;if(e.key==='Enter'){e.preventDefault();select();}if(e.key==='F2'){e.preventDefault();rename();}};
 row.oncontextmenu=e=>{e.preventDefault();select();closeBrowserMenu();const menu=document.createElement('div');menu.className='studio-browser-menu';menu.setAttribute('role','menu');for(const action of [...actions,{label:'Rename',run:rename},{label:'Delete',run:onDelete}]){const b=document.createElement('button');b.type='button';b.textContent=action.label;b.setAttribute('role','menuitem');b.onclick=()=>{closeBrowserMenu();run(action.run);};menu.append(b);}document.body.append(menu);browserMenu=menu;menu.style.left=Math.min(e.clientX,innerWidth-menu.offsetWidth-8)+'px';menu.style.top=Math.min(e.clientY,innerHeight-menu.offsetHeight-8)+'px';};
 return row;
}
// Component ownership is project metadata; legacy geometry belongs to Component 1.
let componentState=()=>null;
export const activeComponent=()=>componentState()?.active_component||'component-1';
export const componentVisible=id=>(componentState()?.components||[]).find(c=>c.id===(id||'component-1'))?.visible!==false;
export function installComponents({browser,getState,save,onError}){
 componentState=getState;
 const root=document.createElement('div');root.className='studio-components';browser.append(root);
 const add=document.createElement('button');add.type='button';add.textContent='+ New Component';add.className='studio-new-component';root.append(add);
 const nodes=new Map();let signature='',working=false;
 const update=async(components,active)=>{if(working)return;working=true;try{await save(components,active);render();}catch(e){onError(e);}finally{working=false;}};
 add.onclick=()=>{const state=getState(),items=state.components||[{id:'component-1',name:'Component 1',visible:true}],id=crypto.randomUUID();let n=items.length+1;while(items.some(c=>c.name==='Component '+n))n++;update([...items,{id,name:'Component '+n,visible:true}],id);};
 function rename(id,label){const state=getState(),item=state.components.find(c=>c.id===id),input=document.createElement('input');input.value=item.name;input.maxLength=100;input.setAttribute('aria-label','Rename component '+item.name);label.replaceWith(input);input.focus();input.select();let done=false;const finish=async keep=>{if(done)return;done=true;const name=input.value.trim();input.replaceWith(label);if(keep&&name&&name!==item.name)await update(getState().components.map(c=>c.id===id?{...c,name}:c),activeComponent());};input.onkeydown=e=>{e.stopPropagation();if(e.key==='Enter'){e.preventDefault();finish(true);}if(e.key==='Escape')finish(false);};input.onblur=()=>finish(true);}
 const observer=new MutationObserver(()=>render());
 function render(){observer.disconnect();try{
  const state=getState();if(!state)return;const items=state.components||[{id:'component-1',name:'Component 1',visible:true}];
  add.disabled=!!state.proposal||['queued','running'].includes(state.work?.status);
  for(const item of items){let node=nodes.get(item.id);if(!node){const tree=document.createElement('details');tree.className='studio-component';tree.dataset.componentId=item.id;tree.open=true;const summary=document.createElement('summary'),eye=document.createElement('button'),name=document.createElement('span'),activate=document.createElement('button');eye.type=activate.type='button';eye.className='component-eye';eye.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';name.className='component-name';activate.className='component-activate';summary.append(eye,name,activate);tree.append(summary);const folders={};for(const [kind,title]of [['Body','Bodies'],['Sketch','Sketches'],['Construction','Construction']]){const folder=document.createElement('details');folder.open=true;const heading=document.createElement('summary');heading.textContent=title;const content=document.createElement('div');folder.append(heading,content);tree.append(folder);folders[kind]=content;}
   root.append(tree);node={tree,name,eye,activate,folders};nodes.set(item.id,node);
   name.ondblclick=e=>{e.preventDefault();e.stopPropagation();rename(item.id,name);};name.onclick=e=>e.preventDefault();
   activate.onclick=e=>{e.preventDefault();e.stopPropagation();update(getState().components.map(c=>c.id===item.id?{...c,visible:true}:c),item.id);};
   eye.onclick=e=>{e.preventDefault();e.stopPropagation();update(getState().components.map(c=>c.id===item.id?{...c,visible:!c.visible}:c),activeComponent());};
  }
  if(node.name.isConnected)node.name.textContent=item.name;node.eye.setAttribute('aria-label',(item.visible?'Hide ':'Show ')+item.name);node.eye.setAttribute('aria-pressed',String(item.visible));node.activate.textContent=state.active_component===item.id?'●':'○';node.activate.title=state.active_component===item.id?'Active component':'Activate '+item.name;node.activate.setAttribute('aria-label','Activate '+item.name);node.activate.setAttribute('aria-pressed',String(state.active_component===item.id));node.activate.disabled=node.eye.disabled=add.disabled;node.tree.classList.toggle('active',state.active_component===item.id);
  }
  for(const row of browser.querySelectorAll('.studio-browser-row')){const owner=nodes.get(row.dataset.componentId)||nodes.get(items[0].id),folder=owner?.folders[row.dataset.kind];if(folder&&row.parentElement!==folder)folder.append(row);}
  for(const source of browser.querySelectorAll('.cad-body-tree,.studio-sketch-tree,.construction-tree'))source.hidden=true;
  const next=JSON.stringify([items,state.active_component]);if(next!==signature){signature=next;document.dispatchEvent(new Event('studio-components-changed'));}
 }finally{observer.observe(browser,{childList:true,subtree:true});}}
 document.addEventListener('studio-components-state',render);render();return {render};
}
