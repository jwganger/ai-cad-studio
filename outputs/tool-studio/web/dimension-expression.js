// Shared expression entry. The displayed formula is retained while existing
// manipulators read its numeric value. No JavaScript evaluation is used.
let definitions={};
export function setDimensionParameters(state){
 const ops=state?.revisions?.find(r=>r.id===state.current)?.manual?.operations||[];
 definitions=Object.assign({},...ops.filter(o=>o.type==='reducer'&&!o.suppressed).map(o=>o.parameters));
 if(Object.keys(definitions).length)Object.assign(definitions,{small_inner:'small_diameter - 2 * wall_thickness',large_inner:'large_diameter - 2 * wall_thickness',upper_z:'small_length + transition_length',total_height:'upper_z + large_length'});
}
export function evaluateDimension(text,visiting=new Set()){
 text=String(text).trim();if(!text||text.length>160)throw Error('Enter a number or parameter formula (up to 160 characters).');
 const tokens=text.match(/(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[A-Za-z][A-Za-z0-9_]*|[()+*/-]/g)||[];
 if(tokens.join('')!==text.replace(/\s/g,''))throw Error('Use numbers, parameter names, +, -, *, / and parentheses.');
 let i=0;
 function atom(){const t=tokens[i++];if(t==='+'||t==='-')return (t==='-'?-1:1)*atom();if(t==='('){const n=sum();if(tokens[i++]!==')')throw Error('Close the parentheses.');return n;}if(t&&/^\d|^\./.test(t))return Number(t);if(t&&Object.hasOwn(definitions,t)){if(visiting.has(t))throw Error('Circular parameter: '+t);return evaluateDimension(definitions[t],new Set([...visiting,t]));}throw Error(t&&/^[A-Za-z]/.test(t)?'Unknown parameter: '+t:'Complete the formula.');}
 function product(){let n=atom();while(tokens[i]==='*'||tokens[i]==='/'){const op=tokens[i++],v=atom();n=op==='*'?n*v:n/v;}return n;}
 function sum(){let n=product();while(tokens[i]==='+'||tokens[i]==='-'){const op=tokens[i++],v=product();n=op==='+'?n+v:n-v;}return n;}
 const n=sum();if(i!==tokens.length||!Number.isFinite(n)||Math.abs(n)>10000)throw Error('Enter a finite value between -10000 and 10000.');return n;
}
const value=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');
export function dimensionText(input){return input?.dataset.dimensionInput?value.get.call(input):input?.value;}
export function bindDimension(input){
 if(input.dataset.dimensionInput)return input;
 input.type='text';input.dataset.dimensionInput='true';input.autocomplete='off';input.title='Enter a number, parameter name, or formula';
 const check=()=>{try{if(input.dataset.dimensionError)throw Error(input.dataset.dimensionError);const n=evaluateDimension(value.get.call(input));input.setCustomValidity('');input.removeAttribute('aria-invalid');input.title=String(n);return String(n);}catch(e){input.setCustomValidity(e.message);input.setAttribute('aria-invalid','true');input.title=e.message;return 'NaN';}};
 Object.defineProperty(input,'value',{configurable:true,get:check,set(v){delete input.dataset.dimensionError;value.set.call(input,String(v));check();}});
 input.addEventListener('input',()=>{delete input.dataset.dimensionError;check();});attachParameterSuggestions(input);check();return input;
}
export function dimensionExpressions(inputs,validate=true){const out={};for(const [key,input]of Object.entries(inputs)){if(!input.dataset.dimensionInput)continue;const text=dimensionText(input);if(validate){if(input.dataset.dimensionError)throw Error(input.dataset.dimensionError);evaluateDimension(text);}if(!Number.isFinite(Number(text)))out[key]=text;}return out;}

// A single floating list keeps suggestions above the viewer and command panels.
const suggestionInputs=new WeakSet();let suggestionBox=null,suggestionOwner=null,suggestionRange=null,suggestionNames=[],suggestionIndex=0;
function closeSuggestions(){if(suggestionOwner){suggestionOwner.setAttribute('aria-expanded','false');suggestionOwner.removeAttribute('aria-activedescendant');}suggestionOwner=null;suggestionBox?.remove();suggestionBox=null;}
function insertSuggestion(index){
 const input=suggestionOwner,range=suggestionRange,name=suggestionNames[index];if(!input||!range||!name)return;
 const text=value.get.call(input),next=text.slice(0,range.start)+name+text.slice(range.end);closeSuggestions();
 value.set.call(input,next);delete input.dataset.dimensionError;input.focus({preventScroll:true});input.setSelectionRange(range.start+name.length,range.start+name.length);
 input.dispatchEvent(new Event('input',{bubbles:true}));
}
function highlightSuggestion(){suggestionBox?.querySelectorAll('[role=option]').forEach((option,i)=>{option.setAttribute('aria-selected',String(i===suggestionIndex));option.style.background=i===suggestionIndex?'#e1eff8':'white';if(i===suggestionIndex){suggestionOwner.setAttribute('aria-activedescendant',option.id);option.scrollIntoView({block:'nearest'});}});}
function showSuggestions(input){
 if(document.activeElement!==input||input.readOnly||input.disabled)return;
 const text=value.get.call(input),caret=input.selectionStart??text.length,left=text.slice(0,caret),match=/[A-Za-z][A-Za-z0-9_]*$/.exec(left);
 if(!match){closeSuggestions();return;}
 const start=caret-match[0].length,end=caret+(text.slice(caret).match(/^[A-Za-z0-9_]*/)?.[0].length||0),token=text.slice(start,end);
 const names=Object.keys(definitions).filter(name=>name.toLowerCase().startsWith(match[0].toLowerCase())).sort();
 if(!names.length||(names.length===1&&names[0]===token)){closeSuggestions();return;}
 closeSuggestions();suggestionOwner=input;suggestionRange={start,end};suggestionNames=names;suggestionIndex=0;
 const box=document.createElement('div');suggestionBox=box;box.id='studio-parameter-suggestions';box.setAttribute('role','listbox');box.setAttribute('aria-label','Parameter suggestions');
 Object.assign(box.style,{position:'fixed',zIndex:'100000',background:'white',border:'1px solid #a7bdcd',borderRadius:'5px',boxShadow:'0 4px 16px #0003',maxHeight:'240px',overflowY:'auto',font:'13px Segoe UI, sans-serif',color:'#173b50'});
 names.forEach((name,index)=>{const option=document.createElement('div');option.id='studio-parameter-option-'+index;option.setAttribute('role','option');option.textContent=name;Object.assign(option.style,{padding:'8px 12px',cursor:'pointer',whiteSpace:'nowrap'});option.addEventListener('pointerdown',e=>{e.preventDefault();e.stopPropagation();insertSuggestion(index);});box.append(option);});
 document.body.append(box);const rect=input.getBoundingClientRect(),width=Math.min(Math.max(250,rect.width),innerWidth-16);box.style.width=width+'px';box.style.left=Math.max(8,Math.min(rect.left,innerWidth-width-8))+'px';box.style.top=(rect.bottom+box.offsetHeight+8<=innerHeight?rect.bottom+4:Math.max(8,rect.top-box.offsetHeight-4))+'px';
 input.setAttribute('aria-expanded','true');highlightSuggestion();
}
export function attachParameterSuggestions(input){
 if(suggestionInputs.has(input))return;suggestionInputs.add(input);input.autocomplete='off';input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls','studio-parameter-suggestions');input.setAttribute('aria-expanded','false');
 input.addEventListener('input',()=>showSuggestions(input));input.addEventListener('click',()=>showSuggestions(input));input.addEventListener('blur',()=>{if(suggestionOwner===input)closeSuggestions();});
 input.addEventListener('keydown',e=>{
  if(suggestionOwner!==input)return;
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();e.stopImmediatePropagation();suggestionIndex=(suggestionIndex+(e.key==='ArrowDown'?1:-1)+suggestionNames.length)%suggestionNames.length;highlightSuggestion();}
  else if(e.key==='Tab'){e.preventDefault();e.stopImmediatePropagation();insertSuggestion(suggestionIndex);}
  else if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();closeSuggestions();}
  else if(e.key==='Enter'){
   // Enter completes a partial name; a complete formula follows the command's
   // normal Enter behavior, so choosing a name never submits the operation.
   try{evaluateDimension(value.get.call(input));closeSuggestions();}catch{e.preventDefault();e.stopImmediatePropagation();insertSuggestion(suggestionIndex);}
  }
 },true);
}
document.addEventListener('pointerdown',e=>{if(suggestionOwner&&e.target!==suggestionOwner&&!suggestionBox?.contains(e.target))closeSuggestions();},true);
document.addEventListener('scroll',e=>{if(suggestionBox&&!suggestionBox.contains(e.target))closeSuggestions();},true);
window.addEventListener('resize',closeSuggestions);

for(const event of ['studio-distance-close','face-extrude-close','studio-angle-close','studio-manual-close','studio-construction-close'])document.addEventListener(event,closeSuggestions);
