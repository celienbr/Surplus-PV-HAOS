"use strict";
(() => {
  const get = id => document.getElementById(id);
  const start = get('night-start'), stop = get('night-stop');
  if (!start || !stop) return;
  let token = null, active = false, busy = false, lastState = null;
  const checks = ['night-confirm-hardware', 'night-confirm-grid', 'night-confirm-house'];
  const error = get('night-error'), status = get('night-state'), points = get('night-points');

  function render(session, lastReport) {
    const s = session || {}, report = (s.state === 'IDLE' ? lastReport : s) || s;
    active = s.state === 'RUNNING';
    lastState = s.state;
    start.disabled = busy || active || !checks.every(id => get(id).checked);
    stop.disabled = busy || !active;
    status.textContent = `État : ${s.state || 'INCONNU'} · ${s.reason || '—'}` +
      (active ? ` · Palier ${s.level_index}/${s.level_count} · phase ${s.phase} · ${s.phase_samples} relevé(s)` : '') +
      (Number.isFinite(s.last_grid_w) ? ` · réseau ${s.last_grid_w} W` : '') +
      ' · PV absent déclaré par l’utilisateur (non vérifié par le logiciel)';
    const entries = report.measurements || [];
    const rows = entries.map(p => `${p.percent} % · ${p.current_ma} mA : ${p.estimated_boiler_w} W estimés` +
      ` (base ${p.baseline_before_w} → ${p.baseline_after_w} W, avec palier ${p.during_w} W)`);
    if (report.curve_proposal) {
      rows.push('\nProposition (non validée, non appliquée) :');
      rows.push(JSON.stringify(report.curve_proposal));
      rows.push('Point 0 W / 4 mA extrapolé et non mesuré.');
    } else if (entries.length) {
      rows.push('Courbe non exploitable automatiquement : vérifier la monotonie des paliers et les relevés.');
    }
    points.textContent = rows.join('\n') || 'Aucun point mesuré.';
  }

  async function read() {
    try {
      const response = await fetch('./api/night-calibration', {cache: 'no-store'});
      if (!response.ok) throw Error('HTTP ' + response.status);
      const data = await response.json();
      token = data.token;
      if (!busy) render(data.session, data.last_report);
      if (!active && lastState === 'ABORTED' && !error.textContent)
        error.textContent = 'Mesure interrompue. Vérifier l’état matériel avant toute nouvelle utilisation.';
    } catch (e) {
      active = false;
      status.textContent = 'Connexion perdue. État matériel inconnu ; la surveillance serveur ordonne l’arrêt après expiration.';
      error.textContent = String(e);
    }
  }

  async function post(command) {
    if (!token) throw Error('Jeton de session indisponible');
    const response = await fetch('./api/night-calibration', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({command, token}), cache: 'no-store'
    });
    if (!response.ok) {
      let detail = '';
      try { detail = (await response.json()).error || ''; } catch (_e) {}
      throw Error(detail || `Commande refusée (HTTP ${response.status})`);
    }
  }

  start.addEventListener('click', async () => {
    if (busy || active || !checks.every(id => get(id).checked)) return;
    if (!window.confirm('Démarrer les paliers du boiler jusqu’à 100 % du DAC, avec import réseau possible ? Je confirme moi-même l’absence de production solaire et la stabilité des autres usages. Garder ce navigateur ouvert au premier plan.')) return;
    busy = true; error.textContent = ''; start.disabled = true;
    try {
      await post({action: 'start', confirmed: true,
        grid_import_accepted: true, stable_load_confirmed: true});
    } catch (e) { error.textContent = String(e); }
    finally { busy = false; await read(); }
  });

  stop.addEventListener('click', async () => {
    if (busy) return;
    busy = true; error.textContent = '';
    try { await post({action: 'stop'}); }
    catch (e) { error.textContent = String(e); }
    finally { busy = false; await read(); }
  });

  checks.forEach(id => get(id).addEventListener('change', () => {
    start.disabled = busy || active || !checks.every(key => get(key).checked);
  }));

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden' && active && token) {
      // No automatic resume when the user switches apps or locks the phone.
      navigator.sendBeacon?.('./api/night-calibration', new Blob(
        [JSON.stringify({token, command: {action: 'stop'}})], {type: 'application/json'}));
    }
  });

  async function loop() {
    if (active && !busy && document.visibilityState === 'visible') {
      try { await post({action: 'keepalive'}); }
      catch (e) { error.textContent = String(e); }
    }
    await read();
  }
  start.disabled = true;
  stop.disabled = true;
  read();
  setInterval(loop, 5000);
})();
