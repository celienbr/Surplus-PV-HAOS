"use strict";
/* One timeline. Timestamps are instants; the display timezone is always Swiss.
   Null is a gap, never zero. This module cannot change regulator state. */
(function(){
 const HOUR=3600000, good=n=>typeof n==='number'&&Number.isFinite(n);
 const stamp=p=>Date.parse(p.at);
 // Avoid spreading large histories into Math.min/max: browsers limit the
 // number of function arguments, and a dense series must not break refresh.
 function extent(values,fallback,axis){
  let lo=Infinity,hi=-Infinity;
  for(const value of values)if(good(value)){lo=Math.min(lo,value);hi=Math.max(hi,value);}
  if(lo===Infinity)return fallback;
  if(axis==='power'){lo=Math.min(0,lo);hi=Math.max(1,hi);lo=Math.floor(lo);hi=Math.ceil(hi);}
  else{lo=Math.floor((lo-2)/5)*5;hi=Math.ceil((hi+2)/5)*5;}
  return hi===lo?[lo,lo+1]:[lo,hi];
 }
 // The timestamps are sorted once per render. Binary search keeps touch and
 // keyboard selection responsive even for very dense histories.
 function nearestIndex(times, at){
  if(!times.length)return -1;
  let lo=0,hi=times.length;
  while(lo<hi){const mid=lo+Math.floor((hi-lo)/2);if(times[mid]<at)lo=mid+1;else hi=mid;}
  if(lo===0)return 0;
  if(lo===times.length)return lo-1;
  return at-times[lo-1]<=times[lo]-at?lo-1:lo;
 }
 // Use each instrument's own timestamp. Never jump an explicit gap or
 // use a distant observation to populate a shared cursor.
 function nearby(points,at,tolerance){
  // Chart input is already sorted. Binary-search without allocating an axis per series.
  let lo=0,hi=points.length;
  while(lo<hi){const mid=(lo+hi)>>>1;if(points[mid].at<at)lo=mid+1;else hi=mid;}
  const i=!points.length?-1:lo===0?0:lo===points.length?lo-1:at-points[lo-1].at<=points[lo].at-at?lo-1:lo;
  if(i<0)return null;
  const p=points[i];if(!good(p.value)||Math.abs(p.at-at)>tolerance)return null;
  if(p.at!==at){
   const other=points[i+(p.at>at?-1:1)];
   if((p.at>at&&p.gap)||(p.at<at&&other?.gap)||(other&&!good(other.value)))return null;
  }
  return p;
 }
 // Smooth only the rendered path, not cursor readings, exports or axis extents.
 // Give each nearby neighbour at most one eighth of the weight. Do not
 // borrow across missing values, recorded gaps or an import/export reversal.
 function displayPoints(s){
  const maxStep=s.id==='grid'?120000:s.id==='pv_actual'?900000:0;
  if(!maxStep)return s.points;
  const weight=(left,right)=>{
   if(!left||!right||right.gap||!good(left.value)||!good(right.value))return 0;
   const dt=right.at-left.at;
   if(dt<=0||dt>maxStep||Math.sign(left.value)!==Math.sign(right.value))return 0;
   return (1-dt/(2*maxStep))/8;
  };
  return s.points.map((p,i,points)=>{
   if(!good(p.value))return p;
   const before=points[i-1],after=points[i+1],a=weight(before,p),b=weight(p,after);
   const value=p.value+(a?a*(before.value-p.value):0)+(b?b*(after.value-p.value):0);
   return {...p,value};
  });
 }
 function breaksPath(previous,point,s){
  return !previous||point.gap||(s.source==='forecast'&&point.at-previous.at>1.6*HOUR);
 }
 const axisNames={pv_actual:['Production PV','Solarman'],grid:['Réseau gPlugK'],requested:['Puissance','demandée'],virtual:['Chauffe virtuelle','historique'],pv:['Production PV','prévision'],boiler_temp:['Température','du boiler'],temperature:['Température','extérieure'],pac:['Consommation','PAC'],surplus:['Surplus','disponible']};
 const definitions=[
  {id:'pv_actual',key:'pv_actual_w',label:'Production PV Solarman',kind:'mesure AC',unit:'kW',factor:.001,axis:'power',color:'solarActual',dash:[],source:'pv_history'},
  {id:'grid',key:'grid_w',label:'Réseau gPlugK',kind:'mesure réelle',unit:'kW',factor:.001,axis:'power',color:'network',dash:[],source:'history'},
  {id:'virtual',key:'simulated_boiler_w',label:'Chauffe virtuelle historique',kind:'archive antérieure',unit:'kW',factor:.001,axis:'power',color:'heater',dash:[2,3],source:'history'},
  {id:'requested',key:'requested_boiler_w',label:'Puissance demandée',kind:'commande enregistrée, non mesurée',unit:'kW',factor:.001,axis:'power',color:'heater',dash:[],source:'history'},
  {id:'pv',key:'pv_w',label:'Production PV',kind:'prévision',unit:'kW',factor:.001,axis:'power',color:'solar',dash:[8,4],source:'forecast'},
  {id:'boiler_temp',key:'boiler_temperature_c',label:'Température du boiler',kind:'sonde HA',unit:'°C',factor:1,axis:'target',color:'temperature',dash:[],source:'boiler_history'},
  {id:'temperature',key:'temperature_c',label:'Température extérieure',kind:'prévision',unit:'°C',factor:1,axis:'temp',color:'temperature',dash:[7,4],source:'forecast'},
  {id:'pac',key:'pac_w',label:'Consommation PAC',kind:'estimation',unit:'kW',factor:.001,axis:'power',color:'pac',dash:[3,4],source:'forecast'},
  {id:'surplus',key:'surplus_w',label:'Surplus disponible',kind:'estimation',unit:'kW',factor:.001,axis:'power',color:'surplus',dash:[3,4],source:'forecast'}
 ];
 function series(history,profile,now=Date.now(),pvHistory=[],boilerHistory=[]){
  return definitions.map(d=>({...d,points:(d.source==='history'?history:d.source==='pv_history'?pvHistory:d.source==='boiler_history'?boilerHistory:profile?.points||[])
   .filter(p=>Number.isFinite(stamp(p))&&(d.source==='forecast'||stamp(p)<=now))
   .map(p=>({at:stamp(p),value:good(p[d.key])?p[d.key]*d.factor:null,gap:p.gap_before===true}))
   .sort((a,b)=>a.at-b.at)}));
 }
 function swissDayEnd(value){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(value))throw Error('Date invalide');
  const [y,m,d]=value.split('-').map(Number),base=new Date(Date.UTC(y,m-1,d));
  if(base.toISOString().slice(0,10)!==value)throw Error('Date invalide');
  const utc=Date.UTC(y,m-1,d+1),fmt=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Zurich',timeZoneName:'shortOffset'});
  let instant=utc;
  for(let i=0;i<3;i++){const zone=fmt.formatToParts(new Date(instant)).find(x=>x.type==='timeZoneName').value;
   const match=zone.match(/GMT([+-])(\d+)(?::(\d+))?/);const offset=match?(match[1]==='+'?1:-1)*(Number(match[2])*60+Number(match[3]||0))*60000:0;instant=utc-offset;}
  return instant;
 }
 function energySeries(data){
  const day=data.period==='day',unit=day?'kW':'kWh';
  const specs=day?[
   ['grid','grid_w','Réseau (+ import / − export)','network'],
   ['pv_actual','pv_actual_w','Production PV réelle','solar'],
   ['self_consumed','self_consumed_w','Autoconsommation PV','surplus']
  ]:[
   ['import','import_kwh','Import réseau','network'],
   ['export','export_kwh','Export réseau (négatif)','heater'],
   ['pv_actual','pv_actual_kwh','Production PV réelle','solar'],
   ['self_consumed','self_consumed_kwh','Autoconsommation PV','surplus']
  ];
  return specs.map(([id,key,label,color])=>{
   const rows=day?(id==='pv_actual'?data.pv_history?.power_points||data.points:
     id==='self_consumed'?data.pv_history?.self_consumed_points||data.points:data.points):data.buckets;
   const source=id==='pv_actual'?(day?'Sofar via HA · puissance AC mesurée':'Sofar via HA · production et méthode indiquées'):
     id==='self_consumed'?'Calcul PV AC − export · sous conditions validées':data.source+(day?' · puissance mesurée':' · énergie estimée');
   return {id,label,color,unit,source,
    points:rows.map(p=>({at:stamp(p),value:good(p[key])?p[key]*(day?.001:id==='export'?-1:1):null,
      gap:p.gap_before===true,partial:id==='pv_actual'?p.pv_partial===true:id==='self_consumed'?p.self_partial===true:p.partial===true,
      entity:p.entity_id||null,method:id==='pv_actual'?p.pv_method||null:null})).filter(p=>Number.isFinite(p.at))};
  });
 }
 const formatTime=t=>new Intl.DateTimeFormat('fr-CH',{timeZone:'Europe/Zurich',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',timeZoneName:'shortOffset'}).format(new Date(t));
 if(typeof module!=='undefined')module.exports={series,swissDayEnd,formatTime,energySeries,extent,nearestIndex,displayPoints,breaksPath};
 if(typeof document==='undefined')return;
 window.SurplusTime={swissDayEnd,formatTime};
 window.SurplusEnergySeries=energySeries;
 const $=id=>document.getElementById(id),canvas=$('chart-power'),viewport=$('viewport-power');if(!canvas)return;
 let status=null,history=[],pvHistory=[],boilerHistory=[],liveProfile={},archived=null,savedAt=null,anchor=Date.now(),isLive=true,zoom=1,selected=null,range='6h';
 // Keep the default view readable; the remaining series stay selectable.
 const visible=new Set(['pv_actual','grid','requested','boiler_temp']);let layout='bands',drawn=[],start=0,end=0,width=0,selectionTimes=[],plotHeight=320;
 let legendSignature='',renderQueued=false,pendingCenter=true;
 function schedule(){if(renderQueued)return;renderQueued=true;requestAnimationFrame(()=>{renderQueued=false;draw();});}
 function context(can,w,h){const dpr=Math.min(devicePixelRatio||1,2);can.width=Math.round(w*dpr);can.height=Math.round(h*dpr);can.style.width=w+'px';can.style.height=h+'px';const ctx=can.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);return ctx;}
 function palette(){return window.SurplusTheme.colors();}
 function availableSeries(){const all=series(history,archived||liveProfile,Date.now(),pvHistory,boilerHistory);return all;}
 function draw(){
  const now=Date.now();
  const historicHours=({'6h':6,'24h':24,'48h':48,past:48})[range];
  start=range==='future'?anchor:anchor-(historicHours||48)*HOUR;
  end=historicHours?anchor:anchor+48*HOUR;
  const all=availableSeries();
  const bands=layout==='bands',laneHeight=157;
  const hasForecast=['future','all'].includes(range);
  $('forecast-snapshot').hidden=!hasForecast;$('source-note').hidden=!hasForecast;
  document.querySelectorAll('[data-history-hours]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.historyHours===range)));
  drawn=all.filter(s=>visible.has(s.id)&&(range!=='future'||s.source==='forecast')
    &&(s.source!=='forecast'||hasForecast)).map(s=>({...s,selectionPoints:s.points,points:s.points.filter(p=>p.at>=start&&p.at<=end)}));
  plotHeight=bands?Math.max(1,drawn.length)*laneHeight+42:320;
  $('axis-power').classList.toggle('chart-axis-bands',bands);
  const fixedLegend=$('chart-fixed-legend');
  fixedLegend.hidden=bands||!drawn.length;
  if(!fixedLegend.hidden){
   const colors=palette();
   const labels=drawn.map(s=>{
    const chip=document.createElement('span');
    const line=document.createElement('i');
    line.style.borderColor=colors[s.color];line.style.borderTopStyle=s.dash.length?'dashed':'solid';
    chip.append(line,document.createTextNode(s.label+(s.source==='forecast'?' (prévision)':'')));
    return chip;
   });
   fixedLegend.replaceChildren(...labels);
  }
  $('axis-power').hidden=!bands&&!drawn.some(s=>s.axis==='power');
  $('axis-temp').hidden=bands||!drawn.some(s=>s.axis==='temp');
  $('axis-target').hidden=bands||!drawn.some(s=>s.axis==='target');
  const frameWidth=viewport.clientWidth;if(!frameWidth)return;
  const base=range==='all'?Math.max(frameWidth,960):frameWidth;
  width=Math.min(5000,Math.max(frameWidth,base*zoom));
  const ctx=context(canvas,width,plotHeight),p=palette(),top=32,bottom=48,usable=plotHeight-top-bottom;
  const ext={};for(const axis of ['power','temp','target']){ext[axis]=extent(drawn.filter(s=>s.axis===axis).flatMap(s=>s.points.map(p=>p.value).filter(good)),axis==='power'?[-1,6]:axis==='temp'?[-5,25]:[20,80],axis);}
  const laneExt=new Map(drawn.map(s=>[s.id,extent(s.points.map(point=>point.value),s.axis==='power'?[-1,6]:[-5,25],s.axis)]));
  const x=at=>12+(at-start)/(end-start)*(width-24),y=(value,axis)=>top+(ext[axis][1]-value)/(ext[axis][1]-ext[axis][0])*usable;
  const laneY=(value,s)=>{const i=drawn.findIndex(row=>row.id===s.id),scale=laneExt.get(s.id);return i*laneHeight+48+(scale[1]-value)/(scale[1]-scale[0])*(laneHeight-66);};
  ctx.fillStyle=p.background;ctx.fillRect(0,0,width,plotHeight);
  let bandAxis;
  if(bands){
   bandAxis=context($('axis-power'),96,plotHeight);bandAxis.fillStyle=p.background;bandAxis.fillRect(0,0,96,plotHeight);
   $('axis-power').setAttribute('aria-label','Échelles : '+drawn.map(s=>s.label+' ('+s.unit+')').join(', '));
  }else $('axis-power').setAttribute('aria-label','Puissance en kW, zéro signé');
  if(bands)for(let i=0;i<drawn.length;i++){
   const s=drawn[i],hi=i*laneHeight,scale=laneExt.get(s.id);
   if(i%2===1){ctx.fillStyle='rgba(111,150,162,.065)';ctx.fillRect(0,hi,width,laneHeight);}
   ctx.strokeStyle=p.grid;ctx.setLineDash([]);ctx.beginPath();ctx.moveTo(0,hi+laneHeight-2);ctx.lineTo(width,hi+laneHeight-2);ctx.stroke();
   bandAxis.fillStyle=p[s.color];bandAxis.font='bold 11px system-ui';
   axisNames[s.id].forEach((name,row)=>bandAxis.fillText(name,6,hi+15+row*13,84));
   bandAxis.fillStyle=p.ticks;bandAxis.font='10px system-ui';bandAxis.textAlign='right';bandAxis.fillText(s.unit,90,hi+36);bandAxis.textAlign='left';
   bandAxis.font='11px system-ui';
   const ticks=[scale[0],(scale[0]+scale[1])/2,scale[1]];
   if(s.id==='grid'&&scale[0]<0&&scale[1]>0)ticks[1]=0;
   for(const v of ticks){const Y=laneY(v,s);
    ctx.strokeStyle=s.id==='grid'&&v===0?p.ticks:p.grid;ctx.beginPath();ctx.moveTo(0,Y);ctx.lineTo(width,Y);ctx.stroke();
    bandAxis.fillText(v.toLocaleString('fr-CH',{maximumFractionDigits:1}),6,Y+4);
   }
   if(!s.points.some(p=>good(p.value))){
    ctx.fillStyle=p.ticks;ctx.font='12px system-ui';ctx.fillText(s.id==='boiler_temp'?'Aucun relevé de sonde archivé':'Aucune donnée sur cette période',9,hi+86);
   }
  }
  if(!bands)for(const axis of ['power','temp','target']){
   if($('axis-'+axis).hidden)continue;
   const ax=context($('axis-'+axis),44,plotHeight);ax.fillStyle=p.background;ax.fillRect(0,0,44,plotHeight);ax.fillStyle=p.ticks;ax.font='bold 10px system-ui';ax.fillText(axis==='power'?'kW':axis==='temp'?'Ext. °C':'Eau °C',3,14);
   for(let i=0;i<=4;i++){const value=ext[axis][0]+i*(ext[axis][1]-ext[axis][0])/4,Y=y(value,axis);ax.fillText(value.toLocaleString('fr-CH',{maximumFractionDigits:1}),3,Y+4);
    if(axis==='power'){ctx.strokeStyle=p.grid;ctx.lineWidth=1;ctx.setLineDash([]);ctx.beginPath();ctx.moveTo(0,Y);ctx.lineTo(width,Y);ctx.stroke();}}
   if(axis==='power'){ax.fillText('0',3,y(0,axis)+4);ctx.strokeStyle=p.ticks;ctx.lineWidth=1.6;ctx.beginPath();ctx.moveTo(0,y(0,axis));ctx.lineTo(width,y(0,axis));ctx.stroke();}
  }
  const tickHours=Math.max(1,Math.ceil((end-start)/HOUR/(width/95)));
  for(let time=Math.ceil(start/(tickHours*HOUR))*tickHours*HOUR;time<=end;time+=tickHours*HOUR){const X=x(time);ctx.strokeStyle=p.grid;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(X,bands?0:top);ctx.lineTo(X,plotHeight-bottom);ctx.stroke();ctx.fillStyle=p.ticks;ctx.font='10px system-ui';ctx.textAlign='center';const d=new Date(time);ctx.fillText(d.toLocaleString('fr-CH',{timeZone:'Europe/Zurich',day:'2-digit',month:'2-digit'}),X,plotHeight-26);ctx.fillText(d.toLocaleString('fr-CH',{timeZone:'Europe/Zurich',hour:'2-digit',minute:'2-digit',timeZoneName:'shortOffset'}),X,plotHeight-11);}
  ctx.textAlign='left';
  for(const s of drawn){ctx.strokeStyle=p[s.color];ctx.fillStyle=p[s.color];ctx.lineWidth=s.id==='grid'?2:2.4;ctx.setLineDash(s.dash);ctx.beginPath();let previous=null;
   for(const point of displayPoints(s)){if(!good(point.value)){previous=null;continue;}const X=x(point.at),Y=bands?laneY(point.value,s):y(point.value,s.axis);
    if(breaksPath(previous,point,s)){ctx.moveTo(X,Y);if(s.source!=='forecast')ctx.fillRect(X-1.3,Y-1.3,2.6,2.6);}else{ctx.lineTo(X,Y);}previous=point;}
   ctx.stroke();
   // Keep every point in the path and selection; omit overlapping markers
   // when a dense forecast would otherwise obscure the curves.
   if(s.source==='forecast'){ctx.setLineDash([]);let lastX=-Infinity;for(const point of s.points)if(good(point.value)){const X=x(point.at);if(X-lastX<8)continue;ctx.beginPath();ctx.arc(X,bands?laneY(point.value,s):y(point.value,s.axis),2,0,Math.PI*2);ctx.fill();lastX=X;}}
  }
  function marker(at,label,color){if(at<start||at>end)return;const X=x(at);ctx.setLineDash([5,4]);ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(X,top-9);ctx.lineTo(X,plotHeight-bottom);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=p.background;const labelWidth=ctx.measureText(label).width+10;const left=Math.max(0,Math.min(width-labelWidth,X+5));ctx.fillRect(left,3,labelWidth,20);ctx.fillStyle=color;ctx.font='bold 11px system-ui';ctx.fillText(label,left+3,18);}
  selectionTimes=[...new Set(drawn.flatMap(s=>s.points.filter(p=>good(p.value)).map(p=>p.at)))].sort((a,b)=>a-b);
  if(selected!==null&&(selected<start||selected>end))selected=null;
  if(!isLive&&range==='all')marker(anchor,'Date sélectionnée',p.temperature);
  if(isLive&&range==='all')marker(now,'Maintenant',p.ticks);
  if(selected!==null)marker(selected,'Sélection',p.heater);
  if(!drawn.length||(!bands&&!drawn.some(s=>s.points.some(p=>good(p.value))))){ctx.fillStyle=p.ticks;ctx.font='13px system-ui';ctx.fillText('Aucune donnée disponible dans cette vue.',20,65);}
  $('history-scale').textContent=Math.round(zoom*100)+' %';$('history-window').textContent=formatTime(start)+' → '+formatTime(end);
  const prof=archived||liveProfile;
  $('source-note').textContent=(isLive?'Prévision actuelle':'Prévision archivée')+' · PV horaire : '+(prof.solar_status||'—')+' · météo : '+(prof.meteo_status||'—')+' · PAC : '+(prof.pac_status||'—')+'. '+(prof.solar_error||'')+' '+(prof.meteo_error||'');
  renderLegend(range==='future'?all.filter(s=>s.source==='forecast'):hasForecast?all:all.filter(s=>s.source!=='forecast'));renderTooltip();renderTable();
  if(pendingCenter){viewport.scrollLeft=range==='all'?Math.max(0,x(anchor)-viewport.clientWidth/2):0;pendingCenter=false;}
 }
 function diagnosticText(text){const span=document.createElement('span');span.className='diagnostic-only';span.textContent=text;return span;}
 function renderLegend(all){const signature=all.map(s=>s.id).join();if(signature!==legendSignature){legendSignature=signature;$('chart-legend').replaceChildren();for(const s of all){const button=document.createElement('button');button.type='button';button.dataset.series=s.id;const sample=document.createElement('i');sample.style.setProperty('--series-color','var(--'+(s.color==='temperature'?'temp':s.color==='network'?'network':s.color==='solarActual'?'solar-actual':s.color)+'-chart)');sample.style.borderTopStyle=s.dash.length?'dashed':'solid';button.append(sample,document.createTextNode(s.label+(s.source==='forecast'?' (prévision)':'')+' ('+s.unit+')'),diagnosticText(' · '+s.kind));button.onclick=()=>{visible.has(s.id)?visible.delete(s.id):visible.add(s.id);button.setAttribute('aria-pressed',String(visible.has(s.id)));selected=null;schedule();};$('chart-legend').append(button);}}$('chart-legend').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(visible.has(b.dataset.series))));}
 function renderTooltip(){
  const box=$('chart-tooltip');
  if(selected===null){box.textContent='Touchez une courbe pour lire les relevés proches du curseur. Au clavier : flèches gauche / droite dans le graphique.';return;}
  const title=document.createElement('strong');title.textContent='Curseur · '+formatTime(selected);
  const list=document.createElement('ul');
  for(const s of drawn){const tolerance=s.source==='forecast'?30*60000:s.source==='history'?90000:60000;
   const pt=nearby(s.selectionPoints,selected,tolerance);
   const li=document.createElement('li');
   li.textContent=s.label+' : '+(pt?pt.value.toLocaleString('fr-CH',{maximumFractionDigits:3})+' '+s.unit:'pas de relevé proche');
   if(pt)li.append(diagnosticText((s.source==='forecast'?' · prévision à ':' · relevé ')+formatTime(pt.at)+' · '+s.kind+(s.source==='forecast'&&savedAt?' archivée, publiée '+formatTime(Date.parse(savedAt)):'')));
   list.append(li);
  }
  box.replaceChildren(title,list);
 }
 function renderTable(){const table=$('chart-table');if(!table.closest('details').open)return;const frag=document.createDocumentFragment();const rows=drawn.flatMap(s=>s.points.map(p=>({s,p}))).sort((a,b)=>a.p.at-b.p.at);for(const {s,p} of rows){const tr=document.createElement('tr');for(const [index,txt] of [formatTime(p.at),s.label+(s.source==='forecast'?' (prévision)':''),good(p.value)?p.value.toLocaleString('fr-CH',{maximumFractionDigits:3})+' '+s.unit:'Indisponible'].entries()){const td=document.createElement('td');td.textContent=txt;if(index===1)td.append(diagnosticText(' · '+s.kind));tr.append(td);}frag.append(tr);}table.tBodies[0].replaceChildren(frag);}
 $('chart-table').closest('details').addEventListener('toggle',renderTable);
 function setZoom(next,screenX=viewport.clientWidth/2){const fraction=(viewport.scrollLeft+screenX)/Math.max(1,width);zoom=Math.max(.5,Math.min(6,next));draw();viewport.scrollLeft=fraction*width-screenX;}
 $('history-in').onclick=()=>setZoom(zoom*1.4);$('history-out').onclick=()=>setZoom(zoom/1.4);$('history-reset').onclick=()=>{zoom=1;selected=null;draw();viewport.scrollLeft=isLive&&range==='all'?Math.max(0,width/2-viewport.clientWidth/2):0;};
 $('chart-range').onchange=e=>{range=e.target.value;if(['future','all'].includes(range)&&!definitions.some(s=>s.source==='forecast'&&visible.has(s.id)))visible.add('pv');selected=null;zoom=1;pendingCenter=true;draw();};
 document.querySelectorAll('[data-history-hours]').forEach(b=>b.onclick=()=>{const select=$('chart-range');select.value=b.dataset.historyHours;select.dispatchEvent(new Event('change'));});
 $('chart-layout').onchange=e=>{const next=e.target.value;if(next===layout)return;const fraction=(viewport.scrollLeft+viewport.clientWidth/2)/Math.max(1,width);layout=next;draw();viewport.scrollLeft=fraction*width-viewport.clientWidth/2;};
 let gesture=null,tap=null,drag=null;
 viewport.style.cursor='grab';
 viewport.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button===0)drag={x:e.clientX,scroll:viewport.scrollLeft,id:e.pointerId};});
 window.addEventListener('pointermove',e=>{if(!drag||e.pointerId!==drag.id)return;const delta=e.clientX-drag.x;if(Math.abs(delta)>5){tap=null;viewport.style.cursor='grabbing';viewport.scrollLeft=drag.scroll-delta;}});
 const endDrag=e=>{if(drag&&e.pointerId===drag.id){drag=null;viewport.style.cursor='grab';}};
 window.addEventListener('pointerup',endDrag);window.addEventListener('pointercancel',endDrag);
 viewport.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();setZoom(zoom*(e.deltaY<0?1.13:1/1.13),e.clientX-viewport.getBoundingClientRect().left);},{passive:false});
 const distance=t=>Math.hypot(t[0].clientX-t[1].clientX,t[0].clientY-t[1].clientY);
 viewport.addEventListener('touchstart',e=>{if(e.touches.length===2){const center=(e.touches[0].clientX+e.touches[1].clientX)/2-viewport.getBoundingClientRect().left;gesture={distance:distance(e.touches),zoom,center,fraction:(viewport.scrollLeft+center)/width};tap=null;}else{gesture=null;}},{passive:true});
 viewport.addEventListener('touchmove',e=>{if(!gesture||e.touches.length!==2)return;e.preventDefault();zoom=Math.max(.5,Math.min(6,gesture.zoom*distance(e.touches)/Math.max(10,gesture.distance)));draw();viewport.scrollLeft=gesture.fraction*width-gesture.center;},{passive:false});
 viewport.addEventListener('touchend',e=>{if(e.touches.length<2)gesture=null;},{passive:true});
 canvas.addEventListener('pointerdown',e=>{tap={x:e.clientX,y:e.clientY,scroll:viewport.scrollLeft};});
 canvas.addEventListener('pointerup',e=>{if(!tap||gesture||Math.hypot(e.clientX-tap.x,e.clientY-tap.y)>8||Math.abs(tap.scroll-viewport.scrollLeft)>8)return;tap=null;const x=e.clientX-canvas.getBoundingClientRect().left;const at=start+(x-12)/Math.max(1,width-24)*(end-start);if(selectionTimes.length){selected=Math.min(end,Math.max(start,at));schedule();}});
 viewport.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key)||!selectionTimes.length)return;e.preventDefault();const i=selected===null?-1:nearestIndex(selectionTimes,selected);selected=selectionTimes[Math.max(0,Math.min(selectionTimes.length-1,i+(e.key==='ArrowRight'?1:-1)))];schedule();const x=12+(selected-start)/(end-start)*(width-24);if(x<viewport.scrollLeft||x>viewport.scrollLeft+viewport.clientWidth)viewport.scrollLeft=x-viewport.clientWidth/2;});
 window.SurplusChart={
  setStatus(p){status=p;liveProfile=p.profile||{};schedule();},
  setPvHistory(rows){pvHistory=rows||[];schedule();},
  setHistory(rows,at,live,archive,temperatures){boilerHistory=temperatures||[];const changed=isLive!==live||(!live&&anchor!==at);if(changed){pendingCenter=true;selected=null;}history=rows||[];anchor=at;isLive=live;archived=live?null:archive?.profile||{points:[]};savedAt=live?null:archive?.saved_at||null;schedule();},
  // Narrow observability for UI tests; data are already visible in the same UI.
  inspect(){return {start,end,zoom,visible:[...visible],series:drawn,anchor,isLive,layout,range,selected};}
 };
 new ResizeObserver(schedule).observe(viewport);addEventListener('surplus-theme-change',schedule);schedule();
})();
