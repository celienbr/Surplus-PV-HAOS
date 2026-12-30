import csv
from datetime import datetime, timedelta, timezone
import io
import unittest
from haos_diagnostic.app.simulation.telemetry_convert import convert

HEAD='sample_at,available,grid_net_w,grid_age_s,grid_coverage,pv_ac_w,pv_at\n'
def fixture(gap=False, invalid=False):
    start=datetime(2027,3,28,tzinfo=timezone.utc)
    lines=[]
    for i in range(31):
        if gap and i==10: continue
        at=(start+timedelta(seconds=30*i)).isoformat().replace('+00:00','Z')
        lines.append(f'{at},True,{-1000 if i<15 else 500},0,{"NONE" if invalid and i==4 else "TWO_RECENT"},2000,{at}')
    return HEAD+'\n'.join(lines)+'\n'
class ConvertTests(unittest.TestCase):
    def row(self,data): return next(csv.DictReader(io.StringIO(convert(data))))
    def test_full_interval(self):
        r=self.row(fixture());self.assertAlmostEqual(float(r['pv_kwh']),.5);self.assertAlmostEqual(float(r['import_kwh']),.0625);self.assertAlmostEqual(float(r['export_kwh']),.125)
    def test_gaps_and_quality_never_zero_fill(self):
        r=self.row(fixture(gap=True));self.assertEqual(r['pv_kwh'],'');self.assertEqual(r['import_kwh'],'');self.assertEqual(r['export_kwh'],'')
        r=self.row(fixture(invalid=True));self.assertEqual(r['import_kwh'],'');self.assertNotEqual(r['pv_kwh'],'')
    def test_invalid(self):
        with self.assertRaises(ValueError): convert('x,y\n1,2\n')
        with self.assertRaises(ValueError): convert(fixture()+'2027-03-28T00:00:00Z,True,0,0,TWO_RECENT,0,2027-03-28T00:00:00Z\n')
if __name__=='__main__': unittest.main()
