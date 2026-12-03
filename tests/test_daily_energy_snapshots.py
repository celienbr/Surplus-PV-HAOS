"""Display snapshots stay independent of control and of live PV totals."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json

from haos_diagnostic.app import diagnostic_server as srv
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
from haos_diagnostic.app.measurements import Measurement


class DailyEnergyArchive(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / 'history.db'
        self.open_store()
        self.diag = SimpleNamespace(
            energy_snapshots=self.arch, lock=Lock(), options={'weather_min_c':55},
            output=SimpleNamespace(lock=Lock(), temperature=None, max_age=60))

    def open_store(self):
        self.store = srv.HistoryStore(self.path)
        self.addCleanup(self.store.close)
        self.arch = DailyEnergySnapshots(self.store)

    def observed(self, when, value, data, age=0):
        self.diag.output.temperature = Measurement(value, when-timedelta(seconds=age))
        with patch.object(srv, 'comfort_bar_data', return_value=data) as builder:
            srv.Diagnostic.capture_daily_energy(self.diag, when)
            return builder.call_count

    def test_first_valid_reach_only_and_persistence(self):
        now = datetime(2026,12,3,13,tzinfo=timezone.utc)
        reached = {'production_kwh': 2., 'provided_kwh': 1.4, 'pv_kwh':None,
                   'grid_kwh':0., 'indicative_display': {'interval_seconds':0},
                   'remaining_kwh':1.25, 'balance_diagnostics_since_start':{'foo':2}}
        self.assertEqual(self.observed(now, 54, reached), 0)
        self.assertEqual(self.observed(now, 56, reached, age=121), 0)
        self.assertIsNone(self.arch.read('2026-12-03'))
        self.assertEqual(self.observed(now, 55, reached), 1)
        self.assertEqual(self.observed(now+timedelta(hours=2), 48, {}), 0)
        self.assertEqual(self.observed(now+timedelta(hours=3), 56, {'production_kwh':9}), 0)
        self.open_store()
        snap = self.arch.read('2026-12-03')
        self.assertEqual(snap['captured_at'], now.isoformat())
        self.assertEqual(snap['data']['production_kwh'], 2.)
        self.assertEqual(snap['data']['provided_kwh'], 1.4)
        self.assertEqual(snap['data']['grid_kwh'], 0.)
        self.assertIsNone(snap['data']['pv_kwh'])
        self.assertEqual(snap['data']['indicative_display']['interval_seconds'],0)
        self.assertNotIn('balance_diagnostics_since_start', snap['data'])
        self.assertEqual(snap['data']['remaining_kwh'],0)

    def test_midnight_dst_and_no_capture_from_yesterdays_measurement(self):
        now = datetime(2026,3,28,22,59,59,tzinfo=timezone.utc)
        self.observed(now, 55, {'production_kwh':2})
        self.assertEqual(self.observed(now+timedelta(seconds=2),55,{}, age=4),0)
        self.assertIsNone(self.arch.read('2026-03-29'))
        self.observed(now+timedelta(seconds=3), 55, {'production_kwh':0})
        self.assertEqual(self.arch.read('2026-03-28')['data']['production_kwh'],2)
        self.assertEqual(self.arch.read('2026-03-29')['data']['production_kwh'],0)
        # Both occurrences of 02:30 on the fallback date share the same archive.
        one = datetime(2026,10,25,0,30,tzinfo=timezone.utc)
        self.assertEqual(self.observed(one,55,{}),1)
        self.assertEqual(self.observed(one+timedelta(hours=1),55,{}),0)

    def test_readonly_archive_route(self):
        at = datetime(2026,6,1,10,tzinfo=timezone.utc)
        self.observed(at, 55, {'provided_kwh':1})
        def get(query):
            cls = srv.handler_factory(self.diag)
            req=cls.__new__(cls)
            req.path='/api/comfort-energy/archive?'+query
            req.wfile=BytesIO()
            statuses=[]
            req.send_error=lambda code, msg: statuses.append(code)
            req.send_response=statuses.append
            req.send_header=lambda *args: None
            req.end_headers=lambda: None
            req.do_GET()
            return statuses, req.wfile.getvalue()
        status, data = get('day=2026-06-01')
        self.assertEqual(status,[200])
        self.assertEqual(json.loads(data)['snapshot']['data']['provided_kwh'],1)
        status, data = get('day=2026-06-02')
        self.assertEqual(status,[200])
        self.assertIsNone(json.loads(data)['snapshot'])
        for value in ['day=2026-02-30','day=2099-01-01','day=20260601','day=2026-06-01&day=2026-06-02']:
            self.assertEqual(get(value)[0],[400])
