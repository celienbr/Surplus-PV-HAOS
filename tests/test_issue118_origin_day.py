"""One synthetic Zurich day, replayed with and without the missing evidence."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from haos_diagnostic.app import boiler_energy, diagnostic_server as srv, output_control
from haos_diagnostic.app.gp8600 import GP8600
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.measurements import Measurement
from test_energy_balance_prewrite import GPIODouble, WireDouble


def local(h, m, s=0):
    return datetime(2026, 12, 10, h, m, s, tzinfo=ZoneInfo('Europe/Zurich')).astimezone(timezone.utc)


class Inputs:
    def read_gplugk_states(self, pi, po):
        def state(entity, kw):
            return dict(entity_id=entity, state=str(kw), last_reported=self.grid_at.isoformat(),
                        attributes={'unit_of_measurement': 'kW'})
        return state(pi, self.import_kw), state(po, 0)

    def read_temperature_c(self, entity):
        return Measurement(self.water, self.now)

    def get_state(self, entity):
        assert entity == 'sensor.inverter_power', entity
        return dict(entity_id=entity, state=str(self.pv_w), last_reported=self.report.isoformat(),
                    attributes=dict(unit_of_measurement='W', device_class='power', state_class='measurement'))


def get_json(diag, path):
    handler_type = srv.handler_factory(diag)
    handler = handler_type.__new__(handler_type)
    handler.path = path
    handler.wfile = BytesIO()
    statuses = []
    handler.send_response = statuses.append
    handler.send_header = lambda *_: None
    handler.end_headers = lambda: None
    handler.do_GET()
    assert statuses == [200], statuses
    return json.loads(handler.wfile.getvalue())


class OriginDay(TestCase):
    def replay(self, covered, backup_ack='coherent'):
        with TemporaryDirectory() as directory, ExitStack() as stack:
            client = Inputs()
            client.water, client.now = 40, local(13,40,20)
            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return client.now.astimezone(tz)

            for module in (srv, boiler_energy, output_control):
                stack.enter_context(patch.object(module, 'datetime', Clock))

            store = HistoryStore(Path(directory) / 'history.db')
            stack.callback(store.close)
            diag = srv.Diagnostic(dict(weather_min_c=55, boiler_max_temp_c=70, comfort_time='16:13',
                boiler_temperature_entity='sensor.water', pv_actual_power_entity='sensor.inverter_power',
                power_curve_points='[[0,4],[6000,20]]', power_curve_confirmed=True,
                pv_self_consumption_topology_verified=True), client, history_store=store,
                dac=GP8600(transport_factory=lambda *_: WireDouble()))
            stack.callback(diag.calibration.close)
            stack.callback(diag.output.close)
            diag.heartbeat.start(GPIODouble(), ['main'], period=3600, timeout=3600)
            stack.callback(diag.heartbeat.stop)
            diag.heartbeat.progress('main')
            diag.heartbeat.tick()

            def tick():
                return int((client.now-local(0, 0)).total_seconds()) * 10**9
            for module in (boiler_energy, output_control):
                stack.enter_context(patch.object(module, 'monotonic_ns', tick))
            client.now = local(13, 40, 20)
            out = diag.output
            out.observe_temperature(Measurement(40, client.now), 70, 60, client.now)
            out.command({'action':'mode','mode':'AUTO_REEL','confirmed':True}, client.now)
            # Drive the ACK independently of regulation. The real writer uses
            # the in-memory I2C transport; no closed-loop thermal model.
            stack.enter_context(patch.object(out, 'observe_auto', return_value=None))
            episodes = [('solar', local(13,40,22)), ('import', local(14,0)),
                        ('stale', local(15,0)), ('backup', local(16,10)),
                        ('late', local(16,12,55))]
            freeze = local(16,13)
            for name, start in episodes:
                client.now = start - timedelta(seconds=1)
                out._write(8)  # 8 mA on the fixture curve = 1500 W
                out.requested_ma = 8
                out.enabled = True  # replay an already enabled, acknowledged output
                client.water = 40
                client.pv_w = 1500 if name == 'solar' else 0
                client.import_kw = 0 if name == 'solar' else 1.5
                diag.options['grid_backup_enabled'] = name == 'backup' and not covered
                for offset in (0, 4):
                    if name == 'backup' and backup_ack == 'mismatch':
                        out.requested_ma = 9  # measured network cannot qualify this mismatched command
                    client.report = client.now = start + timedelta(seconds=offset)
                    client.grid_at = client.report
                    if name == 'stale' and not covered:
                        client.grid_at -= timedelta(minutes=5)
                    delayed = name == 'late' and offset == 4 and not covered
                    if delayed:
                        diag.observe_boiler_energy()  # independent ACK seen before freeze
                        client.now = freeze + timedelta(seconds=1)
                    out.observe_temperature(Measurement(40, client.now),70,60,client.now)
                    diag.poll_once(client.now)
                    if name == 'stale' and not covered:
                        self.assertFalse(diag.energy_balance._grid_events)
                        self.assertTrue(all(s['health']=='STALE' for s in diag.sensor_diagnostics.values()))
                    if name == 'backup' and not covered:
                        self.assertEqual(diag.latest['control_state'], 'COMFORT_BACKUP')
                        event = diag.energy_balance._grid_events[-1]
                        if backup_ack == 'coherent':
                            self.assertEqual(event[2][0], 1500)
                            self.assertEqual(event[2][2], 'estimated')
                            self.assertIsNone(event[3])
                        else:
                            self.assertEqual(event[2:4], (None, 'DAC_ACK_COMMAND_MISMATCH'))
                            out.requested_ma = 8  # keep the independent runtime energy read coherent

                    diag.poll_pv_once(client.now)
                    if not delayed:
                        diag.observe_boiler_energy()
                if name == 'backup' and not covered:
                    self.assertEqual(diag.boiler_energy.last_event[0], 'BACKUP_CONFIRMED')
                    if backup_ack == 'mismatch':
                        self.assertGreater(diag.energy_balance.daily(client.now)
                            ['balance_diagnostics_since_start']['DAC_ACK_COMMAND_MISMATCH'], 0)
            diag.boiler_energy.flush(client.now)
            client.now = freeze + timedelta(seconds=2)
            out.observe_temperature(Measurement(54,freeze),70,60,client.now)
            diag.capture_daily_energy(client.now)
            self.assertIsNone(diag.energy_snapshots.read('2026-12-10'))
            out.observe_temperature(Measurement(55,freeze),70,60,client.now)
            diag.capture_daily_energy(client.now)
            archive_path = '/api/comfort-energy/archive?day=2026-12-10'
            saved = get_json(diag, archive_path)['snapshot']
            self.assertEqual(saved['captured_at'], freeze.isoformat())
            data = saved['data']
            # Five separated 4 s windows at 1.5 kW. No energy assigned in gaps.
            one = 1.5 * 4 / 3600
            total = data['boiler_total']['kwh']
            share = data['boiler_attribution']
            self.assertEqual(data['boiler_total']['source_seconds'], {'estimated':20})
            self.assertAlmostEqual(total, 5*one)
            self.assertTrue(share['subset_of_boiler_total'])
            self.assertAlmostEqual(share['boiler_kwh'], one)
            apportioned = 4 if covered else 2 if backup_ack == 'coherent' else 1
            self.assertAlmostEqual(share['grid_kwh'], apportioned*one)
            self.assertEqual(share['seconds'], (apportioned+1)*4)
            self.assertAlmostEqual(total-share['boiler_kwh']-share['grid_kwh'], (4-apportioned)*one)
            direct = get_json(diag, '/api/comfort-energy')
            self.assertEqual(direct['energy_snapshot'], saved)
            self.assertAlmostEqual(direct['boiler_attribution']['grid_kwh'], (apportioned + (not covered))*one)
            row = 'SELECT captured_at, CAST(payload AS BLOB) FROM daily_energy_snapshot_v1'
            original = store.db.execute(row).fetchone()
            diag.capture_daily_energy(client.now + timedelta(seconds=1))
            self.assertEqual(store.db.execute(row).fetchone(), original)
            self.assertEqual(get_json(diag, archive_path)['snapshot'], saved)

    def test_day(self):
        for covered in (False, True):
            with self.subTest(covered=covered):
                self.replay(covered)
        with self.subTest(covered=False, backup_ack='mismatch'):
            self.replay(False, 'mismatch')
