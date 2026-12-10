'use strict';
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { chromium } = require('playwright');
const BASE_URL='http://127.0.0.1:4173';
let server,browser;
before(async()=>{
 server=spawn('python',['-m','http.server','4173','--bind','127.0.0.1'],{stdio:'ignore'}); server.unref();
 const start=Date.now();
 let ready=false;
 while(Date.now()-start<10000){
  try{
   const response=await fetch(BASE_URL,{signal:AbortSignal.timeout(500)});
   if(response.ok){ready=true;break;}
  }catch{}
  await new Promise(resolve=>setTimeout(resolve,150));
 }
 if(!ready)throw new Error('preview HTTP server did not become ready');
 browser=await chromium.launch({headless:true});
});
after(async()=>{
 if(browser){await browser.close();browser=undefined;}
 if(server && server.exitCode===null && server.signalCode===null){
  server.kill('SIGTERM');
 }
 server=undefined;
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
