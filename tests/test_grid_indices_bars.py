"""Recorded index deltas supplement (never control) the frozen energy view."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from haos_diagnostic.app import diagnostic_server as server
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.grid_indices import SENSORS, daily_counter_bars, observation
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots

PV = 'sensor.pv_today'
START = datetime(2026, 12, 7, 23, tzinfo=timezone.utc)
END = START+timedelta(hours=8)
CAPTURE = END+timedelta(seconds=20)


class IndexBars(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.store = HistoryStore(Path(work.name)/'history.sqlite')
        self.addCleanup(self.store.close)
        self.history = PVHistory(self.store, create=True)
        self.options = dict(pv_self_consumption_topology_verified=True,
                            pi_entity='sensor.gplugk_z_pi', po_entity='sensor.gplugk_z_po',
                            pv_actual_energy_today_entity=PV, weather_min_c=55)

    def put(self, kind, at, value, seen=None, *, override='HA'):
        self.history.record([dict(kind=kind, entity_id=SENSORS.get(kind, PV),
            at=at.isoformat(), observed_at=(seen or at).isoformat(), status='OK',
            reason='fixture', anchor=True, value=value, raw_numeric=value,
            unit_basis=override, original_unit='kWh')])

    def seed(self):
        self.put('today', START+timedelta(seconds=30), 0)
        self.put('today', END+timedelta(seconds=5), 4)
        for dt, value in [(-25, 200), (20, 200), (28800, 201), (28810, 201)]:
            self.put('grid_export', START+timedelta(seconds=dt), value)
        self.put('grid_import', START, 300)
        self.put('grid_import', END+timedelta(seconds=5), 302)

    def test_display_entry_point_and_delete_no_existing_data(self):
        self.seed()  # Several hours without power reports.
        pv = SimpleNamespace(history=self.history, snapshot=lambda _: {'today':
            dict(status='OK', at=(END+timedelta(seconds=5)).isoformat(), value=4)})
        diag = SimpleNamespace(history_store=self.store, energy_dashboard=None,
                               pv_actual=pv, energy_balance=None)
        with patch.object(server, 'plan_comfort', return_value={'energy_needed_kwh':0}):
            result = server.comfort_bar_data(diag, CAPTURE, 55, self.options, for_snapshot=True)
        bar = result['counter_pv']
        self.assertEqual((bar['export_kwh'],bar['import_kwh'],bar['unknown_kwh']), (1,2,3))
        self.assertEqual(bar['through'], (END+timedelta(seconds=5)).isoformat())
        self.assertEqual(sum(bar[k] for k in ('export_kwh','unknown_kwh','boiler_kwh','other_kwh')), 4)
        snapshots = DailyEnergySnapshots(self.store)
        prev = START-timedelta(days=1)
        snapshots.capture(prev, {'production_kwh':3})
        snapshots.capture(CAPTURE, result)
        self.put('today',CAPTURE+timedelta(minutes=10),8)
        snapshots.capture(CAPTURE+timedelta(minutes=10), {'counter_pv':{'corrupted':1}})
        self.assertEqual(snapshots.read('2026-12-08')['data']['counter_pv'],bar)
        self.assertNotIn('counter_pv',snapshots.read('2026-12-07')['data'])

    def test_missing_future_or_not_known_at_capture(self):
        self.put('today',START,0)
        self.put('today',END+timedelta(seconds=5),4)
        self.put('grid_export',START,100)
        self.put('grid_export',END,101)
        self.put('grid_export',END+timedelta(seconds=10),101,seen=CAPTURE+timedelta(seconds=1))
        self.put('grid_export',CAPTURE+timedelta(seconds=1),101)
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))

    def test_different_meter_does_not_mix(self):
        self.seed()
        self.options['po_entity'] = 'sensor.different_meter'
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))

    def test_unit_must_be_proved_or_explicit(self):
        entity = SENSORS['grid_export']
        state={'entity_id':entity,'state':'550.0','last_updated':END.isoformat(),
               'attributes':{'state_class':'measurement'}}
        self.assertIsNone(observation('grid_export',state,CAPTURE,'auto',120))
        self.assertEqual(observation('grid_export',state,CAPTURE,'Wh',120)['value'],.55)
        state['attributes']['unit_of_measurement']='kWh'
        self.assertEqual(observation('grid_export',state,CAPTURE,'auto',120)['value'],550)
        self.assertEqual(observation('grid_export',state,CAPTURE,'Wh',120)['status'],'INVALID')
        state['attributes']['unit_of_measurement']='W'
        self.assertEqual(observation('grid_export',state,CAPTURE,'auto',120)['status'],'INVALID')
        state['last_reported']=(CAPTURE+timedelta(seconds=1)).isoformat()
        self.assertIsNone(observation('grid_export',state,CAPTURE,'auto',120))

    def test_reset_jump_conflicts_reject_and_reconnect_recovers_valid_boundaries(self):
        self.seed()
        self.assertIsNotNone(daily_counter_bars(self.store,CAPTURE,self.options))
        self.put('grid_export',START+timedelta(hours=7), 180)
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))
        self.store.db.execute("DELETE FROM pv_actual_observations_v1 WHERE kind='grid_export' AND value=180")
        self.store.db.commit()
        self.assertIsNotNone(daily_counter_bars(self.store,CAPTURE,self.options))
        self.put('grid_export',END, 200.5)
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))

    def test_midnight_not_inferred_if_nonzero_delta_across_boundary(self):
        self.put('grid_export',START-timedelta(seconds=20),100)
        self.put('grid_export',START+timedelta(seconds=20),100.1)
        self.put('grid_export',END,101)
        self.put('today',START,0)
        self.put('today',END,4)
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))

    def test_different_index_unit_override_never_reused(self):
        self.put('grid_export',START,100,override='explicit')
        self.put('grid_export',END,101,override='explicit')
        self.put('today',START,0)
        self.put('today',END,4)
        self.assertIsNone(daily_counter_bars(self.store,CAPTURE,self.options))
        self.options['gplugk_energy_index_unit']='kWh'
        self.assertIsNotNone(daily_counter_bars(self.store,CAPTURE,self.options))


if __name__ == '__main__':
    unittest.main()
