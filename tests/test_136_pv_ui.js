'use strict';
// Synthetic parity test. Requires Python stdlib and Node only in the test environment.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {execFileSync}=require('node:child_process');
const generated=JSON.parse(execFileSync('python3',['-c',`
import json, sys
sys.path.insert(0, 'tests/current')
from test_136_pv_model import fixture
from haos_diagnostic.app.pv_home_model import model, decorate_snapshot
from haos_diagnostic.app.telemetry_export import comfort_energy
data=fixture()
data['pv_home_model']=model(data)
from datetime import datetime
out=comfort_energy(data,datetime.fromisoformat(data['calculation_cutoff']).timestamp())
snap=decorate_snapshot({'day':data['local_day'],'captured_at':data['calculation_cutoff'],
                        'data':{k:v for k,v in data.items() if k!='pv_home_model'}})
frozen=comfort_energy({'local_day':data['local_day'],'energy_snapshot':snap},
                      datetime.fromisoformat(data['calculation_cutoff']).timestamp())
fallback=fixture()
fallback['site_pv']['self_kwh']=2.0
fallback_snap=decorate_snapshot({'day':fallback['local_day'],'captured_at':fallback['calculation_cutoff'],'data':fallback})
fallback_out=comfort_energy({'local_day':fallback['local_day'],'energy_snapshot':fallback_snap},
                            datetime.fromisoformat(fallback['calculation_cutoff']).timestamp())
print(json.dumps({'ui':data,'telemetry':out['pv_home'],'snapshot':snap,'frozen':frozen['pv_home'],
                  'fallback_snapshot':fallback_snap,'fallback':fallback_out['pv_home']}))
`],{encoding:'utf8'}));
class Element {
 constructor(){this.textContent='';this.children=[];this.handlers={};this.classList={toggle(){}};this.style={setProperty(){}};}
 replaceChildren(...items){this.children=items;} append(...items){this.children.push(...items);}
 addEventListener(name,fn){this.handlers[name]=fn;} setAttribute(){}
}
const nodes=new Map(),el=id=>{if(id==='home-boiler-power')return null;if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
let live={...generated.ui,energy_snapshot:null},refresh;
const ctx={document:{getElementById:el,createElement:()=>new Element(),createTextNode:textContent=>({textContent})},
 ResizeObserver:class{observe(){}unobserve(){}},navigator:{clipboard:{async writeText(){}}},
 AbortSignal:{timeout(){}},fetch:async()=>({ok:true,json:async()=>live}),
 setInterval:fn=>{refresh=fn},window:{},console};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../haos_diagnostic/web/home-boiler.js'),'utf8'),ctx);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function legend(){
 return el('pv-home-legend').children.map(row=>row.textContent+row.children.map(x=>x.textContent).join(' ')).join(' ');
}
(async()=>{
 await tick();
 assert.equal(generated.telemetry.boiler_kwh,.963);
 assert.ok(Math.abs(generated.telemetry.other_kwh-3.147)<1e-9);
 assert.equal(generated.telemetry.export_kwh,.3);
 assert.match(legend(),/1,0 kWh/);assert.match(legend(),/3,1 kWh/);assert.match(legend(),/0,3 kWh/);
 // Explicitly exercise use of the response model, with the raw input kept
 // unchanged. This sentinel is not a physically valid scenario.
 live={...live,pv_home_model:{...live.pv_home_model,self_kwh:2.063}};
 await refresh();
 assert.match(legend(),/1,1 kWh/);
 // Old frozen payload without the model uses the pre-existing path.
 const data={...generated.ui};delete data.pv_home_model;
 live={local_day:data.local_day,energy_snapshot:{day:data.local_day,captured_at:data.calculation_cutoff,data}};
 await refresh();
 assert.match(legend(),/3,1 kWh/);
 live={local_day:data.local_day,energy_snapshot:generated.snapshot};
 await refresh();
 assert.equal(generated.frozen.status,'FROZEN');
 assert.equal(generated.frozen.boiler_kwh,.963);
 assert.match(legend(),/3,1 kWh/);
 live={local_day:data.local_day,energy_snapshot:generated.fallback_snapshot};
 await refresh();
 assert.equal(generated.fallback.source,'SITE_FALLBACK');
 assert.equal(generated.fallback.unattributed_kwh,2);
 assert.match(legend(),/2,0 kWh/);
 assert.equal(el('pv-boiler-separate').hidden,false);
 console.log('PV LIVE/FROZEN model, fallback and legacy UI parity: OK');
})().catch(error=>{console.error(error);process.exitCode=1;});
