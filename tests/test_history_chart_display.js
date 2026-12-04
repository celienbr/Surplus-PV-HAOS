'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const file = path.join(__dirname, '../haos_diagnostic/web/chart.js');
const {displayPoints, breaksPath, series} = require(file);
const p = (min, value, gap = false) => ({at:min*60000,value,gap});
for (const id of ['grid', 'pv_actual']) {
  const s = {id,points:[p(0,1),p(1,3),p(2,1)]};
  const result = displayPoints(s);
  assert(result[1].value > 2.5 && result[1].value < 3);
  assert.equal(s.points[1].value, 3);
  assert.equal(result[1].at, s.points[1].at);
  for (const points of [[p(0,1),p(1,3,true)],[p(0,1),p(1,null),p(2,3)],
      [p(0,1),p(20,3)],[p(0,1),p(1,0)],[p(0,1),p(1,-2)]])
    assert.deepEqual(displayPoints({id,points}),points);
  // Decimation may legitimately space observations apart: trust explicit gap flags.
  assert(!breaksPath(p(0,1),p(20,3),s));
  assert(breaksPath(p(0,1),p(1,3,true),s));
  assert(!breaksPath(p(0,-1),p(1,2),s));
}
const requested = series([],{}).find(s=>s.id==='requested');
assert.deepEqual(requested.dash,[]);
assert.strictEqual(displayPoints(requested),requested.points);
assert(series([],{}).find(s=>s.id==='pv').dash.length);

const elements = new Map();
function element(id='') {
  const labels = [];
  const classes = new Set();
  const ctx = new Proxy({fillText:text=>labels.push(text),measureText:text=>({width:text.length*6})},
    {get:(target,key)=>target[key]??(()=>{})});
  return {id,labels,classes,dataset:{},clientWidth:290,scrollLeft:0,style:{setProperty(){}},children:[],
    classList:{toggle:(name,on)=>on?classes.add(name):classes.delete(name)},
    getContext:()=>ctx, addEventListener(){}, setAttribute(){}, closest:()=>({open:false,addEventListener(){}}),
    querySelectorAll:()=>[], append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs}};
}
const get = id => {if(!elements.has(id))elements.set(id,element(id));return elements.get(id);};
const events = [];
const theme = {colors:()=>({solarActual:'#fa0',network:'#00f',heater:'#d20',temperature:'#080'})};
const window = {SurplusTheme:theme,addEventListener(){}};
const document = {getElementById:get,createElement:()=>element(),createTextNode:text=>text,querySelectorAll:()=>[]};
vm.runInNewContext(fs.readFileSync(file,'utf8'),{window,document,devicePixelRatio:1,requestAnimationFrame:fn=>events.push(fn),
  ResizeObserver:class{observe(){}},addEventListener(){}});
const now=Date.now();
window.SurplusChart.setHistory([{at:new Date(now-60000).toISOString(),grid_w:-300,requested_boiler_w:1000}],now,true,null,[]);
events.shift()();
const axis=get('axis-power'),graph=get('chart-power'),view=get('viewport-power');
const pinned=get('chart-band-titles');
const names=()=>pinned.children.map(s=>s.textContent);
assert.deepEqual(names(),['Production PV Solarman','Réseau gPlugK','Puissance demandée','Température du boiler']);
assert.equal(axis.style.width,'44px');
assert(!axis.labels.includes('Solarman'));
assert(!graph.labels.includes('Solarman')&&!graph.labels.includes('Réseau gPlugK'));
assert(!view.labels.length);
assert(document.getElementById('chart-fixed-legend').hidden);
get('history-in').onclick();
view.scrollLeft=75;
assert.deepEqual(names(),['Production PV Solarman','Réseau gPlugK','Puissance demandée','Température du boiler']);
assert.equal(window.SurplusChart.inspect().series.find(s=>s.id==='grid').points[0].value,-.3);
get('chart-layout').onchange({target:{value:'overlay'}});
assert(pinned.hidden);
const legend=get('chart-fixed-legend');
assert(!legend.hidden&&legend.children.some(s=>s.children.includes('Production PV Solarman')));
const command=legend.children.find(s=>s.children.includes('Puissance demandée'));
assert.equal(command.children[0].style.borderTopStyle,'solid');
console.log('Historical chart: raw data, gap-aware smoothing, fixed labels and line styles OK');
