"""Alpha.38: the PV balance diagnostic is read-only and preserves prior gates."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from haos_diagnostic.app.energy_balance import (
    DailyEnergyBalance, diagnostic_report, synchronized_sample)
from haos_diagnostic.app.history_store import HistoryStore


UTC = timezone.utc


class BalanceDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.store = HistoryStore(Path(self.directory.name) / 'history.sqlite')
        self.balance = DailyEnergyBalance(self.store)
        self.now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def sample_inputs(self, *, command=None, pv_at=None, pi_at=None, po_at=None):
        now = self.now
        pv_at = pv_at or now - timedelta(seconds=8)
        pi_at = pi_at or now - timedelta(seconds=5)
        po_at = po_at or now - timedelta(seconds=6)
        pv = {'status': 'OK', 'at': pv_at.isoformat(), 'value': 2200.,
              'valid_until': (pv_at + timedelta(seconds=120)).isoformat()}
        grid = {'status': 'OK', 'updated_at': now.isoformat(), 'meter_w': -500,
                'meter_age_s': 5, 'measurement_coverage': 'TWO_RECENT',
                'balance_grid_epoch': 0, 'sensors': {
                    'pi': {'health': 'FRESH', 'kw': 0., 'reported_at': pi_at.isoformat()},
                    'po': {'health': 'FRESH', 'kw': .5, 'reported_at': po_at.isoformat()}}}
        if command is None:
            command = (1000., now - timedelta(seconds=35), 'estimated',
                       (17, now - timedelta(seconds=35)))
        return pv, grid, command

    def test_bounded_report_handles_invalid_and_future_timestamp(self):
        report = diagnostic_report('OK', (self.now - timedelta(seconds=12)).isoformat(), self.now)
        self.assertEqual(report['age_seconds'], 12.)
        self.assertTrue(report['reported_at'].endswith('+00:00'))
        self.assertIsNone(diagnostic_report('INVALID', 'untrusted', self.now)['reported_at'])
        future = diagnostic_report('STALE', (self.now + timedelta(seconds=5)), self.now)
        self.assertEqual(future['age_seconds'], -5.)
        self.assertEqual(future['status'], 'STALE')

    def test_sources_and_rejections_are_visible_without_controls_or_tokens(self):
        pv, grid, command = self.sample_inputs()
        self.balance.observe_inputs(pv, grid, None, command, None, self.now)
        self.balance.reject('COMMAND_CHANGED_AFTER_REPORT')
        daily = self.balance.daily(self.now)
        inputs = daily['balance_diagnostic']['inputs']
        self.assertEqual(daily['balance_covered_seconds'], 0)
        self.assertEqual(inputs['sync_tolerance_seconds'], 15)
        self.assertEqual(inputs['report_spread_seconds'], 3.)
        self.assertEqual(inputs['boiler']['source'], 'estimated_dac')
        self.assertEqual(inputs['boiler']['status'], 'OK')
        self.assertEqual(inputs['pi']['age_seconds'], 5.)
        self.assertEqual(daily['balance_diagnostics_since_start'],
                         {'COMMAND_CHANGED_AFTER_REPORT': 1})
        self.assertEqual(daily['balance_diagnostic']['last_rejection']['reason'],
                         'COMMAND_CHANGED_AFTER_REPORT')
        encoded = json.dumps(daily, ensure_ascii=False)
        self.assertNotIn('token', encoded.lower())

    def test_missing_dac_estimate_is_explicit_and_does_not_change_outputs(self):
        pv, grid, _ = self.sample_inputs()
        self.balance.observe_inputs(pv, grid, None, None,
                                    'DAC_ACK_ABSENT_OR_STALE', self.now)
        inputs = self.balance.daily(self.now)['balance_diagnostic']['inputs']
        self.assertEqual(inputs['boiler']['status'], 'UNAVAILABLE')
        self.assertEqual(inputs['boiler']['source'], 'estimated_dac')
        self.assertEqual(inputs['boiler']['reason'], 'DAC_ACK_ABSENT_OR_STALE')
        self.assertIsNone(inputs['boiler']['reported_at'])

    def test_report_skew_is_recorded_without_relaxing_original_gate(self):
        pv, grid, command = self.sample_inputs(
            pv_at=self.now - timedelta(seconds=38))
        command = (command[0], self.now - timedelta(seconds=70), command[2], command[3])
        self.balance.observe_inputs(pv, grid, None, command, None, self.now)
        rejected = []
        sample = synchronized_sample(pv, grid, None, command,
                                     {'pv_self_consumption_topology_verified': True,
                                      'max_age_seconds': 120}, self.now,
                                     lambda reason: (rejected.append(reason), self.balance.reject(reason)))
        self.assertIsNone(sample)
        self.assertEqual(rejected, ['CLOCK_SKEW'])
        self.assertEqual(self.balance.daily(self.now)['balance_diagnostic']
                         ['inputs']['report_spread_seconds'], 33.)

    def test_valid_intervals_remain_visible_as_partial_coverage(self):
        pv, grid, command = self.sample_inputs()
        self.balance.observe_inputs(pv, grid, None, command, None, self.now)
        end = self.now - timedelta(seconds=30)
        old = (end, (end, end, end), (500., 700., 300., 700.),
               'estimated', 'same', 0, -500)
        new = (self.now, (self.now, self.now, self.now),
               (550., 720., 280., 650.), 'estimated', 'same', 0, -500)
        self.balance.observe(old)
        self.balance.observe(new)
        daily = self.balance.daily(self.now)
        self.assertFalse(daily['balance_complete'])
        self.assertEqual(daily['balance_covered_seconds'], 30.)
        self.assertEqual(daily['balance_diagnostics_since_start']['INTERVAL_ACCEPTED'], 1)
        self.assertEqual(daily['balance_diagnostic']['last_accepted']['reason'],
                         'INTERVAL_ACCEPTED')
        self.assertGreater(daily['covered_pv_kwh'], 0)

    def test_first_valid_anchor_is_not_miscounted_as_rejection(self):
        pv, grid, command = self.sample_inputs()
        self.balance.observe_inputs(pv, grid, None, command, None, self.now)
        anchor = (self.now, (self.now, self.now, self.now),
                  (550., 720., 280., 650.), 'estimated', 'same', 0, -500)
        self.balance.observe(anchor)
        status = self.balance.daily(self.now)
        self.assertEqual(status['balance_diagnostics_since_start'], {})
        self.assertEqual(status['balance_diagnostic']['last_event']['reason'],
                         'WAITING_NEXT_SAMPLE')


if __name__ == '__main__':
    unittest.main()
