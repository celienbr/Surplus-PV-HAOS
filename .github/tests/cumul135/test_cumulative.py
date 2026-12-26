import sqlite3,threading,unittest
from haos_diagnostic.app.surplus_cumul.cumulative import Ledger, micros
from datetime import datetime,timedelta,timezone
from decimal import Decimal
class PrototypeTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:',check_same_thread=False,isolation_level=None)
  self.t=datetime(2026,12,23,12,tzinfo=timezone.utc);self.ledger=Ledger(self.db,self.t)
 def tearDown(self):self.db.close()
 def add(self,offset=0,origin='SURPLUS',ack=True):
  a=self.t+timedelta(seconds=offset);b=a+timedelta(seconds=10)
  return self.ledger.observe('boiler',a,b,3600,3600,origin=origin,ack_confirmed=ack)
 def test_unpriced_distinct_from_zero(self):
  self.add();x=self.ledger.summary('2026-12-23');v=x['totals'][('all','boiler')]
  self.assertIsNone(x['rate']);self.assertEqual(v['unpriced_kwh'],Decimal('.01'));self.assertEqual(v['priced_chf'],0)
  self.ledger.set_rate(0,self.t+timedelta(seconds=10));self.add(10)
  x=self.ledger.summary('2026-12-23');self.assertEqual(x['rate'],0);self.assertEqual(x['totals'][('all','boiler')]['unpriced_kwh'],Decimal('.01'))
 def test_tariff_change_during_interval_is_prospective(self):
  self.ledger.set_rate('.2',self.t);self.ledger.set_rate('.4',self.t+timedelta(seconds=5));self.add()
  v=self.ledger.summary('2026-12-23')['totals'][('all','boiler')]
  self.assertEqual(v['kwh'],Decimal('.01'));self.assertEqual(v['priced_chf'],Decimal('.003'))
  with self.assertRaises(ValueError):self.ledger.set_rate('.9',self.t+timedelta(seconds=6))
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'][('all','boiler')]['priced_chf'],Decimal('.003'))
 def test_evidence_filter_duplicate_and_overlap(self):
  self.assertFalse(self.add(origin='COMFORT'));self.assertFalse(self.add(ack=False))
  self.assertTrue(self.add());self.assertFalse(self.add())
  with self.assertRaises(ValueError):self.add(5)
  x=self.ledger.summary('2026-12-23');self.assertEqual(x['totals'][('all','boiler')]['kwh'],Decimal('.01'))
 def test_midnight_year_boundary_and_month(self):
  self.db.close();self.db=sqlite3.connect(':memory:',isolation_level=None)
  self.t=datetime(2026,12,31,22,59,55,tzinfo=timezone.utc);self.ledger=Ledger(self.db,self.t);self.add()
  x=self.ledger.summary('2027-01-01')
  self.assertEqual(x['totals'][('all','boiler')]['kwh'],Decimal('.01'))
  self.assertEqual(x['totals'][('today','boiler')]['kwh'],Decimal('.005'))
  self.assertEqual(x['totals'][('month','boiler')]['kwh'],Decimal('.005'))
 def test_backup_restore_and_no_backfill(self):
  self.ledger.set_rate('.2',self.t);self.add();other=sqlite3.connect(':memory:',isolation_level=None);self.addCleanup(other.close)
  self.db.backup(other);restored=Ledger(other,self.t+timedelta(days=1))
  self.assertEqual(restored.start,micros(self.t));self.assertEqual(restored.summary('2026-12-23')['totals'][('all','boiler')]['kwh'],Decimal('.01'))
  with self.assertRaises(ValueError):restored.observe('boiler',self.t-timedelta(seconds=1),self.t,10,10,origin='SURPLUS',ack_confirmed=True)
 def test_tariffs_and_input_validation(self):
  for bad in (-1,'NaN','Infinity',True,'0.1234567'):
   with self.subTest(bad=bad):
    with self.assertRaises(ValueError):self.ledger.set_rate(bad,self.t)
  with self.assertRaises(ValueError):self.ledger.observe('boiler',self.t,self.t+timedelta(seconds=181),1,1,origin='SURPLUS',ack_confirmed=True)
  with self.assertRaises(ValueError):self.ledger.observe('Boiler',self.t,self.t+timedelta(seconds=1),1,1,origin='SURPLUS',ack_confirmed=True)
 def test_linear_power_and_rate_split(self):
  self.ledger.set_rate('.2',self.t);self.ledger.set_rate('.4',self.t+timedelta(seconds=5))
  self.ledger.observe('boiler',self.t,self.t+timedelta(seconds=10),0,7200,origin='SURPLUS',ack_confirmed=True)
  v=self.ledger.summary('2026-12-23')['totals'][('all','boiler')]
  self.assertEqual(v['kwh'],Decimal('.01'));self.assertEqual(v['priced_chf'],Decimal('.0035'))
 def test_atomic_failure_does_not_leave_event(self):
  self.db.execute("CREATE TRIGGER reject_part BEFORE INSERT ON pv135_parts BEGIN SELECT RAISE(ABORT,'simulated failure'); END")
  with self.assertRaises(sqlite3.IntegrityError):self.add()
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_events').fetchone()[0],0)
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_parts').fetchone()[0],0)
 def test_gap_is_not_counted(self):
  self.add();self.add(100)
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'][('all','boiler')]['kwh'],Decimal('.02'))
 def test_concurrent_rate_change_does_not_revalue_committed_energy(self):
  self.ledger.set_rate('.2',self.t);barrier=threading.Barrier(2);errors=[]
  def interval():
   try:barrier.wait();self.add()
   except Exception as exc:errors.append(('interval',type(exc).__name__))
  def tariff():
   try:barrier.wait();self.ledger.set_rate('.4',self.t+timedelta(seconds=5))
   except ValueError:errors.append(('tariff','ValueError'))
  a=threading.Thread(target=interval);b=threading.Thread(target=tariff);a.start();b.start();a.join();b.join()
  cost=self.ledger.summary('2026-12-23')['totals'][('all','boiler')]['priced_chf']
  self.assertIn((cost,errors),[(Decimal('.003'),[]),(Decimal('.002'),[('tariff','ValueError')])])
 def test_bounded_compaction_preserves_amounts_and_flags_late(self):
  self.ledger.set_rate('.2',self.t);self.add()
  self.ledger.set_rate('.3',self.t+timedelta(seconds=10));self.add(10)
  before=self.ledger.summary('2026-12-23')['totals']
  cutoff=self.t+timedelta(seconds=20);now=self.t+timedelta(hours=73)
  self.assertEqual(self.ledger.compact(cutoff,as_of=now,limit=1),1)
  self.assertEqual(self.ledger.compact(cutoff,as_of=now,limit=1),1)
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_events').fetchone()[0],0)
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_parts').fetchone()[0],0)
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'],before)
  self.assertFalse(self.add());self.assertTrue(self.ledger.summary('2026-12-23')['coverage_incomplete'])
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'],before)
  with self.assertRaises(ValueError):self.ledger.set_rate('.4',self.t+timedelta(seconds=15))
 def test_compaction_requires_72_hour_margin(self):
  self.add()
  with self.assertRaises(ValueError):self.ledger.compact(self.t+timedelta(seconds=10),as_of=self.t+timedelta(hours=2))
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_events').fetchone()[0],1)
 def test_compaction_failure_rolls_back_all_effects(self):
  self.add()
  self.db.execute("CREATE TRIGGER reject_delete BEFORE DELETE ON pv135_events BEGIN SELECT RAISE(ABORT,'simulated'); END")
  with self.assertRaises(sqlite3.IntegrityError):
   self.ledger.compact(self.t+timedelta(seconds=10),as_of=self.t+timedelta(hours=73))
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_events').fetchone()[0],1)
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_parts').fetchone()[0],1)
  self.assertEqual(self.db.execute('SELECT COUNT(*) FROM pv135_daily').fetchone()[0],0)
 def test_tariff_retry_is_idempotent_after_energy(self):
  self.assertTrue(self.ledger.set_rate('.20',self.t));self.add()
  self.assertFalse(self.ledger.set_rate('.2',self.t))
  with self.assertRaises(ValueError):self.ledger.set_rate('.3',self.t)
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'][('all','boiler')]['priced_chf'],Decimal('.002'))
 def test_concurrent_exact_duplicate(self):
  barrier=threading.Barrier(2);results=[];errors=[]
  def run():
   try:barrier.wait();results.append(self.add())
   except Exception as e:errors.append(type(e).__name__)
  a=threading.Thread(target=run);b=threading.Thread(target=run);a.start();b.start();a.join();b.join()
  self.assertEqual(errors,[]);self.assertEqual(sorted(results),[False,True])
  self.assertEqual(self.ledger.summary('2026-12-23')['totals'][('all','boiler')]['kwh'],Decimal('.01'))
if __name__=='__main__': unittest.main(verbosity=2)

