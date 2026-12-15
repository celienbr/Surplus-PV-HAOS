"use strict";
/* Persistent archive navigation and original CSV export. No chart or regulator writes. */
(function(){
 const $=id=>document.getElementById(id);if(!$('chart-power'))return;
 const HOUR=3600000,DAY=24*HOUR;let rangeEnd=new Date(),live=true,archiveDates=[],request=0;
 const label=(id,value)=>{if($(id))$(id).textContent=value};
 const displayDate=d=>d.toLocaleString('fr-CH',{timeZone:'Europe/Zurich',dateStyle:'short',timeStyle:'short'});
 async function get(url){const r=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(15000)});if(!r.ok)throw Error('HTTP '+r.status);return r.json();}
 async function load(){
  const ticket=++request;if(live)rangeEnd=new Date();
  const end=new Date(rangeEnd),begin=new Date(end.getTime()-48*HOUR);
  $('history-status').classList.remove('diagnostic-only');
  label('history-status','Chargement des mesures enregistrées…');
  const dates=[];
  for(let date=swissDay(begin), last=swissDay(end);;){
   dates.push(date);if(date===last||dates.length>=4)break;
   const [y,m,d]=date.split('-').map(Number);date=new Date(Date.UTC(y,m-1,d+1)).toISOString().slice(0,10);
  }
  const [historyResult,forecastResult,...pvResults]=await Promise.allSettled([
   get('./api/history?start='+encodeURIComponent(begin.toISOString())+'&end='+encodeURIComponent(end.toISOString())),
   live?Promise.resolve(null):get('./api/forecast-at?at='+encodeURIComponent(end.toISOString())),
   ...dates.map(date=>get('./api/energy?period=day&date='+encodeURIComponent(date)))]);
  if(ticket!==request)return;
  const hist=historyResult.status==='fulfilled'?historyResult.value:{points:[]};
  const forecast=forecastResult.status==='fulfilled'?forecastResult.value:null;
  window.SurplusChart.setHistory(hist.points,end.getTime(),live,forecast,hist.boiler_temperature_points,hist.grid_diagnostics);
  const pvRows=pvResults.flatMap(result=>result.status==='fulfilled' ?
   (result.value.pv_history?.power_points||[]).map((point,index)=>({...point,gap_before:index===0||point.gap_before===true})) : []);
  window.SurplusChart.setPvHistory(pvRows);
  $('history-status').classList.toggle('diagnostic-only',historyResult.status==='fulfilled');
  label('history-status',historyResult.status==='fulfilled'?'Mesures originales conservées ; graphique réduit avec extrema et lacunes.':'Historique indisponible · '+String(historyResult.reason));
  label('history-count',(hist.points?.length||0)+' points historiques affichés · + achat / − injection');
  label('forecast-snapshot',live?'Prévision actuelle':forecast?.saved_at?'Prévision archivée':forecastResult.status==='rejected'?'Archive de prévision indisponible.':'Aucune prévision archivée à cette date.');
  if(live||forecast?.saved_at){
   const detail=document.createElement('span');detail.className='diagnostic-only';
   detail.textContent=live?' · données estimées, pas de mesure réseau future.':' publiée le '+displayDate(new Date(forecast.saved_at))+' · valeurs prévues à cette époque, pas des mesures.';
   $('forecast-snapshot').append(detail);
  }
  $('history-next').disabled=live;$('history-window-next').disabled=live;
 }
 function navigate(ms){rangeEnd=new Date(Math.min(Date.now(),rangeEnd.getTime()+ms));live=rangeEnd.getTime()>=Date.now()-1000;load();}
 $('history-prev').onclick=()=>navigate(-DAY);$('history-next').onclick=()=>navigate(DAY);
 const windowHours=()=>({'6h':6,'24h':24,'48h':48})[$('chart-range').value]||24;
 $('history-window-prev').onclick=()=>navigate(-windowHours()*HOUR);
 $('history-window-next').onclick=()=>navigate(windowHours()*HOUR);
 function now(){live=true;rangeEnd=new Date();$('history-day').value='';load();}
 const openLiveRange=value=>{const select=$('chart-range');select.value=value;select.dispatchEvent(new Event('change'));now();};
 $('history-now').onclick=()=>openLiveRange('24h');$('forecast-view-live').onclick=()=>openLiveRange('future');
 // Swiss calendar day end, not browser local time or noon UTC; DST tested.
 $('history-day').addEventListener('change',e=>{if(!e.target.value)return;rangeEnd=new Date(Math.min(Date.now(),window.SurplusTime.swissDayEnd(e.target.value)));live=rangeEnd.getTime()>=Date.now()-1000;load();});
 // Follow the selected Swiss day, using the same DST-aware end as the date picker.
 $('explore')?.addEventListener('click',()=>{
  const day=$('energy-day');
  if($('pv-view-day-content').hidden || !day.value || day.value===day.max){
   openLiveRange('24h');
  }else{
   const range=$('chart-range');
   range.value='24h';
   range.dispatchEvent(new Event('change'));
   $('history-day').value=day.value;
   $('history-day').dispatchEvent(new Event('change'));
  }
 });
 async function archives(){
  try{
   const r=await fetch("./api/archives",{cache:"no-store"});
   if(!r.ok)throw Error("HTTP "+r.status);
   const data=await r.json();
   archiveDates=(data.days||[]).map(d=>d.date);
   const select=$("archive-day");
   for(const day of archiveDates){
    const opt=document.createElement("option");opt.value=day;opt.textContent=day;
    select.appendChild(opt);
   }
   label("archive-status",archiveDates.length?
     archiveDates.length+" jour(s) archivés dans /data · conservation longue durée.":
     "Aucune archive pour le moment : l'archivage commence après 48 h.");
  }catch(error){label("archive-status",String(error));}
 }
 $("archive-open").addEventListener("click",()=>{
  const date=$("archive-day").value;if(!date)return;
  $("history-day").value=date;
  $("history-day").dispatchEvent(new Event("change"));
 });
 $("archive-download").addEventListener("click",()=>{
  const day=$("archive-day").value;if(!day)return;
  downloadCsv(day,day,"network");
 });
 $("history-logs").addEventListener("click",async()=>{
  const info=$("logs-view");
  if(!info.hidden){info.hidden=true;return;}
  try{
   const r=await fetch("./api/logs?limit=300",{cache:"no-store"});
   if(!r.ok)throw Error("HTTP "+r.status);
   const payload=await r.json();
   info.textContent=(payload.logs||[]).map(l=>
    l.at+" | "+l.level+" | "+l.event+" | "+l.message).join("\n")||
    "Aucun événement enregistré.";
   info.hidden=false;
  }catch(e){info.textContent=String(e);info.hidden=false;}
 });
 // Export exact raw measurements, not the min/max-decimated chart points.
 function swissDay(date){
  const parts=new Intl.DateTimeFormat("en-GB",{
   year:"numeric",month:"2-digit",day:"2-digit",
   timeZone:"Europe/Zurich"}).formatToParts(date);
  const val=type=>parts.find(x=>x.type===type)?.value||"";
  return val("year")+"-"+val("month")+"-"+val("day");
 }
 const downloadCsv=(start,end,forceDataset=null)=>{
  const fmt=$("csv-format").value;
  const dataset=forceDataset||$("csv-dataset").value;
  if(!["excel","standard"].includes(fmt)||
     !["network","forecasts","logs"].includes(dataset))return;
  const url="./api/history.csv?start="+encodeURIComponent(start)+
    "&end="+encodeURIComponent(end)+"&format="+encodeURIComponent(fmt)+
    "&type="+encodeURIComponent(dataset);
  label("csv-export-info","Téléchargement en cours — fichier CSV "+fmt+
    " contenant les "+(dataset==="network"?"mesures réseau":
      dataset==="forecasts"?"prévisions archivées":"logs techniques")+
    " sans réduction de points.");
  // Browser handles attachment; request remains restricted to HA ingress.
  location.href=url;
 };
 $("csv-from").value=swissDay(new Date(Date.now()-DAY));
 $("csv-to").value=swissDay(new Date());
 // Choosing a preset changes the interval. Only Export downloads the selection.
 let duration=null;
 function selectInterval(hours){
  duration=hours;
  for(const [id,value] of [['csv-48h',48],['csv-7d',168]])
   $(id).setAttribute('aria-pressed',String(value===duration));
  if(hours){
   $('csv-from').value=swissDay(new Date(Date.now()-hours*HOUR));
   $('csv-to').value=swissDay(new Date());
  }
  label('csv-export-info',hours?(hours===48?'48 heures':'7 jours')+' glissants jusqu’à maintenant.':
   'Dates suisses incluses. Maximum 31 jours par export.');
 }
 $('csv-48h').onclick=()=>selectInterval(48);
 $('csv-7d').onclick=()=>selectInterval(168);
 for(const id of ['csv-from','csv-to'])$(id).addEventListener('input',()=>selectInterval(null));
 $("csv-custom").addEventListener("click",()=>{
  if(duration){
   const now=new Date();
   downloadCsv(new Date(now.getTime()-duration*HOUR).toISOString(),now.toISOString());
   return;
  }
  const from=$("csv-from").value,to=$("csv-to").value;
  const fromDate=new Date(from+"T00:00:00Z"),toDate=new Date(to+"T00:00:00Z");
  if(!/^\d{4}-\d{2}-\d{2}$/.test(from)||!/^\d{4}-\d{2}-\d{2}$/.test(to)||
     !Number.isFinite(fromDate.getTime())||!Number.isFinite(toDate.getTime())||
     (toDate-fromDate)/DAY<0||(toDate-fromDate)/DAY>30){
    label("csv-export-info","Choisis une période valide de 1 à 31 jours calendaires inclus.");
    return;
  }
  downloadCsv(from,to);
 });
 load();archives();setInterval(()=>{if(live)load();},30000);
})();
