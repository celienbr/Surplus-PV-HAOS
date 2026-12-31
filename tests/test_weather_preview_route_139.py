import unittest,threading,http.client,json
from http.server import ThreadingHTTPServer
from threading import RLock
from types import SimpleNamespace
from haos_diagnostic.app.diagnostic_server import handler_factory
class RouteTest(unittest.TestCase):
 def test_no_bkw(self):
  snap={'options':{'boiler_max_temp_c':70,'auto_target_c':60},'profile':{}}
  diag=SimpleNamespace(lock=RLock(),snapshot=lambda:snap)
  class H(handler_factory(diag)):
   def log_message(self,*args):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),H);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   c=http.client.HTTPConnection('127.0.0.1',server.server_port);c.request('GET','/api/weather-advice');r=c.getresponse();self.assertEqual(r.status,200);d=json.loads(r.read());self.assertEqual(d['status'],'UNAVAILABLE');self.assertEqual(d['auto_witness']['target_c'],60);self.assertIn('génération distante',d['reason']);c.close()
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
