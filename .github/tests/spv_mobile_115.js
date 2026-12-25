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
const start='2026-12-24T23:00:00Z',end='2026-12-25T15:36:48Z';
const data={pv_home_estimated_schema:1,pv_home_estimated_identity:{day:'2026-12-25',period_start:start,cutoff:end,topology_confirmed:true},
 production_kwh:4.410,production_through:'2026-12-25T15:21:19Z',site_pv:{seconds:20000,self_kwh:4.110,export_kwh:.300},
 boiler_total:{kwh:9.112,seconds:20000,source_seconds:{estimated:20000},period_start:start,cutoff:end,through:'2026-12-25T15:36:47Z'},
 estimated_boiler_attribution:{subset_of_boiler_total:true,estimated_origin:true,boiler_kwh:.963,
 grid_kwh:8.149,unknown_kwh:0,total_kwh:9.112,seconds:20000,through:'2026-12-25T15:36:47Z'}};
(async()=>{
 const number=await port,base='http://127.0.0.1:'+number+'/api/hassio_ingress/synthetic/';
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 try {
  for(const width of [360,390])for(const theme of ['light','dark']){
   const page=await browser.newPage({viewport:{width,height:780},colorScheme:theme});
   await page.route('**/*',async route=>{
    const req=route.request(),url=req.url();
    if(!url.startsWith(base)||req.method()!=='GET')return route.abort();
    if(url===base+'api/comfort-energy')
      return route.fulfill({json:{local_day:'2026-12-25',energy_snapshot:{day:'2026-12-25',captured_at:end,data}}});
    return route.continue();
   });
   await page.goto(base,{waitUntil:'domcontentloaded'});await page.locator('#pv-view-day').click();
   await page.waitForFunction(()=>document.querySelector('#pv-home-legend')?.innerText.includes('Autres usages (estimés)'));
   const home=await page.locator('#pv-home-legend').innerText(), comfort=await page.locator('#ce-legend').innerText();
   assert.match(home,/Vers le boiler \(estimé\).*1,0 kWh/s);
   assert.match(home,/Autres usages \(estimés\).*3,1 kWh/s);
   assert.match(home,/Injection réseau \(estimée\).*0,3 kWh/s);
   assert.match(comfort,/Solaire \(estimé\).*1,0 kWh/s);
   assert.doesNotMatch(home,/Autoconsommation non attribuée/);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   console.log(width+' '+theme+' synthetic mobile: OK');await page.close();
  }
 } finally {await browser.close();}
})().then(()=>{server.kill();}).catch(error=>{server.kill();console.error(error);process.exitCode=1;});
