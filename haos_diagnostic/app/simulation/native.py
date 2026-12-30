"""Bounded, read-only snapshots of the existing telemetry companion database."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
from urllib.parse import quote

SOURCES={'queue':Path('/data/surplus_pv_telemetry/queue.sqlite'),
         'preview':Path('/data/surplus_pv_telemetry/preview.sqlite')}
MAX_BYTES=16*1024*1024
MAX_ROWS=21000
MAX_VALUE=65536
DEADLINE=2.0

class NativeError(ValueError): pass

def snapshot(path):
    p=Path(path)
    if not p.is_absolute() or str(p.resolve())!=str(p) or p.is_symlink(): raise NativeError('source invalide')
    # When idle, immutable avoids SQLite creating WAL/SHM files; reject any concurrent change.
    # With both active sidecars, use the normal read-only WAL snapshot (shared reader locks).
    wal=Path(str(p)+'-wal');shm=Path(str(p)+'-shm')
    try:
        original=os.lstat(p)
        if not stat.S_ISREG(original.st_mode): raise NativeError('source invalide')
        present=[os.path.lexists(x) for x in (wal,shm)]
        if present[0]!=present[1]: raise NativeError('WAL incomplet')
        for file in (wal,shm) if all(present) else ():
            if not stat.S_ISREG(os.lstat(file).st_mode): raise NativeError('WAL invalide')
        immutable=not any(present)
        uri='file:'+quote(str(p),safe='/')+'?mode=ro'+('&immutable=1' if immutable else '')
        db=sqlite3.connect(uri,uri=True,timeout=.1)
    except OSError as e: raise NativeError('source ou WAL indisponible') from e
    except sqlite3.Error as e: raise NativeError('ouverture SQLite impossible') from e
    started=time.monotonic();count=0;size=0;groups={'sample':{},'trace_v2':{},'frozen_summaries_v1':{}};sample_times=[];trace_sequences={}
    try:
        db.execute('PRAGMA query_only=ON');db.set_progress_handler(lambda: int(time.monotonic()-started>DEADLINE),1000);db.execute('BEGIN')
        schemas={'sample':['t','v'],'trace_v2':['session','seq','t','v'],'frozen_summaries_v1':['day','v']}
        for table,cols in schemas.items():
            actual=[r[1] for r in db.execute('PRAGMA table_info('+table+')')]
            if actual!=cols: raise NativeError('schéma de télémétrie non reconnu')
        queries=[('trace_v2','SELECT session,seq,t,v FROM trace_v2 ORDER BY t,session,seq'),('frozen_summaries_v1','SELECT day,v FROM frozen_summaries_v1 ORDER BY day'),('sample','SELECT t,v FROM sample ORDER BY t')]
        for table,query in queries:
            for row in db.execute(query):
                count+=1
                if count>MAX_ROWS or time.monotonic()-started>DEADLINE: raise NativeError('instantané trop volumineux ou trop lent')
                v=row[-1]
                if not isinstance(v,str) or len(v.encode('utf-8'))>MAX_VALUE: raise NativeError('enregistrement invalide ou trop volumineux')
                size+=len(v.encode('utf-8'))+128
                if size>MAX_BYTES: raise NativeError('instantané trop volumineux')
                if table=='sample':
                    if type(row[0]) is not int: raise NativeError('date sample invalide')
                    key=str(row[0]//600*600);record={'t':row[0],'v':v};sample_times.append(row[0])
                elif table=='trace_v2':
                    if any(type(x) is not int for x in row[:3]): raise NativeError('trace invalide')
                    key=str(row[2]//600*600);record={'session':row[0],'seq':row[1],'t':row[2],'v':v};trace_sequences.setdefault(row[0],[]).append(row[1])
                else:
                    if not isinstance(row[0],str) or len(row[0])!=10: raise NativeError('date figée invalide')
                    key=row[0];record={'day':row[0],'v':v}
                groups[table].setdefault(key,[]).append(record)
        db.execute('COMMIT')
        current=os.lstat(p)
        if (original.st_dev,original.st_ino)!=(current.st_dev,current.st_ino): raise NativeError('source remplacée pendant lecture')
        if immutable and ((original.st_size,original.st_mtime_ns)!=(current.st_size,current.st_mtime_ns) or os.path.lexists(wal) or os.path.lexists(shm)): raise NativeError('source modifiée pendant lecture')
        gaps=sum(b-a>10 for a,b in zip(sample_times,sample_times[1:]))
        trace_gap=sum(len(v) for v in trace_sequences.values())>=3600 or any(any(b-a>1 for a,b in zip(sorted(v),sorted(v)[1:])) for v in trace_sequences.values())
        return {'trace_gap':trace_gap,'source_dev':original.st_dev,'source_ino':original.st_ino,'groups':groups,'sample_first':sample_times[0] if sample_times else None,'sample_last':sample_times[-1] if sample_times else None,'sample_gaps':gaps,'rows':count}
    except sqlite3.Error as e: raise NativeError('lecture SQLite indisponible ou occupée') from e
    finally: db.close()

def records(snapshot,source,table,key):
    # Stable bytes across repeated snapshots. Values remain opaque JSON strings.
    document={'schema':1,'kind':'spv-native','source':source,'source_dev':snapshot['source_dev'],'source_ino':snapshot['source_ino'],'table':table,'bucket':key,'rows':snapshot['groups'][table][key]}
    return json.dumps(document,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
