"""Alpha.39: historical attribution with a stale inactive gPlugK zero.

Only read-only energy attribution is exercised; no DAC or output object exists.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haos_diagnostic.app.energy_balance import DailyEnergyBalance, synchronized_sample
from haos_diagnostic.app.history_store import HistoryStore


class OneRecentBalanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.store = HistoryStore(Path(self.tmp.name) / 'balance.sqlite')
        self.balance = DailyEnergyBalance(self.store)
        self.now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        self.options = {'pv_self_consumption_topology_verified': True,
                        'max_age_seconds': 60}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def frame(self, now, *, active='po', inactive=0., source_age=4,
              command_at=None, command_w=1000., grid_epoch=0):
        pv_at = now - timedelta(seconds=source_age)
        active_at = now - timedelta(seconds=2)
        stale_at = now - timedelta(seconds=85)
        pi_kw = inactive if active == 'po' else 1.
        po_kw = .5 if active == 'po' else inactive
        pi_fresh = active == 'pi'
        po_fresh = active == 'po'
        sensors = {
            'pi': {'kw': pi_kw, 'health': 'FRESH' if pi_fresh else 'STALE',
                   'reported_at': (active_at if pi_fresh else stale_at).isoformat()},
            'po': {'kw': po_kw, 'health': 'FRESH' if po_fresh else 'STALE',
                   'reported_at': (active_at if po_fresh else stale_at).isoformat()},
        }
        grid_w = round(1000*(pi_kw-po_kw))
        grid = {'status': 'OK', 'measurement_coverage': 'ONE_RECENT',
                'meter_w': grid_w, 'meter_age_s': 2,
                'updated_at': now.isoformat(), 'balance_grid_epoch': grid_epoch,
                'sensors': sensors}
        pv = {'status': 'OK', 'at': pv_at.isoformat(), 'value': 2200.,
              'valid_until': (pv_at + timedelta(seconds=120)).isoformat()}
        # One stable confirmed command for consecutive observations.
        command_at = command_at or self.now - timedelta(seconds=40)
        command = (command_w, command_at, 'estimated', (5, command_at))
        return pv, grid, command

    def sample(self, now, **kwargs):
        pv, grid, command = self.frame(now, **kwargs)
        reasons = []
        self.balance.observe_inputs(pv, grid, None, command, None, now)
        sample = synchronized_sample(pv, grid, None, command, self.options,
                                     now, reasons.append)
        return sample, reasons

    def test_export_with_stale_pi_zero_is_accepted(self):
        sample, reasons = self.sample(self.now)
        self.assertIsNotNone(sample)
        self.assertEqual(reasons, [])
        self.assertEqual(sample[7]['coverage'], 'ONE_RECENT')
        self.assertEqual(sample[1][1], sample[1][2])
        self.assertEqual(sample[6], -500)
        diagnostic = self.balance.daily(self.now)['balance_diagnostic']['inputs']
        self.assertEqual(diagnostic['report_spread_seconds'], 2.)
        self.assertEqual(diagnostic['raw_report_spread_seconds'], 83.)

    def test_import_with_stale_po_zero_is_accepted_for_history_only(self):
        sample, reasons = self.sample(self.now, active='pi')
        self.assertIsNotNone(sample)
        self.assertEqual(reasons, [])
        self.assertEqual(sample[6], 1000)

    def test_stale_opposite_nonzero_is_rejected(self):
        sample, reasons = self.sample(self.now, inactive=.1)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['GRID_INACTIVE_DIRECTION_UNVERIFIED'])

    def test_active_report_and_pv_must_still_be_within_15_seconds(self):
        sample, reasons = self.sample(self.now, source_age=30)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['CLOCK_SKEW'])

    def test_no_extrapolation_across_unreported_gap(self):
        first, _ = self.sample(self.now)
        second, _ = self.sample(self.now + timedelta(minutes=4))
        self.balance.observe(first)
        self.balance.observe(second)
        self.assertEqual(self.balance.daily(self.now + timedelta(minutes=4))
                         ['balance_covered_seconds'], 0)
        self.assertEqual(self.balance.daily(self.now + timedelta(minutes=4))
                         ['balance_diagnostics_since_start']['INTERVAL_INVALID_OR_TOO_LONG'], 1)

    def test_one_recent_intervals_create_positive_partial_coverage(self):
        first, _ = self.sample(self.now)
        later = self.now + timedelta(seconds=20)
        second, _ = self.sample(later)
        self.balance.observe(first)
        self.balance.observe(second)
        result = self.balance.daily(later)
        self.assertEqual(result['balance_covered_seconds'], 20.)
        self.assertFalse(result['balance_complete'])
        self.assertGreater(result['covered_pv_kwh'], 0)
        self.assertIn('ONE_RECENT', result['balance_source'])

    def test_dac_transition_is_clipped_after_confirmed_change(self):
        first, _ = self.sample(self.now)
        later = self.now + timedelta(seconds=20)
        change = self.now + timedelta(seconds=9)
        second, _ = self.sample(later, command_at=change, command_w=1300.)
        self.balance.observe(first)
        self.balance.observe(second)
        result = self.balance.daily(later)
        self.assertAlmostEqual(result['balance_covered_seconds'], 9.)
        self.assertIn('INTERVAL_ACCEPTED', result['balance_diagnostics_since_start'])
        self.assertLess(result['balance_covered_seconds'], 20.)

    def test_command_newer_than_all_measurements_is_rejected(self):
        future = self.now - timedelta(seconds=1)
        sample, reasons = self.sample(self.now, command_at=future)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['COMMAND_CHANGED_AFTER_REPORT'])

    def test_pv_only_after_command_does_not_validate_grid_response(self):
        pv, grid, _ = self.frame(self.now, source_age=1)
        ack = self.now - timedelta(seconds=1, milliseconds=500)
        command = (1000., ack, 'estimated', (5, ack))
        reasons = []
        sample = synchronized_sample(pv, grid, None, command, self.options,
                                     self.now, reasons.append)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['COMMAND_CHANGED_AFTER_REPORT'])

    def test_missing_command_remains_rejected(self):
        pv, grid, _ = self.frame(self.now)
        reasons = []
        sample = synchronized_sample(pv, grid, None, None, self.options,
                                     self.now, reasons.append)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['DAC_ESTIMATE_UNAVAILABLE'])

    def test_invalid_topology_remains_rejected(self):
        pv, grid, command = self.frame(self.now)
        reasons = []
        sample = synchronized_sample(pv, grid, None, command, {
            **self.options, 'pv_self_consumption_topology_verified': False},
            self.now, reasons.append)
        self.assertIsNone(sample)
        self.assertEqual(reasons, ['TOPOLOGY_UNVERIFIED'])

    def test_ack_outside_interval_does_not_invent_transition_energy(self):
        first, _ = self.sample(self.now)
        later = self.now + timedelta(seconds=20)
        second, _ = self.sample(later, command_at=self.now - timedelta(seconds=2),
                                command_w=1400.)
        self.balance.observe(first)
        self.balance.observe(second)
        result = self.balance.daily(later)
        self.assertEqual(result['balance_covered_seconds'], 0)
        self.assertEqual(result['balance_diagnostics_since_start']
                         ['COMMAND_TRANSITION_UNCOVERED'], 1)


if __name__ == '__main__':
    unittest.main()
