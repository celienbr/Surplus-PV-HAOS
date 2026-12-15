'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const file = path.join(__dirname, '../haos_diagnostic/web/chart.js');
const {displayPoints, breaksPath, series, displayRuns, curveControls, gridDiagnosticText} = require(file);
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
const measured = [p(0,1),p(1,3),p(2,3),p(3,-2),p(4,-1),p(5,null),p(6,1),p(7,2,true)];
const runs=displayRuns({id:'grid',points:measured});
assert.deepEqual(runs.map(run=>run.map(point=>point.at)),[[0,60000,120000,180000,240000],[360000],[420000]]);
for(const run of runs) for(let i=1;i<run.length;i++){
  const a=run[i-1],b=run[i],c=curveControls(run,i);
  assert(a.at<c[0]&&c[0]<c[2]&&c[2]<b.at);
  for(const control of [c[1],c[3]])
    assert(control>=Math.min(a.value,b.value)&&control<=Math.max(a.value,b.value));
}
assert.equal(measured[1].value,3);
const readings=series([{at:new Date(0).toISOString(),grid_w:80,requested_boiler_w:80,grid_gap_before:true}],{});
assert(readings.find(s=>s.id==='grid').points[0].gap);
assert(!readings.find(s=>s.id==='requested').points[0].gap);
assert.equal(gridDiagnosticText(undefined),'');
assert.match(gridDiagnosticText({archived_samples:0,unusable_samples:0,recording_gaps:0,gap_threshold_s:180}),/aucun relevé archivé/);
assert.match(gridDiagnosticText({archived_samples:412,unusable_samples:18,recording_gaps:2,gap_threshold_s:180}),/18 relevés sans puissance exploitable sur 412 ; 2 coupures/);
const html=fs.readFileSync(path.join(__dirname,'../haos_diagnostic/web/inputs.html'),'utf8');
assert.match(html,/id="history-grid-diagnostic" class="muted diagnostic-only"/);
const requested = series([],{}).find(s=>s.id==='requested');
assert.deepEqual(requested.dash,[]);
assert.strictEqual(displayPoints(requested),requested.points);
assert(series([],{}).find(s=>s.id==='pv').dash.length);

const elements = new Map();
const stops=[];
function element(id='') {
  const labels = [];
  const classes = new Set();
  const ctx = new Proxy({createLinearGradient:()=>({addColorStop:(...args)=>stops.push(args)}),fillText:text=>labels.push(text),measureText:text=>({width:text.length*6})},
    {get:(target,key)=>target[key]??(()=>{})});
  return {id,labels,classes,dataset:{},clientWidth:290,scrollLeft:0,style:{setProperty(){}},children:[],
    classList:{toggle:(name,on)=>on?classes.add(name):classes.delete(name)},
    getContext:()=>ctx, addEventListener(){}, setAttribute(){}, closest:()=>({open:false,addEventListener(){}}),
    querySelectorAll:()=>[], append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs}};
}
const get = id => {if(!elements.has(id))elements.set(id,element(id));return elements.get(id);};
const events = [];
const theme = {colors:()=>({solarActual:'#fa0',network:'#00f',gridImport:'#ffdb56',gridExport:'#62df99',heater:'#d20',temperature:'#080'})};
const window = {SurplusTheme:theme,addEventListener(){}};
const document = {getElementById:get,createElement:()=>element(),createTextNode:text=>text,querySelectorAll:()=>[]};
vm.runInNewContext(fs.readFileSync(file,'utf8'),{window,document,devicePixelRatio:1,requestAnimationFrame:fn=>events.push(fn),
  ResizeObserver:class{observe(){}},addEventListener(){}});
const now=Date.now();
window.SurplusChart.setHistory([{at:new Date(now-60000).toISOString(),grid_w:-300,requested_boiler_w:1000}],now,true,null,[],{'6h':{archived_samples:30,unusable_samples:1,recording_gaps:0,gap_threshold_s:180},'24h':{archived_samples:80,unusable_samples:2,recording_gaps:3,gap_threshold_s:180}});
events.shift()();
assert(!get('chart-fixed-legend').hidden);
assert.match(get('history-grid-diagnostic').textContent,/2 relevés sans puissance exploitable sur 80/);
get('chart-range').onchange({target:{value:'6h'}});
get('chart-legend').children.find(b=>b.dataset.series==='boiler_temp').onclick();
get('chart-layout').onchange({target:{value:'bands'}});

const axis=get('axis-power'),graph=get('chart-power'),view=get('viewport-power');
const pinned=get('chart-band-titles');
const names=()=>pinned.children.map(s=>s.textContent);
assert.deepEqual(names(),['Réseau gPlugK','Production PV Solarman','Puissance demandée','Température du boiler']);
assert.equal(axis.style.width,'44px');
assert.deepEqual(stops.slice(0,4),[[0,'#ffdb56'],[.5,'#ffdb56'],[.5,'#62df99'],[1,'#62df99']]);
assert.deepEqual(pinned.children[0].children[0].children.map(label=>label.textContent),['+ Import','− Export']);
assert(!axis.labels.includes('Solarman'));
assert(!graph.labels.includes('Solarman')&&!graph.labels.includes('Réseau gPlugK'));
assert(!view.labels.length);
assert(document.getElementById('chart-fixed-legend').hidden);
get('history-in').onclick();
view.scrollLeft=75;
assert.deepEqual(names(),['Réseau gPlugK','Production PV Solarman','Puissance demandée','Température du boiler']);
assert.equal(window.SurplusChart.inspect().series.find(s=>s.id==='grid').points[0].value,-.3);
get('chart-layout').onchange({target:{value:'overlay'}});
assert(pinned.hidden);
const legend=get('chart-fixed-legend');
assert(!legend.hidden&&legend.children.some(s=>s.children.includes('PV mesuré')));
const command=legend.children.find(s=>s.children.includes('Demande boiler'));
assert.equal(command.children[0].style.borderTopStyle,'solid');
assert.match(get('history-grid-diagnostic').textContent,/1 relevé sans puissance exploitable sur 30/);
get('chart-range').onchange({target:{value:'24h'}});
assert.match(get('history-grid-diagnostic').textContent,/2 relevés sans puissance exploitable sur 80 ; 3 coupures/);
get('chart-range').onchange({target:{value:'future'}});
assert.equal(get('history-grid-diagnostic').textContent,'');
console.log('Historical chart: raw data, gap-aware smoothing, fixed labels and line styles OK');
