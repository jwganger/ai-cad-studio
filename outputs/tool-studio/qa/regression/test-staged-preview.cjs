const {chromium}=require(require.resolve('playwright',{paths:[require('node:path').resolve(__dirname,'../outputs/tool-studio/qa'),__dirname]}));
const assert=require('assert'),fs=require('fs');
(async()=>{const browser=await chromium.launch({headless:true,channel:'chrome'});try{
 const p=await browser.newPage({viewport:{width:1500,height:940}}),base='http://127.0.0.1:8879',errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/tool.js*',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync('outputs/tool-studio/web/tool.js','utf8')+'\nwindow.stagedQA={refresh:load};'}));await p.goto(base+'/tool');await p.locator('#new-name').fill('Staged preview regression');await p.locator('#new-tool').evaluate(f=>f.requestSubmit());await p.waitForSelector('.cad-ribbon');const id=new URL(p.url()).searchParams.get('project');
 const state=async()=>await(await p.request.get(base+'/api/tool?project='+id)).json();
 const action=async data=>{const s=await state();return p.evaluate(async d=>{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Design-Session':document.querySelector('meta[name="design-session"]').content},body:JSON.stringify(d)});if(!r.ok)throw Error(await r.text());return r.json();},{...data,project:id,serial:s.serial})};
 const wait=async()=>{let first=null,displayed=false;await p.evaluate(()=>window.stagedQA.refresh());const start=Date.now();for(let i=0;i<1000;i++){const s=await state();displayed=displayed||(await p.locator('#model-title').textContent()).includes('Calculated result');if(s.work?.status==='failed')throw Error(JSON.stringify(s.work));if(s.work?.visual_preview&&!first){first=Date.now()-start;const r=await p.request.get(base+'/api/tool_view?project='+id+'&revision=working');assert.equal(r.status(),200);assert((await r.json()).faces.length>0);}if(s.proposal)return {first,displayed,total:Date.now()-start};await p.waitForTimeout(40)}throw Error('Timeout')};
 const ops=[{id:'block',type:'extrude',profile:'rectangle',width:20,height:20,length:20}];await action({action:'tool_manual',operations:ops});console.log('Initial',await wait());await action({action:'tool_decide',decision:'keep'});
 const current=(await state()).current;ops.push({id:'hole',type:'extrude',profile:'circle',width:4,origin:[10,10,20],length:-20,mode:'cut',target:'block'});
 await action({action:'tool_manual',operations:ops});const timing=await wait();assert(timing.displayed,'Working geometry was not displayed');assert(timing.first!==null,'No early geometry published');assert(timing.first<timing.total);assert.equal((await state()).current,current,'Preview changed current');
 const view=await(await p.request.get(base+'/api/tool_view?project='+id+'&revision=preview')).json();assert(view.change_preview.removed.volume>200);assert(view.change_preview.removed.faces.length);assert(view.change_preview.added.volume<.001);
 await p.waitForSelector('#change-preview-legend');await p.screenshot({path:'work/staged-preview.png'});await p.locator('#change-preview-legend input').uncheck();await p.locator('#change-preview-legend input').check();
 
 await p.locator('#keep').evaluate(b=>b.click());await p.waitForFunction(()=>!document.getElementById('change-preview-legend'));assert.notEqual((await state()).current,current);assert.deepEqual(errors,[]);
 console.log('PASS early geometry, exact removed volume, preview colors toggle, keep clears colors, unchanged current until keep',timing);
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});

