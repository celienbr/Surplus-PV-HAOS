import sqlite3,tempfile,unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from haos_diagnostic.app.pv_value_140 import PVValue,read_existing
from haos_diagnostic.app.telemetry_export import pv_gains_140
class GainsCostsTest(unittest.TestCase):
 def test_comparison_and_variable_bill_distinct_and_idempotent(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'g.sqlite3';t=datetime(2027,1,2,tzinfo=timezone.utc);end=t+timedelta(hours=6)
   with sqlite3.connect(p) as db:
    v=PVValue(db);v.record_period(t,end,50,20,'.20','.08',True,'.02',False);self.assertTrue(v.record_import(t,end,25));self.assertFalse(v.record_import(t,end,25))
   result=read_existing(p);self.assertEqual(Decimal(result['purchase_chf']),Decimal('5'));self.assertEqual(Decimal(result['total_chf']),Decimal('8'));self.assertEqual(Decimal(result['comparison_chf']),Decimal('-3'));self.assertEqual(Decimal(result['net_bill_chf']),Decimal('3'));self.assertEqual(Decimal(result['house_kwh']),Decimal('55'));self.assertEqual(Decimal(result['self_ratio']),Decimal('.6'));self.assertEqual(Decimal(result['autonomy_ratio']),Decimal(30)/55)
   out=pv_gains_140(result);self.assertEqual(out['comparison_chf'],-3);self.assertEqual(out['net_bill_chf'],3);self.assertNotIn('configuration',out)
   from haos_diagnostic.app.telemetry_export import index_valuation,grid_index_probe
   value=index_valuation(result);self.assertEqual(value['import_kwh'],25.);self.assertEqual(value['export_kwh'],20.);self.assertEqual(value['coverage_seconds'],21600.);self.assertEqual(value['sell_origin'],'configured');self.assertEqual(value['buy_chf_kwh'],.2)
   safe=grid_index_probe({},dict(value,secret='never-export',method='private-entity'),'2027-01-02T06:00:00Z');self.assertNotIn('secret',safe['valuation']);self.assertIsNone(safe['valuation']['method'])
 def test_missing_vs_zero_and_changed_rate(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2027,1,2,tzinfo=timezone.utc);q=timedelta(minutes=15)
  v.record(t,t+q,2,1,1,'.20','-.02');v.record_go(t,False,None)
  data=v.summary();self.assertIsNone(data['import_kwh']);self.assertIsNone(data['comparison_chf']);self.assertEqual(data['import_missing_periods'],1)
  v.record_import(t,t+q,0);data=v.summary();self.assertEqual(Decimal(data['purchase_chf']),0);self.assertEqual(Decimal(data['comparison_chf']),Decimal('-.18'));self.assertEqual(Decimal(data['net_bill_chf']),Decimal('.02'))
  v.record(t+q,t+2*q,2,1,1,'.30','.04');v.record_go(t+q,False,None);v.record_import(t+q,t+2*q,1);data=v.summary();self.assertEqual(Decimal(data['purchase_chf']),Decimal('.30'));self.assertEqual(Decimal(data['comparison_chf']),Decimal('-.22'));self.assertEqual(Decimal(data['net_bill_chf']),Decimal('.28'))
  with self.assertRaises(ValueError):v.record_import(t,t+q,.5)
  with self.assertRaises(ValueError):v.record_import(t,t+2*q,0)
 def test_upgrade_old_ledger_and_backfill_only_matched_import(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'g.sqlite3';t=datetime(2027,1,2,tzinfo=timezone.utc);end=t+timedelta(minutes=15)
   with sqlite3.connect(p) as db:
    v=PVValue(db);v.record(t,end,2,1,1,'.2','.06');v.record_go(t,True,'.02');db.execute('DROP TABLE pv143_import')
   old=read_existing(p);self.assertIsNone(old['comparison_chf']);self.assertEqual(old['import_missing_periods'],1)
   with sqlite3.connect(p) as db:
    v=PVValue(db);v.record_import(t,end,1)
   new=read_existing(p);self.assertEqual(new['pv_kwh'],old['pv_kwh']);self.assertEqual(new['total_chf'],old['total_chf']);self.assertEqual(Decimal(new['purchase_chf']),Decimal('.2'));self.assertEqual(Decimal(new['net_bill_chf']),Decimal('.12'))
 def test_zero_pv_nonzero_import_and_negative_purchase(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2027,1,2,tzinfo=timezone.utc);q=timedelta(minutes=15);v.record(t,t+q,0,0,0,'-.10',None);v.record_go(t,False,None);v.record_import(t,t+q,1);data=v.summary()
  self.assertIsNone(data['self_ratio']);self.assertEqual(Decimal(data['autonomy_ratio']),0);self.assertEqual(Decimal(data['purchase_chf']),Decimal('-.10'));self.assertEqual(Decimal(data['comparison_chf']),Decimal('-.10'));self.assertEqual(Decimal(data['net_bill_chf']),Decimal('-.10'))
 def test_absent_buy_price_does_not_invent_cost(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2027,1,2,tzinfo=timezone.utc);q=timedelta(minutes=15);v.record(t,t+q,0,0,0,None,None);v.record_go(t,False,None);v.record_import(t,t+q,0);self.assertEqual(Decimal(v.summary()['purchase_chf']),0);self.assertIsNone(v.summary()['autonomy_ratio'])

class DailyImportTest(unittest.TestCase):
 def test_qualified_native_import_same_boundaries_and_replay(self):
  from haos_diagnostic.app.history_store import HistoryStore
  from haos_diagnostic.app.pv_history import PVHistory
  from haos_diagnostic.app.grid_indices import SENSORS
  from haos_diagnostic.app.pv_gains_daily import read_daily
  from haos_diagnostic.app.pv_gains_runtime import Runtime
  from threading import Event
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);store=HistoryStore(root/'history.db');self.addCleanup(store.close);h=PVHistory(store,create=True);start=datetime(2027,1,1,23,tzinfo=timezone.utc);end=start+timedelta(hours=8)
   options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today'}
   def put(kind,at,value):h.record([dict(kind=kind,entity_id=SENSORS.get(kind,'sensor.pv_today'),at=at.isoformat(),observed_at=at.isoformat(),status='OK',reason='fixture',anchor=True,value=value,raw_numeric=value,unit_basis='HA',original_unit='kWh')])
   put('today',start,0);put('today',end,4);put('grid_export',start,200);put('grid_export',end,201);put('grid_import',start,300);put('grid_import',end,302)
   path=root/'gain.sqlite3'
   with sqlite3.connect(path) as db:PVValue(db).set_rates(start,buy='.24',sell='.06',go_eligible=True,go_rate='.02')
   rt=Runtime(path,Event(),lambda:True,reader=lambda **kw:{'status':'unavailable'},daily_reader=lambda day,now,rates:read_daily(store.path,day,now,options,rates));rt.collect_once(start+timedelta(hours=22));a=read_existing(path)
   self.assertEqual(Decimal(a['import_kwh']),Decimal(2));self.assertEqual(Decimal(a['purchase_chf']),Decimal('.48'));self.assertEqual(Decimal(a['comparison_chf']),Decimal('-.32'));self.assertEqual(Decimal(a['net_bill_chf']),Decimal('.40'));self.assertEqual(Decimal(a['house_kwh']),Decimal(5))
   info=rt.index_diagnostics[-1];self.assertEqual(info['reason'],'bounds_partial');self.assertEqual((info['solar_valid'],info['export_valid'],info['import_valid']),(2,2,2))
   projected=pv_gains_140({**a,'index_diagnostics':[{**info,'raw':'do-not-export'}]});self.assertNotIn('raw',projected['index_diagnostics'][0]);self.assertEqual(projected['index_diagnostics'][0]['import_valid'],2)
   rt.collect_once(start+timedelta(hours=22));self.assertEqual(a,read_existing(path))
 def test_backfill_import_for_prior_quarter_without_double_count(self):
  from haos_diagnostic.app.history_store import HistoryStore
  from haos_diagnostic.app.pv_history import PVHistory
  from haos_diagnostic.app.grid_indices import SENSORS
  from haos_diagnostic.app.pv_gains_daily import read_daily
  from haos_diagnostic.app.pv_gains_runtime import Runtime
  from threading import Event
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);store=HistoryStore(root/'history.db');self.addCleanup(store.close);h=PVHistory(store,create=True);start=datetime(2027,1,1,23,tzinfo=timezone.utc);mid=start+timedelta(hours=4);after=mid+timedelta(minutes=15);end=start+timedelta(hours=8)
   options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today'}
   def put(kind,at,value):h.record([dict(kind=kind,entity_id=SENSORS.get(kind,'sensor.pv_today'),at=at.isoformat(),observed_at=at.isoformat(),status='OK',reason='fixture',anchor=True,value=value,raw_numeric=value,unit_basis='HA',original_unit='kWh')])
   for at,pv,exp,imp in ((start,0,200,300),(mid,2,200.5,301),(after,2.1,200.55,301.1),(end,4,201,302)):
    put('today',at,pv);put('grid_export',at,exp);put('grid_import',at,imp)
   path=root/'gain.sqlite3'
   with sqlite3.connect(path) as db:
    v=PVValue(db);v.set_rates(start,buy='.24',sell='.06',go_eligible=True,go_rate='.02');v.record(mid,after,'.1','.05','.05','.24','.06');v.record_go(mid,True,'.02')
   rt=Runtime(path,Event(),lambda:True,reader=lambda **kw:{'status':'unavailable'},daily_reader=lambda day,now,rates:read_daily(store.path,day,now,options,rates));rt.collect_once(start+timedelta(hours=22));a=read_existing(path)
   self.assertAlmostEqual(float(a['pv_kwh']),4);self.assertAlmostEqual(float(a['import_kwh']),2);self.assertAlmostEqual(float(a['purchase_chf']),.48);self.assertAlmostEqual(float(a['net_bill_chf']),.4);self.assertCountEqual(a['methods'],['index journaliers','quarts couverts'])
   rt.collect_once(start+timedelta(hours=22));self.assertEqual(a,read_existing(path))
 def test_diagnostic_is_cleared_if_topology_is_no_longer_confirmed(self):
  from haos_diagnostic.app.pv_gains_runtime import Runtime
  from threading import Event
  with tempfile.TemporaryDirectory() as d:
   rt=Runtime(Path(d)/'gain.sqlite3',Event(),lambda:False);rt.index_diagnostics=[{'reason':'covered'}];rt.collect_once();self.assertEqual(rt.status,'topology_unconfirmed');self.assertEqual(rt.index_diagnostics,[])
 def test_extended_pv_without_new_import_is_not_compared(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'g.sqlite3';start=datetime(2027,1,2,tzinfo=timezone.utc)
   with sqlite3.connect(path) as db:
    v=PVValue(db);v.record_period(start,start+timedelta(hours=1),2,1,'.2','.06',False,None,False);v.record_import(start,start+timedelta(hours=1),.5);v.record_period(start,start+timedelta(hours=2),3,1,'.2','.06',False,None,False)
   out=read_existing(path);self.assertIsNone(out['import_kwh']);self.assertIsNone(out['comparison_chf']);self.assertEqual(out['import_missing_periods'],1)

if __name__=='__main__':unittest.main()
