"""Read-only, bounded replay of verified SPV sample archives for Simulation."""
import bisect
import csv
from datetime import date, datetime, time, timedelta, timezone
import io
import json
import math
import os
import time as clock
from zoneinfo import ZoneInfo
from . import archive, bkw, telemetry_convert, worker

MAX_ARCHIVES=100000
DEFAULT_PAGE=256
MAX_PAGE=512
MAX_SAMPLES=50000
MAX_DECODED=32*1024*1024
DEADLINE=5.0
FIELDS=['sample_at','available','grid_net_w','grid_age_s','grid_coverage','pv_ac_w','pv_at']
class ReplayError(ValueError): pass

def local_date_for_slot(stamp,zone):
    return datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(zone).date()

def read(mount=worker.USB_MOUNT, root=worker.ROOT, *, day=None, offset=0, limit=DEFAULT_PAGE, combine=False):
    if day is not None and (not isinstance(day,date) or isinstance(day,datetime)): raise ReplayError('Jour invalide')
    if type(offset) is not int or not 0<=offset<=MAX_ARCHIVES or type(limit) is not int or not 1<=limit<=MAX_PAGE: raise ReplayError('Page invalide')
    if type(combine) is not bool or (combine and (day is None or offset!=0)): raise ReplayError('Rejeu groupé invalide')
    zone=ZoneInfo('Europe/Zurich')
    day_start=datetime.combine(day,time.min,zone).timestamp() if day else None
    day_end=datetime.combine(day+timedelta(days=1),time.min,zone).timestamp() if day else None
    # Every read repeats the existing mount/identity and SHA256 checks. Never write.
    _,fd=archive._mount(mount,True);listing_started=clock.monotonic()
    try:
        entries_found=[]
        with os.scandir(fd) as entries:
            for entry in entries:
                if clock.monotonic()-listing_started>DEADLINE: raise ReplayError('Liste trop lente ; indexation nécessaire')
                if entry.name.startswith(archive.PREFIX) and entry.name.endswith('.json.gz'):
                    info=entry.stat(follow_symlinks=False)
                    entries_found.append((info.st_mtime_ns,entry.name))
                    if len(entries_found)>MAX_ARCHIVES: raise ReplayError('Trop de noms pour une lecture sûre ; indexation nécessaire')
        entries_found.sort(reverse=True)
        if combine and len(entries_found)>10240: raise ReplayError('Trop d’archives pour une lecture groupée sûre')
        selected=entries_found if combine else entries_found[offset:offset+limit]
        names=[name for _,name in selected]
        page={'offset':offset,'limit':limit,'total':len(entries_found),'next_offset':offset+len(names) if offset+len(names)<len(entries_found) else None,'partial':offset>0 or offset+len(names)<len(entries_found),'day':day.isoformat() if day else None}
    finally: os.close(fd)
    sources={'queue':{},'preview':{}};traces={'queue':{},'preview':{}};counters={'queue':{},'preview':{}};invalid=0;usb_tariffs=[];started=clock.monotonic();decoded=0
    for name in names:
        try:
            if clock.monotonic()-started>DEADLINE: raise ReplayError('Lecture trop longue ; indexation nécessaire')
            blob=archive.read_archive(mount,name,enabled=True);decoded+=len(blob)
            if decoded>MAX_DECODED or clock.monotonic()-started>DEADLINE: raise ReplayError('Lecture trop volumineuse ou trop longue')
            doc=json.loads(blob)
            if not isinstance(doc,dict): raise ValueError('document invalide')
            if doc.get('kind') in ('bkw-history','bkw'):
                item=doc.get('data') if doc.get('kind')=='bkw-history' else doc
                tariff_day=date.fromisoformat(item['day']);retrieved=datetime.fromisoformat(item['retrieved_at'])
                if retrieved.tzinfo is None or retrieved>datetime.now(timezone.utc)+timedelta(minutes=1): raise ValueError('date tarif invalide')
                usb_tariffs.append(bkw.validate_day(item['payload'],tariff_day,retrieved));continue
            if doc.get('kind')!='spv-native' or doc.get('table') not in ('sample','trace_v2'): continue
            source=doc.get('source');rows=doc.get('rows')
            if source not in sources or not isinstance(rows,list): raise ReplayError('Lot natif invalide')
            for record in rows:
                if not isinstance(record,dict) or type(record.get('t')) is not int or not isinstance(record.get('v'),str): raise ReplayError('Échantillon invalide')
                if day and not day_start-150<=record['t']<=day_end+150: continue
                row=json.loads(record['v'])
                if doc['table']=='trace_v2':
                    try:
                        event_at=datetime.fromisoformat(row['at'].replace('Z','+00:00'));counter_at=datetime.fromisoformat(row['pv_total_at'].replace('Z','+00:00'));counter=row['pv_total_kwh'];dev=doc['source_dev'];ino=doc['source_ino']
                        if event_at.tzinfo is not None and counter_at.tzinfo is not None and int(event_at.timestamp())==record['t'] and type(dev) is int and type(ino) is int and type(counter) in (int,float) and math.isfinite(counter) and 0<=counter<=1e9 and 0<=record['t']-counter_at.timestamp()<=120:
                            at=counter_at.timestamp();obs=(counter,dev,ino)
                            if at in counters[source] and counters[source][at]!=obs: counters[source][at]=None
                            elif at not in counters[source]: counters[source][at]=obs
                            if sum(map(len,counters.values()))>MAX_SAMPLES: raise ReplayError('Trop d’index PV pour un rejeu sûr')
                    except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as error:
                        if isinstance(error,ReplayError): raise
                    try:
                        stamp=datetime.fromisoformat(row['at'].replace('Z','+00:00'));pv_at=datetime.fromisoformat(row['pv_at'].replace('Z','+00:00'));value=row['pv_w']
                        if stamp.tzinfo is None or pv_at.tzinfo is None or int(stamp.timestamp())!=record['t'] or row.get('pv_state')!='OK' or type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=100000 or not 0<=record['t']-pv_at.timestamp()<=120: continue
                        obs=(value,pv_at.isoformat())
                        if record['t'] in traces[source] and traces[source][record['t']]!=obs: traces[source][record['t']]=None
                        elif record['t'] not in traces[source]: traces[source][record['t']]=obs
                        if sum(map(len,traces.values()))>MAX_SAMPLES: raise ReplayError('Trop de traces pour un rejeu sûr')
                    except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as error:
                        if isinstance(error,ReplayError): raise
                        continue
                    continue
                stamp=datetime.fromisoformat(row['sample_at'].replace('Z','+00:00'))
                if stamp.tzinfo is None or stamp.timestamp()!=record['t']: raise ReplayError('Horodatage natif incohérent')
                old=sources[source].get(record['t'])
                if old is not None and old!=row: raise ReplayError('Versions conflictuelles de télémétrie')
                sources[source][record['t']]=row
                if sum(map(len,sources.values()))>MAX_SAMPLES: raise ReplayError('Trop d’échantillons pour un rejeu sûr')
        except (archive.ArchiveError,KeyError,TypeError,ValueError,OverflowError,EOFError) as e:
            if isinstance(e,ReplayError): raise
            invalid+=1
    source='queue' if sources['queue'] else 'preview';samples=sources[source]
    if len(samples)<2: return {'status':'unavailable','reason':'Aucun échantillon exploitable dans cette page pour le jour demandé','invalid_archives':invalid,'page':page}
    last=datetime.fromtimestamp(max(samples),zone).date();first=day if day else last-timedelta(days=30)
    start=(day_start-150) if day else datetime.combine(first,time.min,zone).timestamp();chosen=[(t,samples[t]) for t in sorted(samples) if t>=start]
    if len(chosen)<2: raise ReplayError('Historique trop court')
    trace_times=sorted(traces[source]);trace_count=0;combined=[]
    for t,original in chosen:
        row=dict(original)
        if row.get('pv_ac_w') is None and row.get('pv_at') is None:
            index=bisect.bisect_right(trace_times,t)-1
            if index>=0 and 0<=t-trace_times[index]<=10:
                obs=traces[source][trace_times[index]]
                if obs is not None:
                    pv_time=datetime.fromisoformat(obs[1]).timestamp()
                    if 0<=t-pv_time<=120: row.update(pv_ac_w=obs[0],pv_at=obs[1]);trace_count+=1
        combined.append((t,row))
    # Estimated energy from the archived commanded power, never a physical meter.
    # Only continuous, available 30-second intervals contribute to a quarter.
    boiler_buckets={}
    for (t,row),(end,_) in zip(combined,combined[1:]):
        power=row.get('boiler_requested_w')
        if not (0 < end-t <= 30 and row.get('available') is True and type(power) in (int,float) and math.isfinite(power) and 0<=power<=10000): continue
        pos=t
        while pos<end:
            bucket=int(pos//900)*900; stop=min(end,bucket+900)
            entry=boiler_buckets.setdefault(bucket,[0.,0.]); entry[0]+=stop-pos;entry[1]+=power*(stop-pos)/3600000
            pos=stop
    out=io.StringIO(newline='');writer=csv.DictWriter(out,fieldnames=FIELDS,extrasaction='ignore',lineterminator='\n');writer.writeheader()
    for _,row in combined: writer.writerow({k:row.get(k) if row.get(k) is not None else '' for k in FIELDS})
    converted=telemetry_convert.convert(out.getvalue());reader=csv.DictReader(io.StringIO(converted));slots=[]
    counter_times=sorted(counters[source]);counter_quarters=0
    for row in reader:
        vals=[float(row[k]) if row[k] else None for k in ('pv_kwh','import_kwh','export_kwh')]
        method='puissance' if vals[0] is not None else None
        if vals[0] is None:
            start_utc=datetime.fromisoformat(row['start_utc'].replace('Z','+00:00')).timestamp();end_utc=start_utc+900
            left=bisect.bisect_left(counter_times,start_utc);right=bisect.bisect_right(counter_times,end_utc);keys=counter_times[left:right]
            if len(keys)>=2 and keys[0]==start_utc and keys[-1]==end_utc:
                series=[counters[source][key] for key in keys]
                if all(x is not None for x in series) and all(x[1:]==series[0][1:] for x in series) and all(b[0]>=a[0] for a,b in zip(series,series[1:])):
                    delta=series[-1][0]-series[0][0]
                    if 0<=delta<=25: vals[0]=delta;method='compteur';counter_quarters+=1
        if not day or local_date_for_slot(row['start_utc'],zone)==day: slots.append({'start_utc':row['start_utc'],'pv_kwh':vals[0],'pv_method':method,'import_kwh':vals[1],'export_kwh':vals[2], 'boiler_kwh': (lambda b: b[1] if b and abs(b[0]-900)<1e-6 else None)(boiler_buckets.get(int(datetime.fromisoformat(row['start_utc'].replace('Z','+00:00')).timestamp()))), 'boiler_method':'estimation_consigne'})
    if not slots: return {'status':'unavailable','reason':'Aucun quart dans cette page pour le jour demandé','page':page,'invalid_archives':invalid}
    local_first=datetime.fromtimestamp(datetime.fromisoformat(slots[0]['start_utc'].replace('Z','+00:00')).timestamp(),zone).date()
    local_last=datetime.fromtimestamp(datetime.fromisoformat(slots[-1]['start_utc'].replace('Z','+00:00')).timestamp(),zone).date()
    try: tariffs=worker.read_history(root,local_first,local_last) if (local_last-local_first).days<31 else {'days':[],'slots':{},'invalid_records':0}
    except (OSError,ValueError,TypeError): tariffs={'days':[],'slots':{},'invalid_records':0}
    existing={d['day']:d for d in tariffs['days']}
    for item in usb_tariffs:
        if not local_first.isoformat()<=item['day']<=local_last.isoformat(): continue
        old=existing.get(item['day']) or {}
        if (item['published_at'],item['retrieved_at']) <= (old.get('published_at',''),old.get('retrieved_at','')): continue
        for key in list(tariffs['slots']):
            if datetime.fromisoformat(key.replace('Z','+00:00')).astimezone(zone).date().isoformat()==item['day']: del tariffs['slots'][key]
        tariffs['slots'].update(item['slots'])
        existing[item['day']]={k:item[k] for k in ('day','published_at','retrieved_at','expected','available','missing','complete')}
    tariffs['days']=[existing[k] for k in sorted(existing)]
    thermal=None
    for t,row in reversed(chosen):
        value=row.get('boiler_c')
        if row.get('available') is True and type(value) in (int,float) and math.isfinite(value) and 0<=value<=90:
            thermal={'at':datetime.fromtimestamp(t,timezone.utc).isoformat(),'measured_c':value};break
    demand=None
    for t,row in reversed(chosen):
        value=row.get('boiler_requested_w')
        if row.get('available') is True and type(value) in (int,float) and math.isfinite(value) and 0<=value<=10000:
            demand={'at':datetime.fromtimestamp(t,timezone.utc).isoformat(),'requested_w':value};break
    return {'status':'ok','page':page,'source':source,'samples':len(chosen),'pv_from_trace':trace_count,'pv_counter_quarters':counter_quarters,'invalid_archives':invalid,'slots':slots,'tariffs':tariffs,'boiler_temperature':thermal,'boiler_request':demand,'method':'Puissances maintenues entre deux échantillons espacés de 30 s au plus ; quart complet requis.'}
