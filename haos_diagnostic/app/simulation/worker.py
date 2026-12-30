"""Optional isolated simulation worker. Never accesses control APIs or their databases."""
import hashlib
import base64
import fcntl
import json
import os
from pathlib import Path
import stat
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from . import bkw, archive, native

ROOT = Path('/data/surplus_pv_simulation')
USB_MOUNT = Path('/share/spv_archive')
MAX_CACHE = 512*1024
INTERVAL = 600
FETCH_INTERVAL = timedelta(hours=1)

class WorkerError(ValueError): pass

def _dir(root):
    root=Path(root)
    if not root.is_absolute() or root.is_symlink() or str(root.resolve())!=str(root): raise WorkerError('répertoire local invalide')
    return os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)

def _read(fd,name,limit):
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
    with os.fdopen(f,'rb') as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>limit: raise WorkerError('fichier local invalide')
        data=stream.read(limit+1)
        if len(data)>limit: raise WorkerError('fichier local trop volumineux')
        return data

def target_day(now):
    if now.tzinfo is None or now.utcoffset() is None: raise WorkerError('heure sans fuseau')
    local=now.astimezone(ZoneInfo('Europe/Zurich'))
    return local.date()+timedelta(days=1 if local.hour>=17 else 0)

def load_config(root=ROOT):
    try:
        fd=_dir(root)
        try: obj=json.loads(_read(fd,'worker.json',4096))
        finally: os.close(fd)
        if not isinstance(obj,dict) or set(obj)-{'enabled','bkw_enabled','archive_enabled','usb_mount','usb_mount_verified','usb_device_id','native_source'}: raise WorkerError('configuration invalide')
        for k in ('enabled','bkw_enabled','archive_enabled','usb_mount_verified'):
            if k in obj and type(obj[k]) is not bool: raise WorkerError('configuration invalide')
        if obj.get('native_source') not in (None,'queue','preview'): raise WorkerError('source native invalide')
        if obj.get('enabled') is not True: return None
        if obj.get('archive_enabled') is True:
            mount=obj.get('usb_mount');p=Path(mount) if isinstance(mount,str) else None
            if p is None or p!=USB_MOUNT or not p.is_absolute() or p==Path('/') or p.is_symlink() or str(p.resolve())!=str(p) or obj.get('usb_mount_verified') is not True : raise WorkerError('montage USB non qualifié')
        return obj
    except (OSError,ValueError,TypeError): return None

def _encode(document):
    data=json.dumps(document,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return json.dumps({'schema':1,'sha256':hashlib.sha256(data).hexdigest(),'data':document},sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def write_cache(root,payload,now):
    day=target_day(now);validated=bkw.validate_day(payload,day,now)
    document={'day':day.isoformat(),'retrieved_at':now.astimezone(timezone.utc).isoformat(),'payload':payload}
    blob=_encode(document)
    if len(blob)>MAX_CACHE: raise WorkerError('cache trop volumineux')
    fd=_dir(root);tmp='bkw-cache.part';owned=False
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        old=read_cache(root,now)
        if old.get('day')==day.isoformat() and (old.get('published_at','')>validated['published_at'] or (old.get('complete') and not validated['complete'])):
            return validated
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out: out.write(blob);out.flush();os.fsync(out.fileno())
        os.replace(tmp,'bkw-cache.json',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
        return validated
    finally:
        if owned:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)

def _cache_document(root):
    fd=_dir(root)
    try: blob=_read(fd,'bkw-cache.json',MAX_CACHE)
    finally: os.close(fd)
    env=json.loads(blob)
    if not isinstance(env,dict) or set(env)!={'schema','sha256','data'} or env['schema']!=1: raise WorkerError('enveloppe invalide')
    data=env['data'];canonical=json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if hashlib.sha256(canonical).hexdigest()!=env['sha256']: raise WorkerError('intégrité invalide')
    from datetime import date
    day=date.fromisoformat(data['day']);retrieved=datetime.fromisoformat(data['retrieved_at'])
    parsed=bkw.validate_day(data['payload'],day,retrieved)
    return data,parsed,retrieved

def read_cache(root=ROOT,now=None):
    now=now or datetime.now(timezone.utc)
    try:
        data,parsed,retrieved=_cache_document(root)
        if retrieved>now.astimezone(timezone.utc): raise WorkerError('date de cache future')
        parsed['stale']=data['day']!=target_day(now).isoformat() or now.astimezone(timezone.utc)-retrieved.astimezone(timezone.utc)>timedelta(hours=24)
        parsed['status']='stale' if parsed['stale'] else ('complete' if parsed['complete'] else 'incomplete')
        return parsed
    except (OSError,ValueError,TypeError,KeyError,OverflowError): return {'status':'unavailable','complete':False,'slots':{}}

def _write_cursor(root,value):
    data=value.encode('utf-8')
    if not data or len(data)>1024 or '/' in value: raise WorkerError('curseur invalide')
    fd=_dir(root);tmp='archive-cursor.part';owned=False
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,'archive-cursor',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)

def archive_inbox(root,mount,expected_device):
    """Copy stable explicit inbox files only. Does not read or alter the telemetry queue."""
    archive.check_mount(mount)
    fd=_dir(root)
    try:
        inbox=os.open('inbox',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
    finally: os.close(fd)
    copied=existing=failed=0
    try:
        candidates=[]
        with os.scandir(inbox) as entries:
            for item in entries:
                if item.name.endswith(('.csv','.json','.sha256')) and not item.name.startswith('.'):
                    candidates.append(item.name)
                    if len(candidates)>4096: raise WorkerError('trop de fichiers dans inbox')
        candidates.sort()
        rootfd=_dir(root)
        try:
            try: cursor=_read(rootfd,'archive-cursor',1024).decode('utf-8')
            except FileNotFoundError: cursor=''
        finally: os.close(rootfd)
        names=[name for name in candidates if name>cursor]
        if not names: names=candidates
        bounded=len(names)>48;names=names[:48];last=None
        for name in names:
            try:
                archive.check_mount(mount)
                source=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=inbox)
                with os.fdopen(source,'rb') as f:
                    before=os.fstat(f.fileno())
                    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=2*1024*1024: raise WorkerError('lot invalide')
                    raw=f.read(2*1024*1024+1);after=os.fstat(f.fileno())
                    if len(raw)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino): raise WorkerError('lot modifié')
                record=json.dumps({'schema':1,'filename':name,'sha256':hashlib.sha256(raw).hexdigest(),'content_base64':base64.b64encode(raw).decode()},sort_keys=True,separators=(',',':')).encode()
                archive_name=archive.PREFIX+hashlib.sha256(record).hexdigest()+'.json.gz'
                try:
                    prior=archive.read_archive(mount,archive_name,enabled=True)
                except archive.ArchiveError: prior=None
                if prior==record: existing+=1
                else:
                    written=archive.write_archive(mount,record,enabled=True)
                    if archive.read_archive(mount,written,enabled=True)!=record: raise WorkerError('vérification archive impossible')
                    copied+=1
                last=name
            except (OSError,ValueError,TypeError):
                failed+=1
                break
        if last is not None: _write_cursor(root,last)
        return {'found':len(names),'copied':copied,'existing':existing,'failed':failed,'bounded':bounded}
    finally: os.close(inbox)

def _native_state(root):
    try:
        fd=_dir(root)
        try: state=json.loads(_read(fd,'native-state.json',4096))
        finally: os.close(fd)
        if not isinstance(state,dict) or state.get('schema')!=1: raise WorkerError('état natif invalide')
        return state
    except FileNotFoundError: return None

def _write_native_state(root,state):
    data=json.dumps(state,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if len(data)>4096: raise WorkerError('état natif trop volumineux')
    fd=_dir(root);tmp='native-state.part';owned=False
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,'native-state.json',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)

def _archive_record(mount,record):
    name=archive.PREFIX+hashlib.sha256(record).hexdigest()+'.json.gz'
    try: prior=archive.read_archive(mount,name,enabled=True)
    except archive.ArchiveError: prior=None
    if prior==record: return False
    written=archive.write_archive(mount,record,enabled=True)
    if archive.read_archive(mount,written,enabled=True)!=record: raise WorkerError('vérification archive impossible')
    return True

def archive_native(root,mount,expected_device,source,now):
    if source not in native.SOURCES: raise WorkerError('source invalide')
    archive.check_mount(mount)
    snap=native.snapshot(native.SOURCES[source]);old=_native_state(root)
    identity=(snap['source_dev'],snap['source_ino']);same=bool(old and old.get('source')==source and (old.get('dev'),old.get('ino'))==identity)
    now_s=int(now.timestamp());first=snap['sample_first'];last=snap['sample_last']
    baseline_unknown=not same or bool(old.get('baseline_unknown',True))
    gap_sample=bool(old.get('gap_sample')) if same else bool(old)
    gap_trace=bool(old.get('gap_trace')) if same else bool(old)
    gap_trace=gap_trace or bool(snap['trace_gap'])
    gap_sample=gap_sample or bool(snap['sample_gaps'])
    if same:
        elapsed=now_s-old.get('last_scan',0)
        gap_sample=gap_sample or elapsed<0 or elapsed>172800 or (first is not None and old.get('highwater') is not None and first>old['highwater']+10)
        gap_trace=gap_trace or elapsed<0 or elapsed>3600
    state={'schema':1,'source':source,'dev':identity[0],'ino':identity[1],'last_scan':now_s,'cursor':old.get('cursor') if same else None,'highwater':old.get('highwater') if same else None,'gap_sample':gap_sample,'gap_trace':gap_trace,'baseline_unknown':baseline_unknown}
    groups=snap['groups'];trace=sorted(groups['trace_v2'],key=int);frozen=sorted(groups['frozen_summaries_v1'])
    if len(trace)>16 or len(frozen)>8: raise WorkerError('lots natifs hors limites')
    keys=sorted(groups['sample'],key=int);cursor=state['cursor'];selected=[k for k in keys if cursor is None or int(k)>cursor]
    if not selected: selected=keys
    bounded=len(selected)>48;selected=selected[:48];copied=existing=0
    for table,chosen in [('trace_v2',trace),('frozen_summaries_v1',frozen),('sample',selected)]:
        for key in chosen:
            archive.check_mount(mount)
            record=native.records(snap,source,table,key)
            if _archive_record(mount,record):copied+=1
            else:existing+=1
            if table=='sample':
                state['cursor']=int(key);high=max(x['t'] for x in groups[table][key]);state['highwater']=max(state['highwater'] or high,high)
    _write_native_state(root,state)
    return {'status':'ok','rows':snap['rows'],'copied':copied,'existing':existing,'bounded':bounded,'baseline_unknown':baseline_unknown,'gap_sample_possible':bool(gap_sample),'gap_trace_possible':bool(gap_trace),'source_stale':last is None or now_s-last>600 or last>now_s+30}

def _tariff_state(root):
    try:
        fd=_dir(root)
        try: obj=json.loads(_read(fd,'tariff-state.json',4096))
        finally: os.close(fd)
        if not isinstance(obj,dict) or set(obj)!={'schema','semantic','name'} or obj['schema']!=1: raise WorkerError('état tarif invalide')
        return obj
    except FileNotFoundError: return None

def _write_tariff_state(root,state):
    data=json.dumps(state,sort_keys=True,separators=(',',':')).encode()
    if len(data)>4096: raise WorkerError('état tarif trop volumineux')
    fd=_dir(root);tmp='tariff-state.part';owned=False
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,'tariff-state.json',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)

def archive_tariff(root,mount,expected_device):
    archive.check_mount(mount)
    try: data,parsed,_=_cache_document(root)
    except FileNotFoundError: return 'empty'
    semantic_data={'day':data['day'],'publication':parsed['published_at'],'payload':data['payload']}
    semantic=hashlib.sha256(json.dumps(semantic_data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    previous=_tariff_state(root)
    if previous and previous['semantic']==semantic:
        record=archive.read_archive(mount,previous['name'],enabled=True);saved=json.loads(record)
        if not isinstance(saved,dict) or saved.get('semantic')!=semantic: raise WorkerError('archive tarif incohérente')
        return 'existing'
    record=json.dumps({'schema':1,'kind':'bkw','semantic':semantic,'retrieved_at':data['retrieved_at'],**semantic_data},sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    _archive_record(mount,record)
    name=archive.PREFIX+hashlib.sha256(record).hexdigest()+'.json.gz'
    _write_tariff_state(root,{'schema':1,'semantic':semantic,'name':name})
    return 'copied'

def once(root=ROOT, *, now=None, opener=None):
    config=load_config(root)
    if not config: return {'status':'disabled'}
    now=now or datetime.now(timezone.utc);result={'status':'enabled','bkw':'disabled','archive':'disabled'}
    archive_ready=True
    if config.get('archive_enabled') is True and config.get('bkw_enabled') is True:
        try: result['tariff_archive']=archive_tariff(root,config['usb_mount'],config.get('usb_device_id'))
        except (OSError,ValueError,TypeError,KeyError):
            result['tariff_archive']='unavailable'
            # Do not overwrite an unarchived cache after support loss.
            try:
                fd=_dir(root)
                try: os.stat('bkw-cache.json',dir_fd=fd,follow_symlinks=False);archive_ready=False
                finally: os.close(fd)
            except FileNotFoundError: pass
            except OSError: archive_ready=False
    if config.get('bkw_enabled') is True:
        try:
            if not archive_ready: raise WorkerError('archive tarif indisponible')
            cached=read_cache(root,now)
            recent=(cached.get('status')=='complete' and now.astimezone(timezone.utc)-datetime.fromisoformat(cached['retrieved_at'])<FETCH_INTERVAL)
            if recent: result['bkw']='complete'
            else:
                payload=bkw.fetch(enabled=True,opener=opener);valid=write_cache(root,payload,now)
                result['bkw']='complete' if valid['complete'] else 'incomplete'
            if config.get('archive_enabled') is True:
                try: result['tariff_archive']=archive_tariff(root,config['usb_mount'],config.get('usb_device_id'))
                except (OSError,ValueError,TypeError,KeyError): result['tariff_archive']='unavailable'
        except (OSError,ValueError,TypeError,KeyError): result['bkw']='unavailable'
    if config.get('archive_enabled') is True:
        try: result['archive']=archive_inbox(root,config['usb_mount'],config.get('usb_device_id'))
        except (OSError,ValueError,TypeError): result['archive']='unavailable'
        if config.get('native_source'):
            try: result['native']=archive_native(root,config['usb_mount'],config.get('usb_device_id'),config['native_source'],now)
            except (OSError,ValueError,TypeError,KeyError): result['native']={'status':'unavailable'}
    return result

def write_status(root,status):
    now=datetime.now(timezone.utc).isoformat();last=None
    try:
        oldfd=_dir(root)
        try: old=json.loads(_read(oldfd,'status.json',4096));last=old.get('last_archive_success') if isinstance(old,dict) else None
        finally: os.close(oldfd)
    except (OSError,ValueError,TypeError): pass
    a=status.get('archive');n=status.get('native')
    if (isinstance(a,dict) and a.get('copied',0)+a.get('existing',0)>0 and a.get('failed')==0) or (isinstance(n,dict) and n.get('status')=='ok' and n.get('copied',0)+n.get('existing',0)>0): last=now
    status={**status,'updated_at':now,'last_archive_success':last}
    blob=json.dumps(status,sort_keys=True,separators=(',',':')).encode()
    if len(blob)>4096: raise WorkerError('statut trop volumineux')
    fd=_dir(root);tmp='status.part';owned=False
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as out: out.write(blob);out.flush();os.fsync(out.fileno())
        os.replace(tmp,'status.json',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)

def read_status(root=ROOT):
    try:
        fd=_dir(root)
        try: data=json.loads(_read(fd,'status.json',4096))
        finally: os.close(fd)
        # Never expose arbitrary local file contents through the endpoint.
        if not isinstance(data,dict) or data.get('status')!='enabled': return {'status':'unavailable'}
        updated=datetime.fromisoformat(data['updated_at']);now=datetime.now(timezone.utc)
        if updated.tzinfo is None or updated>now+timedelta(minutes=1): return {'status':'unavailable'}
        result={'status':'stale' if now-updated>timedelta(seconds=INTERVAL*2+60) else 'enabled','updated_at':updated.isoformat(),'bkw':data.get('bkw') if data.get('bkw') in ('disabled','complete','incomplete','unavailable') else 'unavailable'}
        last=data.get('last_archive_success')
        if isinstance(last,str):
            try:
                dt=datetime.fromisoformat(last)
                if dt.tzinfo is not None and dt<=now: result['last_archive_success']=dt.isoformat()
            except ValueError: pass
        tariff=data.get('tariff_archive')
        if tariff in ('empty','copied','existing','unavailable'): result['tariff_archive']=tariff
        n=data.get('native')
        if isinstance(n,dict) and n.get('status')=='ok' and all(type(n.get(k)) is int and 0<=n[k]<=21000 for k in ('rows','copied','existing')) and all(type(n.get(k)) is bool for k in ('bounded','baseline_unknown','gap_sample_possible','gap_trace_possible','source_stale')):
            result['native']={k:n[k] for k in ('status','rows','copied','existing','bounded','baseline_unknown','gap_sample_possible','gap_trace_possible','source_stale')}
        elif isinstance(n,dict) and n.get('status')=='unavailable': result['native']={'status':'unavailable'}
        a=data.get('archive')
        if isinstance(a,dict) and all(type(a.get(k)) is int and 0<=a[k]<=48 for k in ('found','copied','existing','failed')) and type(a.get('bounded')) is bool:
            result['archive']={k:a[k] for k in ('found','copied','existing','failed','bounded')}
        else: result['archive']=a if a in ('disabled','unavailable') else 'unavailable'
        return result
    except (OSError,ValueError,TypeError,KeyError): return {'status':'unavailable'}

def main(parent=None):
    try: os.nice(10)
    except OSError: pass
    while parent is None or os.getppid()==parent:
        status=once()
        if status.get('status')=='enabled':
            try: write_status(ROOT,status)
            except (OSError,ValueError,TypeError): pass
        time.sleep(INTERVAL if status.get('status')=='enabled' else 10)

if __name__=='__main__': main(int(sys.argv[1]) if len(sys.argv)>1 else None)
