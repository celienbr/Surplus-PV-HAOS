// Alpha.43: indicative visual fallback is visibly separate from strict ledger.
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

async function run() {
  const indicative = {kind:'indicative_upper_hypothesis',pv_daily_kwh:5,
    export_observed_kwh:0.4, export_shown_kwh:0.4,
    requested_observed_kwh:2,requested_covered_seconds:600,
    pv_to_boiler_upper_kwh:2,boiler_non_pv_hypothesis_kwh:0,
    pv_other_unattributed_kwh:2.6,grid_covered_seconds:900,elapsed_seconds:5400};
  const loose = await render({production_kwh:5,balance_status:'Couverture incomplète',
    balance_covered_seconds:0,balance_diagnostics_since_start:{BALANCE_INCONSISTENT:12},
    indicative_display:indicative});
  assert.match(loose.el('ce-status').textContent, /Hypothèse graphique/);
  assert.match(loose.el('ce-provided').textContent, /≈/);
  assert.equal(loose.el('ce-provided-label').textContent,'Demande observée (partielle)');
  assert.match(loose.labels('ce-legend').join(' '), /PV : plafond hypothétique/);
  assert.match(loose.labels('pv-home-legend').join(' '), /Boiler : plafond hypothétique/);
  assert.match(loose.el('pv-home-note').textContent, /pas une attribution réelle|sans preuve de consommation réelle/);
  assert.equal(loose.el('balance-diag-accepted').textContent, '0');
  assert.equal(loose.el('balance-diag-rejected').textContent, '12');

  const unknown = await render({production_kwh:5, indicative_display:{...indicative,
    export_shown_kwh:null,pv_to_boiler_upper_kwh:null,requested_observed_kwh:null}});
  assert.match(unknown.el('pv-home-status').textContent,/indicative/);
  assert.match(unknown.labels('pv-home-legend').join(' '), /non ventilée/);
  assert.equal(unknown.el('ce-status').textContent,'Répartition indisponible');

  const strict = await render({production_kwh:5,provided_kwh:2,pv_kwh:1,grid_kwh:1,
    other_pv_kwh:3,injection_kwh:1,indicative_display:indicative});
  assert.equal(strict.el('ce-status').textContent,'');
  assert.equal(strict.el('pv-home-status').textContent,'');
  assert.equal(strict.el('ce-provided-label').textContent,'Déjà fournis');
  assert.doesNotMatch(strict.labels('pv-home-legend').join(' '), /hypothétique/);
}

run().then(() => console.log('Indicative visual fallback: OK')).catch(error => {
  console.error(error); process.exitCode = 1;
});
