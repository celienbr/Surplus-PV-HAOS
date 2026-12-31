import io
import base64
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from haos_diagnostic.app.simulation import archive, bkw, worker

def payload(d, count=None):
    z=ZoneInfo('Europe/Zurich');a=datetime.combine(d,datetime.min.time(),z).astimezone(timezone.utc);end=datetime.combine(d+timedelta(days=1),datetime.min.time(),z).astimezone(timezone.utc);rows=[]
    while a<end:
        b=a+timedelta(minutes=15);rows.append({'start_timestamp':a.isoformat(),'end_timestamp':b.isoformat(),'feed_in':[{'unit':'CHF_kWh','value':-.02}]});a=b
    return {'publication_timestamp':'2026-01-01T00:00:00Z','prices':rows[:count] if count is not None else rows}
class Response(io.BytesIO):
    def __init__(self,data):
        super().__init__(json.dumps(data).encode());self.status=200;self.headers=Message();self.headers['Content-Type']='application/json'
class Opener:
    def __init__(self,data):self.data=data;self.count=0
    def open(self,req,timeout):self.count+=1;return Response(self.data)
class WorkerTests(unittest.TestCase):
    def setUp(self):
        background=patch.object(worker,'backfill',return_value='complete');background.start();self.addCleanup(background.stop)
        sync=patch.object(worker,'archive_history',return_value={'copied':0,'existing':0,'bounded':False});sync.start();self.addCleanup(sync.stop)
        self.mountfd=patch.object(archive,'_validate_mountfd',return_value=None);self.mountfd.start();self.addCleanup(self.mountfd.stop)
        self.vfat=patch.object(archive,'_vfat_mount',return_value=True);self.vfat.start();self.addCleanup(self.vfat.stop)
        self.identity=patch.object(archive,'_verify_identity',return_value=None);self.identity.start();self.addCleanup(self.identity.stop)
    def test_disabled_and_invalid_config(self):
        with tempfile.TemporaryDirectory() as t:
            opener=Opener({});self.assertEqual(worker.once(t,opener=opener),{'status':'disabled'});self.assertEqual(opener.count,0);self.assertEqual(list(Path(t).iterdir()),[])
            (Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":"true"}')
            self.assertEqual(worker.once(t,opener=opener),{'status':'disabled'});self.assertEqual(opener.count,0)
    def test_arbitrary_mount_rejected(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m:
            cfg={'enabled':True,'archive_enabled':True,'usb_mount':m,'usb_mount_verified':True,'usb_device_id':Path(m).stat().st_dev};(Path(t)/'worker.json').write_text(json.dumps(cfg))
            self.assertIsNone(worker.load_config(t))
    def test_disabled_main_has_no_network_or_writes(self):
        with patch.object(worker.os,'nice'),patch.object(worker,'once',return_value={'status':'disabled'}) as once,patch.object(worker,'write_status') as status,patch.object(worker.time,'sleep',side_effect=StopIteration),patch.object(worker.bkw,'fetch',side_effect=AssertionError('network')):
            with self.assertRaises(StopIteration):worker.main()
            once.assert_called_once();status.assert_not_called()
    def test_target_day_dst(self):
        z=ZoneInfo('Europe/Zurich')
        self.assertEqual(worker.target_day(datetime(2027,3,28,16,59,tzinfo=z)),date(2027,3,28))
        self.assertEqual(worker.target_day(datetime(2027,3,28,17,0,tzinfo=z)),date(2027,3,29))
        self.assertEqual(worker.target_day(datetime(2027,10,31,16,59,tzinfo=z)),date(2027,10,31))
        self.assertEqual(worker.target_day(datetime(2027,10,31,17,0,tzinfo=z)),date(2027,11,1))
    def test_publication_transition_refreshes_next_day(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}')
            z=ZoneInfo('Europe/Zurich');before=datetime(2027,3,28,16,59,tzinfo=z);after=datetime(2027,3,28,17,0,tzinfo=z)
            self.assertEqual(worker.once(t,now=before,opener=Opener(payload(date(2027,3,28))))['bkw'],'complete')
            self.assertEqual(worker.read_cache(t,after)['status'],'stale')
            self.assertEqual(worker.once(t,now=after,opener=Opener(payload(date(2027,3,29))))['bkw'],'complete')
            self.assertEqual(worker.read_cache(t,after)['day'],'2027-03-29')
    def test_cache_atomic_complete_incomplete_stale_corrupt(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,3,28,12,tzinfo=timezone.utc);d=date(2027,3,28);p=payload(d)
            (Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}')
            self.assertEqual(worker.once(t,now=now,opener=Opener(p))['bkw'],'complete')
            r=worker.read_cache(t,now);self.assertTrue(r['complete']);self.assertEqual(r['expected'],92);self.assertEqual(r['status'],'complete')
            worker.write_cache(t,payload(d,10),now+timedelta(minutes=1));self.assertTrue(worker.read_cache(t,now+timedelta(minutes=1))['complete'])
            self.assertEqual(worker.read_cache(t,now+timedelta(days=2))['status'],'stale')
            cache=Path(t)/'bkw-cache.json';cache.write_text('{}');self.assertEqual(worker.read_cache(t,now)['status'],'unavailable')
            result=worker.once(t,now=now,opener=Opener(payload(d,10)));self.assertEqual(result['bkw'],'incomplete');self.assertEqual(worker.read_cache(t,now)['status'],'incomplete')
    def test_success_cache_limits_repeated_requests(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,1,2,12,tzinfo=timezone.utc);(Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}');opener=Opener(payload(date(2027,1,2)))
            worker.once(t,now=now,opener=opener);worker.once(t,now=now+timedelta(minutes=10),opener=opener);self.assertEqual(opener.count,1)
            worker.once(t,now=now+timedelta(hours=1),opener=opener);self.assertEqual(opener.count,2)
    def test_network_failure_preserves_cache(self):
        class Bad:
            def open(self,*a,**kw):raise OSError('offline')
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,1,2,12,tzinfo=timezone.utc);(Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}')
            worker.once(t,now=now,opener=Opener(payload(date(2027,1,2))))
            before=(Path(t)/'bkw-cache.json').read_bytes();self.assertEqual(worker.once(t,now=now+timedelta(hours=1,minutes=1),opener=Bad())['bkw'],'unavailable');self.assertEqual((Path(t)/'bkw-cache.json').read_bytes(),before)
    def test_archive_inbox_bounded_resume_and_mount_loss(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m, patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(worker,'USB_MOUNT',Path(m)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            inbox=Path(t)/'inbox';inbox.mkdir();(Path(m)/'surplus-pv-archives').mkdir()
            for i in range(50):(inbox/f'{i:03}.csv').write_text(f'fake-{i}')
            first=worker.archive_inbox(t,m,Path(m).stat().st_dev);self.assertEqual(first['copied'],48);self.assertTrue(first['bounded'])
            name=next((Path(m)/'surplus-pv-archives').iterdir()).name;rec=json.loads(archive.read_archive(m,name,enabled=True));raw=base64.b64decode(rec['content_base64']);self.assertEqual(raw,(inbox/rec['filename']).read_bytes());self.assertEqual(rec['sha256'],hashlib.sha256(raw).hexdigest())
            second=worker.archive_inbox(t,m,Path(m).stat().st_dev);self.assertEqual(second['copied'],2);self.assertEqual(len(list(inbox.iterdir())),50)
            third=worker.archive_inbox(t,m,Path(m).stat().st_dev);self.assertEqual(third['existing'],48)
            with patch.object(archive.os.path,'ismount',return_value=False):
                with self.assertRaises(archive.ArchiveError):worker.archive_inbox(t,m,Path(m).stat().st_dev)
            self.assertEqual(len(list((Path(m)/'surplus-pv-archives').iterdir())),50)
    def test_explicit_archive_configuration_and_wrong_device(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m, patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(worker,'USB_MOUNT',Path(m)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            root=Path(t);(root/'inbox').mkdir();(root/'inbox'/'lot.csv').write_text('fake telemetry');(Path(m)/'surplus-pv-archives').mkdir()
            cfg={'enabled':True,'bkw_enabled':False,'archive_enabled':True,'usb_mount':m}
            (root/'worker.json').write_text(json.dumps(cfg));self.assertIsNone(worker.load_config(t))
            cfg.update(usb_mount_verified=True,usb_device_id=Path(m).stat().st_dev+1);(root/'worker.json').write_text(json.dumps(cfg));
            with patch.object(archive,'_verify_identity',side_effect=archive.ArchiveError('identity')): self.assertEqual(worker.once(t)['archive'],'unavailable')
            self.assertEqual(list((Path(m)/'surplus-pv-archives').iterdir()),[])
            cfg['bkw_enabled']=True;(root/'worker.json').write_text(json.dumps(cfg));
            with patch.object(archive,'_verify_identity',side_effect=archive.ArchiveError('identity')): res=worker.once(t,now=datetime(2027,1,2,12,tzinfo=timezone.utc),opener=Opener(payload(date(2027,1,2))))
            self.assertEqual(res['bkw'],'complete');self.assertEqual(res['archive'],'unavailable');cfg['bkw_enabled']=False
            cfg['usb_device_id']=Path(m).stat().st_dev;(root/'worker.json').write_text(json.dumps(cfg));opener=Opener({});res=worker.once(t,opener=opener)
            self.assertEqual(opener.count,0);self.assertEqual(res['archive']['copied'],1);self.assertEqual((root/'inbox'/'lot.csv').read_text(),'fake telemetry')
    def test_leftover_temp_never_deleted(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,1,2,12,tzinfo=timezone.utc);part=Path(t)/'bkw-cache.part';part.write_bytes(b'prior')
            with self.assertRaises(OSError):worker.write_cache(t,payload(date(2027,1,2)),now)
            self.assertEqual(part.read_bytes(),b'prior');self.assertFalse((Path(t)/'bkw-cache.json').exists())
    def test_cache_atomic_failure_does_not_replace(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime(2027,1,2,12,tzinfo=timezone.utc);d=date(2027,1,2);worker.write_cache(t,payload(d),now);before=(Path(t)/'bkw-cache.json').read_bytes()
            with patch.object(worker.os,'replace',side_effect=OSError('failure')):
                with self.assertRaises(OSError):worker.write_cache(t,payload(d),now+timedelta(minutes=1))
            self.assertEqual((Path(t)/'bkw-cache.json').read_bytes(),before);self.assertEqual(list(Path(t).glob('*.part')),[])
    def test_tariff_versions_dedup_and_mount_loss(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(worker,'USB_MOUNT',Path(m)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            root=Path(t);dest=Path(m)/'surplus-pv-archives';dest.mkdir();now=datetime(2027,1,2,12,tzinfo=timezone.utc);d=date(2027,1,2)
            cfg={'enabled':True,'bkw_enabled':True,'archive_enabled':True,'usb_mount':m,'usb_mount_verified':True,'usb_device_id':Path(m).stat().st_dev};(root/'worker.json').write_text(json.dumps(cfg))
            first=worker.once(t,now=now,opener=Opener(payload(d)));self.assertEqual(first['tariff_archive'],'copied');self.assertEqual(len(list(dest.iterdir())),1)
            second=worker.once(t,now=now+timedelta(hours=1),opener=Opener(payload(d)));self.assertEqual(second['tariff_archive'],'existing');self.assertEqual(len(list(dest.iterdir())),1)
            changed=payload(d);changed['prices'][0]['feed_in'][0]['value']=-.04
            third=worker.once(t,now=now+timedelta(hours=2),opener=Opener(changed));self.assertEqual(third['tariff_archive'],'copied');self.assertEqual(len(list(dest.iterdir())),2)
            for item in dest.iterdir():
                record=json.loads(archive.read_archive(m,item.name,enabled=True));self.assertEqual(record['kind'],'bkw');self.assertIn('retrieved_at',record);self.assertEqual(record['day'],'2027-01-02')
            before=(root/'bkw-cache.json').read_bytes();opener=Opener(payload(date(2027,1,3)))
            with patch.object(archive.os.path,'ismount',return_value=False):result=worker.once(t,now=now+timedelta(days=1),opener=opener)
            self.assertEqual(result['tariff_archive'],'unavailable');self.assertEqual(result['bkw'],'complete');self.assertEqual(result['bkw_api'],'success');self.assertEqual(opener.count,1);self.assertNotEqual((root/'bkw-cache.json').read_bytes(),before);self.assertEqual(worker.read_history(t,d,d,now+timedelta(days=1))['days'][0]['available'],96)
    def test_corrupt_tariff_archive_blocks_overwrite(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(worker,'USB_MOUNT',Path(m)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            root=Path(t);dest=Path(m)/'surplus-pv-archives';dest.mkdir();now=datetime(2027,1,2,12,tzinfo=timezone.utc)
            cfg={'enabled':True,'bkw_enabled':True,'archive_enabled':True,'usb_mount':m,'usb_mount_verified':True,'usb_device_id':Path(m).stat().st_dev};(root/'worker.json').write_text(json.dumps(cfg))
            worker.once(t,now=now,opener=Opener(payload(date(2027,1,2))));before=(root/'bkw-cache.json').read_bytes();next(dest.iterdir()).write_bytes(b'corrupt')
            opener=Opener(payload(date(2027,1,3)));res=worker.once(t,now=now+timedelta(days=1),opener=opener)
            self.assertEqual(res['tariff_archive'],'unavailable');self.assertEqual(res['bkw'],'complete');self.assertEqual(res['bkw_api'],'success');self.assertEqual(opener.count,1);self.assertNotEqual((root/'bkw-cache.json').read_bytes(),before);self.assertEqual(worker.read_history(t,date(2027,1,2),date(2027,1,2),now+timedelta(days=1))['days'][0]['available'],96)
    def test_missing_or_damaged_history_blocks_fetch_and_reports_untested(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(worker,'USB_MOUNT',Path(m)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            root=Path(t);(Path(m)/'surplus-pv-archives').mkdir();now=datetime(2027,1,2,12,tzinfo=timezone.utc);cfg={'enabled':True,'bkw_enabled':True,'archive_enabled':True,'usb_mount':m,'usb_mount_verified':True,'usb_device_id':Path(m).stat().st_dev};(root/'worker.json').write_text(json.dumps(cfg))
            worker.once(t,now=now,opener=Opener(payload(date(2027,1,2))));before=(root/'bkw-cache.json').read_bytes()
            next(root.glob('bkw-history-*.json')).write_text('{}');opener=Opener(payload(date(2027,1,3)))
            with patch.object(archive.os.path,'ismount',return_value=False):res=worker.once(t,now=now+timedelta(days=1),opener=opener)
            self.assertEqual(res['bkw_reason'],'usb_archive_blocked');self.assertEqual(res['bkw_api'],'not_tested');self.assertEqual(opener.count,0);self.assertEqual((root/'bkw-cache.json').read_bytes(),before)
    def test_last_archive_success_is_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            worker.write_status(t,{'status':'enabled','bkw':'disabled','archive':{'found':1,'copied':1,'existing':0,'failed':0,'bounded':False}})
            first=worker.read_status(t)['last_archive_success']
            worker.write_status(t,{'status':'enabled','bkw':'disabled','archive':'unavailable'})
            self.assertEqual(worker.read_status(t)['last_archive_success'],first)
    def test_status_untrusted_fields_filtered(self):
        with tempfile.TemporaryDirectory() as t:
            worker.write_status(t,{'status':'enabled','bkw':'complete','archive':'disabled','secret':'not exported'})
            result=worker.read_status(t);self.assertEqual(result['status'],'enabled');self.assertEqual(result['bkw'],'complete');self.assertEqual(result['archive'],'disabled');self.assertNotIn('secret',result)

if __name__=='__main__':unittest.main()

class BkwDiagnosticStatus(unittest.TestCase):
    def test_sanitized_reason_and_cache_without_prices(self):
        with tempfile.TemporaryDirectory() as t:
            now=datetime.now(timezone.utc);d=worker.target_day(now);(Path(t)/'worker.json').write_text('{"enabled":true,"bkw_enabled":true}')
            worker.write_cache(t,payload(d),now);worker.write_status(t,{'status':'enabled','bkw':'unavailable','bkw_reason':'dns_error','archive':'disabled','secret':'do-not-export'})
            info=worker.read_status(t);self.assertEqual(info['bkw_reason'],'dns_error');self.assertEqual(info['bkw_cache']['available'],info['bkw_cache']['expected']);self.assertNotIn('slots',json.dumps(info));self.assertNotIn('do-not-export',json.dumps(info))
