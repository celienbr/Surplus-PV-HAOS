import http.client
import threading
import unittest
from unittest.mock import patch
import json
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from haos_diagnostic.app.diagnostic_server import handler_factory

class SimulationRoutes(unittest.TestCase):
    def test_readonly_cache_no_network(self):
        class Handler(handler_factory(SimpleNamespace())):
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch('haos_diagnostic.app.simulation.worker.load_config',return_value={'enabled':True,'bkw_enabled':True}), patch('haos_diagnostic.app.simulation.worker.read_cache',return_value={'status':'incomplete','complete':False,'slots':{}}), patch('haos_diagnostic.app.simulation.worker.read_status',return_value={'status':'enabled'}), patch('haos_diagnostic.app.simulation.bkw.fetch',side_effect=AssertionError('network forbidden')):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                c.request('GET','/api/simulation/cache');r=c.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['cache']['status'],'incomplete')
                c.request('GET','/api/simulation/cache?x=1');r=c.getresponse();self.assertEqual(r.status,400);r.read()
                c.request('POST','/api/simulation/cache');r=c.getresponse();self.assertEqual(r.status,405);r.read();c.close()
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_disabled_never_reads_cache(self):
        class Handler(handler_factory(SimpleNamespace())):
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch('haos_diagnostic.app.simulation.worker.load_config',return_value=None), patch('haos_diagnostic.app.simulation.worker.read_cache',side_effect=AssertionError('disabled cache read')):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/api/simulation/cache');r=c.getresponse();body=json.loads(r.read());self.assertEqual(r.status,200);self.assertEqual(body['cache']['status'],'disabled');c.close()
        finally: server.shutdown();server.server_close();thread.join()

    def test_usb_ingress_token_and_action(self):
        class Handler(handler_factory(SimpleNamespace(weather_toggle_token='fake-token'))):
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch('haos_diagnostic.app.simulation.usb_ui.status',return_value={'active':False,'support':'unavailable'}), patch('haos_diagnostic.app.simulation.usb_ui.action') as action:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/api/simulation/usb');r=c.getresponse();self.assertEqual(json.loads(r.read())['token'],'fake-token')
                c.request('POST','/api/simulation/usb',json.dumps({'token':'bad','command':'test'}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,403);r.read();action.assert_not_called()
                c.request('POST','/api/simulation/usb',json.dumps({'token':'fake-token','command':'test'}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,200);r.read();action.assert_called_once_with('test');c.close()
        finally:server.shutdown();server.server_close();thread.join()

    def test_static_only(self):
        class Handler(handler_factory(SimpleNamespace())):
            def log_message(self, *args): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            for path, content_type in [("/simulation.html", "text/html"), ("/simulation.css", "text/css"), ("/simulation-engine.js", "application/javascript"), ("/simulation-app.js", "application/javascript"), ("/simulation-import.js", "application/javascript"), ("/simulation-tariffs.js", "application/javascript")]:
                c.request("GET", path)
                r = c.getresponse()
                self.assertEqual(r.status, 200)
                self.assertTrue(r.getheader("Content-Type").startswith(content_type))
                self.assertGreater(len(r.read()), 100)
            c.request("GET", "/simulation-unknown.js")
            r = c.getresponse()
            self.assertEqual(r.status, 404)
            r.read()
            c.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

if __name__ == "__main__": unittest.main()
