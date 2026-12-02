"""Regression scenarios for #82/#85 — no DAC or GPIO."""
import unittest
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from haos_diagnostic.app.interval_display_energy import estimate, daily_interval_estimate
from haos_diagnostic.app.display_estimates import indicative_display


class Alpha51EnergyTest(unittest.TestCase):
    def test_no_daily_ceiling(self):
        r = indicative_display(7.2, .6, 7.7, request_seconds=574*60,
                               grid_seconds=571*60, elapsed_seconds=964*60,
                               topology_verified=True)
        self.assertIsNone(r['pv_to_boiler_upper_kwh'])
        self.assertNotIn('interval_boiler_pv_kwh', r)

    def test_stop_and_appoint(self):
        start = datetime(2026, 12, 2, tzinfo=timezone.utc)
        now = start + timedelta(seconds=180)
        def stamp(i):
            return (start+timedelta(seconds=i)).isoformat()
        # Constant segments: PV heat, network heat, then zero. Restart gaps
        # are represented explicitly by different sessions.
        grid = [(stamp(i), net, req, session, 'OK', 'TWO_RECENT')
                for i, net, req, session in [(0,-100,900,'a'),(60,-100,900,'a'),
                (61,1200,1000,'b'),(120,1200,1000,'b'),
                (121,-500,0,'c'),(180,-500,0,'c')]]
        pv = [(stamp(i), w, 'pv', 'OK') for i,w in
              [(0,1200),(60,1200),(61,0),(120,0),(121,800),(180,800)]]
        r = estimate(grid,pv,start,now)
        self.assertAlmostEqual(r['seconds'],178)
        self.assertAlmostEqual(r['boiler_pv'], .015)
        self.assertAlmostEqual(r['boiler_grid'], 1000*59/3600000)
        self.assertAlmostEqual(r['other_pv'], (200*60+300*59)/3600000)
        self.assertAlmostEqual(r['injection'], (100*60+500*59)/3600000)
        view = indicative_display(.1,.02,.1,request_seconds=180,grid_seconds=180,
                                  topology_verified=True,intervals=r)
        self.assertAlmostEqual(sum(view[k] for k in ('interval_boiler_pv_kwh',
            'interval_boiler_grid_kwh','interval_boiler_unknown_kwh')),.1)
        self.assertAlmostEqual(sum(view[k] for k in ('interval_pv_boiler_kwh',
            'interval_pv_house_kwh','interval_pv_injection_kwh','interval_pv_unknown_kwh')),.1)

    def test_gap_and_invalid_balance(self):
        start = datetime(2026, 12, 2, tzinfo=timezone.utc)
        now = start + timedelta(seconds=300)
        def stamp(i):
            return (start+timedelta(seconds=i)).isoformat()
        grid = [(stamp(i), 0, 1000, 'a','OK','TWO_RECENT') for i in (0,60,300)]
        pv = [(stamp(i), 100, 'pv','OK') for i in (0,60,300)]
        self.assertEqual(estimate(grid,pv,start,now)['seconds'],0)

    def test_missing_request_breaks_sqlite_interval(self):
        start = datetime(2026, 12, 2, tzinfo=timezone.utc)
        now = start + timedelta(seconds=120)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'history.db'
            with sqlite3.connect(path) as db:
                for table in ('measurements', 'archived_measurements'):
                    db.execute(f'CREATE TABLE {table}(timestamp TEXT, grid_w INTEGER, status TEXT, coverage TEXT)')
                db.execute('CREATE TABLE comfort_energy_samples(timestamp TEXT, requested_w INTEGER, session TEXT)')
                db.execute('CREATE TABLE pv_actual_observations_v1(kind TEXT, entity_id TEXT, event_at TEXT, observed_at TEXT, value REAL, status TEXT)')
                for second in (0,60,120):
                    at = (start+timedelta(seconds=second)).isoformat()
                    db.execute("INSERT INTO measurements VALUES (?, -100, 'OK', 'TWO_RECENT')",(at,))
                    db.execute("INSERT INTO pv_actual_observations_v1 VALUES ('power','pv',?,?,1000,'OK')",(at,at))
                    if second != 60:
                        db.execute("INSERT INTO comfort_energy_samples VALUES (?,500,'a')",(at,))
            result = daily_interval_estimate(SimpleNamespace(path=path),now,'pv')
            self.assertEqual(result['seconds'],0)
