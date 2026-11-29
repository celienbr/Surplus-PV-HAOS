"""Alpha.42: passive, non-authoritative two-plateau comparison tests."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from haos_diagnostic.app.energy_differential import PassiveDifferentialDiagnostic
from haos_diagnostic.app.energy_balance import DailyEnergyBalance, synchronized_sample
from haos_diagnostic.app.history_store import HistoryStore


UTC = timezone.utc
START = datetime(2026, 11, 29, 13, 0, tzinfo=UTC)


def point(second, command=500., load=600., *, pv=1000., revision=1,
          pv_at=None, epoch=0, spread=5., source='estimated'):
    return {'at': START+timedelta(seconds=second),
            'pv_at': START+timedelta(seconds=second-2 if pv_at is None else pv_at),
            'pv_w': pv, 'grid_w': load-pv, 'boiler_w': command,
            'revision': (revision, START+timedelta(seconds=second-15)),
            'grid_epoch': epoch, 'sync_spread_seconds': spread, 'source': source}


def same_revision_points(*args, **kwargs):
    """Each report keeps the same pre-existing DAC command ACK."""
    result = point(*args, **kwargs)
    result['revision'] = (kwargs.get('revision', 1), START-timedelta(seconds=40))
    return result


class PassiveDifferentialTests(unittest.TestCase):
    def setUp(self):
        self.diag = PassiveDifferentialDiagnostic()

    def feed(self, *inputs):
        for p in inputs:
            self.diag.observe(p)
        return self.diag.status()

    def pre(self):
        return self.feed(same_revision_points(0),same_revision_points(10))

    def test_two_stable_plateaux_produce_indicative_signed_deltas(self):
        self.pre()
        result = self.feed(same_revision_points(20, command=900, load=950, revision=2),
                           same_revision_points(30, command=900, load=940, revision=2))
        self.assertEqual(result['state'], 'COMPARISON_AVAILABLE')
        self.assertEqual(result['comparisons_since_start'], 1)
        c = result['last_comparison']
        self.assertEqual(c['command_delta_w'], 400.)
        self.assertEqual(c['observed_delta_w'], 345.)
        self.assertEqual(c['residual_w'], -55.)
        self.assertEqual(c['observed_to_command_ratio'], 0.863)
        self.assertEqual(c['method'], 'TWO_STABLE_PLATEAUS_INDICATIVE_ONLY')
        self.assertEqual(c['conclusion'], 'OBSERVED_TOTAL_LOAD_DELTA_NOT_BOILER_MEASUREMENT')
        json.dumps(result, allow_nan=False)

    def test_repeated_reports_do_not_create_duplicate_comparisons(self):
        self.pre()
        self.feed(same_revision_points(20, command=900, load=950, revision=2),
                  same_revision_points(30, command=900, load=950, revision=2))
        status = self.feed(same_revision_points(40, command=900, load=950, revision=2))
        self.assertEqual(status['comparisons_since_start'], 1)
        self.assertEqual(status['state'], 'WAITING_COMMAND_CHANGE')

    def test_opposite_direction_is_explicitly_inconclusive(self):
        self.pre()
        result = self.feed(same_revision_points(20, command=900, load=500, revision=2),
                           same_revision_points(30, command=900, load=500, revision=2))
        self.assertEqual(result['last_comparison']['observed_delta_w'], -100.)
        self.assertEqual(result['last_comparison']['conclusion'],
                         'DIRECTION_OPPOSITE_INCONCLUSIVE')

    def test_small_step_waits_for_larger_contrast_across_plateaux(self):
        self.pre()
        result = self.feed(same_revision_points(20, command=650, load=750, revision=2),
                           same_revision_points(30, command=650, load=750, revision=2))
        self.assertEqual(result['state'], 'COMMAND_CHANGE_TOO_SMALL')
        self.assertEqual(result['comparisons_since_start'], 0)
        result = self.feed(same_revision_points(40, command=850, load=900, revision=3),
                           same_revision_points(50, command=850, load=900, revision=3))
        self.assertEqual(result['last_comparison']['command_delta_w'], 350.)
        self.assertEqual(result['last_comparison']['observed_delta_w'], 300.)

    def test_stale_pv_report_cannot_form_a_plateau(self):
        self.feed(same_revision_points(0, pv_at=-2),
                  same_revision_points(10, pv_at=-2))
        self.assertEqual(self.diag.status()['state'], 'PV_REPORT_NOT_ADVANCING')
        self.assertEqual(self.diag.status()['comparisons_since_start'], 0)

    def test_unstable_load_is_not_mistaken_for_dac_response(self):
        self.feed(same_revision_points(0, load=600),
                  same_revision_points(10, load=695))
        self.assertEqual(self.diag.status()['state'], 'LOAD_NOT_STABLE')

    def test_pv_variability_inside_plateau_rejected(self):
        self.feed(same_revision_points(0, pv=1000, load=600),
                  same_revision_points(10, pv=1200, load=600))
        self.assertEqual(self.diag.status()['state'], 'PV_NOT_STABLE')

    def test_large_pv_change_between_plateaux_rejected(self):
        self.pre()
        result = self.feed(same_revision_points(20, command=900, load=950,
                                               pv=1500, revision=2),
                           same_revision_points(30, command=900, load=950,
                                                pv=1500, revision=2))
        self.assertEqual(result['state'], 'PV_CHANGED_TOO_MUCH')
        self.assertIsNone(result['last_comparison'])

    def test_report_gap_or_grid_epoch_cannot_cross_comparison(self):
        self.pre()
        result = self.feed(same_revision_points(220, command=900, load=950, revision=2),
                           same_revision_points(230, command=900, load=950, revision=2))
        self.assertEqual(result['comparisons_since_start'], 0)
        self.assertIsNone(result['last_comparison'])
        result = self.feed(same_revision_points(240, command=1200, load=1100,
                                               revision=3, epoch=1),
                           same_revision_points(250, command=1200, load=1100,
                                                revision=3, epoch=1))
        self.assertEqual(result['comparisons_since_start'], 0)

    def test_invalid_measured_and_skewed_sources_are_excluded(self):
        self.feed(same_revision_points(0, source='measured'),
                  same_revision_points(10, spread=31),
                  same_revision_points(20, pv=float('nan')))
        self.assertEqual(self.diag.status()['points_observed_since_start'], 0)
        json.dumps(self.diag.status(), allow_nan=False)

    def test_negative_total_load_is_not_used_as_reference(self):
        self.feed(same_revision_points(0, pv=100, load=-50),
                  same_revision_points(10, pv=100, load=-50))
        self.assertEqual(self.diag.status()['points_observed_since_start'], 0)
        self.assertEqual(self.diag.status()['state'], 'INVALID_POWER')

    def test_no_real_output_command_is_issued(self):
        self.pre()
        status = self.diag.status()
        self.assertNotIn('token', json.dumps(status).lower())
        self.assertEqual(status['comparisons_since_start'], 0)


class QualityGateIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.store = HistoryStore(Path(self.tmp.name) / 'history.sqlite')
        self.balance = DailyEnergyBalance(self.store)
        self.options = {'pv_self_consumption_topology_verified': True,
                        'max_age_seconds': 120}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def frame(self, at, command_w=787., pv_w=690., po_w=118., ack_at=None):
        ack_at = ack_at or at-timedelta(seconds=40)
        pv = {'status':'OK','value':pv_w,'at':(at-timedelta(seconds=3)).isoformat(),
              'valid_until':(at+timedelta(seconds=110)).isoformat()}
        grid = {'status':'OK','measurement_coverage':'ONE_RECENT',
                'meter_w':-round(po_w), 'meter_age_s':2,
                'updated_at':at.isoformat(), 'balance_grid_epoch':0,
                'sensors':{
                    'pi':{'kw':0.,'health':'STALE',
                          'reported_at':(at-timedelta(minutes=10)).isoformat()},
                    'po':{'kw':po_w/1000,'health':'FRESH',
                          'reported_at':(at-timedelta(seconds=5)).isoformat()}}}
        return pv,grid,(command_w,ack_at,'estimated',(9,ack_at))

    def test_inconsistent_absolute_balance_still_informs_passive_diagnostic(self):
        now = START+timedelta(minutes=3)
        pv, grid, command = self.frame(now)
        self.balance.observe_inputs(pv,grid,None,command,None,now)
        reasons = []
        sample = synchronized_sample(pv,grid,None,command,self.options,now,
                                     reasons.append,
                                     on_qualified_powers=self.balance.observe_differential_point)
        self.assertIsNone(sample)
        self.assertEqual(reasons,['BALANCE_INCONSISTENT'])
        diff = self.balance.daily(now)['balance_diagnostic']['differential']
        self.assertEqual(diff['points_observed_since_start'],1)
        self.assertEqual(diff['comparisons_since_start'],0)

    def test_rejected_source_never_informs_differential_monitor(self):
        now = START+timedelta(minutes=3)
        pv,grid,command=self.frame(now)
        pv['status']='STALE'
        reasons=[]
        self.assertIsNone(synchronized_sample(pv,grid,None,command,self.options,
                                              now,reasons.append,
                                              on_qualified_powers=(
                                                  self.balance.observe_differential_point)))
        self.assertEqual(reasons,['PV_INVALID_OR_STALE'])
        self.assertEqual(self.balance.daily(now)['balance_diagnostic']
                         ['differential']['points_observed_since_start'],0)

    def test_callback_error_never_changes_allocation_gate(self):
        now=START+timedelta(minutes=3)
        pv,grid,command=self.frame(now,command_w=100.,pv_w=2200.,po_w=200.)
        def failed_callback(_):
            raise RuntimeError('telemetry unavailable')
        result=synchronized_sample(pv,grid,None,command,self.options,now,
                                   on_qualified_powers=failed_callback)
        self.assertIsNotNone(result)


if __name__=='__main__':
    unittest.main()
