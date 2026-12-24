const {chromium}=require('./qa/node_modules/playwright');
const assert=require('node:assert/strict');
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
try{
const p=await browser.newPage({viewport:{width:1500,height:930}});
const errors=[];p.on('pageerror',e=>{console.log('ERROR',e.message);errors.push(e.message)});
p.setDefaultTimeout(90000);
await p.goto('http://127.0.0.1:8767/tool?project=79662bf076fb49c686378e3c8ce3de62&editor=manual&reviewRevision=593ce538430f49d185297df28e5a7d1d&checks=fit');
await p.locator('[data-cad-tab="solid"]').click();
await p.waitForSelector('text=Lift-out magazine tray',{state:'attached'});
await p.locator('#studio-design-checks').waitFor();
const panel=p.locator('#studio-design-checks');
const page=i=>panel.locator('nav select').selectOption({index:i});
const click=name=>panel.getByRole('button',{name,exact:true}).click();
const type=(name,val)=>panel.getByLabel(name).fill(String(val));
const content=async()=>console.log((await panel.locator('main').innerText()).slice(-290));
await content();await type('Intervals',3);await type('Travel',30);await panel.getByRole('button',{name:/Check solids|Check mesh/}).click();
await panel.getByText(/STEP solids/).waitFor({timeout:160000});await content();
await panel.getByText(/No approaching surface contact/).waitFor();await click('Play out and back');await p.waitForFunction(()=>document.querySelector('#studio-design-checks').shadowRoot.querySelector('input[type=range]').valueAsNumber>0);
await click('Stop');
await p.screenshot({path:'work/studio-audit-20261220/fit.png'});
await page(1);await panel.getByText(/Project history|Retry history/).first().waitFor({timeout:45000});await content();
await panel.locator('input[type=file]').setInputFiles({name:'fixture.3mf',mimeType:'application/octet-stream',buffer:Buffer.from([80,75,3,4,0])});
await panel.getByText(/File identity only/).waitFor({timeout:3000});
await page(2);await panel.getByText(/Project references/).waitFor();await panel.getByLabel('Start from').selectOption({index:1});await click('Preview envelope');await content();
await page(3);await type('Inside width',400);await type('Inside depth',260);await type('Clear height',120);
await panel.locator('input[type=checkbox]').first().check();await panel.locator('input[type=checkbox]').nth(1).check();await click('Compare layouts');await panel.locator('svg').first().waitFor();await content();
await panel.getByText('Show in 3D',{exact:true}).first().click();await panel.getByText(/Showing option/).first().waitFor({timeout:3000});await page(4);await panel.getByText(/from minimum/).waitFor();await content();
await type('Position in mm',12);await panel.getByLabel('Position in mm').press('Tab');await panel.getByText(/Z = 12/).waitFor({timeout:3000});
await page(5);await type('Allowable stress',10);await type('Load',3);await type('Flexural',2000);await click('Calculate');await panel.getByText(/Tip deflection/).waitFor();await content();
await panel.getByText(/Minimum thickness/).waitFor();await page(6);await click('Compare six orientations');await panel.getByText(/Steep underside/).first().waitFor();await content();
await panel.getByText(/Fits P1S|Outside P1S/).first().waitFor();await page(7);await content();await click('Open section');await panel.locator('header button').click();assert.equal(await panel.count(),0);
await p.getByRole('button',{name:'Design checks',exact:true}).first().click();await panel.waitFor();assert.deepEqual(errors,[]);console.log('PASS')
}finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})

