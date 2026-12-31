import unittest
from datetime import datetime,timedelta,timezone
from haos_diagnostic.app.weather_preview import preview
class PreviewTests(unittest.TestCase):
 def test_no_bkw_valid_and_unavailable(self):
  now=datetime(2026,6,10,12,tzinfo=timezone.utc);profile={'forecast_source_generated_at':now.isoformat(),'points':[{'at':(now+timedelta(hours=i)).isoformat(),'pv_wh':2000,'solar_coverage_seconds':3600} for i in range(48)]}
  s={'options':{'boiler_max_temp_c':70,'auto_target_c':60,'weather_min_c':50,'weather_volume_l':300,'weather_heat_demand_kwh':8,'weather_buffer_c':2},'profile':profile,'boiler_temperature_diagnostic':{'status':'FRESH','value_c':50}}
  def reader(day,combine):
   start=datetime.combine(day,datetime.min.time(),timezone.utc)
   return {'status':'ok','page':{'partial':False},'slots':[{'start_utc':(start+timedelta(minutes=15*i)).isoformat(),'pv_kwh':1,'import_kwh':0,'export_kwh':.2,'boiler_kwh':.3} for i in range(96)]}
  a=preview(s,now,reader);self.assertEqual(a['status'],'ADAPTIVE');self.assertEqual(a['auto_witness']['target_c'],60)
  s['profile']={};b=preview(s,now,reader);self.assertEqual(b['status'],'UNAVAILABLE');self.assertIn('génération distante',b['reason']);self.assertEqual(b['auto_witness']['target_c'],60)
if __name__=='__main__':unittest.main()
