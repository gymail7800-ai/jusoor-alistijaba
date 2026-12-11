'use strict';
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const BASE_URL='http://127.0.0.1:4173';
let server,browser;
before(async()=>{
 const root=path.resolve(__dirname,'..');
 const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.svg':'image/svg+xml'};
 server=http.createServer((req,res)=>{
  let pathname;
  try{pathname=decodeURIComponent(new URL(req.url,BASE_URL).pathname);}catch{res.writeHead(400);res.end('Bad request');return;}
  if(pathname==='/')pathname='/index.html';
  const target=path.resolve(root,'.'+pathname);
  if(target!==root&&!target.startsWith(root+path.sep)){res.writeHead(403);res.end('Forbidden');return;}
  fs.readFile(target,(err,data)=>{
   if(err){res.writeHead(err.code==='ENOENT'?404:500);res.end('Not found');return;}
   res.writeHead(200,{'Content-Type':mime[path.extname(target)]||'application/octet-stream','Cache-Control':'no-store'});
   res.end(data);
  });
 });
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(4173,'127.0.0.1',resolve);});
 browser=await chromium.launch({headless:true});
});
after(async()=>{
 if(browser){await browser.close();browser=undefined;}
 if(server){await new Promise((resolve,reject)=>server.close(err=>err?reject(err):resolve()));server=undefined;}
});
async function pageForTest(){
 const context=await browser.newContext();
 await context.route('**/*', route => { const u=new URL(route.request().url()); return u.hostname==='127.0.0.1' ? route.continue() : route.abort(); });
 const page=await context.newPage(); page.setDefaultTimeout(7000); page.setDefaultNavigationTimeout(7000); await page.goto(BASE_URL,{waitUntil:'domcontentloaded'}); await page.waitForSelector('#authBar');
 return {context,page};
}
async function login(page,user,pass){
 await page.locator('#authBar button').filter({hasText:'تسجيل الدخول'}).click();
 await page.locator('#loginUser').fill(user); await page.locator('#loginPass').fill(pass);
 await page.locator('#loginModal button[type="submit"]').click();
 await page.waitForFunction(()=>!document.querySelector('#loginModal').classList.contains('flex'), null, {timeout:7000});
}
test('guest sees read-only UI',async()=>{
 const {context,page}=await pageForTest(); try{
  assert.match(await page.locator('#authBar').innerText(),/زائر/);
  await page.locator('[data-tab="field"]').click();
  assert.equal(await page.locator('#view-field button[onclick^="createGap"]').isDisabled(),true);
  assert.equal(await page.locator('#tabAdminBtn').evaluate(el=>el.classList.contains('hidden')),true);
  assert.equal(await page.locator('#view-donor button[onclick^="adopt("]').count(),0);
  assert.equal(await page.locator('#view-donor details').count(),0);
  assert.equal(await page.locator('#view-log button[onclick^="openCert("]').count(),0);
 }finally{await context.close();}
});
test('donor UI role controls',async()=>{
 const {context,page}=await pageForTest(); try{
  await login(page,'DONOR-01','1234');
  assert.match(await page.locator('#authBar').innerText(),/مانح/);
  assert.equal(await page.locator('#tabAdminBtn').evaluate(el=>el.classList.contains('hidden')),true);
  assert.equal(await page.locator('#view-donor button[onclick^="adopt("]').first().isDisabled(),false);
  await page.locator('[data-tab="field"]').click();
  assert.equal(await page.locator('#view-field button[onclick^="createGap"]').isDisabled(),true);
 }finally{await context.close();}
});
test('field representative UI role controls',async()=>{
 const {context,page}=await pageForTest(); try{
  await login(page,'770112233','1234');
  assert.match(await page.locator('#authBar').innerText(),/مندوب/);
  assert.equal(await page.locator('#tabAdminBtn').evaluate(el=>el.classList.contains('hidden')),true);
  await page.locator('[data-tab="field"]').click();
  assert.equal(await page.locator('#view-field button[onclick^="createGap"]').isDisabled(),false);
  await page.locator('[data-tab="donor"]').click();
  assert.equal(await page.locator('#view-donor button[onclick^="adopt("]').first().isDisabled(),true);
 }finally{await context.close();}
});
test('admin UI role controls',async()=>{
 const {context,page}=await pageForTest(); try{
  await login(page,'admin','2026');
  assert.equal(await page.locator('#tabAdminBtn').evaluate(el=>el.classList.contains('hidden')),false);
  await page.locator('#tabAdminBtn').click();
  assert.match(await page.locator('#view-admin').innerText(),/إدارة حسابات/);
 }finally{await context.close();}
});
test('synthetic hostile stored text remains inert in rendered HTML',async()=>{
 const {context,page}=await pageForTest(); try{
  const payload='<img src=x onerror=window.__jusoorXss=1>';
  await page.evaluate(value=>{state.gaps[0].ref=value;state.gaps[0].site=value;state.gaps.find(g=>g.funding).funding.donor=value;save();render();switchTab('log');},payload);
  assert.equal(await page.locator('#view-log img').count(),0);
  assert.equal(await page.evaluate(()=>window.__jusoorXss===1),false);
  assert.ok((await page.locator('#view-log').innerText()).includes(payload));
 }finally{await context.close();}
});
test('localStorage role tampering demonstrates the known demo-auth bypass',async()=>{
 const {context,page}=await pageForTest(); try{
  await page.evaluate(()=>localStorage.setItem('jusoor_v3_user',JSON.stringify({id:'acc-admin',role:'admin',username:'attacker',name:'Synthetic test only'})));
  await page.reload({waitUntil:'domcontentloaded'}); await page.waitForSelector('#authBar');
  assert.equal(await page.locator('#tabAdminBtn').isVisible(),true);
  assert.match(await page.locator('#authBar').innerText(),/Synthetic test only/);
 }finally{await context.close();}
});
test('mobile viewport widths remain usable without horizontal page overflow',async()=>{
 const {context,page}=await pageForTest(); try{
  for(const width of [360,390,412]){
   await page.setViewportSize({width,height:800});
   for(const tab of ['donor','field','log']){
    await page.locator('[data-tab="'+tab+'"]').click();
    const metrics=await page.evaluate(()=>{
     const controls=[...document.querySelectorAll('#app button:not([hidden]), #app input, #app select, #app textarea')]
      .filter(el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(el).visibility!=='hidden';})
      .map(el=>({tag:el.tagName,height:el.getBoundingClientRect().height}));
     const overflowing=[...document.querySelectorAll('#app *')].map(el=>({tag:el.tagName,id:el.id,cls:typeof el.className==='string'?el.className:'',left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right})).filter(el=>el.right>innerWidth+1||el.left< -1).slice(0,12);
     return {viewport:innerWidth,document:document.documentElement.scrollWidth,body:document.body.scrollWidth,controls,overflowing};
    });
    assert.ok(metrics.document<=width+1, 'document overflow at '+width+'px on '+tab+': '+JSON.stringify(metrics));
    assert.ok(metrics.body<=width+1, 'body overflow at '+width+'px on '+tab+': '+JSON.stringify(metrics));
    assert.equal(metrics.overflowing.length,0,'element extends beyond mobile viewport at '+width+'px on '+tab+': '+JSON.stringify(metrics.overflowing));
    assert.ok(metrics.controls.every(c=>c.height>=44), 'touch target under 44px at '+width+'px on '+tab+': '+JSON.stringify(metrics.controls.filter(c=>c.height<44)));
   }
  }
 }finally{await context.close();}
});
test('isolated app shell is cached and the preview reloads offline',async()=>{
 const {context,page}=await pageForTest(); try{
  await page.evaluate(()=>navigator.serviceWorker.ready);
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller, null, {timeout:7000});
  const shell=await page.evaluate(async()=>{
   const cache=await caches.open('jusoor-v3-preview-shell-v1');
   return (await cache.keys()).map(request=>new URL(request.url).pathname);
  });
  assert.ok(shell.some(path=>path.endsWith('/index.html')), 'index.html was not cached in the preview shell');
  assert.ok(shell.some(path=>path.endsWith('/manifest.json')), 'manifest was not cached in the preview shell');
  assert.ok(shell.every(path=>path.endsWith('/index.html')||path.endsWith('/manifest.json')||path.endsWith('/icon.svg')), 'cache contains a non-shell resource: '+JSON.stringify(shell));
  await context.setOffline(true);
  await page.reload({waitUntil:'domcontentloaded'});
  await page.waitForSelector('#authBar');
  assert.match(await page.locator('#authBar').innerText(),/زائر/);
 }finally{
  await context.setOffline(false);
  await context.close();
 }
});


test('synthetic gap completes offer, funding and delivery workflow',async()=>{
 const {context,page}=await pageForTest(); try{
  const site='موقع اختبار آلي غير حقيقي E2E-01';
  await login(page,'770112233','1234');
  await page.locator('[data-tab="field"]').click();
  await page.locator('#ng-agent').fill('مندوب اختبار آلي');
  await page.locator('#ng-gov').selectOption('عدن');
  await page.locator('#ng-district').fill('مديرية اختبار');
  await page.locator('#ng-site').fill(site);
  await page.locator('#ng-need').selectOption({label:'سلال غذائية'});
  await page.locator('#ng-fam').fill('2');
  await page.locator('#ng-cost').fill('100');
  await page.locator('#ng-desc').fill('سيناريو اختبار آلي اصطناعي للتحقق من دورة الفجوة والعرض والتمويل والتسليم.');
  await page.locator('#ng-manual').fill('موقع افتراضي للاختبار فقط');
  await page.locator('#view-field button[onclick^="createGap"]').click();
  let gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.ok(gap,'new synthetic gap was not created');
  assert.equal(gap.status,'verified');

  await page.evaluate(()=>doLogout());
  await login(page,'DONOR-01','1234');
  let card=page.locator('article.card').filter({hasText:site});
  await card.locator('details').locator('summary').click();
  await card.locator('[id^="of-name-"]').fill('مورد اختبار آلي');
  await card.locator('[id^="of-price-"]').fill('125');
  await card.locator('[id^="of-dur-"]').fill('2');
  await card.locator('button[onclick^="addOffer"]').click();
  gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.equal(gap.offers.length,1,'first supplier offer should be saved');
  card=page.locator('article.card').filter({hasText:site});
  await card.locator('details').locator('summary').click();
  await card.locator('[id^="of-name-"]').fill('مورد اختبار آلي');
  await card.locator('[id^="of-price-"]').fill('130');
  await card.locator('[id^="of-dur-"]').fill('3');
  await card.locator('button[onclick^="addOffer"]').click();
  gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.equal(gap.offers.length,1,'duplicate supplier offer must be rejected');

  card=page.locator('article.card').filter({hasText:site});
  await card.locator('[id^="donor-"]').fill('جهة مانحة اختبارية');
  page.once('dialog',dialog=>dialog.accept());
  await card.locator('button[onclick^="adopt("]').click();
  gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.equal(gap.status,'funded');
  assert.equal(gap.funding.donor,'جهة مانحة اختبارية');

  await page.evaluate(()=>doLogout());
  await login(page,'770112233','1234');
  await page.locator('[data-tab="field"]').click();
  let delivery=page.locator('#view-field article.card').filter({hasText:site});
  await delivery.locator('[id^="dl-fam-"]').fill('3');
  await delivery.locator('[id^="dl-notes-"]').fill('اختبار توثيق التسليم الآلي ومراجعة العدد المسجل.');
  await delivery.locator('[id^="dl-loc-"]').fill('موقع تسليم افتراضي للاختبار');
  await delivery.locator('button[onclick^="deliver("]').click();
  gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.equal(gap.status,'funded','delivery above registered families must be rejected');
  await delivery.locator('[id^="dl-fam-"]').fill('2');
  page.once('dialog',dialog=>dialog.accept());
  await delivery.locator('button[onclick^="deliver("]').click();
  gap=await page.evaluate(()=>state.gaps.find(g=>g.site==='موقع اختبار آلي غير حقيقي E2E-01'));
  assert.equal(gap.status,'delivered');
  assert.equal(gap.delivery.recipients,2);
  assert.equal(gap.delivery.manualLocation,'موقع تسليم افتراضي للاختبار');
  await page.locator('[data-tab="log"]').click();
  assert.ok(await page.locator('#view-log button[onclick^="openCert("]').count()>=1,'delivered workflow should expose a certificate action');
 }finally{await context.close();}
});


test('localStorage workflow-state tampering demonstrates the known client-only integrity limit',async()=>{
 const {context,page}=await pageForTest(); try{
  const before=await page.evaluate(()=>{
   const key='jusoor_response_v3_preview';
   const data=JSON.parse(localStorage.getItem(key));
   const target=data.gaps.find(g=>g.status==='verified');
   if(!target)throw new Error('synthetic verified seed gap missing');
   const id=target.id;
   target.status='delivered';
   target.funding={donor:'Forged local demo value',supplier:'Forged local demo value',price:1,fee:0,total:1,at:new Date().toISOString()};
   target.delivery={at:new Date().toISOString(),recipients:target.families,notes:'Forged local-only test record',manualLocation:'Synthetic tamper test location',agent:'Synthetic test'};
   localStorage.setItem(key,JSON.stringify(data));
   return {id};
  });
  await page.reload({waitUntil:'domcontentloaded'});
  await page.waitForSelector('#authBar');
  const after=await page.evaluate(id=>state.gaps.find(g=>g.id===id),before.id);
  assert.equal(after.status,'delivered');
  assert.equal(after.funding.donor,'Forged local demo value');
  assert.equal(after.delivery.notes,'Forged local-only test record');
 }finally{await context.close();}
});


test('humanitarian dashboard shows only synthetic read-only cases and simulates workflow in memory',async()=>{
 const {context,page}=await pageForTest(); try{
  await page.goto(BASE_URL+'/humanitarian-demo.html',{waitUntil:'domcontentloaded'});
  assert.match(await page.locator('h1').innerText(),/إدارة الاستجابة الإنسانية/);
  assert.equal(await page.locator('#caseGrid .case').count(),2);
  assert.equal(await page.locator('form').count(),0);
  assert.equal(await page.locator('input').count(),1);
  assert.equal(await page.locator('input[type="search"]').count(),1);
  assert.equal(await page.locator('input[type="text"],input[type="tel"],input[type="email"],input[type="file"]').count(),0);
  assert.ok((await page.locator('#referralRows').innerText()).includes('لم تُرسل'));
  assert.ok((await page.locator('#assistanceRows').innerText()).includes('لا'));
  await page.locator('[data-panel="workflow"]').click();
  assert.match(await page.locator('#workflowContent .step.current').innerText(),/3[.] تقييم الاحتياجات/);
  await page.locator('#workflowContent button[onclick^="advanceStage("]').click();
  assert.match(await page.locator('#workflowContent .step.current').innerText(),/4[.] مراجعة الحالة/);
  await page.reload({waitUntil:'domcontentloaded'});
  await page.locator('[data-panel="workflow"]').click();
  await page.waitForSelector('#workflowContent .step.current');
  assert.match(await page.locator('#workflowContent .step.current').innerText(),/3[.] تقييم الاحتياجات/);
  await page.locator('[data-panel="cases"]').click();
  await page.locator('#caseSearch').fill('DOES-NOT-EXIST');
  assert.match(await page.locator('#caseGrid').innerText(),/لا توجد نتائج/);
 }finally{await context.close();}
});
