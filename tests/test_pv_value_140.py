import sqlite3,unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from haos_diagnostic.app.pv_value_140 import PVValue, collect_replay, collect_dated_replay
class Tests(unittest.TestCase):
 def test_idempotence_rates_missing_and_gaps(self):
  db=sqlite3.connect(':memory:');ledger=PVValue(db);t=datetime(2026,10,25,tzinfo=timezone.utc);q=timedelta(minutes=15)
  self.assertEqual(ledger.summary()['status'],'unavailable');self.assertTrue(ledger.record(t,t+q,2,1.5,.5,.25,-.02));self.assertFalse(ledger.record(t,t+q,2,1.5,.5,.25,-.02));self.assertEqual(Decimal(ledger.summary()['total_chf']),Decimal('.365'))
  with self.assertRaises(ValueError):ledger.record(t,t+q,2,1.5,.5,.3,-.02)
  with self.assertRaises(ValueError):ledger.record(t+q/2,t+q*1.5,2,1,.5,.2,.1)
  ledger.record(t+q*2,t+q*3,1,1,0,None,.1);result=PVValue(db).summary();self.assertEqual(result['status'],'partial');self.assertEqual(result['gaps'],1);self.assertEqual(result['unpriced_kwh'],'1');self.assertEqual(Decimal(result['total_chf']),Decimal('.365'))
 def test_go_is_separate_and_only_on_export(self):
  db=sqlite3.connect(':memory:');ledger=PVValue(db);t=datetime(2026,6,1,tzinfo=timezone.utc);q=timedelta(minutes=15)
  ledger.record(t,t+q,25,20,5,.24,.06)
  self.assertEqual(ledger.summary()['status'],'partial')
  self.assertTrue(ledger.record_go(t,True,.02));self.assertFalse(ledger.record_go(t,True,.02))
  a=ledger.summary();self.assertEqual(Decimal(a['self_chf']),Decimal('4.80'));self.assertEqual(Decimal(a['sale_chf']),Decimal('.30'));self.assertEqual(Decimal(a['go_chf']),Decimal('.10'));self.assertEqual(Decimal(a['total_chf']),Decimal('5.20'));self.assertEqual(a['status'],'complete')
  ledger.record(t+q,t+2*q,1,0,1,.24,.06);ledger.record_go(t+q,False,None);self.assertEqual(Decimal(ledger.summary()['go_chf']),Decimal('.10'))
  ledger.record(t+2*q,t+3*q,1,0,1,.24,.06);ledger.record_go(t+2*q,True,None);self.assertEqual(ledger.summary()['go_unknown_kwh'],'1')
  with self.assertRaises(ValueError):ledger.record_go(t,True,.03)
 def test_replay_requires_topology_and_real_coverage(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2026,6,1,tzinfo=timezone.utc);rows=[{'start_utc':t.isoformat(),'pv_kwh':1,'export_kwh':.2,'import_kwh':0}, {'start_utc':(t+timedelta(minutes=15)).isoformat(),'pv_kwh':None,'export_kwh':0,'import_kwh':0}];args=dict(effective_at=t,buy=.24,sell=.06,go_eligible=True,go_rate=.02)
  with self.assertRaises(ValueError):collect_replay(v,rows,topology_verified=False,**args)
  self.assertEqual(collect_replay(v,rows,topology_verified=True,**args),{'accepted':1,'duplicates':0,'skipped':1});self.assertEqual(collect_replay(v,rows,topology_verified=True,**args)['duplicates'],1)
  self.assertEqual(Decimal(v.summary()['total_chf']),Decimal('.208'))
 def test_dated_rates_restart_and_boundary(self):
  db=sqlite3.connect(':memory:');t=datetime(2026,6,1,tzinfo=timezone.utc);q=timedelta(minutes=15);v=PVValue(db)
  v.set_rates(t,buy=.24,sell=.06,go_eligible=True,go_rate=.02)
  self.assertIsNone(v.rates_at(t-q,t));self.assertEqual(v.rates_at(t,t+q)['sell'],'0.06')
  v.set_rates(t+q/2,buy=.25,sell=-.01,go_eligible=False,go_rate=None)
  self.assertIsNone(PVValue(db).rates_at(t,t+q));self.assertEqual(PVValue(db).rates_at(t+q,t+2*q)['sell'],'-0.01')
  with self.assertRaises(ValueError):v.set_rates(t,buy=.2,sell=.1,go_eligible=False,go_rate=None)
 def test_dated_import_restart(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2026,6,1,tzinfo=timezone.utc);q=timedelta(minutes=15)
  v.set_rates(t,buy=.24,sell=.06,go_eligible=True,go_rate=.02)
  rows=[{'start_utc':(t+i*q).isoformat(),'pv_kwh':1,'export_kwh':.2,'import_kwh':0} for i in range(2)]
  self.assertEqual(collect_dated_replay(v,rows,topology_verified=True)['accepted'],2)
  self.assertEqual(collect_dated_replay(PVValue(db),rows,topology_verified=True)['duplicates'],2)
  self.assertEqual(Decimal(v.summary()['total_chf']),Decimal('.416'))
 def test_quarter_settlement_without_energy_change(self):
  db=sqlite3.connect(':memory:');v=PVValue(db);t=datetime(2026,4,1,tzinfo=timezone.utc);q=timedelta(minutes=15)
  v.record(t,t+q,2,1,1,.24,.04);v.record_go(t,True,.02);v.mark_quarterly(t,contract_confirmed=True,minimum_confirmed=True)
  before=v.summary();self.assertEqual(before['provisional_intervals'],1);self.assertEqual(Decimal(before['total_chf']),Decimal('.30'))
  self.assertEqual(v.settle_quarter(t,t+timedelta(days=90),.01,source='synthetic'),1);after=v.summary()
  self.assertEqual(after['provisional_intervals'],0);self.assertEqual(after['pv_kwh'],before['pv_kwh']);self.assertEqual(after['go_chf'],before['go_chf']);self.assertEqual(Decimal(after['total_chf']),Decimal('.32'))
  self.assertEqual(v.settle_quarter(t,t+timedelta(days=90),.01,source='synthetic'),1)
  with self.assertRaises(ValueError):v.settle_quarter(t,t+timedelta(days=90),.09,source='synthetic')
if __name__=='__main__':unittest.main()
