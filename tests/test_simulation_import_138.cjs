const assert=require('node:assert/strict');
const {parse}=require('../haos_diagnostic/web/simulation-import.js');
const h='start_utc,pv_kwh,import_kwh,export_kwh\n';
function series(start,n){return h+Array.from({length:n},(_,i)=>new Date(Date.parse(start)+i*900000).toISOString().replace('.000Z','Z')+',1,,0').join('\n')+'\n';}
for(const [start,n,date] of [['2027-03-27T23:00:00Z',92,'2027-03-28'],['2027-10-30T22:00:00Z',100,'2027-10-31'],['2027-01-01T23:00:00Z',96,'2027-01-02']]){const x=parse(series(start,n)).days[date];assert.equal(x.expected,n);assert.equal(x.rows,n);assert.equal(x.valid[0],n);assert.equal(x.valid[1],0);assert.equal(x.totals[2],0);}
let x=parse(h+'2027-01-02T00:00:00Z,1,,0\n2027-01-02T00:30:00Z,,2,\n').days['2027-01-02'];assert.equal(x.rows,2);assert.equal(x.expected,96);assert.deepEqual(x.valid,[1,1,1]);
assert.throws(()=>parse(h+'2027-01-02T00:00:00Z,1,0,0\n2027-01-02T00:00:00Z,1,0,0'));
assert.throws(()=>parse(h+'2027-01-02T00:05:00Z,1,0,0'));
assert.throws(()=>parse(h+'2027-01-02T00:00:00Z,-1,0,0'));
assert.throws(()=>parse(h+'2027-02-30T00:00:00Z,1,0,0'));
console.log('Import : DST 23/25 h, données absentes, lacunes et rejets OK');
const {replay}=require('../haos_diagnostic/web/simulation-import.js');
const hp='start_utc,pv_kwh,import_kwh,export_kwh,buy_chf_kwh,sell_chf_kwh\n';
const sample=hp+'2027-01-02T00:00:00Z,2,0,2,0.3,-0.1\n2027-01-02T00:15:00Z,0,2,0,0.4,0.1\n';
const params={fixedBuy:.3,fixedSell:.1,capacity:2,chargeKW:4,dischargeKW:2,efficiency:1};
let v=replay(parse(sample),params);assert.equal(v.count,2);assert.equal(v.dynamic,1);assert.equal(v.battery.charge,1);assert.equal(v.battery.discharge,.5);assert.equal(v.battery.soc,.5);assert.ok(Math.abs(v.battery.charge-v.battery.discharge-v.battery.loss-v.battery.soc)<1e-9);assert.ok(Math.abs(v.battery.cost-.7)<1e-9);
v=replay(parse(sample),{...params,capacity:0});assert.equal(v.battery.cost,v.dynamic);assert.equal(v.battery.charge,0);
v=replay(parse(sample),{...params,efficiency:.81});assert.ok(Math.abs(v.battery.charge-v.battery.discharge-v.battery.loss-v.battery.soc)<1e-9);
v=replay(parse(sample.replace('00:15:00Z','00:30:00Z')),params);assert.equal(v.battery,null);assert.equal(v.count,2);
v=replay(parse(sample.replace('0,2,0,0.4,0.1','0,2,0,,0.1')),params);assert.equal(v.count,1);assert.equal(v.battery,null);
v=replay(parse(sample.replace('2,0,2,0.3,-0.1','2,1,2,0.3,-0.1')),params);assert.equal(v.battery,null);
assert.throws(()=>replay(parse(h+'2027-01-02T00:00:00Z,1,0,0'),params));
console.log('Rejeu : prix négatifs, limites indépendantes, conservation, zéro et lacunes OK');
for(const [start,n] of [['2027-03-27T23:00:00Z',92],['2027-10-30T22:00:00Z',100]]){
 const csv=hp+Array.from({length:n},(_,i)=>new Date(Date.parse(start)+i*900000).toISOString().replace('.000Z','Z')+',1,0,1,0.3,-0.1').join('\n');
 const r=replay(parse(csv),params);assert.equal(r.count,n);assert.ok(r.battery);assert.ok(Math.abs(r.battery.charge-r.battery.discharge-r.battery.loss-r.battery.soc)<1e-9);
}
console.log('Rejeu sur journées de 23 et 25 heures : OK');
const {thermal}=require('../haos_diagnostic/web/simulation-import.js');
const th='sample_utc,boiler_c,target_c,deadline_utc,quality\n';
let tt=thermal(th+'2027-01-02T00:00:01Z,40,50,2027-01-02T17:00:00Z,valid\n2027-01-02T00:01:00Z,,50,,unknown');assert.ok(Math.abs(tt[0].remaining-3.4883333333333333)<1e-9);assert.equal(tt[1].remaining,null);
assert.equal(thermal(th+'2027-01-02T00:00:01Z,40,50,2027-01-01T17:00:00Z,valid')[0].remaining,null);
assert.throws(()=>thermal(th+'2027-01-02T00:00:01Z,101,50,2027-01-02T17:00:00Z,valid'));
console.log('Traces thermiques : estimation idéale et cas indisponibles OK');
const {sizing,foresight}=require('../haos_diagnostic/web/simulation-import.js');
let grid=sizing(parse(sample),params,450,800,12);assert.equal(grid.annual,false);assert.equal(grid.result.length,201);assert.equal(grid.result[0].capacity,0);assert.ok(grid.result.every(x=>x.net===null));
let future=foresight(parse(sample),params);assert.ok(Math.abs(future.charge-future.discharge-future.loss-future.soc)<1e-9);assert.ok(future.soc>=0&&future.soc<=params.capacity);assert.ok(future.charge<=1&&future.discharge<=.5);
assert.equal(foresight(parse(sample.replace('00:15:00Z','00:30:00Z')),params),null);
console.log('Balayage non annualisé et référence clairvoyante faisable : OK');
const yearRows=Array.from({length:35040},(_,i)=>new Date(Date.parse('2026-12-31T23:00:00Z')+i*900000).toISOString().replace('.000Z','Z')+',0,1,0,0.3,0.1');
let annualData=parse(hp+yearRows.join('\n'));let annualGrid=sizing(annualData,params,450,800,12);assert.equal(annualGrid.annual,true);assert.equal(annualGrid.result[0].net,0);assert.equal(annualGrid.result[1].net,-(800+2*450)/12);
yearRows.splice(200,1);annualData=parse(hp+yearRows.join('\n'));assert.throws(()=>sizing(annualData,params,450,800,12));
console.log('Année civile complète uniquement et lacune refusée : OK');
let phaseTrace=thermal('sample_utc,boiler_c,target_c,deadline_utc,quality,phase\n2027-01-02T00:00:01Z,40,50,2027-01-02T17:00:00Z,valid,FIRST_SHOWER\n2027-01-02T00:01:01Z,41,50,2027-01-02T17:00:00Z,valid,VACANCES');assert.deepEqual(phaseTrace.map(x=>x.phase),['FIRST_SHOWER','VACANCES']);
assert.throws(()=>thermal('sample_utc,boiler_c,target_c,deadline_utc,quality,phase\n2027-01-02T00:00:01Z,40,50,2027-01-02T17:00:00Z,valid,WRONG'));
console.log('Phases thermiques déclarées : OK');
