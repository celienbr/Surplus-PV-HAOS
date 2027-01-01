"""Bounded, opt-in upload of allowlisted USB telemetry to the existing private repository.

No BKW prices, USB identity, credentials, arbitrary files or control operations are exported.
"""
import base64
import gzip
import hashlib
import io
import json
import math
import os
import re
import secrets
import stat
import time
from datetime import datetime,timezone
from pathlib import Path
from .. import telemetry_export as projection
from ..telemetry_transport import PublishError
from . import archive,worker

MAX_CATALOG=100000
MAX_FILES=24
MAX_RAW=12*1024*1024
MAX_PAYLOAD=2*1024*1024
MAX_PROJECTED=16*1024*1024
MAX_DAILY=24
INTERVAL=3600
STATE='usb-transfer-state.json'
LEDGER='usb-transfer-ledger.json'
LEDGER_LIMIT=12*1024*1024
PENDING='usb-transfer-pending.json'
MOUNT=archive.ALLOWED_MOUNT
DATA=Path('/data/surplus_pv_telemetry')
ALLOWED_SUMMARY={'state','local_day','captured_at','estimated_origin','total_wh','solar_wh','grid_wh','unattributed_wh','grid_convention_wh','uncovered_wh','reason_aggregates','qualified_intervals','unattributed_reasons','identity','day','status','cutoff','known_by','boiler_kwh','grid_kwh','unknown_kwh','total_kwh','grid_fallback_kwh','surplus_convention_kwh','grid_reclassified_kwh','unattributed_before_estimation_kwh','scope','qualified_strict','qualified_pv_missing_convention','wh','seconds','solar_wh','grid_wh','convention_wh','strict_wh','strict_seconds','convention_seconds','qualified_unattributed_wh','qualified_unattributed_seconds','examples','start','end','convention','counted_unattributed_wh','qualified_inputs_remainder_wh','qualified_remainder_interval_seconds','duration_semantics','reason_not_determined_wh'}
CODES=projection.STATES|projection.TRACE_CODES|projection.RESCUE_STAGES|{'LIVE','FROZEN','ABSENT','READ_ERROR','NOT_READ','UNKNOWN','QUALIFIED_ONLY','COUNTED_UNATTRIBUTED_ONLY','INTERVALS_WITH_REMAINDER_NOT_ADDITIVE'}
DATES=set(projection.TRACE_DATES)|{'sample_at','cycle_at','pv_at','house_estimate_at','captured_at','cutoff','start','end'}

class TransferError(ValueError): pass

def scalar(key,value):
    if value is None or type(value) is bool:return value
    if type(value) in (int,float):return value if math.isfinite(value) and abs(value)<=10**12 else None
    if not isinstance(value,str):return None
    if key in ('day','local_day'):
        return value if re.fullmatch(r'20\d\d-\d\d-\d\d',value) else None
    if key in DATES:
        t=projection.parse_stamp(value);return projection.stamp(t.timestamp()) if t else None
    if key=='version':return value if projection.VERSION.fullmatch(value) else None
    return value if value in CODES else None

def clean_summary(value, omitted):
    def walk(x,key=''):
        if isinstance(x,dict):
            out={}
            for k,v in x.items():
                if k not in ALLOWED_SUMMARY:omitted[0]+=1;continue
                out[k]=walk(v,k)
            return out
        if isinstance(x,list):
            if len(x)>16:raise TransferError('summary_too_large')
            return [walk(v,key) for v in x]
        clean=scalar(key,x)
        if x is not None and clean is None:omitted[0]+=1
        return clean
    return walk(value)

def project(raw):
    """Project only known native tables and typed fields; never copy opaque values."""
    try:doc=json.loads(raw)
    except (ValueError,TypeError,UnicodeError,RecursionError):raise TransferError('invalid_archive') from None
    if not isinstance(doc,dict) or doc.get('kind')!='spv-native':return None
    table=doc.get('table');source=doc.get('source');rows=doc.get('rows')
    if table not in ('sample','trace_v2','frozen_summaries_v1') or source not in ('queue','preview') or not isinstance(rows,list) or len(rows)>1000:raise TransferError('unsupported_native_schema')
    omitted=[0];out=[]
    for item in rows:
        if not isinstance(item,dict) or not isinstance(item.get('v'),str):raise TransferError('invalid_row')
        try:row=json.loads(item['v'])
        except (ValueError,TypeError):raise TransferError('invalid_row') from None
        if not isinstance(row,dict):raise TransferError('invalid_row')
        if table=='sample':
            t=item.get('t');at=projection.parse_stamp(row.get('sample_at'))
            if type(t) is not int or not at or at.timestamp()!=t:raise TransferError('invalid_sample_time')
            clean={}
            for k,v in row.items():
                if k not in projection.CSV:omitted[0]+=1;continue
                x=scalar(k,v);clean[k]=x
                if v is not None and x is None:omitted[0]+=1
            out.append({'t':t,'sample':clean})
        elif table=='trace_v2':
            t=item.get('t');session=item.get('session');seq=item.get('seq')
            if any(type(x) is not int or x<0 or x>=2**53 for x in (t,session,seq)):raise TransferError('invalid_trace')
            if row.get('session')!=session or row.get('seq')!=seq:raise TransferError('invalid_trace')
            projected=list(projection.trace_rows({'decision_trace_v2':[row]}))
            if len(projected)!=1 or int(datetime.fromisoformat(projected[0]['at'].replace('Z','+00:00')).timestamp())!=t:raise TransferError('invalid_trace')
            known=set(projection.TRACE_NUMBERS)|set(projection.TRACE_DATES)|set(projection.TRACE_ENUMS)|set(projection.ALARM_IDS)|{'session','seq','new_report'}
            omitted[0]+=len(set(row)-known)+sum(row[k]!=projected[0].get(k) for k in known if k in row);out.append({'t':t,'trace':projected[0]})
        else:
            day=item.get('day')
            if not isinstance(day,str) or not re.fullmatch(r'20\d\d-\d\d-\d\d',day):raise TransferError('invalid_day')
            out.append({'day':day,'summary':clean_summary(row,omitted)})
    return {'table':table,'source':source,'rows':out,'omitted_fields':omitted[0]}

def _unpack_verified(document):
    try:
        env=json.loads(document)
        if not isinstance(env,dict) or set(env)!={'schema','created_at','encoding','sha256','size','data'} or env['schema']!=1 or env['encoding']!='gzip+base64' or type(env['size']) is not int or not 0<env['size']<=MAX_PROJECTED:raise ValueError
        compressed=base64.b64decode(env['data'],validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed),mode='rb') as source:raw=source.read(MAX_PROJECTED+1)
        if len(raw)!=env['size'] or hashlib.sha256(raw).hexdigest()!=env['sha256']:raise ValueError
        body=json.loads(raw)
        if not isinstance(body,dict) or set(body)!={'schema','created_at','scope','archives','skipped_archives','bkw'} or body['schema']!=1 or body['created_at']!=env['created_at'] or body['scope']!='allowlisted_native_usb' or type(body['skipped_archives']) is not int or not 0<=body['skipped_archives']<=MAX_FILES:raise ValueError
        _valid_metadata(body['bkw']);items=body['archives']
        if not isinstance(items,list) or not 1<=len(items)<=MAX_FILES:raise ValueError
        for item in items:
            if not isinstance(item,dict) or set(item) not in ({'table','source','rows','omitted_fields'},{'table','source','rows','omitted_fields','archive_id'}) or ('archive_id' in item and (not isinstance(item['archive_id'],str) or not re.fullmatch(r'[0-9a-f]{64}',item['archive_id']))) or type(item['omitted_fields']) is not int or not 0<=item['omitted_fields']<=100000 or not isinstance(item['rows'],list) or len(item['rows'])>1000:raise ValueError
            table=item['table'];rows=[]
            for row in item['rows']:
                if not isinstance(row,dict):raise ValueError
                if table=='sample' and set(row)=={'t','sample'}:rows.append({'t':row['t'],'v':json.dumps(row['sample'],allow_nan=False)})
                elif table=='trace_v2' and set(row)=={'t','trace'} and isinstance(row['trace'],dict):rows.append({'t':row['t'],'session':row['trace'].get('session'),'seq':row['trace'].get('seq'),'v':json.dumps(row['trace'],allow_nan=False)})
                elif table=='frozen_summaries_v1' and set(row)=={'day','summary'}:rows.append({'day':row['day'],'v':json.dumps(row['summary'],allow_nan=False)})
                else:raise ValueError
            rebuilt=project(json.dumps({'kind':'spv-native','source':item['source'],'table':table,'rows':rows},allow_nan=False).encode())
            if rebuilt is None or rebuilt['rows']!=item['rows']:raise ValueError
        return env,raw
    except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError,RecursionError):raise PublishError('invalid_batch_format') from None

def _fd(data):
    return worker._dir(data)

def _read_json(fd,name,default,limit=MAX_PAYLOAD*2):
    try:return json.loads(worker._read(fd,name,limit))
    except FileNotFoundError:return default
    except (ValueError,TypeError,UnicodeError,RecursionError):raise TransferError('local_state_invalid') from None

def _write_json(fd,name,value,limit=MAX_PAYLOAD*2):
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    if len(raw)>limit:raise TransferError('local_state_limit')
    tmp='usb-transfer-'+secrets.token_hex(12)+'.part';owned=False
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out:out.write(raw);out.flush();os.fsync(out.fileno())
        os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try:os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError:pass

def _cursor(value):
    if not isinstance(value,list) or len(value)!=2 or type(value[0]) is not int or value[0]<0 or not isinstance(value[1],str) or not re.fullmatch(r'spv138-[0-9a-f]{64}\.json\.gz',value[1]):raise TransferError('cursor_invalid')
    return value

def bkw_metadata():
    """Only bounded status and coverage metadata; never include any price or slots."""
    status=worker.read_status();out={}
    for key in ('status','bkw','bkw_reason','bkw_history','bkw_api'):
        if key in status and isinstance(status[key],str):out[key]=status[key]
    for key in ('updated_at',):
        if isinstance(status.get(key),str) and projection.parse_stamp(status[key]):out[key]=status[key]
    cache=status.get('bkw_cache')
    if isinstance(cache,dict):out['cache']={k:cache[k] for k in ('day','published_at','retrieved_at','expected','available','missing','status') if k in cache}
    return out

def _valid_metadata(value):
    if not isinstance(value,dict) or set(value)-{'status','bkw','bkw_reason','bkw_history','bkw_api','updated_at','cache'}:raise TransferError('metadata_invalid')
    allowed={'status':{'enabled','stale','unavailable','disabled'},'bkw':{'disabled','complete','incomplete','unavailable'},'bkw_reason':{'http_error','content_type','response_limit','invalid_data','tls_error','dns_error','timeout','network_error','usb_archive_blocked','local_cache_error'},'bkw_history':{'pending','complete','incomplete','unavailable'},'bkw_api':{'not_tested','success','error'}}
    for k,vals in allowed.items():
        if k in value and value[k] not in vals:raise TransferError('metadata_invalid')
    if 'updated_at' in value and not projection.parse_stamp(value['updated_at']):raise TransferError('metadata_invalid')
    if 'cache' in value:
        c=value['cache'];keys={'day','published_at','retrieved_at','expected','available','missing','status'}
        if not isinstance(c,dict) or set(c)!=keys or not re.fullmatch(r'20\d\d-\d\d-\d\d',str(c['day'])) or not projection.parse_stamp(c['published_at']) or not projection.parse_stamp(c['retrieved_at']) or any(type(c[k]) is not int or not 0<=c[k]<=100 for k in ('expected','available','missing')) or c['status'] not in ('complete','incomplete','stale'):raise TransferError('metadata_invalid')
    return value

def _pack(obj):
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
    if len(raw)>MAX_PROJECTED:raise TransferError('payload_limit')
    compressed=gzip.compress(raw,mtime=0)
    envelope={'schema':1,'created_at':obj['created_at'],'encoding':'gzip+base64','sha256':hashlib.sha256(raw).hexdigest(),'size':len(raw),'data':base64.b64encode(compressed).decode('ascii')}
    result=json.dumps(envelope,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    if len(result)>MAX_PAYLOAD:raise TransferError('payload_limit')
    return result

def _payload(mount,pending):
    if not isinstance(pending,dict) or set(pending)!={'schema','created_at','names','cursor','skipped','bkw'} or pending['schema']!=1:raise TransferError('pending_invalid')
    stamp=projection.parse_stamp(pending['created_at'])
    if stamp is None or not isinstance(pending['names'],list) or len(set(pending['names']))!=len(pending['names']) or not 1<=len(pending['names'])<=MAX_FILES or type(pending['skipped']) is not int or not 0<=pending['skipped']<=MAX_FILES:raise TransferError('pending_invalid')
    _cursor(pending['cursor']);metadata=_valid_metadata(pending['bkw']);docs=[]
    for name in pending['names']:
        _cursor([0,name]);item=project(archive.read_archive(mount,name,enabled=True))
        if item is None:raise TransferError('pending_source_changed')
        item['archive_id']=name[len('spv138-'):len('spv138-')+64]
        docs.append(item)
    obj={'schema':1,'created_at':projection.stamp(stamp.timestamp()),'scope':'allowlisted_native_usb','archives':docs,'skipped_archives':pending['skipped'],'bkw':metadata}
    return _pack(obj)

def pending_payload(data=DATA):
    """Read only a bounded, already projected local lot; no USB or network access."""
    fd=_fd(data)
    try:pending=_read_json(fd,PENDING,None)
    finally:os.close(fd)
    if pending is None:return None
    if not isinstance(pending,dict) or set(pending)!={'schema','plan','document'} or pending['schema']!=1:raise TransferError('pending_invalid')
    plan=pending['plan']
    if not isinstance(plan,dict) or set(plan)!={'schema','created_at','names','cursor','skipped','bkw'} or plan['schema']!=1 or not isinstance(plan['names'],list) or not 1<=len(plan['names'])<=MAX_FILES or len(set(plan['names']))!=len(plan['names']) or type(plan['skipped']) is not int or not 0<=plan['skipped']<=MAX_FILES:raise TransferError('pending_invalid')
    for name in plan['names']:_cursor([0,name])
    _cursor(plan['cursor']);_valid_metadata(plan['bkw'])
    try:
        document=base64.b64decode(pending['document'],validate=True)
        if len(document)>MAX_PAYLOAD:raise ValueError
        env,raw=_unpack_verified(document);body=json.loads(raw)
        if env['created_at']!=plan['created_at'] or body['bkw']!=plan['bkw'] or body['skipped_archives']!=plan['skipped'] or len(body['archives'])!=len(plan['names']):raise ValueError
    except (PublishError,ValueError,TypeError,KeyError):raise TransferError('pending_invalid') from None
    return document

def _state(fd,now):
    # One atomic ledger contains both reconciliation and quota state.
    state=_read_json(fd,LEDGER,None,limit=LEDGER_LIMIT)
    if state is None:
        legacy=_read_json(fd,STATE,{})
        if not isinstance(legacy,dict):raise TransferError('local_state_invalid')
        state={'schema':1,'entries':{},'day':legacy.get('day',now.date().isoformat()),'count':legacy.get('count',0),'last_success':legacy.get('last_success'),'skipped':0}
    if not isinstance(state,dict) or set(state)!={'schema','entries','day','count','last_success','skipped'} or state['schema']!=1 or not isinstance(state['entries'],dict) or len(state['entries'])>MAX_CATALOG or type(state['count']) is not int or not 0<=state['count']<=MAX_DAILY or type(state['skipped']) is not int or state['skipped']<0 or not isinstance(state['day'],str):raise TransferError('local_state_invalid')
    for name,value in state['entries'].items():
        _cursor([0,name])
        if value not in ('sent','sent_omitted','foreign','invalid','oversize'):raise TransferError('local_state_invalid')
    today=now.date().isoformat()
    if state['day']!=today:state['day']=today;state['count']=0
    return state,today,state['count']

def _save_state(fd,state):
    if len(state['entries'])>MAX_CATALOG:raise TransferError('catalog_limit')
    _write_json(fd,LEDGER,state,limit=LEDGER_LIMIT)

def _counts(state):
    values=state['entries'].values()
    return {'foreign':sum(x=='foreign' for x in values),'invalid':sum(x=='invalid' for x in values),'oversize':sum(x=='oversize' for x in values),'omitted':sum(x=='sent_omitted' for x in values)}

def prepare(data=DATA,mount=MOUNT,*,now=None):
    """Reconcile content identifiers every pass, independently of timestamps."""
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset().total_seconds()!=0:raise TransferError('invalid_clock')
    fd=_fd(data)
    try:
        state,today,count=_state(fd,now);ledger=state['entries'];pending=_read_json(fd,PENDING,None)
        if pending is not None:
            document=pending_payload(data)
            plan=pending['plan']
            if all(ledger.get(name) in ('sent','sent_omitted') for name in plan['names']):
                os.unlink(PENDING,dir_fd=fd);os.fsync(fd)
                return {'status':'recovered','count':count,'last_success':state['last_success'],**_counts(state)}
            return {'status':'pending','count':count,'last_success':state['last_success'],**_counts(state)}
        if count>=MAX_DAILY:return {'status':'daily_limit','count':count,'last_success':state['last_success'],**_counts(state)}
        _,usb=archive._mount(mount,True)
        try:
            names=[];catalog_count=0
            with os.scandir(usb) as entries:
                for item in entries:
                    if re.fullmatch(r'spv138-[0-9a-f]{64}\.json\.gz',item.name):
                        catalog_count+=1
                        if catalog_count>MAX_CATALOG:raise TransferError('catalog_limit')
                        st=item.stat(follow_symlinks=False)
                        if not stat.S_ISREG(st.st_mode):raise TransferError('archive_invalid')
                        if item.name not in ledger or ledger[item.name]=='oversize':names.append([st.st_mtime_ns,item.name])
            names.sort(key=lambda x:x[1]);remaining=len(names)
        finally:os.close(usb)
        selected=[];projected=[];skipped=0;processed=0;cursor=None;raw_used=0;meta=_valid_metadata(bkw_metadata());created=projection.stamp(now.timestamp())
        for key in names[:MAX_FILES]:
            reason=None
            try:
                raw=archive.read_archive(mount,key[1],enabled=True)
                if len(raw)>MAX_RAW:reason='oversize';item=None
                elif raw_used+len(raw)>MAX_RAW:break
                else:raw_used+=len(raw);item=project(raw)
                if item is None and reason is None:reason='foreign'
            except (archive.ArchiveError,EOFError,TransferError,ValueError,TypeError,RecursionError):
                archive.check_mount(mount);item=None;reason='invalid'
            if item is not None:
                item['archive_id']=key[1][len('spv138-'):len('spv138-')+64]
                candidate={'schema':1,'created_at':created,'scope':'allowlisted_native_usb','archives':projected+[item],'skipped_archives':skipped,'bkw':meta}
                try:_pack(candidate)
                except TransferError:
                    if selected:break
                    item=None;reason='oversize'
            if item is None:
                if reason=='oversize':
                    # Preserve the archive for later retries and report the blocker.
                    raise TransferError('oversize_pending')
                ledger[key[1]]=reason;skipped+=1;processed+=1;cursor=key;continue
            selected.append(key[1]);projected.append(item);processed+=1;cursor=key
        state['skipped']+=skipped
        if skipped:_save_state(fd,state)
        stats={'count':count,'skipped':state['skipped'],'remaining':max(0,remaining-processed),'last_success':state['last_success'],**_counts(state)}
        if not selected:return {'status':'empty',**stats}
        plan={'schema':1,'created_at':created,'names':selected,'cursor':cursor,'skipped':skipped,'bkw':meta}
        document=_payload(mount,plan)
        _write_json(fd,PENDING,{'schema':1,'plan':plan,'document':base64.b64encode(document).decode('ascii')})
        return {'status':'pending','files':len(selected),**stats}
    finally:os.close(fd)

def acknowledge(data,document,*,now=None):
    """Record delivered archive IDs atomically before clearing the pending lot."""
    now=now or datetime.now(timezone.utc);current=pending_payload(data)
    if current is None or not secrets.compare_digest(current,document):raise TransferError('pending_changed')
    _,raw=_unpack_verified(document);body=json.loads(raw)
    fd=_fd(data)
    try:
        pending=_read_json(fd,PENDING,None);plan=pending['plan'];state,today,count=_state(fd,now)
        if count>=MAX_DAILY:raise TransferError('daily_limit')
        for name,item in zip(plan['names'],body['archives']):state['entries'][name]='sent_omitted' if item['omitted_fields'] else 'sent'
        state['count']=count+1;state['last_success']=projection.stamp(now.timestamp())
        _save_state(fd,state);os.unlink(PENDING,dir_fd=fd);os.fsync(fd)
        prior=_read_json(fd,'usb-transfer-status.json',{})
        if not isinstance(prior,dict):prior={}
        _write_json(fd,'usb-transfer-status.json',{'status':'ok','count':state['count'],'files':len(plan['names']),'skipped':state['skipped'],'remaining':prior.get('remaining',0),'last_success':state['last_success'],'updated_at':state['last_success'],**_counts(state)})
        return state
    finally:os.close(fd)

def loop(data, stop):
    while not stop.is_set():
        try:result=prepare(data)
        except TransferError as error:
            reason=str(error) if str(error) in ('catalog_limit','local_state_invalid','local_state_limit','pending_invalid','oversize_pending') else 'usb_or_state_unavailable'
            result={'status':reason}
        except (OSError,ValueError,TypeError,KeyError):result={'status':'usb_or_state_unavailable'}
        try:
            previous=status(data)
            if 'last_success' not in result and previous.get('last_success'):result['last_success']=previous['last_success']
            if result.get('status')=='pending':
                for key in ('remaining','files'):
                    if key not in result and key in previous:result[key]=previous[key]
            fd=_fd(data)
            try:_write_json(fd,'usb-transfer-status.json',{**result,'updated_at':projection.stamp(time.time())})
            finally:os.close(fd)
        except (OSError,ValueError,TypeError):pass
        stop.wait(INTERVAL)

def report_failure(data, retryable):
    """Report sanitized transport failure without affecting the existing queue."""
    try:
        previous=status(data);fd=_fd(data)
        try:_write_json(fd,'usb-transfer-status.json',{**previous,'status':'github_unavailable' if retryable else 'github_refused','updated_at':projection.stamp(time.time())})
        finally:os.close(fd)
    except (OSError,ValueError,TypeError):pass

def status(data=DATA):
    try:
        fd=_fd(data)
        try:value=_read_json(fd,'usb-transfer-status.json',{})
        finally:os.close(fd)
        if not isinstance(value,dict) or value.get('status') not in ('ok','pending','empty','recovered','daily_limit','github_unavailable','github_refused','usb_or_state_unavailable','catalog_limit','local_state_invalid','local_state_limit','pending_invalid','oversize_pending'):return {'status':'unavailable'}
        out={'status':value['status']}
        for k in ('count','files','skipped','remaining','foreign','invalid','oversize','omitted'):
            if type(value.get(k)) is int and 0<=value[k]<=1000000:out[k]=value[k]
        for k in ('updated_at','last_success'):
            if isinstance(value.get(k),str) and projection.parse_stamp(value[k]):out[k]=value[k]
        return out
    except (OSError,ValueError,TypeError):return {'status':'unavailable'}
