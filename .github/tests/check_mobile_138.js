'use strict';
// Chromium integration uses the actual ingress page and synthetic USB responses only.
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const server=spawn('python3',['-u','.github/tests/spv_mobile_server.py'],{stdio:['ignore','pipe','pipe'],env:process.env});
const port=new Promise((resolve,reject)=>{let text='';const timer=setTimeout(()=>reject(Error('fixture timeout')),10000);server.stdout.on('data',c=>{text+=c;const m=text.match(/^(\d+)\s/m);if(m){clearTimeout(timer);resolve(Number(m[1]));}});server.stderr.on('data',c=>process.stderr.write(c));server.on('exit',c=>reject(Error('fixture exit '+c)));});
(async()=>{const n=await port,base=`http://127.0.0.1:${n}/api/hassio_ingress/synthetic/`;const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',args:['--no-sandbox']});try{
 for(const width of [360,390]){
  const page=await browser.newPage({viewport:{width,height:840}});const errors=[],commands=[];let active=false,bkwActive=false;page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
  await page.route('**/*',async route=>{const req=route.request(),url=req.url();if(!url.startsWith(base))return route.abort();
   if(url===base+'api/simulation/usb'){
    if(req.method()==='GET')return route.fulfill({json:{token:'synthetic-csrf',usb:{active,bkw_active:bkwActive,support:'identified',free_bytes:1073741824,worker:{status:'enabled'}}}});
    if(req.method()==='POST'){const body=req.postDataJSON();assert.equal(body.token,'synthetic-csrf');commands.push(body.command);if(body.command==='enable')active=true;if(body.command==='disable')active=false;if(body.command==='bkw-enable')bkwActive=true;if(body.command==='bkw-disable')bkwActive=false;return route.fulfill({json:{ok:true}});}
   }
   if(url.startsWith(base+'api/simulation/history?'))return route.fulfill({json:{invalid_records:0,days:[{day:'2027-01-02',available:1,expected:96,published_at:'2027-01-01T16:00:00Z',retrieved_at:'2027-01-01T16:01:00Z'}],slots:{'2027-01-02T00:00:00+00:00':{value:-0.02}}}});
   if(req.method()!=='GET')return route.abort();return route.continue();
  });
  await page.goto(base,{waitUntil:'domcontentloaded'});await page.locator('a[href="./simulation.html"]').click();await page.waitForURL(base+'simulation.html');
  await page.locator('#base').waitFor();await page.waitForFunction(()=>document.getElementById('base').textContent!=='…',{timeout:30000});
  const csv='start_utc,pv_kwh,import_kwh,export_kwh,buy_chf_kwh,sell_chf_kwh\n2027-01-02T00:00:00Z,2,0,2,0.3,\n2027-01-02T00:15:00Z,0,2,0,0.4,0.1\n';
  await page.locator('#history-file').setInputFiles({name:'synthetic.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});await page.getByText('1 prix joints',{exact:false}).waitFor();await page.locator('#history-calculate').click();await page.getByText('Batterie solaire causale',{exact:false}).waitFor();
  await page.locator('#bkw-enable').click();await page.getByText('Tarifs BKW : activés',{exact:false}).waitFor();await page.locator('#bkw-disable').click();await page.getByText('Tarifs BKW : désactivés',{exact:false}).waitFor();await page.locator('#usb-refresh').click();await page.getByText('support identifié',{exact:false}).waitFor();await page.locator('#usb-test').click();await page.getByText('test réussie',{exact:false}).waitFor();await page.locator('#usb-enable').click();await page.getByText('activation enregistrée',{exact:false}).waitFor();await page.locator('#usb-disable').click();await page.getByText('désactivation enregistrée',{exact:false}).waitFor();
  assert.deepEqual(commands,['bkw-enable','bkw-disable','test','enable','disable']);assert.deepEqual(errors,[]);const layout=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,overflow:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(e=>({tag:e.tagName,id:e.id,cls:e.className&&String(e.className).slice(0,80),right:Math.round(e.getBoundingClientRect().right)}))}));assert.ok(layout.scroll<=layout.width,JSON.stringify(layout));await page.close();
 }
 console.log('Simulation mobile 360/390 : navigation, jointure BKW et actions BKW/USB simulées OK');
 }finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.kill());
