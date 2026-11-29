"""Alpha.41 diagnostic only: replay rejected operands without altering gates."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from haos_diagnostic.app.energy_balance import (
    DailyEnergyBalance, allocate, diagnostic_powers, synchronized_sample)
from haos_diagnostic.app.history_store import HistoryStore


class PowerDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.store = HistoryStore(Path(self.tmp.name) / 'balance.sqlite')
        self.balance = DailyEnergyBalance(self.store)
        self.now = datetime(2026, 11, 29, 13, 27, 16, tzinfo=timezone.utc)
        self.grid_at = self.now - timedelta(seconds=13)
        self.pv_at = self.now - timedelta(seconds=3)
        self.ack_at = self.now - timedelta(seconds=50)
        self.options = {'pv_self_consumption_topology_verified': True,
                        'max_age_seconds': 120}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def inputs(self, pv_w=1000., po_kw=.2, boiler_w=1000.):
        pv = {'status': 'OK', 'value': pv_w,
              'at': self.pv_at.isoformat(),
              'valid_until': (self.now+timedelta(seconds=120)).isoformat()}
        pi = {'kw': 0., 'health': 'STALE',
              'reported_at': (self.now-timedelta(minutes=15)).isoformat()}
        po = {'kw': po_kw, 'health': 'FRESH',
              'reported_at': self.grid_at.isoformat()}
        grid = {'status':'OK', 'measurement_coverage':'ONE_RECENT',
                'updated_at': self.now.isoformat(),
                'meter_w': round(-1000*po_kw), 'meter_age_s': 13,
                'balance_grid_epoch': 0, 'sensors': {'pi':pi, 'po':po}}
        cmd = (boiler_w, self.ack_at, 'estimated', (4, self.ack_at))
        return pv, grid, cmd

    def test_negative_other_load_records_exact_watts_and_original_rejection(self):
        pv, grid, command = self.inputs()
        self.balance.observe_inputs(pv, grid, None, command, None, self.now,
                                    sync_limit_seconds=30)
        reasons = []
        result = synchronized_sample(pv, grid, None, command, self.options,
                                     self.now, lambda code: (reasons.append(code),
                                                             self.balance.reject(code)),
                                     sync_limit_seconds=30, grid_anchor=True)
        self.assertIsNone(result)
        self.assertEqual(reasons, ['BALANCE_INCONSISTENT'])
        report = self.balance.daily(self.now)
        self.assertEqual(report['balance_covered_seconds'], 0)
        inconsistent = report['balance_diagnostic']['last_balance_inconsistent']
        self.assertEqual(inconsistent['checked_at'], self.now.isoformat())
        p = inconsistent['powers']
        self.assertEqual((p['pv_w'], p['pi_w'], p['po_w'], p['grid_w']),
                         (1000., 0., 200., -200.))
        self.assertEqual((p['boiler_w'], p['other_w'], p['injection_w']),
                         (1000., -200., 200.))
        self.assertEqual(p['violations'], ['OTHER_LOAD_NEGATIVE'])
        self.assertEqual(p['boiler_source'], 'estimated_dac')
        self.assertEqual(report['balance_diagnostics_since_start'],
                         {'BALANCE_INCONSISTENT': 1})

    def test_export_exceeding_pv_has_two_independent_explanations(self):
        pv, grid, cmd = self.inputs(pv_w=100., po_kw=.2, boiler_w=0.)
        p = diagnostic_powers(pv, grid['sensors']['pi'], grid['sensors']['po'], None, cmd)
        self.assertEqual(p['other_w'], -100.)
        self.assertEqual(p['injection_w'], 200.)
        self.assertEqual(p['violations'], ['OTHER_LOAD_NEGATIVE', 'EXPORT_EXCEEDS_PV'])
        self.assertIsNone(allocate(100., -200., 0.))

    def test_consistent_case_has_no_inconsistency_and_same_allocation(self):
        pv, grid, cmd = self.inputs(pv_w=2200., po_kw=.5, boiler_w=1000.)
        p = diagnostic_powers(pv, grid['sensors']['pi'], grid['sensors']['po'], None, cmd)
        self.assertEqual(p['other_w'], 700.)
        self.assertEqual(p['violations'], [])
        self.assertIsNotNone(synchronized_sample(pv, grid, None, cmd, self.options,
                                                  self.now, sync_limit_seconds=30))
        self.assertIsNotNone(allocate(2200., -500., 1000.))

    def test_missing_dac_never_becomes_zero(self):
        pv, grid, _ = self.inputs()
        self.balance.observe_inputs(pv, grid, None, None, 'DAC_NO_CONFIRMED_COMMAND',
                                    self.now)
        p = self.balance.daily(self.now)['balance_diagnostic']['inputs']['powers']
        self.assertIsNone(p['boiler_w'])
        self.assertIsNone(p['other_w'])
        self.assertEqual(p['violations'], [])

    def test_nonfinite_bool_and_huge_inputs_are_null_not_json_nan(self):
        pv, grid, cmd = self.inputs()
        pv['value'] = float('nan')
        grid['sensors']['pi']['kw'] = True
        cmd = (10**1000, self.ack_at, 'estimated', (4, self.ack_at))
        p = diagnostic_powers(pv, grid['sensors']['pi'], grid['sensors']['po'], None, cmd)
        self.assertIsNone(p['pv_w'])
        self.assertIsNone(p['pi_w'])
        self.assertIsNone(p['boiler_w'])
        self.assertIsNone(p['other_w'])
        json.dumps(p, allow_nan=False)

    def test_measured_boiler_provenance_is_preserved(self):
        pv, grid, cmd = self.inputs()
        p = diagnostic_powers(pv, grid['sensors']['pi'], grid['sensors']['po'],
                              {'value': 750.}, cmd)
        self.assertEqual(p['boiler_source'], 'measured')
        self.assertEqual(p['boiler_w'], 750.)
        self.assertEqual(p['other_w'], 50.)

    def test_last_inconsistency_retained_after_other_rejection(self):
        pv, grid, cmd = self.inputs()
        self.balance.observe_inputs(pv, grid, None, cmd, None, self.now)
        self.balance.reject('BALANCE_INCONSISTENT')
        later = self.now + timedelta(seconds=20)
        pv['value'] = 2200.
        self.balance.observe_inputs(pv, grid, None, cmd, None, later)
        self.balance.reject('CLOCK_SKEW')
        result = self.balance.daily(later)['balance_diagnostic']
        self.assertEqual(result['last_balance_inconsistent']['powers']['other_w'], -200.)
        self.assertEqual(result['inputs']['powers']['other_w'], 1000.)
        self.assertEqual(result['last_rejection']['reason'], 'CLOCK_SKEW')


if __name__ == '__main__':
    unittest.main()
