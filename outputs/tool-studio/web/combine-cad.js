export function combineFields({form,field,el,button,ctx,op,bodyChoices,previewOperation}){
 let target=op.target||ctx.getSelectedFace()?.body||'',tools=new Set(op.tools||(op.tool?[op.tool]:[])),picking=target?'tools':'target';
 const targetInput=field('target','Target Body',target,'select',[['','Select target body'],...bodyChoices()]);
 const chooseTarget=button('Select target body',()=>{picking='target';ctx.selectFaces();status.textContent='Select one target body.';});form.append(chooseTarget);
 const toolsTitle=el('strong','Tool Bodies'),toolList=el('div',''),status=el('p','');toolList.setAttribute('aria-label','Selected tool bodies');
 form.append(toolsTitle,button('Select tool bodies',()=>{picking='tools';ctx.selectFaces();status.textContent='Select bodies to combine with the target.';}),toolList);
 const available=el('select','');available.setAttribute('aria-label','Add tool body');form.append(available);
 const mode=field('mode','Operation',op.mode||'join','select',[['join','Join'],['cut','Cut'],['intersect','Intersect']]);
 const keepLabel=el('label','Keep Tools'),keep=el('input','');keep.type='checkbox';keep.checked=op.keep_tool??(!!op.id&&!op.tools);keep.setAttribute('aria-label','Keep Tools');keepLabel.prepend(keep);form.append(keepLabel,status);
 let timer=null,version=0,running=false,closed=false;
 function parameters(){return {target,tools:[...tools],mode:mode.value,keep_tool:keep.checked};}
 function schedule(){if(closed)return;const request=++version;clearTimeout(timer);document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:parameters()}));if(closed||!target||!tools.size)return;timer=setTimeout(()=>buildPreview(request),250);}
 async function buildPreview(request){if(closed||request!==version)return;if(running){timer=setTimeout(()=>buildPreview(version),100);return;}running=true;status.textContent='Computing preview…';try{const result=await previewOperation(parameters());if(!closed&&request===version){document.dispatchEvent(new CustomEvent('studio-combine-preview',{detail:{...parameters(),view:result.view}}));status.textContent='Preview ready.';}}catch(error){if(!closed&&request===version)status.textContent=error.message;}finally{running=false;}}
 mode.addEventListener('change',schedule);keep.addEventListener('change',schedule);
 function paint(){
  tools.delete(target);toolList.replaceChildren();const choices=bodyChoices();
  targetInput.replaceChildren(new Option('Select target body',''));for(const [id,name] of choices)targetInput.append(new Option(name,id));targetInput.value=target;
  for(const id of tools){const row=el('div',''),name=choices.find(b=>b[0]===id)?.[1]||id;row.append(el('span',name),button('Remove '+name,()=>{tools.delete(id);paint();}));toolList.append(row);}
  toolsTitle.textContent='Tool Bodies · '+tools.size+' selected';available.replaceChildren(new Option('Add tool body',''));for(const [id,name] of choices)if(id!==target&&!tools.has(id))available.append(new Option(name,id));
  status.textContent=target?(tools.size?'Review the operation, then click OK.':'Select bodies to combine with the target.'):'Select one target body.';schedule();
 }
 targetInput.addEventListener('change',()=>{target=targetInput.value;picking=target?'tools':'target';paint();});
 available.onchange=()=>{if(available.value)tools.add(available.value);paint();};
 const selected=e=>{if(!picking||!e.detail?.body||document.querySelector('#cad-command-dock')?.hidden)return;const id=e.detail.body;if(picking==='target'){target=id;targetInput.value=id;picking='tools';}else if(id!==target){tools.has(id)?tools.delete(id):tools.add(id);}paint();};
 const close=()=>{picking=null;closed=true;++version;clearTimeout(timer);document.dispatchEvent(new Event('studio-combine-close'));};document.addEventListener('cad-body-picked',selected);document.addEventListener('face-extrude-close',close);ctx.selectFaces();for(const child of form.children)child.style.gridColumn='1 / -1';keepLabel.style.display='flex';keepLabel.style.alignItems='center';keepLabel.style.gap='8px';keep.style.width='auto';paint();
 return {serialize(){if(!target)throw Error('Select a target body');if(!tools.size)throw Error('Select at least one tool body');return {target,tools:[...tools],keep_tool:keep.checked};},dispose(){close();document.removeEventListener('cad-body-picked',selected);document.removeEventListener('face-extrude-close',close);},refresh:paint};
}
