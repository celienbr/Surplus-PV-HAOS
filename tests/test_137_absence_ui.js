'use strict';
// Exercises the new form handler from the actual dashboard source, without HA.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const file=fs.readFileSync('haos_diagnostic/web/dashboard.js','utf8');
const begin=file.indexOf('let absenceDirty=false'),end=file.indexOf("const rampForm=$('auto-ramp-form');",begin);
assert.ok(begin>=0&&end>begin);
const nodes=new Map();
const el=id=>{if(!nodes.has(id))nodes.set(id,{value:'',checked:false,disabled:false,textContent:'',handlers:{},
 addEventListener(event,fn){this.handlers[event]=fn;}});return nodes.get(id);};
let request=null;
const context={document:{getElementById:el},console,fetch:async(url,opts)=>{request={url,body:JSON.parse(opts.body)};return {ok:true};},
 update:async()=>{},currentData:{weather_toggle_token:'test-only-token'},isnum:Number.isFinite,
 celsius:n=>n+' °C', $:el,text:(id,value)=>{el(id).textContent=value;}};
vm.runInNewContext(file.slice(begin,end)+'\nthis.drawAbsence=renderAbsence;',context);
context.drawAbsence({absence:{state:'ACTIVE',enabled:true,departure:'2027-01-05',arrival:'2027-01-12',ceiling_c:55}});
assert.match(el('absence-status').textContent,/Solaire seul/);
assert.equal(el('absence-departure').value,'2027-01-05');
el('absence-form').handlers.submit({preventDefault(){}});
setImmediate(()=>{
 assert.equal(request.url,'./api/preferences');
 assert.deepEqual(JSON.parse(JSON.stringify(request.body.command.absence)),{enabled:true,departure:'2027-01-05',arrival:'2027-01-12'});
 assert.equal(request.body.token,'test-only-token');
 el('absence-cancel').handlers.click();
 setImmediate(()=>{assert.deepEqual(JSON.parse(JSON.stringify(request.body.command.absence)),{enabled:false,departure:null,arrival:null});console.log('Vacances form payload and cancellation: OK');});
});
