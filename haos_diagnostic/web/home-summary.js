"use strict";
/* Read-only presentation of existing dashboard fields. No writes or commands. */
(function(root){
 const number=n=>typeof n==='number'&&Number.isFinite(n);
 const degrees=n=>n.toLocaleString('fr-CH',{maximumFractionDigits:1})+' °C';
 const power=n=>n>=1000?(n/1000).toLocaleString('fr-CH',{maximumFractionDigits:2})+' kW':Math.round(n).toLocaleString('fr-CH')+' W';

 function view(status, temperature, manual, now=Date.now()){
  if(!status)return {
   gridTitle:'Réseau gPlugK',gridValue:'Indisponible',gridNote:'Connexion au tableau de bord non confirmée.',
   mode:'Non confirmé',boilerValue:'—',boilerLabel:'Puissance demandée inconnue',boilerNote:'',
   temperature:'—',comfort:'—',comfortNote:'Confort non vérifiable.',
  };
  const options=status.options||{}, output=status.output_control||{};
  const since=(now-Date.parse(status.updated_at||''))/1000;
  const clockOK=Number.isFinite(since)&&since>=-2;
  const ageLimit=number(options.max_age_seconds)&&options.max_age_seconds>0?options.max_age_seconds:60;
  const age=status.meter_age_s;
  const trueAge=number(age)?age+Math.max(0,since):NaN;
  const gridOK=clockOK&&status.status==='OK'&&status.communication_healthy===true&&number(status.meter_w)&&
   number(age)&&age>=0&&trueAge<=ageLimit;
  const gridTitle=!gridOK?'Réseau gPlugK':status.meter_w<0?'Injection réseau':status.meter_w>0?'Import réseau':'Échange réseau';
  const gridValue=gridOK?power(Math.abs(status.meter_w)):'Indisponible';
  const gridNote=gridOK?'Mesure gPlugK · '+Math.round(trueAge)+' s':'Pas de puissance réseau exploitable.';
  const nominal=manual?.nominalWatts;
  const known=clockOK&&since<=Math.max(ageLimit,60)&&!output.error&&!output.startup_pending&&!output.dac_recovery?.pending;
  let mode='Non confirmé',boilerValue='—',boilerLabel='Puissance demandée inconnue',boilerNote='';
  if(known&&output.mode==='AUTO_REEL'){
   mode='Auto';
   if(output.enabled===true&&number(output.auto_requested_power_w)&&output.auto_requested_power_w>=0){
    boilerValue=power(output.auto_requested_power_w);
    boilerLabel='Puissance demandée';
    boilerNote=options.grid_backup_enabled===false?'Surplus uniquement · chauffe réelle non confirmée.':'Chauffe réelle non confirmée.';
   } else if(output.enabled===false)boilerNote='Sortie non autorisée.';
  }else if(known&&output.mode==='MANUEL_REEL'){
   mode='Manuel';
   if(number(nominal)&&nominal>=0){
    boilerValue=power(nominal);boilerLabel='Consigne nominale estimée';boilerNote='Pas une mesure de la chauffe.';
   }
  }else if(known&&output.mode==='AUTO'){
   mode='Arrêt';boilerValue=power(0);boilerLabel='Puissance demandée';boilerNote='Mode arrêt confirmé, pas une mesure de la chauffe.';
  }else if(output.startup_pending)boilerNote='Reprise en attente.';
  const target=number(options.weather_min_c)?options.weather_min_c:null;
  const delta=number(temperature)&&number(target)?target-temperature:null;
  return {gridTitle,gridValue,gridNote,mode,boilerValue,boilerLabel,boilerNote,
   temperature:number(temperature)?degrees(temperature):'—',
   comfort:number(target)?degrees(target):'—',
   comfortNote:delta===null?'Confort non vérifiable.':delta<=0?'Température de confort atteinte.':
    delta<.05?'À moins de 0,1 °C de la cible.':'Encore '+degrees(delta)+' avant la cible.',
  };
 }
 function render(doc,status,temperature,manual,now){
  const model=view(status,temperature,manual,now);
  for(const [key,value] of Object.entries(model)){
   const el=doc.getElementById('home-summary-'+key);
   if(el){el.textContent=value;el.hidden=value==='';}
  }
  const grid=doc.getElementById('home-summary-grid');
  if(grid)grid.dataset.available=String(model.gridValue!=='Indisponible');
 }
 const api={view,render};
 if(typeof module!=='undefined')module.exports=api;
 if(root)root.SurplusHomeSummary=api;
})(typeof window==='undefined'?null:window);
