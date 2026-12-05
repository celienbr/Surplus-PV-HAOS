const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.textContent = ''; this.children = []; this.handlers = {};
    this.classList = {toggle() {}}; this.style = {setProperty() {}};
  }
  replaceChildren(...items) {this.children = items;}
  append(...items) {this.children.push(...items);}
  addEventListener(name, fn) {this.handlers[name] = fn;}
  setAttribute() {}
}
const nodes = new Map();
const el = id => {
  if (id === 'home-boiler-power') return null;
  if (!nodes.has(id)) nodes.set(id,new Element());
  return nodes.get(id);
};
const day = '2026-12-03', yesterday = '2026-12-02';
let refresh;
const older = {day:yesterday, captured_at:'2026-12-02T13:00:00+00:00',
  data:{daily_goal_reached:true, production_kwh:3, provided_kwh:1.5}};
const current = {day, captured_at:'2026-12-03T13:00:00+00:00',
  data:{daily_goal_reached:true, production_kwh:2.2, provided_kwh:null,
    indicative_display:{pv_daily_kwh:null,requested_observed_kwh:8.8,requested_covered_seconds:3600},
    production_total_context:'HISTORY', production_through:'2026-12-03T12:10:00+00:00'}};
let live = {local_day: day, production_kwh:10, provided_kwh:4, comfort_met:false, energy_snapshot:null, energy_snapshot_error:true};
const context = {
  document:{getElementById:el,createElement:()=>new Element(),
    createTextNode:textContent=>({textContent})},
  ResizeObserver: class {observe() {} unobserve() {}},
  AbortSignal:{timeout() {}},
  fetch: async url => ({ok:true,json:async()=>{
    if (!url.includes('/archive?')) return live;
    const d = url.split('day=')[1];
    return {day:d,snapshot:d === yesterday ? older : null};
  }}),
  setInterval: fn=>{refresh=fn;}, window:{}, console
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../haos_diagnostic/web/home-boiler.js'),'utf8'),context);
const tick = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  await tick();
  const provided = el('ce-provided');
  assert.equal(el('ce-provided-label').textContent,'Déjà fournis');
  const total = el('pv-home-total'), status = el('energy-snapshot-status');
  assert.equal(total.textContent,'—');
  assert.equal(provided.textContent,'—');
  assert.match(status.textContent,/indisponible/i);
  live = {...live,energy_snapshot_error:false,energy_snapshot:current};
  await refresh();
  assert.match(el('pv-home-total').textContent,/2,2 kWh/);
  assert.equal(provided.textContent,'≈ 8,8 kWh');
  assert.match(el('energy-snapshot-status').textContent,/figé à 14:00/);
  assert.match(el('pv-home-status').textContent,/PV relevé à 13:10/);
  assert.equal(el('pv-home-bar').children.length,1);
  assert.equal(el('pv-home-bar').children[0].className,'ce-segment ce-unknown');
  assert.equal(el('pv-home-bar').children[0].style.width,'100%');
  assert.equal(el('pv-home-legend').children[0].children.at(-1).textContent,' : 2,2 kWh');
  assert.equal(el('pv-surplus-track').hidden,true);
  live = {...live,energy_snapshot_error:true,energy_snapshot:null};
  await refresh();
  assert.match(total.textContent,/2,2 kWh/);
  assert.equal(provided.textContent,'≈ 8,8 kWh');
  assert.match(status.textContent,/14:00/);
  assert.match(status.textContent,/indisponible/i);
  el('energy-prev').handlers.click(); await tick();
  assert.match(el('pv-home-total').textContent,/3,0 kWh/);
  assert.equal(provided.textContent,'1,5 kWh');
  live = {...live,production_kwh:12,provided_kwh:6}; await refresh();
  assert.match(el('pv-home-total').textContent,/3,0 kWh/);
  assert.equal(provided.textContent,'1,5 kWh');
  el('energy-prev').handlers.click(); await tick();
  assert.match(el('energy-snapshot-status').textContent,/Aucun bilan enregistré/);
  assert.equal(el('pv-home-total').textContent,'—');
  el('energy-today').handlers.click();
  assert.match(el('pv-home-total').textContent,/2,2 kWh/);
  assert.equal(provided.textContent,'≈ 8,8 kWh');
  live = {...live,energy_snapshot_error:false};
  await refresh();
  assert.match(total.textContent,/12,0 kWh/);
  assert.equal(provided.textContent,'6,0 kWh');
  assert.equal(status.textContent,'');
  live = {...live,energy_snapshot_error:true};
  await refresh();
  assert.equal(total.textContent,'—');
  assert.equal(provided.textContent,'—');
  live = {...live,energy_snapshot_error:false,energy_snapshot:current};
  await refresh();
  live = {local_day:'2026-12-04',production_kwh:9,provided_kwh:7,energy_snapshot:null,energy_snapshot_error:true};
  await refresh();
  assert.equal(total.textContent,'—');
  assert.equal(provided.textContent,'—');
  assert.match(status.textContent,/indisponible/i);
  assert.equal(el('energy-day').value,'2026-12-04');
  live = {local_day:'2026-12-04',production_kwh:0,energy_snapshot:null};
  await refresh();
  assert.match(el('pv-home-total').textContent,/0 Wh/);
  assert.equal(el('pv-home-bar').children.length,0);
  assert.equal(el('pv-home-legend').children[0].children.at(-1).textContent,' : 0 Wh');
  live = {...live, production_kwh:null}; await refresh();
  assert.equal(total.textContent,'—');
  assert.equal(el('pv-home-bar').children.length,0);
  assert.equal(el('pv-home-legend').children[0].children.at(-1).textContent,' : —');
  assert.equal(el('energy-day').value,'2026-12-04');
  console.log('Daily display snapshots and archive navigation: OK');
})().catch(e=>{console.error(e);process.exitCode=1;});
