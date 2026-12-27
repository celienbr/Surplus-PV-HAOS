'use strict';
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const server=spawn('python3',['-u','.github/tests/spv_mobile_server.py'],{stdio:['ignore','pipe','pipe'],env:process.env});
const port=new Promise((resolve,reject)=>{
 let value='';const timer=setTimeout(()=>reject(Error('fixture server timed out')),10000);
 server.stdout.on('data',chunk=>{value+=chunk;const m=value.match(/^(\d+)\s/m);if(m){clearTimeout(timer);resolve(Number(m[1]));}});
 server.stderr.on('data',chunk=>process.stderr.write(chunk));server.on('exit',code=>reject(Error('fixture exited '+code)));
});
(async()=>{
 const number=await port,base='http://127.0.0.1:'+number+'/api/hassio_ingress/synthetic/';
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',args:['--no-sandbox']});
 try{
  for(const width of [360,390])for(const theme of ['light','dark']){
   const page=await browser.newPage({viewport:{width,height:840},colorScheme:theme});
   let absence={enabled:false,departure:null,arrival:null,state:'DISABLED',ceiling_c:55};
   const submitted=[];
   await page.route('**/*',async route=>{
    const req=route.request(),url=req.url();
    if(!url.startsWith(base))return route.abort();
    if(url===base+'api/preferences'&&req.method()==='POST'){
      const body=req.postDataJSON();assert.equal(body.token,'fake-csrf');
      assert.deepEqual(Object.keys(body.command),['absence']); const values=body.command.absence;
      submitted.push(values);absence={...values,state:values.enabled?'SCHEDULED':'DISABLED',ceiling_c:55};
      return route.fulfill({json:{ok:true}});
    }
    if(req.method()!=='GET')return route.abort();
    if(url===base+'api/status'){const response=await route.fetch();return route.fulfill({response,json:{...await response.json(),weather_toggle_token:'fake-csrf',absence}});}
    return route.continue();
   });
   await page.goto(base,{waitUntil:'domcontentloaded'});
   await page.locator('#go-boiler').click();
   const drawer=page.locator('details').filter({has:page.locator('#absence-form')});
   const summary=drawer.locator(':scope > summary');
   const form=page.locator('#absence-form');
   await summary.filter({hasText:'Désactivé'}).waitFor();
   assert.equal(await drawer.getAttribute('open'),null);
   assert.equal(await form.isVisible(),false);
   assert.ok((await drawer.boundingBox()).height<105,'collapsed drawer takes too much space');
   await summary.click();
   assert.equal(await form.isVisible(),true);
   assert.equal(submitted.length,0);
   await summary.focus();
   await page.keyboard.press('Enter');
   assert.equal(await form.isVisible(),false);
   await summary.click();
   assert.equal(await form.isVisible(),true);
   assert.equal(submitted.length,0);
   await page.locator('#absence-enabled').check();
   await page.locator('#absence-departure').fill('2027-01-05');
   await page.locator('#absence-arrival').fill('2027-01-05');
   await page.locator('#absence-save').click();
   await page.locator('#absence-feedback').filter({hasText:'Choisir un retour après le départ.'}).waitFor();
   assert.equal(submitted.length,0);
   await page.locator('#absence-arrival').fill('2027-01-12');
   await page.locator('#absence-save').click();
   await summary.filter({hasText:'Programmé'}).waitFor();
   await summary.click();
   assert.equal(await form.isVisible(),false);
   absence={...absence,state:'ACTIVE'};
   await summary.filter({hasText:/Actif|Active/}).waitFor({timeout:10000});
   assert.equal(await drawer.getAttribute('open'),null);
   assert.equal(submitted.length,1);
   await summary.click();
   assert.equal(await page.locator('#absence-arrival').inputValue(),'2027-01-12');
   assert.deepEqual(submitted[0],{enabled:true,departure:'2027-01-05',arrival:'2027-01-12'});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   await page.locator('#absence-cancel').click();
   await summary.filter({hasText:'Désactivé'}).waitFor();
   assert.deepEqual(submitted[1],{enabled:false,departure:null,arrival:null});
   await summary.click();
   assert.equal(await form.isVisible(),false);
   assert.equal(submitted.length,2);
   await page.close(); console.log(width+' '+theme+' vacation mobile: OK');
  }
 }finally{await browser.close();}
})().then(()=>server.kill()).catch(e=>{server.kill();console.error(e);process.exitCode=1;});
