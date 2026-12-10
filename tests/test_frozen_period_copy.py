"""Read a synthetic frozen day through the archive route and copy it in the UI."""
import json
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from haos_diagnostic.app import diagnostic_server as server
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
from test_alpha52_indicative_coverage import FixedDatetime, PIVOT, grid_row, history, pv_row, stamp


class FrozenPeriodCopy(unittest.TestCase):
    def check_period(self, scenario, status, seconds):
        with history() as store:
            for age in (180, 120):
                grid_row(store, age, 0)
            for age in ((75, 15) if scenario == 'disjoint' else (180, 120)):
                pv_row(store, age)
            if scenario == 'site_only':
                store.db.execute('UPDATE comfort_energy_samples SET requested_w=NULL')
            if scenario == 'unreadable':
                store.db.execute('DROP TABLE pv_actual_observations_v1')
            store.db.commit()
            meter = dict(status='OK', value=2.9, at=stamp(10), observed_at=stamp(10))
            snapshots = DailyEnergySnapshots(store)
            diag = SimpleNamespace(history_store=store, energy_balance=None, energy_dashboard=None,
                                   energy_snapshots=snapshots,
                                   pv_actual=SimpleNamespace(snapshot=lambda _: {'today': meter}))
            options = dict(pv_self_consumption_topology_verified=True, pv_actual_power_entity='sensor.pv')
            frozen = server.comfort_bar_data(diag, PIVOT, None, options, for_snapshot=True)
            snapshots.capture(PIVOT, frozen)
            day = PIVOT.date().isoformat()
            original = snapshots.read(day)
            handler_type = server.handler_factory(diag)
            handler = handler_type.__new__(handler_type)
            handler.path = '/api/comfort-energy/archive?day=' + day
            handler.wfile = BytesIO()
            codes = []
            handler.send_response = codes.append
            handler.send_header = lambda *_: None
            handler.end_headers = lambda: None
            with patch.object(server, 'datetime', FixedDatetime):
                handler.do_GET()
            self.assertEqual(codes, [200])
            archive = json.loads(handler.wfile.getvalue())
            self.assertEqual(archive, {'day': day, 'snapshot': original})
            self.assertEqual(snapshots.read(day), original)
            data = archive['snapshot']['data']
            self.assertEqual(data['production_kwh'], 2.9)
            self.assertEqual(data['production_through'], stamp(10))
            self.assertEqual(archive['snapshot']['captured_at'], PIVOT.isoformat())
            estimate = data['indicative_display']
            self.assertEqual((estimate['interval_status'], estimate['interval_seconds']), (status, seconds))
            if scenario in ('site_only', 'covered'):
                self.assertEqual(data['site_pv']['seconds'], 60)
                self.assertAlmostEqual(data['site_pv']['self_kwh'], 800/60000)
                self.assertAlmostEqual(data['site_pv']['export_kwh'], 200/60000)
            else:
                self.assertNotIn('site_pv', data)
            if scenario == 'covered':
                self.assertEqual(estimate['interval_pv_boiler_kwh'], 0)
                self.assertGreater(estimate['interval_pv_unknown_kwh'], 2.8)
            else:
                self.assertNotIn('interval_pv_boiler_kwh', estimate)
            subprocess.run(['node', str(Path(__file__).with_name('test_daily_energy_snapshot_view.js')),
                            '--archive-copy'], input=handler.wfile.getvalue(), check=True)

    def test_archive_to_clipboard(self):
        for row in [('disjoint', 'NO_COMMON_INTERVALS', 0), ('unreadable', 'HISTORY_READ_ERROR', None),
                    ('site_only', 'NO_COMMON_INTERVALS', 0), ('covered', 'COVERED', 60)]:
            with self.subTest(scenario=row[0]):
                self.check_period(*row)
