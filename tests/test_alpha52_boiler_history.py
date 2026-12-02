from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haos_diagnostic.app.history_store import HistoryStore


class BoilerHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = HistoryStore(Path(tmp.name) / 'history.sqlite')
        self.addCleanup(self.store.close)
        self.at = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)

    def record(self, offset, value=51.5, status='FRESH', source='HOME_ASSISTANT',
               report=None, entity='sensor.tank', max_age=60):
        when = self.at + timedelta(seconds=offset)
        reported = self.at + timedelta(seconds=offset if report is None else report)
        self.store.record(when, {
            'status': 'STALE',
            'temperature_source': source,
            'boiler_temperature_diagnostic': {'status': status, 'value_c': value,
                'entity': entity, 'report_at': reported.isoformat(), 'max_age_s': max_age},
        })

    def query(self, end=1000, max_points=1200):
        data = self.store.query(self.at, self.at + timedelta(seconds=end), max_points=max_points)
        self.assertEqual(data['points'][0]['grid_w'], None)
        return data['boiler_temperature_points']

    def test_original_time_once_even_if_meter_unavailable(self):
        self.record(5, report=0)
        self.record(8, report=0)
        self.assertEqual(self.query(), [
            {'at': self.at.isoformat(), 'boiler_temperature_c': 51.5, 'gap_before': False}])

    def test_gap_after_invalid_status_or_sensor_change(self):
        self.record(0)
        self.record(5, status='STALE')
        self.record(10)
        self.record(12, entity='sensor.spare')
        self.record(90, entity='sensor.spare')
        self.assertEqual([p['gap_before'] for p in self.query()], [False, True, True, True])

    def test_invalid_virtual_nonfinite_outdated_future_and_unusable(self):
        self.record(0, source='SIMULATED')
        self.record(10, value=float('nan'))
        self.record(20, value=95)
        self.record(60, report=-10)
        self.record(70, report=90)
        self.record(80, entity=None)
        self.assertEqual(self.query(), [])

    def test_decimation_preserves_extreme_and_gap_without_assigning_zeros(self):
        for n in range(200):
            self.record(n, status='STALE' if n==94 else 'FRESH',
                        value=74.0 if n==151 else 51.5)
        points = self.query(max_points=60)
        self.assertLessEqual(len(points), 60)
        self.assertTrue(any(p['gap_before'] for p in points))
        self.assertEqual(max(p['boiler_temperature_c'] for p in points), 74.0)
        self.assertEqual(min(p['boiler_temperature_c'] for p in points), 51.5)


if __name__ == '__main__':
    unittest.main()
