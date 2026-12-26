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
let loading=false,dirty=false;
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
async function refresh(){
 if(loading)return;
 loading=true;
 try{const res=await fetch('./api/cumulative',{cache:'no-store'});if(!res.ok)throw Error();render(await res.json());}
 catch(_){set('cumul-status','Actualisation indisponible');}
 finally{loading=false;}
}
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
