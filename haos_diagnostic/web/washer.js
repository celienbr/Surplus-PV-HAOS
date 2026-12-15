'use strict';
(() => {
  const card = document.getElementById('lave-linge');
  if (!card) return;
  const el = name => document.getElementById('washer-' + name);
  const stateLabels = new Map(Object.entries({
    inactive:'Inactif', ready:'Prêt', delayedstart:'Démarrage différé',
    run:'En cours', pause:'En pause', actionrequired:'Action requise',
    finished:'Terminé', error:'Erreur', aborting:'Annulation',
  }));
  const programs = new Map(Object.entries({
    cotton_eco_4060:'Coton éco 40/60 °C', cotton:'Coton', easy_care:'Entretien facile',
    mix:'Mixte', delicates_silk:'Délicat soie', wool:'Laine', towels:'Serviettes',
    curtains:'Rideaux', shirts_blouses:'Chemises/chemisiers', outdoor:'Plein air',
    drum_clean:'Nettoyage du tambour', dark_wash:'Linge foncé', sport_fitness:'Sport/fitness',
    super_153045_super_1530:'Super 15/30 min', sensitive:'Sensible',
  }));
  const text = value => typeof value === 'string' && value ? value : 'Non renseigné';
  const program = value => programs.get(text(value).replace(/^laundry_care_washer_program_/, "")) || text(value);
  const formatDuration = seconds => {
    const m = Math.floor(seconds / 60), s = seconds % 60;
    return [m >= 60 ? Math.floor(m / 60) + ' h' : '', m % 60 ? (m % 60) + ' min' : '',
      s ? s + ' s' : ''].filter(Boolean).join(' ');
  };
  let reading = false, configured = false, selected = null, reported = null;
  const datetimeFormat = new Intl.DateTimeFormat('fr-CH',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
  function preview() {
    const finish = el('target'), minutes = el('minutes');
    el('deadline').textContent = '—';
    const local = new Date(finish.value), duration = Number(minutes.value), now = Date.now();
    const manual = Number.isInteger(duration) && duration >= 1 && duration <= 720;
    el('duration').textContent = manual
      ? formatDuration(duration * 60) + ' (durée confirmée)'
      : reported === null ? 'Durée non confirmée' : formatDuration(reported) + ' (indiquée, à vérifier)';
    el('duration-source').textContent = manual
      ? 'Source de la durée utilisée : confirmation manuelle.'
      : reported === null ? '' : 'Source indicative : champ « Délai avant la fin » de Home Connect.';
    const start = local.getTime() - (duration + 15) * 60000;
    const parts = finish.value.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/);
    const matches = when => parts && [when.getFullYear(), when.getMonth()+1, when.getDate(), when.getHours(), when.getMinutes()]
      .every((n, i) => n === Number(parts[i+1]));
    // Reject nonexistent local times and common DST overlaps instead of picking the first occurrence.
    const ambiguous = [30,60,90,120].some(delta => matches(new Date(local.getTime()+delta*60000)));
    let note;
    if (!selected) note = 'Sélectionne un programme dans Home Connect.';
    else if (!manual) note = 'Confirme la durée du programme pour calculer le dernier départ.';
    else if (!finish.value) note = 'Choisis une heure de fin.';
    else if (!matches(local) || ambiguous || start <= now || local.getTime() - now > 86400000)
      note = 'Choisis une heure de fin valide dans les 24 h, après la durée du cycle et la marge.';
    else {
      el('deadline').textContent = datetimeFormat.format(new Date(start));
      note = 'Surplus prioritaire ; appoint réseau possible à l’heure limite.';
    }
    if (el('plan-note').textContent !== note) el('plan-note').textContent = note;
  }
  // Preserve the existing local-time validation, including DST overlaps.
  const day=el('finish-day'),time=el('finish-time');
  for(const input of [day,time])input.addEventListener('input',()=>{
    el('target').value=day.value&&time.value?day.value+'T'+time.value:'';
    preview();
  });
  el('target')?.addEventListener('input',preview);
  el('minutes')?.addEventListener('input',preview);
  function render(data) {
    if (data.status === 'disabled') {
      card.dataset.available = 'no';
      el('plan').hidden = el('details').hidden = el('progress').hidden = true;
      el('status').textContent = 'Désactivé';
      return;
    }
    if (data.status === 'pending') return;
    if (data.status !== 'unavailable') configured = true;
    if (!configured) return;
    card.dataset.available = 'yes';
    const online = data.status === 'online';
    const hint = {
      invalid:'Vérifie le préfixe dans la configuration de Surplus PV.',
      unavailable:'Les états du lave-linge ne sont pas accessibles pour le moment.',
    }[data.status] || '';
    el('note').textContent = hint;
    el('note').hidden = !hint;
    const key = typeof data.operation === 'string' ? data.operation.split('.').pop().toLowerCase().replace(/[_ -]/g,'') : '';
    el('status').textContent = online
      ? (stateLabels.get(key) || text(data.operation))
      : ({offline:'Déconnecté',invalid:'Configuration invalide'}[data.status] || 'Indisponible');
    el('details').hidden = !online;
    el('plan').hidden = !online;
    const nextSelected = online && data.power !== false && typeof data.selected === 'string' && data.selected ? data.selected : null;
    if (nextSelected !== selected) {
      selected = nextSelected;
      el('minutes').value = '';
    }
    day.disabled=time.disabled=el('target').disabled = !selected;
    el('minutes').disabled = !selected;
    const percent = online && Number.isFinite(data.progress) && data.progress >= 0 && data.progress <= 100 ? data.progress : null;
    el('progress').hidden = percent === null;
    if (!online) return;
    el('selected').textContent = program(data.selected);
    reported = Number.isInteger(data.reported_duration_s) && data.reported_duration_s > 0 && data.reported_duration_s <= 43200 ? data.reported_duration_s : null;
    preview();
    el('active').textContent = program(data.active);
    el('power').textContent = data.power === true ? 'Allumée' : data.power === false ? 'Éteinte' : 'Indisponible';
    el('percent').textContent = percent === null ? 'Indisponible' : new Intl.NumberFormat('fr-CH',{maximumFractionDigits:1}).format(percent) + ' %';
    if (percent !== null) el('progress').value = percent;
    const end = typeof data.finish === 'string' ? new Date(data.finish) : null;
    el('finish').textContent = end && Number.isFinite(end.getTime())
      ? new Intl.DateTimeFormat('fr-CH',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(end)
      : 'Indisponible';
  }
  async function update() {
    if (reading || document.visibilityState === 'hidden') return;
    reading = true;
    try {
      const response = await fetch('./api/washer',{method:'GET', cache:'no-store',signal:AbortSignal.timeout(6000)});
      if (!response.ok) throw new Error('Washer state unavailable');
      const data = await response.json();
      if (data.configured === true) configured = true;
      render(data);
    } catch (_) { render({status:'unavailable'}); }
    finally { reading = false; }
  }
  update();
  window.setInterval(update, 20000);
  document.addEventListener('visibilitychange', update);
})();
