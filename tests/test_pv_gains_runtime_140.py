import sqlite3,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threading import Event
from haos_diagnostic.app.pv_gains_runtime import Runtime
from haos_diagnostic.app.pv_value_140 import PVValue,read_existing
class RuntimeTest(unittest.TestCase):
 def test_restart_and_unavailable(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'gain.sqlite3';now=datetime.now(timezone.utc).replace(hour=12,minute=0,second=0,microsecond=0);start=now-timedelta(days=1)
   with sqlite3.connect(p) as db:PVValue(db).set_rates(start,buy=.24,sell=.06,go_eligible=True,go_rate=.02)
   def reader(day,combine):return {'status':'ok','page':{'partial':False},'slots':[{'start_utc':now.isoformat(),'pv_kwh':1,'import_kwh':0,'export_kwh':.2}]}
   a=Runtime(p,Event(),lambda:True,reader);a.collect_once(now);self.assertEqual(a.status,'available');before=read_existing(p)
   b=Runtime(p,Event(),lambda:True,reader);b.collect_once(now);self.assertEqual(before,read_existing(p));self.assertEqual(before['pv_kwh'],'1')
   c=Runtime(p,Event(),lambda:False,reader);c.collect_once(now);self.assertEqual(c.status,'topology_unconfirmed')
 def test_ofen_settlement_preserves_energy_and_absent_reference(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'g.sqlite3';t=datetime(2026,10,1,tzinfo=timezone.utc);q=timedelta(minutes=15)
   with sqlite3.connect(p) as db:
    v=PVValue(db);v.record(t,t+q,1,.5,.5,.24,.04);v.record_go(t,True,.02);v.mark_quarterly(t,contract_confirmed=True,minimum_confirmed=True)
   before=read_existing(p);r=Runtime(p,Event(),lambda:True,reference=lambda y,q:None);r.settle_once(datetime(2027,1,2,tzinfo=timezone.utc));self.assertEqual(r.ofen_status,'not_published');self.assertEqual(read_existing(p)['provisional_intervals'],1)
   r.reference=lambda y,q:__import__('decimal').Decimal('.08');r.settle_once(datetime(2027,1,2,tzinfo=timezone.utc));after=read_existing(p);self.assertEqual(r.ofen_status,'updated');self.assertEqual(after['provisional_intervals'],0);self.assertEqual(before['pv_kwh'],after['pv_kwh']);self.assertEqual(before['go_chf'],after['go_chf']);self.assertEqual(after['sale_chf'],'0.040')
 def test_two_quarters_status_and_energy(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'g.sqlite3';q=timedelta(minutes=15)
   first=datetime(2026,7,1,tzinfo=timezone.utc);second=datetime(2026,10,1,tzinfo=timezone.utc)
   with sqlite3.connect(p) as db:
    v=PVValue(db)
    for t,rate in ((first,'.05'),(second,'.04')):
     v.record(t,t+q,1,.5,.5,.24,rate);v.record_go(t,True,.02);v.mark_quarterly(t,contract_confirmed=True,minimum_confirmed=True)
    v.settle_quarter(first,second,'.08',source='fixture')
   data=read_existing(p);self.assertEqual(data['pv_kwh'],'2');self.assertEqual(data['export_kwh'],'1.0')
   self.assertEqual(data['quarterly_rates'],[{'year':2026,'quarter':3,'provisional_rates':[],'provisional_unpriced':False,'final_rates':['0.08']},{'year':2026,'quarter':4,'provisional_rates':['0.04'],'provisional_unpriced':False,'final_rates':[]}])
   self.assertEqual(data['provisional_intervals'],1);self.assertEqual(data['sale_chf'],'0.060');self.assertEqual(data['go_chf'],'0.020')
 def test_native_usb_archive_today_without_yesterday(self):
  import json
  from unittest.mock import patch
  from haos_diagnostic.app.simulation import archive,real_data
  with tempfile.TemporaryDirectory() as m,tempfile.TemporaryDirectory() as data,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd'),patch.object(archive,'_verify_identity'),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'MIN_FREE',0):
   (Path(m)/'surplus-pv-archives').mkdir();t=datetime(2026,4,1,12,tzinfo=timezone.utc);rows=[];traces=[]
   for i in range(91):
    at=t+timedelta(seconds=i*10);stamp=at.isoformat().replace('+00:00','Z');row={'sample_at':stamp,'available':True,'grid_net_w':-500,'grid_age_s':0,'grid_coverage':'TWO_RECENT'};rows.append({'t':int(at.timestamp()),'v':json.dumps(row)});event={'at':stamp,'pv_at':stamp,'pv_w':1000,'pv_state':'OK'};traces.append({'t':int(at.timestamp()),'session':1,'seq':i,'v':json.dumps(event)})
   name=archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':'sample','rows':rows}).encode(),enabled=True);trace=archive.write_archive(m,json.dumps({'kind':'spv-native','source':'queue','table':'trace_v2','rows':traces}).encode(),enabled=True)
   before=(Path(m)/'surplus-pv-archives'/name).read_bytes();dbpath=Path(data)/'gain.sqlite3'
   with sqlite3.connect(dbpath) as db:PVValue(db).set_rates(t,buy='.24',sell='.06',go_eligible=True,go_rate='.02')
   rt=Runtime(dbpath,Event(),lambda:True,lambda **kw:real_data.read(Path(m),Path(data),**kw));rt.collect_once(t+timedelta(minutes=16));result=read_existing(dbpath)
   self.assertEqual(rt.status,'partial');self.assertEqual(result['pv_kwh'],'0.25');self.assertEqual(result['export_kwh'],'0.125');self.assertEqual(before,(Path(m)/'surplus-pv-archives'/name).read_bytes())
   rt.collect_once(t+timedelta(minutes=16));self.assertEqual(result,read_existing(dbpath))
 def test_rollback_keeps_existing_135_ledger(self):
  from haos_diagnostic.app.surplus_cumul.cumulative import Ledger
  with tempfile.TemporaryDirectory() as d:
   t=datetime(2026,4,1,12,tzinfo=timezone.utc);old=Path(d)/'surplus_pv_cumul.sqlite3';new=Path(d)/'surplus_pv_gain_total.sqlite3'
   with sqlite3.connect(old,isolation_level=None) as db:
    ledger=Ledger(db,t);ledger.set_rate('.2',t);ledger.observe('boiler',t,t+timedelta(seconds=10),3600,3600,origin='SURPLUS',ack_confirmed=True);expected=ledger.summary('2026-04-01')['totals']
   before=old.read_bytes()
   with sqlite3.connect(new) as db:
    v=PVValue(db);v.set_rates(t,buy='.24',sell='.06',go_eligible=False,go_rate=None);v.record(t,t+timedelta(minutes=15),1,.5,.5,.24,.06);v.record_go(t,False,None)
   self.assertEqual(old.read_bytes(),before)
   with sqlite3.connect(old,isolation_level=None) as db:
    restored=Ledger(db,t+timedelta(days=1));self.assertEqual(restored.summary('2026-04-01')['totals'],expected)
 def test_config_restart_and_activation_at_next_quarter(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'gain.sqlite3';t=datetime(2027,1,1,10,0,tzinfo=timezone.utc);q=timedelta(minutes=15)
   with sqlite3.connect(p) as db:
    v=PVValue(db);v.set_rates(t,buy='.20',sell='.05',go_eligible=False,go_rate=None)
    v.set_rates(t+q,buy='.22',sell='.06',go_eligible=True,go_rate='.02',quarterly_confirmed=True)
   a=read_existing(p,now=t+timedelta(minutes=12));self.assertEqual(a['active_configuration']['buy'],'0.20');self.assertEqual(a['scheduled_configuration']['buy'],'0.22');self.assertEqual(a['configuration']['quarterly_confirmed'],1);self.assertEqual(a['configuration']['go_eligible'],1)
   Runtime(p,Event(),lambda:True);b=read_existing(p,now=t+q);self.assertIsNone(b['scheduled_configuration']);self.assertEqual(b['active_configuration']['buy'],'0.22');self.assertEqual(b['active_configuration']['go_rate'],'0.02');self.assertEqual(b['active_configuration']['quarterly_confirmed'],1)
if __name__=='__main__':unittest.main()
