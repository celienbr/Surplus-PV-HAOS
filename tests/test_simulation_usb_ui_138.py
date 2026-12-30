import json
import http.client
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from haos_diagnostic.app.diagnostic_server import handler_factory
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from haos_diagnostic.app.simulation import archive,worker,usb_ui

class UsbUiTests(unittest.TestCase):
    def setUp(self):
        self.mountfd=patch.object(archive,'_validate_mountfd',return_value=None);self.mountfd.start();self.addCleanup(self.mountfd.stop)
    def test_optin_test_enable_disable_and_preserve_bkw(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(usb_ui,'ROOT',Path(t)),patch.object(usb_ui,'MOUNT',Path(m)),patch.object(worker,'USB_MOUNT',Path(m)):
            root=Path(t);(root/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}')
            self.assertFalse(usb_ui.status()['active']);self.assertEqual(usb_ui.action('test')['status'],'ok')
            self.assertEqual(usb_ui.action('enable')['status'],'ok');cfg=json.loads((root/'worker.json').read_text());self.assertTrue(cfg['bkw_enabled']);self.assertTrue(cfg['archive_enabled']);self.assertEqual(cfg['native_source'],'queue')
            self.assertTrue(usb_ui.status()['active']);self.assertEqual(usb_ui.action('disable')['status'],'disabled');cfg=json.loads((root/'worker.json').read_text());self.assertFalse(cfg['archive_enabled']);self.assertTrue(cfg['bkw_enabled']);self.assertTrue(cfg['enabled'])
    def test_http_entrypoint_with_real_actions_on_fakes(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(usb_ui,'ROOT',Path(t)),patch.object(usb_ui,'MOUNT',Path(m)),patch.object(worker,'USB_MOUNT',Path(m)):
            class Handler(handler_factory(SimpleNamespace(weather_toggle_token='test-token'))):
                def log_message(self,*args):pass
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                c.request('GET','/api/simulation/usb');r=c.getresponse();self.assertFalse(json.loads(r.read())['usb']['active'])
                for command in ('test','enable'):
                    c.request('POST','/api/simulation/usb',json.dumps({'token':'test-token','command':command}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,200);r.read()
                c.request('GET','/api/simulation/usb');r=c.getresponse();self.assertTrue(json.loads(r.read())['usb']['active'])
                c.request('POST','/api/simulation/usb',json.dumps({'token':'test-token','command':'disable'}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,200);r.read()
                c.request('GET','/api/simulation/usb');r=c.getresponse();self.assertFalse(json.loads(r.read())['usb']['active']);c.close()
            finally:server.shutdown();server.server_close();thread.join()
    def test_http_nonfat_refused_without_writes(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=False),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(usb_ui,'ROOT',Path(t)),patch.object(usb_ui,'MOUNT',Path(m)):
            class Handler(handler_factory(SimpleNamespace(weather_toggle_token='test-token'))):
                def log_message(self,*args):pass
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                for command in ('test','enable'):
                    c.request('POST','/api/simulation/usb',json.dumps({'token':'test-token','command':command}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,400);r.read()
                c.close();self.assertEqual(list(Path(m).iterdir()),[]);self.assertFalse((Path(t)/'worker.json').exists())
            finally:server.shutdown();server.server_close();thread.join()
    def test_unmounted_or_nonfat_never_writes_usb(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=False),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(usb_ui,'ROOT',Path(t)),patch.object(usb_ui,'MOUNT',Path(m)):
            with self.assertRaises(archive.ArchiveError):usb_ui.action('test')
            with self.assertRaises(archive.ArchiveError):usb_ui.action('enable')
            self.assertEqual(list(Path(m).iterdir()),[]);self.assertFalse((Path(t)/'worker.json').exists())
    def test_replaced_media_cannot_enable(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(usb_ui,'ROOT',Path(t)),patch.object(usb_ui,'MOUNT',Path(m)):
            usb_ui.action('test');(Path(m)/'surplus-pv-archives'/archive.MARKER).write_text('0'*64+'\n')
            with self.assertRaises(archive.ArchiveError):usb_ui.action('enable')
            self.assertFalse((Path(t)/'worker.json').exists())
if __name__=='__main__':unittest.main()
