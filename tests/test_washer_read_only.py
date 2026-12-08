import io
import json
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

from haos_diagnostic.app.diagnostic_server import handler_factory
from haos_diagnostic.app.ha_client import HomeAssistantClient
from haos_diagnostic.app.washer import WasherView, field_value


class WasherReadOnlyTest(unittest.TestCase):
    def test_fixed_get_projection(self):
        calls = []
        fields = {
            'binary_sensor.lave_linge_connectivite': 'on',
            'switch.lave_linge_alimentation': 'on',
            'sensor.lave_linge_etat': 'run',
            'select.lave_linge_programme_selectionne': 'Mixte',
            'select.lave_linge_programme_actif': 'Mixte',
            'sensor.lave_linge_progression_du_programme': '50',
            'number.lave_linge_delai_avant_la_fin': '13560',
            'sensor.lave_linge_heure_de_fin_de_programme': '2026-12-06T13:10:00+00:00',
        }
        def urlopen(req, timeout):
            self.assertEqual(req.get_method(), 'GET')
            self.assertEqual(timeout, 2)
            self.assertTrue(req.full_url.startswith('http://supervisor/core/api/states/'))
            key = req.full_url.rsplit('/', 1)[1]
            calls.append(key)
            return io.BytesIO(json.dumps({'state':fields[key],
                'attributes':{'unit_of_measurement':'s' if key.startswith('number.') else '%', 'secret':'not-for-ingress'}}).encode())
        with patch('urllib.request.urlopen', side_effect=urlopen):
            view = WasherView(HomeAssistantClient('test-token'), 'lave_linge')
            snap = view.snapshot()
            self.assertEqual(view.snapshot(), snap)
            self.assertEqual(set(calls), set(fields))
            self.assertEqual(len(calls), len(fields))
            self.assertEqual(snap['progress'], 50)
            self.assertEqual(snap['reported_duration_s'], 13560)
            self.assertEqual(snap['active'], 'Mixte')
            self.assertNotIn('secret', str(snap))
            self.assertNotIn('test-token', str(snap))

    def test_disabled_invalid_and_disconnected_do_not_leak_values(self):
        def read(_prefix, f):
            return {'state': 'off' if f == 'connected' else 'old'}
        client = SimpleNamespace(read_washer_state=read)
        self.assertEqual(WasherView(client,'').snapshot(),{'status':'disabled'})
        self.assertEqual(WasherView(client,'../services').snapshot(),{'status':'invalid'})
        self.assertEqual(WasherView(client,'lave_linge').snapshot(),{'status':'offline','connected':False})
        self.assertEqual(WasherView(None,'lave_linge').snapshot(),{'status':'unavailable','configured':True})

    def test_zero_and_missing_are_distinct(self):
        for value in ['unavailable','NaN','Infinity','101','-1','unknown']:
            self.assertIsNone(field_value('progress',{'state':value,'attributes':{'unit_of_measurement':'%'}}))
        self.assertIsNone(field_value('progress',{'state':'0'}))
        self.assertEqual(field_value('progress',{'state':'0','attributes':{'unit_of_measurement':'%'}}),0)
        self.assertIsNone(field_value('finish',{'state':'2026-01-01T10:00:00'}))
        self.assertIsNone(field_value('selected',{'state':'unknown'}))

    def test_reported_duration_is_not_verified_duration(self):
        def reported(value, unit='s'):
            return field_value('reported_duration_s',
                {'state':value,'attributes':{'unit_of_measurement':unit}})
        self.assertEqual(reported('13560'), 13560)
        for value in ('unknown', 'NaN', 'Infinity', '0', '-1', '43201'):
            self.assertIsNone(reported(value))
        self.assertIsNone(reported('226', 'min'))
        self.assertIsNone(reported('13560', None))

    def test_power_off_suppresses_carryover(self):
        states = {'connected':'on','power':'off','active':'Mixte','operation':'inactive','progress':'25','finish':'2026-12-06T13:10:00Z'}
        client = SimpleNamespace(read_washer_state=lambda _,field: {'state':states.get(field),'attributes':{'unit_of_measurement':'%'}})
        s = WasherView(client, 'lave_linge').snapshot()
        self.assertEqual(s['status'], 'online')
        self.assertFalse(s['power'])
        for name in ['active','progress','finish']:
            self.assertIsNone(s[name])

    def test_http_no_write_or_query_override(self):
        diag = SimpleNamespace(washer_view=WasherView(None,'lave_linge'))
        with ThreadingHTTPServer(('127.0.0.1',0),handler_factory(diag)) as server:
            th = Thread(target=server.serve_forever,daemon=True)
            th.start()
            url=f'http://127.0.0.1:{server.server_port}/api/washer'
            try:
                with urllib.request.urlopen(url) as r:
                    self.assertEqual(json.load(r)['status'],'unavailable')
                for req, status in [(url+'?entity=switch.other',400),
                    (urllib.request.Request(url,data=b'{}',method='POST'),405)]:
                    with self.assertRaises(urllib.error.HTTPError) as cm:
                        urllib.request.urlopen(req)
                    self.assertEqual(cm.exception.code,status)
            finally:
                server.shutdown()
                th.join()
