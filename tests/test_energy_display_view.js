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

async function run() {
  const indicative = {kind:'indicative_interval_estimate',pv_daily_kwh:5,
    export_observed_kwh:0.4, export_shown_kwh:0.4,
    requested_observed_kwh:2,requested_covered_seconds:600,
    interval_seconds:120,interval_status:'COVERED',
    interval_boiler_pv_kwh:0.2,interval_boiler_grid_kwh:0.1,interval_boiler_unknown_kwh:1.7,
    interval_pv_boiler_kwh:0.2,interval_pv_house_kwh:0.1,interval_pv_injection_kwh:0.05,
    interval_pv_unknown_kwh:4.65,grid_covered_seconds:900,elapsed_seconds:5400};
  const loose = await render({production_kwh:5,balance_status:'Couverture incomplète',
    balance_covered_seconds:0,balance_diagnostics_since_start:{BALANCE_INCONSISTENT:12},
    indicative_display:indicative});
  assert.equal(loose.el('ce-status').textContent, '');
  assert.match(loose.el('ce-status-detail').textContent, /Demande observée/);
  assert.match(loose.el('ce-provided').textContent, /≈/);
  assert.equal(loose.el('ce-provided-label').textContent,'Demande');
  assert.equal(loose.el('ce-provided-label').children[0].className,'diagnostic-only');
  assert.match(loose.el('ce-provided-label').children[0].textContent,/observée \(partielle\)/);
  assert.match(loose.labels('ce-legend').join(' '), /Surplus PV estimé/);
  assert.match(loose.labels('pv-home-legend').join(' '), /Boiler estimé/);
  assert.match(loose.el('pv-home-note').textContent, /Puissance boiler demandée, non mesurée/);
  assert.equal(loose.el('balance-diag-accepted').textContent, '0');
  assert.equal(loose.el('balance-diag-rejected').textContent, '12');

  const unknown = await render({production_kwh:5, indicative_display:{...indicative,
    export_shown_kwh:null,requested_observed_kwh:null,
    interval_seconds:0,interval_status:'NO_COMMON_INTERVALS',interval_pv_boiler_kwh:null}});
  assert.equal(unknown.el('pv-home-status').textContent,'Répartition indisponible');
  assert.match(unknown.el('pv-home-status-detail').textContent,/0 min communes/);
  assert.match(unknown.el('pv-home-total').textContent, /5,0 kWh/);
  assert.match(unknown.el('indicative-coverage-detail').textContent, /0 min communes.*Aucune plage cohérente/);
  assert.match(unknown.labels('pv-home-legend').join(' '), /non ventilée/);
  assert.equal(unknown.el('ce-status').textContent,'Répartition indisponible');

  const strict = await render({production_kwh:5,provided_kwh:2,pv_kwh:1,grid_kwh:1,
    other_pv_kwh:3,injection_kwh:1,indicative_display:indicative});
  assert.equal(strict.el('ce-status').textContent,'');
  assert.equal(strict.el('pv-home-status').textContent,'');
  assert.equal(strict.el('ce-provided-label').textContent,'Déjà fournis');
  assert.doesNotMatch(strict.labels('pv-home-legend').join(' '), /hypothétique/);

  // 30.11.2026: 11 accepted intervals / 1.8 min, but 0.8 kWh PV day.
  // Alpha.43 showed a full green 0,0 bar and three 0,0 PV segments.
  const partial = {
    balance_covered_seconds:108,
    balance_diagnostics_since_start:{INTERVAL_ACCEPTED:11,PV_INVALID_OR_STALE:817,BALANCE_INCONSISTENT:245},
    covered_provided_kwh:0.005,covered_pv_kwh:0.005,covered_grid_kwh:0,
    covered_production_kwh:0.02,covered_other_pv_kwh:0.01,
    covered_injection_kwh:0.005,production_kwh:0.8,
    indicative_display:{...indicative,pv_daily_kwh:0.8,
      export_observed_kwh:0.1,export_shown_kwh:0.1,
      requested_observed_kwh:0.06,
      interval_boiler_pv_kwh:0.01,interval_boiler_grid_kwh:0,interval_boiler_unknown_kwh:0.05,
      interval_pv_boiler_kwh:0.01,interval_pv_house_kwh:0.01,interval_pv_injection_kwh:0.01,
      interval_pv_unknown_kwh:0.77}
  };
  const partialView = await render(partial);
  assert.match(partialView.el('pv-home-status-detail').textContent,/≈ Répartition indicative/);
  assert.match(partialView.el('ce-status-detail').textContent,/≈ Demande observée/);
  assert.match(partialView.el('ce-provided').textContent,/≈ 60 Wh/);
  assert.match(partialView.labels('pv-home-legend').join(' '),/Boiler estimé/);
  assert.match(partialView.el('pv-home-note').textContent,/1,8 min de bilan strict/);
  assert.equal(partialView.el('balance-diag-coverage').textContent,'1,8 min');
  assert.equal(partialView.el('balance-diag-accepted').textContent,'11');

  // If the day estimate is missing, show the actual tiny covered energy in Wh.
  const partialOnly = await render({...partial, indicative_display:{}});
  assert.equal(partialOnly.el('ce-status').textContent,'Bilan partiel');
  assert.match(partialOnly.el('ce-status-detail').textContent,/Sur les périodes couvertes · 5 Wh/);
  assert.equal(partialOnly.el('pv-home-status').textContent,'Bilan partiel : la barre couvre 20 Wh seulement');
  assert.match(partialOnly.el('pv-home-status-detail').textContent,/Sur les périodes couvertes · 20 Wh/);
  assert.match(partialOnly.labels('pv-home-legend').join(' '),/Autoconsommée : 15 Wh/);
  assert.match(partialOnly.labels('pv-home-legend').join(' '),/Injectée au réseau : 5 Wh/);
  assert.match(partialOnly.labels('pv-archive-device-legend').join(' '),/Autres usages, non détaillés : 10 Wh/);
  const site = await render({...partial, site_pv:{seconds:1800,self_kwh:.4,export_kwh:.1}});
  assert.equal(site.el('pv-home-total').textContent,'0,8 kWh');
  assert.match(site.el('pv-home-status').textContent,/Estimation PV \/ réseau : 0,5 kWh sur les périodes couvertes/);
  assert.match(site.labels('pv-home-legend').join(' '),/Autoconsommée : 0,4 kWh/);
  assert.match(site.labels('pv-home-legend').join(' '),/Injectée au réseau : 0,1 kWh/);
  assert.match(site.el('pv-archive-device-title').textContent,/périodes couvertes/);
  const noDevice = await render({production_kwh:2.9,site_pv:{seconds:60,self_kwh:.02,export_kwh:0}});
  assert.equal(noDevice.el('pv-archive-devices').hidden,true);
  assert.match(noDevice.labels('pv-home-legend').join(' '),/Injectée au réseau : 0 Wh/);
}

run().then(() => console.log('Indicative visual fallback: OK')).catch(error => {
  console.error(error); process.exitCode = 1;
});
