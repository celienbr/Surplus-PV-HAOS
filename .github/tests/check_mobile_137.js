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
   assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
   await page.locator('#go-boiler').click();
   const drawer=page.locator('#drawer');
   const summary=page.locator('#absence-summary');
   const form=page.locator('#absence-form');
   await summary.filter({hasText:'Désactivé'}).waitFor();
   assert.equal(await drawer.getAttribute('open'),null);
   assert.equal(await form.isVisible(),false);
   const rowGeometry=await page.evaluate(()=>{
    const properties=['width','height','padding','gap','margin','borderRadius'];
    return ['absence-summary','auto-link','manual-link'].map(id=>{
     const elem=document.getElementById(id),style=getComputedStyle(elem),rect=elem.getBoundingClientRect();
     return [...properties.map(k=>style[k]),rect.width,rect.height,getComputedStyle(elem,'::after').content];
    });
   });
   assert.deepEqual(rowGeometry[0],rowGeometry[1]);
   assert.deepEqual(rowGeometry[0],rowGeometry[2]);
   for(const id of ['auto-link','manual-link']){
     await page.locator('#'+id).click();
     await drawer.waitFor({state:'visible'});
     assert.equal(await form.isVisible(),false);
     await page.locator('#close-drawer').click();
     await drawer.waitFor({state:'hidden'});
   }
   await summary.click();
   await form.waitFor({state:'visible'});
   assert.equal(await drawer.getAttribute('data-active'),'absence-form');
   assert.equal(await page.locator('#drawer-title').textContent(),'Vacances');
   assert.equal(submitted.length,0);
   await page.keyboard.press('Escape');
   await drawer.waitFor({state:'hidden'});
   await summary.focus();
   await page.keyboard.press('Enter');
   await form.waitFor({state:'visible'});
   assert.equal(submitted.length,0);
   await page.locator('#absence-enabled').check();
   await page.locator('#absence-departure').fill('2027-01-05');
   await page.locator('#absence-arrival').fill('2027-01-05');
   await page.keyboard.press('Escape');
   await drawer.waitFor({state:'hidden'});
   try{await page.locator('#absence-summary:focus').waitFor({state:'visible',timeout:5000});}catch(error){console.error('focus after Escape',await page.evaluate(()=>({active:document.activeElement?.outerHTML?.slice(0,350),location:location.hash,drawerOpen:document.getElementById('drawer').open,absenceRects:document.getElementById('absence-summary').getClientRects().length})));throw error;}
   assert.equal(submitted.length,0);
   await page.keyboard.press('Enter');
   await form.waitFor({state:'visible'});
   assert.equal(await page.locator('#absence-departure').inputValue(),'2027-01-05');
   assert.equal(await page.locator('#absence-arrival').inputValue(),'2027-01-05');
   assert.equal(await page.locator('#absence-enabled').isChecked(),true);
   await page.locator('#absence-save').click();
   await page.locator('#absence-feedback').filter({hasText:'Choisir un retour après le départ.'}).waitFor();
   assert.equal(submitted.length,0);
   await page.locator('#absence-arrival').fill('2027-01-12');
   await page.locator('#absence-save').click();
   await summary.filter({hasText:'Programmé'}).waitFor();
   await page.locator('#close-drawer').click();
   await drawer.waitFor({state:'hidden'});
   absence={...absence,state:'ACTIVE'};
   await summary.filter({hasText:/Actif|Active/}).waitFor({timeout:10000});
   assert.equal(await drawer.getAttribute('open'),null);
   assert.equal(submitted.length,1);
   await summary.click();
   await form.waitFor({state:'visible'});
   assert.equal(await page.locator('#absence-arrival').inputValue(),'2027-01-12');
   assert.deepEqual(submitted[0],{enabled:true,departure:'2027-01-05',arrival:'2027-01-12'});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   await page.locator('#absence-cancel').click();
   await summary.filter({hasText:'Désactivé'}).waitFor();
   assert.deepEqual(submitted[1],{enabled:false,departure:null,arrival:null});
   await page.locator('#close-drawer').click();
   await drawer.waitFor({state:'hidden'});
   assert.equal(submitted.length,2);
   await page.close(); console.log(width+' '+theme+' vacation mobile: OK');
  }
 }finally{await browser.close();}
})().then(()=>server.kill()).catch(e=>{server.kill();console.error(e);process.exitCode=1;});
