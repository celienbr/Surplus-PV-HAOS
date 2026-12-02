"""Visual-only estimates never relax the accepted energy ledger."""
from datetime import datetime, timedelta, timezone
import unittest

from haos_diagnostic.app.comfort_energy import partial_requested_energy
from haos_diagnostic.app.display_estimates import indicative_display
from haos_diagnostic.app.energy_balance import allocate


UTC = timezone.utc


class PartialRequests(unittest.TestCase):
    def test_integrates_only_observed_same_session_segments(self):
        start = datetime(2026, 11, 29, 10, tzinfo=UTC)
        def row(offset, watt, session):
            return ((start + timedelta(seconds=offset)).isoformat(), watt, session)
        rows = [row(0, 1000, 'A'), row(60, 1000, 'A'),
                row(600, 3000, 'A'), row(660, 3000, 'A'),
                row(720, 4000, 'B'), row(780, 4000, 'B')]
        energy, seconds = partial_requested_energy(rows, start, start + timedelta(seconds=1200))
        self.assertEqual(seconds, 180)
        self.assertAlmostEqual(energy, (1000+3000+4000)*60/3600000)

    def test_invalid_and_missing_are_not_zero_energy(self):
        start = datetime(2026, 11, 29, 10, tzinfo=UTC)
        def row(offset, watt):
            return ((start + timedelta(seconds=offset)).isoformat(), watt, 'A')
        self.assertEqual(partial_requested_energy([row(0, 900)], start, start + timedelta(seconds=120)), (None, 0))
        result = partial_requested_energy([row(0, 900), row(60, None), row(120, 0)],
                                          start, start + timedelta(seconds=130))
        self.assertEqual(result, (None, 0))

    def test_clips_at_local_day_start(self):
        start = datetime(2026, 11, 29, 10, tzinfo=UTC)
        rows = [((start - timedelta(seconds=60)).isoformat(), 1000, 'A'),
                ((start + timedelta(seconds=60)).isoformat(), 1000, 'A')]
        self.assertEqual(partial_requested_energy(rows, start, start + timedelta(seconds=70)),
                         (1000*60/3600000, 60))


class DisplayEstimates(unittest.TestCase):
    def result(self, pv=4, exported=1, requested=2, *, topology=True, intervals=None):
        return indicative_display(pv, exported, requested,
                                  request_seconds=1200, grid_seconds=3600,
                                  elapsed_seconds=7200, topology_verified=topology,
                                  intervals=intervals)

    def test_no_daily_hypothesis_without_intervals(self):
        r = self.result(intervals={'seconds': 0, 'status': 'NO_COMMON_INTERVALS'})
        self.assertEqual(r['pv_daily_kwh'], 4)
        self.assertEqual(r['requested_observed_kwh'], 2)
        self.assertEqual(r['export_shown_kwh'], 1)
        self.assertIsNone(r['pv_to_boiler_upper_kwh'])
        self.assertNotIn('interval_pv_boiler_kwh', r)
        self.assertNotIn('interval_boiler_pv_kwh', r)

    def test_only_common_intervals_with_unknown_remainder(self):
        r = self.result(intervals={'seconds': 90, 'boiler_pv': 0.1, 'boiler_grid': 0.2,
                                   'other_pv': 0.3, 'injection': 0.4})
        self.assertAlmostEqual(r['interval_boiler_unknown_kwh'], 1.7)
        self.assertAlmostEqual(r['interval_pv_unknown_kwh'], 3.2)
        self.assertAlmostEqual(sum(r[key] for key in ('interval_pv_boiler_kwh',
            'interval_pv_house_kwh', 'interval_pv_injection_kwh',
            'interval_pv_unknown_kwh')), r['pv_daily_kwh'])

    def test_missing_export_not_assumed_zero(self):
        r = self.result(exported=None)
        self.assertIsNone(r['export_shown_kwh'])
        self.assertIsNone(r['pv_to_boiler_upper_kwh'])

    def test_unknown_topology_disables_boiler_attribution(self):
        self.assertIsNone(self.result(topology=False)['pv_to_boiler_upper_kwh'])

    def test_export_exceeds_pv_no_clamping_as_good_balance(self):
        r = self.result(pv=0.5, exported=1)
        self.assertTrue(r['export_exceeds_pv'])
        self.assertIsNone(r['export_shown_kwh'])

    def test_unobserved_request_and_invalid_values(self):
        r = self.result(requested=None)
        self.assertIsNone(r['requested_observed_kwh'])
        self.assertIsNone(r['pv_to_boiler_upper_kwh'])
        self.assertIsNone(self.result(pv=float('nan'))['pv_daily_kwh'])
        self.assertIsNone(self.result(requested=False)['requested_observed_kwh'])
        self.assertIsNone(indicative_display(2, 1, 1, grid_seconds=0,
                                             request_seconds=60)['export_observed_kwh'])

    def test_strict_gate_is_unchanged_with_example_rejected_on_field(self):
        # Field Alpha.41: PV 690 W, signed grid -118 W, boiler DAC 787 W.
        self.assertIsNone(allocate(690, -118, 787))
        r = self.result(pv=0.69, exported=0.118, requested=0.787)
        self.assertEqual(r['kind'], 'indicative_interval_estimate')
        self.assertIsNone(r['pv_to_boiler_upper_kwh'])
        self.assertIsNone(allocate(690, -118, 787))


if __name__ == '__main__':
    unittest.main()
