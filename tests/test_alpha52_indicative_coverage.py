"""Regression tests for #103 through the read-only HAOS handler."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch
import json
import sqlite3
import unittest

from haos_diagnostic.app import diagnostic_server


PIVOT = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return PIVOT.astimezone(tz) if tz is not None else PIVOT.replace(tzinfo=None)


@contextmanager
def history():
    with TemporaryDirectory() as folder:
        store = diagnostic_server.HistoryStore(Path(folder) / 'history.db')
        try:
            store.db.execute('''CREATE TABLE pv_actual_observations_v1(
                kind TEXT, entity_id TEXT, event_at TEXT, observed_at TEXT,
                value REAL, status TEXT)''')
            store.db.commit()
            yield store
        finally:
            store.close()


def stamp(seconds):
    return (PIVOT - timedelta(seconds=seconds)).isoformat()


def pv_row(store, seconds, status='OK', watts=1000):
    at = stamp(seconds)
    store.db.execute("INSERT INTO pv_actual_observations_v1 VALUES ('power', 'sensor.pv', ?, ?, ?, ?)",
                     (at, at, watts, status))


def grid_row(store, seconds, request):
    at = stamp(seconds)
    store.db.execute("INSERT INTO measurements VALUES (?, -200, 0, 'OK', 'TWO_RECENT')", (at,))
    if request is not None:
        store.db.execute("INSERT INTO comfort_energy_samples VALUES (?, ?, 'A')", (at, request))


def read(store, *, entity='sensor.pv', topology=True, grid_failure=False):
    def query(*_):
        if grid_failure:
            raise sqlite3.OperationalError('test failure')
        return {'totals': {'export_kwh': None}, 'covered_seconds': 0, 'elapsed_seconds': 600}
    # Exercise the actual HTTP handler, without opening sockets or constructing hardware.
    diag = SimpleNamespace(lock=Lock(), output=SimpleNamespace(lock=Lock(), temperature=None, max_age=60),
                           options={'pv_self_consumption_topology_verified': topology,
                                    'pv_actual_power_entity': entity},
                           history_store=store, energy_balance=None,
                           pv_actual=SimpleNamespace(snapshot=lambda _: {'today': {
                               'status': 'OK', 'value': 5., 'at': PIVOT.isoformat()}}),
                           energy_dashboard=SimpleNamespace(query=query))
    Handler = diagnostic_server.handler_factory(diag)
    handler = Handler.__new__(Handler)
    handler.path = '/api/comfort-energy'
    handler.wfile = BytesIO()
    statuses = []
    handler.send_response = statuses.append
    handler.send_header = lambda *_: None
    handler.end_headers = lambda: None
    with patch.object(diagnostic_server, 'datetime', FixedDatetime):
        handler.do_GET()
    assert statuses == [200], statuses
    return json.loads(handler.wfile.getvalue())


class IndicativeCoverage(unittest.TestCase):
    def unavailable(self, data, status, seconds=0):
        self.assertEqual(data['production_kwh'], 5.)
        result = data['indicative_display']
        self.assertEqual(result['pv_daily_kwh'], 5.)
        self.assertEqual(result['interval_seconds'], seconds)
        self.assertEqual(result['interval_status'], status)
        self.assertNotIn('interval_pv_boiler_kwh', result)

    def test_site_split_survives_unattributable_boiler_and_freeze(self):
        with history() as store:
            for seconds in (180, 120, 60):
                grid_row(store, seconds, 9999)  # deliberately unusable device attribution
                pv_row(store, seconds)
            store.db.commit()
            report = read(store)
            self.assertEqual(report['indicative_display']['interval_seconds'], 0)
            self.assertEqual(report['site_pv']['seconds'], 120)
            self.assertAlmostEqual(report['site_pv']['self_kwh'], 800*120/3600000)
            self.assertAlmostEqual(report['site_pv']['export_kwh'], 200*120/3600000)
            self.assertNotIn('site_pv', read(store, topology=False))
            from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
            snapshots = DailyEnergySnapshots(store)
            snapshots.capture(PIVOT, report)
            original = snapshots.read(PIVOT.date().isoformat())
            self.assertEqual(original['data']['site_pv'], report['site_pv'])
            snapshots.capture(PIVOT+timedelta(minutes=1), {'production_kwh':99,'site_pv':{}})
            self.assertEqual(original, snapshots.read(PIVOT.date().isoformat()))

    def test_site_split_with_recorded_session_but_missing_command(self):
        with history() as store:
            for seconds in (120, 60):
                grid_row(store, seconds, 0)
                pv_row(store, seconds)
            store.db.execute("UPDATE comfort_energy_samples SET requested_w=NULL")
            store.db.execute("UPDATE measurements SET coverage='ONE_RECENT'")
            store.db.commit()
            self.assertEqual(read(store)['site_pv']['seconds'], 60)
            store.db.execute("UPDATE measurements SET status='POWER_UNKNOWN'")
            store.db.commit()
            self.assertNotIn('site_pv', read(store))

    def test_site_split_never_crosses_gap_restart_or_impossible_export(self):
        with history() as store:
            for seconds in (430, 240, 210):
                grid_row(store, seconds, 300)
                pv_row(store, seconds)
            store.db.execute("UPDATE comfort_energy_samples SET session='B' WHERE timestamp=?", (stamp(210),))
            store.db.commit()
            self.assertNotIn('site_pv', read(store))
            store.db.execute("UPDATE comfort_energy_samples SET session='A'")
            store.db.execute("UPDATE measurements SET grid_w=-1100")
            store.db.commit()
            self.assertNotIn('site_pv', read(store))

    def test_no_topology_missing_source_and_read_error_are_distinct(self):
        self.unavailable(read(None, topology=False), 'TOPOLOGY_UNCONFIRMED')
        self.unavailable(read(None, entity=' '), 'PV_SOURCE_UNCONFIGURED')
        self.unavailable(read(None), 'HISTORY_READ_ERROR', None)

    def test_invalid_pv_and_non_overlapping_plages_are_distinct(self):
        with history() as store:
            grid_row(store, 180, 300)
            grid_row(store, 120, 300)
            pv_row(store, 75, 'STALE')
            pv_row(store, 15)
            store.db.commit()
            self.unavailable(read(store), 'PV_READINGS_UNUSABLE')
            store.db.execute("UPDATE pv_actual_observations_v1 SET status='OK'")
            store.db.commit()
            self.unavailable(read(store), 'NO_COMMON_INTERVALS')

    def test_read_error_does_not_hide_daily_total(self):
        with history() as store, self.assertLogs(diagnostic_server.LOG, 'WARNING'):
            store.db.execute('DROP TABLE pv_actual_observations_v1')
            store.db.commit()
            self.unavailable(read(store, grid_failure=True), 'HISTORY_READ_ERROR', None)

    def test_recorded_zero_keeps_house_and_export_but_missing_does_not(self):
        with history() as store, self.assertLogs(diagnostic_server.LOG, 'WARNING'):
            for seconds in (75, 15):
                pv_row(store, seconds)
                grid_row(store, seconds, 0)
            store.db.commit()
            # An unrelated failure to read the network daily total cannot erase interval coverage.
            indicative = read(store, grid_failure=True)['indicative_display']
            self.assertEqual(indicative['interval_status'], 'COVERED')
            self.assertEqual(indicative['interval_seconds'], 60.)
            self.assertEqual(indicative['interval_pv_boiler_kwh'], 0.)
            self.assertEqual(indicative['interval_boiler_grid_kwh'], 0.)
            self.assertAlmostEqual(indicative['interval_pv_house_kwh'], 800/60_000)
            self.assertAlmostEqual(indicative['interval_pv_injection_kwh'], 200/60_000)
            store.db.execute("DELETE FROM comfort_energy_samples WHERE timestamp=?", (stamp(15),))
            store.db.commit()
            self.unavailable(read(store), 'NO_COMMON_INTERVALS')
