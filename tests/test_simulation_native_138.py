import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from haos_diagnostic.app.simulation import archive, native, worker

def producer(path):
    db=sqlite3.connect(path);db.execute('PRAGMA journal_mode=WAL');db.executescript('CREATE TABLE sample(t INTEGER PRIMARY KEY,v TEXT NOT NULL); CREATE TABLE trace_v2(session INTEGER,seq INTEGER,t INTEGER,v TEXT,PRIMARY KEY(session,seq)); CREATE TABLE frozen_summaries_v1(day TEXT PRIMARY KEY,v TEXT NOT NULL); CREATE TABLE outbox(t INTEGER PRIMARY KEY,j BLOB,c BLOB);')
    db.executemany('INSERT INTO sample VALUES(?,?)',[(1000,'{"fake":1}'),(1010,'{"fake":2}'),(1040,'{"fake":3}')]);db.execute('INSERT INTO trace_v2 VALUES(1,1,1000,?)',('{"fake":true}',));db.execute('INSERT INTO frozen_summaries_v1 VALUES(?,?)',('2027-01-01','{"fake":true}'));db.execute('INSERT INTO outbox VALUES(1,?,?)',(b'not exported',b'not exported'));db.commit();return db
class NativeTests(unittest.TestCase):
    def setUp(self):
        self.mountfd=patch.object(archive,'_validate_mountfd',return_value=None);self.mountfd.start();self.addCleanup(self.mountfd.stop)
        self.vfat=patch.object(archive,'_vfat_mount',return_value=True);self.vfat.start();self.addCleanup(self.vfat.stop)
        self.identity=patch.object(archive,'_verify_identity',return_value=None);self.identity.start();self.addCleanup(self.identity.stop)
    def test_snapshot_wal_and_source_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite';db=producer(path)
            try:
                before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (path,Path(str(path)+'-wal'))}
                snap=native.snapshot(path);after={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (path,Path(str(path)+'-wal'))}
                self.assertEqual(before,after);self.assertEqual(snap['rows'],5);self.assertEqual(snap['sample_gaps'],1);self.assertEqual(set(snap['groups']),{'sample','trace_v2','frozen_summaries_v1'})
                self.assertNotIn(b'not exported',native.records(snap,'queue','sample',next(iter(snap['groups']['sample']))))
            finally:db.close()
    def test_absent_sidecars_busy_bounds_and_symlinks(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite'
            with self.assertRaises(native.NativeError):native.snapshot(path)
            db=producer(path)
            try:
                with patch.object(native,'MAX_ROWS',1):
                    with self.assertRaises(native.NativeError):native.snapshot(path)
                with patch.object(native.sqlite3,'connect',side_effect=sqlite3.OperationalError('busy')):
                    with self.assertRaises(native.NativeError):native.snapshot(path)
                alias=Path(t)/'alias';os.symlink(path,alias)
                with self.assertRaises(native.NativeError):native.snapshot(alias)
            finally:db.close()
    def test_incomplete_sidecar_and_schema_are_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite';db=producer(path);db.close();Path(str(path)+'-wal').write_bytes(b'fake')
            with self.assertRaises(native.NativeError):native.snapshot(path)
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite';db=sqlite3.connect(path);db.execute('CREATE TABLE sample(t INTEGER,v TEXT)');db.commit();db.close()
            with self.assertRaises(native.NativeError):native.snapshot(path)
    def test_trace_sequence_gap_is_reported(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite';db=producer(path)
            try:
                db.execute('INSERT INTO trace_v2 VALUES(1,3,1010,?)',('{"fake":true}',));db.commit();self.assertTrue(native.snapshot(path)['trace_gap'])
            finally: db.close()
    def test_idle_read_creates_no_sidecars(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'queue.sqlite';db=producer(path);db.close();before=sorted(os.listdir(t));self.assertEqual(before,['queue.sqlite'])
            snap=native.snapshot(path);self.assertEqual(snap['rows'],5);self.assertEqual(sorted(os.listdir(t)),before)
    def test_bounded_resume_and_interruption_warning(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            path=Path(t)/'queue.sqlite';db=producer(path);(Path(m)/'surplus-pv-archives').mkdir()
            try:
                db.executemany('INSERT INTO sample VALUES(?,?)',[(6000+i*600,'{"fake":1}') for i in range(55)]);db.commit()
                now=datetime.fromtimestamp(40000,timezone.utc)
                with patch.dict(native.SOURCES,{'queue':path}):
                    first=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',now);self.assertTrue(first['bounded']);self.assertTrue(first['baseline_unknown'])
                    second=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',now);self.assertFalse(second['bounded']);self.assertGreater(second['copied'],0)
                    later=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',datetime.fromtimestamp(43700,timezone.utc));self.assertTrue(later['gap_trace_possible'])
            finally:db.close()
    def test_once_native_opt_in(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            root=Path(t);path=root/'queue.sqlite';db=producer(path);(Path(m)/'surplus-pv-archives').mkdir()
            try:
                config={'enabled':True,'bkw_enabled':False,'archive_enabled':True,'native_source':'queue','usb_mount':m,'usb_mount_verified':True,'usb_device_id':Path(m).stat().st_dev};(root/'worker.json').write_text(json.dumps(config))
                with patch.dict(native.SOURCES,{'queue':path}), patch.object(worker,'USB_MOUNT',Path(m)):r=worker.once(t,now=datetime.fromtimestamp(1100,timezone.utc))
                self.assertEqual(r['native']['status'],'ok');self.assertTrue(r['native']['baseline_unknown']);worker.write_status(t,r);self.assertEqual(worker.read_status(t)['native']['rows'],5)
            finally:db.close()
    def test_archive_dedup_restart_and_unknown_coverage(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            path=Path(t)/'queue.sqlite';db=producer(path);(Path(m)/'surplus-pv-archives').mkdir()
            try:
                now=datetime.fromtimestamp(1100,timezone.utc)
                with patch.dict(native.SOURCES,{'queue':path}):
                    a=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',now);self.assertTrue(a['baseline_unknown']);self.assertTrue(a['gap_sample_possible']);self.assertFalse(a['gap_trace_possible']);self.assertEqual(a['rows'],5);self.assertGreater(a['copied'],0)
                    files=list((Path(m)/'surplus-pv-archives').iterdir());records=[json.loads(archive.read_archive(m,x.name,enabled=True)) for x in files];self.assertEqual({x['table'] for x in records},{'sample','trace_v2','frozen_summaries_v1'});self.assertEqual(sum(len(x['rows']) for x in records),5);count=len(files);b=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',now);self.assertEqual(b['copied'],0);self.assertEqual(len(list((Path(m)/'surplus-pv-archives').iterdir())),count)
                    db.execute('INSERT INTO trace_v2 VALUES(1,2,1005,?)',('{"late":true}',));db.commit();c=worker.archive_native(t,m,Path(m).stat().st_dev,'queue',now);self.assertGreaterEqual(c['copied'],1)
            finally:db.close()
if __name__=='__main__':unittest.main()
