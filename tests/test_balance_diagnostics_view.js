// Alpha.38: read-only diagnostic rendering from /api/comfort-energy.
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
    this.events = {};
  }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  addEventListener(name, callback) { this.events[name] = callback; }
  setAttribute() {}
}

async function run() {
  const elements = new Map();
  const doc = {
    getElementById(id) {
      if (id === 'home-boiler-power') return null;
      if (!elements.has(id)) elements.set(id, new Element());
      return elements.get(id);
    },
    createElement() { return new Element(); },
    createTextNode(textContent) { return {textContent}; }
  };
  const fixture = {
    balance_status:'Couverture incomplète', balance_covered_seconds:0,
    balance_diagnostics_since_start:{CLOCK_SKEW:8, COMMAND_CHANGED_AFTER_REPORT:3},
    balance_diagnostic:{
      inputs:{checked_at:'2026-11-29T12:00:00+00:00', report_spread_seconds:27,
        sync_tolerance_seconds:30,
        pv:{status:'OK',reported_at:'2026-11-29T11:59:33+00:00',age_seconds:27},
        pi:{status:'FRESH',reported_at:'2026-11-29T12:00:00+00:00',age_seconds:0},
        po:{status:'FRESH',reported_at:'2026-11-29T11:59:58+00:00',age_seconds:2},
        boiler:{status:'OK',source:'estimated_dac',reported_at:'2026-11-29T11:58:50+00:00',age_seconds:70}},
      last_event:{reason:'CLOCK_SKEW',at:'2026-11-29T12:00:00+00:00'},
      last_rejection:{reason:'CLOCK_SKEW',at:'2026-11-29T12:00:00+00:00'},
      last_balance_inconsistent:{
        checked_at:'2026-11-29T11:59:47+00:00',
        powers:{pv_w:1000,pi_w:0,po_w:200,grid_w:-200,boiler_w:1000,
          other_w:-200,injection_w:200,boiler_source:'estimated_dac',
          violations:['OTHER_LOAD_NEGATIVE']}
      }
    }
  };
  let copied = null;
  const context = {
    document:doc,
    ResizeObserver:class {observe() {} unobserve() {}},
    AbortSignal:{timeout() { return undefined; }},
    navigator:{clipboard:{async writeText(content) { copied = content; }}},
    fetch:async () => ({ok:true,json:async () => fixture}),
    setInterval() {},
    window:{},
    console,
  };
  const file = path.join(__dirname, '..', 'haos_diagnostic', 'web', 'home-boiler.js');
  vm.runInNewContext(fs.readFileSync(file, 'utf8'), context, {filename:file});
  await new Promise(resolve => setImmediate(resolve));
  const el = id => elements.get(id);
  assert.equal(el('balance-diag-coverage').textContent, '0 min');
  assert.equal(el('balance-diag-accepted').textContent, '0');
  assert.equal(el('balance-diag-rejected').textContent, '11');
  assert.equal(el('balance-diag-spread').textContent, '27 s');
  assert.match(el('balance-diag-spread-label').textContent, /limite 30 s/);
  assert.match(el('balance-diag-dominant').textContent, /Décalage des rapports/);
  assert.match(el('balance-diag-pv').textContent, /âge 27 s/);
  assert.match(el('balance-diag-power-at').textContent, /11:59:47|12:59:47/);
  assert.match(el('balance-diag-power-other').textContent, /-200 W/);
  assert.match(el('balance-diag-power-boiler').textContent, /estimation DAC/);
  assert.match(el('balance-diag-power-reason').textContent, /Autres usages négatifs/);
  assert.equal(el('balance-diag-reasons').children.length, 2);
  await el('balance-diag-copy').events.click();
  const report = JSON.parse(copied);
  assert.equal(report.counts.CLOCK_SKEW, 8);
  assert.equal(report.diagnostic.inputs.boiler.source, 'estimated_dac');
  assert.equal(report.diagnostic.last_balance_inconsistent.powers.other_w, -200);
  assert.doesNotMatch(copied, /token/i);
  assert.match(el('balance-diag-copy-result').textContent, /copié/);
}

run().then(() => console.log('Diagnostic UI: OK')).catch(error => {
  console.error(error); process.exitCode = 1;
});
