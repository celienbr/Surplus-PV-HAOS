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
    value.textContent = text;
    hint.textContent = explanation;
  }

  function render(output = {}, status = {}) {
    if (busy || editing) return;
    token = output.token || status.weather_toggle_token || token;
    const manual = output.mode === 'MANUEL_REEL';
    canAdjust = manual && !output.startup_pending && !output.error && !output.dac_recovery?.pending &&
      status.boiler_temperature_diagnostic?.status === 'FRESH' && !!token;
    slider.disabled = !canAdjust;
    slider.classList.toggle('is-adjustable', canAdjust);
    slider.setAttribute('aria-label', manual ? 'Régler la commande manuelle du DAC, en pourcentage' : 'Puissance demandée, lecture seule');
    label.textContent = manual ? 'Commande manuelle du DAC' : 'Puissance demandée au boiler';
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
    result.textContent = '';
    const percent = clamp(Number(slider.value));
    paint(percent, Math.round(percent) + ' % DAC', 'Relâchez pour appliquer cette consigne manuelle.');
  });
  slider.addEventListener('change', async () => {
    if (!canAdjust || busy) return;
    busy = true;
    editing = true;
    slider.disabled = true;
    const percent = clamp(Number(slider.value));
    result.textContent = 'Envoi de la consigne…';
    try {
      const response = await fetch('./api/output', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({token, command: {action: 'manual', percent}})
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.error || 'Commande refusée');
      }
      result.textContent = 'Commande acceptée ; état en cours de vérification.';
    } catch (error) {
      result.textContent = 'Réglage refusé ou non confirmé : ' + error.message;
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
    result.textContent = 'Communication indisponible : commande non confirmée.';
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
  const kwh = n => valid(n) ? (n < 0.1 ? Math.round(n * 1000) + ' Wh' : num(n) + ' kWh') : '—';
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
  let balanceDiagnosticCopy = null;
  function renderBalanceDiagnostic(data) {
    if (!el('balance-diagnostic')) return;
    if (el('indicative-coverage-detail'))
      el('indicative-coverage-detail').textContent = 'Estimation indicative : ' + indicativeCoverage(data);
    const snapshot = data.balance_diagnostic || {};
    const inputs = snapshot.inputs || {};
    const counts = data.balance_diagnostics_since_start || {};
    const totals = Object.entries(counts).filter(([key, count]) =>
      key !== 'INTERVAL_ACCEPTED' && Number.isSafeInteger(count) && count > 0)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const accepted = Number.isSafeInteger(counts.INTERVAL_ACCEPTED) ? counts.INTERVAL_ACCEPTED : 0;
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
    el('balance-diag-boiler').textContent = source('boiler',
      ' · ' + (boiler.source === 'measured' ? 'puissance mesurée' :
        'puissance estimée via DAC') + (boiler.reason ? ' · ' + (rejectLabels[boiler.reason] || boiler.reason) : ''));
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
    balanceDiagnosticCopy = {
      checked_at:inputs.checked_at || null, balance_status:data.balance_status || null,
      balance_covered_seconds:data.balance_covered_seconds ?? null,
      balance_from:data.balance_from || null, balance_through:data.balance_through || null,
      counts:counts, diagnostic:snapshot
    };
    el('balance-diag-copy').disabled = false;
  }
  const balanceCopyButton = el('balance-diag-copy');
  if (balanceCopyButton) {
    balanceCopyButton.disabled = true;
    balanceCopyButton.addEventListener('click', async () => {
      const feedback = el('balance-diag-copy-result');
      if (!balanceDiagnosticCopy) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(balanceDiagnosticCopy, null, 2));
        feedback.textContent = 'Diagnostic copié. Aucun jeton de commande inclus.';
      } catch (_) {
        feedback.textContent = 'Copie refusée par le navigateur ; utiliser une capture du panneau.';
      }
    });
  }
  const fits = segment => segment.classList.toggle('has-room',
    segment.clientWidth >= segment.firstChild.getBoundingClientRect().width + 8);
  const resize = new ResizeObserver(entries => entries.forEach(({target}) => fits(target)));

  function draw(bar, legend, parts, denominator) {
    for (const segment of bar.children) resize.unobserve(segment);
    bar.replaceChildren();
    legend.replaceChildren();
    for (const [kind, label, value, comment] of parts) {
      if (denominator > 0 && value > 0) {
        const segment = document.createElement('span'), number = document.createElement('span');
        segment.className = 'ce-segment ce-' + kind;
        segment.style.width = (value / denominator * 100) + '%';
        segment.setAttribute('aria-hidden', 'true');
        number.textContent = value < 0.1 ? Math.round(value * 1000) + ' Wh' : num(value);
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
      item.append(document.createTextNode(' : ' + kwh(value)));
      legend.append(item);
    }
  }

  function render(data) {
    const dailyReached = data.daily_goal_reached === true;
    const remaining = dailyReached ? 0 : data.remaining_kwh;
    const indicative = data.indicative_display || {};
    el('ce-remaining').textContent = dailyReached ? 'Objectif du jour atteint' : data.comfort_met ? 'Confort atteint' :
      valid(data.remaining_kwh) ? kwh(data.remaining_kwh) : '—';
    el('ce-remaining-label').textContent = dailyReached || data.comfort_met ? '' :
      valid(data.remaining_kwh) ? 'à fournir' : 'Besoin restant indisponible';
    el('ce-reference').textContent = kwh(valid(data.daily_goal_reference_kwh) ? data.daily_goal_reference_kwh : data.reference_kwh);
    const split = matchesTotal(data.provided_kwh, data.pv_kwh, data.grid_kwh);
    const strictPartial = !split &&
      matchesTotal(data.covered_provided_kwh, data.covered_pv_kwh, data.covered_grid_kwh) &&
      matchesTotal(data.covered_production_kwh, data.covered_other_pv_kwh, data.covered_pv_kwh, data.covered_injection_kwh);
    const strictMinutes = valid(data.balance_covered_seconds) ?
      (data.balance_covered_seconds / 60).toLocaleString('fr-CH', {maximumFractionDigits:1}) : null;
    // The two daily charts use the indicative DAY view whenever a complete
    // strict day is unavailable. A handful of accepted seconds does not
    // represent the daily total; keep that strict partial in diagnostics.
    const rough = !split && valid(indicative.requested_observed_kwh);
    const partial = strictPartial && !rough;
    const roughPVBoiler = rough && matchesTotal(indicative.requested_observed_kwh,
      indicative.interval_boiler_pv_kwh, indicative.interval_boiler_grid_kwh,
      indicative.interval_boiler_unknown_kwh);
    el('ce-provided').textContent = rough ? '≈ ' + kwh(indicative.requested_observed_kwh) : kwh(data.provided_kwh);
    const provided = el('ce-provided-label');
    if (provided) {
      provided.textContent = rough ? 'Demande' : 'Déjà fournis';
      if (rough) {
        const detail = document.createElement('span'); detail.className = 'diagnostic-only';
        detail.textContent = ' observée (partielle)'; provided.append(detail);
      }
    }
    const parts = split ? [['pv','Surplus PV',data.pv_kwh],['grid','Réseau',data.grid_kwh]] :
      partial ? [['pv','Surplus PV',data.covered_pv_kwh],['grid','Réseau',data.covered_grid_kwh]] :
      roughPVBoiler ? [['pv','Surplus PV',indicative.interval_boiler_pv_kwh,' estimé'],
        ['grid','Réseau',indicative.interval_boiler_grid_kwh,' estimé'],
        ['unknown','Origine non attribuée',indicative.interval_boiler_unknown_kwh]] :
      rough ? [['unknown','Demande, origine inconnue',indicative.requested_observed_kwh]] :
      [['unknown','Déjà fournis',data.provided_kwh], ['pv','Surplus PV',null], ['grid','Réseau',null]];
    if (!partial && !rough && valid(remaining)) parts.push(['rest','À fournir',remaining]);
    const denominator = rough ? indicative.requested_observed_kwh : partial ? data.covered_provided_kwh :
      dailyReached ? data.provided_kwh : valid(remaining) ? data.reference_kwh : data.provided_kwh;
    draw(el('ce-bar'), el('ce-legend'), parts, denominator);
    el('ce-status').textContent = split || roughPVBoiler ? '' : partial ? 'Bilan partiel' : 'Répartition indisponible';
    if (el('ce-status-detail')) el('ce-status-detail').textContent = partial ? 'Sur les périodes couvertes · ' + kwh(data.covered_provided_kwh) :
      rough ? '≈ Demande observée — estimation, non mesurée' : '';
    el('ce-note').textContent = [
      data.archive_message || 'Depuis minuit (Europe/Zurich).', (split || partial) ? data.balance_source :
        rough ? 'Intégrale des commandes connues, sans extrapolation des lacunes.' : 'Répartition indisponible.',
      rough ? 'Couverture des commandes : ' + Math.floor(indicative.requested_covered_seconds / 60) + ' min. ' +
        (roughPVBoiler ? 'Répartition estimée sur ' + Math.floor(indicative.interval_seconds / 60) +
          ' min communes PV/réseau/commandes ; autres usages prioritaires, reste non attribué.' :
          'Source PV/réseau non déductible.') : null,
      !split && valid(data.provided_kwh) ? 'Total journalier estimé à partir de la puissance demandée.' : null,
      data.through ? 'Dernier relevé du cumul à ' + when(data.through) + '.' :
        rough ? 'Cumul intégral indisponible.' : 'Cumul journalier indisponible.',
      rough && strictPartial && strictMinutes !== null ? 'Bilan strict partiel conservé séparément : ' +
        strictMinutes + ' min couvertes, non représentatives de la journée.' : null,
      data.balance_from ? 'Première période couverte dès le ' + when(data.balance_from) + '.' : null,
      data.balance_status,
      data.balance_through ? 'Dernier relevé du bilan à ' + when(data.balance_through) + '.' : null
    ].filter(Boolean).join(' ');

    if (!el('pv-home-bar')) return;
    const total = data.production_kwh;
    el('pv-home-total').textContent = valid(total) ? kwh(total) : '—';
    const complete = split && matchesTotal(total, data.other_pv_kwh, data.pv_kwh, data.injection_kwh);
    const roughProduction = !complete && valid(total) && valid(indicative.pv_daily_kwh) &&
      Math.abs(total - indicative.pv_daily_kwh) < 0.001;
    const partialPV = strictPartial && !roughProduction;
    const site = data.site_pv;
    const showSite = !complete && valid(site?.seconds) && site.seconds > 0 &&
      valid(site.self_kwh) && valid(site.export_kwh);
    const siteTotal = showSite ? site.self_kwh + site.export_kwh : null;
    // The site and appliance chart denominators cover different periods.
    // Never subtract an estimate from an older counter or invent the rest.
    const showSplit = complete || partialPV || (showSite && strictPartial);
    const roughExport = roughProduction && valid(indicative.export_shown_kwh);
    const roughSolar = roughProduction && matchesTotal(total, indicative.interval_pv_boiler_kwh,
      indicative.interval_pv_house_kwh, indicative.interval_pv_injection_kwh,
      indicative.interval_pv_unknown_kwh);
    const unallocatedTotal = valid(total) ? total : null;
    const barTotal = showSite ? siteTotal : partialPV ? data.covered_production_kwh : unallocatedTotal;
    const solar = complete ? data.pv_kwh : data.covered_pv_kwh;
    const other = complete ? data.other_pv_kwh : data.covered_other_pv_kwh;
    const injection = complete ? data.injection_kwh : data.covered_injection_kwh;
    const bracket = el('pv-surplus-track');
    if (bracket) bracket.hidden = true;
    const autoconsumed = showSplit ? solar + other : null;
    const pvParts = showSite ? [
      ['pv-local','Autoconsommée',site.self_kwh], ['pv-grid','Injectée au réseau',site.export_kwh]
    ] : showSplit ? [
      ['pv-local','Autoconsommée',autoconsumed], ['pv-grid','Injectée au réseau',injection]
    ] : roughSolar ? [
      ['house','Autres usages',indicative.interval_pv_house_kwh,' estimés'],
      ['pv','Boiler',indicative.interval_pv_boiler_kwh,' estimé'],
      ['pv-grid','Injection',indicative.interval_pv_injection_kwh,' sur périodes communes'],
      ['unknown','PV non attribué',indicative.interval_pv_unknown_kwh]
    ] : roughExport ? [
      ['unknown','PV non attribué',total - indicative.export_shown_kwh],
      ['pv-grid','Injection',indicative.export_shown_kwh,' observée (partielle)']
    ] : [['unknown','Production PV non ventilée',unallocatedTotal]];
    draw(el('pv-home-bar'), el('pv-home-legend'), pvParts, barTotal);
    const devices = el('pv-archive-devices');
    if (devices) {
      // This version only knows the boiler and the lumped remainder. Never infer a new device from an aggregate.
      devices.hidden = !showSplit || autoconsumed === 0;
      const title = el('pv-archive-device-title');
      title.textContent = !complete ? 'Autoconsommation par type d’usage · périodes couvertes' :
        'Autoconsommation par type d’usage';
      draw(el('pv-archive-device-bar'), el('pv-archive-device-legend'), showSplit ?
        [['pv','Vers le boiler',solar],['house','Autres usages, non détaillés',other]] : [], autoconsumed);
    }
    const commonDuration = indicativeDuration(indicative.interval_seconds);
    const fallbackAt = data.production_total_context === 'HISTORY' && data.production_through ?
      new Date(data.production_through).toLocaleTimeString('fr-CH',{timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit'}) : '';
    const pvStatus = showSite ? 'Estimation PV / réseau : ' + kwh(siteTotal) + ' sur les périodes couvertes' :
      complete || roughSolar ? '' : partialPV ? 'Bilan partiel : la barre couvre ' + kwh(barTotal) + ' seulement' :
      roughExport ? 'Bilan partiel' : 'Répartition indisponible';
    el('pv-home-bar').setAttribute?.('aria-label', showSite || partialPV ?
      'Production ventilée sur les périodes couvertes : ' + kwh(barTotal) : 'Production photovoltaïque en kWh');
    el('pv-home-status').textContent = [pvStatus, fallbackAt ? 'PV relevé à ' + fallbackAt : ''].filter(Boolean).join(' · ');
    if (el('pv-home-status-detail')) el('pv-home-status-detail').textContent = showSite ? indicativeDuration(site.seconds) : partialPV ? 'Sur les périodes couvertes · ' + kwh(barTotal) :
      complete ? '' : [roughSolar ? '≈ Répartition indicative' : roughExport ? 'Injection observée seulement' : '',commonDuration].filter(Boolean).join(' · ');
    el('pv-home-note').textContent = [
      data.archive_message || 'Depuis minuit (Europe/Zurich).', 'Bilan strict : ' + (data.balance_status || 'non disponible.'),
      fallbackAt ? 'Total PV : dernier compteur validé avant le gel, sans extrapolation.' :
        data.production_total_context === 'UNAVAILABLE_AT_FREEZE' ? 'Aucun total PV fiable au moment du gel.' : null,
      'Estimation indicative : ' + indicativeCoverage(data),
      roughProduction ? 'Le total PV est issu de Solarman ; l’injection ne couvre que les intervalles réseau mesurés.' : null,
      roughProduction && roughExport ? 'Réseau suivi : ' + Math.floor(indicative.grid_covered_seconds / 60) + ' min sur ' +
        Math.floor(indicative.elapsed_seconds / 60) + ' min.' : null,
      roughSolar ? 'Le reste est non attribué. Puissance boiler demandée, non mesurée.' : null,
      roughProduction && strictPartial && strictMinutes !== null ? 'Les ' + strictMinutes +
        ' min de bilan strict acceptées restent dans le diagnostic, et ne couvrent pas toute la journée.' : null,
      roughProduction && !roughExport && !roughSolar ? indicative.export_exceeds_pv ?
        'Injection cumulée supérieure au PV : répartition laissée inconnue.' :
        'Injection non quantifiable : ventilation indisponible.' : null,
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
  const show = (data, message = '') => {
    if (stamp) stamp.textContent = message;
    if (pvDay) pvDay.textContent = message || 'Aujourd’hui · cumul en cours';
    render(message ? {...data, archive_message:message} : data);
    if (dayInput) {
      dayInput.value = selected || today;
      dayInput.max = today;
      dayInput.disabled = !today;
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
      show(confirmedSnapshot.data, [snapshotLabel(confirmedSnapshot), warning].filter(Boolean).join(' · '));
    } else {
      show(warning ? {} : live || {}, warning);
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
      if (result.day !== day) throw Error();
      if (result.snapshot) show(result.snapshot.data, snapshotLabel(result.snapshot));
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
