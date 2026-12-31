import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from datetime import date,datetime,timedelta,timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from haos_diagnostic.app.diagnostic_server import handler_factory
from haos_diagnostic.app.simulation import archive,real_data,worker
from tests.test_simulation_worker_138 import payload

class RealReplayTests(unittest.TestCase):
 def test_verified_archive_readonly_and_gap(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
   dest=Path(m)/'surplus-pv-archives';dest.mkdir();start=datetime(2026,3,28,23,0,tzinfo=timezone.utc);rows=[]
   for i in range(91):
    d=start+timedelta(seconds=i*10);stamp=d.isoformat().replace('+00:00','Z');row={'sample_at':stamp,'available':True,'grid_net_w':-500,'grid_age_s':0,'grid_coverage':'TWO_RECENT','pv_ac_w':1000,'pv_at':stamp,'boiler_c':48}
    rows.append({'t':int(d.timestamp()),'v':json.dumps(row)})
   record={'schema':1,'kind':'spv-native','source':'queue','table':'sample','rows':rows};archive.write_archive(m,json.dumps(record).encode(),enabled=True)
   worker.write_cache(t,payload(datetime(2026,3,29).date()),datetime(2026,3,29,12,tzinfo=timezone.utc));before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.iterdir()};out=real_data.read(Path(m),Path(t));after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.iterdir()}
   self.assertEqual(before,after);self.assertEqual(out['source'],'queue');self.assertEqual(len(out['slots']),1);self.assertAlmostEqual(out['slots'][0]['pv_kwh'],.25);self.assertAlmostEqual(out['slots'][0]['export_kwh'],.125);self.assertEqual(out['tariffs']['days'][0]['expected'],92);self.assertEqual(out['boiler_temperature']['measured_c'],48)
   selected=real_data.read(Path(m),Path(t),day=date(2026,3,29),offset=0,limit=1);self.assertEqual(selected['slots'][0]['start_utc'],'2026-03-28T23:00:00Z');self.assertEqual(selected['tariffs']['days'][0]['expected'],92)
   with patch.object(real_data,'DEADLINE',-1):
    with self.assertRaises(real_data.ReplayError):real_data.read(Path(m),Path(t))
   with tempfile.TemporaryDirectory() as empty:
    tariff={'schema':1,'kind':'bkw-history','data':{'day':'2026-03-29','retrieved_at':'2026-03-29T12:00:00+00:00','payload':payload(datetime(2026,3,29).date())}}
    archive.write_archive(m,json.dumps(tariff).encode(),enabled=True)
    usb=real_data.read(Path(m),Path(empty));self.assertEqual(usb['tariffs']['days'][0]['expected'],92);self.assertEqual(len(usb['tariffs']['slots']),92)
   row=json.loads(rows[1]['v']);row['grid_net_w']=200;conflict={'schema':1,'kind':'spv-native','source':'queue','table':'sample','rows':[{'t':rows[1]['t'],'v':json.dumps(row)}]};archive.write_archive(m,json.dumps(conflict).encode(),enabled=True)
   with self.assertRaises(real_data.ReplayError):real_data.read(Path(m),Path(t))
 def test_combined_native_pages_preserve_quarter(self):
  with tempfile.TemporaryDirectory() as m, tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
   (Path(m)/'surplus-pv-archives').mkdir();start=datetime(2026,4,1,tzinfo=timezone.utc);rows=[]
   for i in range(91):
    at=start+timedelta(seconds=i*10);stamp=at.isoformat().replace('+00:00','Z');row={'sample_at':stamp,'available':True,'grid_net_w':-500,'grid_age_s':0,'grid_coverage':'TWO_RECENT','pv_ac_w':1000,'pv_at':stamp,'boiler_requested_w':600};rows.append({'t':int(at.timestamp()),'v':json.dumps(row)})
   for subset in (rows[:46],rows[45:]):archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':'sample','rows':subset}).encode(),enabled=True)
   if True:
    full=real_data.read(Path(m),Path(t),day=date(2026,4,1),combine=True);self.assertFalse(full['page']['partial']);self.assertAlmostEqual(full['slots'][0]['pv_kwh'],.25);self.assertAlmostEqual(full['slots'][0]['boiler_kwh'],.15)
    page=real_data.read(Path(m),Path(t),day=date(2026,4,1),limit=1);self.assertIsNone(page['slots'][0]['pv_kwh'])
 def test_routes_and_unavailable(self):
  class Handler(handler_factory(SimpleNamespace(weather_toggle_token='fake'))):
   def log_message(self,*a):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with patch.object(real_data,'read',side_effect=OSError('not mounted')):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/api/simulation/real');r=c.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['status'],'unavailable')
    c.request('GET','/simulation-real.js');r=c.getresponse();self.assertEqual(r.status,200);self.assertIn(b'evaluate',r.read());c.close()
   with patch.object(real_data,'read',return_value={'status':'ok','slots':[]}) as replay:
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/api/simulation/real?day=2026-04-01&offset=256&limit=128');r=c.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['status'],'ok');replay.assert_called_once_with(day=date(2026,4,1),offset=256,limit=128);c.close()
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()

class TraceJoinTests(unittest.TestCase):
 def test_pv_only_from_fresh_qualified_trace(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
   (Path(m)/'surplus-pv-archives').mkdir();start=datetime(2026,4,1,0,tzinfo=timezone.utc);samples=[];traces=[]
   for i in range(91):
    d=start+timedelta(seconds=i*10);stamp=d.isoformat().replace('+00:00','Z');sample={'sample_at':stamp,'available':True,'grid_net_w':-500,'grid_age_s':0,'grid_coverage':'TWO_RECENT','pv_ac_w':None,'pv_at':None};event={'at':stamp,'pv_at':stamp,'pv_w':1000,'pv_state':'OK'}
    samples.append({'t':int(d.timestamp()),'v':json.dumps(sample)});traces.append({'t':int(d.timestamp()),'session':1,'seq':i,'v':json.dumps(event)})
   for table,rows in [('sample',samples),('trace_v2',traces)]: archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':table,'rows':rows}).encode(),enabled=True)
   result=real_data.read(Path(m),Path(t));self.assertEqual(result['pv_from_trace'],91);self.assertAlmostEqual(result['slots'][0]['pv_kwh'],.25)

   with tempfile.TemporaryDirectory() as m2,patch.object(archive,'ALLOWED_MOUNT',Path(m2)):
    (Path(m2)/'surplus-pv-archives').mkdir()
    bad=[dict(x) for x in traces]
    for i in (20,21,22):
     event=json.loads(bad[i]['v']);event['pv_state']='STALE';bad[i]['v']=json.dumps(event)
    for table,rows in [('sample',samples),('trace_v2',bad)]:archive.write_archive(m2,json.dumps({'kind':'spv-native','source':'queue','table':table,'rows':rows}).encode(),enabled=True)
    stale=real_data.read(Path(m2),Path(t));self.assertIsNone(stale['slots'][0]['pv_kwh']);self.assertLess(stale['pv_from_trace'],91)


class CounterJoinTests(unittest.TestCase):
 def test_pv_counter_exact_boundaries_and_rejection(self):
  start=datetime(2026,4,1,0,tzinfo=timezone.utc);samples=[]
  for i in range(91):
   dt=start+timedelta(seconds=i*10);stamp=dt.isoformat().replace('+00:00','Z');row={'sample_at':stamp,'available':True,'grid_net_w':-500,'grid_age_s':0,'grid_coverage':'TWO_RECENT','pv_ac_w':None,'pv_at':None};samples.append({'t':int(dt.timestamp()),'v':json.dumps(row)})
  cases=[('valid',[(0,100),(900,100.25)],[1,1],.25),('reset',[(0,100),(450,1),(900,101)],[1,1,1],None),('missing',[(0,100),(899,100.25)],[1,1],None),('decreasing',[(0,100),(900,99)],[1,1],None),('source-change',[(0,100),(900,100.25)],[1,2],None)]
  for label,entries,identities,expected in cases:
   with self.subTest(label=label),tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
    (Path(m)/'surplus-pv-archives').mkdir();archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':'sample','rows':samples}).encode(),enabled=True)
    for (offset,value),inode in zip(entries,identities):
     dt=start+timedelta(seconds=offset);stamp=dt.isoformat();event={'at':stamp,'pv_total_at':stamp,'pv_total_kwh':value};row={'t':int(dt.timestamp()),'session':1,'seq':offset,'v':json.dumps(event)};doc={'kind':'spv-native','source':'queue','source_dev':1,'source_ino':inode,'table':'trace_v2','rows':[row]};archive.write_archive(m,json.dumps(doc).encode(),enabled=True)
    out=real_data.read(Path(m),Path(t));self.assertEqual(out['slots'][0]['pv_kwh'],expected);self.assertEqual(out['pv_counter_quarters'],int(expected is not None))

class ArchivePagingTests(unittest.TestCase):
 def test_recent_day_amid_many_archives_and_readonly_paging(self):
  import os
  from datetime import date
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
   dest=Path(m)/'surplus-pv-archives';dest.mkdir()
   import base64,gzip
   old_start=datetime(2025,1,1,tzinfo=timezone.utc)
   for i in range(1100):
    old_rows=[]
    for j in range(60):
     dt=old_start+timedelta(seconds=(i*60+j)*10);stamp=dt.isoformat().replace('+00:00','Z');old_rows.append({'t':int(dt.timestamp()),'v':json.dumps({'sample_at':stamp,'available':False})})
    raw=json.dumps({'kind':'spv-native','source':'queue','source_ino':i,'table':'sample','rows':old_rows}).encode();digest=hashlib.sha256(raw).hexdigest();envelope=json.dumps({'schema':1,'sha256':digest,'size':len(raw),'data':base64.b64encode(raw).decode('ascii')}).encode();f=dest/('spv138-'+digest+'.json.gz');f.write_bytes(gzip.compress(envelope,mtime=0));os.utime(f,(1,1))
   start=datetime(2026,4,1,0,tzinfo=timezone.utc);rows=[]
   for i in range(91):
    d=start+timedelta(seconds=i*10);stamp=d.isoformat().replace('+00:00','Z');row={'sample_at':stamp,'available':True,'grid_net_w':1000,'grid_age_s':0,'grid_coverage':'TWO_RECENT','pv_ac_w':None,'pv_at':None};rows.append({'t':int(d.timestamp()),'v':json.dumps(row)})
   name=archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':'sample','rows':rows}).encode(),enabled=True);before=(dest/name).read_bytes()
   result=real_data.read(Path(m),Path(t),day=date(2026,4,1),offset=0,limit=1)
   self.assertEqual(result['status'],'ok');self.assertEqual(result['page']['total'],1101);self.assertEqual(result['page']['next_offset'],1);self.assertTrue(result['page']['partial']);self.assertEqual(result['slots'][0]['import_kwh'],.25);self.assertIsNone(result['slots'][0]['pv_kwh']);self.assertEqual((dest/name).read_bytes(),before)
   miss=real_data.read(Path(m),Path(t),day=date(2026,3,30),offset=0,limit=1);self.assertEqual(miss['status'],'unavailable');self.assertEqual(miss['page']['next_offset'],1)
   with self.assertRaises(real_data.ReplayError):real_data.read(Path(m),Path(t),day=date(2026,4,1),offset=0,limit=513)
