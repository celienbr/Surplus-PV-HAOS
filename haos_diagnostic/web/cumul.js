(function(root){
'use strict';
const numeric=v=>typeof v==='string'&&/^\d+(\.\d+)?([eE][+-]?\d+)?$/.test(v)&&Number.isFinite(Number(v))&&Number(v)>=0?Number(v):null;
const fmt=(v,n=1)=>v===null?'—':v.toLocaleString('fr-CH',{minimumFractionDigits:n,maximumFractionDigits:n});
const kwh=v=>fmt(numeric(v))+(numeric(v)===null?'':' kWh');
const money=v=>fmt(numeric(v),2)+(numeric(v)===null?'':' CHF');
function cost(p){
 if(!p)return '—';
 if(p.estimated_chf!==null)return money(p.estimated_chf);
 if(numeric(p.kwh)>0&&numeric(p.unpriced_kwh)<numeric(p.kwh))return money(p.priced_chf)+' (partiel)';
 return '—';
}
if(typeof module!=='undefined')module.exports={kwh,money,cost,numeric};
if(!root)return;
const doc=root.document,el=id=>doc.getElementById(id),set=(id,v)=>{if(el(id))el(id).textContent=v;};
let loading=false,dirty=false,pvEdit=0;
function render(data){
 const p=data?.periods;
 set('cumul-total',kwh(p?.all?.kwh));set('cumul-savings',cost(p?.all));
 for(const period of ['today','month']){
  set('cumul-'+period,kwh(p?.[period]?.kwh));set('cumul-'+period+'-chf',cost(p?.[period]));
 }
 let start='—';
 if(data?.started_at){const dt=new Date(data.started_at);if(Number.isFinite(dt.getTime()))start=dt.toLocaleDateString('fr-CH',{timeZone:'Europe/Zurich'});}
 set('cumul-start',start);
 const messages={initializing:'Initialisation…',unavailable:'Source momentanément indisponible',stale:'Dernières données conservées · actualisation interrompue',catching_up:'Rattrapage des relevés…',partial:'Relevés incomplets'};
 const status=messages[data?.status]||'';
 set('cumul-status',[status,data?.coverage_incomplete?'Historique partiel':'',numeric(p?.all?.unpriced_kwh)>0?'Certains kWh sans tarif':''].filter(Boolean).join(' · '));
 const rate=numeric(data?.tariff_chf_per_kwh);
 set('cumul-rate',rate===null?'Non renseigné':rate.toLocaleString('fr-CH',{maximumFractionDigits:6})+' CHF/kWh');
 const input=el('cumul-tariff'), save=el('cumul-save');
 if(input&&save){
  input.disabled=save.disabled=!data?.started_at;
  if(!dirty&&doc.activeElement!==input)input.value=rate===null?'':String(rate);
 }
 const list=el('cumul-consumers');
 if(!list)return;
 list.replaceChildren();
 const rows=Array.isArray(data?.consumers)?data.consumers:[];
 const consumers=rows.some(x=>x.id==='boiler')?rows:(p?[{id:'boiler',kwh:'0'},...rows]:[]);
 for(const consumer of consumers){
  const row=doc.createElement('div');row.className='cumul-consumer';
  const name=doc.createElement('span');name.textContent=consumer.id==='boiler'?'Boiler':String(consumer.id);
  const amount=doc.createElement('b');amount.textContent=kwh(consumer.kwh);
  const track=doc.createElement('div');track.className='cumul-track';
  const fill=doc.createElement('span'),total=numeric(p?.all?.kwh),n=numeric(consumer.kwh);
  fill.style.width=(total>0&&n!==null?Math.max(0,Math.min(100,100*n/total)):0)+'%';track.append(fill);
  row.append(name,amount,track);list.append(row);
 }
}
async function refreshPV(){
 try{const response=await fetch('./api/pv-gains',{cache:'no-store'});if(!response.ok)throw Error();const data=await response.json();
  const periods=Array.isArray(data.quarterly_rates)?data.quarterly_rates:[];
  const diagnostics=Array.isArray(data.index_diagnostics)?data.index_diagnostics:[];const info=diagnostics[diagnostics.length-1];
  const reasons={configuration_incomplete:'configuration incomplète',period_not_started:'période non commencée',history_unavailable:'historique indisponible',solar_absent:'production absente',export_absent:'index injection absent',tariff_absent:'tarif absent',no_common_bounds:'bornes communes absentes',frozen_fallback:'bilan figé estimé',import_incomplete:'index import incomplet',bounds_partial:'bornes partielles',covered:'bornes couvertes'};
  set('pv-index-status',info?'Index '+info.day+' · '+(reasons[info.reason]||'état indisponible')+' · relevés valides PV / injection / import : '+[info.solar_valid,info.export_valid,info.import_valid].map(v=>Number.isInteger(v)&&v>=0?v:'—').join(' / '):'');
  const probe=data.grid_index_probe||{},probeLabels={not_started:'non démarré',configuration_disabled:'configuration non éligible',client_missing:'client HA absent',history_missing:'historique absent',running:'actif'};
  const indexResults={accepted:'accepté',not_found:'entité introuvable',http_error:'erreur HA',read_error:'lecture impossible',invalid_response:'réponse invalide',entity_mismatch:'entité différente',state_unavailable:'état indisponible',timestamp_missing:'date absente',timestamp_invalid:'date invalide',timestamp_future:'date future',timestamp_stale:'rapport périmé',unit_missing:'unité absente',unit_conflict:'unité contradictoire',unit_invalid:'unité invalide',device_class_invalid:'classe invalide',value_invalid:'valeur invalide',diagnostic_error:'diagnostic indisponible',not_attempted:'non tenté'};
  const probeRows=[['grid_import','Import'],['grid_export','Injection']].map(([key,label])=>{const r=probe.indices?.[key];return r?label+' : '+(indexResults[r.result]||'indisponible')+' · unité '+(r.unit||'—')+' ('+(r.unit_basis||'—')+') · âge '+(typeof r.age_s==='number'?Math.round(r.age_s)+' s':'—')+' · archivage '+(r.persisted||'—'):'';}).filter(Boolean);
  set('pv-index-poll','Lecture des index : '+(probeLabels[probe.poller]||'indisponible')+(probeRows.length?' · '+probeRows.join(' · '):''));
  const applied=data.last_applied;const localTime=us=>new Date(us/1000).toLocaleString('fr-CH',{timeZone:'Europe/Zurich',dateStyle:'short',timeStyle:'short'});
  set('pv-applied-period',applied?'Dernière période valorisée : '+localTime(applied.start_us)+' – '+localTime(applied.end_us)+' · import '+(applied.import_kwh??'—')+' kWh · injection '+(applied.export_kwh??'—')+' kWh · achat '+(applied.buy_chf_kwh??'—')+' · vente '+(applied.sell_chf_kwh??'—')+' CHF/kWh ('+({'configured':'configuré','quarterly_provisional':'provisoire','quarterly_final':'définitif'}[applied.sell_basis]||'—')+') · GO '+(applied.go_eligible===true?(applied.go_chf_kwh??'—'):applied.go_eligible===false?'non éligible':'non renseigné'):'Aucune période valorisée.');
  const rateList=a=>a.join(', ')+' CHF/kWh';
  set('pv-quarterly-detail',periods.length?periods.map(p=>{const parts=[];if(p.provisional_rates?.length)parts.push('provisoire '+rateList(p.provisional_rates));if(p.provisional_unpriced)parts.push('provisoire non renseigné');if(p.final_rates?.length)parts.push('définitif '+rateList(p.final_rates));return p.year+' T'+p.quarter+' · '+parts.join(' · ');}).join(' | '):((data.scheduled_configuration||data.active_configuration||data.configuration)?.quarterly_confirmed?'Contrat trimestriel confirmé · aucun quart valorisé pour l’instant.':'Aucun tarif trimestriel enregistré.'));
  const current=data.active_configuration, pending=data.scheduled_configuration;
  const config=pending||current||data.configuration;
  const description=(label,c)=>label+' '+new Date(c.at_us/1000).toLocaleString('fr-CH',{timeZone:'Europe/Zurich'})+' · achat '+(c.buy??'—')+' · vente '+(c.sell??'—')+' · GO '+(c.go_eligible?(c.go_rate??'non renseigné'):'non éligible');
  set('pv-gain-config-status',[current?description('Actif depuis',current):'Aucun tarif actif',pending?description('Programmé dès',pending):''].filter(Boolean).join(' · '));
  if(config&&!pvEdit){for(const [id,key] of [['pv-buy','buy'],['pv-sell','sell'],['pv-go','go_rate']])if(el(id))el(id).value=config[key]??'';if(el('pv-quarterly'))el('pv-quarterly').checked=!!config.quarterly_confirmed;if(el('pv-go-eligible'))el('pv-go-eligible').checked=!!config.go_eligible;}
  if(data.status==='unavailable'){set('pv-purchases','—');set('pv-comparison','—');set('pv-net-bill','—');set('pv-finance-status','Données comparables indisponibles.');set('pv-finance-ratios','');set('pv-gain-total','—');set('pv-gain-period','Données indisponibles');set('pv-gain-breakdown','');set('pv-gain-self','—');set('pv-gain-export','—');if(el('pv-gain-self-bar'))el('pv-gain-self-bar').style.width='0%';if(el('pv-gain-export-bar'))el('pv-gain-export-bar').style.width='0%';set('pv-gain-status',data.reason||'');return;}
  const signed=v=>typeof v==='string'&&Number.isFinite(Number(v))?Number(v).toLocaleString('fr-CH',{minimumFractionDigits:2,maximumFractionDigits:2})+' CHF':'—';
  set('pv-purchases',typeof data.import_kwh!=='string'||typeof data.purchase_chf!=='string'?'—':kwh(data.import_kwh)+' · '+signed(data.purchase_chf));
  set('pv-comparison',signed(data.comparison_chf));set('pv-net-bill',signed(data.net_bill_chf));
  const pct=v=>typeof v==='string'&&Number.isFinite(Number(v))?(100*Number(v)).toLocaleString('fr-CH',{maximumFractionDigits:1})+' %':'—';
  set('pv-finance-ratios','Consommation maison '+kwh(data.house_kwh)+' · autoconsommation '+pct(data.self_ratio)+' · autonomie '+pct(data.autonomy_ratio));
  set('pv-finance-status',typeof data.comparison_chf!=='string'||typeof data.net_bill_chf!=='string'?'Import ou tarifs incomplets sur les périodes PV couvertes.':data.status==='partial'?'Calcul partiel sur périodes communes couvertes.':'Calcul sur périodes communes couvertes.');
  set('pv-gain-total',signed(data.total_chf)+(data.status==='partial'?' (partiel)':''));
  set('pv-gain-period',kwh(data.pv_kwh)+' produits · '+new Date(data.start_us/1000).toLocaleString('fr-CH',{timeZone:'Europe/Zurich',dateStyle:'short',timeStyle:'short'})+' – '+new Date(data.end_us/1000).toLocaleString('fr-CH',{timeZone:'Europe/Zurich',dateStyle:'short',timeStyle:'short'}));
  set('pv-gain-self',kwh(data.self_kwh)+' · '+signed(data.self_chf));set('pv-gain-export',kwh(data.export_kwh)+' · '+signed(String(Number(data.sale_chf)+Number(data.go_chf))));
  set('pv-gain-breakdown','Reprise '+signed(data.sale_chf)+' · GO '+signed(data.go_chf));const pv=numeric(data.pv_kwh),own=numeric(data.self_kwh),sold=numeric(data.export_kwh);if(el('pv-gain-self-bar'))el('pv-gain-self-bar').style.width=(pv>0&&own!==null?Math.min(100,100*own/pv):0)+'%';if(el('pv-gain-export-bar'))el('pv-gain-export-bar').style.width=(pv>0&&sold!==null?Math.min(100,100*sold/pv):0)+'%';
  set('pv-gain-status',(data.status==='partial'?'Couverture ou tarifs incomplets · valeur partielle':'Estimation sur les intervalles couverts')+(data.methods?.length?' · '+data.methods.join(' / '):'')+' · collecte '+(data.collector||'indisponible')+' · OFEN '+(data.ofen||'indisponible')+(data.provisional_intervals?' · vente provisoire':'')+(data.quarter_final_rates?.length?' · vente définitive':''));
 }catch(_){set('pv-gain-total','—');set('pv-gain-status','Données indisponibles');}
}
async function refresh(){
 if(loading)return;
 loading=true;
 refreshPV();
 try{const res=await fetch('./api/cumulative',{cache:'no-store'});if(!res.ok)throw Error();render(await res.json());}
 catch(_){set('cumul-status','Actualisation indisponible');}
 finally{loading=false;}
}
el('pv-gain-form')?.addEventListener('input',()=>{pvEdit++;});
el('pv-gain-form')?.addEventListener('change',()=>{pvEdit++;});
el('pv-gain-form')?.addEventListener('submit',async e=>{e.preventDefault();const submittedEdit=pvEdit;const nullable=id=>el(id).value===''?null:el(id).value;try{const status=await fetch('./api/status',{cache:'no-store'});if(!status.ok)throw Error();const token=(await status.json()).weather_toggle_token;const eligible=el('pv-go-eligible').checked;const r=await fetch('./api/pv-gains',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token,command:{buy:nullable('pv-buy'),sell:nullable('pv-sell'),go_eligible:eligible,go_rate:eligible?nullable('pv-go'):null,quarterly_confirmed:el('pv-quarterly').checked}})});if(!r.ok)throw Error();if(pvEdit===submittedEdit)pvEdit=0;set('pv-gain-config-status','Enregistré pour les prochains quarts.');await refreshPV();}catch(_){set('pv-gain-config-status','Enregistrement impossible.');}});
el('cumul-tariff')?.addEventListener('input',()=>{dirty=true;});
el('cumul-tariff-form')?.addEventListener('submit',async event=>{
 event.preventDefault();
 const input=el('cumul-tariff'),save=el('cumul-save');
 if(!input.reportValidity())return;
 save.disabled=true;set('cumul-save-status','Enregistrement…');
 try{
  const status=await fetch('./api/status',{cache:'no-store'});if(!status.ok)throw Error();
  const token=(await status.json()).weather_toggle_token;
  if(typeof token!=='string')throw Error();
  const res=await fetch('./api/cumulative',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({token,command:{delta_chf_per_kwh:input.value===''?null:input.value}})});
  if(!res.ok)throw Error();
  dirty=false;set('cumul-save-status','Enregistré pour les futurs kWh.');await refresh();
 }catch(_){set('cumul-save-status','Enregistrement impossible. Réessayez.');}
 finally{save.disabled=false;}
});
root.SurplusCumul={refresh,render};
root.addEventListener('hashchange',()=>{if(root.location.hash==='#economies-settings')refresh();});
if(root.location.hash==='#economies-settings')refresh();
root.setInterval(()=>{if(el('pv-view-cumul')?.getAttribute('aria-pressed')==='true'||root.location.hash==='#economies-settings')refresh();},30000);
})(typeof window==='undefined'?null:window);
