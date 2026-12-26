import sqlite3, unittest, tempfile, threading, json
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from contextlib import closing
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from haos_diagnostic.app.boiler_energy import BoilerEnergy, Reading
from haos_diagnostic.app.surplus_cumul.runtime import CumulativeRuntime
from haos_diagnostic.app.diagnostic_server import handler_factory

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name); self.stop=threading.Event()
        self.energy=BoilerEnergy(SimpleNamespace(path=self.base/'history.sqlite3'))
        self.ledger=self.base/'cumul.sqlite3'
        self.start=datetime.now(timezone.utc)-timedelta(minutes=20)
        self.runtime=CumulativeRuntime(self.energy.path,self.ledger,self.stop)

    def init(self):
        self.energy.flush(self.start)
        self.runtime.collect_once(self.start)
    def pair(self,offset,label='SURPLUS',watts=3600):
        ack=1_000_000_000+offset*1_000_000_000
        for second in (offset,offset+2):
            now=self.start+timedelta(seconds=second)
            reading=Reading(now,'DAC_CONFIRMED','estimated',watts,('AUTO_REEL',1,()),ack+(second-offset)*1_000_000_000,offset+1,ack,ack,60,(label,ack,1,4))
            self.energy.observe(reading,now,'UNCONFIGURED')
        self.energy.flush(self.start+timedelta(seconds=offset+3))
    def number(self,key='kwh'):
        return Decimal(self.runtime.snapshot()['periods']['all'][key])

    def test_real_source_persistence_restart_replay(self):
        self.init()
        self.pair(10);self.pair(20,'COMFORT'); self.pair(30,'MANUAL')
        self.runtime.collect_once(self.start+timedelta(seconds=60))
        self.assertEqual(self.number(),Decimal('.002'))
        self.runtime=CumulativeRuntime(self.energy.path,self.ledger,self.stop)
        self.runtime.collect_once(self.start+timedelta(seconds=61))
        self.assertEqual(self.number(),Decimal('.002'))
        self.pair(70); self.runtime.collect_once(self.start+timedelta(seconds=80))
        self.assertEqual(self.number(),Decimal('.004'))
        with closing(sqlite3.connect(self.ledger)) as db:self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
    def test_prior_install_no_backfill_and_no_source_zero(self):
        self.pair(0)
        self.runtime.collect_once(self.start+timedelta(seconds=5))
        self.assertEqual(self.number(),0)
        self.pair(10); self.runtime.collect_once(self.start+timedelta(seconds=20))
        self.assertEqual(self.number(),Decimal('.002'))
        self.energy.path.unlink()
        self.runtime.collect_once(self.start+timedelta(seconds=21))
        self.assertEqual(self.runtime.snapshot()['status'],'unavailable')
        self.assertEqual(self.number(),Decimal('.002'))
    def test_missing_source_initial(self):
        self.runtime.collect_once(self.start)
        self.assertIsNone(self.runtime.snapshot()['periods'])
        self.assertEqual(self.runtime.snapshot()['status'],'unavailable')
    def test_time_gap_and_compaction(self):
        self.init(); self.pair(10);self.runtime.collect_once(self.start+timedelta(seconds=20))
        later=self.start+timedelta(hours=74)
        self.runtime.collect_once(later)
        self.assertTrue(self.runtime.snapshot()['coverage_incomplete'])
        self.assertEqual(self.number(),Decimal('.002'))
        self.runtime.collect_once(later+timedelta(seconds=10))
        self.assertEqual(self.number(),Decimal('.002'))
    def test_http_csrf_tariff_and_no_commands(self):
        self.init()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_factory(SimpleNamespace(cumul_runtime=self.runtime,weather_toggle_token='fake-csrf')))
        runner=threading.Thread(target=server.serve_forever,daemon=True);runner.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_port)
        def post(token,v):
            request=Request(base+'/api/cumulative',data=json.dumps({'token':token,'command':v}).encode(),headers={'Content-Type':'application/json'})
            with urlopen(request) as response:return response.status
        with self.assertRaises(HTTPError) as e:post('bad',{'delta_chf_per_kwh':'0.2'})
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(HTTPError) as e:post('fake-csrf',{'power':6000})
        self.assertEqual(e.exception.code,400)
        self.assertEqual(post('fake-csrf',{'delta_chf_per_kwh':'0.25'}),200)
        with urlopen(base+'/api/cumulative') as response:
            self.assertEqual(json.load(response)['tariff_chf_per_kwh'],'0.25')
        with urlopen(base+'/cumul.js') as response:self.assertIn(b'SurplusCumul',response.read())
    def test_tariff_change_past_unchanged(self):
        self.init();self.pair(10)
        self.runtime.collect_once(self.start+timedelta(seconds=20))
        self.runtime.set_tariff({'delta_chf_per_kwh':'0.2'})
        self.assertEqual(self.number('unpriced_kwh'),Decimal('.002'))
        self.assertEqual(self.number('priced_chf'),0)
        self.assertIsNone(self.runtime.snapshot()['periods']['all']['estimated_chf'])

if __name__=='__main__':unittest.main()
