// Alpha.52: indicative visual fallback is visibly separate from strict ledger.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.textContent = '';
    this.children = [];
    this.classList = {toggle() {}};
    this.style = {setProperty() {}};
  }
  replaceChildren(...items) { this.children = items; }
  append(...items) { this.children.push(...items); }
  addEventListener() {}
  setAttribute() {}
}

async function render(fixture) {
  const elements = new Map();
  const context = {
    document: {
      getElementById(id) {
        if (id === 'home-boiler-power') return null;
        if (!elements.has(id)) elements.set(id, new Element());
        return elements.get(id);
      },
      createElement() { return new Element(); },
      createTextNode(textContent) { return {textContent}; }
    },
    ResizeObserver: class {observe() {} unobserve() {}},
    AbortSignal: {timeout() {}},
    fetch: async () => ({ok:true, json: async () => fixture}),
    setInterval() {},
    window: {},
    console
  };
  const file = path.join(__dirname, '..', 'haos_diagnostic', 'web', 'home-boiler.js');
  vm.runInNewContext(fs.readFileSync(file, 'utf8'), context, {filename:file});
  await new Promise(resolve => setImmediate(resolve));
  const el = id => elements.get(id);
  const labels = id => el(id).children.map(item => item.children.map(part => part.textContent).join(''));
  return {el,labels};
}

(async()=>{
 const fixture={boiler_total:{kwh:2,seconds:3600,elapsed_seconds:3600,status:'DAC_CONFIRMED',source_seconds:{estimated:3600},through:'2027-01-01T10:00:00Z'},estimated_boiler_attribution:{estimated_origin:true,subset_of_boiler_total:true,seconds:3600,total_kwh:2,boiler_kwh:.4,grid_kwh:.6,unknown_kwh:1,grid_fallback_kwh:0,through:'2027-01-01T10:00:00Z'}};
 const view=await render(fixture);const labels=view.labels('ce-legend').join(' ');assert.match(labels,/Origine non attribuée.*1,0 kWh/);assert.match(labels,/Réseau.*0,6 kWh/);assert.doesNotMatch(view.el('ce-status').textContent,/Repli réseau/);assert.match(view.el('ce-status').textContent,/Origine non attribuée/);console.log('Origine inconnue distincte du réseau : OK');
})().catch(e=>{console.error(e);process.exitCode=1});
