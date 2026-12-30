import json
import tempfile
import unittest
import http.client
import threading
from datetime import date, datetime, timezone, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from haos_diagnostic.app.diagnostic_server import handler_factory
from haos_diagnostic.app.simulation import usb_ui, worker
from tests.test_simulation_worker_138 import payload

class BkwOptinTests(unittest.TestCase):
    def test_ui_route_optin_and_preserve_archive(self):
        with tempfile.TemporaryDirectory() as t, patch.object(usb_ui,'ROOT',Path(t)), patch.object(usb_ui,'MOUNT',Path(t)):
            class Handler(handler_factory(SimpleNamespace(weather_toggle_token='test-token'))):
                def log_message(self,*args): pass
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                c.request('GET','/api/simulation/usb');r=c.getresponse();self.assertFalse(json.loads(r.read())['usb']['bkw_active'])
                c.request('POST','/api/simulation/usb',json.dumps({'token':'wrong','command':'bkw-enable'}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,403);r.read();self.assertFalse((Path(t)/'worker.json').exists())
                for command,expected in [('bkw-enable',True),('bkw-disable',False)]:
                    c.request('POST','/api/simulation/usb',json.dumps({'token':'test-token','command':command}),{'Content-Type':'application/json'});r=c.getresponse();self.assertEqual(r.status,200);r.read()
                    data=json.loads((Path(t)/'worker.json').read_text());self.assertEqual(data['bkw_enabled'],expected);self.assertNotIn('bkw_backfill',data);self.assertEqual(data['enabled'],expected);self.assertNotIn('archive_enabled',data)
                c.close()
            finally: server.shutdown();server.server_close();thread.join()
    def test_history_versions_dedup_quota_and_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,1,2,12,tzinfo=timezone.utc);p=payload(date(2027,1,2))
            worker.write_cache(t,p,now);worker.write_cache(t,p,now+timedelta(minutes=1))
            files=list(Path(t).glob('bkw-history-*.json'));self.assertEqual(len(files),1)
            q=payload(date(2027,1,2));q['prices'][0]['feed_in'][0]['value']=0.0123
            old=(Path(t)/'bkw-cache.json').read_bytes()
            with patch.object(worker,'MAX_HISTORY',1):
                with self.assertRaises(worker.WorkerError):worker.write_cache(t,q,now+timedelta(minutes=2))
            self.assertEqual((Path(t)/'bkw-cache.json').read_bytes(),old);self.assertEqual(len(files),1)
            worker.write_cache(t,q,now+timedelta(minutes=2));self.assertEqual(len(list(Path(t).glob('bkw-history-*.json'))),2)
            files[0].write_text('{}')
            with self.assertRaises((worker.WorkerError,KeyError)):worker.write_cache(t,p,now+timedelta(minutes=3))
if __name__=='__main__':unittest.main()

class BkwHistoryTests(unittest.TestCase):
    def test_multiday_dst_missing_corrupt_and_http(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for d in (date(2026,3,29),date(2026,3,30)):
                worker.write_cache(t,payload(d),datetime(d.year,d.month,d.day,12,tzinfo=timezone.utc))
            (root/'bkw-history-corrupt.json').write_text('{}')
            data=worker.read_history(t,date(2026,3,28),date(2026,3,30))
            self.assertEqual(data['invalid_records'],1);self.assertEqual(data['days'][0]['status'],'unavailable')
            self.assertEqual(data['days'][1]['expected'],92);self.assertEqual(data['days'][2]['expected'],96);self.assertEqual(len(data['slots']),188)
            with self.assertRaises(worker.WorkerError):worker.read_history(t,date(2026,1,1),date(2026,2,1))
            with patch.object(worker,'ROOT',root),patch.object(worker,'load_config',return_value={'enabled':True,'bkw_enabled':True}):
                class Handler(handler_factory(SimpleNamespace(weather_toggle_token='test-token'))):
                    def log_message(self,*args): pass
                server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                    c.request('GET','/api/simulation/history?first=2026-03-28&last=2026-03-30');r=c.getresponse();self.assertEqual(r.status,200);self.assertEqual(len(json.loads(r.read())['slots']),188)
                    c.request('GET','/api/simulation/history?first=2026-01-01&last=2026-02-01');r=c.getresponse();self.assertEqual(r.status,400);r.read();c.close()
                finally: server.shutdown();server.server_close();thread.join()

class BkwBackfillTests(unittest.TestCase):
    def test_bounded_history_acquisition_with_fake_http(self):
        import io
        from email.message import Message
        from urllib.parse import urlsplit, parse_qs
        class Opener:
            def __init__(self): self.requests=[]
            def open(self,request,timeout):
                q=parse_qs(urlsplit(request.full_url).query);self.requests.append(q)
                d=datetime.fromisoformat(q['start_timestamp'][0]).date()
                content=json.dumps(payload(d)).encode()
                class Response(io.BytesIO):
                    status=200
                    def __init__(self):
                        super().__init__(content);self.headers=Message();self.headers['Content-Type']='application/json'
                return Response()
        with tempfile.TemporaryDirectory() as t:
            op=Opener();now=datetime(2026,4,1,12,tzinfo=timezone.utc)
            for _ in range(7): self.assertEqual(worker.backfill(t,now,op),'pending')
            self.assertEqual(worker.backfill(t,now,op),'complete');self.assertEqual(len(op.requests),7)
            history=worker.read_history(t,date(2026,3,25),date(2026,3,31),now)
            self.assertTrue(all(d['complete'] for d in history['days']));self.assertEqual(next(d['expected'] for d in history['days'] if d['day']=='2026-03-29'),92)
            self.assertEqual(next(q['start_timestamp'][0] for q in op.requests if q['start_timestamp'][0].startswith('2026-03-29')),'2026-03-29T00:00:00+01:00')
            self.assertEqual(next(q['end_timestamp'][0] for q in op.requests if q['start_timestamp'][0].startswith('2026-03-29')),'2026-03-30T00:00:00+02:00')

class BkwUsbResumeTests(unittest.TestCase):
    def test_missing_mount_and_resume(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2026,4,5,12,tzinfo=timezone.utc)
            for d in (date(2026,4,1),date(2026,4,2),date(2026,4,3)):
                worker.write_cache(t,payload(d),datetime(d.year,d.month,d.day,12,tzinfo=timezone.utc))
            with patch.object(worker.archive,'check_mount',side_effect=OSError('absent')),patch.object(worker,'_archive_record') as write:
                with self.assertRaises(OSError):worker.archive_history(t,'unused',now)
                write.assert_not_called();self.assertFalse((Path(t)/'bkw-history-usb-cursor').exists())
            saved=[]
            def write(mount,record):
                if len(saved)==1: raise OSError('removed')
                saved.append(record);return True
            with patch.object(worker.archive,'check_mount'),patch.object(worker,'_archive_record',side_effect=write):
                with self.assertRaises(OSError):worker.archive_history(t,'unused',now)
            self.assertTrue((Path(t)/'bkw-history-usb-cursor').exists())
            with patch.object(worker.archive,'check_mount'),patch.object(worker,'_archive_record',side_effect=lambda m,r:(saved.append(r) or True)):
                result=worker.archive_history(t,'unused',now)
            self.assertEqual(result['copied'],2);self.assertEqual(len(saved),3);self.assertEqual(len(set(saved)),3)

class BkwUpgradeTests(unittest.TestCase):
    def test_117_config_and_archive_survive_enable_disable(self):
        with tempfile.TemporaryDirectory() as t,patch.object(usb_ui,'ROOT',Path(t)):
            root=Path(t);cfg={'enabled':True,'archive_enabled':True,'usb_mount':'/share/spv_archive','usb_mount_verified':True,'native_source':'queue'}
            (root/'worker.json').write_text(json.dumps(cfg));saved=b'fixture archive bytes';(root/'archive-sentinel').write_bytes(saved);(root/'preferences-sentinel').write_text('fixture preference')
            usb_ui.action('bkw-enable');updated=json.loads((root/'worker.json').read_text())
            allowed_117={'enabled','bkw_enabled','archive_enabled','usb_mount','usb_mount_verified','usb_device_id','native_source'}
            self.assertFalse(set(updated)-allowed_117);self.assertTrue(updated['bkw_enabled']);self.assertTrue(updated['archive_enabled'])
            usb_ui.action('bkw-disable');rolled=json.loads((root/'worker.json').read_text())
            self.assertFalse(set(rolled)-allowed_117);self.assertTrue(rolled['enabled']);self.assertTrue(rolled['archive_enabled']);self.assertFalse(rolled['bkw_enabled'])
            self.assertEqual((root/'archive-sentinel').read_bytes(),saved);self.assertEqual((root/'preferences-sentinel').read_text(),'fixture preference')

    def test_worker_collects_current_and_one_historical_day(self):
        import io
        from email.message import Message
        from urllib.parse import parse_qs,urlsplit
        class Opener:
            def __init__(self):self.days=[]
            def open(self,request,timeout):
                q=parse_qs(urlsplit(request.full_url).query);d=datetime.fromisoformat(q['start_timestamp'][0]).date() if 'start_timestamp' in q else date(2026,4,1);self.days.append(d)
                body=json.dumps(payload(d)).encode()
                class Response(io.BytesIO):
                    status=200
                    def __init__(self):super().__init__(body);self.headers=Message();self.headers['Content-Type']='application/json'
                return Response()
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}');op=Opener();now=datetime(2026,4,1,12,tzinfo=timezone.utc)
            result=worker.once(t,now=now,opener=op);self.assertEqual(result['bkw'],'complete');self.assertEqual(result['bkw_history'],'pending');self.assertEqual(len(op.days),2)
            replay=worker.read_history(t,min(op.days),max(op.days),now);self.assertEqual(sum(x.get('available',0) for x in replay['days']),192)
