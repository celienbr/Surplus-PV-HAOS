/* Surplus PV Alpha.27 — home boiler gauge, using the same API contract as the
 * complete Boiler screen. The private preview intercepts these calls locally. */
(() => {
  'use strict';
  const slider = document.getElementById('home-boiler-power');
  if (!slider) return;
  const value = document.getElementById('home-boiler-power-value');
  const label = document.getElementById('home-boiler-power-label');
  const hint = document.getElementById('home-boiler-power-hint');
  const result = document.getElementById('home-boiler-command-result');
  let token = null, canAdjust = false, editing = false, busy = false;
  const valid = n => typeof n === 'number' && Number.isFinite(n);
  const clamp = n => Math.max(0, Math.min(100, n));
  const watts = n => Math.round(n).toLocaleString('fr-CH') + ' W';

  function paint(percent, text, explanation) {
    const safe = valid(percent) ? clamp(percent) : 0;
    slider.value = String(Math.round(safe));
    slider.style.setProperty('--home-level', safe + '%');
    const setting=document.getElementById('dac-setting-value');
    if(setting)setting.textContent=valid(percent)?Math.round(percent)+' %':'—';
    value.textContent = text;
    const demand=document.getElementById('tile-demand');
    if(demand)demand.textContent=text.split(' · ')[0];
    hint.textContent = explanation;
  }

  // The POST response is only an acceptance. Correlate the subsequent
  // status with the session, revision and write counter observed before it.
  // No identifier in this API can prove physical current or heating.
  let latest = null, attempt = null, resultTimer, acceptedOutcome = false;
  const unproved = 'Commande acceptée ; acquittement DAC non confirmé. Chauffe non vérifiée.';
  function finish(message) {
    clearTimeout(resultTimer);
    attempt = null;
    result.textContent = message;
  }
  function expire(message, delay) {
    clearTimeout(resultTimer);
    resultTimer = setTimeout(() => finish(message), Math.max(0, delay));
  }
  function invalid(output,status) {
    if(output.error || output.dac?.error || output.dac?.communication==='FAULT' ||
       status.heartbeat?.state==='DEFAUT' || status.application_health?.alarms?.some(a=>a.id==='A002'&&a.state==='DEFAUT'))
      return 'Défaut actif : commande non confirmée.';
    if(output.startup_pending || output.dac_recovery?.pending)
      return 'Reprise en attente : commande non confirmée.';
    if(output.mode==='AUTO')return 'ARRÊT : commande manuelle non confirmée.';
    if(output.mode!=='MANUEL_REEL')return 'Mode manuel quitté : commande non confirmée.';
    if(status.boiler_temperature_diagnostic?.status!=='FRESH')
      return 'Mesure non validée : commande non confirmée.';
    return null;
  }
  function reconcile(output,status,requestStarted) {
    if(!valid(requestStarted))return;
    const fault=invalid(output,status);
    if(!attempt){
      if(acceptedOutcome&&fault){acceptedOutcome=false;finish(fault);}
      return;
    }
    if(requestStarted<attempt.sent)return;
    if(fault){acceptedOutcome=false;finish(fault);return;}
    if(status.weather_toggle_token!==attempt.token){acceptedOutcome=false;finish('Session modifiée : commande non confirmée.');return;}
    // A poll issued before the POST completed may describe an earlier state.
    if(!valid(attempt.accepted)||requestStarted<attempt.accepted)return;
    const old=attempt.before, now=performance.now();
    const age=output.last_ack_age_s, max=status.options?.max_age_seconds;
    const expected=attempt.percent===0?0:4+16*attempt.percent/100;
    const matches=output.enabled===true&&output.requested_mode==='MANUEL'&&
      output.manual_percent===attempt.percent&&output.requested_ma===expected;
    const proof=matches&&old&&attempt.beforeToken===attempt.token&&Number.isSafeInteger(old.revision)&&Number.isSafeInteger(old.i2c_writes)&&
      output.revision===old.revision+1&&output.i2c_writes===old.i2c_writes+1&&
      output.last_i2c?.result==='ACK'&&valid(old.last_i2c?.end_ns)&&
      valid(output.last_i2c.end_ns)&&output.last_i2c.end_ns>old.last_i2c.end_ns&&
      output.dac?.driver==='gp8600'&&output.dac.ready===true&&output.dac.communication==='ACK'&&
      output.dac.last_acknowledged_ma===expected&&valid(age)&&age>=0&&valid(max)&&max>0&&
      age*1000<=now-attempt.sent&&age*1000+now-requestStarted<max*1000;
    if(!proof){
      finish(matches?unproved:'Commande acceptée ; état manuel différent ou non confirmé. Chauffe non vérifiée.');
      return;
    }
    result.textContent='Consigne acceptée · DAC acquitté (I²C) ; chauffe non vérifiée.';
    expire(unproved,max*1000-age*1000-(now-requestStarted));
  }

  function renderLiveGauge(output, status) {
    const gauge=document.getElementById('boiler-live-gauge'), track=document.getElementById('boiler-live-track');
    if(!gauge || !track)return;
    let n=null;
    const at=Date.parse(status.updated_at), age=Date.now()-at;
    const fresh=Number.isFinite(at) && age>=-2000 && age<=45000;
    if(fresh && !output.error && !output.startup_pending && !output.dac_recovery?.pending){
      if(output.mode==='MANUEL_REEL' && output.enabled===true && valid(output.manual_percent) &&
         output.manual_percent>=0 && output.manual_percent<=100 && valid(output.max_power_w) && output.max_power_w>0)
        n=output.manual_percent*output.max_power_w/100;
      else if(output.mode==='AUTO_REEL' && output.enabled===true && valid(output.auto_requested_power_w))
        n=output.auto_requested_power_w;
      else if(output.mode==='AUTO' && output.enabled===false)n=0;
    }
    if(!valid(n)||n<0||n>6000)n=null;
    track.dataset.unknown=String(n===null);
    track.style.setProperty('--level', (n===null?0:n/60)+'%');
    const text=n===null?'Indisponible':watts(n);
    document.getElementById('boiler-live-value').textContent=text;
    track.setAttribute('aria-valuetext',text);
    if(n===null)track.removeAttribute('aria-valuenow');else track.setAttribute('aria-valuenow',String(Math.round(n)));
  }
  function render(output = {}, status = {}, requestStarted) {
    renderLiveGauge(output,status);
    latest = {output,status};
    reconcile(output,status,requestStarted);
    if ((busy || editing) && !invalid(output,status)) return;
    if(invalid(output,status))editing=false;
    token = output.token || status.weather_toggle_token || token;
    const manual = output.mode === 'MANUEL_REEL';
    canAdjust = manual && !output.startup_pending && !output.error && !output.dac_recovery?.pending &&
      status.boiler_temperature_diagnostic?.status === 'FRESH' && !!token;
    slider.disabled = busy || !canAdjust;
    slider.classList.toggle('is-adjustable', canAdjust);
    slider.setAttribute('aria-label', manual ? 'Régler la commande manuelle du DAC, en pourcentage' : 'Puissance demandée, lecture seule');
    label.textContent = manual ? 'Commande demandée' : 'Puissance demandée';
    if (manual) {
      const accepted = output.enabled === true && !output.error && !output.startup_pending &&
        !output.dac_recovery?.pending && valid(output.manual_percent) ? clamp(output.manual_percent) : null;
      const note = output.error ? 'Défaut actif : réglage suspendu.' :
        output.startup_pending ? 'Reprise en attente : réglage suspendu.' :
        !canAdjust ? 'Réglage indisponible : mesure non validée.' :
        output.heat_requested ? 'Glissez le curseur puis relâchez pour appliquer la consigne DAC.' :
        'Consigne mémorisée ; aucune chauffe demandée actuellement. Glissez pour la modifier.';
      const nominal = accepted !== null && valid(output.max_power_w) && output.max_power_w > 0 ?
        ' · '+watts(accepted * output.max_power_w / 100)+' estimés' : '';
      paint(accepted, accepted === null ? '—' : Math.round(accepted) + ' % DAC'+nominal, note);
      return;
    }
    if (output.error || output.startup_pending || output.dac_recovery?.pending) {
      paint(null, '—', 'Commande non confirmée : '+(output.reason||'vérification nécessaire.'));
    } else if (output.mode === 'AUTO') {
      paint(0, '0 W', 'ARRÊT · bargraphe en lecture seule.');
    } else if (output.mode === 'AUTO_REEL') {
      const requested = output.enabled === false ? 0 : output.auto_requested_power_w;
      const percent = valid(requested) && valid(output.max_power_w) && output.max_power_w > 0 ?
        100 * requested / output.max_power_w : null;
      paint(percent, valid(requested) ? watts(requested) : '—',
        output.error ? 'Commande suspendue : défaut de commande.' : 'AUTO · bargraphe en lecture seule (commande, non mesure).');
    } else {
      paint(null, '—', 'État de la commande non confirmé.');
    }
  }

  slider.addEventListener('input', () => {
    if (!canAdjust || busy) return;
    editing = true;
    acceptedOutcome=false;
    finish('');
    const percent = clamp(Number(slider.value));
    paint(percent, Math.round(percent) + ' % DAC', 'Relâchez pour appliquer cette consigne manuelle.');
  });
  slider.addEventListener('change', async () => {
    if (!canAdjust || busy) return;
    busy = true;
    editing = true;
    slider.disabled = true;
    const percent = clamp(Number(slider.value));
    acceptedOutcome=false;
    const current = attempt = {percent, token, before:latest?.output,
      beforeToken:latest?.status.weather_toggle_token,sent:performance.now()};
    result.textContent = 'Envoi de la consigne…';
    expire('Réponse tardive : commande non confirmée.',12000);
    let rejected=false;
    try {
      const response = await fetch('./api/output', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({token, command: {action: 'manual', percent}})
      });
      if (!response.ok) {
        rejected=true;
        const error = await response.json().catch(() => ({}));
        throw new Error(error.error || 'Commande refusée');
      }
      if(attempt===current){
        current.accepted=performance.now();
        acceptedOutcome=true;
        result.textContent = 'Commande acceptée ; état en cours de vérification.';
        expire(unproved,12000);
      }
    } catch (error) {
      const message='Réglage refusé ou non confirmé : '+error.message;
      if(attempt===current)finish(message);
      else if(rejected)result.textContent+=' · '+message;
    } finally {
      busy = false;
      editing = false;
      if (typeof window.surplusRefreshDashboard === 'function')
        await window.surplusRefreshDashboard();
    }
  });

  function offline() {
    canAdjust = false;
    editing = false;
    slider.disabled = true;
    slider.classList.remove('is-adjustable');
    renderLiveGauge({},{});
    latest=null;
    acceptedOutcome=false;
    finish('Communication indisponible : commande non confirmée.');
    paint(null, '—', 'Communication indisponible : réglage désactivé.');
  }
  window.SurplusHomeBoiler = {render, offline};
})();

/* Read-only energy views, sharing the same solar boiler value. */
(() => {
  const el = id => document.getElementById(id);
  if (!el('ce-bar')) return;
  const valid = n => typeof n === 'number' && Number.isFinite(n) && n >= 0;
  const num = n => n.toLocaleString('fr-CH', {minimumFractionDigits:1, maximumFractionDigits:1});
  // In a tiny accepted interval, one-decimal kWh rounds every part to 0,0.
  const kwh = n => valid(n) ? (n > 0 && n < 0.001 ?
    (n < 0.00001 ? '< 0,01' : (n * 1000).toLocaleString('fr-CH', {maximumFractionDigits:2})) + ' Wh' :
    n < 0.1 ? Math.round(n * 1000) + ' Wh' : num(n) + ' kWh') : '—';
  const matchesTotal = (total, ...parts) => [total, ...parts].every(valid) &&
    Math.abs(parts.reduce((sum, part) => sum + part, 0) - total) < 0.001;
  const when = value => new Date(value).toLocaleString('fr-CH', {timeZone:'Europe/Zurich'});
  const whenSafe = value => value && Number.isFinite(new Date(value).getTime()) ? when(value) : '—';
  const rejectLabels = {
    TOPOLOGY_UNVERIFIED:'Topologie de l’autoconsommation non confirmée',
    PV_INVALID_OR_STALE:'Production PV absente, invalide ou périmée',
    PV_STALE:'Dernier rapport PV trop ancien',
    GRID_NOT_TWO_RECENT:'Aucune combinaison Pi/Po récente et exploitable',
    GRID_INACTIVE_DIRECTION_UNVERIFIED:'Le canal Pi/Po inactif ne confirme pas une valeur nulle',
    GRID_INCONSISTENT:'Mesures Pi/Po incompatibles avec le bilan réseau',
    GRID_STALE_OR_FUTURE:'Rapport gPlugK périmé ou situé dans le futur',
    BOILER_METER_INVALID:'Compteur dédié du boiler non valide',
    DAC_ESTIMATE_UNAVAILABLE:'Estimation DAC du boiler indisponible',
    DAC_FAULT_LATCHED:'Défaut DAC mémorisé',
    DAC_RECOVERY_PENDING:'Rétablissement du DAC en cours',
    DAC_COMFORT_BACKUP_NOT_ATTRIBUTABLE:'Appoint confort non attribuable à la commande',
    HEARTBEAT_NOT_CONFIRMED:'Heartbeat / driver de sortie non confirmé',
    DAC_NO_CONFIRMED_COMMAND:'Aucune commande DAC confirmée',
    DAC_ERROR:'Erreur de communication DAC',
    DAC_AUTO_SUSPENDED:'Commande AUTO suspendue',
    DAC_OUTPUT_NOT_ENABLED:'Sortie physique non autorisée ou mode incompatible',
    DAC_NOT_READY_OR_UNSUPPORTED:'DAC non prêt ou non pris en charge',
    DAC_CURVE_NOT_CONFIRMED:'Courbe puissance/courant non confirmée',
    DAC_ACK_ABSENT_OR_STALE:'Acquittement DAC absent ou périmé',
    DAC_ACK_COMMAND_MISMATCH:'Commande et acquittement DAC différents',
    DAC_CURVE_OUTSIDE_RANGE:'Commande hors courbe DAC',
    COMMAND_CHANGED_AFTER_REPORT:'Commande boiler modifiée après un relevé',
    CLOCK_SKEW:'Décalage des rapports supérieur à la limite de synchronisation',
    GRID_EVENT_NO_PV_PAIR:'Aucun rapport PV utilisable près du relevé réseau',
    GRID_EVENT_QUEUE_OVERFLOW:'Trop de relevés réseau non traités ; continuité réinitialisée',
    INVALID_OBSERVATION:'Donnée ou horodatage invalide',
    BALANCE_INCONSISTENT:'Bilan énergétique incohérent',
    TIMESTAMPS_UNCHANGED:'Rapports identiques au contrôle précédent',
    TIMESTAMP_NOT_ADVANCING:'Un horodatage ne progresse pas',
    INTERVAL_INVALID_OR_TOO_LONG:'Intervalle nul, inversé ou supérieur à 180 secondes',
    COMMAND_OR_SOURCE_CHANGED:'Transition de commande ou de source boiler',
    COMMAND_TRANSITION_UNCOVERED:'Transition DAC hors période calculable : intervalle écarté',
    GRID_DIRECTION_OR_EPOCH_CHANGED:'Transition import/export ou nouvelle période réseau',
    INTERVAL_DUPLICATE:'Intervalle déjà enregistré',
    INTERVAL_ACCEPTED:'Intervalle accepté',
    PV_CONVENTION_INTERVAL_ACCEPTED:'Intervalle accepté avec convention PV absente',
    PV_CONVENTION_RECEIPT_MISSING:'Convention PV : date de réception manquante',
    WAITING_NEXT_SAMPLE:'Premier relevé valide ; attente du suivant'
  };
  const indicativeReason = {
    TOPOLOGY_UNCONFIRMED: 'Topologie PV/réseau non confirmée.',
    PV_SOURCE_UNCONFIGURED: 'Capteur de puissance PV non configuré.',
    PV_READINGS_UNUSABLE: 'Aucune plage de puissance PV exploitable.',
    NO_COMMON_INTERVALS: 'Aucune plage cohérente commune au PV, au réseau et à la consigne du boiler.',
    HISTORY_READ_ERROR: 'Lecture de l’historique indicatif indisponible.',
    COVERED: 'Plages PV, réseau et consigne exploitables.'
  };
  const indicativeDuration = seconds => valid(seconds) ?
    (seconds > 0 && seconds < 60 ? '< 1 min commune' :
      Math.floor(seconds / 60).toLocaleString('fr-CH') + ' min communes') : null;
  const indicativeCoverage = data => {
    const estimate = data.indicative_display || {};
    const splitNote = estimate.interval_status === 'COVERED' ? {
      PV_TOTAL_UNAVAILABLE: 'Le total PV journalier est indisponible.',
      INTERVAL_PARTS_EXCEED_PV_TOTAL: 'Les parts calculées dépassent le total PV journalier ; origine laissée non attribuée.'
    }[estimate.interval_pv_split_status] : null;
    return [indicativeDuration(estimate.interval_seconds),
      indicativeReason[estimate.interval_status] || 'État de couverture non disponible.', splitNote]
      .filter(Boolean).join(' · ');
  };
  let liveDiagnostic = null;
  const liveCopyButton = el('balance-diag-copy');
  if (liveCopyButton) {
    liveCopyButton.disabled = true;
    liveCopyButton.addEventListener('click', () =>
      copyDiagnostic(liveDiagnostic, 'Diagnostic en direct copié.'));
  }
  function liveDate(value) {
    return typeof value === 'string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.test(value) &&
      Number.isFinite(Date.parse(value)) ? value : null;
  }
  function liveReason(value) {
    return typeof value === 'string' && (value === 'INTERVAL_ACCEPTED' || Object.hasOwn(rejectLabels, value))
      ? value : null;
  }
  const acceptedReasons = new Set(['INTERVAL_ACCEPTED', 'PV_CONVENTION_INTERVAL_ACCEPTED']);
  function safeObservation(item, kind) {
    item = item || {};
    const statuses = kind === 'grid' ? ['FRESH','STALE','UNAVAILABLE','ERROR','UNKNOWN'] :
      ['OK','STALE','UNAVAILABLE','ERROR','INVALID','UNKNOWN'];
    const age = item.age_seconds;
    return {status:statuses.includes(item.status) ? item.status : null,
      age_seconds:typeof age === 'number' && Number.isFinite(age) && Math.abs(age) <= 604800 ? age : null};
  }
  function renderBalanceDiagnostic(data) {
    if (!el('balance-diagnostic')) return;
    if (el('indicative-coverage-detail'))
      el('indicative-coverage-detail').textContent = 'Estimation indicative : ' + indicativeCoverage(data);
    const snapshot = data.balance_diagnostic || {};
    const inputs = snapshot.last_event && Object.hasOwn(snapshot.last_event, 'inputs') ?
      (snapshot.last_event.inputs || {}) : (snapshot.inputs || {});
    const counts = data.balance_diagnostics_since_start || {};
    const last = snapshot.last_event || {}, evidence = last.inputs || {};
    const power = evidence.powers?.boiler_w;
    liveDiagnostic = {
      checked_at:liveDate(inputs.checked_at), balance_from:liveDate(data.balance_from),
      balance_through:liveDate(data.balance_through),
      last_event_at:liveDate(snapshot.last_event?.at), last_event_reason:liveReason(snapshot.last_event?.reason),
      last_rejection_at:liveDate(snapshot.last_rejection?.at),
      last_rejection_reason:liveReason(snapshot.last_rejection?.reason),
      interval_start:liveDate(last.interval?.start_at), interval_end:liveDate(last.interval?.end_at),
      convention_pv:evidence.pv_convention === true,
      pv:safeObservation(evidence.pv, 'pv'), pi:safeObservation(evidence.pi, 'grid'),
      po:safeObservation(evidence.po, 'grid'), boiler:safeObservation(evidence.boiler, 'boiler'),
      boiler_source:['measured','estimated_dac'].includes(evidence.boiler?.source) ? evidence.boiler.source : null,
      boiler_w:typeof power === 'number' && Number.isFinite(power) && power >= 0 && power <= 100000 ? power : null,
      counts:Object.fromEntries(Object.entries(counts).filter(([reason, count]) =>
        liveReason(reason) && Number.isSafeInteger(count) && count >= 0))
    };
    if (liveCopyButton) liveCopyButton.disabled = false;
    const totals = Object.entries(counts).filter(([key, count]) =>
      !acceptedReasons.has(key) && Number.isSafeInteger(count) && count > 0)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const accepted = [...acceptedReasons].reduce((sum, key) => sum +
      (Number.isSafeInteger(counts[key]) && counts[key] >= 0 ? counts[key] : 0), 0);
    const rejected = totals.reduce((sum, [, count]) => sum + count, 0);
    const minutes = valid(data.balance_covered_seconds) ?
      (data.balance_covered_seconds / 60).toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' min' : '—';
    const spread = inputs.report_spread_seconds;
    if (el('balance-diag-spread-label'))
      el('balance-diag-spread-label').textContent =
        'Écart des relevés / limite ' +
        (Number.isFinite(inputs.sync_tolerance_seconds) ? inputs.sync_tolerance_seconds : 15) + ' s';
    el('balance-diag-coverage').textContent = minutes;
    el('balance-diag-accepted').textContent = String(accepted);
    el('balance-diag-rejected').textContent = String(rejected);
    el('balance-diag-spread').textContent = typeof spread === 'number' && Number.isFinite(spread) ?
      spread.toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' s' : '—';
    el('balance-diag-summary').textContent = (data.balance_status || 'Service du bilan non disponible.') +
      (data.balance_source ? ' · '+data.balance_source : '');
    el('balance-diag-dominant').textContent = totals.length ?
      'Motif de refus le plus fréquent : ' + (rejectLabels[totals[0][0]] || totals[0][0]) +
      ' (' + totals[0][1] + ' fois depuis le démarrage).' :
      'Aucun motif de refus enregistré depuis le démarrage.';
    const event = snapshot.last_event;
    const lastReject = snapshot.last_rejection;
    el('balance-diag-events').textContent = [
      event ? 'Dernier résultat : ' + (rejectLabels[event.reason] || event.reason) + ' · ' + whenSafe(event.at) : null,
      event?.interval ? 'Bornes du dernier intervalle considéré : ' + whenSafe(event.interval.start_at) + ' → ' + whenSafe(event.interval.end_at) : null,
      event?.inputs?.pv_convention ? 'Convention comptable PV absente ou périmée' : null,
      lastReject ? 'Dernier refus : ' + (rejectLabels[lastReject.reason] || lastReject.reason) + ' · ' + whenSafe(lastReject.at) : null,
      data.balance_through ? 'Dernière période couverte jusqu’au ' + whenSafe(data.balance_through) : null
    ].filter(Boolean).join(' | ') || 'Aucun contrôle achevé depuis le démarrage.';
    el('balance-diag-check').textContent = whenSafe(inputs.checked_at);
    const source = (key, fallback) => {
      const item = inputs[key] || {};
      const age = typeof item.age_seconds === 'number' && Number.isFinite(item.age_seconds) ?
        ' · âge ' + item.age_seconds.toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' s' : '';
      return (item.status || 'Non vérifié') + ' · rapport ' + whenSafe(item.reported_at) + age + (fallback || '');
    };
    el('balance-diag-pv').textContent = source('pv');
    el('balance-diag-pi').textContent = source('pi');
    el('balance-diag-po').textContent = source('po');
    const boiler = inputs.boiler || {};
    const boilerPower = inputs.powers?.boiler_w;
    el('balance-diag-boiler').textContent = source('boiler',
      ' · ' + (boiler.source === 'measured' ? 'puissance mesurée' :
        'puissance estimée via DAC') +
      (typeof boilerPower === 'number' && Number.isFinite(boilerPower) && boilerPower >= 0 && boilerPower <= 100000 ?
        ' · ' + boilerPower.toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' W' : ' · puissance indisponible') +
      (boiler.reason ? ' · ' + (rejectLabels[boiler.reason] || boiler.reason) : ''));
    // Preserve the last incoherent operands even if the most recent attempt
    // fails another gate. Only values from the same checked attempt are shown.
    const inconsistent = snapshot.last_balance_inconsistent || {};
    const powers = inconsistent.powers || {};
    const watt = key => typeof powers[key] === 'number' && Number.isFinite(powers[key]) ?
      powers[key].toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' W' : '—';
    el('balance-diag-power-at').textContent = inconsistent.checked_at ?
      'Dernier refus BALANCE_INCONSISTENT : ' + whenSafe(inconsistent.checked_at) :
      'Aucun bilan incohérent chiffré depuis ce démarrage.';
    for (const key of ['pv', 'pi', 'po', 'grid', 'boiler', 'other', 'injection'])
      el('balance-diag-power-' + key).textContent = watt(key + '_w') +
        (key === 'boiler' && powers.boiler_w != null ?
          (powers.boiler_source === 'measured' ? ' (mesurée)' : ' (estimation DAC)') : '');
    const violations = Array.isArray(powers.violations) ? powers.violations : [];
    const descriptions = {
      PV_NEGATIVE:'Production PV négative',
      BOILER_NEGATIVE:'Puissance boiler négative',
      OTHER_LOAD_NEGATIVE:'Autres usages négatifs : puissance PV + import − injection insuffisante pour le boiler déclaré',
      EXPORT_EXCEEDS_PV:'Injection supérieure à la production PV déclarée'
    };
    el('balance-diag-power-reason').textContent = inconsistent.checked_at ?
      (violations.length ? 'Inégalité(s) constatée(s) : ' +
        violations.map(code => descriptions[code] || code).join(' · ') :
        'Incohérence sans inégalité chiffrable : vérifier les valeurs et unités des sources.') :
      'En attente d’un premier refus de cohérence chiffré.';
    const differential = snapshot.differential || {};
    const comparison = differential.last_comparison || {};
    const diffStates = {
      WAITING_VALID_REPORTS:'En attente de relevés PV/réseau et DAC exploitables.',
      WAITING_SECOND_REPORT:'En attente d’un second relevé de la même commande.',
      WAITING_STABLE_PLATEAU:'Commande modifiée : attente d’une période stable.',
      WAITING_COMMAND_CHANGE:'Période stable trouvée : attente d’une variation DAC.',
      PV_REPORT_NOT_ADVANCING:'Rapport PV inchangé : comparaison impossible.',
      LOAD_NOT_STABLE:'Consommation totale trop variable pendant la période.',
      PV_NOT_STABLE:'Production PV trop variable pendant la période.',
      PLATEAU_REPORTS_TOO_FAR:'Deux relevés de période trop éloignés.',
      COMMAND_CHANGE_TOO_SMALL:'Variation DAC trop faible pour une comparaison fiable (minimum 200 W).',
      PLATEAUS_TOO_FAR:'Périodes comparées trop éloignées (maximum 180 s).',
      PV_CHANGED_TOO_MUCH:'Production PV trop différente entre les deux périodes.',
      NEW_GRID_PERIOD_OR_GAP:'Nouvelle période réseau ou interruption : comparaison réinitialisée.',
      REPORT_NOT_ADVANCING:'Horodatage réseau inchangé.',
      NON_COMPARABLE_SOURCE:'Puissance DAC ou rapports non comparables.',
      INVALID_POWER:'Valeurs de puissance invalides.',
      INVALID_TIMESTAMPS:'Horodatages invalides.',
      INVALID_POINT:'Données insuffisantes pour la comparaison.',
      COMPARISON_AVAILABLE:'Comparaison indicative disponible (sans mesure dédiée du boiler).'
    };
    el('balance-diag-diff-state').textContent = diffStates[differential.state] ||
      'Diagnostic différentiel en attente.';
    el('balance-diag-diff-count').textContent =
      'Comparaisons indicatives depuis le démarrage : ' +
      (Number.isSafeInteger(differential.comparisons_since_start) ?
        differential.comparisons_since_start : 0) +
      ' · rapports exploités : ' +
      (Number.isSafeInteger(differential.points_observed_since_start) ?
        differential.points_observed_since_start : 0);
    const diffWatt = value => typeof value === 'number' && Number.isFinite(value) ?
      value.toLocaleString('fr-CH', {maximumFractionDigits:1}) + ' W' : '—';
    const diffPair = (before, after) => comparison.before_at && comparison.after_at ?
      diffWatt(before) + ' → ' + diffWatt(after) : '—';
    el('balance-diag-diff-times').textContent = comparison.before_at && comparison.after_at ?
      whenSafe(comparison.before_at) + ' → ' + whenSafe(comparison.after_at) : '—';
    el('balance-diag-diff-command').textContent =
      diffPair(comparison.command_before_w, comparison.command_after_w);
    el('balance-diag-diff-command-delta').textContent = diffWatt(comparison.command_delta_w);
    el('balance-diag-diff-load').textContent =
      diffPair(comparison.observed_before_w, comparison.observed_after_w);
    el('balance-diag-diff-observed-delta').textContent = diffWatt(comparison.observed_delta_w);
    el('balance-diag-diff-residual').textContent = diffWatt(comparison.residual_w);
    el('balance-diag-diff-ratio').textContent =
      typeof comparison.observed_to_command_ratio === 'number' &&
      Number.isFinite(comparison.observed_to_command_ratio) ?
        (comparison.observed_to_command_ratio*100).toLocaleString('fr-CH',
          {maximumFractionDigits:1}) + ' % (indicatif)' : '—';
    el('balance-diag-diff-pv').textContent = diffWatt(comparison.pv_delta_w);
    el('balance-diag-diff-sync').textContent =
      typeof comparison.max_report_spread_seconds === 'number' &&
      Number.isFinite(comparison.max_report_spread_seconds) ?
        comparison.max_report_spread_seconds.toLocaleString('fr-CH',
          {maximumFractionDigits:1}) + ' s' : '—';
    el('balance-diag-diff-warning').textContent = comparison.after_at ?
      (comparison.conclusion === 'DIRECTION_OPPOSITE_INCONCLUSIVE' ?
        'Variation observée de sens opposé à la commande : résultat non attribuable au boiler.' :
        'Écart indicatif : d’autres appareils peuvent avoir changé simultanément. Aucune recalibration automatique.') :
      'Aucune comparaison disponible : attendre deux périodes stables distinctes.';
    const reasons = el('balance-diag-reasons');
    reasons.replaceChildren();
    for (const [reason, count] of totals) {
      const li = document.createElement('li');
      li.textContent = (rejectLabels[reason] || reason) + ' · ' + count + ' (' + reason + ')';
      reasons.append(li);
    }
    if (!totals.length) {
      const li = document.createElement('li');
      li.textContent = 'Aucun refus enregistré.';
      reasons.append(li);
    }
  }
  async function copyDiagnostic(report, success) {
    if (!report) return;
    const feedback = el('balance-diag-copy-result');
    try {
      await navigator.clipboard.writeText(JSON.stringify(report, null, 2));
      feedback.textContent = success;
    } catch (_) {
      feedback.textContent = 'Copie refusée par le navigateur ; utiliser une capture du panneau.';
    }
  }
  function frozenDiagnostic(snapshot) {
    if (!snapshot) return null;
    const {data} = snapshot;
    const amount = value => Number.isFinite(value) && value >= 0 ? value : null;
    const time = value => typeof value === 'string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : null;
    const estimate = data.indicative_display || {};
    const share = data.boiler_attribution || {};
    return {
      day: typeof snapshot.day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(snapshot.day) ? snapshot.day : null,
      captured_at:time(snapshot.captured_at), production_kwh:amount(data.production_kwh),
      production_through:time(data.production_through),
      interval_status:typeof estimate.interval_status === 'string' && Object.hasOwn(indicativeReason, estimate.interval_status) ? estimate.interval_status : null,
      interval_seconds:amount(estimate.interval_seconds),
      site_seconds:amount(data.site_pv?.seconds), site_self_kwh:amount(data.site_pv?.self_kwh),
      site_export_kwh:amount(data.site_pv?.export_kwh),
      boiler_total_kwh:amount(data.boiler_total?.kwh), boiler_pv_kwh:amount(share.boiler_kwh),
      boiler_grid_kwh:amount(share.grid_kwh), boiler_qualified_seconds:amount(share.seconds),
      boiler_qualified_through:time(share.through)
    };
  }
  let displayedSnapshot = null;
  const frozenCopyButton = el('balance-diag-copy-frozen');
  if (frozenCopyButton) {
    frozenCopyButton.disabled = true;
    frozenCopyButton.addEventListener('click', () =>
      copyDiagnostic(frozenDiagnostic(displayedSnapshot), 'Bilan figé du ' + displayedSnapshot?.day + ' copié.'));
  }
  const fits = segment => segment.classList.toggle('has-room',
    segment.clientWidth >= segment.firstChild.getBoundingClientRect().width + 8);
  const resize = new ResizeObserver(entries => entries.forEach(({target}) => fits(target)));

  function solarShare(self, covered) {
    const ratio = el('pv-home-ratio');
    if (ratio) ratio.textContent = valid(self) && covered > 0 && self <= covered ?
      Math.round(100 * self / covered) + ' % autoconsommés sur la part ventilée' : '';
  }

  function draw(bar, legend, parts, denominator, decimalKwh = false) {
    for (const segment of bar.children) resize.unobserve(segment);
    bar.replaceChildren();
    legend.replaceChildren();
    for (const [kind, label, value, comment] of parts) {
      if (denominator > 0 && value > 0) {
        const segment = document.createElement('span'), number = document.createElement('span');
        segment.className = 'ce-segment ce-' + kind;
        segment.style.width = (value / denominator * 100) + '%';
        segment.setAttribute('aria-hidden', 'true');
        number.textContent = decimalKwh ? num(value) : value < 0.1 ? Math.round(value * 1000) + ' Wh' : num(value);
        segment.append(number);
        bar.append(segment);
        resize.observe(segment);
      }
      const item = document.createElement('span'), swatch = document.createElement('i');
      swatch.className = 'ce-' + kind;
      item.append(swatch, document.createTextNode(label));
      if (comment) {
        const detail = document.createElement('span'); detail.className = 'diagnostic-only';
        detail.textContent = comment; item.append(detail);
      }
      const amount = document.createElement('b');
      const separator = document.createElement('span');
      separator.className = 'legend-separator';
      separator.textContent = ' : ';
      amount.textContent = decimalKwh && valid(value) ? num(value) + ' kWh' : kwh(value);
      item.append(separator, amount);
      legend.append(item);
    }
  }

  const totalStatus = {
    ABSENT:'Aucune observation', ACQUISITION_FAILED:'Acquisition indisponible', ACK_ABSENT:'ACK absent', ACK_EXPIRED:'ACK expiré',
    DAC_FAILED:'Défaut DAC', DAC_RECOVERY_PENDING:'Reprise DAC en attente', ZERO_CONFIRMED:'Zéro confirmé',
    BACKUP_CONFIRMED:'Appoint acquitté', DAC_CONFIRMED:'Commande acquittée',
    METER_CONFIRMED:'Mesure dédiée valide', METER_REPORT_BEFORE_BOUNDARY:'Ancien relevé du compteur dédié', OUTPUT_BUSY:'Observation DAC indisponible',
    MODE_BOUNDARY:'Mode ou état de sortie incompatible', INCOMPATIBLE:'Données incompatibles',
    CALIBRATION_UNAVAILABLE:'Courbe non validée', HISTORY_READ_ERROR:'Historique indisponible'
  };
  const continuityStatus = {
    SESSION_START:'Début de session', GAP:'Interruption', GAP_OR_CLOCK_CHANGE:'Interruption ou horloge modifiée',
    EVIDENCE_MISSING:'Intervalle sans preuve', MODE_OR_CALIBRATION_BOUNDARY:'Changement de mode ou de courbe',
    SOURCE_BOUNDARY:'Changement de source', INTERMEDIATE_WRITES_UNKNOWN:'Écritures intermédiaires non observées',
    WRITE_BOUNDARY:'Transition DAC', ACK_COVERAGE_LIMIT:'Couverture limitée par expiration de l’ACK', INCOMPATIBLE:'Observations incompatibles'
  };

  function normalEnergyText(id, value) {
    const item = el(id + '-normal');
    if (item) { item.textContent = value; item.hidden = !value; }
  }

  function renderIndependentBoiler(data) {
    const total = data.boiler_total;
    const allocation = data.estimated_boiler_attribution || data.boiler_attribution;
    const solar = allocation?.boiler_kwh;
    const estimated = total.source_seconds?.estimated > 0;
    el('ce-provided').textContent = valid(total.kwh) ? (estimated ? '≈ ' : '') + (allocation?.estimated_origin ? num(total.kwh) + ' kWh' : kwh(total.kwh)) : '—';
    el('ce-provided-label').textContent = estimated ?
      (total.source_seconds?.measured > 0 ? 'Énergie intégrée · mesure et estimation DAC' : 'Énergie estimée (DAC)') :
      'Énergie intégrée · mesure dédiée';
    // Only current ledgers explicitly prove that the attributed windows are
    // included in the independent total. Older snapshots remain separate.
    const included = allocation?.subset_of_boiler_total === true &&
      [total.kwh, total.seconds, allocation.total_kwh, allocation.seconds,
       solar, allocation.grid_kwh, allocation.unknown_kwh].every(v => valid(v) && v >= 0) &&
      allocation.seconds <= total.seconds + 1e-6 &&
      Math.abs(solar + allocation.grid_kwh + allocation.unknown_kwh - allocation.total_kwh) < 1e-6 &&
      allocation.total_kwh <= total.kwh + 1e-6;
    const unknown = included ? Math.max(0, total.kwh - solar - allocation.grid_kwh) :
      allocation == null ? total.kwh : allocation.unknown_kwh;
    draw(el('ce-bar'), el('ce-legend'), [
      ['pv', allocation?.estimated_origin ? 'Solaire (estimé)' : 'Solaire (PV)',solar], ['grid', allocation?.estimated_origin ? 'Réseau (estimé)' : allocation?.grid_convention_kwh > 0 ? 'Import réseau (estimé en partie)' : 'Import réseau',
        allocation?.grid_kwh, allocation?.estimated_origin && allocation?.grid_fallback_kwh > 0 ? 'Comprend le repli réseau estimé' : allocation?.grid_convention_kwh > 0 ? 'Estimation avec PV à 0 W' :
          'Attribué sur les périodes qualifiées'],
      ...(!allocation?.estimated_origin || unknown > 0 ? [['unknown','Origine non attribuée',unknown]] : [])
    ], included || allocation == null ? total.kwh : allocation.total_kwh, !!allocation?.estimated_origin);
    if (el('ce-status')) el('ce-status').textContent = allocation ?
      (allocation.estimated_origin ? 'Énergie comptée sur ' : included ? 'Origine qualifiée sur ' : 'Périmètre distinct : origine sur ') +
      indicativeDuration(allocation.seconds) + ' · jusqu’à ' + when(allocation.through) +
      (allocation.estimated_origin ? ' · origines estimées' : ' · import attribué uniquement sur cette période') : 'Répartition indisponible';
    if (el('ce-status') && allocation?.estimated_origin && allocation.grid_fallback_kwh > 0) el('ce-status').textContent +=
      ' · Repli réseau estimé : ' + kwh(allocation.grid_fallback_kwh) + ' sans origine qualifiée.';
    if (el('ce-status') && allocation?.estimated_origin && unknown > 0) el('ce-status').textContent +=
      ' · Origine non attribuée : ' + kwh(unknown) + '.';
    if (el('ce-status') && allocation?.grid_reclassified_kwh > 0) el('ce-status').textContent +=
      ' · Surplus estimé malgré une part réseau qualifiée : ' + kwh(allocation.grid_reclassified_kwh) + '.';
    normalEnergyText('ce-status', !allocation ? 'Répartition indisponible' :
      !included ? 'Périodes différentes' : allocation.estimated_origin ? 'Origines estimées' : '');
    const qualifiedSeconds = included ? allocation.seconds :
      (allocation == null ? 0 : null);
    if (el('ce-status') && valid(total.seconds) && valid(qualifiedSeconds) && total.seconds > qualifiedSeconds) {
      el('ce-status').textContent += ' · ' + Math.round(total.seconds - qualifiedSeconds) +
        ' s de puissance boiler sans origine qualifiée. L’import du site seul ne distingue pas les usages.';
    }
    if (el('ce-status') && allocation == null && data.indicative_display?.interval_status === 'PV_READINGS_UNUSABLE')
      el('ce-status').textContent += ' · Aucune plage de puissance PV exploitable dans l’historique indicatif.';
    if (el('ce-status') && data.balance_diagnostic?.last_event?.reason === 'PV_INVALID_OR_STALE')
      el('ce-status').textContent += ' · Dernier contrôle : puissance PV indisponible ou périmée ; origine non attribuée.';
    if (el('ce-status-detail')) el('ce-status-detail').textContent = [
      totalStatus[total.status], continuityStatus[total.continuity],
      total.meter_status && !['OK','UNCONFIGURED'].includes(total.meter_status) ?
        'Mesure dédiée indisponible ou incompatible' : null
    ].filter(Boolean).join(' · ');
    el('ce-note').textContent = [
      valid(total.seconds) && valid(total.elapsed_seconds) ?
        'Total couvert : ' + Math.round(total.seconds) + ' s sur ' + Math.round(total.elapsed_seconds) + ' s.' : null,
      total.through ? 'Dernière période couverte à ' + when(total.through) + '.' : null
    ].filter(Boolean).join(' ');

    if (!el('pv-home-bar')) return;
    const production = data.production_kwh;
    el('pv-home-total').textContent = valid(production) ? kwh(production) : '—';
    const site = data.site_pv;
    const index = data.counter_pv;
    const indexPresent = valid(index?.production_kwh) && valid(index?.export_kwh) &&
      index.export_kwh <= index.production_kwh && valid(index.seconds) && index.seconds > 0;
    const byIndex = indexPresent && (!valid(site?.seconds) || site.seconds <= index.seconds);
    const validSite = valid(site?.seconds) && site.seconds > 0 &&
      valid(site.self_kwh) && valid(site.export_kwh);
    // These values remain estimates.  The old strict path is retained unless
    // the producer has bound all inputs to the same local day and cutoff.
    const identity = data.pv_home_estimated_identity;
    const startAt = Date.parse(total.period_start), cutoffAt = Date.parse(total.cutoff);
    const lastBoiler = Date.parse(total.through), lastAllocation = Date.parse(allocation?.through);
    const productionAt = Date.parse(data.production_through), indexEnd = Date.parse(index?.through);
    const boundStart = Date.parse(identity?.period_start), boundCutoff = Date.parse(identity?.cutoff);
    const localDay = Number.isFinite(cutoffAt) ? new Intl.DateTimeFormat('en-CA', {
      timeZone:'Europe/Zurich',year:'numeric',month:'2-digit',day:'2-digit'
    }).format(new Date(cutoffAt)) : null;
    const sameDay = data.pv_home_estimated_schema === 1 &&
      identity?.topology_confirmed === true && identity.day === localDay &&
      allocation?.estimated_origin === true && included && valid(production) &&
      [startAt,cutoffAt,lastBoiler,lastAllocation,productionAt,boundStart,boundCutoff].every(Number.isFinite) &&
      startAt === boundStart && cutoffAt === boundCutoff &&
      cutoffAt > startAt && cutoffAt - startAt <= 90000000 &&
      lastBoiler >= startAt && lastBoiler <= cutoffAt &&
      lastAllocation >= startAt && lastAllocation <= cutoffAt &&
      productionAt >= startAt && productionAt <= cutoffAt;
    const coverageTolerance = valid(production) ? Math.max(0.1, 0.05 * production) : null;
    const indexWindow = indexPresent && Number.isFinite(indexEnd) && indexEnd > startAt &&
      indexEnd <= cutoffAt && index.seconds <= 90000 &&
      Math.abs((indexEnd-startAt)/1000-index.seconds) < 0.01;
    const goodIndex = sameDay && indexWindow && index.export_kwh <= production &&
      Math.abs(index.production_kwh-production) <= coverageTolerance + 1e-9;
    const goodSite = sameDay && validSite && site.seconds <= 90000 &&
      site.export_kwh <= production &&
      Math.abs(site.self_kwh+site.export_kwh-production) <= coverageTolerance + 1e-9;
    // Prefer the best-covered site series when index endpoint is early; both
    // remain explicitly estimated rather than implying matched intervals.
    // Server supplies the comparable LIVE model; absent model preserves the
    // original path, including every historical frozen snapshot.
    const pvModel = data.pv_home_model?.schema === 1 && ['LIVE','FROZEN'].includes(data.pv_home_model?.status) &&
      data.pv_home_model?.day === identity?.day && data.pv_home_model?.cutoff === identity?.cutoff
      ? data.pv_home_model : null;
    const selectedSite = pvModel ? pvModel.source === 'SITE' : goodSite && (!goodIndex ||
      Math.abs(site.self_kwh+site.export_kwh-production) < Math.abs(index.production_kwh-production));
    const selectedIndex = pvModel ? pvModel.source === 'INDEX' : goodIndex && !selectedSite;
    const comparable = selectedSite || selectedIndex;
    const self = pvModel ? pvModel.self_kwh : selectedSite ? site.self_kwh : selectedIndex ? index.production_kwh-index.export_kwh :
      byIndex ? index.production_kwh-index.export_kwh :
      validSite ? site.self_kwh : allocation && !allocation.boiler_only_export ? solar+allocation.other_kwh : null;
    const exported = pvModel ? pvModel.export_kwh : selectedSite ? site.export_kwh : selectedIndex ? index.export_kwh :
      byIndex ? index.export_kwh : validSite ? site.export_kwh :
      allocation?.boiler_only_export ? null : allocation?.export_kwh;
    const covered = selectedSite ? site : selectedIndex ? index : byIndex ? index : validSite ? site : allocation;
    const exactWindow = selectedIndex && lastBoiler <= indexEnd && lastAllocation <= indexEnd;
    const solarExceedsSite = comparable && solar > self;
    const splitEstimated = comparable && !solarExceedsSite;
    const separate = el('pv-boiler-separate');
    if (separate && !splitEstimated && (comparable || byIndex || validSite || allocation?.boiler_only_export) && valid(solar)) {
      separate.hidden = false;
      separate.textContent = 'Vers le boiler · hors de la barre : ' + (allocation?.estimated_origin ? num(solar) + ' kWh' : kwh(solar)) +
        ' · ' + indicativeDuration(allocation.seconds) + ' · jusqu’à ' + when(allocation.through);
    }
    normalEnergyText('pv-boiler-separate', separate && !separate.hidden ?
      'Boiler hors barre : ' + (allocation?.estimated_origin ? num(solar) + ' kWh' : kwh(solar)) : '');
    const parts = splitEstimated ? [
      ['pv','Vers le boiler (estimé)',solar],
      ['house','Autres usages (estimés)',self-solar],
      ['pv-grid',selectedSite ? 'Injection réseau (estimée)' : 'Injection réseau',exported]
    ] : !comparable && !byIndex && !validSite && allocation && !allocation.boiler_only_export ? [
      ['pv','Vers le boiler',solar], ['house','Autres usages attribués',allocation.other_kwh],
      ['pv-grid','Injection réseau',exported]
    ] : [
      ...((comparable || byIndex || validSite || allocation?.boiler_only_export) && valid(solar) ? [] : [['pv','Vers le boiler',null]]), ['pv-local','Autoconsommation non attribuée',self],
      ['pv-grid','Injection réseau',exported]
    ];
    solarShare(self, valid(self) && valid(exported) ? self + exported : null);
    draw(el('pv-home-bar'), el('pv-home-legend'), parts, valid(self) && valid(exported) ? self + exported : null, !!allocation?.estimated_origin);
    if (el('pv-home-self')) el('pv-home-self').textContent =
      valid(self) ? 'Autoconsommation sur la période affichée : ' + kwh(self) : '';
    el('pv-home-status').textContent = splitEstimated ? (exactWindow ? 'Répartition estimée sur fenêtre compatible' : 'Répartition journalière estimée · fenêtres différentes') +
      ' · écart à la production : ' + kwh(Math.abs(self+exported-production)) +
      ' · seuil : max(0,1 kWh, 5 % de production) · jusqu’à ' + when(identity.cutoff) : byIndex ? 'Index réseau jusqu’à ' + when(index.through) + ' · barre : ' + kwh(self + exported) + ' · périmètre distinct de l’origine boiler' :
      validSite ? 'Série partielle : ' + kwh(self + exported) + ' · périmètre distinct de l’origine boiler' : allocation ?
      (allocation.boiler_only_export ? 'Origine boiler seule : période distincte' :
       'Bilan partiel : ' + kwh(self + exported) + ' sur les périodes qualifiées · jusqu’à ' + when(allocation.through)) :
      'Répartition indisponible';
    if (solarExceedsSite) el('pv-home-status').textContent += ' · Écart : solaire boiler estimé supérieur à l’autoconsommation du site.';
    normalEnergyText('pv-home-status', splitEstimated ? 'Bilan estimé partiel : ' + kwh(self + exported) : valid(self) && valid(exported) ?
      'Bilan partiel : ' + kwh(self + exported) : 'Répartition indisponible');
    el('pv-home-self')?.classList?.toggle('diagnostic-only',
      parts.some(([kind,, value]) => kind === 'pv-local' && valid(self) && value === self));
    if (el('pv-home-status-detail')) el('pv-home-status-detail').textContent =
      indicativeDuration(covered?.seconds) || '';
    el('pv-home-note').textContent = data.production_through ?
      'Compteur Solarman à ' + when(data.production_through) + '.' : '';
  }

  function render(data) {
    const separate = el('pv-boiler-separate');
    if (separate) { separate.hidden = true; separate.textContent = ''; }
    normalEnergyText('pv-boiler-separate', '');
    el('pv-home-self')?.classList?.toggle('diagnostic-only', false);
    const dailyReached = data.daily_goal_reached === true;
    const remaining = dailyReached ? 0 : data.remaining_kwh;
    const indicative = data.indicative_display || {};
    el('ce-remaining').textContent = data.comfort_goal_suspended ? 'Objectif suspendu · Vacances' : dailyReached ? 'Objectif du jour atteint' : data.comfort_met ? 'Confort atteint' :
      valid(data.remaining_kwh) ? kwh(data.remaining_kwh) : '—';
    el('ce-remaining-label').textContent = data.comfort_goal_suspended || dailyReached || data.comfort_met ? '' :
      valid(data.remaining_kwh) ? 'à fournir' : 'Besoin restant indisponible';
    el('ce-reference').textContent = kwh(!data.boiler_total && valid(data.daily_goal_reference_kwh) ? data.daily_goal_reference_kwh : data.reference_kwh);
    if (data.boiler_total) return renderIndependentBoiler(data);
    const split = matchesTotal(data.provided_kwh, data.pv_kwh, data.grid_kwh);
    const strictPartial = !split &&
      matchesTotal(data.covered_provided_kwh, data.covered_pv_kwh, data.covered_grid_kwh) &&
      matchesTotal(data.covered_production_kwh, data.covered_other_pv_kwh, data.covered_pv_kwh, data.covered_injection_kwh);
    const strictMinutes = valid(data.balance_covered_seconds) ?
      (data.balance_covered_seconds / 60).toLocaleString('fr-CH', {maximumFractionDigits:1}) : null;
    const total = data.production_kwh;
    const complete = split && matchesTotal(total, data.other_pv_kwh, data.pv_kwh, data.injection_kwh);
    const index = data.counter_pv;
    const byIndex = !complete && valid(index?.seconds) && index.seconds > 0 &&
      typeof index.through === 'string' && Number.isFinite(Date.parse(index.through)) &&
      [index.boiler_kwh,index.other_kwh,index.unknown_kwh,index.export_kwh].every(valid) &&
      [data.unified_pv?.seconds,data.site_pv?.seconds].every(n => !valid(n) || n <= index.seconds);
    const combined = byIndex ? index : data.unified_pv;
    const aligned = !complete && valid(combined?.seconds) && combined.seconds > 0 &&
      [combined.boiler_kwh,combined.other_kwh,combined.unknown_kwh,combined.export_kwh].every(valid);
    const site = data.site_pv;
    const showSite = !complete && !aligned && valid(site?.seconds) && site.seconds > 0 &&
      valid(site.self_kwh) && valid(site.export_kwh);
    const oldPartial = !complete && !aligned && !showSite && strictPartial;
    // One selected attribution for both cards, including old snapshots. A
    // positive compatible legacy index proves attribution; a legacy zero
    // could also be the counter reconciliation fallback, so treat it as unknown.
    const attributed = complete || oldPartial || (aligned &&
      (!byIndex || index.attribution_available === true ||
       (index.attribution_available === undefined && index.boiler_kwh > 0)));
    const boiler = !attributed ? null : complete ? data.pv_kwh :
      aligned ? combined.boiler_kwh : data.covered_pv_kwh;
    const verifiedTotal = complete ? data.provided_kwh :
      strictPartial ? data.covered_provided_kwh : null;
    const strictSolar = complete ? data.pv_kwh : data.covered_pv_kwh;
    const strictOther = complete ? data.other_pv_kwh : data.covered_other_pv_kwh;
    // The old allocation gave the other loads priority on all solar; its
    // boiler grid remainder is an upper bound, not a certain grid share.
    const gridLower = valid(verifiedTotal) && valid(strictSolar) && valid(strictOther) ?
      Math.max(0, verifiedTotal - strictSolar - strictOther) : null;
    const sameCoverage = complete || oldPartial || (aligned &&
      valid(data.balance_covered_seconds) && valid(combined.attributed_seconds) &&
      data.balance_covered_seconds === combined.attributed_seconds &&
      data.balance_through === combined.attribution_through);
    const reconcile = sameCoverage && valid(boiler) && valid(verifiedTotal) && valid(gridLower) &&
      Math.abs(boiler - strictSolar) <= 1e-9 && boiler + gridLower <= verifiedTotal + 1e-9;
    const unknown = reconcile ? Math.max(0, verifiedTotal - boiler - gridLower) : verifiedTotal;
    const estimated = typeof data.balance_source === 'string' && data.balance_source.includes('DAC');
    el('ce-provided').textContent = valid(verifiedTotal) ? (estimated ? '≈ ' : '') + kwh(verifiedTotal) : '—';
    el('ce-provided-label').textContent = estimated ? 'Énergie estimée (DAC)' : 'Énergie sur périodes couvertes';
    const parts = [['pv','Solaire (PV)',boiler], ['grid','Import réseau attribué',reconcile ? gridLower : null]];
    if (valid(unknown) && unknown > 1e-9) parts.push(['unknown','Origine non attribuée',unknown]);
    // A PV-only compatible subset may be available at a different cutoff
    // from the total. Never subtract it or graph it against that denominator.
    draw(el('ce-bar'), el('ce-legend'), reconcile ? parts : parts.slice(0,2), reconcile ? verifiedTotal : null);
    if (el('ce-status')) el('ce-status').textContent = !valid(boiler) ? 'Répartition indisponible' :
      !reconcile ? 'Part solaire connue · total non comparable' :
      !complete ? 'Bilan partiel · périodes couvertes seulement' : '';
    normalEnergyText('ce-status', !valid(boiler) ? 'Répartition indisponible' :
      !reconcile ? 'Périodes différentes' : !complete ? 'Bilan partiel' : '');
    if (el('ce-status-detail')) el('ce-status-detail').textContent = valid(indicative.requested_observed_kwh) ?
      'Demande observée (estimation distincte) : ' + kwh(indicative.requested_observed_kwh) : '';
    el('ce-note').textContent = [
      data.archive_message || 'Depuis minuit (Europe/Zurich).', data.balance_source,
      strictMinutes !== null ? 'Périodes qualifiées : ' + strictMinutes + ' min.' : null,
      data.balance_status,
      data.balance_through ? 'Dernier relevé du bilan à ' + when(data.balance_through) + '.' : null
    ].filter(Boolean).join(' ');

    if (!el('pv-home-bar')) return;
    el('pv-home-total').textContent = valid(total) ? kwh(total) : '—';
    let partsPV, autoconsumed, barTotal;
    if (complete || aligned || oldPartial) {
      const other = complete ? data.other_pv_kwh : aligned ? combined.other_kwh : data.covered_other_pv_kwh;
      const injection = complete ? data.injection_kwh : aligned ? combined.export_kwh : data.covered_injection_kwh;
      const unknown = aligned ? combined.unknown_kwh : 0;
      autoconsumed = (boiler ?? 0) + other + unknown;
      barTotal = autoconsumed + injection;
      partsPV = [['pv','Vers le boiler',boiler], ['house','Autres usages attribués',other]];
      if (unknown > 0) partsPV.push(['pv-local','Autoconsommation non attribuée',unknown]);
      partsPV.push(['pv-grid','Injection réseau',injection]);
    } else if (showSite) {
      autoconsumed = site.self_kwh;
      barTotal = autoconsumed + site.export_kwh;
      partsPV = [['pv-local','Autoconsommation non attribuée',autoconsumed],
                 ['pv-grid','Injection réseau',site.export_kwh]];
    } else {
      barTotal = valid(total) ? total : null;
      partsPV = [['unknown','Production PV non ventilée',barTotal]];
    }
    solarShare(autoconsumed, barTotal);
    draw(el('pv-home-bar'),el('pv-home-legend'),partsPV,barTotal);
    if (el('pv-home-self')) el('pv-home-self').textContent =
      valid(autoconsumed) ? 'Autoconsommation : ' + kwh(autoconsumed) : '';
    const fallbackAt = data.production_total_context === 'HISTORY' && data.production_through ?
      new Date(data.production_through).toLocaleTimeString('fr-CH',{timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit'}) : '';
    const indexThrough = byIndex ? new Date(index.through).toLocaleTimeString('fr-CH',
      {timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit',second:'2-digit'}) : '';
    const pvStatus = complete ? '' : byIndex ? 'Index réseau · jusqu’à ' + indexThrough + ' · barre : ' + kwh(barTotal) :
      (aligned || showSite || oldPartial) ?
      'Bilan partiel : ' + kwh(barTotal) + ' sur les périodes couvertes' : 'Répartition indisponible';
    el('pv-home-status').textContent = [pvStatus, fallbackAt ? 'PV relevé à ' + fallbackAt : ''].filter(Boolean).join(' · ');
    normalEnergyText('pv-home-status', [!pvStatus ? '' : byIndex || aligned || showSite || oldPartial ?
      'Bilan partiel : ' + kwh(barTotal) : 'Répartition indisponible',
      fallbackAt ? 'Dernier relevé à ' + fallbackAt : ''].filter(Boolean).join(' · '));
    el('pv-home-self')?.classList?.toggle('diagnostic-only',
      partsPV.some(([kind,, value]) => kind === 'pv-local' && valid(autoconsumed) && value === autoconsumed));
    if (el('pv-home-status-detail')) el('pv-home-status-detail').textContent =
      indicativeDuration(aligned ? combined.seconds : showSite ? site.seconds : data.balance_covered_seconds) || '';
    el('pv-home-note').textContent = [
      data.archive_message || 'Depuis minuit (Europe/Zurich).', 'Bilan strict : ' + (data.balance_status || 'non disponible.'),
      fallbackAt ? 'Total PV : dernier compteur validé avant le gel, sans extrapolation.' :
        data.production_total_context === 'UNAVAILABLE_AT_FREEZE' ? 'Aucun total PV fiable au moment du gel.' : null,
      'Estimation indicative : ' + indicativeCoverage(data),
      byIndex ? 'Production Solarman et injection alignées depuis minuit. ' +
        (valid(index.import_kwh) ? 'Import réseau sur la même période : ' + kwh(index.import_kwh) + '. ' : '') +
        'Seules les parts attribuées et compatibles sont reprises ; le reste demeure non attribué.' :
        aligned ? 'Les périodes avec attribution validée priment. Hors de ces périodes, le reste autoconsommé n’est pas attribué.' : null,
      valid(data.balance_covered_seconds) ? 'Couverture du bilan strict : ' + Math.floor(data.balance_covered_seconds / 60) + ' min.' : null,
      data.balance_from ? 'Première période dès ' + when(data.balance_from) + '.' : null,
      data.production_through ? 'Compteur Solarman à ' + when(data.production_through) + '.' : null,
      data.balance_through ? 'Dernier relevé du bilan à ' + when(data.balance_through) + '.' : null
    ].filter(Boolean).join(' ');
  }
  let today = '', selected = '', live = null, request = 0, busy = false;
  let confirmedSnapshot = null;
  const dayInput = el('energy-day'), previous = el('energy-prev'), next = el('energy-next'),
    todayButton = el('energy-today'), stamp = el('energy-snapshot-status'), pvDay = el('pv-home-day');
  const show = (data, message = '', snapshot = null, lastCounter = null) => {
    displayedSnapshot = snapshot;
    if (frozenCopyButton) frozenCopyButton.disabled = !snapshot;
    if (stamp) stamp.textContent = message;
    const frozen = el('freeze-time');
    if(frozen){
      frozen.textContent=snapshot?'Figé à '+new Date(snapshot.captured_at).toLocaleTimeString('fr-CH',
        {timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit'}):'';
      stamp.hidden=!!snapshot&&!live?.energy_snapshot_error;
      el('copy-day').disabled=!snapshot;
      el('origin-day').textContent=snapshot?'Origine des apports estimés du '+new Date(snapshot.day+'T12:00:00Z')
        .toLocaleDateString('fr-CH',{weekday:'short',day:'numeric',month:'long',timeZone:'Europe/Zurich'})+'.':'';
      el('pv-view-day-content').classList?.toggle('missing',!!selected&&!snapshot);
    }
    if (pvDay) pvDay.textContent = message || 'Aujourd’hui · cumul en cours';
    render(message ? {...data, archive_message:message} : data);
    const counterNote = el('pv-home-last-counter');
    if (counterNote) {
      const reported = Date.parse(lastCounter?.at);
      const mayShow = !selected && !!today && lastCounter?.day === today &&
        !valid(data.production_kwh) && valid(lastCounter?.value) && Number.isFinite(reported);
      counterNote.hidden = !mayShow;
      counterNote.textContent = '';
      if (mayShow) {
        el('pv-home-total').textContent = kwh(lastCounter.value);
        counterNote.textContent = 'Dernier relevé Solarman à ' + new Date(reported)
          .toLocaleTimeString('fr-CH', {timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit'});
      }
    }
    const ratio=el('pv-home-ratio');
    if(ratio&&!el('pv-home-status')?.textContent)ratio.textContent=ratio.textContent.replace(' sur la part ventilée','');
    const dateText = el('energy-date-text');
    if (dateText && today) {
      const day = new Date((selected || today) + 'T12:00:00Z');
      dateText.textContent = (selected ? '' : 'Aujourd’hui, ') + day.toLocaleDateString('fr-CH',
        {timeZone:'Europe/Zurich',day:'numeric',month:'long',...(selected ? {year:'numeric'} : {})});
    }
    if (dayInput) {
      dayInput.value = selected || today;
      dayInput.max = today;
      dayInput.disabled = !today;
    }
    if(el('origin-day')){
      const self=el('pv-home-self'), pair=self.textContent.split(' : ');
      if(pair.length===2){
        const n=document.createElement('b');n.textContent=pair[1];self.replaceChildren(pair[0],n);
      }
      const total=el('pv-home-total');
      if(total.textContent.endsWith(' kWh')){
        const unit=document.createElement('small');unit.textContent=' kWh';
        total.replaceChildren(total.textContent.slice(0,-4),unit);
      }
      const provided=el('ce-provided'),reference=el('ce-reference');
      if(reference.textContent.endsWith(' kWh'))provided.textContent=provided.textContent.replace(/ kWh$/,'');
    }
    if (previous) previous.disabled = !today;
    if (next) next.disabled = !selected || selected >= today;
    if (todayButton) todayButton.disabled = !selected;
  };
  const snapshotLabel = snapshot => 'Bilan du ' + snapshot.day + ' · figé à ' +
    new Date(snapshot.captured_at).toLocaleTimeString('fr-CH',
      {timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit'});
  function showLive() {
    const warning = live?.energy_snapshot_error ? 'Lecture du bilan figé temporairement indisponible' : '';
    if (confirmedSnapshot) {
      show(confirmedSnapshot.data, [snapshotLabel(confirmedSnapshot), warning].filter(Boolean).join(' · '), confirmedSnapshot, warning ? null : live?.last_daily_pv_display);
    } else {
      show(warning ? {} : live || {}, warning, null, warning ? null : live?.last_daily_pv_display);
    }
  }
  async function selectDay(day) {
    if (!today || day > today) return;
    const version = ++request;
    selected = day === today ? '' : day;
    if (!selected) { showLive(); return; }
    show({}, 'Lecture du bilan du ' + day + '…');
    try {
      const response = await fetch('./api/comfort-energy/archive?day=' + encodeURIComponent(day),
        {cache:'no-store',signal:AbortSignal.timeout(12000)});
      if (!response.ok) throw Error();
      const result = await response.json();
      if (version !== request) return;
      if (result.day !== day || (result.snapshot && result.snapshot.day !== day)) throw Error();
      if (result.snapshot) show(result.snapshot.data, snapshotLabel(result.snapshot), result.snapshot);
      else show({}, 'Aucun bilan enregistré pour le ' + day);
    } catch (_) {
      if (version === request) show({}, 'Bilan indisponible pour le ' + day);
    }
  }
  function step(offset) {
    if (!today) return;
    const value = new Date((selected || today) + 'T00:00:00Z');
    value.setUTCDate(value.getUTCDate() + offset);
    selectDay(value.toISOString().slice(0,10));
  }
  if (dayInput) dayInput.addEventListener('change', () => selectDay(dayInput.value || today));
  if (previous) previous.addEventListener('click', () => step(-1));
  if (next) next.addEventListener('click', () => step(1));
  if (todayButton) todayButton.addEventListener('click', () => selectDay(today));
  window.SurplusComfortEnergy = {render(data) { renderBalanceDiagnostic(data); render(data); }};
  async function update() {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch('./api/comfort-energy',{cache:'no-store',signal:AbortSignal.timeout(12000)});
      if (!response.ok) throw Error();
      live = await response.json();
      today = live.local_day || today;
      if (!live.energy_snapshot_error) {
        const snapshot = live.energy_snapshot;
        confirmedSnapshot = snapshot && snapshot.day === live.local_day ? snapshot : null;
      } else if (confirmedSnapshot?.day !== live.local_day) {
        confirmedSnapshot = null;
      }
      renderBalanceDiagnostic(live);
      if (!selected) showLive();
    } catch (_) {
      if (!selected && !confirmedSnapshot) {
        if (stamp) show({}, 'Estimations temporairement indisponibles');
        else render({});
      }
    } finally { busy = false; }
  }
  update();setInterval(update,30000);
})();
