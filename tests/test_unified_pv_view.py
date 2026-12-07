from datetime import timedelta
import unittest
from test_alpha52_indicative_coverage import PIVOT, history, grid_row, pv_row, read, stamp
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots


class UnifiedPv(unittest.TestCase):
    def test_ledger_wins_on_overlap_and_residual_is_never_subtracted(self):
        with history() as store:
            for seconds in (180,120,60):
                grid_row(store,seconds,8000)
                pv_row(store,seconds)
            store.db.execute('''CREATE TABLE daily_energy_balance_v1(
                end_at TEXT PRIMARY KEY,start_at TEXT,other_pv TEXT,solar_boiler TEXT,
                grid_boiler TEXT,injection TEXT,source TEXT)''')
            # Higher strict PV makes this case reject a simple subtraction.
            store.db.execute('INSERT INTO daily_energy_balance_v1 VALUES (?,?,?,?,?,?,?)',
                (stamp(90),stamp(150),'[350,350]','[950,950]','[150,150]','[100,100]','measured'))
            store.db.commit()
            result=read(store)
            split=result['unified_pv']
            self.assertEqual(split['seconds'],120)
            self.assertAlmostEqual(split['unknown_kwh'],800*60/3600000)
            self.assertAlmostEqual(split['boiler_kwh'],950*60/3600000)
            self.assertAlmostEqual(split['other_kwh'],350*60/3600000)
            self.assertAlmostEqual(split['export_kwh'],(200+100)*60/3600000)
            snap=DailyEnergySnapshots(store)
            old=PIVOT-timedelta(days=1)
            snap.capture(old,{'production_kwh':2.9})
            snap.capture(PIVOT,result)
            self.assertEqual(snap.read(PIVOT.date().isoformat())['data']['unified_pv'],split)
            self.assertNotIn('unified_pv',snap.read(old.date().isoformat())['data'])
            snap.capture(PIVOT,{'unified_pv':{}})
            self.assertEqual(snap.read(PIVOT.date().isoformat())['data']['unified_pv'],split)

    def test_missing_ledger_never_attaches_devices_from_another_coverage(self):
        with history() as store:
            for seconds in (120,60):
                grid_row(store,seconds,100)
                pv_row(store,seconds)
            store.db.commit()
            result=read(store)
            self.assertIn('site_pv',result)
            self.assertNotIn('unified_pv',result)
