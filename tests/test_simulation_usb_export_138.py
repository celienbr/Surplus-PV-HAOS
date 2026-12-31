import base64
import gzip
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from haos_diagnostic.app.simulation import archive,usb_export
from haos_diagnostic.app.telemetry_transport import PublishError,REPO,Publisher, Batch
from haos_diagnostic.app import telemetry_transport
from haos_diagnostic.app import telemetry_export

class FakePublisher:
 def __init__(self,fail=False):self.documents=[];self.fail=fail
 def publish(self,batch,*,usb_document=None):
  self.documents.append(usb_document)
  if self.fail:self.fail=False;raise PublishError('github_temporary_503',True)
  return 'a'*40
class FakeLocal:
 def __init__(self):self.pending=True
 def oldest(self):return (1798704000,b'{}',b'row\n') if self.pending else None
 def acknowledge(self,t):self.pending=False
class FakeStop:
 def is_set(self):return False
 def wait(self,t):pass

def native(table,rows):return json.dumps({'schema':1,'kind':'spv-native','source':'queue','source_dev':123456,'source_ino':789123,'table':table,'rows':rows,'support_secret':'PRIVATE-SUPPORT-ID'}).encode()
class UsbTransferTests(unittest.TestCase):
 def setUp(self):
  self.mountfd=patch.object(archive,'_validate_mountfd');self.mountfd.start();self.addCleanup(self.mountfd.stop)
  self.vfat=patch.object(archive,'_vfat_mount',return_value=True);self.vfat.start();self.addCleanup(self.vfat.stop)
  self.identity=patch.object(archive,'_verify_identity');self.identity.start();self.addCleanup(self.identity.stop)
 def test_roundtrip_retry_privacy_and_no_source_mutation(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0),patch.object(usb_export,'bkw_metadata',return_value={'status':'unavailable','bkw':'unavailable','bkw_reason':'dns_error'}):
   dest=Path(m)/'surplus-pv-archives';dest.mkdir();now=datetime(2026,12,31,8,tzinfo=timezone.utc);at='2026-12-31T07:00:00Z';tick=int(datetime.fromisoformat(at.replace('Z','+00:00')).timestamp());secret='github_pat_'+'x'*40
   sample={'sample_at':at,'available':True,'grid_net_w':250,'grid_coverage':'TWO_RECENT','secret':secret};trace={'session':1,'seq':2,'at':at,'pv_w':123,'pv_state':'OK','private':secret};frozen={'state':'FROZEN','local_day':'2026-12-31','total_wh':42,'private':secret}
   records=[native('sample',[{'t':tick,'v':json.dumps(sample)}]),native('trace_v2',[{'t':tick,'session':1,'seq':2,'v':json.dumps(trace)}]),native('frozen_summaries_v1',[{'day':'2026-12-31','v':json.dumps(frozen)}]),json.dumps({'kind':'bkw','price_sentinel':987654321}).encode(),json.dumps({'kind':'foreign','secret':secret}).encode()]
   for i,record in enumerate(records):
    name=archive.write_archive(m,record,enabled=True);os.utime(dest/name,(now.timestamp()-120+i,now.timestamp()-120+i))
   before={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in dest.iterdir()};publisher=FakePublisher(fail=True);local=FakeLocal()
   result=usb_export.prepare(Path(t),Path(m),now=now);self.assertEqual(result['status'],'pending');self.assertEqual(result['files'],3);self.assertEqual(result['skipped'],2)
   pending=(Path(t)/usb_export.PENDING).read_bytes()
   telemetry_export.outbox(local,publisher,FakeStop(),once=True,usb_data=Path(t));self.assertTrue(local.pending);self.assertEqual((Path(t)/usb_export.PENDING).read_bytes(),pending)
   with patch.object(archive.os.path,'ismount',return_value=False):telemetry_export.outbox(local,publisher,FakeStop(),once=True,usb_data=Path(t))
   self.assertFalse(local.pending);self.assertEqual(publisher.documents[0],publisher.documents[1]);self.assertFalse((Path(t)/usb_export.PENDING).exists())
   usb_export._unpack_verified(publisher.documents[1]);envelope=json.loads(publisher.documents[1]);decoded=gzip.decompress(base64.b64decode(envelope['data']));self.assertEqual(hashlib.sha256(decoded).hexdigest(),envelope['sha256']);self.assertEqual(len(decoded),envelope['size']);raw=decoded.decode();self.assertNotIn(secret,raw);self.assertNotIn('PRIVATE-SUPPORT-ID',raw);self.assertNotIn('source_dev',raw);self.assertNotIn('987654321',raw);doc=json.loads(raw);self.assertEqual({x['table'] for x in doc['archives']},{'sample','trace_v2','frozen_summaries_v1'});self.assertTrue(all(len(x['archive_id'])==64 for x in doc['archives']));self.assertEqual(doc['bkw']['bkw_reason'],'dns_error');self.assertTrue(all(x['omitted_fields']>=1 for x in doc['archives']))
   self.assertEqual({x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in dest.iterdir()},before);self.assertEqual(usb_export.prepare(Path(t),Path(m),now=now+timedelta(hours=1))['status'],'empty')
 def test_reconciliation_late_archives_restart_and_saturation(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0),patch.object(usb_export,'bkw_metadata',return_value={'status':'unavailable'}):
   dest=Path(m)/'surplus-pv-archives';dest.mkdir();now=datetime(2026,12,31,8,tzinfo=timezone.utc);tick=int(now.timestamp())
   def add(i,mt):
    stamp=datetime.fromtimestamp(tick+i,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ');raw=native('sample',[{'t':tick+i,'v':json.dumps({'sample_at':stamp,'available':True,'grid_net_w':i})}]);name=archive.write_archive(m,raw,enabled=True);os.utime(dest/name,(mt,mt));return name
   names=[add(i,now.timestamp()-100+i) for i in range(30)];p=FakePublisher(fail=True);local=telemetry_export.Local(Path(t)/'queue.sqlite')
   with local.connect() as db:db.executemany('INSERT INTO outbox VALUES (?,?,?)',[(tick+i,b'{}',b'row\n') for i in range(48)])
   def queued():
    with local.connect() as db:return db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]
   first=usb_export.prepare(Path(t),Path(m),now=now);self.assertEqual(first['files'],24);self.assertEqual(first['remaining'],6)
   telemetry_export.outbox(local,p,FakeStop(),once=True,usb_data=Path(t));first_doc=p.documents[0];self.assertEqual(queued(),48)
   # A new archive arrives with an older mtime while the GitHub batch is pending.
   late=add(99,now.timestamp()-100000);self.assertEqual(usb_export.prepare(Path(t),Path(m),now=now)['status'],'pending')
   telemetry_export.outbox(local,p,FakeStop(),once=True,usb_data=Path(t));self.assertEqual(p.documents[1],first_doc);self.assertEqual(queued(),47)
   second=usb_export.prepare(Path(t),Path(m),now=now);self.assertEqual(second['files'],7)
   unlink=os.unlink
   def interrupted(path,*args,**kwargs):
    if path==usb_export.PENDING:raise OSError('simulated power loss')
    return unlink(path,*args,**kwargs)
   with patch.object(usb_export.os,'unlink',side_effect=interrupted):telemetry_export.outbox(local,p,FakeStop(),once=True,usb_data=Path(t))
   self.assertTrue((Path(t)/usb_export.PENDING).exists());self.assertEqual(usb_export.prepare(Path(t),Path(m),now=now)['status'],'recovered')
   state=json.loads((Path(t)/usb_export.LEDGER).read_text());self.assertEqual(len(state['entries']),31);self.assertIn(late,state['entries']);self.assertTrue(all(state['entries'][name]=='sent' for name in names+[late]));self.assertEqual(usb_export.prepare(Path(t),Path(m),now=now)['status'],'empty')
 def test_invalid_and_unknown_are_counted(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0),patch.object(usb_export,'bkw_metadata',return_value={'status':'unavailable'}):
   (Path(m)/'surplus-pv-archives').mkdir();now=datetime(2026,12,31,8,tzinfo=timezone.utc);tick=int(now.timestamp());at=now.strftime('%Y-%m-%dT%H:%M:%SZ')
   archive.write_archive(m,b'{invalid',enabled=True);archive.write_archive(m,native('sample',[{'t':tick,'v':json.dumps({'sample_at':at,'available':True,'unknown_private':'no-export'})}]),enabled=True)
   result=usb_export.prepare(Path(t),Path(m),now=now);self.assertEqual(result['invalid'],1);p=FakePublisher();telemetry_export.outbox(FakeLocal(),p,FakeStop(),once=True,usb_data=Path(t));state=json.loads((Path(t)/usb_export.LEDGER).read_text());self.assertIn('sent_omitted',state['entries'].values());self.assertNotIn(b'no-export',usb_export._unpack_verified(p.documents[0])[1])
 def test_producer_field_inventory_roundtrip(self):
  now=datetime(2026,12,31,8,tzinfo=timezone.utc);tick=int(now.timestamp());sample=telemetry_export.reg({},tick)
  self.assertLessEqual(set(sample),set(telemetry_export.CSV))
  result=usb_export.project(native('sample',[{'t':tick,'v':json.dumps(sample)}]));self.assertEqual(result['rows'][0]['sample'],sample);self.assertEqual(result['omitted_fields'],0)
  trace=next(telemetry_export.trace_rows({'decision_trace_v2':[{'session':1,'seq':1,'at':now.isoformat(),'net_w':123,'pv_w':456,'coverage':'TWO_RECENT'}]}))
  result=usb_export.project(native('trace_v2',[{'t':tick,'session':1,'seq':1,'v':json.dumps(trace)}]));self.assertEqual(result['rows'][0]['trace'],trace);self.assertEqual(result['omitted_fields'],0)
  summary={'state':'FROZEN','local_day':'2026-12-31','captured_at':'2026-12-31T08:00:00Z','total_wh':12,'solar_wh':8,'grid_wh':2,'unattributed_wh':2,'grid_convention_wh':0,'uncovered_wh':None,'reason_aggregates':{'scope':'QUALIFIED_ONLY','qualified_strict':{'wh':10,'seconds':60},'qualified_pv_missing_convention':{'wh':0,'seconds':0}},'qualified_intervals':{'seconds':60,'solar_wh':8,'grid_wh':2,'convention_wh':0,'strict_wh':10,'strict_seconds':60,'convention_seconds':0,'qualified_unattributed_wh':2,'qualified_unattributed_seconds':5,'examples':[{'start':'2026-12-31T07:59:00Z','end':'2026-12-31T08:00:00Z','solar_wh':8,'grid_wh':2,'convention':False}]},'unattributed_reasons':{'scope':'COUNTED_UNATTRIBUTED_ONLY','counted_unattributed_wh':2,'qualified_inputs_remainder_wh':2,'qualified_remainder_interval_seconds':5,'duration_semantics':'INTERVALS_WITH_REMAINDER_NOT_ADDITIVE','reason_not_determined_wh':0},'estimated_origin':{'identity':{'day':'2026-12-31','status':'FROZEN','cutoff':'2026-12-31T08:00:00Z','known_by':None},'boiler_kwh':.01,'grid_kwh':.002,'total_kwh':.012,'grid_fallback_kwh':0,'surplus_convention_kwh':0,'grid_reclassified_kwh':0,'unattributed_before_estimation_kwh':0}}
  result=usb_export.project(native('frozen_summaries_v1',[{'day':'2026-12-31','v':json.dumps(summary)}]));self.assertEqual(result['rows'][0]['summary'],summary);self.assertEqual(result['omitted_fields'],0)
 def test_oversize_is_not_marked_delivered_and_can_retry(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0),patch.object(usb_export,'bkw_metadata',return_value={'status':'unavailable'}):
   (Path(m)/'surplus-pv-archives').mkdir();now=datetime(2026,12,31,8,tzinfo=timezone.utc);tick=int(now.timestamp());at=now.strftime('%Y-%m-%dT%H:%M:%SZ');name=archive.write_archive(m,native('sample',[{'t':tick,'v':json.dumps({'sample_at':at,'available':True})}]),enabled=True)
   with patch.object(usb_export,'MAX_PAYLOAD',100):
    with self.assertRaisesRegex(usb_export.TransferError,'oversize_pending'):usb_export.prepare(Path(t),Path(m),now=now)
   self.assertFalse((Path(t)/usb_export.LEDGER).exists());self.assertEqual(usb_export.prepare(Path(t),Path(m),now=now)['status'],'pending');publisher=FakePublisher();telemetry_export.outbox(FakeLocal(),publisher,FakeStop(),once=True,usb_data=Path(t));state=json.loads((Path(t)/usb_export.LEDGER).read_text());self.assertEqual(state['entries'][name],'sent')
 def test_malformed_and_only_allowlisted(self):
  self.assertIsNone(usb_export.project(json.dumps({'kind':'bkw','prices':[123]}).encode()))
  with self.assertRaises(usb_export.TransferError):usb_export.project(b'{')
  with self.assertRaises(usb_export.TransferError):usb_export.project(native('sample',[{'t':1,'v':'{'}]))
  with self.assertRaises(usb_export.TransferError):usb_export.project(native('alien',[]))
 def test_daily_limit_without_network(self):
  with tempfile.TemporaryDirectory() as t:
   now=datetime(2026,12,31,8,tzinfo=timezone.utc);(Path(t)/usb_export.STATE).write_text(json.dumps({'schema':1,'cursor':None,'day':now.date().isoformat(),'count':24,'last_success':None,'skipped':0}));self.assertEqual(usb_export.prepare(Path(t),now=now)['status'],'daily_limit')
 def test_thread_entry_and_status(self):
  class Stop:
   def __init__(self):self.done=False
   def is_set(self):return self.done
   def wait(self,_):self.done=True
  with tempfile.TemporaryDirectory() as t,patch.object(usb_export,'prepare',return_value={'status':'ok','count':1,'files':1,'skipped':0,'last_success':'2026-12-31T08:00:00Z'}) as run:
   usb_export.loop(Path(t),Stop());self.assertEqual(run.call_count,1);self.assertEqual(usb_export.status(Path(t))['status'],'ok')

class DiagnosticTests(unittest.TestCase):
 def test_catalog_saturation_visible_without_private_details(self):
  class Stop:
   def __init__(self):self.done=False
   def is_set(self):return self.done
   def wait(self,_):self.done=True
  with tempfile.TemporaryDirectory() as t,patch.object(usb_export,'prepare',side_effect=usb_export.TransferError('catalog_limit')):
   usb_export.loop(Path(t),Stop());self.assertEqual(usb_export.status(Path(t))['status'],'catalog_limit')

class OutboxIsolationTests(unittest.TestCase):
 def test_bad_pending_does_not_block_existing_export(self):
  with tempfile.TemporaryDirectory() as t:
   (Path(t)/usb_export.PENDING).write_text('{malformed')
   p=FakePublisher();local=FakeLocal();telemetry_export.outbox(local,p,FakeStop(),once=True,usb_data=Path(t))
   self.assertFalse(local.pending);self.assertEqual(p.documents,[None])
 def test_opt_out_never_reads_pending(self):
  with patch.object(usb_export,'pending_payload',side_effect=AssertionError('unexpected')):
   p=FakePublisher();local=FakeLocal();telemetry_export.outbox(local,p,FakeStop(),once=True)
   self.assertEqual(p.documents,[None])
class TransportIntegrationTests(unittest.TestCase):
 def test_existing_commit_contains_validated_archive_without_overwriting_history(self):
  sent=[];repo={'full_name':REPO,'private':True,'visibility':'private','fork':False,'archived':False,'size':1}
  def request(token,method,path,payload=None,missing=False):
   sent.append((method,path,payload))
   if method=='GET' and path=='':return repo
   if method=='GET' and path.startswith('/git/ref/'):return None
   if method=='POST' and path=='/git/trees':return {'sha':'a'*40}
   if method=='POST' and path=='/git/commits':return {'sha':'b'*40}
   if method=='POST' and path=='/git/refs':return {'ref':payload['ref'],'object':{'sha':payload['sha']}}
   raise AssertionError((method,path))
  at='2026-12-31T08:00:00Z';dt=datetime.fromisoformat(at.replace('Z','+00:00'));tick=int(dt.timestamp());doc=usb_export._pack({'schema':1,'created_at':at,'scope':'allowlisted_native_usb','archives':[{'table':'sample','source':'queue','rows':[{'t':tick,'sample':{'sample_at':at,'available':True}}],'omitted_fields':0}],'skipped_archives':0,'bkw':{'status':'unavailable'}})
  pub=Publisher(Path('/unused'),enabled=True);batch=Batch(dt,b'{}',b'row\n')
  with patch.object(telemetry_transport,'_read_token',return_value=b'github_pat_'+b'x'*40),patch.object(pub,'_request',side_effect=request):self.assertEqual(pub.publish(batch,usb_document=doc),'b'*40)
  tree=next(body for method,path,body in sent if path=='/git/trees');paths=[x['path'] for x in tree['tree']]
  self.assertIn('latest.json',paths);self.assertIn(batch.csv_path,paths);self.assertEqual(sum(x.startswith('usb-archive/') for x in paths),2);self.assertEqual(sum(path=='/git/commits' for method,path,body in sent),1)
  repo['private']=False
  with patch.object(telemetry_transport,'_read_token',return_value=b'github_pat_'+b'x'*40),patch.object(pub,'_request',side_effect=request):
   with self.assertRaises(PublishError):pub.publish(batch,usb_document=doc)
if __name__=='__main__':unittest.main()
