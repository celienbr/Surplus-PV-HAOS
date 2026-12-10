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
      },
      differential:{state:'COMPARISON_AVAILABLE',points_observed_since_start:8,
        comparisons_since_start:1,
        last_comparison:{before_at:'2026-11-29T11:59:00+00:00',
          after_at:'2026-11-29T12:00:00+00:00',
          command_before_w:500,command_after_w:900,command_delta_w:400,
          observed_before_w:600,observed_after_w:945,observed_delta_w:345,
          residual_w:-55,observed_to_command_ratio:.863,pv_delta_w:0,
          max_report_spread_seconds:16.1,
          conclusion:'OBSERVED_TOTAL_LOAD_DELTA_NOT_BOILER_MEASUREMENT'}}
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
  assert.match(el('balance-diag-diff-state').textContent, /Comparaison indicative disponible/);
  assert.match(el('balance-diag-diff-count').textContent, /comparaisons indicatives|Comparaisons indicatives/);
  assert.match(el('balance-diag-diff-command-delta').textContent, /400 W/);
  assert.match(el('balance-diag-diff-observed-delta').textContent, /345 W/);
  assert.match(el('balance-diag-diff-residual').textContent, /-55 W/);
  assert.match(el('balance-diag-diff-ratio').textContent, /86,3 %/);
  assert.match(el('balance-diag-diff-warning').textContent, /recalibration automatique/);
  assert.equal(el('balance-diag-reasons').children.length, 2);
  const markup = fs.readFileSync(path.join(__dirname, '../haos_diagnostic/web/inputs.html'), 'utf8');
  for (const id of ['balance-diag-copy','balance-diag-copy-frozen'])
    assert.ok(markup.includes('id="' + id + '"'));
  const stamp = fixture.balance_diagnostic.inputs.checked_at;
  context.window.SurplusComfortEnergy.render({...fixture, balance_from:'https://private.invalid',
    balance_diagnostics_since_start:{CLOCK_SKEW:8, INTERVAL_ACCEPTED:0, 'sensor.private':1,
      GRID_INCONSISTENT:-1, DAC_ERROR:'secret', PV_STALE:1.5},
    balance_diagnostic:{...fixture.balance_diagnostic, token:'private-token',
      last_event:{at:stamp, reason:'https://private.invalid'}}});
  await el('balance-diag-copy').events.click();
  assert.deepEqual(JSON.parse(copied), {checked_at:stamp, balance_from:null, balance_through:null,
    last_event_at:stamp,last_event_reason:null,last_rejection_at:stamp,last_rejection_reason:'CLOCK_SKEW',
    counts:{CLOCK_SKEW:8,INTERVAL_ACCEPTED:0}});
  copied = null;
  assert.equal(el('balance-diag-copy-frozen').disabled, true);
  await el('balance-diag-copy-frozen').events.click();
  assert.equal(copied, null, 'le bouton figé ne reprend jamais le direct');

}

run().then(() => console.log('Diagnostic UI: OK')).catch(error => {
  console.error(error); process.exitCode = 1;
});
