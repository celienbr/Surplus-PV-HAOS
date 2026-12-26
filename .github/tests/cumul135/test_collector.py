"""Replay of durable #118 ledger joins; all values synthetic."""
import sqlite3,unittest
from datetime import datetime,timedelta,timezone
from haos_diagnostic.app.surplus_cumul.cumulative import Ledger
from haos_diagnostic.app.surplus_cumul.collector import ingest_persisted
from haos_diagnostic.app.boiler_energy import BoilerEnergy

class PersistedCapture(unittest.TestCase):
 def setUp(self):
  self.source=sqlite3.connect(':memory:')
  self.dest=sqlite3.connect(':memory:',isolation_level=None)
  self.addCleanup(self.source.close);self.addCleanup(self.dest.close)
  BoilerEnergy.initialize(self.source);BoilerEnergy.initialize_origin(self.source)
  self.start=datetime(2026,12,25,9,tzinfo=timezone.utc);self.ledger=Ledger(self.dest,self.start)
 def row(self,offset,kind='SURPLUS',source='estimated',observed=None,origin_end_delta=0):
  a=self.start+timedelta(seconds=offset);b=a+timedelta(seconds=2);stamp=observed or b
  self.source.execute('INSERT INTO boiler_energy_segments_v1 VALUES (?,?,?,?,?,?)',(a.isoformat(),b.isoformat(),3600,3600,source,stamp.isoformat()))
  if kind is not None:
   end=b+timedelta(seconds=origin_end_delta)
   self.source.execute('INSERT INTO boiler_energy_origin_v1 VALUES (?,?,?,?)',(a.isoformat(),end.isoformat(),kind,stamp.isoformat()))
  self.source.commit()
 def test_only_matched_surplus_ack_sidecar_and_idempotent_restart(self):
  self.row(0);self.row(2,'COMFORT');self.row(4,'MANUAL');self.row(6,None)
  self.row(8,'SURPLUS','measured');self.row(10,'SURPLUS',origin_end_delta=1)
  cutoff=self.start+timedelta(seconds=20)
  self.assertEqual(ingest_persisted(self.ledger,self.source,cutoff)['imported'],1)
  reopened=Ledger(self.dest,self.start+timedelta(hours=1))
  self.assertEqual(ingest_persisted(reopened,self.source,cutoff)['imported'],0)
  value=reopened.summary('2026-12-25')['totals'][('all','boiler')]['kwh']
  self.assertEqual(str(value),'0.002')
 def test_cutoff_excludes_late_knowledge(self):
  self.row(0,observed=self.start+timedelta(seconds=10))
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=5))['imported'],0)
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=11))['imported'],1)
 def test_no_backfill_before_activation_and_bounded_batch(self):
  self.row(0);self.row(2);self.row(4)
  # An existing independent ledger started after the first interval.
  dest2=sqlite3.connect(':memory:',isolation_level=None);self.addCleanup(dest2.close)
  ledger2=Ledger(dest2,self.start+timedelta(seconds=2))
  cutoff=self.start+timedelta(seconds=10)
  self.assertEqual(ingest_persisted(ledger2,self.source,cutoff,limit=1)['imported'],0)
  self.assertEqual(ingest_persisted(ledger2,self.source,cutoff,limit=1)['imported'],1)
  self.assertEqual(ingest_persisted(ledger2,self.source,cutoff,limit=1)['imported'],1)
  self.assertEqual(ingest_persisted(ledger2,self.source,cutoff,limit=1)['imported'],0)
  with self.assertRaises(ValueError):ingest_persisted(ledger2,self.source,cutoff,limit=257)
 def test_late_known_row_after_later_row_is_recovered(self):
  self.ledger.set_rate('.2',self.start)
  self.row(2)
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=5))['imported'],1)
  self.row(0,observed=self.start+timedelta(seconds=20))
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=21))['imported'],1)
  total=self.ledger.summary('2026-12-25')['totals'][('all','boiler')]
  self.assertEqual(str(total['kwh']),'0.004')
  self.assertEqual(str(total['priced_chf']),'0.0008')
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=22))['imported'],0)
 def test_future_earlier_rowid_waits_without_skipping(self):
  self.row(0,observed=self.start+timedelta(seconds=20));self.row(2)
  pending=ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=5))
  self.assertEqual(pending['imported'],0);self.assertTrue(pending['waiting'])
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=21))['imported'],2)
 def test_crash_after_accounting_before_cursor_is_idempotent(self):
  self.row(0);cutoff=self.start+timedelta(seconds=10)
  self.dest.execute('CREATE TABLE pv135_cursor(consumer TEXT PRIMARY KEY,source_rowid INTEGER NOT NULL,start_at TEXT,end_at TEXT)')
  self.dest.execute("CREATE TRIGGER reject_cursor BEFORE INSERT ON pv135_cursor BEGIN SELECT RAISE(ABORT,'simulated crash'); END")
  with self.assertRaises(sqlite3.IntegrityError):ingest_persisted(self.ledger,self.source,cutoff)
  self.assertEqual(str(self.ledger.summary('2026-12-25')['totals'][('all','boiler')]['kwh']),'0.002')
  self.dest.execute('DROP TRIGGER reject_cursor')
  self.assertEqual(ingest_persisted(self.ledger,self.source,cutoff)['imported'],0)
  self.assertEqual(str(self.ledger.summary('2026-12-25')['totals'][('all','boiler')]['kwh']),'0.002')
 def test_source_recreated_and_rowid_reused_does_not_lose_data(self):
  self.row(0);cutoff=self.start+timedelta(seconds=10)
  self.assertEqual(ingest_persisted(self.ledger,self.source,cutoff)['imported'],1)
  self.source.execute('DELETE FROM boiler_energy_origin_v1');self.source.execute('DELETE FROM boiler_energy_segments_v1');self.source.commit()
  self.row(2)
  result=ingest_persisted(self.ledger,self.source,cutoff)
  self.assertTrue(result['cursor_reset']);self.assertEqual(result['imported'],1)
  self.assertEqual(str(self.ledger.summary('2026-12-25')['totals'][('all','boiler')]['kwh']),'0.004')
 def test_real_observe_queue_supplies_only_same_ack_surplus(self):
  from pathlib import Path
  from types import SimpleNamespace
  from haos_diagnostic.app.boiler_energy import Reading
  energy=BoilerEnergy(SimpleNamespace(path=Path('/synthetic-history')))
  energy.flush_due=self.start+timedelta(hours=1) # no disk; inspect its real queue
  ack=1_000_000_000;identity=('AUTO_REEL',7,());solar=('SURPLUS',ack,7,1)
  samples=[(0,solar),(2,solar),(4,('COMFORT',ack,7,2))]
  for seconds,key in samples:
   at=self.start+timedelta(seconds=seconds)
   reading=Reading(at,'DAC_CONFIRMED','estimated',3600,identity,ack+seconds*1_000_000_000,1,0,ack,60,key)
   energy.observe(reading,at,'UNCONFIGURED')
  for rows,event in energy.pending:
   self.source.executemany('INSERT INTO boiler_energy_segments_v1 VALUES (?,?,?,?,?,?)',rows)
  self.source.executemany('INSERT INTO boiler_energy_origin_v1 VALUES (?,?,?,?)',energy.origin_pending)
  self.source.commit()
  self.assertEqual(ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=6))['imported'],1)
  self.assertEqual(str(self.ledger.summary('2026-12-25')['totals'][('all','boiler')]['kwh']),'0.002')
 def test_missing_source_is_error_not_zero(self):
  self.source.execute('DROP TABLE boiler_energy_origin_v1')
  with self.assertRaises(sqlite3.OperationalError):
   ingest_persisted(self.ledger,self.source,self.start+timedelta(seconds=10))
  self.assertEqual(self.ledger.summary('2026-12-25')['totals'],{})
if __name__=='__main__':unittest.main()

