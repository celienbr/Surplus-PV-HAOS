"use strict";
/* Source-level DOM and mode-gating smoke checks, no physical or API outputs. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const web = path.join(__dirname, '..', 'haos_diagnostic', 'web');
const boiler = fs.readFileSync(path.join(web, 'boiler.html'), 'utf8');
const dashboard = fs.readFileSync(path.join(web, 'dashboard.js'), 'utf8');
const theme = fs.readFileSync(path.join(web, 'theme.css'), 'utf8');
const calibration = fs.readFileSync(path.join(web, 'night-calibration.js'), 'utf8');

// Calibration must be unique, diagnostic-only and discoverable near the top
// of the pilot controls, before manual/comfort settings on narrow screens.
assert.equal((boiler.match(/id="night-calibration"/g) || []).length, 1);
assert.match(boiler, /<details class="diagnostic-only" id="night-calibration">/);
assert.ok(boiler.indexOf('id="night-calibration"') > boiler.indexOf('<h2>Commande Boiler</h2>'));
assert.ok(boiler.indexOf('id="night-calibration"') < boiler.indexOf('id="manual-settings"'));
assert.match(boiler, /Je garantis l’absence de production solaire/);
assert.doesNotMatch(calibration, /SolarMan/);

// NORMAL hides diagnostic-only; DIAGNOSTIC must resynchronize the iframe even
// when the parent changed display mode before the iframe load completed.
assert.match(theme, /html\[data-view-mode="normal"\] \.diagnostic-only\{display:none!important\}/);
assert.match(dashboard, /function syncBoilerFrameView\(\)/);
assert.match(dashboard, /child\.SurplusViewMode\.set\(window\.SurplusViewMode\.selected\(\)\)/);
assert.match(dashboard, /boilerFrame\.addEventListener\('load',[\s\S]*?syncBoilerFrameView\(\)/);
assert.match(dashboard, /window\.addEventListener\('surplus-view-change',[\s\S]*?syncBoilerFrameView\(\)/);

console.log('Calibration panel and Normal/Diagnostic iframe synchronization: OK (static).');
