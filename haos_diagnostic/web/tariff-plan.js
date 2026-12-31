(function(root){'use strict';
const STEP=900000, EPS=1e-9;
function num(x,min,max,name){if(typeof x!=='number'||!Number.isFinite(x)||x<min||x>max)throw Error(name+' indisponible ou invalide');return x;}
function validate(slots,p){
 if(!Array.isArray(slots)||slots.length<1||slots.length>192)throw Error('Horizon indisponible');
 num(p.capacity,0,20,'Capacité');num(p.chargeKw,0,50,'Puissance de charge');num(p.dischargeKw,0,50,'Puissance de décharge');num(p.efficiency,0.01,1,'Rendement');num(p.initialSoc,0,p.capacity,'Charge initiale solaire');if(p.initialSoc>0&&p.initialSocOrigin!=='solar')throw Error('Origine solaire de la charge initiale non confirmée');
 num(p.thermalCapacity,0.1,100,'Capacité thermique');num(p.thermalInitial,0,p.thermalCapacity,'Réserve thermique initiale');num(p.thermalTarget,0,p.thermalCapacity,'Limite thermique');if(p.thermalInitial>p.thermalTarget)throw Error('Réserve initiale au-dessus de la limite');num(p.boilerKw,0,50,'Puissance boiler');
 let prev=null;for(const s of slots){const t=Date.parse(s.start);if(typeof s.start!=='string'||!/([zZ]|[+-]\d{2}:\d{2})$/.test(s.start)||!Number.isFinite(t)||t%STEP||prev!==null&&t-prev!==STEP)throw Error('Lacune ou horodatage invalide');prev=t;for(const [k,max] of [['pv',20],['house',20],['draw',50]])num(s[k],0,max,k);for(const k of ['buy','sell'])num(s[k],-10,10,k);num(s.required,0,p.thermalCapacity,'Confort');}
}
function simulate(slots,p,mode='plan'){
 validate(slots,p);if(!['plan','surplus'].includes(mode))throw Error('Stratégie invalide');const eta=Math.sqrt(p.efficiency),result=[];let soc=p.initialSoc,heat=p.thermalInitial,total=0,unmet=0,loss=0;
 for(let i=0;i<slots.length;i++){
  const x=slots[i],beforeHeat=heat,shortfall=Math.max(0,x.required-heat),drawn=Math.min(heat,x.draw);heat-=drawn;let missing=x.draw-drawn+shortfall;unmet+=missing;
  let minNeed=0;for(let j=i;j<slots.length;j++){let d=0;for(let k=i+1;k<=j;k++)d+=slots[k].draw;let need=slots[j].required+d-heat-Math.max(0,j-i-1)*p.boilerKw/4;minNeed=Math.max(minNeed,need);}
  const mandatory=Math.max(0,Math.min(p.boilerKw/4,minNeed));const surplus=Math.max(0,x.pv-x.house),laterCheaper=slots.slice(i+1,i+5).some(r=>r.sell<x.sell-0.001&&r.pv>r.house);const cheap=mode==='surplus'||(x.sell<x.buy*.85&&!laterCheaper);
  const boiler=Math.min(p.boilerKw/4,Math.max(0,p.thermalTarget-heat),Math.max(mandatory,cheap?surplus:0));heat+=boiler;
  
  let net=x.pv-x.house-boiler;const charge=net>0&&x.sell<x.buy*p.efficiency?Math.min(net,p.chargeKw/4,(p.capacity-soc)/eta):0;const discharge=net<0?Math.min(-net,p.dischargeKw/4,soc*eta):0;soc+=charge*eta-discharge/eta;loss+=charge*(1-eta)+discharge*(1/eta-1);net+=discharge-charge;const grid=Math.max(0,-net),exported=Math.max(0,net),cost=grid*x.buy-exported*x.sell;total+=cost;
  let reason=mandatory>EPS?'Chauffe nécessaire pour une échéance de confort':boiler>EPS?'Surplus valorisé en chaleur':charge>EPS?'Surplus solaire stocké':discharge>EPS?'Batterie solaire utilisée':exported>EPS?'Surplus injecté':'Consommation fournie par le réseau et le solaire';
  result.push({start:x.start,pv:x.pv,house:x.house,draw:x.draw,boiler,charge,discharge,grid,exported,soc,heat,beforeHeat,cost,missing,reason});
 }
 return {slots:result,cost:unmet>EPS?null:total,unmet,loss,soc,heat,partial:slots.length<192,method:'heuristique, sans optimum garanti'};
}
function compare(slots,p){let baseline=simulate(slots,{...p,capacity:0,initialSoc:0},'surplus');let rows=[0,5,10,15,20].map(capacity=>{let r=simulate(slots,{...p,capacity,initialSoc:0});return {capacity,...r};});const zero=rows[0].cost;for(const r of rows){r.gainZero=zero===null||r.cost===null?null:zero-r.cost;r.gainSurplus=baseline.cost===null||r.cost===null?null:baseline.cost-r.cost;}return {baseline,rows};}
const api={simulate,compare};if(typeof module!=='undefined')module.exports=api;root.TariffPlan=api;
})(typeof globalThis==='undefined'?this:globalThis);
