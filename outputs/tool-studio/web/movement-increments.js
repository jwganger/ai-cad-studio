const key='studio-movement-increments-v1';
const defaults={enabled:true,mode:'adaptive',linear:5,rotation:5};
let settings={...defaults};
try{const saved=JSON.parse(localStorage.getItem(key));if(saved&&typeof saved.enabled==='boolean'&&['adaptive','fixed'].includes(saved.mode)&&saved.linear>0&&Number.isFinite(saved.linear)&&saved.rotation>0&&Number.isFinite(saved.rotation))settings={...defaults,...saved};}catch{}
export function movementStep(kind,pixelsPerUnit=1){
 if(!settings.enabled)return 0;
 if(settings.mode==='fixed')return settings[kind];
 if(kind==='rotation')return 5;
 // Camera-dependent 1/5 decade steps; native transition thresholds remain under comparison.
 const desired=20/Math.max(.000001,pixelsPerUnit),decade=10**Math.floor(Math.log10(desired));
 return [decade,5*decade,10*decade].reduce((best,value)=>Math.abs(Math.log(value/desired))<Math.abs(Math.log(best/desired))?value:best);
}
export function installMovementIncrements({navigation,gridInput}){
 const wrap=document.createElement('div');wrap.className='cad-increment-menu';
 const toggle=document.createElement('button');toggle.type='button';toggle.textContent='Grid and Snaps';toggle.setAttribute('aria-expanded','false');
 const menu=document.createElement('div');menu.className='cad-increment-popover';menu.hidden=true;
 const gridLabel=document.createElement('label'),grid=document.createElement('input');grid.type='checkbox';grid.checked=gridInput.checked;gridLabel.append(grid,'Layout Grid');grid.onchange=()=>{gridInput.checked=grid.checked;gridInput.dispatchEvent(new Event('change'));};gridInput.addEventListener('change',()=>grid.checked=gridInput.checked);
 const enabledLabel=document.createElement('label'),enabled=document.createElement('input');enabled.type='checkbox';enabled.checked=settings.enabled;enabledLabel.append(enabled,'Incremental Move');enabled.onchange=()=>{settings.enabled=enabled.checked;save();};
 const set=document.createElement('button');set.type='button';set.textContent='Set Increments';menu.append(gridLabel,enabledLabel,set);wrap.append(toggle);navigation.append(wrap);document.body.append(menu);
 function save(){try{localStorage.setItem(key,JSON.stringify(settings));}catch{}document.dispatchEvent(new Event('studio-increments-change'));}
 function close(){menu.hidden=true;toggle.setAttribute('aria-expanded','false');}
 toggle.onclick=()=>{const r=toggle.getBoundingClientRect();menu.style.left=Math.max(6,Math.min(r.right-208,innerWidth-214))+'px';menu.style.bottom=(innerHeight-r.top+6)+'px';menu.hidden=!menu.hidden;toggle.setAttribute('aria-expanded',String(!menu.hidden));};document.addEventListener('pointerdown',e=>{if(!wrap.contains(e.target)&&!menu.contains(e.target))close();});
 const dialog=document.createElement('dialog');dialog.className='cad-increments-dialog';dialog.setAttribute('aria-label','Set Increments');dialog.innerHTML='<form method="dialog"><h3>Set Increments</h3><label><input type="radio" name="mode" value="adaptive"> Adaptive</label><label><input type="radio" name="mode" value="fixed"> Fixed</label><div class="fixed-increments"><label>Linear Increment · mm<input name="linear" type="number" step="any" min="0.000001" required></label><label>Rotation Increment · °<input name="rotation" type="number" step="any" min="0.000001" required></label></div><p role="alert"></p><footer><button type="submit">OK</button><button type="button" class="cancel">Cancel</button></footer></form>';document.body.append(dialog);document.addEventListener('keydown',e=>{if(dialog.open&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();dialog.close();}},true);
 const form=dialog.querySelector('form'),fixed=dialog.querySelector('.fixed-increments'),error=dialog.querySelector('[role=alert]');function sync(){fixed.hidden=form.elements.mode.value!=='fixed';for(const name of ['linear','rotation'])form.elements[name].disabled=fixed.hidden;}
 form.onchange=sync;dialog.querySelector('.cancel').onclick=()=>dialog.close();
 set.onclick=()=>{close();form.elements.mode.value=settings.mode;form.elements.linear.value=settings.linear;form.elements.rotation.value=settings.rotation;error.textContent='';sync();dialog.show();};
 form.onsubmit=e=>{e.preventDefault();const mode=form.elements.mode.value,linear=Number(form.elements.linear.value),rotation=Number(form.elements.rotation.value);if(mode==='fixed'&&(!(linear>0)||!Number.isFinite(linear)||!(rotation>0)||!Number.isFinite(rotation))){error.textContent='Enter positive finite increments.';return;}settings={...settings,mode,...(mode==='fixed'?{linear,rotation}:{})};save();dialog.close();};
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
}
