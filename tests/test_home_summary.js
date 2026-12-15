const assert=require('node:assert/strict');
const {view}=require('../haos_diagnostic/web/home-summary.js');
const now=Date.parse('2026-12-05T12:00:00Z');
const at=new Date(now-5000).toISOString(), valid_until=new Date(now+10000).toISOString();
const reading=(value,extra={})=>({status:'OK',value,at,valid_until,...extra});
const power=reading(3200);
const flow=reading(2400,{pv_at:at,grid_at:at,pv_ac_w:3200,export_w:800,topology_verified:true});
const payload={pv_actual:{power,energy_today:reading(9.4)},self_consumption:{available:true,topology_verified:true,power:flow}};
const summary=(details=flow,flags={})=>view({...payload,self_consumption:{...payload.self_consumption,...flags,power:details}},now);
const good=summary();
assert.deepEqual([good.pv,good.today,good.local,good.exported,good.ratio],[3200,9.4,2400,800,75]);
assert.equal(good.expiry,now+10000);
for (const [details,flags] of [[flow,{topology_verified:false}],[{...flow,grid_at:new Date(now-46000).toISOString()}],[{...flow,value:2500}],[{...flow,status:'STALE'}],[{...flow,export_w:-1}],[{...flow,pv_at:null}],[{...flow,valid_until:at}],[{...flow,topology_verified:false}]]) {
 const x=summary(details,flags);assert.equal(x.pv,3200);assert.equal(x.ratio,null);assert.equal(x.local,null);assert.equal(x.exported,null);
}
const zero=view({pv_actual:{power:reading(0),energy_today:reading(0)},self_consumption:{available:true,topology_verified:true,power:{...flow,value:0,pv_ac_w:0,export_w:0}}},now);
assert.deepEqual([zero.pv,zero.today,zero.local,zero.exported,zero.ratio],[0,0,0,0,null]);
assert.match(zero.note,/Pas de production/);
assert.equal(view(payload,now+10001).pv,null);assert.equal(view(null,now).local,null);
const midnight=Date.parse('2026-12-05T23:00:01Z');
const oldDay=reading(9.4,{at:'2026-12-05T22:59:58Z',valid_until:'2026-12-06T00:00:00Z'});
assert.equal(view({pv_actual:{energy_today:oldDay}},midnight).today,null);
console.log('Accueil PV : cohérence, fraîcheur, minuit, zéro, montage non confirmé et absence OK');

assert.equal(good.imported,null);
assert.equal(summary({...flow,grid_w:-800}).imported,0);
assert.equal(summary({...flow,grid_w:300}).imported,null);
assert.equal(summary({...flow,grid_w:300,export_w:0,value:3200}).imported,300);
assert.equal(summary({...flow,grid_w:300,export_w:0,value:3200,status:'STALE'}).imported,null);

// gPlugK status is independent of the PV calculation and each direction
// must either be qualified by two reports or by its own fresh report.
const {gridView}=require('../haos_diagnostic/web/home-summary.js');
const sensor=(kw,age,health=age<60?'FRESH':'STALE')=>({kw,health,reported_at:new Date(now-age*1000).toISOString()});
const status={updated_at:at,meter_age_s:5,meter_w:2355,communication_healthy:true,measurement_coverage:'ONE_RECENT',
 options:{max_age_seconds:60},sensors:{pi:sensor(2.355,10),po:sensor(0,90)}};
const pair=m=>[m.imported,m.exported];
const grid=(fields={},time=now)=>gridView({...status,...fields},time);
assert.deepEqual(pair(grid()),[2355,null]);
assert.equal(grid().expiry,now+49950);
assert.deepEqual(pair(grid({status:'FAULT'})),[2355,null]); // unrelated thermal fault
assert.deepEqual(pair(grid({meter_w:-800,sensors:{pi:sensor(0,90),po:sensor(.8,10)}})),[null,800]);
assert.deepEqual(pair(grid({meter_w:0,sensors:{pi:sensor(0,10),po:sensor(0,90)}})),[0,null]);
assert.deepEqual(pair(grid({meter_w:0,sensors:{pi:sensor(0,90),po:sensor(0,10)}})),[null,0]);
assert.deepEqual(pair(grid({meter_w:0,measurement_coverage:'TWO_RECENT',sensors:{pi:sensor(0,10),po:sensor(0,10)}})),[0,0]);
assert.deepEqual(pair(grid({measurement_coverage:'TWO_RECENT',sensors:{pi:sensor(2.355,10),po:sensor(0,11)}})),[2355,0]);
for(const fields of [
 {meter_w:null}, {communication_healthy:false}, {meter_age_s:61}, {updated_at:'invalid'},
 {measurement_coverage:'NONE'}, {sensors:{pi:sensor(2.355,-3),po:sensor(0,90)}},
 {sensors:{pi:sensor(2.355,10),po:sensor(.8,90)}},
 {sensors:{pi:sensor(2.355,10),po:sensor(0,90,'INVALID')}},
 {sensors:{pi:sensor(2.355,61,'FRESH'),po:sensor(0,90)}},
 {measurement_coverage:'TWO_RECENT',sensors:{pi:sensor(2.355,10),po:sensor(.8,10)}},
 {meter_w:-2355}, {meter_age_s:null}, {options:{}}
])assert.deepEqual(pair(grid(fields)),[null,null],JSON.stringify(fields));
assert.deepEqual(pair(grid({},now+49951)),[null,null]);
console.log('#126: import/export independently qualified, zero, ambiguity and expiry OK');
