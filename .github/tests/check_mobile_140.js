'use strict';
// Synthetic responses only; exercise the packaged Navi page via the ingress fixture.
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const server=spawn('python3',['-u','.github/tests/spv_mobile_server.py'],{stdio:['ignore','pipe','pipe'],env:process.env});
const port=new Promise((resolve,reject)=>{let s='';const timeout=setTimeout(()=>reject(Error('fixture timeout')),10000);server.stdout.on('data',c=>{s+=c;const m=s.match(/^(\d+)\s/m);if(m){clearTimeout(timeout);resolve(Number(m[1]));}});server.on('exit',n=>reject(Error('fixture exit '+n)));});
(async()=>{const base=`http://127.0.0.1:${await port}/api/hassio_ingress/synthetic/`;const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',args:['--no-sandbox']});try{
for(const width of [360,390])for(const theme of ['light','dark']){
 const page=await browser.newPage({viewport:{width,height:840}});await page.addInitScript(t=>localStorage.setItem('surplus-pv-theme-v1',t),theme);
 let unavailable=false;const payload={status:'complete',pv_kwh:'125',self_kwh:'100',export_kwh:'25',self_chf:'24',sale_chf:'1.5',go_chf:'.5',total_chf:'26',start_us:Date.parse('2026-07-01T00:00Z')*1000,end_us:Date.parse('2026-10-02T00:00Z')*1000,provisional_intervals:1,quarter_final_rates:['0.08'],quarterly_rates:[{year:2026,quarter:3,final_rates:['0.08'],provisional_rates:[],provisional_unpriced:false},{year:2026,quarter:4,final_rates:[],provisional_rates:['0.04'],provisional_unpriced:false}]};
 await page.route('**/*',async route=>{const req=route.request(),url=req.url();if(!url.startsWith(base)||req.method()!=='GET')return route.abort();if(url===base+'api/pv-gains')return route.fulfill({json:unavailable?{status:'unavailable',reason:'Aucun bilan'}:payload});if(url===base+'api/cumulative')return route.fulfill({json:{status:'unavailable'}});return route.continue();});
 await page.goto(base,{waitUntil:'domcontentloaded'});await page.locator('#pv-view-cumul').click();await page.waitForFunction(()=>document.querySelector('#pv-gain-total').textContent.includes('26,00'));
 assert(await page.locator('#pv-gain-status').innerText().then(s=>s.includes('provisoire')));assert(await page.locator('#pv-quarterly-detail').isHidden());await page.locator('#pv-view-cumul-content summary').last().click();const detail=await page.locator('#pv-quarterly-detail').innerText();assert(detail.includes('2026 T3 · définitif 0.08'));assert(detail.includes('2026 T4 · provisoire 0.04'));assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 unavailable=true;await page.evaluate(()=>window.SurplusCumul.refresh());await page.waitForFunction(()=>document.querySelector('#pv-gain-total').textContent==='—');assert((await page.locator('#pv-gain-status').innerText()).includes('Aucun bilan'));await page.locator('#pv-view-live').click();assert(await page.locator('#pv-view-cumul-content').isHidden());await page.close();
}
console.log('Gains PV mobile 360/390, clair/sombre, provisoire/définitif et indisponible : OK');
}finally{await browser.close();server.kill();}})().catch(e=>{console.error(e);server.kill();process.exitCode=1});
