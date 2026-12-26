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
const data={status:'available',started_at:'2026-12-26T09:20:00+00:00',coverage_incomplete:false,
 tariff_chf_per_kwh:'0.2',consumers:[{id:'boiler',kwh:'128.4'}],periods:Object.fromEntries(
 [['all','128.4','25.68'],['today','2.4','0.48'],['month','128.4','25.68']].map(([p,k,c])=>[p,{kwh:k,priced_chf:c,estimated_chf:c,unpriced_kwh:'0'}]))};
(async()=>{
 const number=await port,base='http://127.0.0.1:'+number+'/api/hassio_ingress/synthetic/';
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 try{
  for(const width of [360,390])for(const theme of ['light','dark']){
   data.tariff_chf_per_kwh='0.2';
   const page=await browser.newPage({viewport:{width,height:840},colorScheme:theme});
   let submitted=false;
   await page.route('**/*',async route=>{
    const req=route.request(),url=req.url();
    if(!url.startsWith(base))return route.abort();
    if(url===base+'api/cumulative'){
     if(req.method()==='POST'){
      const body=req.postDataJSON();assert.equal(Number(body.command.delta_chf_per_kwh),0.30);assert.equal(typeof body.token,'string');
      submitted=true;data.tariff_chf_per_kwh='0.30';return route.fulfill({json:{ok:true}});
     }
     return route.fulfill({json:data});
    }
    if(req.method()!=='GET')return route.abort();
    if(url===base+'api/status'){const response=await route.fetch();return route.fulfill({response,json:{...await response.json(),weather_toggle_token:'fake-csrf'}});}
    return route.continue();
   });
   await page.goto(base,{waitUntil:'domcontentloaded'});
   assert.equal(await page.locator('#pv-view-live').getAttribute('aria-pressed'),'true');
   await page.locator('#pv-view-cumul').click();
   await page.waitForFunction(()=>document.querySelector('#cumul-total').textContent.includes('128'));
   assert.match(await page.locator('#cumul-savings').innerText(),/25[,.]68 CHF/);
   assert.equal(await page.locator('#energy-boiler').isHidden(),true);
   assert.match(await page.locator('#cumul-consumers').innerText(),/Boiler/);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   await page.locator('#pv-view-cumul-content a').click();
   await page.locator('#cumul-tariff').fill('0.30');
   await page.locator('#cumul-save').click();
   await page.waitForFunction(()=>document.querySelector('#cumul-save-status').textContent.includes('Enregistré'));
   assert.equal(submitted,true);
   await page.close();console.log(width+' '+theme+' cumulative mobile: OK');
  }
 }finally{await browser.close();}
})().then(()=>server.kill()).catch(e=>{server.kill();console.error(e);process.exitCode=1;});
