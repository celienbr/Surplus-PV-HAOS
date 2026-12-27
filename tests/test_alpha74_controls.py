"""Real diagnostic entry points with memory-only HA, I²C and GPIO."""
from contextlib import ExitStack
from datetime import datetime, timedelta
import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from haos_diagnostic.app import diagnostic_server as srv, output_control
from haos_diagnostic.app.gp8600 import GP8600
from haos_diagnostic.app.measurements import Measurement
from test_energy_balance_prewrite import GPIODouble, WireDouble
from test_issue118_origin_day import Inputs, local


class Controls(TestCase):
    def fixture(self, trace=False, *, before_cycle=False, backup_store=None, fixture_time=None, comfort_time="16:13", settings_path=None, extra_options=None, origin_time=None):
        stack = ExitStack()
        self.addCleanup(stack.close)
        client = Inputs()
        client.now = (origin_time or local(12, 0)) if before_cycle else local(16, 12)
        origin = client.now
        client.water, client.import_kw = 47, 1
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return client.now.astimezone(tz)
        for module in (srv, output_control):
            stack.enter_context(patch.object(module, 'datetime', Clock))
        if before_cycle:
            simulated_tick = lambda: 10000. + (client.now-origin).total_seconds()
            stack.enter_context(patch.object(srv.time, 'monotonic', side_effect=simulated_tick))
            stack.enter_context(patch.object(output_control, 'monotonic', side_effect=simulated_tick))
        options=dict(telemetry_preview=trace, boiler_max_temp_c=70, weather_min_c=55,
            grid_backup_enabled=True, comfort_time=comfort_time, boiler_temperature_entity='sensor.water',
            power_curve_points='[[0,4],[6000,20]]', power_curve_confirmed=True)
        options.update(extra_options or {})
        diag = srv.Diagnostic(options, client,
            dac=GP8600(transport_factory=lambda *_: WireDouble()), backup_store=backup_store,
            user_settings_path=settings_path)
        if before_cycle:
            client.now = fixture_time or local(16, 12)
            client.grid_at = client.now
            diag.refresh_control_temperature_once()
        stack.callback(diag.calibration.close)
        stack.callback(diag.output.close)
        diag.heartbeat.start(GPIODouble(), ['main'], period=3600, timeout=3600)
        stack.callback(diag.heartbeat.stop)
        diag.heartbeat.progress('main')
        diag.heartbeat.tick()
        return client, diag

    def test_active_target(self):
        c, d = self.fixture()
        d.set_output(dict(action='mode', mode='MANUEL_REEL', target_c=60, confirmed=True))
        d.set_output(dict(action='manual', percent=25))
        writes = d.output.i2c_writes
        def apply(target):
            htype = srv.handler_factory(d)
            h = htype.__new__(htype)
            raw = json.dumps(dict(token=d.weather_toggle_token,command=dict(action='manual_target',
                target_c=target,revision=d.output.revision))).encode()
            h.path = '/api/output'
            h.headers = {'Content-Type':'application/json','Content-Length':str(len(raw))}
            h.wfile,h.rfile = BytesIO(),BytesIO(raw)
            status = []
            h.send_response = status.append
            h.send_header = lambda *_: None
            h.end_headers = lambda: None
            h.do_POST()
            if status == [400]:
                raise ValueError(json.loads(h.wfile.getvalue())['error'])
            self.assertEqual(status,[200])
        apply(58)
        self.assertEqual((d.output.target_c, d.output.manual_percent, d.output.i2c_writes), (58,25,writes))
        for invalid in (29,71):
            with self.assertRaises(ValueError):
                apply(invalid)
        c.now += timedelta(minutes=5)
        with self.assertRaises(ValueError):
            apply(50)
        d.output.observe_temperature(Measurement(47,c.now),70,60,c.now)
        apply(47)
        self.assertEqual(d.requested_mode,'AUTO')
        self.assertEqual(d.output.requested_ma,0)

    def test_backup_recovery(self):
        for outcome in ('resume','reached','expired','stop'):
            with self.subTest(outcome=outcome):
                c,d = self.fixture()
                d.set_output(dict(action='mode', mode='AUTO_REEL', confirmed=True))
                def poll(water, seconds):
                    c.now += timedelta(seconds=seconds)
                    c.grid_at = c.now
                    c.water = water
                    d.refresh_control_temperature_once()
                    return d.poll_once(c.now)
                self.assertEqual(poll(47,1)['control_state'], 'COMFORT_BACKUP')
                for _ in range(2):
                    paused = poll(-100,1)
                    self.assertEqual(paused['comfort']['backup_cycle_state'], 'WAITING_SENSOR')
                    self.assertEqual(paused['requested_boiler_w'],0)
                    self.assertEqual(paused['comfort']['last_valid_measure']['temperature_c'],47)
                if outcome=='stop':
                    d.set_output({'action':'stop'})
                returned = poll(55 if outcome=='reached' else 47.5, 7200 if outcome=='expired' else 5)
                if outcome=='resume':
                    self.assertEqual(returned['control_state'],'COMFORT_BACKUP')
                    self.assertGreater(returned['requested_boiler_w'],0)
                    self.assertNotEqual(poll(55,1)['control_state'],'COMFORT_BACKUP')
                else:
                    self.assertNotEqual(returned['control_state'],'COMFORT_BACKUP')
                    self.assertEqual(returned['requested_boiler_w'],0)
                    if outcome=='expired':
                        self.assertEqual(returned['comfort']['backup_cycle_state'],'EXPIRED')

    def test_valid_measure_keeps_original_plan_on_sensor_failure(self):
        c,d = self.fixture()
        d.set_output(dict(action='mode',mode='AUTO_REEL',confirmed=True))
        c.now += timedelta(seconds=1)
        c.grid_at = c.now
        valid = d.poll_once(c.now)
        last = valid['comfort']['last_valid_measure']
        self.assertEqual(last['temperature_c'],47)
        self.assertEqual(last['remaining_kwh'], valid['comfort']['energy_needed_kwh'])
        self.assertEqual(last['plan_start'], valid['comfort']['latest_start'])
        self.assertEqual(last['plan_deadline'], valid['comfort']['deadline_utc'])
        self.assertEqual(last['grace_minutes'], d.options['comfort_grace_minutes'])
        c.water = -100
        c.now += timedelta(seconds=1)
        c.grid_at = c.now
        failed = d.poll_once(c.now)
        self.assertEqual(failed['comfort']['last_valid_measure'],last)
        self.assertEqual(failed['requested_boiler_w'],0)

    def test_trace_does_not_change_control(self):
        from haos_diagnostic.app.telemetry_export import trace_rows
        from test_issue118_origin_day import get_json
        series = []
        for enabled in (False, True):
            c,d = self.fixture(trace=enabled)
            d.options['grid_backup_enabled'] = False
            d.set_output(dict(action='mode', mode='AUTO_REEL', confirmed=True))
            results = []
            for net in (-2,-0.2,0,1.5):
                c.now += timedelta(seconds=2)
                c.grid_at = c.now
                c.read_gplugk_states = lambda pi,po: tuple(dict(entity_id=entity,state=str(kw),
                    last_reported=c.grid_at.isoformat(),attributes={'unit_of_measurement':'kW'})
                    for entity,kw in ((pi,max(0,net)),(po,max(0,-net))))
                r = d.poll_once(c.now)
                results.append((r['requested_boiler_w'],r['control_state'],d.output.snapshot()['requested_ma']))
            series.append(results)
            trace = list(trace_rows(get_json(d,'/api/telemetry')))
            if enabled:
                self.assertEqual(len(trace),4)
                self.assertEqual(trace[-1]['pi_kw'],1.5)
                self.assertEqual(trace[-1]['po_kw'],0)
                self.assertEqual(trace[-1]['net_error_w'],1500 + d.options['target_export_w'])
                self.assertIsNotNone(trace[-1]['limited_delta_w'])
                self.assertEqual(trace[-1]['final_w'], results[-1][0])
                self.assertIsNotNone(trace[-1]['ack_age_s'])
                self.assertEqual(trace[-1]['requested_ma'],trace[-1]['ack_ma'])
            else:
                self.assertEqual(trace,[])
        self.assertEqual(*series)

    def test_optional_trace_failure_keeps_control_and_liveness(self):
        results = []
        for fail in (False, True):
            c, d = self.fixture(trace=True)
            d.set_output(dict(action='mode', mode='AUTO_REEL', confirmed=True))
            with patch.object(d, '_heartbeat_capability', wraps=d._heartbeat_capability) as progress:
                with patch.object(d, '_trace_decision',
                                  side_effect=ValueError('synthetic optional trace failure') if fail else None,
                                  wraps=None if fail else d._trace_decision):
                    for _ in range(2):
                        c.now += timedelta(seconds=1)
                        c.grid_at = c.now
                        d.refresh_control_temperature_once()
                        result = d.poll_once(c.now)
                        results.append((fail, result['control_state'], result['requested_boiler_w'],
                                        d.output.snapshot()['requested_ma']))
                self.assertEqual(sum(call.args[0]=='main' for call in progress.call_args_list), 2)
        self.assertEqual([r[1:] for r in results if not r[0]], [r[1:] for r in results if r[0]])

    def test_loss_simulation_does_not_supply_a_temperature(self):
        # Sensitivity example, not connected to the controller. A mixed
        # 300 L tank has ~0.349 kWh/K. Replacement water assumed at 10 °C.
        heat_capacity = 300 * 1.163 / 1000
        start_c = 47
        deficit = (55-start_c)*heat_capacity
        self.assertAlmostEqual(deficit,2.7912)
        remaining = []
        for minutes, draw_l in ((1,0),(30,0),(30,60)):
            mixed_c = start_c - draw_l/300*(start_c-10)
            remaining.append((55-mixed_c)*heat_capacity)
            # Hypothetical 6 kW during the outage, no standing losses.
            apparent_c = mixed_c + 6*minutes/60/heat_capacity
            if minutes==30 and draw_l==0:
                self.assertGreater(apparent_c,55)
            if draw_l==60:
                self.assertLess(apparent_c,55)
        self.assertGreater(remaining[-1],deficit)
