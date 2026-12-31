"""Ingress-facing USB actions; no control, telemetry writes or host mount operations."""
import json
import os
from pathlib import Path
import secrets
import shutil
from . import archive, worker

ROOT=Path('/data/surplus_pv_simulation')
MOUNT=Path('/share/spv_archive')

def _root(create=False):
    p=ROOT
    if create:
        if p.parent != Path('/data') and not p.parent.is_dir(): raise ValueError('répertoire parent indisponible')
        try: os.mkdir(p,0o700)
        except FileExistsError: pass
    return worker._dir(p)

def status():
    cfg=worker.load_config(ROOT);out={'active':bool(cfg and cfg.get('archive_enabled') is True),'bkw_active':bool(cfg and cfg.get('bkw_enabled') is True),'support':'unavailable'}
    try:
        archive.check_mount(MOUNT);usage=shutil.disk_usage(MOUNT)
        out.update(support='identified',free_bytes=usage.free,total_bytes=usage.total)
    except (OSError,ValueError): pass
    w=worker.read_status(ROOT)
    if not cfg: w={**w,'status':'disabled'}
    out['worker']=w
    from .usb_export import status as transfer_status
    out['telemetry_transfer']=transfer_status()
    return out

def _save(enabled, feature="archive"):
    if feature not in ("archive", "bkw") or type(enabled) is not bool: raise ValueError("configuration invalide")
    fd=_root(create=True);tmp='worker-ui-'+secrets.token_hex(12)+'.part';owned=False
    try:
        try: data=json.loads(worker._read(fd,'worker.json',4096))
        except FileNotFoundError: data={}
        allowed={'enabled','bkw_enabled','archive_enabled','usb_mount','usb_mount_verified','usb_device_id','native_source'}
        if not isinstance(data,dict) or set(data)-allowed: raise ValueError('configuration existante invalide')
        for key in ('enabled','bkw_enabled','archive_enabled','usb_mount_verified'):
            if key in data and type(data[key]) is not bool: raise ValueError('configuration existante invalide')
        if data.get('native_source') not in (None,'queue','preview'): raise ValueError('source de télémétrie invalide')
        data[feature+'_enabled']=enabled
        if enabled:
            data['enabled']=True
            if feature=='archive':
                data.update(usb_mount=str(MOUNT),usb_mount_verified=True)
                if not data.get('native_source'):data['native_source']='queue'
        elif not data.get('bkw_enabled') and not data.get('archive_enabled'): data['enabled']=False
        blob=json.dumps(data,sort_keys=True,separators=(',',':')).encode()
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned=True
        with os.fdopen(f,'wb') as stream: stream.write(blob);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,'worker.json',src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
    finally:
        if owned:
            try:os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError:pass
        os.close(fd)

def action(command):
    if command in ('bkw-enable','bkw-disable'):
        _save(command=='bkw-enable',feature='bkw')
        return {'status':'enabled' if command=='bkw-enable' else 'disabled'}
    if command=='test':
        fd=_root(create=True)
        try:
            try: os.stat(archive.LOCAL_ID,dir_fd=fd,follow_symlinks=False);enrolled=True
            except FileNotFoundError: enrolled=False
        finally:os.close(fd)
        if enrolled: return archive.probe(MOUNT,consent=True)
        archive.prepare(MOUNT,consent=True)
        return archive.enroll(MOUNT,consent=True)
    if command=='enable':
        result=archive.probe(MOUNT,consent=True);_save(True);return result
    if command=='disable':
        _save(False);return {'status':'disabled'}
    raise ValueError('action inconnue')
