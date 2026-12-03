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
  data:{daily_goal_reached:true, production_kwh:3}};
const current = {day, captured_at:'2026-12-03T13:00:00+00:00',
  data:{daily_goal_reached:true, production_kwh:5}};
let live = {local_day: day, production_kwh:10, comfort_met:false, energy_snapshot:current};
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
  assert.match(el('pv-home-total').textContent,/5,0 kWh/);
  assert.match(el('energy-snapshot-status').textContent,/figé à 14:00/);
  el('energy-prev').handlers.click(); await tick();
  assert.match(el('pv-home-total').textContent,/3,0 kWh/);
  live = {...live,production_kwh:12}; await refresh();
  assert.match(el('pv-home-total').textContent,/3,0 kWh/);
  el('energy-prev').handlers.click(); await tick();
  assert.match(el('energy-snapshot-status').textContent,/Aucun bilan enregistré/);
  assert.equal(el('pv-home-total').textContent,'—');
  el('energy-today').handlers.click();
  assert.match(el('pv-home-total').textContent,/5,0 kWh/);
  live = {local_day:'2026-12-04',production_kwh:0,energy_snapshot:null};
  await refresh();
  assert.match(el('pv-home-total').textContent,/0 Wh/);
  assert.equal(el('energy-day').value,'2026-12-04');
  console.log('Daily display snapshots and archive navigation: OK');
})().catch(e=>{console.error(e);process.exitCode=1;});
