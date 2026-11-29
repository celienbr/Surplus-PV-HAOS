"""The control worker captures the *old* ACK without changing AUTO output.

All adapters in this integration test are memory-only fakes.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haos_diagnostic.app.diagnostic_server import Diagnostic
from haos_diagnostic.app.gp8600 import GP8600
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.measurements import Measurement


class InputDouble:
    def __init__(self, now):
        self.now = now
        self.grid_at = now
        self.temperature_at = now

    def read_gplugk_states(self, *_):
        return ({'entity_id': 'sensor.gplugk_z_pi', 'state': '0',
                 'last_reported': (self.grid_at-timedelta(minutes=7)).isoformat()},
                {'entity_id': 'sensor.gplugk_z_po', 'state': '1.1',
                 'last_reported': self.grid_at.isoformat()})

    def read_temperature_c(self, *_):
        return Measurement(40, self.temperature_at)

    def get_state(self, entity):
        if entity == 'sensor.boiler_temperature':
            return {'entity_id': entity, 'state': '40',
                    'attributes': {'unit_of_measurement': '°C'},
                    'last_updated': self.temperature_at.isoformat()}
        if entity == 'sensor.inverter_power':
            return {'entity_id': entity, 'state': '3.0',
                    'last_reported': self.now.isoformat(),
                    'attributes': {'unit_of_measurement': 'kW',
                                   'device_class': 'power',
                                   'state_class': 'measurement'}}
        return None


class WireDouble:
    def write(self, payload):
        pass

    def close(self):
        pass


class GPIODouble:
    def open(self):
        pass

    def set_active(self, active):
        pass

    def close(self):
        pass


class PriorCommandTests(unittest.TestCase):
    def test_network_event_retains_pre_regulation_ack(self):
        with TemporaryDirectory() as directory:
            start = datetime.now(timezone.utc)
            client = InputDouble(start)
            store = HistoryStore(Path(directory) / 'history.sqlite')
            diag = Diagnostic({
                'grid_backup_enabled': False, 'boiler_max_temp_c': 70,
                'boiler_temperature_entity': 'sensor.boiler_temperature',
                'power_curve_points': '[[0,4],[6000,20]]',
                'power_curve_confirmed': True,
                'pv_actual_power_entity': 'sensor.inverter_power',
                'pv_self_consumption_topology_verified': True,
            }, client, history_store=store,
                dac=GP8600(transport_factory=lambda *args: WireDouble()))
            try:
                diag.output.observe_temperature(Measurement(40,start),70,60,start)
                diag.output.command({'action':'mode','mode':'AUTO_REEL',
                                     'confirmed':True},start)
                diag.heartbeat.start(GPIODouble(),['main'],period=3600,timeout=3600)
                diag.heartbeat.progress('main')
                diag.heartbeat.tick()
                first = diag.poll_once(start)
                first_power = first['requested_boiler_w']
                self.assertGreater(first_power, 0)
                self.assertEqual(len(diag.energy_balance._grid_events), 1)
                self.assertIsNone(diag.energy_balance._grid_events[0][2])

                later = start + timedelta(seconds=10)
                client.grid_at = client.temperature_at = later
                diag.output.observe_temperature(Measurement(40,later),70,60,later)
                second = diag.poll_once(later)
                self.assertGreater(second['requested_boiler_w'], first_power)
                events = list(diag.energy_balance._grid_events)
                self.assertEqual(len(events), 2)
                self.assertAlmostEqual(events[-1][2][0], first_power)
                self.assertLess(events[-1][2][1], events[-1][0])
                self.assertEqual(events[-1][1]['sensors']['pi']['health'],'STALE')
                self.assertEqual(events[-1][1]['sensors']['po']['health'],'FRESH')

                # Consume both network events in the separate PV worker.
                # The first lacks a prior command; the second is a valid
                # historical anchor even though AUTO already wrote a new DAC
                # command after its gPlugK report.
                client.now = later + timedelta(seconds=1)
                diag.poll_pv_once(client.now)
                self.assertIsNotNone(diag.energy_balance.previous)
                self.assertEqual(diag.energy_balance.previous[0], later)
                reasons = diag.energy_balance.daily(client.now)[
                    'balance_diagnostics_since_start']
                self.assertEqual(reasons['DAC_NO_CONFIRMED_COMMAND'], 1)
                self.assertNotIn('COMMAND_CHANGED_AFTER_REPORT', reasons)
            finally:
                diag.heartbeat.stop()
                diag.output.close()
                diag.calibration.close()
                store.close()


if __name__ == '__main__':
    unittest.main()
