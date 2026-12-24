// Voice commands use the same CAD actions and validation as the visible controls.
export function spokenNumber(text){
 const words={zero:0,one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9,ten:10,eleven:11,twelve:12,thirteen:13,fourteen:14,fifteen:15,sixteen:16,seventeen:17,eighteen:18,nineteen:19,twenty:20,thirty:30,forty:40,fifty:50,sixty:60,seventy:70,eighty:80,ninety:90};
 text=text.trim().replace(/\bnegative\b/g,'minus');if(/^[-+]?\d+(\.\d+)?$/.test(text))return Number(text);
 let sign=1;if(text.startsWith('minus ')){sign=-1;text=text.slice(6);}const parts=text.split(' point ');if(parts.length>2)throw Error('Use one number per command.');let value=0;
 for(const word of parts[0].split(/[ -]+/)){if(word==='and')continue;if(word==='hundred'){value*=100;continue;}if(!(word in words))throw Error('I could not read that number.');value+=words[word];}
 if(parts[1]){const digits=parts[1].split(' ').map(w=>w in words&&words[w]<10?words[w]:/^\d$/.test(w)?w:null);if(digits.includes(null))throw Error('Say decimal digits individually.');value+=Number('0.'+digits.join(''));}return sign*value;
}
export function parseVoice(raw){
 const text=raw.toLowerCase().trim().replace(/[.,!?]+$/,'').replace(/,/g,' ').replace(/\s+/g,' ').replace(/^please /,'').replace(/^(fillet|chamfer) (?:the )?selected (?:edge|face) /,'$1 ');
 const basic={'undo':'undo','redo':'redo','cancel':'cancel','cancel command':'cancel','apply':'apply','keep change':'apply','preview':'preview','preview operation':'preview','finish sketch':'finish','fit view':'fit','zoom to fit':'fit','measure':'measure','start a sketch':'sketch','start a sketch on this face':'sketch','sketch':'sketch','start sketch':'sketch','extrude':'extrude','fillet':'fillet','chamfer':'chamfer','line':'line','draw a line':'line','circle':'circle','draw a circle':'circle','stop listening':'stop'};
 if(basic[text])return {type:basic[text]};
 const view=text.match(/^(?:show (?:the )?)?(top|bottom|front|back|left|right|home|perspective)(?: view)?$/);if(view)return {type:'view',value:view[1]==='home'?'perspective':view[1]};
 const match=text.match(/^(extrude|fillet|chamfer|cut|diameter|draw a circle(?: diameter)?|circle(?: diameter)?) (.+?)(?: (millimeters?|millimetres?|mm|inches|inch))?$/);
 if(match){const value=spokenNumber(match[2]),type=match[1].includes('circle')?'circle':match[1];if(!Number.isFinite(value)||Math.abs(value)>1000)throw Error('Use a dimension up to 1000.');if(['fillet','chamfer','circle','diameter'].includes(type)&&value<=0)throw Error('Use a positive size.');return {type,value,unit:match[3]?.startsWith('in')?'in':'mm'};}
 throw Error('Command not recognized. Try an example below; nothing was changed.');
}
export function installVoice(ctx){
 const button=document.createElement('button');button.type='button';button.id='studio-voice';button.textContent='Microphone';button.title='Voice commands — hold Alt+V to talk';ctx.host.append(button);
 const panel=document.createElement('section');panel.id='studio-voice-panel';panel.hidden=true;panel.setAttribute('aria-label','Voice commands');
 panel.innerHTML='<header><strong>Voice commands</strong><button type="button" aria-label="Close voice commands">×</button></header><button type="button" data-listen>Start listening</button><p data-status role="status">Click Start listening, or hold Alt+V.</p><label>Heard / command<input aria-label="Voice command text" placeholder="Extrude fifty millimeters"></label><button type="button" data-run>Run command</button><p>Select geometry with the mouse. Say Preview, then Apply to keep a change.</p><details><summary>Commands and microphone</summary><p>Sketch · Circle twenty millimeters (then click its center) · Line · Finish sketch · Extrude fifty millimeters · Cut five millimeters · Fillet two millimeters · Chamfer one millimeter · Preview · Apply · Cancel · Undo · Redo · Measure · Show top view · Fit view.</p><p>Unspecified dimensions use millimeters. Browser speech recognition may send audio to its recognition service. Studio does not save recordings. No background listening.</p></details>';
 document.body.append(panel);const status=panel.querySelector('[data-status]'),input=panel.querySelector('input'),listen=panel.querySelector('[data-listen]');let recognition=null,listening=false,held=false,blocked=false,executing=false,pendingCircle=null;
 const say=text=>status.textContent=text;
 const visible=e=>e&&!e.disabled&&e.getClientRects().length>0&&!e.closest('[hidden]');
 function clickText(root,text){const b=[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===text&&visible(b));if(!b)throw Error('That action is not ready. Check the selected geometry and command panel.');b.click();}
 function setField(pattern,value){const field=[...ctx.manual.ui.panel.querySelectorAll('input[aria-label],select[aria-label]')].find(e=>pattern.test(e.getAttribute('aria-label'))&&visible(e));if(!field)throw Error('Select the sketch area or face first, then repeat the dimension.');field.value=String(value);field.dispatchEvent(new Event('input',{bubbles:true}));field.dispatchEvent(new Event('change',{bubbles:true}));}
 async function execute(raw){if(executing)return;executing=true;try{if(await ctx.sliceMode?.speak(raw))return;const c=parseVoice(raw);if(c.type==='stop'){stop();return;}if(['queued','running'].includes(ctx.getState().work?.status))throw Error('Wait for the current calculation to finish.');
  if(c.type==='view'){ctx.view(c.value);say('View: '+c.value);return;}
  if(c.type==='fit'){ctx.fit();say('View fitted.');return;}
  if(c.type==='cancel'){pendingCircle=null;if(ctx.getState().proposal)ctx.reject();else ctx.close();say('Cancelled.');return;}
  if(c.type==='apply'){if(!ctx.getState().proposal)throw Error('Say Preview first. Review the result, then say Apply.');ctx.keep();say('Keeping the preview.');return;}
  if(c.type==='preview'){clickText(ctx.manual.ui.panel,'Preview operation');say('Calculating preview. Say Apply when it is ready, or Cancel.');return;}
  if(c.type==='undo'||c.type==='redo'){document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,shiftKey:c.type==='redo',bubbles:true}));say(c.type==='undo'?'Undo requested.':'Redo requested.');return;}
  if(c.type==='measure'){ctx.measure();say('Click the items to measure.');return;}
  if(c.type==='finish'){clickText(document,'Finish Sketch');say('Sketch finished.');return;}
  if(c.type==='circle'||c.type==='line'||c.type==='diameter'){
   const sketch=document.querySelector('.studio-sketch-dialog');if(!sketch)throw Error('Start a sketch and select its plane first.');
   if(c.type!=='diameter')clickText(document.querySelector('.sketch-create-shortcuts'),c.type==='line'?'Line':'Circle');
   pendingCircle=c.value==null?null:c.value*(c.unit==='in'?25.4:1);say(pendingCircle?'Click the circle center, then move the pointer to set its diameter.':'Draw with the mouse.');return;
  }
  const type=c.type==='cut'?'extrude':c.type;
  if(ctx.currentCommand()!==type)ctx.open(type);
  if(c.value!=null){const mm=c.value*(c.unit==='in'?25.4:1);if(c.type==='cut'){setField(/^(Result|Operation)$/,'cut');setField(/^(Extrusion depth|Distance)/,-Math.abs(mm));}else setField(type==='fillet'?/^Radius ·/:type==='chamfer'?/^Distance ·/:/^(Extrusion depth|Distance)/,mm);}
  say(c.type==='sketch'?'Choose a face or plane.':'Command prepared. Check the selection and size, then say Preview.');
 }catch(error){say(error.message);}finally{executing=false;}}
 const timer=setInterval(()=>{if(pendingCircle==null)return;const f=document.querySelector('input[aria-label="Circle diameter"]');if(!visible(f))return;const value=pendingCircle;pendingCircle=null;f.value=String(value/(ctx.unit()==='in'?25.4:1));f.dispatchEvent(new Event('input',{bubbles:true}));f.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));say('Circle diameter set to '+value+' mm.');},150);
 function stop(discard=false){held=false;blocked=discard;if(recognition){try{discard?recognition.abort():recognition.stop();}catch{}}listening=false;listen.textContent='Start listening';button.setAttribute('aria-pressed','false');}
 function start(){panel.hidden=false;if(listening)return;const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Speech){say('Speech recognition is unavailable in this browser. Use Chrome or Edge with speech support, or type a command here.');return;}
  blocked=false;recognition=new Speech();recognition.lang='en-US';recognition.interimResults=true;recognition.continuous=false;const active=recognition;let consumed=false;
  recognition.onresult=e=>{if(blocked||consumed||recognition!==active)return;let transcript='';for(let i=e.resultIndex;i<e.results.length;i++){transcript+=e.results[i][0].transcript;if(e.results[i].isFinal){consumed=true;input.value=transcript;execute(transcript);return;}}input.value=transcript;};
  recognition.onerror=e=>{say(({ 'not-allowed':'Microphone access was denied. Allow microphone access in your browser and try again.','audio-capture':'No microphone was found. Check your microphone connection.','network':'Speech recognition could not connect. Check your connection or type a command.','no-speech':'No speech heard. Try again.'})[e.error]||'Speech recognition stopped: '+e.error);stop(true);};
  recognition.onend=()=>{if(recognition!==active)return;listening=false;listen.textContent='Start listening';button.setAttribute('aria-pressed','false');};
  try{recognition.start();listening=true;button.setAttribute('aria-pressed','true');listen.textContent='Stop listening';say('Listening…');}catch(e){stop(true);say('Microphone could not start: '+e.message);}
 }
 button.onclick=()=>{panel.hidden=false;listening?stop():start();};listen.onclick=()=>listening?stop():start();panel.querySelector('header button').onclick=()=>{stop(true);pendingCircle=null;panel.hidden=true;};panel.querySelector('[data-run]').onclick=()=>execute(input.value);input.onkeydown=e=>{e.stopPropagation();if(e.key==='Enter'){e.preventDefault();execute(input.value);}};
 document.addEventListener('keydown',e=>{if(e.altKey&&e.code==='KeyV'){e.preventDefault();e.stopImmediatePropagation();if(!held&&!e.repeat){held=true;start();}}if(e.key==='Escape'){stop(true);pendingCircle=null;}},true);
 document.addEventListener('keyup',e=>{if(e.code==='KeyV'&&held){e.preventDefault();stop();}},true);window.addEventListener('blur',()=>stop(true));document.addEventListener('visibilitychange',()=>{if(document.hidden)stop(true);});window.addEventListener('pagehide',()=>{stop(true);clearInterval(timer);});
 return {execute,stop};
}
