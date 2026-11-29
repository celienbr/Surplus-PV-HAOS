"""Alpha.40: grid-time attribution against asynchronous PV and pre-DAC ACK.

Pure ledger tests: there is no DAC, GPIO, HA client or output operation.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haos_diagnostic.app.energy_balance import (
    BALANCE_SYNC_SECONDS, DailyEnergyBalance, synchronized_sample)
from haos_diagnostic.app.history_store import HistoryStore


class AsyncEnergyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.store = HistoryStore(Path(self.tmp.name) / 'balance.sqlite')
        self.balance = DailyEnergyBalance(self.store)
        self.start = datetime(2026, 11, 29, 13, 0, tzinfo=timezone.utc)
        self.options = {'pv_self_consumption_topology_verified': True,
                        'max_age_seconds': 60}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def grid(self, at, *, export=.5, import_w=0., epoch=0):
        stale = at - timedelta(minutes=7)
        return {
            'status': 'OK', 'measurement_coverage': 'ONE_RECENT',
            'updated_at': (at + timedelta(seconds=1)).isoformat(),
            'meter_age_s': 1., 'meter_w': round(1000 * (import_w-export)),
            'balance_grid_epoch': epoch,
            'sensors': {
                'pi': {'kw': import_w, 'health': 'STALE',
                       'reported_at': stale.isoformat()},
                'po': {'kw': export, 'health': 'FRESH',
                       'reported_at': at.isoformat()},
            },
        }

    @staticmethod
    def pv(at):
        return {'status': 'OK', 'at': at.isoformat(), 'value': 2200.,
                'valid_until': (at + timedelta(seconds=120)).isoformat()}

    @staticmethod
    def ack(watts, at):
        return (watts, at, 'estimated', (5, at))

    def enqueue(self, at, command, **kwargs):
        return self.balance.record_grid_event(self.grid(at, **kwargs), command, None)

    def consume(self, at, *, lag=16.1):
        return self.balance.consume_grid_events(
            self.pv(at + timedelta(seconds=lag)), None, self.options,
            at + timedelta(seconds=lag + .5))

    def test_report_delayed_16_seconds_is_accepted_as_historical_estimate(self):
        old_ack = self.start - timedelta(seconds=40)
        self.assertTrue(self.enqueue(self.start, self.ack(1000., old_ack)))
        sample = self.consume(self.start)
        self.assertIsNotNone(sample)
        self.assertEqual(sample[0], self.start)  # grid time, not newer PV time
        self.assertEqual(sample[7]['sync_spread_seconds'], 16.1)
        self.assertTrue(sample[7]['asynchronous'])
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=17))
                         ['balance_diagnostics_since_start'], {})

    def test_post_report_dac_update_is_attributed_to_next_grid_event(self):
        old_ack = self.start - timedelta(seconds=40)
        changed = self.start + timedelta(milliseconds=500)
        self.enqueue(self.start, self.ack(1000., old_ack))
        self.consume(self.start)
        # Fresh PV publications without a new gPlugK event must not erase
        # the historical anchor or produce repeated rejection counters.
        self.assertIsNone(self.consume(self.start+timedelta(seconds=8), lag=8))
        self.enqueue(self.start+timedelta(seconds=60), self.ack(1300., changed))
        self.consume(self.start+timedelta(seconds=60))
        result = self.balance.daily(self.start+timedelta(seconds=77))
        self.assertAlmostEqual(result['balance_covered_seconds'], 59.5)
        self.assertIn('ONE_RECENT', result['balance_source'])
        self.assertIn('30 s', result['balance_source'])
        self.assertEqual(result['balance_diagnostics_since_start']['INTERVAL_ACCEPTED'], 1)

    def test_no_grid_event_is_not_recounted_for_each_pv_poll(self):
        self.enqueue(self.start, self.ack(1000., self.start-timedelta(seconds=35)))
        self.consume(self.start)
        for second in (10, 15, 20, 25):
            self.consume(self.start+timedelta(seconds=second), lag=0)
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=26))
                         ['balance_diagnostics_since_start'], {})

    def test_grid_event_is_never_duplicated(self):
        cmd = self.ack(1000., self.start-timedelta(seconds=35))
        self.assertTrue(self.enqueue(self.start, cmd))
        self.assertFalse(self.enqueue(self.start, cmd))
        self.consume(self.start)
        self.assertFalse(self.enqueue(self.start, cmd))

    def test_event_older_than_30_seconds_from_pv_is_discarded(self):
        self.enqueue(self.start, self.ack(1000., self.start-timedelta(seconds=35)))
        self.assertIsNone(self.consume(self.start, lag=31))
        result = self.balance.daily(self.start+timedelta(seconds=32))
        self.assertEqual(result['balance_covered_seconds'], 0)
        self.assertEqual(result['balance_diagnostics_since_start']['GRID_EVENT_NO_PV_PAIR'], 1)

    def test_dac_ack_after_grid_report_remains_ineligible(self):
        self.enqueue(self.start, self.ack(1000., self.start+timedelta(seconds=.1)))
        self.assertIsNone(self.consume(self.start))
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=17))
                         ['balance_diagnostics_since_start']['COMMAND_CHANGED_AFTER_REPORT'], 1)

    def test_missing_prewrite_ack_does_not_estimate_power(self):
        self.balance.record_grid_event(self.grid(self.start), None,
                                       'DAC_NO_CONFIRMED_COMMAND')
        self.assertIsNone(self.consume(self.start))
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=17))
                         ['balance_diagnostics_since_start']['DAC_NO_CONFIRMED_COMMAND'], 1)

    def test_inactive_nonzero_is_rejected_even_with_historical_tolerance(self):
        cmd = self.ack(1000., self.start-timedelta(seconds=35))
        self.enqueue(self.start, cmd, import_w=.1)
        self.assertIsNone(self.consume(self.start))
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=17))
                         ['balance_diagnostics_since_start']['GRID_INACTIVE_DIRECTION_UNVERIFIED'], 1)

    def test_old_gplugk_epoch_does_not_span_invalid_network_period(self):
        cmd = self.ack(1000., self.start-timedelta(seconds=35))
        self.enqueue(self.start, cmd)
        self.consume(self.start)
        self.enqueue(self.start+timedelta(seconds=60), cmd, epoch=1)
        self.consume(self.start+timedelta(seconds=60))
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=77))
                         ['balance_diagnostics_since_start']['GRID_DIRECTION_OR_EPOCH_CHANGED'], 1)

    def test_original_15_second_direct_quality_gate_is_unchanged(self):
        old_ack = self.start-timedelta(seconds=35)
        grid = self.grid(self.start)
        pv = self.pv(self.start+timedelta(seconds=16.1))
        reasons = []
        self.assertIsNone(synchronized_sample(pv, grid, None,
                                              self.ack(1000.,old_ack), self.options,
                                              self.start+timedelta(seconds=17), reasons.append))
        self.assertEqual(reasons, ['CLOCK_SKEW'])
        self.assertEqual(BALANCE_SYNC_SECONDS, 30)

    def test_invalid_pv_clears_pending_events_and_old_anchor(self):
        cmd = self.ack(1000., self.start-timedelta(seconds=35))
        self.enqueue(self.start, cmd)
        self.consume(self.start)
        self.enqueue(self.start+timedelta(seconds=20), cmd)
        invalid = {'status':'CONFLICT', 'at':(self.start+timedelta(seconds=20)).isoformat()}
        self.assertIsNone(self.balance.consume_grid_events(
            invalid, None, self.options, self.start+timedelta(seconds=21)))
        self.assertIsNone(self.balance.previous)
        self.assertEqual(len(self.balance._grid_events), 0)
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=22))
                         ['balance_diagnostics_since_start']['PV_INVALID_OR_STALE'], 1)

    def test_queue_overflow_discards_unproven_middle(self):
        cmd = self.ack(1000., self.start-timedelta(seconds=35))
        for second in range(17):
            self.enqueue(self.start+timedelta(seconds=second), cmd)
        self.assertEqual(len(self.balance._grid_events), 1)
        self.assertEqual(self.balance.daily(self.start+timedelta(seconds=18))
                         ['balance_diagnostics_since_start']['GRID_EVENT_QUEUE_OVERFLOW'], 1)


if __name__ == '__main__':
    unittest.main()
