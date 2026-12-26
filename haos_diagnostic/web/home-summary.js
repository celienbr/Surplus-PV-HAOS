"use strict";
/* Read-only photovoltaic overview. Device attribution is intentionally absent:
   the current API only supplies the site aggregate, not verified device flows. */
(function(root){
 const stamp=value=>typeof value==='string'?Date.parse(value):NaN;
 const nonnegative=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0;
 const date=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Zurich',year:'numeric',month:'2-digit',day:'2-digit'});
 const fmt=(value,precision)=>value.toLocaleString('fr-CH',{maximumFractionDigits:precision});
 const watts=value=>value===null?'Indisponible':value>=1000?fmt(value/1000,2)+' kW':fmt(value,0)+' W';
 const fresh=(reading,now)=>reading?.status==='OK'&&nonnegative(reading.value)&&
  Number.isFinite(stamp(reading.at))&&stamp(reading.at)<=now+2000&&
  Number.isFinite(stamp(reading.valid_until))&&stamp(reading.valid_until)>=now&&
  stamp(reading.valid_until)>=stamp(reading.at);

 function view(data,now=Date.now(),status){
  const p=data?.pv_actual?.power;
  const day=data?.pv_actual?.energy_today;
  const self=data?.self_consumption;
  const flow=self?.power;
  const pv=fresh(p,now)?p.value:null;
  const today=fresh(day,now)&&date.format(new Date(day.at))===date.format(new Date(now))?day.value:null;
  const consistent=pv!==null&&self?.available===true&&self.topology_verified===true&&
   flow?.topology_verified===true&&fresh(flow,now)&&stamp(flow.pv_at)===stamp(p.at)&&
   Math.abs(stamp(flow.grid_at)-stamp(p.at))<=15000&&flow.pv_ac_w===pv&&
   nonnegative(flow.export_w)&&flow.export_w<=pv&&flow.value<=pv&&Math.abs(pv-flow.value-flow.export_w)<.05;
  // Display only: the missing direction is a remembered zero, not a new report.
  // Never feed this estimate to accounting, history or regulation.
  const grid=gridView(status,now);
  const direction=grid.exported>0?'po':grid.imported>0?'pi':null;
  const report=direction&&stamp(status?.sensors?.[direction]?.reported_at);
  const estimated=!consistent&&pv!==null&&self?.available===false&&self.topology_verified===true&&
   self.reason==='Autoconsommation : non disponible — deux canaux réseau récents requis'&&
   status?.measurement_coverage==='ONE_RECENT'&&direction!==null&&Number.isFinite(report)&&
   Math.abs(report-stamp(p.at))<=15000&&(grid.exported===null||grid.exported<=pv);
  const local=consistent?flow.value:estimated?pv-(grid.exported??0):null;
  const exported=consistent?flow.export_w:estimated?grid.exported:null;
  const ratio=local!==null&&pv>0?100*local/pv:null;
  const expiry=consistent?stamp(flow.valid_until):estimated?Math.min(stamp(p.valid_until),grid.expiry):null;
  const imported=estimated?grid.imported:consistent && Number.isFinite(flow.grid_w) &&
   Math.abs(Math.max(0,-flow.grid_w)-exported)<.05 ? Math.max(0,flow.grid_w) : null;
  return {pv,today,local,exported,imported,ratio,expiry,estimated,
   note:pv===0?'Pas de production en cours.':ratio===null?'Répartition indisponible.':
    Math.round(ratio)+' % de la production utilisée sur place',
   allocation:local===null?'Aucune part par appareil vérifiée.':local===0?
    'Aucun flux solaire à répartir sur place.':'Aucune part solaire par appareil mesurée.'};
 }
 // /api/status retains a qualified meter reading even if an unrelated
 // thermal/planner check fails. Use its age, coverage and Pi/Po reports;
 // never infer the unobserved direction from an old zero.
 function gridView(status,now=Date.now()){
  const unknown={imported:null,exported:null,expiry:null};
  const w=status?.meter_w, age=status?.meter_age_s, max=status?.options?.max_age_seconds;
  const updated=stamp(status?.updated_at);
  if(status?.communication_healthy!==true||!Number.isFinite(w)||!nonnegative(age)||
     !nonnegative(max)||max===0||!Number.isFinite(updated)||updated>now+2000)return unknown;
  // Age is rounded to tenths on the server. Expire conservatively.
  let expiry=updated+(max-age-.05)*1000;
  if(expiry<=now)return unknown;
  const sensors=status.sensors||{};
  const recent=s=>s?.health==='FRESH'&&nonnegative(s.kw)&&
   Number.isFinite(stamp(s.reported_at))&&stamp(s.reported_at)<=now&&stamp(s.reported_at)+max*1000>now;
  const pi=recent(sensors.pi),po=recent(sensors.po);
  if(status.measurement_coverage==='TWO_RECENT'){
   if(sensors.pi||sensors.po){
    if(!pi||!po||(sensors.pi.kw>0&&sensors.po.kw>0)||
       Math.abs(w-(sensors.pi.kw-sensors.po.kw)*1000)>.500001)return unknown;
    expiry=Math.min(expiry,stamp(sensors.pi.reported_at)+max*1000,stamp(sensors.po.reported_at)+max*1000);
   }
   return {imported:Math.max(0,w),exported:Math.max(0,-w),expiry};
  }
  if(status.measurement_coverage!=='ONE_RECENT')return unknown;
  if(pi===po)return unknown;
  const observed=pi?sensors.pi:sensors.po, other=pi?sensors.po:sensors.pi;
  if(other?.health!=='STALE'||other.kw!==0||!Number.isFinite(stamp(other.reported_at))||
     stamp(other.reported_at)>now||Math.abs(w-(pi?1:-1)*observed.kw*1000)>.500001)return unknown;
  expiry=Math.min(expiry,stamp(observed.reported_at)+max*1000);
  return {imported:pi?Math.abs(w):null,exported:po?Math.abs(w):null,expiry};
 }
 function renderGrid(doc,status,now){
  const m=gridView(status,now);
  for(const [id,v] of [['import',m.imported],['export',m.exported]]){
   const el=doc.getElementById('pv-accueil-'+id);
   if(el)el.textContent=v===null?'Indisponible':(v/1000).toLocaleString('fr-CH',
     {minimumFractionDigits:2,maximumFractionDigits:3})+' kW';
  }
  return m.expiry;
 }
 function render(doc,data,now,status){
  const m=view(data,now,status);
  const label=doc.getElementById('pv-accueil-local-label');
  if(label)label.textContent=m.estimated?'Autoconsommation estimée':'Autoconsommation';
  for(const [id,value] of Object.entries({
   'pv':watts(m.pv),'today':m.today===null?'Indisponible':fmt(m.today,2)+' kWh',
   'local':watts(m.local),'share':m.note,
   'unallocated':watts(m.local),'allocation':m.allocation,
  })){const el=doc.getElementById('pv-accueil-'+id);if(el)el.textContent=value;}
  if(doc.getElementById('live-clock')&&doc.createElement){
   const power=doc.getElementById('pv-accueil-pv');
   if(m.pv!==null){
    const unit=doc.createElement('small');unit.textContent=' kW';
    power.replaceChildren((m.pv/1000).toLocaleString('fr-CH',{minimumFractionDigits:2,maximumFractionDigits:3}),unit);
   }
   for(const [key,v] of [['local',m.local]]){
    if(v!==null)doc.getElementById('pv-accueil-'+key).textContent=(v/1000).toLocaleString('fr-CH',{minimumFractionDigits:2,maximumFractionDigits:3})+' kW';
   }
  }
  const reason=doc.getElementById('pv-accueil-diagnostic');
  if(reason){
   const messages={
    'Autoconsommation : non disponible — topologie non confirmée':'Topologie non confirmée',
    'Autoconsommation : non disponible — production AC non valide':'Production AC non valide ou absente',
    'Autoconsommation : non disponible — deux canaux réseau récents requis':'Deux canaux réseau récents requis',
    'Autoconsommation : non disponible — mesures non synchronisées (15 s)':'Mesures séparées de plus de 15 s',
    'Autoconsommation : non disponible — export supérieur à la production AC':'Export supérieur à la production AC'
   };
   const flow=data?.self_consumption?.power, power=data?.pv_actual?.power;
   const age=t=>{const n=stamp(t);return Number.isFinite(n)&&n<=now+2000?Math.max(0,Math.round((now-n)/1000))+' s':'inconnu';};
   const diff=flow?.sync_delta_seconds;
   const gridAt=m.estimated?status?.sensors?.[m.exported>0?'po':'pi']?.reported_at:flow?.grid_at;
   reason.textContent=(m.estimated?'Estimation : voie opposée à zéro mémorisé':messages[data?.self_consumption?.reason] ||
     (m.local!==null?'Mesures synchronisées':'Données indisponibles ou non confirmées'))+
     ' · âge PV '+age(power?.at)+' · âge réseau '+age(gridAt)+
     (Number.isFinite(diff)&&diff>=0&&diff<=86400?' · écart '+diff.toLocaleString('fr-CH',{maximumFractionDigits:1})+' s':'');
  }
  const row=doc.getElementById('pv-accueil-remainder');if(row)row.hidden=!(m.local>0);
  const track=doc.getElementById('pv-accueil-track');if(track)track.style.setProperty('--pv-share',(m.ratio??0)+'%');
  if(track)track.dataset.split=String(m.ratio!==null);
  return m.expiry;
 }
 const api={view,render,gridView,renderGrid};
 if(typeof module!=='undefined')module.exports=api;
 if(root){
  root.SurplusHomeSummary=api;
  const el=id=>root.document?.getElementById(id);
  const day=el('pv-view-day'), live=el('pv-view-live');
  const dayPanel=el('pv-view-day-content'), livePanel=el('pv-view-live-content');
  const cumul=el('pv-view-cumul'),cumulPanel=el('pv-view-cumul-content');
  if(day&&live&&dayPanel&&livePanel){
   const show=mode=>{
    dayPanel.hidden=mode!=='day';livePanel.hidden=mode!=='live';
    day.setAttribute('aria-pressed',String(mode==='day'));
    live.setAttribute('aria-pressed',String(mode==='live'));
    if(cumul&&cumulPanel){
     cumulPanel.hidden=mode!=='cumul';cumul.setAttribute('aria-pressed',String(mode==='cumul'));
     for(const id of ['energy-boiler','explore'])if(el(id))el(id).hidden=mode==='cumul';
     if(mode==='cumul')root.SurplusCumul?.refresh();
    }
   };
   const sky=el('daily-sky');
   let start=null;
   sky?.addEventListener('pointerdown',event=>{
    start=event.isPrimary ? {x:event.clientX,y:event.clientY,id:event.pointerId} : null;
   });
   sky?.addEventListener('pointercancel',()=>{start=null;});
   sky?.addEventListener('pointerup',event=>{
    if(start?.id!==event.pointerId)return;
    const dx=event.clientX-start.x,dy=event.clientY-start.y;
    start=null;
    if(Math.abs(dx)>Math.max(50,2*Math.abs(dy)))el(dx>0?'energy-prev':'energy-next').click();
   });
   const remember=mode=>{show(mode);try{sessionStorage.setItem('spv130-home',mode==='day'?'day':'live');}catch(_){}};
   try{if(sessionStorage.getItem('spv130-home')==='day')show('day');}catch(_){}
   day.addEventListener('click',()=>remember('day'));
   live.addEventListener('click',()=>remember('live'));
   cumul?.addEventListener('click',()=>remember('cumul'));
  }
 }
})(typeof window==='undefined'?null:window);
