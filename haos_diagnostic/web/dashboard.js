
"use strict";
let currentData=null;
let expanded=false;
let rampDirty=false;
let rampBusy=false;
let fineDirty=false;
let fineBusy=false;
const $=id=>document.getElementById(id);
const text=(id,value)=>{const el=$(id);if(el)el.textContent=value};
const isnum=n=>typeof n==="number"&&Number.isFinite(n);
const kwh=n=>isnum(n)?n.toLocaleString("fr-CH",{maximumFractionDigits:2})+" kWh":"—";
const kw=n=>isnum(n)?n.toLocaleString("fr-CH",{maximumFractionDigits:3})+" kW":"—";
const watts=n=>isnum(n)?Math.round(n).toLocaleString("fr-CH")+" W":"—";
const celsius=n=>isnum(n)?n.toLocaleString("fr-CH",{maximumFractionDigits:1})+" °C":"—";
/* Nominal setpoint only: DAC percentage is not an electrical measurement. */
function manualPower(output){
 if (!output || output.mode !== 'MANUEL_REEL') return null;
 const percent=output.manual_percent, maximum=output.max_power_w;
 if (output.error || output.startup_pending || output.dac_recovery?.pending ||
     output.enabled !== true || !Number.isFinite(percent) || percent < 0 || percent > 100 ||
     !Number.isFinite(maximum) || maximum <= 0) return null;
 return {percent, nominalWatts:maximum * percent / 100};
}
function tag(id,state,label){
 const e=$(id);e.className="tag"+(state?" "+state:"");e.textContent=label;
}
function renderRampSettings(options){
 const up=options.auto_ramp_up_w, down=options.auto_ramp_down_w;
 text('auto-ramp-current',`Actuel : montée ${watts(up)} / rapport · descente ${watts(down)} / rapport`);
 // Status refresh must not overwrite a setting while it is being edited.
 if(!rampDirty&&!rampBusy){
  if(isnum(up))$('auto-ramp-up').value=up;
  if(isnum(down))$('auto-ramp-down').value=down;
 }
}
function renderFineSettings(options,status){
 const band=options.auto_fine_deadband_w,gain=options.auto_fine_gain_pct,
       step=options.auto_fine_step_w;
 text('auto-fine-current',`Actuel : ±${watts(band)} · gain ${gain??'—'} % · pas maximal ${watts(step)} / rapport`);
 if(!fineDirty&&!fineBusy){
  if(isnum(band))$('auto-fine-deadband').value=band;
  if(isnum(gain))$('auto-fine-gain').value=gain;
  if(isnum(step))$('auto-fine-step').value=step;
 }
 const trace=status.control_decision||{};
 const stamps=trace.meter_report_at;
 text('auto-fine-report',Array.isArray(stamps)&&stamps.length?
  'Derniers rapports compteur : '+stamps.join(' / ')+
  (trace.new_meter_sample?' · nouvelle correction possible':' · rapport inchangé, correction en attente'):
  'Horodatage de mesure compteur indisponible.');
}
let gridExpiry=null;
function renderGrid(status){
 clearTimeout(gridExpiry);
 const expiry=window.SurplusHomeSummary?.renderGrid(document,status);
 if(Number.isFinite(expiry))gridExpiry=setTimeout(()=>renderGrid(status),
  Math.max(10,expiry-Date.now()+10));
}
function render(p,requestStarted){
 renderGrid(p);
 text("application-version", typeof p.version === "string" && p.version.trim() ? "Version " + p.version : "Version indisponible");
 currentData=p; if(solarData) scheduleSolar(solarData); window.SurplusCurveUI?.render(p); renderTiles(p); renderAbsence(p);
 renderApplicationHealth(p);
 const o=p.options||{},w=p.weather||{},s=p.sensors||{},prof=p.profile||{};
 renderRampSettings(o);
 renderFineSettings(o,p);
 const output=p.output_control||{};
 window.SurplusHomeBoiler?.render(output,p,requestStarted);
 text('home-boiler-mode',output.startup_pending?'Reprise en attente':({AUTO:'ARRÊT',AUTO_REEL:'AUTO',MANUEL_REEL:'MANUEL'})[output.mode]||'Non confirmé');
 text('home-boiler-comfort',isnum(o.weather_min_c)&&o.comfort_time?'Confort '+celsius(o.weather_min_c)+' à '+o.comfort_time:'Confort non confirmé');
 const measuredAt=Date.parse(output.temperature_at||'');
 const age=(Date.now()-measuredAt)/1000;
 const measured=p.temperature_source==='HOME_ASSISTANT'&&isnum(output.temperature_c)&&
  Number.isFinite(age)&&age>=-2&&age<=(o.boiler_temperature_max_age_seconds??60);
 text("tile-temp",measured?celsius(output.temperature_c):"—");text('home-boiler-temperature',measured?celsius(output.temperature_c):'— °C');
 text('input-water',measured?celsius(output.temperature_c):'Inconnue · aucune mesure valide');
 text('boiler-headline',measured?celsius(output.temperature_c):'Température inconnue');
 const today=typeof w.gross_today_remaining_kwh==="number"?w.gross_today_remaining_kwh:prof.daily_today_remaining_kwh;
 const tomorrow=typeof w.gross_tomorrow_kwh==="number"?w.gross_tomorrow_kwh:prof.daily_tomorrow_kwh;
 const tomorrowTemp=typeof w.pac_outdoor_tomorrow_c==="number"?w.pac_outdoor_tomorrow_c:prof.tomorrow_temperature_c;
 const pi=s.pi||{},po=s.po||{};
 const gridOK=p.communication_healthy===true;
 tag("grid-tag",gridOK?"ok":p.status==="STARTING"?"":"bad",
  gridOK?"Connecté":p.status==="STARTING"?"Connexion…":"À vérifier");
 text("grid-meta",gridOK?(p.status==="POWER_UNKNOWN"?"Bilan incertain · Pi / Po":
  "Pi = achat · Po = injection"):"Communication non confirmée");
 text("g-pi",kw(pi.kw));
 text("g-po",kw(po.kw));
 text("g-grid",watts(p.meter_w));
 text("grid-headline",watts(p.meter_w));
 text("g-fresh",gridOK?
  "Âge du rapport utilisé : "+(p.meter_age_s??"—")+" s · Pi "+(pi.health||"—")+" · Po "+(po.health||"—")+
  (p.status==="POWER_UNKNOWN"?" · bilan de puissance ambigu.":""):
  "Le compteur ne communique pas de mesure récente exploitable. "+(p.error||""));
 text("weather-entity",o.pac_weather_entity||"weather.maison");
 if(prof.solar_status==="OK"||prof.solar_status==="PARTIAL")tag("pv-tag","ok","Courbe active");
 else if(w.pv_status==="OK"||prof.daily_pv_status==="OK")tag("pv-tag","warn","Totaux OK · courbe absente");
 else if(!w.enabled||w.pv_status==="OFF")tag("pv-tag","","Non évalué");
 else tag("pv-tag","bad","Indisponible");
 text("pv-today",kwh(today));
 text("pv-tomorrow",kwh(tomorrow));
 text("pv-headline",isnum(today)?"+ "+kwh(today):"Indisponible");
 text("pv-message",prof.solar_error||w.pv_error||"Prévisions horaires Forecast.Solar disponibles.");
 const daily=prof.daily_pv_diagnostic||{}, labels={OK:'valide',NOT_READ:'non lu',READ_ERROR:'lecture impossible',STALE:'périmé ou futur',UNAVAILABLE:'indisponible',INVALID:'valeur invalide',INVALID_UNIT:'unité invalide',TIMESTAMP_MISSING:'date absente',TIMESTAMP_INVALID:'date invalide',FUTURE:'date future',};
 const elapsed=(Date.now()-Date.parse(prof.generated_at))/1000;
 const dayDetail=key=>{const v=daily[key]||{},age=v.age_s;
  const seconds=Number.isFinite(age)&&Number.isFinite(elapsed)&&elapsed>=0?Math.max(0,Math.round(age+elapsed)):null;
  return (labels[v.status]||'non vérifié')+(seconds!==null?' · âge '+seconds+' s':'');};
 const alarm=p.application_health?.alarms?.find(a=>a.id==='A006');
 const alarmState=['OK','DEFAUT','NON_VERIFIABLE','DESACTIVE'].includes(alarm?.state)?alarm.state:'non vérifié';
 const hourly=['OK','PARTIAL','UNAVAILABLE','NOT_CONFIGURED','WAITING'].includes(prof.solar_status)?prof.solar_status:'non vérifié';
 const count=Number.isInteger(prof.solar_hourly_complete_hours)&&prof.solar_hourly_complete_hours>=0&&prof.solar_hourly_complete_hours<=48?prof.solar_hourly_complete_hours:null;
 text('forecast-solar-diagnostic','Aujourd’hui : '+dayDetail('today')+' · demain : '+dayDetail('tomorrow')+
  ' · horaire '+hourly+(count!==null?' · '+count+'/48 h couvertes':'')+
  ' · profil actualisé '+(Number.isFinite(elapsed)&&elapsed>=0&&elapsed<=604800?'il y a '+Math.round(elapsed)+' s':'à une date inconnue')+
  ' · âge fournisseur inconnu · A006 '+alarmState);
 text("profile-today",kwh(today));
 text("profile-tomorrow",kwh(tomorrow));
 if(isnum(prof.current_temperature_c)||isnum(tomorrowTemp))tag("meteo-tag","ok","Actif");
 else tag("meteo-tag","bad","À vérifier");
 text("meteo-temp",celsius(tomorrowTemp));
 text("meteo-current",celsius(prof.current_temperature_c));
 text("weather-headline",celsius(prof.current_temperature_c));
 text("weather-meta",o.weather_entity_migrated?"Ancienne option weather.home corrigée en mémoire → weather.maison":"Température prévue · "+(o.pac_weather_entity||"weather.maison"));
 const method=w.pac_forecast_method==="HOURLY_MEAN"?"Moyenne horaire":
  w.pac_forecast_method==="DAILY_MIDPOINT_APPROX"?"Min/max (approximation)":
  w.pac_forecast_method==="EXTERNAL_SENSOR"?"Capteur HA": "—";
 text("meteo-method",method);
 text("meteo-message",[prof.current_temperature_error,prof.meteo_error,w.pac_error].filter(Boolean).join(" · ")||"Température actuelle et prévision récupérées indépendamment.");
 text("setting-min",celsius(o.weather_min_c));
 text("setting-max",o.boiler_ceiling_configured?celsius(o.boiler_max_temp_c):"Non configuré");
 text("settings-headline",celsius(o.weather_min_c)+" – "+(o.boiler_ceiling_configured?celsius(o.boiler_max_temp_c):"inconnu"));
 text("settings-summary","Réserve "+watts(o.target_export_w)+" + "+watts(o.weather_reserve_w));
 $("card-settings").hidden = false;
 text("setting-extra",watts(o.weather_reserve_w));
 text("setting-time",(o.comfort_time||"—")+" · Europe/Zurich");
 text("setting-weather",o.weather_enabled?"Activée":"Désactivée");
 text("setting-pac",o.pac_enabled?"Activé":"Désactivé");
 text("setting-backup",o.grid_backup_enabled?"Autorisé":"Interdit");
 text("settings-migration",o.legacy_settings_active?"Réglages hérités actifs : recopiez-les dans les options HA, puis activez use_addon_settings et redémarrez.":"");
 text("setting-reserve",watts(o.target_export_w));
 if(w.pac_model_status==="ESTIMATED")tag("pac-tag","warn","Estimation active");
 else if(!o.pac_enabled)tag("pac-tag","","Désactivée");
 else tag("pac-tag","bad","Estimation indisponible");
 text("pac-kwh",kwh(w.pac_electric_tomorrow_kwh));
 text("pac-today",kwh(prof.pac_today_remaining_kwh));
 text("pac-headline",o.pac_enabled?kwh(prof.pac_today_remaining_kwh):"Estimation PAC désactivée");
 text("pac-cop",isnum(w.pac_cop_assumed)?String(w.pac_cop_assumed):"—");
 text("pac-reference",kwh(o.pac_reference_electric_kwh));
 text("pac-message",w.pac_error||(!o.pac_enabled?
   "Option pac_enabled désactivée : aucun calcul PAC.":
   "Modèle théorique. Les paramètres COP et consommation restent à calibrer."));
 $("poll-dot").className="statusdot "+(gridOK?"ok":"warn");
 renderCalculation(p);
 text("poll-text","Compteur "+(gridOK?"OK":"à vérifier")+" · PV "+
  (w.pv_status||"non évalué")+" · PAC "+(w.pac_model_status||"non évaluée")+
  " · "+p.version);
}

let absenceDirty=false, absenceBusy=false;
function renderAbsence(p){
 const a=p.absence||{}, labels={DISABLED:'Désactivé',SCHEDULED:'Programmé',ACTIVE:'Actif',FINISHED:'Terminé',UNAVAILABLE:'Indisponible'};
 const state=labels[a.state]||'Indisponible';
 text('absence-summary-status',state);
 const ceiling=isnum(a.ceiling_c)?celsius(a.ceiling_c):'plafond non confirmé';
 text('absence-status',state+(a.state==='ACTIVE'?' · Solaire seul jusqu’à '+ceiling:'')+
   (a.enabled&&a.arrival?' · Reprise le '+a.arrival:''));
 if(!absenceDirty&&!absenceBusy){
  $('absence-enabled').checked=a.enabled===true;
  $('absence-departure').value=a.departure||'';
  $('absence-arrival').value=a.arrival||'';
 }
}
$('absence-form').addEventListener('input',()=>{absenceDirty=true;text('absence-feedback','Modifications non enregistrées');});
async function saveAbsence(command){
 if(absenceBusy)return;
 if(!currentData?.weather_toggle_token){text('absence-feedback','Session indisponible');return;}
 absenceBusy=true;
 for(const id of ['absence-save','absence-cancel'])$(id).disabled=true;
 try{
  const response=await fetch('./api/preferences',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({token:currentData.weather_toggle_token,command:{absence:command}})});
  if(!response.ok){const error=await response.json().catch(()=>({}));throw Error(error.error||'Enregistrement impossible');}
  absenceDirty=false;text('absence-feedback','Enregistré');await update();
 }catch(error){text('absence-feedback','Non enregistré : '+error.message);}
 finally{absenceBusy=false;for(const id of ['absence-save','absence-cancel'])$(id).disabled=false;}
}
$('absence-form').addEventListener('submit',event=>{
 event.preventDefault();
 const enabled=$('absence-enabled').checked,departure=$('absence-departure').value,arrival=$('absence-arrival').value;
 if(enabled&&(!departure||!arrival||arrival<=departure)){
  text('absence-feedback','Choisir un retour après le départ.');return;
 }
 saveAbsence(enabled?{enabled:true,departure,arrival}:{enabled:false,departure:null,arrival:null});
});
$('absence-cancel').addEventListener('click',()=>saveAbsence({enabled:false,departure:null,arrival:null}));

const rampForm=$('auto-ramp-form');
rampForm.addEventListener('input',()=>{rampDirty=true;text('auto-ramp-feedback','Modifications non enregistrées');});
rampForm.addEventListener('submit',async event=>{
 event.preventDefault();
 if(rampBusy)return;
 const up=Number($('auto-ramp-up').value),down=Number($('auto-ramp-down').value);
 if(!Number.isInteger(up)||!Number.isInteger(down)||up<100||up>3000||down<100||down>6000){
  text('auto-ramp-feedback','Montée : 100–3 000 W ; descente : 100–6 000 W (entiers).');
  return;
 }
 if(!currentData?.weather_toggle_token){text('auto-ramp-feedback','Session non prête : réessayez.');return;}
 rampBusy=true;
 $('auto-ramp-save').disabled=true;
 $('auto-ramp-up').disabled=true;
 $('auto-ramp-down').disabled=true;
 text('auto-ramp-feedback','Enregistrement…');
 try{
  const response=await fetch('./api/preferences',{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({token:currentData.weather_toggle_token,
    command:{auto_ramp_up_w:up,auto_ramp_down_w:down}})
  });
  if(!response.ok){
   const error=await response.json().catch(()=>({}));
   throw new Error(error.error||`Erreur HTTP ${response.status}`);
  }
  rampDirty=false;
  text('auto-ramp-feedback','Enregistré · actif au prochain rapport gPlugK valide.');
  await update();
 }catch(error){text('auto-ramp-feedback','Non enregistré : '+error.message);}
 finally{
  rampBusy=false;
  $('auto-ramp-save').disabled=false;
  $('auto-ramp-up').disabled=false;
  $('auto-ramp-down').disabled=false;
 }
});

const fineForm=$('auto-fine-form');
fineForm.addEventListener('input',()=>{fineDirty=true;text('auto-fine-feedback','Modifications non enregistrées');});
fineForm.addEventListener('submit',async event=>{
 event.preventDefault();
 if(fineBusy)return;
 const band=Number($('auto-fine-deadband').value),
       gain=Number($('auto-fine-gain').value),
       step=Number($('auto-fine-step').value);
 if(!Number.isInteger(band)||!Number.isInteger(gain)||!Number.isInteger(step)||
    band<20||band>150||gain<20||gain>100||step<20||step>300){
  text('auto-fine-feedback','Bande : 20–150 W ; gain : 20–100 % ; pas fin : 20–300 W (entiers).');
  return;
 }
 if(!currentData?.weather_toggle_token){text('auto-fine-feedback','Session non prête : réessayez.');return;}
 fineBusy=true;
 for(const id of ['auto-fine-save','auto-fine-deadband','auto-fine-gain','auto-fine-step'])$(id).disabled=true;
 text('auto-fine-feedback','Enregistrement…');
 try{
  const response=await fetch('./api/preferences',{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({token:currentData.weather_toggle_token,
    command:{auto_fine_deadband_w:band,auto_fine_gain_pct:gain,auto_fine_step_w:step}})
  });
  if(!response.ok){
   const error=await response.json().catch(()=>({}));
   throw new Error(error.error||`Erreur HTTP ${response.status}`);
  }
  fineDirty=false;
  text('auto-fine-feedback','Enregistré · actif au prochain nouveau relevé gPlugK.');
  await update();
 }catch(error){text('auto-fine-feedback','Non enregistré : '+error.message);}
 finally{
  fineBusy=false;
  for(const id of ['auto-fine-save','auto-fine-deadband','auto-fine-gain','auto-fine-step'])$(id).disabled=false;
 }
});

function renderApplicationHealth(p){
 const health=p.application_health||{}, rows=health.alarms||[], heartbeat=p.heartbeat||{};
 const labels={OK:'OK',DEFAUT:'DÉFAUT',NON_VERIFIABLE:'Non vérifiable',NON_SOLLICITE:'Non sollicité',DESACTIVE:'Désactivé'};
 const active=rows.filter(row=>row.state==='DEFAUT').map(row=>row.id);
 text('application-health-state',health.state==='ALARME'?'ALARME'+(active.length?' — '+active.join(', '):''):health.state==='OK'?'OK':'À VÉRIFIER');
 const important=rows.filter(row=>row.state==='DEFAUT'||row.state==='NON_VERIFIABLE');
 text('application-action',important.map(row=>row.id+' : '+row.name+(row.state==='DEFAUT'?' — défaut':' — à vérifier')).join(' · '));
 const globalBadge=$('application-health-state'), healthPanel=$('application-health');
 if(globalBadge){
  globalBadge.dataset.state=health.state||'NON_VERIFIABLE';
  text('system-state',globalBadge.textContent);
  if($('system-state'))$('system-state').dataset.state=globalBadge.dataset.state;
 }
 if(healthPanel)healthPanel.dataset.state=health.state||'NON_VERIFIABLE';
 text('application-health-mode',p.output_control?.dac_recovery?.pending ?
  'Récupération automatique du DAC à 0 mA · chauffe suspendue.' :
  heartbeat.state==='DEFAUT' ?
  'Heartbeat en défaut · commande non confirmée.' :
  health.state==='ALARME' ? 'Une intervention est nécessaire.' :
  health.state==='OK' ? 'Aucun défaut identifié dans les fonctions surveillées.' :
  'Une information nécessaire reste à vérifier.');
 const estimate=p.comfort_estimate;
 text('application-health-estimate',estimate?'Estimation du besoin avec hypothèse 35 °C ; ce n’est pas une mesure et elle n’autorise pas la chauffe.':'');
 const container=$('application-alarms'); if(!container)return;
 container.replaceChildren();
 for(const alarm of rows){
  const item=document.createElement('article');item.className='application-alarm';
  const identifier=document.createElement('span');identifier.className='application-alarm-id';identifier.textContent=alarm.id;
  const name=document.createElement('strong');name.textContent=alarm.name;
  const state=document.createElement('span');state.className='application-badge';state.dataset.state=alarm.state;state.textContent=alarm.id==='A002'&&alarm.state==='NON_VERIFIABLE'?'NON CONFIRMÉ':labels[alarm.state]||'Non vérifiable';
  const description=document.createElement('p');description.textContent=alarm.description;
  const when=document.createElement('time');
  if(alarm.at){const stamp=new Date(alarm.at);when.textContent=Number.isNaN(stamp.valueOf())?alarm.at:stamp.toLocaleString('fr-CH');when.dateTime=alarm.at;}
  else when.textContent='Aucun diagnostic daté';
  item.append(identifier,name,state,description,when);container.append(item);
 }
}

function renderCalculation(p){
 const o=p.options||{},w=p.weather||{},prof=p.profile||{};
 text('calc-pv',kwh(w.gross_tomorrow_kwh??prof.daily_tomorrow_kwh));
 text('calc-pac',kwh(w.pac_electric_tomorrow_kwh));
 text('calc-surplus',isnum(w.pac_electric_tomorrow_kwh)?kwh(w.usable_tomorrow_assumed_kwh):'Inconnu');
 text('calc-note','Consommations maison et batterie inconnues : aucun surplus futur n’est déduit de la production PV brute. '+(!isnum(w.pac_electric_tomorrow_kwh)?'Estimation PAC absente.':''));
 const adaptive=w.status==='ADAPTIVE';
 text('calc-target',celsius(adaptive?w.target_c:o.boiler_max_temp_c));
 text('calc-target-state',adaptive?'Consigne calculée maintenant':'Plafond manuel · adaptation inactive');
 const output=p.output_control||{};
 const manual=manualPower(output);
 const unconfirmed=output.error||output.startup_pending||output.dac_recovery?.pending;
 const requested=unconfirmed?null:output.mode==='AUTO_REEL'?(output.enabled?output.auto_requested_power_w:0):output.mode==='AUTO'?0:manual?.nominalWatts;
 text('calc-heat',watts(requested));text('calc-heat-state',unconfirmed?'Commande non confirmée · '+(output.reason||'—'):output.mode==='AUTO'?'Arrêt':output.mode==='MANUEL_REEL'?(manual?'Consigne nominale estimée · '+manual.percent.toLocaleString('fr-CH')+' % DAC':'Commande non confirmée · '+(output.reason||'—')):'État : '+(output.reason||'—'));
 text('calc-protection',!isnum(p.meter_w)?'Mesure inexploitable':o.grid_backup_enabled?'Appoint confort autorisé':'Surplus uniquement');
 text('calc-reserve','Réserve appliquée : '+watts(o.target_export_w+(o.weather_enabled?o.weather_reserve_w:0)));
 text('calc-decision',w.decision||'Stratégie non évaluée');
 text('fallback-pv',w.pv_status==='UNAVAILABLE'?'Repli actif · prévision journalière absente':(prof.daily_pv_status==='OK'||w.pv_status==='OK')?'Totaux journaliers disponibles':'État non confirmé');
 text('fallback-weather',prof.meteo_status==='UNAVAILABLE'?'Météo horaire indisponible':w.pac_model_status==='UNAVAILABLE'?'Prévision PAC indisponible':!o.pac_enabled?'PAC désactivée · exclue du modèle':prof.meteo_status==='PARTIAL'?'Prévisions horaires partielles':prof.meteo_status==='OK'?'Prévisions horaires disponibles':'État non confirmé');
 text('fallback-grid',!isnum(p.meter_w)?'Repli actif · mesure inexploitable':p.meter_w>=-(adaptive?w.reserve_for_other_uses_w:o.target_export_w)?'Surplus insuffisant · '+(p.control_state||'—'):'Injection disponible · '+(p.control_state||'—'));
 renderComfort(p.comfort,o);
 window.SurplusChart?.setStatus(p);
}
function swissInstant(value){
 const stamp=typeof value==='string'?Date.parse(value):NaN;
 return Number.isFinite(stamp)?new Intl.DateTimeFormat('fr-CH',{timeZone:'Europe/Zurich',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',timeZoneName:'shortOffset'}).format(new Date(stamp)):'—';
}
function renderComfort(plan,options={}){
 const c=plan||{};
 const labels={MINIMUM_REACHED:'Minimum atteint',WAITING_SURPLUS:'Attente du surplus',BACKUP_DUE:'Départ prudent atteint',INSUFFICIENT_TIME:'Temps insuffisant',MISSED_DEADLINE:'Échéance manquée',MISSED_DISABLED:'Échéance manquée · appoint interdit',THERMAL_LIMIT:'Plafond thermique atteint',WAITING:'En attente',FAULT:'Calcul inhibé',INVALID:'Paramètres invalides',COMFORT_MET:'Minimum atteint',SATISFIED:'Minimum atteint',SOLAR_EXPECTED:'Solaire attendu',WAIT_SOLAR:'Attente du solaire',WAITING_SOLAR:'Attente du solaire',WAIT_BACKUP:'Appoint différé',WAITING_BACKUP:'Appoint différé',BACKUP_REQUIRED:'Appoint requis',BACKUP_ACTIVE:'Appoint demandé',BACKUP:'Appoint demandé',IMPOSSIBLE:'Échéance hors capacité',BACKUP_DISABLED:'Appoint interdit',UNAVAILABLE:'Plan indisponible',SURPLUS_ONLY:'Surplus uniquement'};
 const code=c.status||'WAITING';
 tag('comfort-status',!plan?'':c.theoretical_possible===false||['FAULT','INVALID','IMPOSSIBLE','UNAVAILABLE'].includes(code)?'bad':(c.backup_requested_w ?? c.backup_power_w)>0?'warn':'ok',c.backup_requested_w>0?labels.BACKUP_ACTIVE:labels[code]||code);
 text('comfort-reason',(c.reason||'Aucun plan reçu. Les valeurs manquantes ne valent pas zéro.')+(c.gate_state?' Filtre de commande : '+c.gate_state+'.':''));
 text('comfort-deadline',swissInstant(c.deadline));text('comfort-start',swissInstant(c.latest_start));
 text('comfort-need',kwh(c.energy_needed_kwh));text('comfort-solar',kwh(c.solar_before_deadline_kwh));
 text('comfort-backup-energy',kwh(c.backup_energy_kwh));text('comfort-backup-power',watts(c.backup_requested_w ?? c.backup_power_w));
 text('comfort-feasibility',c.theoretical_possible===true?'Capacité suffisante selon le modèle ; confort réel non garanti.':c.theoretical_possible===false?'Minimum non garanti : délai, puissance ou autorisation insuffisants.':'Faisabilité non évaluée.');
 text('comfort-forecast','Prévisions : '+(c.forecast_status||'non évaluées')+' · appoint réseau '+(options.grid_backup_enabled===true?'autorisé uniquement jusqu’au minimum':'interdit')+'.');
}
let updating=false;
async function update(){
 if(updating)return;updating=true;
 const requestStarted=performance.now();
 try{const response=await fetch("./api/status",{cache:"no-store",signal:AbortSignal.timeout(12000)});
 if(!response.ok)throw Error('HTTP '+response.status);render(await response.json(),requestStarted);
 document.body.classList.remove('disconnected');
 }catch(error){document.body.classList.add('disconnected');renderTiles({});renderGrid({});if(solarData) scheduleSolar(solarData,{});text("tile-temp","—");text('application-version','Version non vérifiable · hors connexion');text('absence-summary-status','Indisponible');text('absence-status','État non confirmé · connexion perdue');text('poll-text','Connexion perdue · valeurs précédentes périmées');
 renderApplicationHealth({application_health:{state:'NON_VERIFIABLE',alarms:(currentData?.application_health?.alarms||[]).map(a=>({...a,state:'NON_VERIFIABLE'}))}});
 currentData=null;
 text('application-health-mode','Connexion perdue · état actuel non confirmé.');
 window.SurplusHomeBoiler?.offline();text('home-boiler-mode','État inconnu · connexion perdue');
 text('home-boiler-temperature','— °C');text('calc-heat','—');text('calc-heat-state','État non confirmé · connexion perdue');
 tag('grid-tag','bad','Données périmées');text('calc-protection','État inconnu');
 text('fallback-grid','Communication interface perdue · état non confirmé');
 tag('comfort-status','bad','Plan périmé');text('comfort-reason','Communication perdue : le plan affiché ne confirme pas l’état actuel.');
 for(const id of ['input-water'])text(id,'Inconnu · connexion perdue');
 text('boiler-headline','État inconnu · connexion perdue');
 }finally{updating=false;}
}
$('expand-all').onclick=()=>{expanded=!expanded;document.querySelectorAll('#page-inputs details').forEach(e=>e.open=expanded);text('expand-all',expanded?'Replier':'Tout ouvrir');};
window.surplusRefreshDashboard=update;
let solarExpiry=null,solarBusy=false,solarData=null;
const swissDateFormatter=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Zurich',
 year:'numeric',month:'2-digit',day:'2-digit'});
const swissDay=stamp=>swissDateFormatter.format(stamp);
function nextSwissMidnight(now){
 const day=swissDay(new Date(now));let low=now,high=now+27*3600000;
 while(high-low>1){const mid=Math.floor((low+high)/2);
  if(swissDay(new Date(mid))===day)low=mid;else high=mid;}
 return high;
}
function renderSolarActual(data,status=currentData){
 const pv=data.pv_actual||{};
 const splitExpiry=window.SurplusHomeSummary?.render(document,data,Date.now(),status);
 const fresh=reading=>reading?.status==='OK' && isnum(reading.value) &&
  Number.isFinite(Date.parse(reading.at||'')) && Date.parse(reading.at)<=Date.now()+2000 &&
  Number.isFinite(Date.parse(reading.valid_until||'')) && Date.now()<=Date.parse(reading.valid_until);
 const freshToday=reading=>fresh(reading) && swissDay(new Date(reading.at))===swissDay(new Date());
 const power=fresh(pv.power)?watts(pv.power.value):'—';
 const todayStale=pv.energy_today?.status==='STALE' ||
  (pv.energy_today?.status==='OK' && !freshToday(pv.energy_today));
 const today=freshToday(pv.energy_today)?kwh(pv.energy_today.value):todayStale?'— · périmée':'—';
 text('solarman-power-detail',power);text('summary-pv-actual',power);
 text('solarman-energy-detail',today);text('summary-pv-actual-today','Aujourd’hui : '+today);
 text('summary-pv-actual-source',pv.source || pv.power?.source || 'Source indisponible');
 const stale=pv.power?.status==='STALE' || (pv.power?.status==='OK' && !fresh(pv.power));
 tag('solarman-tag',fresh(pv.power)?'ok':'bad',fresh(pv.power)?'Mesure disponible':stale?'Données périmées':'Indisponible');
 const expiries=[fresh(pv.power)?pv.power:null,freshToday(pv.energy_today)?pv.energy_today:null]
  .filter(Boolean).map(r=>Date.parse(r.valid_until));
 if(freshToday(pv.energy_today))expiries.push(nextSwissMidnight(Date.now()));
 if(Number.isFinite(splitExpiry))expiries.push(splitExpiry);
 return expiries;
}
function scheduleSolar(data,status=currentData){
 clearTimeout(solarExpiry);
 const expiries=renderSolarActual(data,status);
 if(expiries.length)solarExpiry=setTimeout(()=>{
  scheduleSolar(data,status);updateSolarActual();
 },Math.max(10,Math.min(...expiries)-Date.now()+10));
}
async function updateSolarActual(){
 if(solarBusy)return;solarBusy=true;
 try{
  const response=await fetch('./api/energy?period=day',{cache:'no-store',signal:AbortSignal.timeout(12000)});
  if(!response.ok)throw Error('HTTP '+response.status);
  const data=await response.json();
  solarData=data;scheduleSolar(data);
 }catch(error){
  clearTimeout(solarExpiry);solarData=null;
  renderSolarActual({});
  text('summary-pv-actual-source','Source non vérifiable · connexion perdue');
  tag('solarman-tag','bad','Non vérifiable');
 }finally{solarBusy=false;}
}
updateSolarActual();setInterval(updateSolarActual,30000);
update();setInterval(update,5000);
if(/\/profil(?:\.html)?$/.test(location.pathname)&&!location.hash)location.hash='profil';
// Mount the navigation only once the full document and theme controls are ready.
document.addEventListener('DOMContentLoaded',mountNavigation);
let tune=[];
const tile=(id,value)=>$(id).querySelector('small').textContent=value;
function renderTiles(p){
 const o=p.options||{}, s=p.output_control||{}, f=p.first_shower_options||{};
 text('plan-network',p.communication_healthy===true&&isnum(p.meter_w)?(p.meter_w>0?'+':'')+watts(p.meter_w):'—');
 const target=s.mode==='MANUEL_REEL'?s.target_c:p.auto_applied?.target_c;
 $('house-target').hidden=s.mode==='AUTO';
 text('active-target',s.startup_pending||s.error||s.dac_recovery?.pending?'—':celsius(target));
 tile('auto-link',(o.predictive_target_enabled===true?'Prévision':o.predictive_target_enabled===false?'Utilisateur':'—')+' · Plafond '+celsius(o.auto_target_c??o.boiler_max_temp_c));
 tile('manual-link','Mémoire · '+celsius(o.manual_target_c)+' · '+(isnum(o.manual_percent)?o.manual_percent+' %':'—'));
 tile('shower-link',p.first_shower?.status==='ABSENCE_SUSPENDED'?'Suspendue · Vacances':p.first_shower?.status==='STATE_UNAVAILABLE'?'Indisponible':
  f.enabled===false?'Désactivée':f.enabled?(f.time||'—')+' · '+celsius(f.target_c)+' · '+(f.grid_enabled?'Appoint':'Solaire'):'—');
 tile('evening-link',(o.comfort_time||'—')+' · '+celsius(o.weather_min_c)+(o.grid_backup_enabled===true?' · Appoint':o.grid_backup_enabled===false?' · Solaire':''));
 const age=(Date.now()-Date.parse(s.temperature_at))/1000;
 const gap=p.temperature_source==='HOME_ASSISTANT'&&isnum(s.temperature_c)&&isnum(o.weather_min_c)&&age>=-2&&age<=(o.boiler_temperature_max_age_seconds??60)?o.weather_min_c-s.temperature_c:null;
 text('evening-gap',gap===null?'Écart non vérifiable':gap>0?'Écart au minimum du soir · '+celsius(gap):'Minimum du soir atteint à la sonde.');
 text('health-text',({OK:'Fonctionnement normal',ALARME:'Attention'})[p.application_health?.state]||'Non vérifiable');
 text('health-version',p.version?'Surplus PV · '+p.version:'Version indisponible');
 requestAnimationFrame(()=>tune.forEach(sync=>sync()));
}

function mountNavigation(){
// Native sheets. Keep each form, the command controller and all polling cycles
// mounted once, including when history returns to a previous tab.
const boilerFrame=$('boiler-frame'), drawer=$('drawer'), content=$('sheet-body');
const pages=[...document.querySelectorAll('[data-page]')];
const groups=[
 ['pilotage','Vacances','absence-form'],
 ['pilotage','Consigne Auto','boiler-auto-options'],
 ['pilotage','Réglages manuels','manual-settings'],
 ['pilotage','Première douche','first-shower-card'],
 ['pilotage','Confort du soir','comfort-settings-form'],
 ['pilotage','Diagnostic du boiler','output-panel',true],
 ['pilotage','Plan de confort','calcul'],
 ['pilotage','Lave-linge','lave-linge'],
 ['profil','Séries','series'],['profil','Tableau · Zurich','values'],
 ['profil','Archives et exports','historic'],
 ['systeme','Économies','economies-settings'],
 ['systeme','Journal technique','journal',true],
 ['systeme','Diagnostic du bilan','balance-diagnostic',true],
 ['systeme','Paramètres Auto','auto-ramp-settings',true],
 ['systeme','Sortie et état','sorties',true],
 ['systeme','État de l’application','application-health']
];
const sheets=new Map();
for(const [page,title,id,diagnostic] of groups){
 const node=$(id);
 sheets.set(id,{page,title,node,diagnostic});
 if(node){node.hidden=true;content.append(node);}
}
const aliases={energie:'accueil',maison:'pilotage',courbes:'profil','theme-slot':'preferences',
 'pv-accueil-title':'accueil','pv-home-heading':'accueil','pilotage-heading':'pilotage',
 'detailled-pages':'pilotage',diagnostic:'systeme','first-shower-form':'first-shower-card',
 'comfort-settings':'comfort-settings-form','manual-target':'manual-settings',
 'auto-settings-form':'boiler-auto-options','history-logs':'journal'};

tune=[['auto-ramp-up','Montée','W'],['auto-ramp-down','Descente','W'],
 ['auto-fine-deadband','Bande morte ±','W'],['auto-fine-gain','Gain','%'],['auto-fine-step','Pas fin maximal','W']]
 .map(([id,label,unit])=>window.SurplusStepper($(id),label,unit));
$('page-inputs').append($('card-settings'));
const watcher=new MutationObserver(()=>{
 const card=$('lave-linge');
 $('laundry-row').hidden=card.dataset.available!=='yes';
 tile('washer-link',($('washer-plan').hidden?'':$('washer-selected').textContent+' · ')+$('washer-status').textContent);
});
watcher.observe($('lave-linge'),{attributes:true,childList:true,subtree:true});
function adjust(delta){
 const slider=$('home-boiler-power');
 if(slider.disabled)return;
 const old=slider.value;slider.stepUp(delta);
 if(old!==slider.value)for(const type of ['input','change'])slider.dispatchEvent(new Event(type,{bubbles:true}));
}
document.querySelectorAll('#quick-boiler .adjust button').forEach((b,i)=>b.onclick=()=>adjust(i?1:-1));
const modeButtons=document.querySelectorAll('#modes button');
function syncController(){
 const doc=boilerFrame.contentDocument;
 for(const btn of modeButtons){
  const source=doc?.querySelector('[data-output-mode="'+btn.dataset.mode+'"]');
  btn.disabled=!source?.hasAttribute('aria-pressed');
  btn.setAttribute('aria-pressed',source?.getAttribute('aria-pressed')||'false');
  btn.onclick=()=>source?.click();
 }
 const alert=doc?.getElementById('boiler-alert');
 text('mode-error',doc?.getElementById('output-error')?.textContent||(!alert?.hidden&&alert?.textContent)||'');
}
function syncBoilerFrameView(){
 const child=boilerFrame.contentWindow;
 if(child?.SurplusViewMode)child.SurplusViewMode.set(window.SurplusViewMode.selected());
}
function resizeBoilerFrame(){
 const main=boilerFrame.contentDocument?.querySelector('main');
 if(main&&!boilerFrame.hidden)boilerFrame.style.height=Math.ceil(main.getBoundingClientRect().height+4)+'px';
}
function setupFrame(){
 const doc=boilerFrame.contentDocument;
 if(!doc?.getElementById('output-panel')||doc.body.dataset.linked)return;
 doc.body.dataset.linked='true';
 syncBoilerFrameView();
 new ResizeObserver(resizeBoilerFrame).observe(doc.querySelector('main'));
 const observer=new MutationObserver(syncController);
 for(const node of doc.querySelectorAll('#output-error,#boiler-alert,[data-output-mode]'))
  observer.observe(node,{attributes:true,childList:true,subtree:true});
 doc.addEventListener('keydown',e=>{if(e.key==='Escape')dismiss();});
 syncController();
 if(drawer.open&&!boilerFrame.hidden)showForm(drawer.dataset.active);
}
function showForm(id){
 const child=boilerFrame.contentWindow;
 child?.showBoilerForm?.(id);
 resizeBoilerFrame();
}
boilerFrame.addEventListener('load',setupFrame);
setupFrame();
let activePage='',focusOrigin=null,scrollOrigin=0,pendingFocusOrigin=null,pendingDismissPage=null;
function dismiss(){
 if(!drawer.open||pendingDismissPage)return;
 if(history.state?.sheet){
  const parent=activePage;pendingDismissPage=parent;
  history.back();
  // Some browser histories skip script-created entries; dismissal must stay on its parent page.
  setTimeout(()=>{if(pendingDismissPage===parent){pendingDismissPage=null;history.replaceState(null,'','#'+parent);openLinkedDetails();}},300);
 }else {history.replaceState(null,'','#'+activePage);openLinkedDetails();}
}
$('close-drawer').onclick=dismiss;
drawer.addEventListener('cancel',e=>{e.preventDefault();dismiss();});
drawer.addEventListener('click',e=>{
 if(e.target===drawer&&e.clientY<drawer.getBoundingClientRect().top)dismiss();
});
let dragStart;
drawer.addEventListener('pointerdown',e=>{
 if(e.target.closest('.handle,header')&&!e.target.closest('button')){
  dragStart=e.clientY;drawer.setPointerCapture(e.pointerId);
 }
});
drawer.addEventListener('pointerup',e=>{
 if(dragStart!=null&&e.clientY-dragStart>55)dismiss();
 dragStart=null;
});
drawer.addEventListener('pointercancel',()=>{dragStart=null;});
function openLinkedDetails(){
 let id=location.hash.slice(1);
 try{id=decodeURIComponent(id);}catch(_){id='';}
 if(!id)id=/\/entrees$/.test(location.pathname)?'entrees':'accueil';
 if(Object.hasOwn(aliases,id))id=aliases[id];
 const target=$(id);
 const key=sheets.has(id)?id:[...sheets].find(([,s])=>s.node?.contains(target))?.[0];
 const sheet=sheets.get(key);
 const destination=sheet?(history.state?.parentPage||sheet.page):target?.closest('[data-page]')?.id;
 const page=pages.find(p=>p.id===destination)||$('accueil');
 const switched=activePage!==page.id;
 activePage=page.id;
 for(const panel of pages)panel.hidden=panel!==page;
 const slot=page.id==='accueil'?$('energy-boiler'):$('house-boiler');
 if($('quick-boiler').parentElement!==slot){
  if(page.id==='accueil')slot.append($('quick-boiler'));else $('mode-error').before($('quick-boiler'));
 }
 const gauge=$('boiler-live-gauge');
 if(gauge && gauge.parentElement!==slot) {
  if(page.id==='accueil')slot.append(gauge);else $('mode-error').before(gauge);
 }
 for(const a of document.querySelectorAll('.bottom a')){
  if(a.hash==='#'+page.id)a.setAttribute('aria-current','page');
  else a.removeAttribute('aria-current');
 }
 if(switched)scrollTo(0,0);
 for(const child of content.children)child.hidden=true;
 if(sheet&&(!sheet.diagnostic||window.SurplusViewMode.selected()==='diagnostic')){
  if(!drawer.open){scrollOrigin=scrollY;focusOrigin=pendingFocusOrigin||document.activeElement;pendingFocusOrigin=null;}
  text('drawer-title',sheet.title);
  drawer.dataset.active=key;
  const view=sheet.node||boilerFrame;
  view.hidden=false;
  if(view.tagName==='DETAILS')view.open=true;
  if(!drawer.open)drawer.showModal();
  if(view===boilerFrame)showForm(key);
  if(key==='historic')$('archive-day').setAttribute('aria-label','Jour à consulter (UTC)');
  if(key==='lave-linge'&&$('lave-linge').dataset.available!=='yes'){
   text('washer-status','Non disponible');
   $('washer-plan').hidden=true;$('washer-details').hidden=true;
  }
  if(key==='journal'&&$('logs-view').hidden)$('history-logs').click();
  if(key==='application-health')view.querySelector('details').open=true;
  drawer.scrollTop=0;
  if(target&&target!==view)target.scrollIntoView({block:'nearest'});
 }else{
  if(drawer.open){
   const origin=focusOrigin;
   drawer.close();origin?.focus({preventScroll:true});
   if(!switched)scrollTo(0,scrollOrigin);
  }else if(target&&target!==page&&page.contains(target)){
   for(let node=target;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true;
   target.scrollIntoView({block:'start'});
  }else scrollTo(0,0);
 }
 if(page.id==='profil')requestAnimationFrame(()=>window.dispatchEvent(new Event('resize')));
}
document.addEventListener('click',e=>{
 const link=e.target.closest('a[href^="#"]');
 if(!link||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button!==0)return;
 e.preventDefault();
 const hash=link.hash;
 if(!drawer.open&&sheets.has(hash.slice(1)))pendingFocusOrigin=link;
 if(hash!==location.hash)history.pushState(sheets.has(hash.slice(1))?{sheet:true,parentPage:activePage}:null,'',hash);
 openLinkedDetails();
});

window.addEventListener('hashchange',()=>{
 if(pendingDismissPage){
  const parent=pendingDismissPage;pendingDismissPage=null;
  if(location.hash!=='#'+parent)history.replaceState(null,'','#'+parent);
 }
 openLinkedDetails();
});
$('archive-open').addEventListener('click',()=>{if($('archive-day').value)dismiss();});
$('leave-diagnostic').onclick=()=>window.SurplusViewMode.set('normal');
$('diagnostic-switch').onclick=()=>window.SurplusViewMode.set(window.SurplusViewMode.selected()==='normal'?'diagnostic':'normal');
window.addEventListener('surplus-view-change',()=>{
 $('diagnostic-switch').setAttribute('aria-checked',String(window.SurplusViewMode.selected()==='diagnostic'));
 syncBoilerFrameView();
 if(drawer.open&&sheets.get(drawer.dataset.active)?.diagnostic&&window.SurplusViewMode.selected()==='normal')dismiss();
});
function segments(){
 for(const row of document.querySelectorAll('[data-select]')){
  const id=row.dataset.select,select=$(id);
  const values=id==='theme-picker'?['auto','light','dark']:[...select.options].map(opt=>opt.value);
  for(const v of values){
   const button=document.createElement('button');
   button.textContent=({auto:'Système',excel:'Excel CH',standard:'CSV standard'})[v]||[...select.options].find(o=>o.value===v).text;
   button.onclick=()=>{select.value=v;select.dispatchEvent(new Event('change'));};
   button.dataset.value=v;row.append(button);
  }
  const sync=()=>{for(const b of row.children)b.setAttribute('aria-pressed',String(b.dataset.value===select.value));};
  select.addEventListener('change',sync);
  if(id==='theme-picker')window.addEventListener('surplus-theme-change',sync);
  sync();
 }
 $('diagnostic-switch').setAttribute('aria-checked',String(window.SurplusViewMode.selected()==='diagnostic'));
}
segments();
function liveClock(){
 const t=new Date(),zone={timeZone:'Europe/Zurich'};
 const day=t.toLocaleDateString('fr-CH',{...zone,weekday:'short',day:'numeric',month:'long',year:'numeric'});
 text('live-clock',day+'   •   '+t.toLocaleTimeString('fr-CH',{...zone,hour:'2-digit',minute:'2-digit'})+'   ·   Zurich');
}
liveClock();setInterval(liveClock,15000);
$('copy-day').onclick=()=>{
 $('balance-diag-copy-frozen').click();
};
new MutationObserver(()=>text('day-copy-message',$('balance-diag-copy-result').textContent))
 .observe($('balance-diag-copy-result'),{childList:true});
openLinkedDetails();
}
