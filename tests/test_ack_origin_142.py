import tempfile,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from haos_diagnostic.app.boiler_energy import BoilerEnergy,Reading,segments

class AckOriginTest(unittest.TestCase):
 def test_ack_boundaries_keep_each_command_origin(self):
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   def r(sec,writes,started,ack,watts,origin):
    return Reading(t+timedelta(seconds=sec),'DAC_CONFIRMED','estimated',watts,('AUTO_REEL',1,'curve'),int(sec*1e9),writes,int(started*1e9),int(ack*1e9),60,origin)
   a=r(10,1,8,9,1200,('SURPLUS',9,1,1));b=r(14,2,12,13,1800,('SURPLUS',13,1,2));c=r(18,3,16,17,2000,('COMFORT',17,1,3))
   for x in (a,b,c):e.observe(x,x.at,'UNCONFIGURED')
   origins=list(e.origin_pending);self.assertEqual([v[2] for v in origins],['SURPLUS','SURPLUS','SURPLUS','COMFORT'])
   durations=[(datetime.fromisoformat(v[1])-datetime.fromisoformat(v[0])).total_seconds() for v in origins];self.assertEqual(durations,[2,1,2,1]);self.assertEqual(sum(durations),6)
   rows=[v for group,_ in e.pending for v in group];self.assertEqual(len(rows),4);self.assertEqual([(v[0],v[1]) for v in rows],[(v[0],v[1]) for v in origins])
 def test_comfort_to_surplus_manual_and_expired_ack(self):
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   def r(sec,writes,started,ack,origin,mode='AUTO_REEL'):
    return Reading(t+timedelta(seconds=sec),'BACKUP_CONFIRMED' if origin=='COMFORT' else 'DAC_CONFIRMED','estimated',1000,(mode,1,'curve'),int(sec*1e9),writes,int(started*1e9),int(ack*1e9),60,(origin,ack,1,1))
   a=r(10,1,8,9,'COMFORT');b=r(14,2,12,13,'SURPLUS');c=r(18,3,16,17,'MANUAL','MANUEL_REEL')
   for reading in (a,b,c):e.observe(reading,reading.at,'UNCONFIGURED')
   self.assertEqual([x[2] for x in e.origin_pending],['COMFORT','SURPLUS'])
   # Mode transition is a boundary; rejected or expired evidence cannot bridge it.
   bad=Reading(t+timedelta(seconds=20),'ACK_EXPIRED');e.observe(bad,bad.at,'UNCONFIGURED');self.assertEqual(len(e.origin_pending),2)
 def test_manual_origin_stays_distinct_with_stable_ack(self):
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   a=Reading(t,'DAC_CONFIRMED','estimated',800,('MANUEL_REEL',1,'curve'),10_000_000_000,1,8_000_000_000,9_000_000_000,60,('MANUAL',9,1))
   b=Reading(t+timedelta(seconds=4),'DAC_CONFIRMED','estimated',800,('MANUEL_REEL',1,'curve'),14_000_000_000,1,8_000_000_000,9_000_000_000,60,('MANUAL',9,1))
   e.observe(a,a.at,'UNCONFIGURED');e.observe(b,b.at,'UNCONFIGURED');self.assertEqual([x[2] for x in e.origin_pending],['MANUAL'])
 def test_missing_origin_never_invented_and_intermediate_writes_unknown(self):
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   a=Reading(t,'DAC_CONFIRMED','estimated',1000,('AUTO_REEL',1,'curve'),10_000_000_000,1,8_000_000_000,9_000_000_000,60,('SURPLUS',9,1,1))
   b=Reading(t+timedelta(seconds=4),'DAC_CONFIRMED','estimated',2000,('AUTO_REEL',1,'curve'),14_000_000_000,3,12_000_000_000,13_000_000_000,60,None)
   e.observe(a,a.at,'UNCONFIGURED');e.observe(b,b.at,'UNCONFIGURED');self.assertEqual(len(e.origin_pending),0);self.assertEqual(len([v for group,_ in e.pending for v in group]),1)
 def test_surplus_persists_and_is_ingested_once_by_135(self):
  import sqlite3
  from haos_diagnostic.app.surplus_cumul.cumulative import Ledger
  from haos_diagnostic.app.surplus_cumul.collector import ingest_persisted
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   a=Reading(t,'DAC_CONFIRMED','estimated',1200,('AUTO_REEL',1,'curve'),10_000_000_000,1,8_000_000_000,9_000_000_000,60,('SURPLUS',9,1,1))
   b=Reading(t+timedelta(seconds=4),'DAC_CONFIRMED','estimated',1800,('AUTO_REEL',1,'curve'),14_000_000_000,2,12_000_000_000,13_000_000_000,60,('SURPLUS',13,1,2))
   e.observe(a,a.at,'UNCONFIGURED');e.observe(b,b.at,'UNCONFIGURED');e.flush(b.at)
   with sqlite3.connect(e.path) as source,sqlite3.connect(':memory:',isolation_level=None) as db:
    ledger=Ledger(db,t);first=ingest_persisted(ledger,source,b.at);second=ingest_persisted(ledger,source,b.at)
    self.assertEqual(first['imported'],2);self.assertEqual(second['imported'],0)
    from decimal import Decimal
    value=ledger.summary('2027-01-01')['totals'][('all','boiler')]['kwh'];self.assertEqual(value,Decimal('0.001166666666666666666666666667'))
 def test_unqualified_energy_is_not_invented_as_grid(self):
  from haos_diagnostic.app.estimated_display import estimated_distribution
  total={'kwh':2.,'seconds':3600,'through':'2027-01-01T10:00:00+00:00'}
  result=estimated_distribution(total,None);self.assertEqual(result['boiler_kwh'],0);self.assertEqual(result['grid_kwh'],0);self.assertEqual(result['unknown_kwh'],2);self.assertEqual(result['grid_fallback_kwh'],0)
  share={'subset_of_boiler_total':True,'seconds':1800,'boiler_kwh':.4,'grid_kwh':.6,'unknown_kwh':0.,'total_kwh':1.}
  result=estimated_distribution(total,share);self.assertAlmostEqual(result['boiler_kwh'],.4);self.assertAlmostEqual(result['grid_kwh'],.6);self.assertAlmostEqual(result['unknown_kwh'],1.)
 def test_unknown_origin_survives_allowlisted_telemetry(self):
  from haos_diagnostic.app.telemetry_export import comfort_energy,comfort_diagnostic
  at=datetime(2027,1,1,10,tzinfo=timezone.utc);cutoff=at.isoformat()
  estimate={'estimated_origin':True,'subset_of_boiler_total':True,'boiler_kwh':.4,'grid_kwh':.6,'unknown_kwh':1.,'total_kwh':2.,'grid_fallback_kwh':0.,'surplus_convention_kwh':0.,'grid_reclassified_kwh':0.,'unattributed_before_estimation_kwh':1.}
  payload={'local_day':'2027-01-01','calculation_cutoff':cutoff,'boiler_total':{'kwh':2},'estimated_boiler_attribution':estimate}
  energy=comfort_energy(payload,at.timestamp());self.assertEqual(energy['estimated_origin']['unknown_kwh'],1.)
  out=comfort_diagnostic(energy);self.assertEqual(out['estimated_origin']['unknown_kwh'],1.);self.assertEqual(out['estimated_origin']['grid_kwh'],.6)
 def test_solar_command_display_without_grid_measurements(self):
  from haos_diagnostic.app.command_origin import StreamingDisplayWitness
  from haos_diagnostic.app.estimated_display import estimated_distribution
  with tempfile.TemporaryDirectory() as d:
   e=BoilerEnergy(SimpleNamespace(path=Path(d)/'history.db'));t=datetime(2027,1,1,tzinfo=timezone.utc)
   a=Reading(t,'DAC_CONFIRMED','estimated',1200,('AUTO_REEL',1,'curve'),10_000_000_000,1,8_000_000_000,9_000_000_000,60,('SURPLUS',9,1,1))
   b=Reading(t+timedelta(seconds=4),'DAC_CONFIRMED','estimated',1800,('AUTO_REEL',1,'curve'),14_000_000_000,2,12_000_000_000,13_000_000_000,60,('SURPLUS',13,1,2))
   e.observe(a,a.at,'UNCONFIGURED');e.observe(b,b.at,'UNCONFIGURED');e.flush(b.at);now=b.at+timedelta(seconds=1)
   witness=StreamingDisplayWitness(e.origin_spans_packed(now),detailed=False);total,share=e.daily(now,attribute=False,witness=witness)
   shown=estimated_distribution(total,share,witness);self.assertIsNotNone(shown);self.assertAlmostEqual(shown['boiler_kwh'],total['kwh']);self.assertAlmostEqual(shown['grid_kwh'],0)
if __name__=='__main__':unittest.main()
