import unittest, sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from haos_diagnostic.app.surplus_cumul.service import CumulativeService

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.src=sqlite3.connect(':memory:')
        self.src.executescript("""
        CREATE TABLE boiler_energy_origin_v1(start_at TEXT PRIMARY KEY,end_at TEXT,origin TEXT,observed_at TEXT);
        CREATE TABLE boiler_energy_segments_v1(start_at TEXT PRIMARY KEY,end_at TEXT,start_w REAL,end_w REAL,source TEXT,observed_at TEXT);
        """)
        self.start=datetime(2026,12,26,12,tzinfo=timezone.utc)
        self.service=CumulativeService(self.db,self.start)
    def add(self,sec,origin='SURPLUS'):
        a=self.start+timedelta(seconds=sec); b=a+timedelta(seconds=60)
        self.src.execute('INSERT INTO boiler_energy_origin_v1 VALUES (?,?,?,?)',(a.isoformat(),b.isoformat(),origin,b.isoformat()))
        self.src.execute('INSERT INTO boiler_energy_segments_v1 VALUES (?,?,?,?,?,?)',(a.isoformat(),b.isoformat(),6000,6000,'estimated',b.isoformat()))
        self.src.commit()
    def test_absent_tariff_distinct_from_zero(self):
        s=self.service.snapshot(self.start)
        self.assertIsNone(s['tariff_chf_per_kwh'])
        self.assertIsNone(s['periods']['all']['estimated_chf'])
        self.service.set_tariff(0,self.start)
        s=self.service.snapshot(self.start)
        self.assertEqual(s['tariff_chf_per_kwh'],'0')
        self.assertEqual(s['periods']['all']['estimated_chf'],'0')
    def test_unpriced_energy_remains_unpriced(self):
        self.add(0); self.service.collect(self.src,self.start+timedelta(seconds=61))
        self.service.set_tariff('0.2',self.start+timedelta(seconds=62))
        self.add(120); self.service.collect(self.src,self.start+timedelta(seconds=181))
        s=self.service.snapshot(self.start+timedelta(seconds=181))
        self.assertEqual(Decimal(s['periods']['all']['kwh']),Decimal('0.2'))
        self.assertEqual(Decimal(s['periods']['all']['unpriced_kwh']),Decimal('0.1'))
        self.assertEqual(Decimal(s['periods']['all']['priced_chf']),Decimal('0.02'))
        self.assertIsNone(s['periods']['all']['estimated_chf'])
        self.assertEqual(s['consumers'][0]['id'],'boiler')
    def test_comfort_excluded_and_retry_idempotent(self):
        self.service.set_tariff('0.2',self.start);self.add(0);self.add(60,'COMFORT')
        self.service.collect(self.src,self.start+timedelta(seconds=121))
        self.service.collect(self.src,self.start+timedelta(seconds=121))
        self.assertEqual(Decimal(self.service.snapshot(self.start)['periods']['all']['kwh']),Decimal('0.1'))
    def test_cursor_reset_marks_coverage(self):
        self.add(0);self.service.collect(self.src,self.start+timedelta(seconds=61))
        self.src.execute('DELETE FROM boiler_energy_origin_v1');self.src.commit()
        self.service.collect(self.src,self.start+timedelta(seconds=62))
        self.assertTrue(self.service.snapshot(self.start)['coverage_incomplete'])
    def test_unaware_time_rejected(self):
        with self.assertRaises(ValueError):self.service.snapshot(datetime(2026,12,26))

if __name__=='__main__':unittest.main()

