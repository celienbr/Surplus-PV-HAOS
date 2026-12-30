"""Opt-in bounded archive primitives; no background tasks, mount or migration."""
import base64
import ctypes
import errno
import gzip
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat

PREFIX = 'spv138-'
MAX_INPUT = 4 * 1024 * 1024
MAX_ARCHIVE = 6 * 1024 * 1024
MAX_QUOTA = 8 * 1024 * 1024 * 1024
MIN_FREE = 1024 * 1024 * 1024
IDENTITY_ROOT = Path('/data/surplus_pv_simulation')
ALLOWED_MOUNT = Path('/share/spv_archive')
MARKER = '.spv-archive-id'
LOCAL_ID = 'usb-identity'

class ArchiveError(ValueError):
    pass

def _vfat_mount(path):
    # An automount or ordinary directory alone is not evidence of the USB filesystem.
    try:
        os.stat(path,follow_symlinks=False)
        with open('/proc/self/mountinfo',encoding='utf-8') as f:
            for line in f:
                left,sep,right=line.partition(' - ')
                if sep and left.split()[4] == str(path) and right.split()[0] == 'vfat': return True
    except (OSError,IndexError): pass
    return False

def _validate_mountfd(path,fd):
    opened=os.fstat(fd);current=os.stat(path,follow_symlinks=False)
    if (opened.st_dev,opened.st_ino)!=(current.st_dev,current.st_ino) or not os.path.ismount(path) or not _vfat_mount(path):
        raise ArchiveError('montage modifié')
    if opened.st_dev==os.stat(path.parent,follow_symlinks=False).st_dev:
        raise ArchiveError('support non distinct du partage parent')

def prepare(mount, *, consent=False):
    if consent is not True: raise ArchiveError('consentement requis')
    p=Path(mount)
    if p!=ALLOWED_MOUNT or p.is_symlink() or str(p.resolve())!=str(p) or not os.path.ismount(p) or not _vfat_mount(p): raise ArchiveError('support vfat non monté')
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        _validate_mountfd(p,fd)
        try: os.mkdir('surplus-pv-archives',0o700,dir_fd=fd)
        except FileExistsError: pass
        check=os.open('surplus-pv-archives',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
        os.close(check)
    except OSError as e: raise ArchiveError('dossier dédié indisponible') from e
    finally: os.close(fd)

def _mount(path, enabled, *, verify=True):
    if enabled is not True:
        raise ArchiveError('archive désactivée')
    p = Path(path)
    if p != ALLOWED_MOUNT or not p.is_absolute() or p == Path('/') or p.is_symlink() or str(p.resolve()) != str(p) or not os.path.ismount(p) or not _vfat_mount(p):
        raise ArchiveError('montage vfat explicite requis, sans lien symbolique')
    mountfd = None
    try:
        mountfd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        root_stat = os.fstat(mountfd)
        _validate_mountfd(p,mountfd)
        # Le dossier doit être préparé explicitement : aucune création automatique.
        fd = os.open('surplus-pv-archives', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=mountfd)
        if os.fstat(fd).st_dev != root_stat.st_dev:
            os.close(fd)
            raise ArchiveError('destination sur un autre système de fichiers')
        if verify:
            try: _verify_identity(fd)
            except Exception:
                os.close(fd)
                raise
        return p, fd
    except OSError as error:
        raise ArchiveError('destination dédiée indisponible : '+str(error)) from error
    finally:
        if mountfd is not None: os.close(mountfd)

def _identity_dir():
    p=IDENTITY_ROOT
    if not p.is_absolute() or p.is_symlink() or str(p.resolve())!=str(p): raise ArchiveError('identité locale indisponible')
    return os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)

def _read_id(fd,name):
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
    with os.fdopen(f,'rb') as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size!=65: raise ArchiveError('identité invalide')
        data=stream.read(66)
    if len(data)!=65 or data[-1:]!=b'\n' or any(c not in b'0123456789abcdef' for c in data[:-1]): raise ArchiveError('identité invalide')
    return data

def _verify_identity(fd):
    local=_identity_dir()
    try:
        if not secrets.compare_digest(_read_id(local,LOCAL_ID),_read_id(fd,MARKER)): raise ArchiveError('support remplacé ou identité incorrecte')
    finally: os.close(local)

def check_mount(mount):
    _,fd=_mount(mount,True)
    os.close(fd)

def enroll(mount, *, consent=False):
    """Explicit one-time enrollment. Never replaces an existing identity."""
    if consent is not True: raise ArchiveError('consentement requis')
    _,fd=_mount(mount,True,verify=False)
    local=None;created_local=False;created_marker=False;probe=None
    try:
        if shutil.disk_usage(mount).free < MIN_FREE: raise ArchiveError('espace libre insuffisant')
        local=_identity_dir();token=(secrets.token_hex(32)+'\n').encode('ascii')
        f=os.open(LOCAL_ID,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=local);created_local=True
        with os.fdopen(f,'wb') as out: out.write(token);out.flush();os.fsync(out.fileno())
        f=os.open(MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);created_marker=True
        with os.fdopen(f,'wb') as out: out.write(token);out.flush();os.fsync(out.fileno())
        _verify_identity(fd)
        probe='.spv-probe-'+secrets.token_hex(16);data=secrets.token_bytes(32)
        f=os.open(probe,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(f,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        f=os.open(probe,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
        with os.fdopen(f,'rb') as inp:
            if inp.read(33)!=data: raise ArchiveError('test de lecture incorrect')
        os.unlink(probe,dir_fd=fd);probe=None;os.fsync(fd);os.fsync(local)
        result=globals()['probe'](mount,consent=True)
        created_local=created_marker=False
        return result
    except OSError as e: raise ArchiveError('test ou identité indisponible : '+str(e)) from e
    finally:
        if probe is not None:
            try: os.unlink(probe,dir_fd=fd)
            except OSError: pass
        if created_marker:
            try: os.unlink(MARKER,dir_fd=fd)
            except OSError: pass
        if created_local and local is not None:
            try: os.unlink(LOCAL_ID,dir_fd=local)
            except OSError: pass
        if local is not None: os.close(local)
        os.close(fd)

def probe(mount, *, consent=False):
    """Explicit read/write and atomic no-replace check, using only new temporary files."""
    if consent is not True: raise ArchiveError('consentement requis')
    _,fd=_mount(mount,True);name='.spv-probe-'+secrets.token_hex(16);other='.spv-probe-'+secrets.token_hex(16);owned=set()
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if shutil.disk_usage(mount).free < MIN_FREE: raise ArchiveError('espace libre insuffisant')
        data=secrets.token_bytes(32)
        f=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned.add(name)
        with os.fdopen(f,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        f=os.open(other,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd);owned.add(other)
        with os.fdopen(f,'wb') as out: out.write(b'guard');out.flush();os.fsync(out.fileno())
        try: _rename_noreplace(fd,name,other)
        except OSError as e:
            if e.errno!=errno.EEXIST: raise
        else: raise ArchiveError('renommage a écrasé un fichier')
        f=os.open(other,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
        with os.fdopen(f,'rb') as inp:
            if inp.read(6)!=b'guard': raise ArchiveError('fichier témoin modifié')
        os.unlink(other,dir_fd=fd);owned.remove(other)
        _rename_noreplace(fd,name,other);owned.remove(name);owned.add(other)
        f=os.open(other,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
        with os.fdopen(f,'rb') as inp:
            if inp.read(33)!=data: raise ArchiveError('test de lecture incorrect')
        os.unlink(other,dir_fd=fd);owned.remove(other);os.fsync(fd)
        usage=shutil.disk_usage(mount)
        return {'status':'ok','free_bytes':usage.free,'total_bytes':usage.total}
    except OSError as e: raise ArchiveError('test lecture/écriture ou renommage impossible : '+str(e)) from e
    finally:
        for item in owned:
            try: os.unlink(item,dir_fd=fd)
            except OSError: pass
        os.close(fd)

def _rename_noreplace(dirfd, source, destination):
    """Linux atomic rename without replacement; fail closed if unsupported."""
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as error:
        raise OSError(errno.ENOSYS, 'renameat2 indisponible') from error
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(dirfd, os.fsencode(source), dirfd, os.fsencode(destination), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))

def write_archive(mount, payload, *, enabled=False, quota_bytes=2*1024*1024*1024):
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_INPUT:
        raise ArchiveError('taille de lot invalide')
    if type(quota_bytes) is not int or not 0 < quota_bytes <= MAX_QUOTA:
        raise ArchiveError('quota invalide')
    p, fd = _mount(mount, enabled)
    temp = None
    try:
        # Sérialise les écritures qui utilisent ce module avant le contrôle de quota.
        fcntl.flock(fd, fcntl.LOCK_EX)
        digest = hashlib.sha256(payload).hexdigest()
        name = PREFIX + digest + '.json.gz'
        envelope = json.dumps({'schema':1,'sha256':digest,'size':len(payload),
                               'data':base64.b64encode(payload).decode('ascii')},
                              sort_keys=True, separators=(',',':')).encode('ascii')
        compressed = gzip.compress(envelope, mtime=0)
        if len(compressed) > MAX_ARCHIVE:
            raise ArchiveError('archive trop volumineuse')
        used = 0
        for item in os.scandir(fd):
            if item.name.startswith(PREFIX):
                info = item.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise ArchiveError('entrée d’archive non régulière')
                used += info.st_size
        if used + len(compressed) > quota_bytes or shutil.disk_usage(p).free - len(compressed) < MIN_FREE:
            raise ArchiveError('quota ou espace libre insuffisant')
        temp = PREFIX + secrets.token_hex(16) + '.part'
        out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        with os.fdopen(out, 'wb') as stream:
            stream.write(compressed)
            stream.flush()
            os.fsync(stream.fileno())
        # RENAME_NOREPLACE, sans lien physique ni remplacement.
        _rename_noreplace(fd, temp, name)
        temp = None
        os.fsync(fd)
        return name
    except OSError as error:
        raise ArchiveError('écriture impossible : ' + str(error)) from error
    finally:
        if temp is not None:
            try: os.unlink(temp, dir_fd=fd)
            except OSError: pass
        os.close(fd)

def read_archive(mount, name, *, enabled=False):
    if not isinstance(name,str) or len(name)!=len(PREFIX)+64+len('.json.gz') or not name.startswith(PREFIX) or not name.endswith('.json.gz') or any(c not in '0123456789abcdef' for c in name[len(PREFIX):-len('.json.gz')]):
        raise ArchiveError('nom d’archive invalide')
    p, fd = _mount(mount, enabled)
    try:
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
        with os.fdopen(source, 'rb') as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ARCHIVE:
                raise ArchiveError('taille ou type invalide')
            with gzip.GzipFile(fileobj=f, mode='rb') as gz:
                raw = gz.read(MAX_INPUT * 2)
                if gz.read(1): raise ArchiveError('archive décompressée trop volumineuse')
        env = json.loads(raw)
        if set(env) != {'schema','sha256','size','data'} or env['schema'] != 1:
            raise ArchiveError('manifeste invalide')
        payload = base64.b64decode(env['data'], validate=True)
        digest = hashlib.sha256(payload).hexdigest()
        if len(payload)>MAX_INPUT or len(payload)!=env['size'] or digest!=env['sha256'] or name!=PREFIX+digest+'.json.gz':
            raise ArchiveError('intégrité invalide')
        return payload
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise ArchiveError('lecture ou intégrité impossible : '+str(error)) from error
    finally:
        os.close(fd)
