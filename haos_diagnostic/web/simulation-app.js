const $=id=>document.getElementById(id);
const cf=v=>v.toLocaleString('fr-CH',{style:'currency',currency:'CHF',maximumFractionDigits:0,minimumFractionDigits:0});
const fmt=(v,n=0)=>v.toLocaleString('fr-CH',{maximumFractionDigits:n,minimumFractionDigits:n});
const kwh=v=>fmt(v,0)+' kWh';
const fields=['strategy','cap','power','buy','fixedSell','sellLow','sellHigh','eff','boiler','dynamicBuy','capex','fixedCapex','life','day'];
const initial=Object.fromEntries(fields.map(id=>[id,$(id).type==='checkbox'?$(id).checked:$(id).value]));
let last;
function getParams(){
 const o={};for(let id of fields){const e=$(id);if(e.type==='checkbox')o[id]=e.checked;else if(id==='strategy')o[id]=e.value;else {let v=Number(e.value);if(!e.value||!Number.isFinite(v)||!e.validity.valid)throw Error('Vérifie le paramètre « '+(e.parentElement.textContent||id).trim()+' ».');o[id]=v;}}
 for(let id of ['buy','fixedSell','sellLow','sellHigh'])o[id]/=100;
 if(o.sellHigh<o.sellLow)throw Error('Le prix haut doit être supérieur ou égal au prix bas.');return o;
}
function txt(id,s){$(id).textContent=s;}
function chart(id,rows,series,minimum,maximum,unit){
 const w=640,h=220,L=49,R=13,T=17,B=31,iw=w-L-R,ih=h-T-B;
 const vals=rows.flatMap(r=>series.map(s=>r[s.key]* (s.scale||1)));
 let lo=Math.min(minimum,...vals),hi=Math.max(maximum,...vals);if(hi-lo<1e-6)hi=lo+1;const y=v=>T+(hi-v)/(hi-lo)*ih,x=i=>L+i/95*iw;
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="'+id+' durant 24 heures">';
 for(let j=0;j<=4;j++){let v=lo+(hi-lo)*j/4;svg+='<line class="grid" x1="'+L+'" x2="'+(w-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="'+(L-7)+'" y="'+(y(v)+4)+'" text-anchor="end">'+fmt(v,Math.abs(hi-lo)<10?1:0)+'</text>';}
 if(lo<0&&hi>0)svg+='<line x1="'+L+'" x2="'+(w-R)+'" y1="'+y(0)+'" y2="'+y(0)+'" stroke="#8d9ba9" stroke-dasharray="5 5"/>';
 [0,24,48,72,95].forEach((i,j)=>svg+='<text text-anchor="'+(j===0?'start':j===4?'end':'middle')+'" x="'+x(i)+'" y="'+(h-9)+'">'+['00h','06h','12h','18h','24h'][j]+'</text>');
 for(let s of series){let points=rows.map((r,i)=>x(i).toFixed(1)+','+y(r[s.key]*(s.scale||1)).toFixed(1)).join(' ');svg+='<polyline points="'+points+'" fill="none" stroke="'+s.color+'" stroke-width="2.8" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>';}
 $(id).innerHTML=svg+'</svg>';
}
function render(p,r){
 const t=r.cur;txt('saving',cf(r.base.cost-t.cost));txt('bestcap',r.best.cap+' kWh');txt('base',cf(r.base.cost));txt('dynamic',cf(r.dynamic.cost));txt('selected',cf(t.cost));txt('self',fmt(100*t.used/t.pv,1)+' %');txt('pv',kwh(t.pv));txt('local',kwh(t.used));txt('imp',kwh(t.imp));txt('exp',kwh(t.exp));$('usedbar').style.width=(100*t.used/t.pv)+'%';$('lossbar').style.width=(100*(t.loss+t.final)/t.pv)+'%';$('expbar').style.width=(100*t.exp/t.pv)+'%';txt('baltext','Production → usages, injection, pertes et stock final. ' + kwh(t.loss)+' de pertes ; '+fmt(t.final,2)+' kWh restants.');
 chart('prices',t.detail,[{key:'buy',color:'#ffd36b',scale:100},{key:'price',color:'#73baff',scale:100}],0,10);
 chart('powers',t.detail,[{key:'pv',color:'#ffd36b'},{key:'load',color:'#f1f5fc'},{key:'boiler',color:'#5ce2a7'},{key:'imp',color:'#ff9185'},{key:'exp',color:'#73baff'}],0,1);
 chart('soc',t.detail,[{key:'soc',color:'#5ce2a7'}],0,Math.max(1,p.cap));
 txt('daystats','PV '+fmt(sum(t.detail.map(x=>x.pv*Q)),1)+' kWh · import '+fmt(sum(t.detail.map(x=>x.imp*Q)),1)+' kWh · export '+fmt(sum(t.detail.map(x=>x.exp*Q)),1)+' kWh · coût net '+sum(t.detail.map(x=>x.cost)).toFixed(2)+' CHF');
 let max=Math.max(1,...r.grid.map(x=>Math.abs(x.net)));$('sizing').innerHTML=r.grid.map(x=>'<div class="size-row '+(x.cap===r.best.cap?'best':'')+'" role="button" tabindex="0" data-cap="'+x.cap+'" aria-label="Simuler '+x.cap+' kWh"><span>'+x.cap+' kWh</span><div class="track"><i class="'+(x.net<0?'neg':'')+'" style="width:'+100*Math.abs(x.net)/max+'%"></i></div><strong>'+cf(x.net)+'</strong></div>').join('');
 for(let el of $('sizing').children){const select=()=>{$('cap').value=el.dataset.cap;refresh()};el.onclick=select;el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}};}
 let invest=p.cap?p.cap*p.capex+p.fixedCapex:0,benefit=r.noBat.cost-t.cost;txt('invest',cf(invest));txt('payback',invest&&benefit>0?fmt(invest/benefit,1)+' ans':invest?'Non amorti':'—');txt('cycles',fmt(t.cycles));txt('batsale',kwh(t.batSale));txt('diag','35 040 intervalles. Objectif boiler : '+fmt(t.boiler,1)+' kWh/an sur '+fmt(p.boiler*365,1)+' demandés. Écart bilan énergie : '+fmt(Math.abs(t.pv+t.imp-t.house-t.boiler-t.exp-t.loss-t.final),6)+' kWh. Violations du bilan ou des limites : '+t.errors+'.');
}
function refresh(){txt('capval',$('cap').value+' kWh');txt('powval',$('power').value+' kW');try{let p=getParams();txt('error','');last={p,r:calculate(p)};render(p,last.r);}catch(e){txt('error',e.message);}}
let timer;for(let id of fields){$(id).addEventListener('input',()=>{txt('capval',$('cap').value+' kWh');txt('powval',$('power').value+' kW');clearTimeout(timer);timer=setTimeout(refresh,180);});}
$('rerun').onclick=refresh;$('reset').onclick=()=>{for(let id of fields){const e=$(id);if(e.type==='checkbox')e.checked=initial[id];else e.value=initial[id]}refresh()};
$('download').onclick=()=>{if(!last)return;const {p,r}=last;const prefix=['# DONNEES FICTIVES, prototype sans tarifs reels','# '+JSON.stringify(p),'capacite_kWh;cout_energie_CHF;investissement_CHF;gain_batterie_CHF_an;gain_net_annualise_CHF_an;import_kWh;export_kWh;cycles_equivalents'];let csv=prefix.concat(r.grid.map(x=>[x.cap,x.r.cost,x.investment,x.benefit,x.net,x.r.imp,x.r.exp,x.r.cycles].map(v=>v.toFixed(4)).join(';'))).join('\n');let url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));let a=document.createElement('a');a.href=url;a.download='surplus-pv-simulation.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
refresh();
