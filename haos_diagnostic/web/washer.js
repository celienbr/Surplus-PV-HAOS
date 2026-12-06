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
  let reading = false, configured = false;
  function render(data) {
    if (data.status === 'disabled') { card.hidden = true; return; }
    if (data.status === 'pending') return;
    if (data.status !== 'unavailable') configured = true;
    if (!configured) return;
    card.hidden = false;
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
    const percent = online && Number.isFinite(data.progress) && data.progress >= 0 && data.progress <= 100 ? data.progress : null;
    el('progress').hidden = percent === null;
    if (!online) return;
    el('selected').textContent = program(data.selected);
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
