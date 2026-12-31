import json, threading, time, datetime
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]/'haos_diagnostic'/'web'
now=int(time.time()*1000);start=((now+899999)//900000)*900000
iso=lambda n:datetime.datetime.fromtimestamp(n/1000,datetime.timezone.utc).isoformat().replace('+00:00','Z')
rows=[{'start_utc':iso(start-d*86400000+i*900000),'pv_kwh':1,'import_kwh':0,'export_kwh':.2,'boiler_kwh':.3} for d in (1,2) for i in range(96)]
forecast=[{'at':iso((start//3600000+i)*3600000),'pv_wh':400,'solar_coverage_seconds':3600} for i in range(49)]
prices={'slots':{iso(start+i*900000):{'value':.08} for i in range(192)}}
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(root),**kw)
 def do_GET(self):
  p=self.path.split('?')[0]
  if p.startswith('/api/'):
   data={'/api/status':{'boiler_temperature_diagnostic':{'status':'FRESH','value_c':50},'profile':{'points':forecast,'forecast_retrieved_at':iso(start)},'options':{'boiler_max_temp_c':70,'weather_min_c':55,'weather_volume_l':430,'comfort_time':'20:00'},'first_shower_options':{'enabled':True,'time':'07:00','target_c':50}},'/api/simulation/real':{'status':'ok','slots':rows,'page':{'partial':False}},'/api/simulation/history':prices}.get(p,{})
   b=json.dumps(data).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b)
  else:super().do_GET()
 def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
  for width in (360,390):
   page=browser.new_page(viewport={'width':width,'height':800});page.goto('http://127.0.0.1:%s/simulation.html'%server.server_port);page.locator('#tariff-profile').select_option('blue-boecourt-2026-2027');page.locator('#plan-topology').check()
   for key,val in {'plan-max':'65','plan-factor':'.5','plan-power':'3','plan-need':'12'}.items():page.locator('#'+key).fill(val)
   page.locator('#plan-refresh').click();page.wait_for_timeout(1000);print(width,page.locator('#plan-status').inner_text());assert 'quarts consécutifs' in page.locator('#plan-status').inner_text();assert page.locator('#plan-result tbody tr').count()==5;assert page.locator('#plan-table tr').count()>1;page.close()
  browser.close()
finally:server.shutdown()
