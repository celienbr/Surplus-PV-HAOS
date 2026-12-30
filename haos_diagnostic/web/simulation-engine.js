// Prototype hors ligne : données intégralement synthétiques, calcul pas 15 min.
const Q=.25,N=96, YEAR=365, capacities=[0,2,4,6,8,10,12,15,20];
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const sum=a=>a.reduce((s,v)=>s+v,0);
const dateOf=d=>new Date(Date.UTC(2027,0,1+d));
function profiles(d,p){
 const season=(1-Math.cos(2*Math.PI*(d-5)/365))/2;
 const weather=clamp(.70+.23*Math.sin(d*1.79)+.20*Math.cos(d*.47),.24,1);
 const length=8+8*season, peak=7*(.38+.62*season)*weather;
 let arr=Array.from({length:N},(_,i)=>{
  let h=i/4,phase=(h-(12.2-length/2))/length;
  let pv=phase>0&&phase<1?peak*Math.sin(Math.PI*phase)**1.55*(.90+.10*Math.sin(i*2.5+d)):0;
  let load=.24+.13*(1-season)+.62*Math.exp(-Math.pow((h-7.5)/1.6,2))+1.05*Math.exp(-Math.pow((h-19)/2.1,2))+.29*Math.exp(-Math.pow((h-12.5)/1.35,2))+.08*(1+Math.sin(i*1.63+d));
  let spot=p.sellLow+(p.sellHigh-p.sellLow)*clamp(.30+.67*Math.exp(-Math.pow((h-19)/2.5,2))+.45*Math.exp(-Math.pow((h-7)/2,2))-.37*Math.exp(-Math.pow((h-13)/3.2,2))*weather,0,1);
  let buy=p.buy*(p.dynamicBuy?(h>=13&&h<16?.7: h>=18&&h<22?1.18:1):1);
  return {h,pv:pv*Q,load:load*Q,spot,buy};
 });
 // Reference: consume instantaneous surplus before deadline, then meet nominal daily energy target.
 const deadline=70; let remaining=p.boiler;
 for(let i=0;i<N;i++){let r=arr[i],cap=6*Q;r.ref=0;if(i>=deadline||remaining<=0)continue;let minNow=Math.max(0,remaining-(deadline-i-1)*cap);r.ref=Math.min(remaining,cap,Math.max(minNow,r.pv-r.load));remaining-=r.ref;}
 // Alternative virtual scheduling uses marginal purchase or forgone sale prices of same-day illustrative forecast.
 const segments=[];
 arr.forEach((r,i)=>{r.opt=0;if(i>=deadline)return;let free=clamp(r.pv-r.load,0,6*Q);if(free>0)segments.push({i,q:free,price:r.spot});if(free<6*Q)segments.push({i,q:6*Q-free,price:r.buy});});
 // PV surplus segment must be consumed before grid segment; chosen only if sale rate <= buy, normally true.
 // For exceptional prices above retail, preserve order using a single conservative cost ranking at that slot.
 segments.sort((a,b)=>a.price-b.price||a.i-b.i);remaining=p.boiler;
 for(let s of segments){let q=Math.min(remaining,s.q);arr[s.i].opt+=q;remaining-=q;if(remaining<1e-10)break;}
 return arr;
}
function run(days,p,cap,kind,keep=-1){
 let soc=0,eta=Math.sqrt(p.eff/100),limit=p.power*Q,tot={pv:0,house:0,boiler:0,imp:0,exp:0,charge:0,discharge:0,loss:0,cost:0,exportRevenue:0,importCost:0,batSale:0,direct:0,used:0,spill:0,initial:0,final:0,cycles:0,errors:0},detail=[];
 for(let d=0;d<days.length;d++){
  let rows=days[d],fixed=kind==='fixed',opt=kind==='opt'||kind==='trade',sell=kind==='trade';
  for(let i=0;i<N;i++){
   let r=rows[i],boiler=opt?r.opt:r.ref,load=r.load+boiler,net=r.pv-load,prev=soc;
   let charge=0,dis=0,sale=0,imp=0,exp=0,direct=Math.min(r.pv,load),localDis=0;
   if(net>=0){charge=Math.min(net,limit,Math.max(0,(cap-soc)/eta));soc+=charge*eta;exp=net-charge;}
   else{dis=Math.min(-net,limit,soc*eta);soc-=dis/eta;localDis=dis;imp=-net-dis;}
   // Optional solar-only export during evening price peak; hold remaining day's forecast deficit in reserve.
   if(sell&&r.h>=17&&r.spot>=p.sellLow+.85*(p.sellHigh-p.sellLow)&&r.spot>0&&charge<1e-12&&imp<1e-12){
    let reserve=sum(rows.slice(i+1).map(x=>Math.max(0,x.load+x.opt-x.pv)))/eta;
    sale=Math.min(Math.max(0,limit-dis),Math.max(0,(soc-reserve)*eta));soc-=sale/eta;exp+=sale;dis+=sale;
   }
   const buy=fixed?p.buy:r.buy,price=fixed?p.fixedSell:r.spot,loss=charge*(1-eta)+dis*(1/eta-1);
   tot.pv+=r.pv;tot.house+=r.load;tot.boiler+=boiler;tot.imp+=imp;tot.exp+=exp;tot.charge+=charge;tot.discharge+=dis;tot.loss+=loss;tot.direct+=direct;tot.used+=direct+localDis;tot.batSale+=sale;tot.importCost+=imp*buy;tot.exportRevenue+=exp*price;
   if(Math.abs(r.pv+imp+dis-load-charge-exp)>1e-8||Math.abs(soc-prev-charge*eta+dis/eta)>1e-8||soc>cap+1e-8||soc< -1e-8||(imp>1e-8&&exp>1e-8)||(charge>1e-8&&dis>1e-8))tot.errors++;
   if(d===keep)detail.push({h:r.h,pv:r.pv/Q,load:load/Q,boiler:boiler/Q,buy,price,soc,imp:imp/Q,exp:exp/Q,charge:charge/Q,dis:dis/Q,cost:imp*buy-exp*price});
  }
 }
 tot.cost=tot.importCost-tot.exportRevenue;tot.final=soc;tot.cycles=cap?tot.discharge/(eta*cap):0;tot.detail=detail;return tot;
}
function calculate(p){
 let days=Array.from({length:YEAR},(_,d)=>profiles(d,p)),base=run(days,p,0,'fixed'),dynamic=run(days,p,0,'dynamic'),noBat=run(days,p,0,p.strategy==='trade'?'opt':p.strategy),cur=run(days,p,p.cap,p.strategy,p.day);
 let grid=capacities.map(cap=>{let r=run(days,p,cap,p.strategy),investment=cap?cap*p.capex+p.fixedCapex:0,benefit=noBat.cost-r.cost;return{cap,r,investment,benefit,net:benefit-investment/p.life}});
 let best=grid.reduce((a,b)=>b.net>a.net?b:a);return{base,dynamic,noBat,cur,grid,best};
}
if(typeof module!=='undefined')module.exports={profiles,run,calculate,capacities};

