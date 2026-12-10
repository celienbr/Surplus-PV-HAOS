"""Receipt-time boundaries for the strict ledger, on an isolated SQLite store."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from haos_diagnostic.app.boiler_energy import BoilerEnergy, Reading
from haos_diagnostic.app.grid_indices import SENSORS
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.diagnostic_server import comfort_bar_data
from haos_diagnostic.app.energy_balance import DailyEnergyBalance, synchronized_sample
from haos_diagnostic.app.history_store import HistoryStore


class StrictCutoff(TestCase):
    midnight = datetime(2026, 12, 8, 23, tzinfo=timezone.utc)
    options = {'pv_self_consumption_topology_verified': True, 'max_age_seconds': 60,
               'weather_min_c': 55}

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = HistoryStore(Path(tmp.name) / 'history.sqlite')
        self.addCleanup(self.store.close)
        self.balance = DailyEnergyBalance(self.store)
        self.diag = SimpleNamespace(history_store=None, energy_balance=self.balance,
                                    energy_dashboard=None, pv_actual=SimpleNamespace(
                                        snapshot=lambda _: {'today': {'status': 'UNCONFIGURED'}}))

    def time(self, second):
        return self.midnight + timedelta(seconds=second)

    def record(self, second, received, watts=1800, *, grid_seen=None, meter_seen=None,
               process=None, unknown=None, queued=True, estimate_seen=None, boiler_w=0, import_w=0):
        at = self.time(second)
        channel = dict(kw=0, health='FRESH', reported_at=at.isoformat())
        grid = dict(status='OK', meter_w=import_w, measurement_coverage='TWO_RECENT',
                    updated_at=self.time(second if grid_seen is None else grid_seen).isoformat(),
                    meter_age_s=0, balance_grid_epoch=1, sensors={'pi': dict(channel, kw=import_w/1000), 'po': channel})
        sensor = dict(at=at.isoformat(), valid_until=self.time(second+60).isoformat(), status='OK')
        pv = dict(sensor, value=watts, observed_at=self.time(received).isoformat())
        meter = dict(sensor, value=boiler_w, observed_at=self.time(second if meter_seen is None else meter_seen).isoformat())
        if unknown == 'meter':
            del meter['observed_at']
        if unknown == 'pv':
            del pv['observed_at']
        command = command_seen = None
        if estimate_seen is not None:
            changed = self.time(-1)
            command = (0, changed, 'estimated', (1, changed))
            command_seen = self.time(estimate_seen)
            meter = None
        now = self.time(received if process is None else process)
        if queued:
            self.assertTrue(self.balance.record_grid_event(grid, command, None, command_observed_at=command_seen))
            sample = self.balance.consume_grid_events(pv, meter, self.options, now)
        else:
            sample = synchronized_sample(pv, grid, meter, command, self.options, now,
                                         command_observed_at=command_seen)
            self.balance.observe(sample)
        self.assertIsNotNone(sample)

    def frozen(self, second):
        return comfort_bar_data(self.diag, self.midnight + timedelta(seconds=second), None,
                                self.options, for_snapshot=True)

    def test_import_before_freeze_after_last_reported_coverage(self):
        # Seconds since local midnight in December (Europe/Zurich).
        before, freeze = 14*3600, 16*3600 + 13*60
        self.diag.boiler_energy = BoilerEnergy(self.store)
        for start, qualified in ((before, True), (before+120, False), (freeze+60, True)):
            for second in (start, start+10):
                at = self.time(second)
                self.record(second, second, watts=0, import_w=600, boiler_w=600,
                            unknown=None if qualified else 'meter')
                self.diag.boiler_energy.observe(Reading(at, 'METER_CONFIRMED', 'measured', 600,
                                                        ('sensor.boiler', 'W'), ttl=60), at, 'OK')
        for cutoff, duration in ((freeze, 10), (freeze+70, 20)):
            result = self.frozen(cutoff)
            share = result['boiler_attribution']
            self.assertEqual(share['seconds'], duration)
            self.assertAlmostEqual(share['grid_kwh'], duration*600/3600000)
            self.assertEqual(share['boiler_kwh'], 0)
            self.assertGreater(result['boiler_total']['kwh'], share['total_kwh'])
        self.assertEqual(self.frozen(freeze)['boiler_attribution']['through'], self.time(before+10).isoformat())
        self.options = dict(self.options, pv_self_consumption_topology_verified=False)
        self.assertIsNone(self.frozen(freeze)['boiler_attribution'])

    def test_known_zero_at_exact_cutoff(self):
        self.record(0, 1, 0)
        self.record(20, 25, 0)
        data = self.frozen(25)
        self.assertEqual(data['production_kwh'], 0)
        self.assertEqual(data['balance_covered_seconds'], 20)

    def test_keep_only_known_prefix(self):
        self.record(0, 1)
        self.record(10, 12)
        self.record(20, 26)
        data = self.frozen(25)
        self.assertEqual(data['balance_covered_seconds'], 10)
        self.assertAlmostEqual(data['covered_production_kwh'], 0.005)
        self.assertAlmostEqual(data['production_kwh'], 0.005)
        self.assertEqual(data['through'], self.time(10).isoformat())
        self.assertAlmostEqual(self.balance.daily(self.midnight+timedelta(seconds=26))['production_kwh'], 0.01)

    def test_exact_boundary_and_one_microsecond_before_both_acquisitions(self):
        self.record(0, 0)
        self.record(20, 20, grid_seen=25, process=35)
        self.assertEqual(self.frozen(24.999999)['balance_covered_seconds'], 0)
        self.assertAlmostEqual(self.frozen(25)['production_kwh'], 0.01)

    def test_synchronous_meter_received_after_cutoff(self):
        self.record(0, 0, queued=False)
        self.record(20, 20, meter_seen=25.000001, process=30, queued=False)
        self.assertIsNone(self.frozen(25).get('production_kwh'))
        self.assertEqual(self.frozen(25.000001)['balance_covered_seconds'], 20)
        self.assertAlmostEqual(self.balance.daily(self.time(30))['production_kwh'], 0.01)

    def test_estimate_qualification_must_be_known_even_if_command_is_old(self):
        self.record(0, 0, estimate_seen=0)
        self.record(20, 20, estimate_seen=26, process=26)
        self.assertEqual(self.frozen(25)['balance_covered_seconds'], 0)
        self.assertAlmostEqual(self.frozen(26)['production_kwh'], 0.01)

    def test_unknown_left_and_right_source_provenance(self):
        self.record(0, 0, unknown='pv')
        self.record(10, 10)
        self.record(20, 20, unknown='meter')
        self.assertAlmostEqual(self.balance.daily(self.time(22))['production_kwh'], 0.01)
        data = self.frozen(22)
        self.assertEqual(data['balance_covered_seconds'], 0)
        self.assertIsNone(data.get('covered_production_kwh'))
        self.assertIsNone(data.get('production_kwh'))

    def test_all_frozen_views_keep_independent_totals_and_only_known_strict_share(self):
        self.diag.history_store = self.store
        self.diag.boiler_energy = BoilerEnergy(self.store)
        history = PVHistory(self.store, create=True)
        self.options = dict(self.options, pi_entity='sensor.gplugk_z_pi', po_entity='sensor.gplugk_z_po',
                            pv_actual_energy_today_entity='sensor.today', pv_actual_power_entity='sensor.pv')
        for second in (0, 10, 20):
            at = self.time(second)
            stamp = at.isoformat()
            self.record(second, second, boiler_w=600, meter_seen=26 if second == 20 else second,
                        process=26 if second == 20 else second)
            self.diag.boiler_energy.observe(Reading(at, 'METER_CONFIRMED', 'measured', 600,
                                                    ('sensor.boiler', 'W'), ttl=60), at, 'OK')
            with self.store.db:
                self.store.db.execute("INSERT INTO measurements VALUES (?, 0, 0, 'OK', 'TWO_RECENT')", (stamp,))
                self.store.db.execute("INSERT INTO comfort_energy_samples VALUES (?, ?, 'session')", (stamp, 600))
            for kind, entity, value in [('power', 'sensor.pv', 1800), ('today', 'sensor.today', second/2000),
                                        ('grid_export', SENSORS['grid_export'], 0)]:
                history.record([dict(kind=kind, entity_id=entity, at=stamp, observed_at=stamp,
                                     anchor=True, status='OK', reason='fixture', value=value, raw_numeric=value,
                                     unit_basis='HA', original_unit='W' if kind == 'power' else 'kWh')])
        direct = comfort_bar_data(self.diag, self.time(26), None, self.options)
        frozen = self.frozen(25)
        for data, seconds in ((direct, 20), (frozen, 10)):
            for key in ('unified_pv', 'counter_pv'):
                self.assertEqual(data[key]['attributed_seconds'], seconds)
                self.assertAlmostEqual(data[key]['boiler_kwh'], 600*seconds/3600000)
            self.assertEqual(data['boiler_attribution']['seconds'], seconds)
            self.assertEqual(data['balance_covered_seconds'], seconds)
            self.assertAlmostEqual(data['covered_production_kwh'], 1800*seconds/3600000)
            self.assertEqual(data['boiler_total']['seconds'], 20)
            self.assertEqual(data['site_pv']['seconds'], 20)
            self.assertAlmostEqual(data['counter_pv']['production_kwh'], .01)

