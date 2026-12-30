const assert=require('node:assert/strict');
const {profiles,run,calculate}=require('../haos_diagnostic/web/simulation-engine.js');
const p={cap:6,power:3,buy:.29,fixedSell:.08,sellLow:-.02,sellHigh:.24,eff:90,boiler:12,dynamicBuy:false,capex:450,fixedCapex:800,life:12,day:195,strategy:'dynamic'};
function check(p){const r=calculate(p);for(let x of [r.base,r.dynamic,r.noBat,r.cur,...r.grid.map(v=>v.r)]){assert.equal(x.errors,0);assert.ok(Math.abs(x.pv+x.imp-x.house-x.boiler-x.exp-x.loss-x.final)<1e-6);assert.ok(Math.abs(x.boiler-365*p.boiler)<1e-6);assert.ok(x.charge>=-1e-8&&x.exp>=-1e-8);assert.equal(x.cost,x.importCost-x.exportRevenue);}return r}
let r=check(p);console.log({base:r.base.cost,dynamic:r.dynamic.cost,current:r.cur.cost,best:r.best.cap,pv:r.cur.pv,charge:r.cur.charge,discharge:r.cur.discharge,export:r.cur.exp,loss:r.cur.loss,batSale:r.cur.batSale});
const z=check({...p,cap:0});assert.equal(z.cur.cost,z.noBat.cost);assert.equal(z.cur.charge,0);
check({...p,cap:20,power:6,eff:100});check({...p,eff:50,boiler:0});check({...p,strategy:'dynamic',dynamicBuy:true});check({...p,sellLow:-.3,sellHigh:.9,boiler:30});
const same=check({...p,strategy:'dynamic',sellLow:p.fixedSell,sellHigh:p.fixedSell,cap:0});assert.equal(same.base.cost,same.cur.cost);
console.log('7 scénarios : OK — équilibre énergétique, SOC, puissance, absence de double flux, besoin boiler, coût.');
