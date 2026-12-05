'use strict';
const assert=require('node:assert/strict');
const {view,render}=require('../haos_diagnostic/web/home-summary.js');
const now=Date.parse('2026-12-05T10:25:00Z');
const base={
 updated_at:new Date(now-3000).toISOString(),status:'OK',communication_healthy:true,meter_w:-820,meter_age_s:5,
 options:{weather_min_c:55,max_age_seconds:60,grid_backup_enabled:false},
 output_control:{mode:'AUTO_REEL',enabled:true,auto_requested_power_w:1800}
};
const evaluate=(p=base,t=50.8,manual)=>view(p,t,manual,now);
const ok=evaluate();
assert.equal(ok.gridTitle,'Injection réseau');
assert.equal(ok.gridValue,'820 W');
assert.match(ok.gridNote,/8 s/);
assert.equal(ok.mode,'Auto');
assert.equal(ok.boilerLabel,'Puissance demandée');
assert.match(ok.boilerNote,/chauffe réelle non confirmée/);
assert.match(ok.comfortNote,/4[.,]2 °C/);
assert.equal(evaluate({...base,meter_w:400}).gridTitle,'Import réseau');
assert.equal(evaluate({...base,meter_w:0}).gridValue,'0 W');
for(const patch of [{meter_w:null},{meter_age_s:59},{status:'POWER_UNKNOWN'},{updated_at:''},{communication_healthy:false}]){
 const row=evaluate({...base,...patch});assert.equal(row.gridValue,'Indisponible');
 if(patch.updated_at===undefined)assert.equal(row.boilerLabel,'Puissance demandée');
 assert.equal(row.temperature,ok.temperature);
}
assert.equal(evaluate({...base,output_control:{mode:'AUTO_REEL',enabled:false}}).boilerValue,'—');
assert.equal(evaluate({...base,output_control:{...base.output_control,startup_pending:true}}).boilerValue,'—');
assert.equal(evaluate({...base,output_control:{...base.output_control,dac_recovery:{pending:true}}}).boilerValue,'—');
assert.equal(evaluate({...base,output_control:{mode:'MANUEL_REEL'}},50.8,{nominalWatts:2000}).boilerLabel,'Consigne nominale estimée');
assert.equal(evaluate(base,null).comfortNote,'Confort non vérifiable.');
assert.equal(evaluate(base,55).comfortNote,'Température de confort atteinte.');
assert.match(evaluate(base,54.98).comfortNote,/moins de/);
assert.equal(evaluate(null,null).boilerValue,'—');
assert.equal(evaluate(null,null).temperature,'—');
const items=new Map();
const doc={getElementById(id){if(!items.has(id))items.set(id,{dataset:{}});return items.get(id);}};
render(doc,base,50.8,null,now);
assert.equal(items.get('home-summary-grid').dataset.available,'true');
render(doc,null);
assert.equal(items.get('home-summary-grid').dataset.available,'false');
assert.equal(items.get('home-summary-gridValue').textContent,'Indisponible');
assert.equal(items.get('home-summary-boilerNote').hidden,true);
console.log('Home summary: signed grid, freshness, independent states, offline and nominal/manual distinction OK');
