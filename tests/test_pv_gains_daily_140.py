import sqlite3,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threading import Event
from decimal import Decimal
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.grid_indices import SENSORS
from haos_diagnostic.app.pv_gains_daily import read_daily
from haos_diagnostic.app.pv_gains_runtime import Runtime
from haos_diagnostic.app.pv_value_140 import PVValue,read_existing
UTC=timezone.utc;START=datetime(2026,12,7,23,tzinfo=UTC);END=START+timedelta(hours=8)
class DailyGainsTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.store=HistoryStore(self.root/'history.db');self.addCleanup(self.store.close);self.history=PVHistory(self.store,create=True)
  self.options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today'}
 def put(self,kind,at,value):
  self.history.record([dict(kind=kind,entity_id=SENSORS.get(kind,'sensor.pv_today'),at=at.isoformat(),observed_at=at.isoformat(),status='OK',reason='synthetic',anchor=True,value=value,raw_numeric=value,unit_basis='HA',original_unit='kWh')])
 def seed(self):
  self.put('today',START+timedelta(seconds=30),0);self.put('today',END+timedelta(seconds=5),4)
  for dt,value in [(-25,200),(20,200),(28800,201),(28810,201)]:self.put('grid_export',START+timedelta(seconds=dt),value)
 def runtime(self,db,now):
  rt=Runtime(db,Event(),lambda:True,reader=lambda **kw:{'status':'unavailable'},daily_reader=lambda day,at,rates:read_daily(self.store.path,day,at,self.options,rates));rt.collect_once(now);return rt
 def test_negative_sale_and_unpriced_energy_remain_explicit(self):
  self.seed();db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(START,buy=None,sell='-.02',go_eligible=True,go_rate=None)
  self.runtime(db,START+timedelta(hours=22));out=read_existing(db);self.assertEqual(out['status'],'partial');self.assertEqual(Decimal(out['sale_chf']),Decimal('-.02'));self.assertEqual(Decimal(out['unpriced_kwh']),Decimal('3'));self.assertEqual(Decimal(out['go_unknown_kwh']),Decimal('1'))
 def test_evening_end_to_end_restart_and_no_quarters(self):
  self.seed();db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(START,buy='.24',sell='.06',go_eligible=True,go_rate='.02',quarterly_confirmed=True)
  rt=self.runtime(db,START+timedelta(hours=22));result=read_existing(db);self.assertEqual(rt.status,'partial');self.assertEqual(Decimal(result['pv_kwh']),Decimal('4'));self.assertEqual(Decimal(result['self_kwh']),Decimal('3'));self.assertEqual(Decimal(result['export_kwh']),Decimal('1'));self.assertEqual(Decimal(result['total_chf']),Decimal('.80'));self.assertEqual(result['provisional_intervals'],1)
  self.runtime(db,START+timedelta(hours=22));self.assertEqual(read_existing(db),result)
  with sqlite3.connect(db) as conn:self.assertEqual(conn.execute('SELECT count(*) FROM pv140_intervals').fetchone()[0],1)
 def test_rate_change_exact_boundary_and_missing(self):
  self.seed();middle=START+timedelta(hours=4);self.put('today',middle,2);self.put('grid_export',middle,200.5);db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:
   v=PVValue(conn);v.set_rates(START,buy='.20',sell='.04',go_eligible=False,go_rate=None);v.set_rates(middle,buy='.30',sell='.08',go_eligible=False,go_rate=None)
  self.runtime(db,START+timedelta(hours=22));out=read_existing(db);self.assertEqual(Decimal(out['total_chf']),Decimal('.81'));self.assertEqual(Decimal(out['pv_kwh']),Decimal('4'))
  # A reset or inconsistent sample must not extend, overwrite, or invent a period.
  self.put('grid_export',END-timedelta(minutes=1),100);before=read_existing(db);self.runtime(db,START+timedelta(hours=22));self.assertEqual(read_existing(db),before)
 def test_start_after_tariff_boundary_when_exact_start_unknown(self):
  self.seed();effective=START+timedelta(hours=4);first=effective+timedelta(minutes=1);self.put('today',first,2);self.put('grid_export',first,200.5);db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(effective,buy='.30',sell='.08',go_eligible=True,go_rate='.02')
  rt=self.runtime(db,START+timedelta(hours=22));data=read_existing(db);self.assertEqual(rt.status,'partial');self.assertEqual(data['start_us'],int(first.timestamp()*1000000));self.assertEqual(Decimal(data['pv_kwh']),Decimal('2'));self.assertEqual(Decimal(data['total_chf']),Decimal('.50'))
 def test_missing_rate_boundary_and_old_quarter_never_double_count(self):
  self.seed();middle=START+timedelta(hours=4);db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:
   v=PVValue(conn);v.set_rates(START,buy='.20',sell='.04',go_eligible=False,go_rate=None);v.set_rates(middle,buy='.30',sell='.08',go_eligible=False,go_rate=None)
  rt=self.runtime(db,START+timedelta(hours=22));self.assertEqual(rt.status,'partial');self.assertEqual(Decimal(read_existing(db)['pv_kwh']),Decimal('0'))
  other=self.root/'quarters.sqlite3'
  with sqlite3.connect(other) as conn:
   v=PVValue(conn);v.set_rates(START,buy='.20',sell='.04',go_eligible=False,go_rate=None);v.record(START,START+timedelta(minutes=15),1,.5,.5,.20,.04);v.record_go(START,False,None)
  self.runtime(other,START+timedelta(hours=22));self.assertEqual(Decimal(read_existing(other)['pv_kwh']),Decimal('1'))
 def test_swiss_dst_day_bounds(self):
  from zoneinfo import ZoneInfo
  from datetime import date,time
  z=ZoneInfo('Europe/Zurich')
  for day,hours in ((date(2026,3,29),23),(date(2026,10,25),25)):
   with self.subTest(day=day):
    start=datetime.combine(day,time.min,tzinfo=z).astimezone(UTC);end=datetime.combine(day+timedelta(days=1),time.min,tzinfo=z).astimezone(UTC);self.assertEqual((end-start).total_seconds(),hours*3600)
    self.put('today',start,0);self.put('today',end-timedelta(seconds=10),4);self.put('grid_export',start,200);self.put('grid_export',end-timedelta(seconds=10),201)
    rate={'at':start,'buy':'.24','sell':'.06','go_eligible':False,'go_rate':None,'quarterly':False}
    result=read_daily(self.store.path,day,end,self.options,[rate]);self.assertEqual(len(result['periods']),1);self.assertEqual(result['periods'][0]['pv'],4);self.assertEqual(result['periods'][0]['export_kwh'],1)
 def test_compatible_frozen_fallback_without_source_rewrite(self):
  from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
  snapshots=DailyEnergySnapshots(self.store);capture=END+timedelta(seconds=20)
  snapshots.capture(capture,{'counter_pv':{'seconds':(END-START).total_seconds(),'through':END.isoformat(),'production_kwh':4,'export_kwh':1}})
  before=self.store.db.execute('SELECT payload FROM daily_energy_snapshot_v1').fetchone()[0];db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(START,buy='.24',sell='.06',go_eligible=True,go_rate='.02')
  rt=self.runtime(db,START+timedelta(hours=22));out=read_existing(db);self.assertEqual(rt.status,'partial');self.assertEqual(out['methods'],['bilan figé estimé']);self.assertEqual(Decimal(out['total_chf']),Decimal('.80'))
  self.assertEqual(self.store.db.execute('SELECT payload FROM daily_energy_snapshot_v1').fetchone()[0],before)
 def test_frozen_not_applied_to_tariff_changed_midday(self):
  from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
  DailyEnergySnapshots(self.store).capture(END+timedelta(seconds=20),{'counter_pv':{'seconds':(END-START).total_seconds(),'through':END.isoformat(),'production_kwh':4,'export_kwh':1}})
  db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:
   v=PVValue(conn);v.set_rates(START,buy='.24',sell='.06',go_eligible=False,go_rate=None);v.set_rates(START+timedelta(hours=4),buy='.30',sell='.08',go_eligible=False,go_rate=None)
  self.runtime(db,START+timedelta(hours=22));self.assertEqual(read_existing(db)['status'],'unavailable')
 def test_daily_quarterly_settlement_and_rollback_read(self):
  self.seed();db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(START,buy='.24',sell='.04',go_eligible=True,go_rate='.02',quarterly_confirmed=True)
  rt=self.runtime(db,START+timedelta(hours=22));before=read_existing(db);self.assertEqual(before['provisional_intervals'],1)
  rt.reference=lambda year,quarter:Decimal('.09');rt.settle_once(datetime(2027,1,2,tzinfo=UTC));after=read_existing(db)
  self.assertEqual(after['provisional_intervals'],0);self.assertEqual(after['pv_kwh'],before['pv_kwh']);self.assertEqual(after['go_chf'],before['go_chf']);self.assertEqual(Decimal(after['sale_chf']),Decimal('.09'))
  self.assertEqual(after['last_applied']['sell_origin'],'ofen');self.assertEqual(after['last_applied']['sell_basis'],'quarterly_final');self.assertEqual(after['last_applied']['sell_chf_kwh'],'0.09')
  # Old reader's essential query remains valid: no tables or historical rows rewritten.
  with sqlite3.connect(db) as conn:self.assertEqual(conn.execute('SELECT count(*) FROM pv140_intervals').fetchone()[0],1)
 def test_daily_periods_fill_around_existing_quarter(self):
  self.seed();mid=START+timedelta(hours=4);after=mid+timedelta(minutes=15)
  self.put('today',mid,2);self.put('grid_export',mid,200.5);self.put('today',after,2.1);self.put('grid_export',after,200.55)
  db=self.root/'g.sqlite3'
  with sqlite3.connect(db) as conn:
   v=PVValue(conn);v.set_rates(START,buy='.24',sell='.06',go_eligible=True,go_rate='.02');v.record(mid,after,'.1','.05','.05','.24','.06');v.record_go(mid,True,'.02')
  self.runtime(db,START+timedelta(hours=22));result=read_existing(db);self.assertAlmostEqual(float(result['pv_kwh']),4);self.assertAlmostEqual(float(result['export_kwh']),1);self.assertAlmostEqual(float(result['total_chf']),.8);self.assertCountEqual(result['methods'],['index journaliers','quarts couverts'])
  self.runtime(db,START+timedelta(hours=22));self.assertEqual(read_existing(db),result)
 def test_no_retroactive_tariff_and_http(self):
  import http.client,json,threading
  from types import SimpleNamespace
  from http.server import ThreadingHTTPServer
  from haos_diagnostic.app.diagnostic_server import handler_factory
  self.seed();middle=START+timedelta(hours=4);self.put('today',middle,2);self.put('grid_export',middle,200.5);db=self.root/'surplus_pv_gain_total.sqlite3'
  with sqlite3.connect(db) as conn:PVValue(conn).set_rates(middle,buy='.30',sell='.08',go_eligible=True,go_rate='.02')
  rt=self.runtime(db,START+timedelta(hours=22));self.assertEqual(rt.status,'partial')
  diag=SimpleNamespace(cumul_runtime=SimpleNamespace(ledger_path=self.root/'cumul.sqlite3'),pv_gain_runtime=rt)
  class H(handler_factory(diag)):
   def log_message(self,*args):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),H);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/api/pv-gains');response=c.getresponse();data=json.loads(response.read());c.close()
   self.assertEqual(response.status,200);self.assertEqual(data['status'],'partial');self.assertEqual(data['methods'],['index journaliers']);self.assertEqual(Decimal(data['pv_kwh']),Decimal('2'));self.assertEqual(Decimal(data['total_chf']),Decimal('.50'));self.assertEqual(data['start_us'],int(middle.timestamp()*1000000))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
