"""Exercise the current command contract over loopback with in-memory adapters."""
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase

from haos_diagnostic.app.diagnostic_server import Diagnostic, handler_factory
from haos_diagnostic.app.gp8600 import GP8600
from test_energy_balance_prewrite import GPIODouble, WireDouble
from test_issue118_origin_day import Inputs


class OutputIngress(TestCase):
    def setUp(self):
        data = TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.source = Inputs()
        self.source.now = datetime.now(timezone.utc)
        self.source.water = 40
        diag = self.diag = Diagnostic(
            dict(boiler_temperature_entity='sensor.water', boiler_max_temp_c=70,
                 power_curve_points='[[0,4],[6000,20]]', power_curve_confirmed=True),
            self.source, user_settings_path=Path(data.name)/'settings.json',
            dac=GP8600(transport_factory=lambda *_: WireDouble()))
        self.addCleanup(diag.output.close)
        self.addCleanup(diag.calibration.close)
        diag.heartbeat.start(GPIODouble(), ['main'], period=3600, timeout=3600)
        self.addCleanup(diag.heartbeat.stop)
        diag.heartbeat.progress('main')
        diag.heartbeat.tick()
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_factory(diag))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.address = server.server_address
        self.token = self.get()['token']

    def request(self, method, path, body=None):
        conn = HTTPConnection(*self.address, timeout=3)
        try:
            conn.request(method, path, body, {'Content-Type':'application/json'})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def get(self, path='/api/output'):
        status, body = self.request('GET', path)
        self.assertEqual(status, 200)
        return json.loads(body)

    def post(self, command, expected=200, *, path='/api/output', valid=True):
        payload = {'command':command, 'token':self.token if valid else 'invalid'}
        status, _ = self.request('POST', path, json.dumps(payload))
        self.assertEqual(status, expected)

    def test_invalid_session_and_unknown_actions_do_not_write(self):
        writes = self.diag.output.i2c_writes
        self.post({'action':'stop'}, 403, valid=False)
        self.post({'action':'gpio','pin':17}, 400)
        self.post({'action':'mode','mode':'MANUEL_REEL','target_c':55}, 400)
        self.assertEqual(self.diag.output.i2c_writes, writes)
        self.assertEqual(self.diag.output.requested_ma, 0)

    def test_obsolete_modes_rejected_and_measurements_read_only(self):
        writes = self.diag.output.i2c_writes
        self.post({'action':'mode','mode':'BANC_DAC','isolated':True}, 400)
        self.post({'action':'bench','enabled':True,'current_ma':4}, 400)
        self.post({'action':'mode','mode':'MANUEL','target_c':55}, 400)
        self.post({'voltage_v':1,'resistance_ohm':250}, 405, path='/api/dac-measurements')
        self.assertEqual(self.get('/api/dac-measurements')['points'], [])
        self.assertEqual(self.diag.output.i2c_writes, writes)

    def test_confirmed_manual_and_limit_return(self):
        self.post({'action':'mode','mode':'MANUEL_REEL','target_c':55,'confirmed':True})
        self.assertEqual(self.get()['mode'], 'MANUEL_REEL')
        self.post({'action':'manual','percent':100})
        self.assertEqual(self.get()['dac']['last_acknowledged_ma'], 20)
        self.source.water = 55
        self.source.now = datetime.now(timezone.utc)
        self.diag.refresh_control_temperature_once()
        state = self.get()
        self.assertEqual(state['dac']['last_acknowledged_ma'], 0)
        self.assertEqual(state['requested_ma'], 0)
        self.assertEqual(self.diag.requested_mode, 'AUTO')
        self.post({'action':'stop'})
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertEqual(self.get()['requested_ma'], 0)
