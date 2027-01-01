import http.client,json,threading,unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from threading import Event
from haos_diagnostic.app.pv_gains_runtime import Runtime
from http.server import ThreadingHTTPServer
from haos_diagnostic.app.diagnostic_server import handler_factory
class TestRoute(unittest.TestCase):
 def test_http_config_and_readback(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'surplus_pv_gain_total.sqlite3';runtime=Runtime(path,Event(),lambda:True);diag=SimpleNamespace(cumul_runtime=SimpleNamespace(ledger_path=Path(d)/'cumul.sqlite3'),pv_gain_runtime=runtime,weather_toggle_token='synthetic-token')
   class Handler(handler_factory(diag)):
    def log_message(self,*args):pass
   server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    conn=http.client.HTTPConnection('127.0.0.1',server.server_port);body=json.dumps({'token':'synthetic-token','command':{'buy':'.24','sell':'.06','go_eligible':True,'go_rate':'.02','quarterly_confirmed':True}});conn.request('POST','/api/pv-gains',body,{'Content-Type':'application/json'});r=conn.getresponse();self.assertEqual(r.status,200);r.read();conn.request('GET','/api/pv-gains');r=conn.getresponse();data=json.loads(r.read());self.assertEqual(data['configuration']['buy'],'0.24');self.assertEqual(data['configuration']['go_eligible'],1);self.assertEqual(data['configuration']['quarterly_confirmed'],1);self.assertTrue(data['active_configuration'] or data['scheduled_configuration']);self.assertEqual(data['collector'],'waiting');conn.close()
   finally:server.shutdown();server.server_close();thread.join()
 def test_read_only_unavailable(self):
  with tempfile.TemporaryDirectory() as d:
   ledger=Path(d)/'existing.sqlite3';diag=SimpleNamespace(cumul_runtime=SimpleNamespace(ledger_path=ledger))
   class Handler(handler_factory(diag)):
    def log_message(self,*args):pass
   server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    conn=http.client.HTTPConnection('127.0.0.1',server.server_port);conn.request('GET','/api/pv-gains');r=conn.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['status'],'unavailable');conn.close();self.assertEqual(list(Path(d).iterdir()),[])
   finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
