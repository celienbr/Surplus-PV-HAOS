"""Display-only historical PV counter fallback (#109)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from haos_diagnostic.app import diagnostic_server as server
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.history_store import HistoryStore

ENTITY='sensor.pv_today'
T=datetime(2026,12,4,15,12,tzinfo=timezone.utc)
PARTIAL={'covered_production_kwh':.166,'covered_other_pv_kwh':.086,
         'covered_pv_kwh':.043,'covered_injection_kwh':.037}

class FrozenPV(unittest.TestCase):
    def setUp(self):
        work=TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.store=HistoryStore(Path(work.name)/'history.sqlite')
        self.addCleanup(self.store.close)
        self.history=PVHistory(self.store,create=True)
        self.options={'weather_min_c':55,'pv_actual_energy_today_entity':ENTITY}
        self.live={'status':'STALE','at':(T-timedelta(minutes=50)).isoformat(),'value':None}
        pv=SimpleNamespace(history=self.history,snapshot=lambda _:{'today':self.live})
        self.diag=SimpleNamespace(pv_actual=pv,history_store=None,
                                  energy_dashboard=None,energy_balance=SimpleNamespace(daily=lambda _:PARTIAL))
        mock=patch.object(server,'plan_comfort',return_value={'energy_needed_kwh':0})
        mock.start()
        self.addCleanup(mock.stop)

    def record(self, at, value, status='OK', entity=ENTITY, seen=None, kind='today'):
        self.history.record([dict(kind=kind,entity_id=entity,at=at.isoformat(),
            observed_at=(seen or at).isoformat(),status=status,reason=status,
            anchor=status=='OK',value=value if status=='OK' else None,raw_numeric=value)])

    def total(self, at=T, frozen=True):
        return server.comfort_bar_data(self.diag,at,55,self.options,for_snapshot=frozen)

    def test_frozen_daily_total_does_not_change_partial_allocations(self):
        at=T-timedelta(minutes=50)
        self.record(at,2.05)
        d=self.total()
        self.assertEqual(d['production_kwh'],2.05)
        self.assertEqual(d['production_through'],at.isoformat())
        self.assertEqual(d['production_total_context'],'HISTORY')
        self.assertIsNone(d['indicative_display']['pv_daily_kwh'])
        self.assertAlmostEqual(d['covered_production_kwh'],.166)
        self.assertNotIn('production_kwh',self.total(frozen=False))
        archive=DailyEnergySnapshots(self.store)
        archive.capture(T,d)
        self.record(T+timedelta(minutes=15),2.4)
        self.live.update(status='OK',at=(T+timedelta(minutes=15)).isoformat(),value=2.4)
        archive.capture(T+timedelta(minutes=15),self.total(T+timedelta(minutes=15)))
        self.assertEqual(archive.read('2026-12-04')['data']['production_kwh'],2.05)
        self.assertEqual(archive.read('2026-12-04')['data']['production_total_context'],'HISTORY')

    def test_no_future_or_late_seen_or_other_entity(self):
        self.record(T+timedelta(seconds=1),2.4)
        self.record(T-timedelta(minutes=10),2,seen=T+timedelta(seconds=1))
        self.record(T-timedelta(minutes=5),1.5,entity='sensor.another_day_counter')
        self.record(T-timedelta(minutes=3),5,kind='total')
        self.live.update(status='OK',at=(T+timedelta(seconds=1)).isoformat(),value=2.4)
        self.assertNotIn('production_kwh',self.total())
        self.assertEqual(self.total()['production_total_context'],'UNAVAILABLE_AT_FREEZE')

    def test_valid_zero_is_not_missing(self):
        self.record(T-timedelta(minutes=5),0)
        self.assertEqual(self.total()['production_kwh'],0)

    def test_old_and_yesterday_excluded(self):
        self.record(T-timedelta(hours=2,seconds=1),2.05)
        self.assertNotIn('production_kwh',self.total())
        midnight=datetime(2026,12,4,23,tzinfo=timezone.utc)
        self.record(midnight-timedelta(seconds=30),2.02)
        self.assertNotIn('production_kwh',self.total(midnight+timedelta(minutes=1)))

    def test_anomaly_or_conflict_blocks_older_sample(self):
        self.record(T-timedelta(minutes=15),2.05)
        self.record(T-timedelta(minutes=4),.05,status='CONFLICT')
        self.assertNotIn('production_kwh',self.total())
        self.record(T-timedelta(minutes=2),2.1)
        self.assertEqual(self.total()['production_kwh'],2.1)
        self.live['status']='ANOMALY'
        self.assertNotIn('production_kwh',self.total())

    def test_fresh_counter_kept_over_older_reading(self):
        self.record(T-timedelta(minutes=15),2.05)
        self.live.update(status='OK',at=T.isoformat(),value=2.2)
        self.assertEqual(self.total()['production_kwh'],2.2)
        self.assertNotIn('production_total_context',self.total())

    def test_unconfigured_does_not_use_previous_entity(self):
        self.record(T-timedelta(minutes=5),2.05)
        self.options['pv_actual_energy_today_entity']=''
        self.assertNotIn('production_kwh',self.total())
