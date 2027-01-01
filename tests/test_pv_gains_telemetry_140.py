import unittest
from haos_diagnostic.app.telemetry_export import pv_gains_140
class TestProjection(unittest.TestCase):
 def test_allowlist_negative_and_absent(self):
  data=pv_gains_140({'status':'partial','pv_kwh':'4','sale_chf':'-0.12','total_chf':'1.2','quarter_final_rates':['secret'],'configuration':{'buy':'99'},'token':'secret'})
  self.assertEqual(data['sale_chf'],-.12);self.assertEqual(data['pv_kwh'],4);self.assertNotIn('quarter_final_rates',data);self.assertNotIn('token',data);self.assertIsNone(pv_gains_140({'status':'unknown'}))
if __name__=='__main__':unittest.main()
