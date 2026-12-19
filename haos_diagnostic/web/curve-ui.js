'use strict';
/* Pure display of confirmed calibration; switching changes only next startup. */
(function(){
 let latest=null,busy=false;
 const el=id=>document.getElementById(id);
 function smooth(points){
  const x=points.map(p=>p[1]),y=points.map(p=>p[0]),n=x.length;
  const h=x.slice(1).map((v,i)=>v-x[i]),d=h.map((v,i)=>(y[i+1]-y[i])/v);
  function edge(a,b,u,v){const m=((2*a+b)*u-a*v)/(a+b);return m*u<=0?0:u*v<0&&Math.abs(m)>3*Math.abs(u)?3*u:m}
  const m=n===2?[d[0],d[0]]:[edge(h[0],h[1],d[0],d[1])];
  if(n>2){for(let i=1;i<n-1;i++){const a=2*h[i]+h[i-1],b=h[i]+2*h[i-1];m.push(d[i-1]*d[i]<=0?0:(a+b)/(a/d[i-1]+b/d[i]));}m.push(edge(h[n-2],h[n-3],d[n-2],d[n-3]));}
  return v=>{let i=0;while(i<n-2&&v>x[i+1])i++;const q=(v-x[i])/h[i];return (2*q**3-3*q**2+1)*y[i]+(q**3-2*q**2+q)*h[i]*m[i]+(-2*q**3+3*q**2)*y[i+1]+(q**3-q**2)*h[i]*m[i+1]};
 }
 function pointsOf(p){
  try{const a=JSON.parse(p.options?.power_curve_points||'');if(p.options?.power_curve_confirmed!==true||!Array.isArray(a)||a.length<2||a.length>100)return null;
   if(!a.every((z,i)=>Array.isArray(z)&&z.length===2&&z.every(Number.isFinite)&&z[0]>=0&&z[0]<=6500&&z[1]>=4&&z[1]<=20&&(!i||(z[0]>a[i-1][0]&&z[1]>a[i-1][1]))))return null;return a;
  }catch(_){return null}
 }
 function render(p){
  latest=p;const points=pointsOf(p),active=p.curve_smooth_active,next=p.curve_smooth_next;
  if(!el('curve-method-active'))return;
  el('curve-method-active').textContent=active===true?'Lissage monotone':active===false?'Segments droits':'Indisponible';
  el('curve-method-next').textContent=next===true?'Lissage monotone':next===false?'Segments droits':'Indisponible';
  el('curve-smooth-toggle').checked=next===true;
  el('curve-smooth-toggle').disabled=busy||!points||!p.weather_toggle_token;
  const svg=el('curve-method-chart');
  if(!points){svg.replaceChildren();el('curve-chart-status').textContent='Courbe confirmée indisponible.';return;}
  const x0=points[0][1],x1=points.at(-1)[1],y1=points.at(-1)[0];
  const X=x=>40+(x-x0)/(x1-x0)*275,Y=y=>195-y/y1*170;
  const interp=smooth(points),seg=points.map(([w,i])=>`${X(i).toFixed(2)},${Y(w).toFixed(2)}`).join(' ');
  const curve=Array.from({length:201},(_,k)=>{const i=x0+(x1-x0)*k/200;return `${X(i).toFixed(2)},${Y(interp(i)).toFixed(2)}`}).join(' ');
  const dots=points.map(([w,i])=>`<circle cx="${X(i).toFixed(2)}" cy="${Y(w).toFixed(2)}" r="3" fill="currentColor"/>`).join('');
  let mark='';
  if(points[0][0]<=2000&&y1>=2000){let lo=x0,hi=x1;for(let k=0;k<48;k++){const mid=(lo+hi)/2;if(interp(mid)<2000)lo=mid;else hi=mid}const mx=X((lo+hi)/2),my=Y(2000);mark=`<circle cx="${mx.toFixed(2)}" cy="${my.toFixed(2)}" r="4" fill="#24bfc0"/><text x="${(mx+8).toFixed(2)}" y="${(my-8).toFixed(2)}" fill="currentColor" font-size="11">2 kW</text>`;}
  svg.innerHTML=`<path d="M40 25V195H315" fill="none" stroke="currentColor" opacity=".5"/><polyline points="${seg}" fill="none" stroke="#ec9d3a" stroke-width="2.5" stroke-dasharray="5 4"/><polyline points="${curve}" fill="none" stroke="#24bfc0" stroke-width="3"/>${dots}${mark}<text x="5" y="24" fill="currentColor" font-size="11">kW</text><text x="312" y="218" fill="currentColor" font-size="11" text-anchor="end">mA</text><text x="40" y="211" fill="currentColor" font-size="10">${x0}</text><text x="315" y="211" text-anchor="end" fill="currentColor" font-size="10">${x1}</text><text x="35" y="198" text-anchor="end" fill="currentColor" font-size="10">0</text><text x="35" y="30" text-anchor="end" fill="currentColor" font-size="10">${(y1/1000).toFixed(2)}</text>`;
  el('curve-chart-status').textContent='Points de la courbe confirmée · les deux méthodes restent visibles.';
 }
 async function change(){
  if(busy||!latest?.weather_toggle_token)return;busy=true;const button=el('curve-smooth-toggle');button.disabled=true;
  try{const r=await fetch('./api/preferences',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:latest.weather_toggle_token,command:{power_curve_smooth_next:button.checked}})});
   if(!r.ok)throw new Error('enregistrement refusé');latest.curve_smooth_next=button.checked;el('curve-feedback').textContent='Enregistré pour le prochain démarrage surveillé à l’arrêt.';
  }catch(_){el('curve-feedback').textContent='Non enregistré.';button.checked=latest.curve_smooth_next===true;}finally{busy=false;render(latest)}
 }
 document.addEventListener('DOMContentLoaded',()=>el('curve-smooth-toggle')?.addEventListener('change',change));
 window.SurplusCurveUI={render};
})();
