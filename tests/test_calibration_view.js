"use strict";
/* Source-level DOM and mode-gating smoke checks, no physical or API outputs. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const web = path.join(__dirname, '..', 'haos_diagnostic', 'web');
const boiler = fs.readFileSync(path.join(web, 'boiler.html'), 'utf8');
const dashboard = fs.readFileSync(path.join(web, 'dashboard.js'), 'utf8');
const theme = fs.readFileSync(path.join(web, 'theme.css'), 'utf8');
const server = fs.readFileSync(path.join(__dirname, '..', 'haos_diagnostic', 'app', 'diagnostic_server.py'), 'utf8');

// All active unattended/supervised step-calibration entry points are gone;
// only manual curve configuration and passive diagnostics remain.
assert.doesNotMatch(boiler, /night-calibration|Calibrage automatique supervisé/);
assert.doesNotMatch(server, /night_calibration|\/api\/night-calibration/);
assert.equal(fs.existsSync(path.join(web, 'night-calibration.js')), false);
assert.match(boiler, /id="output-calibration"/);

// NORMAL hides diagnostic-only; DIAGNOSTIC must resynchronize the iframe even
// when the parent changed display mode before the iframe load completed.
assert.match(theme, /html\[data-view-mode="normal"\] \.diagnostic-only\{display:none!important\}/);
assert.match(dashboard, /function syncBoilerFrameView\(\)/);
assert.match(dashboard, /child\.SurplusViewMode\.set\(window\.SurplusViewMode\.selected\(\)\)/);
assert.match(dashboard, /boilerFrame\.addEventListener\('load',[\s\S]*?syncBoilerFrameView\(\)/);
assert.match(dashboard, /window\.addEventListener\('surplus-view-change',[\s\S]*?syncBoilerFrameView\(\)/);

console.log('Manual curve retained, automatic calibration removed; Normal/Diagnostic iframe synchronization: OK (static).');
