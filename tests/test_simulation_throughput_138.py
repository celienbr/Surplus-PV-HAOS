import json, random, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from haos_diagnostic.app import telemetry_export as p, telemetry_transport as transport
from haos_diagnostic.app.simulation import archive, usb_export as u
from tests.test_simulation_usb_export_138 import FakePublisher, FakeLocal, FakeStop, native

class ThroughputTests(unittest.TestCase):
 def test_full_day_and_outage_catchup(self):
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as t,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_verify_identity'),patch.object(u,'bkw_metadata',return_value={'status':'unavailable'}):
   (Path(m)/'surplus-pv-archives').mkdir();start=datetime(2026,12,30,tzinfo=timezone.utc);rnd=random.Random(138);expected={};publisher=FakePublisher();original_ack=u.acknowledge;total_bytes=0
   for hour in range(24):
    now=start+timedelta(hours=hour);tick=int(now.timestamp())
    for bucket in range(6):
     samples=[];traces=[]
     for index in range(60):
      ts=tick+bucket*600+index*10;stamp=p.stamp(ts);sample=p.reg({},ts);sample.update({'available':True,'grid_net_w':round(rnd.uniform(-5000,5000),3),'grid_coverage':'TWO_RECENT','boiler_c':round(rnd.uniform(35,60),3),'pv_ac_w':round(rnd.uniform(0,6000),3),'pv_at':stamp})
      samples.append({'t':ts,'v':json.dumps(sample,separators=(',',':'))})
      event={'session':1,'seq':hour*360+bucket*60+index+1,'at':stamp,'new_report':True};event.update({k:round(rnd.uniform(0,10000),3) for k in p.TRACE_NUMBERS});event.update({k:'OK' for k in p.TRACE_ENUMS});event.update({k:stamp for k in p.TRACE_DATES});trace=next(p.trace_rows({'decision_trace_v2':[event]}));traces.append({'t':ts,'session':1,'seq':event['seq'],'v':json.dumps(trace,separators=(',',':'))})
     for table,rows in [('sample',samples),('trace_v2',traces)]:
      raw=native(table,rows);name=archive.write_archive(m,raw,enabled=True);expected[name[7:71]]=u.project(raw)
    if hour==0:
     raw=native('frozen_summaries_v1',[{'day':'2026-12-30','v':json.dumps({'state':'FROZEN','local_day':'2026-12-30','total_wh':123,'solar_wh':100,'grid_wh':20,'unattributed_wh':3})}]);name=archive.write_archive(m,raw,enabled=True);expected[name[7:71]]=u.project(raw)
    if hour>=2:
     result=u.prepare(Path(t),Path(m),now=now);self.assertEqual(result['status'],'pending')
     with patch.object(u,'acknowledge',side_effect=lambda data,doc:original_ack(data,doc,now=now)):p.outbox(FakeLocal(),publisher,FakeStop(),once=True,usb_data=Path(t))
   for doc in publisher.documents:
    total_bytes+=len(doc);body=json.loads(u._unpack_verified(doc)[1])
    for record in body['archives']:
     ident=record.pop('archive_id');self.assertIn(ident,expected);self.assertEqual(record,expected.pop(ident));self.assertEqual(record['omitted_fields'],0)
   self.assertEqual(len(publisher.documents),22);self.assertFalse(expected);self.assertEqual(u.prepare(Path(t),Path(m),now=start+timedelta(days=1))['status'],'empty')
   print('24h synthetic: archives=289, samples=8640, traces=8640, summaries=1, sends=22, bytes=',total_bytes)
 def test_dense_ten_minute_native_is_not_rejected(self):
  now=datetime(2026,12,30,tzinfo=timezone.utc);tick=int(now.timestamp());rnd=random.Random(139);rows=[]
  for i in range(600):
   stamp=p.stamp(tick+i);event={'session':1,'seq':i+1,'at':stamp,'new_report':True};event.update({k:round(rnd.uniform(0,10000),3) for k in p.TRACE_NUMBERS});event.update({k:'OK' for k in p.TRACE_ENUMS});event.update({k:stamp for k in p.TRACE_DATES});event=next(p.trace_rows({'decision_trace_v2':[event]}));rows.append({'t':tick+i,'session':1,'seq':i+1,'v':json.dumps(event,separators=(',',':'))})
  raw=native('trace_v2',rows);item=u.project(raw);item['archive_id']='a'*64;body={'schema':1,'created_at':p.stamp(tick),'scope':'allowlisted_native_usb','archives':[item],'skipped_archives':0,'bkw':{'status':'unavailable'}};doc=u._pack(body);self.assertGreater(len(doc),128*1024);self.assertLess(len(doc),u.MAX_PAYLOAD);self.assertEqual(json.loads(u._unpack_verified(doc)[1])['archives'][0],item)
  pub=transport.Publisher(Path('/unused'),enabled=True)
  def github(token,method,path,payload=None,missing=False):
   if method=='GET' and path=='':return {'full_name':transport.REPO,'private':True,'visibility':'private','fork':False,'archived':False,'size':1}
   if method=='GET' and path.startswith('/git/ref/'):return None
   if method=='POST' and path=='/git/trees':return {'sha':'a'*40}
   if method=='POST' and path=='/git/commits':return {'sha':'b'*40}
   if method=='POST' and path=='/git/refs':return {'ref':payload['ref'],'object':{'sha':payload['sha']}}
   raise AssertionError(path)
  with patch.object(transport,'_read_token',return_value=b'github_pat_'+b'x'*40),patch.object(pub,'_request',side_effect=github):self.assertEqual(pub.publish(transport.Batch(now,b'{}',b'row\n'),usb_document=doc),'b'*40)
  print('dense 10 min: rows=600, native bytes=',len(raw),'envelope bytes=',len(doc))
  # Six distinct ten-minute buckets at one decision per second: one whole hour.
  items=[item];raw_total=len(raw)
  for bucket in range(1,6):
   group=[]
   for i in range(600):
    ts=tick+bucket*600+i;stamp=p.stamp(ts);event={'session':1,'seq':bucket*600+i+1,'at':stamp,'new_report':True};event.update({k:round(rnd.uniform(0,10000),3) for k in p.TRACE_NUMBERS});event.update({k:'OK' for k in p.TRACE_ENUMS});event.update({k:stamp for k in p.TRACE_DATES});event=next(p.trace_rows({'decision_trace_v2':[event]}));group.append({'t':ts,'session':1,'seq':event['seq'],'v':json.dumps(event,separators=(',',':'))})
   source=native('trace_v2',group);raw_total+=len(source);projected=u.project(source);projected['archive_id']=format(bucket,'064x');items.append(projected)
  body['archives']=items;doc=u._pack(body);self.assertLessEqual(raw_total,u.MAX_RAW);self.assertLess(len(doc),u.MAX_PAYLOAD);self.assertEqual(len(json.loads(u._unpack_verified(doc)[1])['archives']),6);print('dense 1h: traces=3600, native bytes=',raw_total,'envelope bytes=',len(doc))
if __name__=='__main__':unittest.main()
