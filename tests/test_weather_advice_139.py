import unittest
from datetime import datetime,timedelta,timezone
from haos_diagnostic.app.weather_advice import advise
class AdviceTests(unittest.TestCase):
 def test_complete_sunny_cloudy_gaps_stale(self):
  now=datetime(2026,3,28,12,tzinfo=timezone.utc)
  end=datetime(2026,3,29,22,tzinfo=timezone.utc)
  count=int((end-now).total_seconds()/900)
  def run(pv,updated=now,missing=False):
   rows=[{'start':now+timedelta(minutes=15*i),'pv_kwh':pv,'priority_kwh':.1} for i in range(count)]
   if missing: rows.pop(10)
   return advise(now=now,slots=rows,forecast_updated_at=updated,water_c=50,options={'boiler_max_temp_c':70,'auto_target_c':60,'predictive_target_enabled':False},weather={},predictive={},minimum_c=50,volume_l=300,demand_kwh=8,comfort_buffer_c=2,confidence=.65)
  sunny,cloud=run(1),run(.1)
  self.assertEqual(sunny['coverage'],'COMPLETE');self.assertEqual(sunny['end'],end)
  self.assertLess(sunny['advice'].target_c,cloud['advice'].target_c)
  self.assertEqual(cloud['advice'].forecast_tomorrow_kwh,0)
  self.assertEqual(run(1,missing=True)['advice'].state,'UNAVAILABLE')
  self.assertEqual(run(1,now-timedelta(hours=4))['advice'].state,'STALE')
  self.assertEqual(run(1,missing=True)['auto_witness']['target_c'],60)
if __name__=='__main__':unittest.main()
