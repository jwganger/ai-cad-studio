import {installSliceMode} from '/slice-mode.js';
import {installVoice} from '/voice-cad.js';
import {installComponents} from '/command-session.js';
import {installMovementIncrements} from '/movement-increments.js';
// Desktop CAD layout. Existing command handlers and project storage remain authoritative.
const defaultUnitsKey='studio-default-length-unit';
const projectUnitsKey=id=>'studio-length-unit:'+id;
export function lengthUnit(id){return (localStorage.getItem(projectUnitsKey(id))||localStorage.getItem(defaultUnitsKey))==='in'?'in':'mm';}
export function unitControls(id){
 const row=document.createElement('div');row.className='document-unit-controls';
 const label=document.createElement('label');label.textContent='Units ';
 const select=document.createElement('select');select.add(new Option('Millimeters (mm)','mm'));select.add(new Option('Inches (in)','in'));
 select.value=lengthUnit(id);
 if(id)localStorage.setItem(projectUnitsKey(id),select.value);
 const saveDefault=document.createElement('button');saveDefault.type='button';
 const sync=()=>{saveDefault.disabled=(localStorage.getItem(defaultUnitsKey)||'mm')===select.value;saveDefault.textContent=saveDefault.disabled?'Default for new designs':'Set as default';};
 select.onchange=()=>{if(id){localStorage.setItem(projectUnitsKey(id),select.value);document.dispatchEvent(new Event('studio-units-changed'));}sync();};
 saveDefault.onclick=()=>{localStorage.setItem(defaultUnitsKey,select.value);sync();};
 sync();label.append(select);row.append(label,saveDefault);return {row,select};
}
export function installCADShell(ctx){
 const {$,el,button,manual,getState}=ctx;
 document.body.classList.add('cad-desktop');
 const svgPaths={motion:'M4 13a9 9 0 1 0 18 0a9 9 0 1 0-18 0M11 8l7 5-7 5z',construct:'M3 7l7-4v17l-7 4zM14 7l7-4v17l-7 4z',sketch:'M4 20h16M5 15l9-9 4 4-9 9H5zM14 6l2-2 4 4-2 2',extrude:'M4 12l8-4 8 4v8l-8 4-8-4zM12 8V1m-3 3l3-3 3 3M4 12l8 4 8-4m-8 4v8',revolve:'M5 5v15h7V5zM16 5c8 3 8 12 0 15m0-4v4h4',loft:'M7 3h10l4 18H3zM7 3l5 3 5-3M3 21l9-4 9 4',text:'M3 5h18M12 5v16M8 21h8',fillet:'M4 21V4h17M4 15a11 11 0 0 1 11-11',chamfer:'M4 21V4h17M4 14L14 4',combine:'M3 5h12v12H3zM9 11h12v12H9z',move:'M12 2v20M2 12h20M9 5l3-3 3 3M9 19l3 3 3-3M5 9l-3 3 3 3M19 9l3 3-3 3',mirror:'M12 2v22M3 7h5v12H3zM16 7h5v12h-5z',pattern:'M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM15 15h6v6h-6z',folder:'M2 7h8l2-3h10v17H2z',measure:'M3 18L18 3l5 5L8 23zM8 13l3 3m1-7l3 3m1-7l3 3',view:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0',save:'M4 3h14l3 3v16H3V3zM7 3v7h10V3M7 22v-8h10v8',export:'M4 15v7h16v-7M12 17V2M7 7l5-5 5 5',chat:'M3 4h18v14H9l-6 4z',cube:'M3 7l9-5 9 5v12l-9 5-9-5zM3 7l9 5 9-5M12 12v12',search:'M16 16l7 7M18 10a8 8 0 1 1-16 0a8 8 0 1 1 16 0'};
 function icon(name){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 26 26');svg.setAttribute('aria-hidden','true');const p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d',svgPaths[name]||svgPaths.cube);svg.append(p);return svg;}
 function command(label,name,fn){const b=button(label,fn);b.className='cad-command';b.prepend(icon(name));b.title=label;return b;}
 const shell=el('div','');shell.id='cad-shell';$('workspace').prepend(shell);
 const appbar=el('div','');appbar.className='cad-appbar';const home=el('a','AI');home.href='/';home.className='cad-brand';home.title='AI CAD Studio home';appbar.append(home);
 const project=el('div','');project.className='cad-document';appbar.append(project);
 const quick=el('div','');quick.className='cad-quick';quick.append(manual.ui.undo,manual.ui.redo,button('Save to library',ctx.openLibrarySave),button('Export',ctx.openExportDialog));appbar.append(quick);
 const newLink=el('a','＋ New design');newLink.href='/tool';const library=el('a','▦ Projects');library.href='/tool';appbar.append(newLink,library);shell.append(appbar);
 const ribbon=el('div','');ribbon.className='cad-ribbon';const tabs=el('div','');tabs.className='cad-ribbon-tabs';tabs.setAttribute('aria-label','Design workspace');ribbon.append(tabs);const groups=el('div','');groups.className='cad-groups';ribbon.append(groups);shell.append(ribbon);
 const workspaceName=el('strong','DESIGN');workspaceName.className='cad-workspace-name';tabs.append(workspaceName);
 const browser=el('aside','');browser.id='cad-browser';browser.setAttribute('aria-label','Model browser');shell.append(browser);const browTitle=el('div','');browTitle.className='cad-panel-title';browTitle.append(el('strong','BROWSER'),button('«',()=>{document.body.classList.toggle('cad-browser-collapsed');}));browser.append(browTitle);
 const treeTitle=el('div','');treeTitle.className='cad-tree-root';browser.append(treeTitle);
 const settings=el('details','');settings.append(el('summary','Document settings'),unitControls(getState().id).row);browser.append(settings);
 const namedViews=el('details','');namedViews.append(el('summary','Named views'));for(const [value,label] of [['perspective','Home'],['top','Top'],['front','Front'],['right','Right'],['back','Back'],['left','Left'],['bottom','Bottom']])namedViews.append(button(label,()=>{ $('view-angle').value=value;$('view-angle').dispatchEvent(new Event('change'));}));browser.append(namedViews);
 const origin=el('details',''),originSummary=el('summary','Origin'),originShow=el('input','');originShow.type='checkbox';originShow.setAttribute('aria-label','Show Origin');originShow.onclick=e=>e.stopPropagation();originSummary.prepend(originShow);origin.append(originSummary);
 const originRows=[];function syncOrigin(){for(const {row,show} of originRows){row.classList.toggle('cad-origin-parent-hidden',!originShow.checked);document.dispatchEvent(new CustomEvent('cad-origin-visibility',{detail:{id:show.dataset.originVisibility,visible:originShow.checked&&show.checked}}));}}
 originShow.onchange=syncOrigin;
 const gridLabel=el('label','Ground grid'),grid=el('input','');grid.type='checkbox';grid.checked=true;grid.dataset.groundGrid='';grid.onchange=()=>ctx.grid(grid.checked);gridLabel.prepend(grid);origin.append(gridLabel,el('p','X · red   Y · green   Z · blue'));
 for(const id of ['O','X','Y','Z','XY','XZ','YZ']){const row=el('div','');row.className='cad-origin-row cad-origin-parent-hidden';row.style.display='flex';row.style.alignItems='center';const show=el('input','');show.type='checkbox';show.checked=true;show.dataset.originVisibility=id;show.setAttribute('aria-label','Show origin '+id);show.onchange=syncOrigin;const select=button(id,()=>{for(const b of origin.querySelectorAll('[data-origin]'))b.setAttribute('aria-pressed',String(b.dataset.origin===id));document.dispatchEvent(new CustomEvent('cad-origin-selected',{detail:{id}}));});select.dataset.origin=id;select.setAttribute('aria-label','Select origin '+id);row.append(show,select);origin.append(row);originRows.push({row,show});}browser.append(origin);ctx.grid(true);

 browser.append(manual.ui.inspector);manual.ui.inspector.querySelector('summary').textContent='Bodies';manual.ui.inspector.classList.add('cad-body-tree');
 const batteryTree=el('div','');batteryTree.className='cad-battery-tree';browser.append(batteryTree);const visibility=el('div','');visibility.className='cad-visibility';browser.append(visibility);if(getState().target_tool)for(const id of ['target-visible','hanger-visible'])if($(id))visibility.append($(id).closest('label'));
 const drawer=el('aside','');drawer.id='cad-project-drawer';drawer.hidden=true;const drawerHead=el('div','');drawerHead.className='cad-panel-title';const drawerTitle=el('strong','Project');drawerHead.append(drawerTitle,button('×',()=>{drawer.hidden=true;document.body.classList.remove('cad-project-open');}));drawer.append(drawerHead);const oldControls=document.querySelector('aside.controls');drawer.append(oldControls);shell.append(drawer);
 const referenceSection=$('photo-wrap').closest('section.card');drawer.append(referenceSection);referenceSection.hidden=true;oldControls.querySelector('[data-panel=review]').append($('revision-status'),$('unknowns'));const recover=document.querySelector('.model-card>details');if(recover)oldControls.querySelector('[data-panel=review]').append(recover);
 manual.listSketches();
 const dock=el('aside','');dock.id='cad-command-dock';dock.hidden=true;const dockHead=el('div','');dockHead.className='cad-panel-title';const dockTitle=el('strong','Command');dockHead.append(dockTitle,button('×',closeCommand));dock.append(dockHead);shell.append(dock);
 dock.append(manual.ui.panel);manual.ui.panel.open=true;
 const assembly=$('studio-workbar');const holderUndo=$('holder-gizmo-undo'),holderRedo=$('holder-gizmo-redo'),holderSave=$('holder-gizmo-save');if(assembly){for(const b of [holderUndo,holderRedo,holderSave]){b.hidden=true;quick.append(b);}holderSave.textContent='Save placement';}if(assembly){assembly.classList.add('cad-assembly-controls');dock.append(assembly);assembly.hidden=true;}
 function closeCommand(){voiceCommand=null;document.dispatchEvent(new Event('studio-command-cancel'));document.dispatchEvent(new Event('face-extrude-close'));dock.hidden=true;document.body.classList.remove('cad-command-open');ctx.navigation('select');}
 document.addEventListener('studio-manual-close',closeCommand);
 let voiceCommand=null;
 function openCommand(type){voiceCommand=type;ctx.navigation('select');manual.prepareCommand?.(type);document.dispatchEvent(new Event('studio-command-cancel'));document.dispatchEvent(new Event('studio-construction-close'));drawer.hidden=true;document.body.classList.remove('cad-project-open');manual.ui.panel.hidden=false;if(assembly)assembly.hidden=true;dock.hidden=false;document.body.classList.add('cad-command-open');manual.command(type);}
 document.addEventListener('cad-command',e=>{drawer.hidden=true;document.body.classList.remove('cad-project-open');dockTitle.textContent=e.detail;manual.ui.panel.hidden=false;if(assembly)assembly.hidden=true;dock.hidden=false;document.body.classList.add('cad-command-open');});
 function openMeasure(){closeCommand();document.dispatchEvent(new Event('studio-construction-close'));drawer.hidden=true;manual.ui.panel.hidden=true;if(assembly)assembly.hidden=true;dockTitle.textContent='Measure';dock.hidden=false;document.body.classList.add('cad-command-open');document.dispatchEvent(new CustomEvent('studio-measure-open',{detail:{dock}}));}
 function openAssembly(name){document.dispatchEvent(new Event('studio-construction-close'));if(!assembly)return;drawer.hidden=true;document.body.classList.remove('cad-project-open');manual.ui.panel.hidden=true;assembly.hidden=false;dock.hidden=false;document.body.classList.add('cad-command-open');dockTitle.textContent='Assembly · '+name;assembly.querySelector('[data-workpanel="'+name+'"]').click();}
 function openDrawer(name){drawer.classList.toggle('cad-photo-compare',name==='compare');closeCommand();drawerTitle.textContent=name==='sources'?'Sources & references':name==='review'?'Save & export':name==='ai'?'Studio AI':'Build & correct';drawer.hidden=false;document.body.classList.add('cad-project-open');for(const p of oldControls.children)p.hidden=true;referenceSection.hidden=name!=='sources';const target=name==='ai'?oldControls.querySelector('.studio-chat'):oldControls.querySelector('[data-panel="'+name+'"]');if(target)target.hidden=false;if(name==='ai')for(const id of ['demo-card','holder-design-report','adapt-report'])if($(id))$(id).hidden=false;}
 const actions=[
 ['Create','Sketch','sketch',()=>openCommand('sketch'),'solid'],['Create','Extrude','extrude',()=>openCommand('extrude'),'solid'],['Create','Revolve','revolve',()=>openCommand('revolve'),'solid'],['Create','Loft','loft',()=>openCommand('loft'),'solid'],['Create','Text','text',()=>openCommand('text'),'solid'],
 ['Modify','Fillet','fillet',()=>openCommand('fillet'),'solid'],['Modify','Chamfer','chamfer',()=>openCommand('chamfer'),'solid'],['Modify','Connect','loft',()=>openCommand('connect'),'solid'],['Modify','Combine','combine',()=>openCommand('combine'),'solid'],['Modify','Move / Copy','move',()=>openCommand('move'),'solid'],
 ['Inspect','Measure','measure',()=>openMeasure(),'solid'],
 ...['solid','review','assemble'].map(tab=>['Inspect','Design checks','measure',()=>{closeCommand();ctx.designChecks();},tab]),
 ['Modify','Parameters','measure',()=>manual.openParameters(),'solid'],
 ['Pattern','Mirror','mirror',()=>openCommand('mirror'),'solid'],['Pattern','Pattern','pattern',()=>openCommand('pattern'),'solid'],
 ['Construct','Construct ▾','construct',()=>document.dispatchEvent(new Event('studio-open-construct')),'solid'],
 ['Bodies','Move body','move',()=>openCommand('move'),'assemble'],['Bodies','Mirror body','mirror',()=>openCommand('mirror'),'assemble'],['Bodies','Pattern bodies','pattern',()=>openCommand('pattern'),'assemble'],
 ['References','Import / photos','folder',()=>openDrawer('sources'),'references'],['References','Compare','view',()=>{openDrawer('sources');drawer.classList.add('cad-photo-compare');oldControls.querySelector('[data-panel=sources]').hidden=true;drawerTitle.textContent='Compare references';},'references'],['References','AI & corrections','chat',()=>openDrawer('build'),'references'],
 ['Review','Measure','measure',()=>openMeasure(),'review'],['Review','Save & export','export',()=>openDrawer('review'),'review'],['Review','Studio AI','chat',()=>openDrawer('ai'),'review']
 ];
 if(assembly)for(const [label,type] of [['Move holder','move'],['Rotate holder','rotate'],['Mate faces','mate'],['Fit / settings','settings'],['Visibility','view'],['Adapt holder','adapt']])actions.push(['Assembly',label,type==='mate'?'combine':type==='settings'?'measure':'move',()=>openAssembly(type),'assemble']);
 const workspaceTabKey='studio-workspace-tab:'+getState().id;
 const motionGroup=el('div','');
 motionGroup.className='cad-tool-group';
 const motionItems=el('div','');
 motionItems.className='cad-tool-items';
 motionGroup.append(motionItems,el('span','MOTION'));
 function mountMotion(panel){
  const trigger=command('Playback \u25be','motion',()=>{});
  trigger.type='button';
  trigger.onclick=null;
  trigger.popoverTargetElement=panel;
  motionItems.replaceChildren(trigger);
  if(tabs.querySelector('[data-cad-tab="solid"][aria-selected="true"]'))groups.append(motionGroup);
  panel.addEventListener('beforetoggle',event=>{
   if(event.newState!=='open')return;
   const rect=trigger.getBoundingClientRect();
   panel.style.left=Math.max(8,Math.min(rect.left,innerWidth-348))+'px';
   panel.style.top=rect.bottom+5+'px';
  });
  return ()=>{
   if(motionItems.firstChild===trigger){motionItems.replaceChildren();motionGroup.remove();}
  };
 }
 function switchTab(value){sessionStorage.setItem(workspaceTabKey,value);const assemblyMode=value==='assemble'&&!!assembly;manual.ui.undo.hidden=manual.ui.redo.hidden=assemblyMode;if(assembly)for(const b of [holderUndo,holderRedo,holderSave])b.hidden=!assemblyMode;for(const b of tabs.querySelectorAll('button[data-cad-tab]'))b.setAttribute('aria-selected',String(b.dataset.cadTab===value));groups.replaceChildren();let previous=null,groupNode;for(const [group,label,name,fn,tab] of actions){if(tab!==value)continue;if(group!==previous){groupNode=el('div','');groupNode.className='cad-tool-group';const items=el('div','');items.className='cad-tool-items';groupNode.append(items,el('span',group.toUpperCase()));groups.append(groupNode);previous=group;}groupNode.firstChild.append(command(label,name,fn));}
  if(value==='solid'&&motionItems.childElementCount)groups.append(motionGroup);
 }
 for(const [value,label] of [['solid','SOLID'],['assemble','ASSEMBLE'],['references','REFERENCES'],['review','REVIEW']]){const b=button(label,()=>switchTab(value));b.dataset.cadTab=value;b.setAttribute('role','tab');tabs.append(b);}tabs.append(button('⌕ Search commands',()=>{search.hidden=false;searchInput.focus();}),button('Studio AI',()=>openDrawer('ai')));const savedTab=sessionStorage.getItem(workspaceTabKey);switchTab(['solid','assemble','references','review'].includes(savedTab)?savedTab:assembly?'assemble':'solid');
 const sliceMode=installSliceMode(ctx,quick);
 if(new URLSearchParams(location.search).get("mode")==="slice")setTimeout(sliceMode.open,0);
 installVoice({sliceMode,host:quick,manual,getState,open:openCommand,currentCommand:()=>voiceCommand,close:closeCommand,measure:openMeasure,keep:()=>manual.ui.keep.click(),reject:()=>manual.ui.reject.click(),unit:()=>lengthUnit(getState().id),view:value=>{$('view-angle').value=value;$('view-angle').dispatchEvent(new Event('change'));},fit:()=>$('fit').click()});
 const previewbar=el('div','');previewbar.className='cad-preview-actions';previewbar.append(manual.ui.keep,manual.ui.reject);groups.after(previewbar);
 const navigation=el('div','');navigation.id='cad-navigation';navigation.setAttribute('aria-label','Viewport navigation');for(const [name,label] of [['select','Select'],['orbit','Orbit'],['pan','Pan']]){const b=button(label,()=>{ctx.navigation(name);for(const n of navigation.querySelectorAll('[data-nav]'))n.setAttribute('aria-pressed',String(n===b));});b.dataset.nav=name;b.setAttribute('aria-pressed',String(name==='select'));navigation.append(b);}navigation.append(button('Fit',()=>$('fit').click()),button('Home',()=>$('cube-home').click()));navigation.append($('view-angle').closest('label'),$('selection-mode').closest('label'));const comparePreview=el('span','');comparePreview.className='cad-preview-switch';$('show-current').textContent='Current';$('show-preview').textContent='Preview';comparePreview.append($('show-current'),$('show-preview'));navigation.append(comparePreview);shell.append(navigation);installMovementIncrements({navigation,gridInput:grid});ctx.navigation('select');
 const timeline=el('footer','');timeline.id='cad-timeline';const tlTitle=el('div','');tlTitle.className='cad-timeline-title';tlTitle.append(el('strong','DESIGN HISTORY'),el('small','Click to select · Double-click to edit · Delete to remove'));timeline.append(tlTitle);const track=el('div','');track.className='cad-timeline-track';timeline.append(track);shell.append(timeline);
 const featureMenu=el('div','');featureMenu.id='cad-feature-menu';featureMenu.hidden=true;timeline.append(featureMenu);
 let selectedFeature=null;
 const selectFeature=(id,b)=>{selectedFeature=id;for(const f of track.children){f.classList.toggle('selected',f===b);f.setAttribute('aria-pressed',String(f===b));}b.focus();};
 const deleteSelected=async()=>{if(!selectedFeature)return;featureMenu.hidden=true;await manual.deleteFeature(selectedFeature);};
 track.addEventListener('keydown',e=>{if(e.key==='Delete'&&selectedFeature){e.preventDefault();e.stopPropagation();deleteSelected().catch(error=>ctx.notice(error.message,true));}});
 function sync(){const state=getState();project.textContent=state.identity.name;treeTitle.textContent='▾ ◇ '+state.identity.name;track.replaceChildren();const ops=manual.getOperations();for(const [i,op] of ops.entries()){const b=command((i+1)+'. '+op.name,op.type,()=>{selectFeature(op.id,b);});b.className='cad-feature'+(op.suppressed?' suppressed':'')+(selectedFeature===op.id?' selected':'');b.setAttribute('aria-pressed',String(selectedFeature===op.id));b.ondblclick=()=>manual.edit(op.id);const caption=el('span',String(i+1));b.replaceChildren(icon(op.type),caption);b.title=(i+1)+'. '+op.name+' · click to select; double-click to edit; Delete to remove';b.setAttribute('aria-label','Select feature '+(i+1)+': '+op.name);b.disabled=!!state.proposal||['queued','running'].includes(state.work?.status);b.oncontextmenu=e=>{e.preventDefault();selectFeature(op.id,b);featureMenu.replaceChildren(el('strong',op.name),button('Edit',()=>{manual.edit(op.id);featureMenu.hidden=true;}),button(op.suppressed?'Enable':'Suppress',()=>{manual.featureAction(op.id,1);featureMenu.hidden=true;}),button('Delete',deleteSelected));featureMenu.hidden=false;};track.append(b);}if(!ops.length)track.append(el('p',state.current?'Imported base · new features will appear here':'Start a sketch or an extrusion to create your first feature.'));previewbar.hidden=comparePreview.hidden=!state.proposal;batteryTree.replaceChildren();if(state.target_tool)batteryTree.append(el('p','🔒 '+state.target_tool.name));}
 new MutationObserver(sync).observe(manual.ui.history,{childList:true});sync();
 const search=el('div','');search.id='cad-search';search.hidden=true;search.setAttribute('role','dialog');search.setAttribute('aria-label','Command search');const searchTop=el('div','');searchTop.className='cad-panel-title';searchTop.append(el('strong','Search commands'),button('×',()=>search.hidden=true));const searchInput=el('input','');searchInput.type='search';searchInput.placeholder='Search a command…';searchInput.setAttribute('aria-label','Search a command');const results=el('div','');search.append(searchTop,searchInput,results);shell.append(search);function searchResults(){results.replaceChildren();for(const [,label,name,fn] of actions.filter(a=>a[1].toLowerCase().includes(searchInput.value.toLowerCase())))results.append(command(label,name,()=>{search.hidden=true;fn();}));}searchInput.oninput=searchResults;searchResults();
 // Undo must reach the active toolbar even when a viewer control owns focus.
 for(const [control,keys]of [[manual.ui.undo,'Control+z Meta+z'],[manual.ui.redo,'Control+y Control+Shift+z Meta+Shift+z'],[holderUndo,'Control+z Meta+z'],[holderRedo,'Control+y Control+Shift+z Meta+Shift+z']])if(control){control.setAttribute('aria-keyshortcuts',keys);control.title=control===manual.ui.undo||control===holderUndo?'Undo (Ctrl+Z)':'Redo (Ctrl+Y or Ctrl+Shift+Z)';}
 document.addEventListener('keydown',e=>{
  if(!(e.ctrlKey||e.metaKey)||e.altKey||!['z','y'].includes(e.key.toLowerCase()))return;
  const target=e.target,editing=target instanceof Element&&(target.isContentEditable||target.closest('textarea')||target.matches('input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=button]):not([type=submit])'));
  const sketch=document.querySelector('.studio-sketch-dialog');
  if(sketch&&(!editing||target.closest('.line-dimensions')||!target.getClientRects().length)){e.preventDefault();e.stopImmediatePropagation();if(!e.repeat)(e.key.toLowerCase()==='y'||e.shiftKey?sketch.redoSketch:sketch.undoSketch)?.();return;}
  if(editing&&target.getClientRects().length&&!target.disabled&&!target.readOnly)return;
  e.preventDefault();e.stopImmediatePropagation();if(e.repeat)return;
  const redo=e.key.toLowerCase()==='y'||e.shiftKey,assemblyMode=tabs.querySelector('[data-cad-tab="assemble"]')?.getAttribute('aria-selected')==='true';
  const control=assemblyMode&&holderUndo?(redo?holderRedo:holderUndo):(redo?manual.ui.redo:manual.ui.undo);
  if(control&&!control.disabled)control.click();
 },true);
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){search.hidden=true;drawer.hidden=true;document.body.classList.remove('cad-project-open');featureMenu.hidden=true;closeCommand();return;}if(e.target.closest('input,textarea,select')||e.altKey)return;if(e.ctrlKey||e.metaKey)return;const key=e.key.toLowerCase();if(['e','f','m','s'].includes(key)){e.preventDefault();if(key==='s'){search.hidden=false;searchInput.focus();}else openCommand({e:'extrude',f:'fillet',m:'move'}[key]);}});
 document.addEventListener('pointerdown',e=>{if(!featureMenu.contains(e.target))featureMenu.hidden=true;});
 const status=el('div','');status.id='cad-status';status.append($('notice'),el('span','Wheel: zoom · Middle drag: pan · Shift + middle: orbit'));shell.append(status);
 const components=installComponents({browser,getState,save:ctx.saveComponents,onError:e=>ctx.notice(e.message,true)});
 return {sync,openCommand,mountMotion};
}
