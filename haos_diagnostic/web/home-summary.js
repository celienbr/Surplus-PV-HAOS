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

 function view(data,now=Date.now()){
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
  const local=consistent?flow.value:null, exported=consistent?flow.export_w:null;
  const ratio=consistent&&pv>0?100*local/pv:null;
  const expiry=consistent?stamp(flow.valid_until):null;
  const imported=consistent && Number.isFinite(flow.grid_w) &&
   Math.abs(Math.max(0,-flow.grid_w)-exported)<.05 ? Math.max(0,flow.grid_w) : null;
  return {pv,today,local,exported,imported,ratio,expiry,
   note:pv===0?'Pas de production en cours.':ratio===null?'Répartition indisponible.':
    Math.round(ratio)+' % de la production utilisée sur place',
   allocation:local===null?'Aucune part par appareil vérifiée.':local===0?
    'Aucun flux solaire à répartir sur place.':'Aucune part solaire par appareil mesurée.'};
 }
 function render(doc,data,now){
  const m=view(data,now);
  for(const [id,value] of Object.entries({
   'pv':watts(m.pv),'today':m.today===null?'Indisponible':fmt(m.today,2)+' kWh',
   'local':watts(m.local),'export':watts(m.exported),'import':watts(m.imported),'share':m.note,
   'unallocated':watts(m.local),'allocation':m.allocation,
  })){const el=doc.getElementById('pv-accueil-'+id);if(el)el.textContent=value;}
  if(doc.getElementById('live-clock')&&doc.createElement){
   const power=doc.getElementById('pv-accueil-pv');
   if(m.pv!==null){
    const unit=doc.createElement('small');unit.textContent=' kW';
    power.replaceChildren((m.pv/1000).toLocaleString('fr-CH',{minimumFractionDigits:2,maximumFractionDigits:3}),unit);
   }
   for(const [key,v] of [['import',m.imported],['export',m.exported],['local',m.local]]){
    if(v!==null)doc.getElementById('pv-accueil-'+key).textContent=(v/1000).toLocaleString('fr-CH',{minimumFractionDigits:2,maximumFractionDigits:3})+' kW';
   }
  }
  const row=doc.getElementById('pv-accueil-remainder');if(row)row.hidden=!(m.local>0);
  const track=doc.getElementById('pv-accueil-track');if(track)track.style.setProperty('--pv-share',(m.ratio??0)+'%');
  if(track)track.dataset.split=String(m.ratio!==null);
  return m.expiry;
 }
 const api={view,render};
 if(typeof module!=='undefined')module.exports=api;
 if(root){
  root.SurplusHomeSummary=api;
  const el=id=>root.document?.getElementById(id);
  const day=el('pv-view-day'), live=el('pv-view-live');
  const dayPanel=el('pv-view-day-content'), livePanel=el('pv-view-live-content');
  if(day&&live&&dayPanel&&livePanel){
   const show=direct=>{
    dayPanel.hidden=direct;livePanel.hidden=!direct;
    day.setAttribute('aria-pressed',String(!direct));
    live.setAttribute('aria-pressed',String(direct));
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
   day.addEventListener('click',()=>show(false));
   live.addEventListener('click',()=>show(true));
  }
 }
})(typeof window==='undefined'?null:window);
