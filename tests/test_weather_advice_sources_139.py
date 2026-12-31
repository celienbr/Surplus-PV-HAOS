import unittest
from datetime import datetime,timedelta,timezone
from haos_diagnostic.app.weather_advice_sources import from_sources
class SourcesTest(unittest.TestCase):
 def test_real_shape_and_missing(self):
  now=datetime(2026,6,10,12,tzinfo=timezone.utc);h=[]
  for day in (1,2):
   for i in range(96):h.append({'start_utc':(now-timedelta(days=day)+timedelta(minutes=i*15)).isoformat(),'pv_kwh':1,'import_kwh':0,'export_kwh':.2,'boiler_kwh':.3})
  profile={'forecast_source_generated_at':now.isoformat(),'points':[{'at':(now+timedelta(hours=i)).isoformat(),'pv_wh':2000,'solar_coverage_seconds':3600} for i in range(48)]}
  def run(hist,prof):return from_sources(now=now,history=hist,profile=prof,water_c=50,options={'boiler_max_temp_c':70,'auto_target_c':60},weather={},predictive={},minimum_c=50,volume_l=300,demand_kwh=8,comfort_buffer_c=2,confidence=.65)
  self.assertEqual(run(h,profile)['coverage'],'COMPLETE')
  self.assertEqual(run(h[:96],profile)['coverage'],'UNAVAILABLE')
  self.assertEqual(run(h,{'generated_at':now.isoformat(),'points':[]})['auto_witness']['target_c'],60)
if __name__=='__main__':unittest.main()
