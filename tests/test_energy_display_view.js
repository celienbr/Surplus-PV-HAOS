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
  assert.equal(loose.el('ce-status').textContent, 'Répartition indisponible');
  assert.match(loose.el('ce-status-detail').textContent, /Demande observée/);
  assert.equal(loose.el('ce-provided').textContent, '—');
  assert.match(loose.labels('ce-legend').join(' '), /Solaire \(PV\) : —/);
  assert.match(loose.labels('pv-home-legend').join(' '), /non ventilée/);
  assert.equal(loose.el('balance-diag-accepted').textContent, '0');
  assert.equal(loose.el('balance-diag-rejected').textContent, '12');

  const unknown = await render({production_kwh:5, indicative_display:{...indicative,
    export_shown_kwh:null,requested_observed_kwh:null,
    interval_seconds:0,interval_status:'NO_COMMON_INTERVALS',interval_pv_boiler_kwh:null}});
  assert.equal(unknown.el('pv-home-status').textContent,'Répartition indisponible');

  assert.match(unknown.el('pv-home-total').textContent, /5,0 kWh/);
  assert.match(unknown.el('indicative-coverage-detail').textContent, /0 min communes.*Aucune plage cohérente/);
  assert.match(unknown.labels('pv-home-legend').join(' '), /non ventilée/);
  assert.equal(unknown.el('ce-status').textContent,'Répartition indisponible');

  const strict = await render({production_kwh:5,provided_kwh:2,pv_kwh:1,grid_kwh:1,
    other_pv_kwh:3,injection_kwh:1,indicative_display:indicative});
  assert.equal(strict.el('ce-status').textContent,'');
  assert.equal(strict.el('pv-home-status').textContent,'');
  assert.equal(strict.el('ce-provided-label').textContent,'Énergie sur périodes couvertes');
  assert.match(strict.labels('ce-legend').join(' '),/Import réseau attribué : 0 Wh.*Origine non attribuée : 1,0 kWh/);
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
  assert.match(partialView.el('pv-home-status-detail').textContent,/1 min commune/);
  assert.match(partialView.el('ce-status-detail').textContent,/Demande observée/);
  assert.match(partialView.el('ce-provided').textContent,/^5 Wh$/);
  assert.match(partialView.labels('pv-home-legend').join(' '),/Vers le boiler : 5 Wh/);

  assert.equal(partialView.el('balance-diag-coverage').textContent,'1,8 min');
  assert.equal(partialView.el('balance-diag-accepted').textContent,'11');

  // If the day estimate is missing, show the actual tiny covered energy in Wh.
  const partialOnly = await render({...partial, indicative_display:{}});
  assert.match(partialOnly.el('ce-status').textContent,/Bilan partiel/);
  assert.match(partialOnly.labels('ce-legend').join(' '),/Solaire \(PV\) : 5 Wh.*Import réseau attribué : 0 Wh/);
  const boilerGray = await render({...partial,indicative_display:{requested_observed_kwh:8.4}});
  assert.equal(boilerGray.el('ce-provided').textContent,'5 Wh');
  assert.match(boilerGray.labels('ce-legend').join(' '),/Solaire \(PV\) : 5 Wh/);
  assert.match(partialOnly.el('pv-home-status').textContent,/20 Wh sur les périodes couvertes/);
  assert.match(partialOnly.labels('pv-home-legend').join(' '),/Autres usages attribués : 10 Wh/);
  const site = await render({...partial, site_pv:{seconds:1800,self_kwh:.4,export_kwh:.1}});
  assert.equal(site.el('pv-home-total').textContent,'0,8 kWh');
  assert.match(site.labels('pv-home-legend').join(' '),/Autoconsommation non attribuée : 0,4 kWh/);
  assert.doesNotMatch(site.labels('pv-home-legend').join(' '),/Vers le boiler/);
  const unified = await render({...partial, production_kwh:6.6,
    unified_pv:{seconds:10000, boiler_kwh:1.4, other_kwh:.3, unknown_kwh:4,export_kwh:.7}});
  assert.match(unified.el('pv-home-status').textContent,/6,4 kWh sur les périodes couvertes/);
  assert.match(unified.el('pv-home-self').textContent,/5,7 kWh/);
  assert.equal(unified.el('pv-home-bar').children.length,4);
  assert.match(unified.labels('pv-home-legend').join(' '),/Vers le boiler : 1,4 kWh.*Autres usages attribués : 0,3 kWh.*Autoconsommation non attribuée : 4,0 kWh.*Injection réseau : 0,7 kWh/);
  const reproduced = await render({
    ...partial, covered_provided_kwh:1, covered_pv_kwh:.9, covered_grid_kwh:.1,
    covered_production_kwh:1.6, covered_other_pv_kwh:.3, covered_injection_kwh:.4,
    balance_source:'Commande DAC confirmée et étalonnée (estimation)',
    balance_through:'2026-12-08T11:00:00+00:00',
    indicative_display:{...indicative,interval_boiler_pv_kwh:1.9},
    unified_pv:{seconds:10000, attributed_seconds:108,
      attribution_through:'2026-12-08T11:00:00+00:00',
      boiler_kwh:.9,other_kwh:.3,unknown_kwh:3.6,export_kwh:.4}
  });
  assert.match(reproduced.labels('pv-home-legend').join(' '),/Vers le boiler : 0,9 kWh/);
  assert.match(reproduced.labels('ce-legend').join(' '),/Solaire \(PV\) : 0,9 kWh/);
  assert.match(reproduced.labels('ce-legend').join(' '),/Origine non attribuée : 0,1 kWh|Origine non attribuée : 100 Wh/);
  assert.match(reproduced.el('ce-provided-label').textContent,/estimée \(DAC\)/);
  const counted = {seconds:28805,through:'2026-12-08T07:00:05+00:00',boiler_kwh:1,
    other_kwh:.5,unknown_kwh:1.5,export_kwh:1,import_kwh:2,production_kwh:4};
  const indexView = await render({production_kwh:4,counter_pv:counted});
  assert.match(indexView.el('pv-home-status').textContent,/Index réseau.*08:00:05/);
  assert.equal(indexView.el('pv-home-bar').children.length,4);
  assert.match(indexView.el('pv-home-self').textContent,/3,0 kWh/);
  assert.match(indexView.el('pv-home-note').textContent,/Import réseau sur la même période : 2,0 kWh/);
  assert.doesNotMatch(indexView.labels('pv-home-legend').join(' '),/import/i);
  const noAttribution = await render({production_kwh:4,counter_pv:{...counted,
    boiler_kwh:0,other_kwh:0,unknown_kwh:3,attribution_available:false}});
  assert.match(noAttribution.labels('pv-home-legend').join(' '),/Vers le boiler : —/);
  assert.match(noAttribution.labels('ce-legend').join(' '),/Solaire \(PV\) : —/);
  const fallback = await render({production_kwh:4,counter_pv:{...counted,seconds:60},
    site_pv:{seconds:120,self_kwh:.4,export_kwh:.1}});
  assert.doesNotMatch(fallback.el('pv-home-status').textContent,/Index réseau/);
  assert.match(fallback.labels('pv-home-legend').join(' '),/Autoconsommation non attribuée/);

  const independent = await render({ ...partial, covered_pv_kwh:1.9, production_kwh:4,
    boiler_total:{kwh:2.4,seconds:1200,elapsed_seconds:2400,status:'BACKUP_CONFIRMED',
      source_seconds:{estimated:1200},through:'2026-12-08T11:05:00+00:00'},
    boiler_attribution:{seconds:600,total_kwh:1,boiler_kwh:.9,grid_kwh:0,unknown_kwh:.1,
      other_kwh:.3,export_kwh:.2,through:'2026-12-08T11:00:00+00:00'} });
  assert.match(independent.el('ce-provided').textContent,/2,4 kWh/);
  assert.match(independent.el('ce-note').textContent,/1200 s sur 2400 s/);
  assert.match(independent.el('ce-status-detail').textContent,/Appoint acquitté/);
  assert.match(independent.labels('ce-legend').join(' '),/Solaire \(PV\) : 0,9 kWh/);
  assert.match(independent.labels('pv-home-legend').join(' '),/Vers le boiler : 0,9 kWh/);
  assert.equal(independent.el('ce-bar').children[0].style.width,'90%');
  const terrain = {production_kwh:1.1,production_through:'2026-12-09T14:50:00Z',
    boiler_total:{kwh:6.7,seconds:10000,elapsed_seconds:57000,status:'ACK_EXPIRED',
      source_seconds:{estimated:10000},through:'2026-12-09T14:41:35Z'},
    boiler_attribution:{subset_of_boiler_total:true,seconds:540,total_kwh:.014,boiler_kwh:.014,
      grid_kwh:0,unknown_kwh:0,other_kwh:.030,export_kwh:.018,through:'2026-12-09T14:41:35Z'}};
  const incident = await render({...terrain, production_kwh:3.7,
    site_pv:{seconds:8000,self_kwh:3.3,export_kwh:.4},
    boiler_total:{...terrain.boiler_total,kwh:8.4},
    boiler_attribution:{...terrain.boiler_attribution,seconds:4320,total_kwh:.6,boiler_kwh:.6,
      through:'2026-01-20T12:30:00+01:00'}});
  assert.match(incident.labels('ce-legend').join(' '),/Solaire \(PV\) : 0,6 kWh/);
  assert.match(incident.labels('ce-legend').join(' '),/réseau.*périodes qualifiées.*0 Wh.*7,8 kWh/i);
  assert.match(incident.el('pv-boiler-separate').textContent,/hors de la barre.*0,6 kWh.*72 min/i);
  assert.match(incident.labels('pv-home-legend').join(' '),/3,3 kWh.*0,4 kWh/);
  assert.equal(incident.el('pv-home-total').textContent,'3,7 kWh');
  assert.equal(incident.el('pv-home-bar').children.length,2);
  const field = await render(terrain);
  assert.equal(field.el('pv-home-total').textContent,'1,1 kWh');
  assert.match(field.el('pv-home-status').textContent,/Bilan partiel : 62 Wh/);
  assert.match(field.labels('ce-legend').join(' '),/Origine non attribuée : 6,7 kWh/);
  assert.match(field.el('ce-status').textContent,/import attribué uniquement sur cette période/);
  assert.ok(Math.abs(parseFloat(field.el('ce-bar').children[0].style.width) - .014/6.7*100) < 1e-9);
  const network = await render({...terrain,boiler_attribution:{...terrain.boiler_attribution,
    total_kwh:.214,grid_kwh:.2}});
  assert.match(network.labels('ce-legend').join(' '),/Import réseau attribué sur périodes qualifiées : 0,2 kWh/);
  const countedIndependent = await render({...terrain,counter_pv:{seconds:10000,production_kwh:1.1,export_kwh:.4}});
  assert.match(countedIndependent.el('pv-home-status').textContent,/Index réseau.*distinct/);
  assert.match(countedIndependent.labels('pv-home-legend').join(' '),/Autoconsommation non attribuée : 0,7 kWh/);
  assert.doesNotMatch(countedIndependent.labels('pv-home-legend').join(' '),/Vers le boiler : 14 Wh/);
  const oldIndependent = await render({...terrain,boiler_attribution:{...terrain.boiler_attribution,
    subset_of_boiler_total:undefined}});
  assert.match(oldIndependent.el('ce-status').textContent,/Périmètre distinct/);
  assert.equal(oldIndependent.el('ce-bar').children[0].style.width,'100%');
  const zero = await render({ ...partial, boiler_total:{kwh:0,seconds:10,status:'ZERO_CONFIRMED'},
    boiler_attribution:null });
  assert.equal(zero.el('ce-provided').textContent,'0 Wh');
  assert.match(zero.labels('pv-home-legend').join(' '),/Vers le boiler : —/);
  assert.match(zero.labels('ce-legend').join(' '),/Solaire \(PV\) : —/);

}

run().then(() => console.log('One PV bar and partial boiler attribution: OK')).catch(error => {
  console.error(error); process.exitCode = 1;
});
