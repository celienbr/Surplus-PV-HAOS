from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from haos_diagnostic.app import diagnostic_server as srv
from haos_diagnostic.app.boiler_energy import BoilerEnergy, Reading, attribution, dac_reading, meter_reading
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
from haos_diagnostic.app.energy_balance import allocate
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.measurements import Measurement
from haos_diagnostic.app.power_curve import PowerCurve
from haos_diagnostic.app.pv_actual import read_observation


class BoilerEnergyTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = HistoryStore(Path(tmp.name) / 'history.db')
        self.addCleanup(self.store.close)
        self.energy = BoilerEnergy(self.store)
        self.at = datetime(2026, 12, 8, 10, tzinfo=timezone.utc)
        self.mode = ('AUTO_REEL', 3, ((0., 4.), (6000., 20.)))

    def time(self, seconds):
        return self.at + timedelta(seconds=seconds)

    def dac(self, seconds, watts=600, ack=0, writes=1, status='DAC_CONFIRMED', **changes):
        return replace(Reading(self.time(seconds), status, 'estimated', watts, self.mode,
                               int(seconds*1e9), writes, int(ack*1e9), int(ack*1e9), 15),
                       **changes)

    def record(self, *samples):
        for reading in samples:
            self.energy.observe(reading, reading.at, 'UNCONFIGURED')

    def total(self, cutoff=30):
        return self.energy.daily(self.time(cutoff), attribute=False)[0]

    def test_mid_interval_ack_is_integrated_as_step(self):
        self.record(self.dac(0), self.dac(4), self.dac(10, 1200, ack=7, writes=2))
        total = self.total()
        self.assertEqual(total['seconds'], 10)
        self.assertAlmostEqual(total['kwh']*3600000, 7800)
        self.assertEqual(total['source_seconds'], {'estimated': 10})
        self.assertEqual(total['continuity'], 'WRITE_BOUNDARY')

    def test_intermediate_writes_only_prove_last_suffix(self):
        self.record(self.dac(4), self.dac(10, 1200, ack=7, writes=3, started=6_999_000_000))
        total = self.total()
        self.assertEqual(total['seconds'], 3)
        self.assertAlmostEqual(total['kwh']*3600000, 3600)
        self.assertEqual(total['continuity'], 'INTERMEDIATE_WRITES_UNKNOWN')

    def test_gap_failure_expiry_and_restart_do_not_bridge(self):
        self.record(self.dac(0), self.dac(2), Reading(self.time(4), 'ACK_EXPIRED'),
                    self.dac(6, ack=5, writes=2), Reading(self.time(7), 'DAC_FAILED'),
                    self.dac(8, ack=8, writes=4), self.dac(16, ack=14, writes=5))
        self.assertEqual(self.total()['seconds'], 2)
        self.assertEqual(self.total()['continuity'], 'GAP_OR_CLOCK_CHANGE')
        self.assertEqual(self.total(4)['status'], 'ACK_EXPIRED')
        self.assertEqual(self.total(7)['status'], 'DAC_FAILED')
        self.energy.flush(self.time(16))
        self.energy = BoilerEnergy(self.store)
        self.record(self.dac(18, ack=17, writes=1), self.dac(20, ack=17, writes=1))
        self.assertEqual(self.total()['seconds'], 4)
        self.assertEqual(self.total(18)['continuity'], 'SESSION_START')

    def test_zero_and_backup_without_pv(self):
        self.assertIsNone(self.total()['kwh'])
        self.record(self.dac(0, 0, status='ZERO_CONFIRMED'),
                    self.dac(2, 0, status='ZERO_CONFIRMED'),
                    self.dac(5, 1200, ack=3, writes=2, status='BACKUP_CONFIRMED'))
        self.assertEqual(self.total(2)['kwh'], 0)
        self.assertEqual(self.total(2)['seconds'], 2)
        self.assertEqual(self.total()['status'], 'BACKUP_CONFIRMED')
        self.assertAlmostEqual(self.total()['kwh']*3600000, 2400)

    def test_mode_or_calibration_change_does_not_bridge(self):
        self.record(self.dac(0), self.dac(2, identity=('MANUEL_REEL', 4, None)))
        self.assertIsNone(self.total()['kwh'])
        self.assertEqual(self.total()['continuity'], 'MODE_OR_CALIBRATION_BOUNDARY')

    def test_snapshot_uses_comfort_report_cutoff_and_legacy_row_is_immutable(self):
        snaps = DailyEnergySnapshots(self.store)
        old = self.at - timedelta(days=1)
        snaps.capture(old, {'provided_kwh': 1.9})
        legacy = self.store.db.execute('SELECT * FROM daily_energy_snapshot_v1').fetchone()
        self.record(self.dac(0), self.dac(2), self.dac(4))
        diag = SimpleNamespace(energy_snapshots=snaps, lock=RLock(),
                               options={'weather_min_c': 55},
                               output=SimpleNamespace(lock=RLock(), max_age=60,
                                                      temperature=Measurement(55, self.time(2))))
        def bars(diag, cutoff, water, options, *, for_snapshot):
            self.assertTrue(for_snapshot)
            total, share = self.energy.daily(cutoff, attribute=False)
            return dict(boiler_total=total, boiler_attribution=share)
        with patch.object(srv, 'comfort_bar_data', side_effect=bars) as builder:
            srv.Diagnostic.capture_daily_energy(diag, self.time(4))
            self.record(self.dac(6))
            srv.Diagnostic.capture_daily_energy(diag, self.time(6))
            self.assertEqual(builder.call_count, 1)
        saved = snaps.read('2026-12-08')
        self.assertEqual(saved['captured_at'], self.time(2).isoformat())
        self.assertEqual(saved['data']['boiler_total']['seconds'], 2)
        self.assertEqual(self.total()['seconds'], 6)
        self.assertEqual(self.store.db.execute('SELECT * FROM daily_energy_snapshot_v1 '
                                               'ORDER BY local_day').fetchone(), legacy)
        self.assertEqual(DailyEnergySnapshots(self.store).read('2026-12-07')['data']['provided_kwh'], 1.9)

    def test_meter_qualification_and_source_change(self):
        def meter(seconds, watts):
            state = dict(entity_id='sensor.boiler', state=str(watts),
                         last_reported=self.time(seconds).isoformat(),
                         attributes=dict(unit_of_measurement='W', device_class='power',
                                         state_class='measurement'))
            return meter_reading(read_observation('power', 'sensor.boiler', state,
                                                 self.time(seconds), 10), self.time(seconds))
        self.record(meter(0, 100), meter(4, 300), self.dac(6, ack=5, writes=2),
                    meter(7, 0), meter(8, 0))
        result = self.total()
        self.assertEqual(result['source_seconds'], {'measured': 5})
        self.assertAlmostEqual(result['kwh']*3600000, 800)
        self.assertEqual(result['status'], 'ZERO_CONFIRMED')
        self.assertIsNone(meter(9, -1))

    def test_qualified_origin_is_restricted_to_matching_total_windows(self):
        def qualified(pv, grid, boiler, start=0, end=10):
            parts = allocate(pv, grid, boiler)
            return (self.time(start).isoformat(), self.time(end).isoformat(),
                    *(json.dumps([p, p]) for p in parts), 'estimated_asynchronous')
        window = [(self.time(0), self.time(7), 800, 800, 'estimated')]
        match = attribution(window, [qualified(1500, 100, 800)])
        self.assertEqual(match['seconds'], 7)
        self.assertAlmostEqual(match['boiler_kwh']*3600000/7, 700)
        self.assertEqual(match['grid_kwh'], 0)
        self.assertAlmostEqual(match['unknown_kwh']*3600000/7, 100)
        self.assertIsNone(attribution(window, [qualified(1500, 0, 900)]))
        solar = attribution(window, [qualified(1500, 0, 800)])
        self.assertAlmostEqual(solar['boiler_kwh'], solar['total_kwh'])
        self.assertIsNone(attribution(window, [qualified(1500, 0, 800, 7, 10)]))

    def test_dac_qualification_uses_ack_and_validated_curve(self):
        curve = PowerCurve([(0, 4), (6000, 20)], source='measurement', validated=True)
        dac_state = {'driver': 'gp8600', 'ready': True, 'last_acknowledged_ma': 8}
        output = SimpleNamespace(
            lock=RLock(), last_i2c={'start_ns': 0, 'end_ns': 1, 'result': 'ACK'},
            energy_command=(8, self.at), mode='AUTO_REEL', revision=3, power_curve=curve,
            i2c_writes=1, enabled=True, auto_suspended=False, requested_ma=8, error=None,
            dac=SimpleNamespace(snapshot=lambda: dac_state))
        with patch('haos_diagnostic.app.boiler_energy.monotonic_ns', return_value=2):
            reading = dac_reading(output, 15, backup=True)
            self.assertEqual((reading.status, reading.watts), ('BACKUP_CONFIRMED', 1500))
            output.requested_ma = 9
            self.assertEqual(dac_reading(output, 15).status, 'INCOMPATIBLE')
            output.energy_command = None
            self.assertEqual(dac_reading(output, 15).status, 'ACK_ABSENT')
            output.last_i2c['result'] = 'ERROR'
            self.assertEqual(dac_reading(output, 15).status, 'DAC_FAILED')
            output.last_i2c['result'] = 'ACK'
            output.energy_command = (0, self.at)
            output.requested_ma = dac_state['last_acknowledged_ma'] = 0
            output.enabled = False
            self.assertEqual(dac_reading(output, 15).status, 'ZERO_CONFIRMED')
        with patch('haos_diagnostic.app.boiler_energy.monotonic_ns', return_value=16_000_000_000):
            self.assertEqual(dac_reading(output, 15).status, 'ACK_EXPIRED')
