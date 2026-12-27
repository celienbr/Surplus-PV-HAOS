"""Synthetic contract for the optional #136 LIVE projection; no HA."""
import unittest
from datetime import datetime, timezone

from haos_diagnostic.app.pv_home_model import model, decorate_snapshot
from haos_diagnostic.app.telemetry_export import comfort_energy, latest_blob, read_comfort_summary
import json


def fixture():
    start = '2026-12-25T00:00:00+01:00'
    cutoff = '2026-12-25T16:36:48+01:00'
    return {
        'local_day': '2026-12-25', 'calculation_cutoff': cutoff,
        'pv_home_estimated_schema': 1,
        'pv_home_estimated_identity': {'day':'2026-12-25','period_start':start,
                                      'cutoff':cutoff,'topology_confirmed':True},
        'production_kwh':4.410, 'production_through':'2026-12-25T16:21:19+01:00',
        'boiler_total':{'kwh':9.112,'seconds':30000,'period_start':start,
                        'cutoff':cutoff,'through':'2026-12-25T16:36:47+01:00'},
        'estimated_boiler_attribution':{'estimated_origin':True,'subset_of_boiler_total':True,
                        'boiler_kwh':.963,'grid_kwh':8.149,'unknown_kwh':0.,
                        'total_kwh':9.112,'seconds':30000,'through':'2026-12-25T16:36:47+01:00'},
        'site_pv':{'self_kwh':4.110,'export_kwh':.300,'seconds':30000},
    }


class PvModelTests(unittest.TestCase):
    def test_late_production_reading_matching_daily_site(self):
        data=fixture(); out=model(data)
        self.assertEqual(out['source'],'SITE')
        self.assertAlmostEqual(out['boiler_kwh'],.963)
        self.assertAlmostEqual(out['other_kwh'],3.147)
        self.assertAlmostEqual(out['export_kwh'],.300)
        self.assertAlmostEqual(out['production_age_seconds'],929)
        self.assertFalse(out['exact_window'])

    def test_large_gap_missing_or_topology_invalid_do_not_invent(self):
        for change in ('coverage','topology','missing'):
            data=fixture()
            if change=='coverage':data['site_pv']['self_kwh']=2.
            if change=='topology':data['pv_home_estimated_identity']['topology_confirmed']=False
            if change=='missing':data.pop('production_kwh')
            out=model(data)
            self.assertEqual(out['source'],'SITE_FALLBACK', change)
            self.assertIsNone(out['boiler_kwh'])
            self.assertAlmostEqual(out['boiler_separate_kwh'],.963)
            self.assertEqual(out['unattributed_kwh'],data['site_pv']['self_kwh'])

    def test_boiler_above_self_is_not_clamped(self):
        data=fixture(); data['site_pv'].update(self_kwh=.5,export_kwh=3.91)
        out=model(data)
        self.assertIsNone(out['boiler_kwh'])
        self.assertIsNone(out['other_kwh'])
        self.assertAlmostEqual(out['boiler_separate_kwh'],.963)
        self.assertEqual(out['reason'],'BOILER_EXCEEDS_SELF')

    def test_old_snapshot_has_no_new_model(self):
        data=fixture(); del data['pv_home_estimated_schema']
        self.assertIsNone(model(data))

    def test_index_does_not_require_reaching_boiler_end(self):
        data=fixture(); data.pop('site_pv')
        data['counter_pv']={'production_kwh':4.4,'export_kwh':.3,
                            'through':'2026-12-25T16:21:19+01:00','seconds':58879}
        out=model(data)
        self.assertEqual(out['source'],'INDEX')
        self.assertAlmostEqual(out['other_kwh'],3.137)
        self.assertFalse(out['exact_window'])

    def test_live_export_is_same_model_and_frozen_never_rebound(self):
        data=fixture(); data['pv_home_model']=model(data)
        moment=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        out=comfort_energy(data,moment)
        self.assertEqual(out['state'],'LIVE')
        self.assertEqual(out['pv_home']['boiler_kwh'],data['pv_home_model']['boiler_kwh'])
        self.assertEqual(out['pv_home']['other_kwh'],data['pv_home_model']['other_kwh'])
        self.assertEqual(out['pv_home']['export_kwh'],data['pv_home_model']['export_kwh'])
        blob=json.loads(latest_blob({},out,moment,0,False))
        self.assertEqual(blob['energy_estimates']['pv_home']['status'],'LIVE')
        data['energy_snapshot']={'day':'2026-12-25','captured_at':data['calculation_cutoff'],
                                 'data':dict(data)}
        frozen=comfort_energy(data,moment)
        self.assertEqual(frozen['state'],'FROZEN')
        self.assertIsNone(frozen['pv_home'])
        self.assertEqual(frozen['pv_home_status'],'MODEL_UNAVAILABLE')

    def test_actual_archive_http_entry_then_export_uses_same_snapshot(self):
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import urlopen
        from types import SimpleNamespace
        from haos_diagnostic.app.diagnostic_server import handler_factory
        data=fixture()
        snapshot={'day':data['local_day'],'captured_at':data['calculation_cutoff'],'data':data}
        before=json.dumps(snapshot,sort_keys=True)
        class Snapshots:
            def read(self,day):
                self.asserted_day=day
                return snapshot
        store=Snapshots()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_factory(SimpleNamespace(energy_snapshots=store)))
        self.addCleanup(server.server_close)
        runner=threading.Thread(target=server.serve_forever,daemon=True)
        runner.start()
        self.addCleanup(server.shutdown)
        url='http://127.0.0.1:%d/api/comfort-energy/archive?day=%s' % (server.server_port,data['local_day'])
        with urlopen(url,timeout=3) as response:
            archive=json.load(response)
        self.assertEqual(json.dumps(snapshot,sort_keys=True),before)
        self.assertEqual(store.asserted_day,data['local_day'])
        self.assertEqual(archive['snapshot']['data']['pv_home_model']['status'],'FROZEN')
        class Reader:
            def read(self,kind,*,day=None):
                if kind!='archive':raise AssertionError('No LIVE fallback allowed')
                return archive
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        result=read_comfort_summary(Reader(),when)
        self.assertEqual(result['pv_home']['status'],'FROZEN')
        self.assertAlmostEqual(result['pv_home']['boiler_kwh'],.963)

    def test_archive_endpoint_model_bound_to_original_immutable_snapshot(self):
        data=fixture()
        snapshot={'day':data['local_day'],'captured_at':data['calculation_cutoff'],'data':data}
        before=json.dumps(snapshot,sort_keys=True)
        decorated=decorate_snapshot(snapshot)
        self.assertEqual(json.dumps(snapshot,sort_keys=True),before)
        self.assertNotIn('pv_home_model',snapshot['data'])
        self.assertEqual(decorated['data']['pv_home_model']['status'],'FROZEN')
        class Source:
            def read(self,kind,*,day=None):
                if kind != 'archive':raise AssertionError('LIVE must not be read after freeze')
                return {'day':day,'snapshot':decorated}
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        result=read_comfort_summary(Source(),when)
        self.assertEqual(result['state'],'FROZEN')
        self.assertEqual(result['pv_home']['status'],'FROZEN')
        self.assertAlmostEqual(result['pv_home']['boiler_kwh'],.963)
        self.assertAlmostEqual(result['pv_home']['other_kwh'],3.147)
        self.assertEqual(result['pv_home']['export_kwh'],.3)

    def test_old_archive_and_different_cutoff_are_explicitly_unavailable(self):
        data=fixture()
        snap={'day':data['local_day'],'captured_at':data['calculation_cutoff'],'data':data}
        del data['pv_home_estimated_schema']
        self.assertIs(decorate_snapshot(snap),snap)
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        result=comfort_energy({'local_day':snap['day'],'energy_snapshot':snap},when)
        self.assertIsNone(result['pv_home'])
        self.assertEqual(result['pv_home_status'],'MODEL_UNAVAILABLE')
        data['pv_home_estimated_schema']=1
        snap['captured_at']='2026-12-25T16:36:47+01:00'
        self.assertIs(decorate_snapshot(snap),snap)

    def test_fallback_index_uses_unattributed_and_separate(self):
        data=fixture(); data.pop('site_pv')
        data['counter_pv']={'production_kwh':2,'export_kwh':.5,'seconds':60}
        out=model(data)
        self.assertEqual(out['source'],'INDEX_FALLBACK')
        self.assertEqual(out['unattributed_kwh'],1.5)
        self.assertEqual(out['boiler_separate_kwh'],.963)
        self.assertIsNone(out['boiler_kwh'])

    def test_null_missing_and_zero_survive_projection(self):
        data=fixture()
        data['production_kwh']=None
        data['site_pv']['self_kwh']=0
        data['site_pv']['export_kwh']=0
        data['pv_home_model']=model(data)
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        pv=comfort_energy(data,when)['pv_home']
        self.assertIsNone(pv['production_kwh'])
        self.assertEqual(pv['self_kwh'],0)
        self.assertEqual(pv['export_kwh'],0)
        self.assertEqual(pv['unattributed_kwh'],0)

    def test_unavailable_archive_never_reads_live(self):
        class Source:
            def read(self,kind,*,day=None):
                if kind!='archive':raise AssertionError('must not read LIVE')
                return None
        when=datetime.fromisoformat(fixture()['calculation_cutoff']).timestamp()
        self.assertEqual(read_comfort_summary(Source(),when)['state'],'ARCHIVE_UNAVAILABLE')

    def test_no_snapshot_allows_live_but_never_fabricates_frozen(self):
        data=fixture();data['pv_home_model']=model(data)
        class Source:
            def read(self,kind,*,day=None):
                return {'day':day,'snapshot':None} if kind=='archive' else data
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        # avoid wall-clock dependency in read_comfort_summary
        from unittest.mock import patch
        with patch('haos_diagnostic.app.telemetry_export.time.time',return_value=when):
            out=read_comfort_summary(Source(),when)
        self.assertEqual(out['pv_home']['status'],'LIVE')

    def test_frozen_cutoff_preserves_microseconds(self):
        data=fixture()
        cutoff='2026-12-25T16:36:48.123456+01:00'
        data['calculation_cutoff']=cutoff
        data['boiler_total']['cutoff']=cutoff
        data['pv_home_estimated_identity']['cutoff']=cutoff
        snap=decorate_snapshot({'day':data['local_day'],'captured_at':cutoff,'data':data})
        when=datetime.fromisoformat(cutoff).timestamp()
        out=comfort_energy({'local_day':data['local_day'],'energy_snapshot':snap},when)
        self.assertEqual(datetime.fromisoformat(out['pv_home']['cutoff']),
                         datetime.fromisoformat(cutoff))

    def test_byte_budget_drops_optional_pv_with_status(self):
        data=fixture();data['pv_home_model']=model(data)
        when=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        energy=comfort_energy(data,when)
        baseline={k:v for k,v in energy.items() if k not in ('pv_home','pv_home_status')}
        for length in range(14000,16384,50):
            pad={'padding':'x'*length}
            plain=latest_blob(pad,baseline,when,0,False)
            candidate=latest_blob(pad,energy,when,0,False)
            out=json.loads(candidate)
            if len(plain)<=16384 and 'pv_home' not in out['energy_estimates']:
                self.assertEqual(candidate,plain)
                self.assertNotIn('pv_home_status',out['energy_estimates'])
                break
        else:
            self.fail('did not exercise optional PV byte-limit fallback')

    def test_wrong_cutoff_refuses_projection(self):
        data=fixture();data['pv_home_model']=model(data)
        data['pv_home_model']['cutoff']='2026-12-25T16:36:47+01:00'
        moment=datetime.fromisoformat(data['calculation_cutoff']).timestamp()
        self.assertIsNone(comfort_energy(data,moment)['pv_home'])


if __name__ == '__main__':
    unittest.main()
