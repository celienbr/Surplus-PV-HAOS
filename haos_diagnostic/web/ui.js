"use strict";
// Water in a vessel and rising steam, shared by the compact and legacy boiler icons.
const boilerWater='<path d="M3 10v8a3 3 0 0 0 3 3h12a3 3 0 0 0 3-3v-8M4 13q2-2 4 0t4 0t4 0t4 0M4 17q2-2 4 0t4 0t4 0t4 0"/><path class="steam" d="M8 3c-2 2 2 3 0 5M12 2c-2 2 2 3 0 5M16 3c-2 2 2 3 0 5"/>';
const sunGlyph='<circle class="sun-disc" cx="12" cy="12" r="5"/><path class="sun-stroke" d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/>';
(function(){
 const icons={
 house:'<circle cx="53" cy="12" r="8" fill="#ffc83d" stroke="var(--sun-outline)"/><path d="M53 1v3m0 16v3M42 12h-3m25 0h-3M45 4l-2-2m18 19-2-2" stroke="var(--sun-outline)"/><path d="M7 34 29 12l24 22M12 31v25h36V31"/><path d="M25 56V41h10v15"/><path d="m24 18 17 0 11 17H35z" fill="#1179c6" stroke="#cfeeff"/><path d="m30 18 11 17m-5-17 11 17M28 24h17m-13 6h17" stroke="#e2f6ff"/><path d="M2 57h60" stroke="#3d8e51"/><path d="M8 55C-2 44 9 37 12 50m41 5c-6-17 12-17 8-3" fill="#5caa60" stroke="#367c46"/>',
 grid:'<path d="M32 5 16 58m16-53 16 53M32 5v10M23 14h18L50 26H14zM21 35h22M18 47h28M14 58h36M24 26l18 21m-2-21L22 47m1-12 23 23m-5-23L18 58"/>',
 solar:'<circle cx="19" cy="18" r="9" fill="#ffd34f" stroke="var(--sun-outline)"/><path d="M19 3v3m0 24v3M4 18h3m25 0h3M8 7l3 3m16 16 3 3M8 29l3-3M28 8l-3 3" stroke="var(--sun-outline)"/><path d="m32 29 24 0-6 22H26z" fill="#2687cd" stroke="#def1ff"/><path d="m40 29-6 22m14-22-6 22m-12-15h24m-26 8h24" stroke="#d9f4ff"/><path d="M39 51v9m-10 0h20"/>',
 weather:'<path d="M12 42c-14-2-9-20 3-18 1-19 27-21 30-3 16-1 18 21 3 21z" fill="#66baf0" stroke="#2073a9"/><path d="M42 27v21a8 8 0 1 0 10 0V27a5 5 0 0 0-10 0z" fill="var(--panel-bg)"/><path d="M47 32v22" stroke="#d43856" stroke-width="4"/><circle cx="47" cy="54" r="3" fill="#d43856" stroke="#d43856"/>',
 settings:'<path d="M8 16h48M8 32h48M8 48h48"/><circle cx="23" cy="16" r="6" fill="var(--panel-bg)"/><circle cx="43" cy="32" r="6" fill="var(--panel-bg)"/><circle cx="19" cy="48" r="6" fill="var(--panel-bg)"/>',
 pac:'<rect x="5" y="10" width="54" height="43" rx="5"/><circle cx="27" cy="31" r="15"/><circle cx="27" cy="31" r="3" fill="var(--pac-chart)"/><path d="M27 28c-17-14-17 9-5 7m8-4c16-15-8-18-6-7m3 10c-1 20 19 7 8-2" stroke="var(--pac-chart)"/><path d="M48 21h5m-5 8h5m-5 8h5M12 54v5m40-5v5"/>',
 boiler:'<g class="boiler-water" transform="scale(2.6666667)" stroke-width="1.7">'+boilerWater+'</g>',
 shield:'<path d="M32 5C23 13 16 14 8 14v17c0 14 14 24 24 29 10-5 24-15 24-29V14c-8 0-15-1-24-9z" fill="var(--panel-soft)" stroke="var(--target-chart)" stroke-width="3"/><path d="m22 32 7 7 15-17" stroke="var(--target-chart)" stroke-width="4"/>',
 leaf:'<path d="M13 55C-1 25 35 5 56 5c-1 28-17 51-43 50z" fill="#398b51" stroke="#398b51"/><path d="M9 60 46 16M22 43l-2-15m12 3 15-2" stroke="#effff0"/>'};
 document.querySelectorAll('[data-icon]').forEach(el=>{const shape=icons[el.dataset.icon];if(shape)el.innerHTML='<svg class="icon" viewBox="0 0 64 64" aria-hidden="true">'+shape+'</svg>';});
 document.querySelectorAll('.bottom a').forEach(a=>{if(a.pathname===location.pathname&&(!a.hash||a.hash===location.hash))a.setAttribute('aria-current','page');});
})();

// Compact rows share the same symbols in both themes.
(()=>{
 const paths={
  calendar:'M5 5h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1ZM8 3v4m8-4v4M4 10h16M8 14h3m2 0h3',
  tune:'M2 6h11m4 0h5M2 12h4m4 0h12M2 18h12m4 0h4M15 4v4M8 10v4m8 2v4',
  shower:'M12 2v3M5 12a7 7 0 0 1 14 0ZM8 15v1m4-1v1m4-1v1m-8 3v1m4-1v1m4-1v1',
  moon:'M16 2a10 10 0 1 0 0 20a12 12 0 0 1 0-20Z',
  washer:'M5 2h14v20H5ZM7 5h1m3 0h1M17 14a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM8 15l6-5',
  check:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7 12l3 3 7-7',
  graph:'M2 16l6-8 5 4 6-9m-2 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0Zm0 2 4 4',
  heart:'M3 9V4h18v5M3 16v4h18v-4M1 12h6l3-5 4 10 3-5h6',
  logs:'M5 3h14v18H5Zm4 5h6m-6 4h6m-6 4h4',
  folder:'M2 5h8l2 2h10v13H2Zm0 5h20',
  layers:'M2 9l10-6 10 6-10 6ZM2 14l10 6 10-6'
 };
 for(const el of document.querySelectorAll('[data-glyph]')){
  el.setAttribute('aria-hidden','true');
  const key=el.dataset.glyph;
  const shape=key==='boiler'?boilerWater:key==='sun'?sunGlyph:'<path d="'+paths[key]+'"/>';
  el.innerHTML='<svg class="glyph'+(key==='boiler'?' boiler-water':'')+'" viewBox="0 0 24 24" aria-hidden="true">'+shape+'</svg>';
 }
 // The original input owns validation, precision, permissions and submission.
 window.SurplusStepper=(input,label,unit)=>{
  const root=document.createElement('div');
  root.className='stepper';
  const line=document.createElement('div'),range=document.createElement('input');
  range.type='range';range.setAttribute('aria-label',label);
  line.className='adjust';
  const step=(direction)=>{
   const b=document.createElement('button');
   b.type='button';b.textContent=direction<0?'⊖':'⊕';
   b.setAttribute('aria-label',(direction<0?'Diminuer ':'Augmenter ')+label);
   b.onclick=()=>{input.stepUp(direction);input.dispatchEvent(new Event('input',{bubbles:true}));};
   return b;
  };
  const less=step(-1),more=step(1);
  line.append(less,range,more);
  const top=document.createElement('div');
  top.className='metric';top.append(label);
  const current=document.createElement('b');
  top.append(current);
  input.setAttribute('aria-label',label);
  const holder=input.closest('label');
  if(holder)holder.replaceWith(root);else input.replaceWith(root);
  current.append(input,' '+unit);root.append(top,line);
  range.oninput=()=>{input.value=range.value;input.dispatchEvent(new Event('input',{bubbles:true}));};
  const sync=()=>{
   for(const key of ['min','max','step','value'])range[key]=input[key];
   range.disabled=input.disabled||!input.value;
   less.disabled=range.disabled||Number(input.value)<=Number(input.min);
   more.disabled=range.disabled||Number(input.value)>=Number(input.max);
  };
  input.addEventListener('input',sync);sync();
  return sync;
 };
})();
