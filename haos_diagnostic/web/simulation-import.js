/* Lecture explicite de quarts d'heure préparés par l'utilisateur, sans E/S réseau. */
(function(root){
'use strict';
const STEP=900000, LIMIT=366*100, MAX_BYTES=5*1024*1024;
const fields=['pv_kwh','import_kwh','export_kwh'];
const formatter=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Zurich',year:'numeric',month:'2-digit',day:'2-digit'});
function day(t){const p=Object.fromEntries(formatter.formatToParts(new Date(t)).map(x=>[x.type,x.value]));return `${p.year}-${p.month}-${p.day}`;}
function timestamp(s){
 if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d:00Z$/.test(s))throw Error('Horodatage UTC requis au format AAAA-MM-JJTHH:MM:00Z');
 const t=Date.parse(s);if(!Number.isFinite(t)||new Date(t).toISOString()!==s.replace('Z','.000Z')||t%STEP)throw Error('Horodatage invalide ou hors quart d’heure');return t;
}
function parse(text){
 if(new TextEncoder().encode(text).length>MAX_BYTES)throw Error('Fichier trop volumineux (maximum 5 Mio)');
 const lines=text.replace(/^\uFEFF/,'').replace(/\r\n/g,'\n').split('\n');while(lines.length&&lines[lines.length-1]==='')lines.pop();
 const header=lines.shift();const basic='start_utc,pv_kwh,import_kwh,export_kwh', priced=basic+',buy_chf_kwh,sell_chf_kwh';if(header!==basic&&header!==priced)throw Error('En-tête CSV non reconnu : voir le format documenté');const hasPrices=header===priced;
 if(!lines.length||lines.length>LIMIT)throw Error('Nombre de lignes hors limites');
 const rows=new Map();
 for(const [i,line] of lines.entries()){
  const v=line.split(',');if(v.length!==(hasPrices?6:4))throw Error(`Ligne ${i+2} : nombre de colonnes incorrect`);
  const t=timestamp(v[0]);if(rows.has(t))throw Error(`Ligne ${i+2} : intervalle dupliqué`);
  const values=v.slice(1).map((s,j)=>{if(s==='')return null;const pattern=j<3?/^(?:0|[1-9]\d*)(?:\.\d+)?$/:/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/;if(!pattern.test(s))throw Error(`Ligne ${i+2} : valeur invalide`);const n=Number(s);if(!Number.isFinite(n)||Math.abs(n)>10000)throw Error(`Ligne ${i+2} : valeur hors limites`);return n;});rows.set(t,values);
 }
 const times=[...rows.keys()].sort((a,b)=>a-b);if(times[times.length-1]-times[0]>366*86400000)throw Error('Période supérieure à 366 jours');
 const first=day(times[0]), last=day(times[times.length-1]);const days={};
 // Les bornes UTC élargies incluent les jours locaux entiers, y compris 23 et 25 heures.
 const lo=Math.floor(times[0]/86400000)*86400000-2*86400000,hi=Math.floor(times[times.length-1]/86400000)*86400000+3*86400000;
 for(let t=lo;t<hi;t+=STEP){const d=day(t);if(d<first||d>last)continue;let x=days[d];if(!x)x=days[d]={expected:0,rows:0,valid:[0,0,0],totals:[0,0,0]};x.expected++;const values=rows.get(t);if(!values)continue;x.rows++;values.slice(0,3).forEach((v,i)=>{if(v!==null){x.valid[i]++;x.totals[i]+=v;}});}
 return {first,last,count:times.length,days,hasPrices,records:times.map(t=>({t,values:rows.get(t)}))};
}
function display(result){const names=['PV','Import','Export'];return Object.entries(result.days).map(([d,x])=>`${d} : ${x.rows}/${x.expected} intervalles ; `+names.map((n,i)=>`${n} ${x.valid[i]}/${x.expected}, ${x.totals[i].toFixed(3)} kWh ${x.valid[i]===x.expected?'couvert':'partiel'}`).join(' · ')).join('\n');}
// Historique : autoconsommation causale simple, solaire uniquement ; aucun accès API.
function replay(data,p){
 if(!data.hasPrices)throw Error('Prix achat et vente par intervalle nécessaires');
 for(const k of ['fixedBuy','fixedSell','capacity','chargeKW','dischargeKW','efficiency'])if(!Number.isFinite(p[k]))throw Error('Paramètre invalide');
 if(p.capacity<0||p.capacity>100||p.chargeKW<0||p.chargeKW>50||p.dischargeKW<0||p.dischargeKW>50||p.efficiency<=0||p.efficiency>1)throw Error('Paramètres batterie hors limites');
 const rows=data.records.filter(r=>r.values.length===5&&r.values.every(v=>v!==null));if(!rows.length)throw Error('Aucun intervalle avec flux et prix complets');
 let fixed=0,dynamic=0;for(const {values:v} of rows){fixed+=v[1]*p.fixedBuy-v[2]*p.fixedSell;dynamic+=v[1]*v[3]-v[2]*v[4];}
 const contiguous=rows.length===data.records.length&&rows.every((r,i)=>!i||r.t-rows[i-1].t===STEP);
 const feasible=rows.every(({values:v})=>!(v[1]>0&&v[2]>0)&&v[2]<=v[0]+1e-9);
 let battery=null;
 if(contiguous&&feasible){let soc=0,charge=0,discharge=0,loss=0,cost=0;const eta=Math.sqrt(p.efficiency);
  for(const {values:v} of rows){let input=0,output=0;if(v[2]>0){input=Math.min(v[2],p.chargeKW*.25,(p.capacity-soc)/eta);soc+=input*eta;}else if(v[1]>0){output=Math.min(v[1],p.dischargeKW*.25,soc*eta);soc-=output/eta;}charge+=input;discharge+=output;loss+=input*(1-eta)+output*(1/eta-1);cost+=(v[1]-output)*v[3]-(v[2]-input)*v[4];}
  battery={soc,charge,discharge,loss,cost};
 }
 return {count:rows.length,total:data.records.length,first:rows[0].t,last:rows[rows.length-1].t,fixed,dynamic,battery,contiguous,feasible};
}
// Connaissance future parfaite : règle heuristique, ce n’est pas un optimum prouvé.
function foresight(data,p){
 const base=replay(data,p);if(!base.battery)return null;const rows=data.records, future=Array(rows.length), eta=Math.sqrt(p.efficiency);let peak=-Infinity;
 for(let i=rows.length-1;i>=0;i--){future[i]=peak;peak=Math.max(peak,rows[i].values[3]);}
 let soc=0,charge=0,discharge=0,loss=0,cost=0;
 for(let i=0;i<rows.length;i++){const v=rows[i].values;let input=0,output=0;
  if(v[2]>0&&v[4]<=future[i]*p.efficiency){input=Math.min(v[2],p.chargeKW*.25,(p.capacity-soc)/eta);soc+=input*eta;}
  else if(v[1]>0&&v[3]>=future[i]){output=Math.min(v[1],p.dischargeKW*.25,soc*eta);soc-=output/eta;}
  charge+=input;discharge+=output;loss+=input*(1-eta)+output*(1/eta-1);cost+=(v[1]-output)*v[3]-(v[2]-input)*v[4];
 }
 return {soc,charge,discharge,loss,cost};
}
function sizing(data,p,unitCost,fixedCost,life){
 if(!Number.isFinite(unitCost)||unitCost<0||!Number.isFinite(fixedCost)||fixedCost<0||!Number.isFinite(life)||life<=0)throw Error('Hypothèses de coût invalides');
 const base=replay(data,{...p,capacity:0});if(!base.battery)throw Error('Balayage impossible : données discontinues ou flux incompatibles');
 const year=data.first.slice(0,4), days=Object.entries(data.days);const expectedDays=(Date.UTC(+year+1,0,1)-Date.UTC(+year,0,1))/86400000;
 const annual=data.first===year+'-01-01'&&data.last===year+'-12-31'&&days.length===expectedDays&&days.every(([,d])=>d.rows===d.expected&&d.valid.every(x=>x===d.expected))&&base.count===base.total;
 const result=[{capacity:0,chargeKW:0,dischargeKW:0,investment:0,saving:0,net:annual?0:null}];
 for(const capacity of [2,4,6,8,10,12,15,20])for(const chargeKW of [1,2,3,5,6])for(const dischargeKW of [1,2,3,5,6]){
  const b=replay(data,{...p,capacity,chargeKW,dischargeKW}).battery, investment=fixedCost+capacity*unitCost,saving=base.dynamic-b.cost;
  result.push({capacity,chargeKW,dischargeKW,investment,saving,net:annual?saving-investment/life:null});
 }
 return {annual,reference:base.dynamic,result};
}
function thermal(text){
 if(new TextEncoder().encode(text).length>MAX_BYTES)throw Error('Fichier trop volumineux');
 let lines=text.replace(/^\uFEFF/,'').replace(/\r\n/g,'\n').split('\n');while(lines.length&&lines[lines.length-1]==='')lines.pop();
 const header=lines.shift(),basic='sample_utc,boiler_c,target_c,deadline_utc,quality';if(header!==basic&&header!==basic+',phase')throw Error('En-tête thermique non reconnu');const hasPhase=header!==basic;
 if(!lines.length||lines.length>LIMIT)throw Error('Nombre de lignes thermiques hors limites');
 const instant=s=>{if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s))throw Error('Date UTC invalide');const t=Date.parse(s);if(!Number.isFinite(t)||new Date(t).toISOString()!==s.replace('Z','.000Z'))throw Error('Date UTC invalide');return t;};
 let prev=-Infinity;return lines.map((line,i)=>{const v=line.split(',');if(v.length!==(hasPhase?6:5)||!['valid','unknown'].includes(v[4])||(hasPhase&&!['FIRST_SHOWER','VACANCES','NORMAL','UNKNOWN'].includes(v[5])))throw Error(`Ligne thermique ${i+2} invalide`);let at=instant(v[0]);if(at<=prev)throw Error('Dates thermiques non croissantes ou dupliquées');prev=at;
 const number=x=>{if(x==='')return null;if(!/^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(x)||Number(x)>100)throw Error('Température hors limites');return Number(x);};const actual=number(v[1]), target=number(v[2]), deadline=v[3]?instant(v[3]):null;
 let remaining=null;if(v[4]==='valid'&&actual!==null&&target!==null&&deadline!==null&&deadline>=at)remaining=Math.max(0,target-actual)*300*4.186/3600;
 return {at,actual,target,deadline,quality:v[4],remaining,phase:hasPhase?v[5]:"UNKNOWN"};});
}
if(typeof module!=='undefined')module.exports={parse,display,day,replay,foresight,sizing,thermal};
if(typeof document!=='undefined'){
 const input=document.getElementById('history-file'), out=document.getElementById('history-report');
 document.getElementById('thermal-file').addEventListener('change',async(e)=>{let out=document.getElementById('thermal-report'),file=e.target.files[0];out.textContent='';if(!file)return;try{if(file.size>MAX_BYTES)throw Error('Fichier trop volumineux');const rows=thermal(await file.text());out.textContent=rows.map(r=>{const date=new Date(r.at).toISOString(),phase=({FIRST_SHOWER:'Première douche',VACANCES:'Vacances',NORMAL:'Normal',UNKNOWN:'Phase inconnue'})[r.phase];return r.remaining===null?`${date} · ${phase} : température, consigne ou échéance non exploitables`:`${date} · ${phase} : ${r.actual} °C → ${r.target} °C, échéance ${new Date(r.deadline).toISOString()}, énergie idéale restante ${r.remaining.toFixed(2)} kWh`;}).join('\n')+'\nEstimation indicative non qualifiée : eau homogène 300 L, sans puisage ni pertes, validité de sonde déclarée par le fichier. Aucun scénario de chauffe ni respect de confort démontré.';}catch(err){out.textContent='Import thermique refusé : '+err.message;}});

 const usbStatus=document.getElementById('usb-status');let usbToken=null;
 async function refreshUsb(){try{const r=await fetch('./api/simulation/usb',{cache:'no-store',credentials:'same-origin'});if(!r.ok)throw Error('statut indisponible');const d=await r.json();usbToken=d.token;const u=d.usb,w=u.worker||{};document.getElementById('bkw-control-status').textContent=`Tarifs BKW : ${u.bkw_active?'activés':'désactivés'} · acquisition ${w.bkw||'en attente'} · historique ${w.bkw_history||'en attente'} · copie USB ${typeof w.bkw_history_usb==='object'?(w.bkw_history_usb.copied+' ajoutées, '+w.bkw_history_usb.existing+' déjà présentes'):w.bkw_history_usb||'inactive'} · dernière vérification ${w.updated_at||'inconnue'}.`;usbStatus.textContent=`Archivage ${u.active?'activé':'désactivé'} · support ${u.support==='identified'?'identifié':'non vérifié'}${Number.isFinite(u.free_bytes)?' · libre '+(u.free_bytes/1073741824).toFixed(2)+' Gio':''} · worker ${w.status||'indisponible'} · dernière réussite ${w.last_archive_success||'inconnue'}.`+(w.native&&w.native.status==='ok'?` Natif : ${w.native.rows} lignes${w.native.baseline_unknown?', antériorité inconnue':''}${w.native.gap_sample_possible||w.native.gap_trace_possible?', lacunes possibles':''}${w.native.source_stale?', source ancienne':''}.`:(w.native?' Télémétrie native indisponible.':'')); }catch(e){usbToken=null;usbStatus.textContent='Statut USB indisponible : '+e.message;}}
 document.getElementById('usb-refresh').addEventListener('click',refreshUsb);
 for(const [id,command] of [['bkw-enable','bkw-enable'],['bkw-disable','bkw-disable']])document.getElementById(id).addEventListener('click',async()=>{const status=document.getElementById('bkw-control-status');try{if(!usbToken)await refreshUsb();if(!usbToken)throw Error('session indisponible');const r=await fetch('./api/simulation/usb',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:usbToken,command})});if(!r.ok)throw Error('action refusée');await refreshUsb();status.textContent+=' Modification enregistrée ; mise à jour asynchrone.';}catch(e){status.textContent='Tarifs BKW : '+e.message;}});

 for(const [id,command] of [['usb-test','test'],['usb-enable','enable'],['usb-disable','disable']])document.getElementById(id).addEventListener('click',async()=>{if(!confirm(command==='test'?'Associer ou tester ce support local ?':command==='enable'?'Activer l’archivage sur ce support ?':'Désactiver l’archivage ?'))return;try{if(!usbToken)await refreshUsb();if(!usbToken)throw Error('session indisponible');const r=await fetch('./api/simulation/usb',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:usbToken,command})});if(!r.ok){let detail;try{detail=await r.json();}catch(_){detail=null;}throw Error(detail&&typeof detail.error==='string'?detail.error:'action refusée ou support indisponible');}await refreshUsb();usbStatus.textContent+=' Action '+(command==='test'?'test réussie':command==='enable'?'activation enregistrée':'désactivation enregistrée')+'.';}catch(e){usbStatus.textContent='Action USB impossible : '+e.message;}});
 let current=null;const calc=document.getElementById('history-calculate'), result=document.getElementById('history-calculation');
 input.addEventListener('change',async()=>{current=null;result.textContent='';out.textContent='';const file=input.files[0];if(!file)return;try{if(file.size>MAX_BYTES)throw Error('Fichier trop volumineux (maximum 5 Mio)');const text=await file.text();const r=parse(text);let hash='indisponible';if(globalThis.crypto?.subtle){const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));hash=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');}current=r;out.textContent=`Import local : ${r.count} intervalles, ${r.first} à ${r.last} (Europe/Zurich). SHA-256 du texte UTF-8 : ${hash}.\n${display(r)}\nLes totaux partiels ne remplacent pas les intervalles manquants.`;await joinBkw();}catch(e){out.textContent='Import refusé : '+e.message;} });
 async function joinBkw(){const out=document.getElementById('history-bkw-status');try{if(!current){out.textContent='Importer d’abord un CSV local.';return;}const selected=current;const url=`./api/simulation/history?first=${encodeURIComponent(selected.first)}&last=${encodeURIComponent(selected.last)}`;const response=await fetch(url,{method:'GET',cache:'no-store',credentials:'same-origin'});if(!response.ok)throw Error('historique indisponible, acquisition désactivée ou période supérieure à 31 jours');const data=await response.json();if(current!==selected)return;const index=new Map(Object.entries(data.slots).map(([k,v])=>[Date.parse(k),v.value]));let joined=0;const records=selected.records.map(r=>{let values=r.values.slice();while(values.length<5)values.push(null);if(values[4]===null&&index.has(r.t)&&Number.isFinite(index.get(r.t))){values[4]=index.get(r.t);joined++;}return {...r,values};});current={...selected,hasPrices:true,records};const days=data.days.map(d=>d.status==='unavailable'?`${d.day} : absent`:`${d.day} : ${d.available}/${d.expected}, publication ${d.published_at}, téléchargement ${d.retrieved_at}`).join(' · ');out.textContent=`BKW reprise locale : ${joined} prix joints ; ${days} ; ${data.invalid_records} enregistrements invalides. Prix d’achat et provenance des flux à fournir.`;}catch(e){out.textContent='Historique BKW indisponible : '+e.message;}}
 document.getElementById('history-bkw').addEventListener('click',joinBkw);
 document.getElementById('history-sizing').addEventListener('click',()=>{const out=document.getElementById('history-sizing-result');try{if(!current)throw Error('Choisir un fichier local');const get=id=>{const e=document.getElementById(id);if(e.value===''||!e.validity.valid)throw Error('Paramètre invalide');return Number(e.value);};const p={fixedBuy:get('history-buy'),fixedSell:get('history-sell'),capacity:0,chargeKW:0,dischargeKW:0,efficiency:get('history-eff')/100};const g=sizing(current,p,get('history-capex'),get('history-capex-fixed'),get('history-life'));const lines=g.result.map(x=>`${x.capacity} kWh · ${x.chargeKW}/${x.dischargeKW} kW · investissement ${x.investment.toFixed(0)} CHF · gain sur période ${x.saving.toFixed(2)} CHF`+(x.net===null?'':` · gain net annuel ${x.net.toFixed(2)} CHF`));out.textContent=(g.annual?'Année civile complète : coût annualisé = investissement / durée, sans actualisation ni entretien.':'Période incomplète : aucun coût annualisé ou optimum annuel calculé.')+'\nRéférence 0 kWh : '+g.reference.toFixed(2)+' CHF. Gain = coût dynamique sans batterie − coût avec batterie, sur la couverture seulement.\n'+lines.join('\n');}catch(e){out.textContent='Balayage indisponible : '+e.message;}});
 calc.addEventListener('click',()=>{try{if(!current)throw Error('Choisir un fichier local');const get=id=>{const e=document.getElementById(id);if(e.value===''||!e.validity.valid)throw Error('Paramètre invalide');return Number(e.value);};const r=replay(current,{fixedBuy:get('history-buy'),fixedSell:get('history-sell'),capacity:get('history-cap'),chargeKW:get('history-charge'),dischargeKW:get('history-discharge'),efficiency:get('history-eff')/100});const f=x=>x.toFixed(3);let msg=`${r.count}/${r.total} lignes complètes ; période couverte du ${new Date(r.first).toISOString()} au ${new Date(r.last+STEP).toISOString()} (fin exclusive). Coûts sur ces intervalles uniquement, sans annualisation ni frais fixes.\nFixe sans batterie : ${f(r.fixed)} CHF · dynamique sans batterie : ${f(r.dynamic)} CHF.`;if(r.battery){const b=r.battery;msg+=`\nBatterie solaire causale (autoconsommation immédiate, sans prévision) : ${f(b.cost)} CHF ; charge ${f(b.charge)}, décharge ${f(b.discharge)}, pertes ${f(b.loss)}, SOC final ${f(b.soc)} kWh. SOC initial nul, stock final non valorisé.`;}else msg+='\nBatterie indisponible : lacune, champ manquant, flux simultanés ou export supérieur au PV.';const o=foresight(current,{fixedBuy:get('history-buy'),fixedSell:get('history-sell'),capacity:get('history-cap'),chargeKW:get('history-charge'),dischargeKW:get('history-discharge'),efficiency:get('history-eff')/100});if(o)msg+=`\nRéférence clairvoyante heuristique (futur connu, optimum non démontré) : ${f(o.cost)} CHF ; SOC final ${f(o.soc)} kWh.`;result.textContent=msg+'\nMesures, tarifs et provenance fournis par l’utilisateur, non vérifiés. Pas de validation thermique.';}catch(e){result.textContent='Calcul indisponible : '+e.message;}});
}
})(typeof globalThis!=='undefined'?globalThis:this);
