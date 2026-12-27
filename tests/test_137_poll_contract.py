"""#137 real Diagnostic.poll_once tests using simulated HA, DAC and GPIO."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from haos_diagnostic.app.absence_store import Absence
from test_alpha74_controls import Controls


class AbsencePollContract(unittest.TestCase):
    fixture = Controls.fixture

    def absence(self):
        return Absence.from_settings({'enabled':True, 'departure':'2026-12-10', 'arrival':'2026-12-12'})

    def configure(self):
        client, diag = self.fixture()
        diag._experimental_absence = self.absence()
        diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
        return client,diag

    @staticmethod
    def advance(client, diag, *, water=None):
        client.now += timedelta(seconds=2)
        client.grid_at = client.now
        if water is not None:
            client.water = water
        diag.refresh_control_temperature_once()
        return diag.poll_once(client.now)

    def test_import_does_not_launch_confort_or_first_shower(self):
        client,diag=self.configure()
        result=self.advance(client,diag,water=47)
        self.assertNotEqual(result['control_state'],'COMFORT_BACKUP')
        self.assertEqual(result['requested_boiler_w'],0)
        self.assertEqual(result['first_shower']['status'],'ABSENCE_SUSPENDED')

    def test_existing_comfort_ends_on_absence_activation(self):
        client,diag=self.fixture()
        diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
        before=self.advance(client,diag,water=47)
        self.assertEqual(before['control_state'],'COMFORT_BACKUP')
        self.assertGreater(before['requested_boiler_w'],0)
        diag._experimental_absence=self.absence()
        after=self.advance(client,diag)
        self.assertNotEqual(after['control_state'],'COMFORT_BACKUP')
        self.assertEqual(after['requested_boiler_w'],0)
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_solar_uses_comfort_ceiling_and_stops_at_it(self):
        client,diag=self.configure()
        def grid(pi,po):
            def sensor(entity,value):
                return {'entity_id':entity,'state':str(value),'last_reported':client.grid_at.isoformat(),
                        'attributes':{'unit_of_measurement':'kW'}}
            return sensor(pi,0),sensor(po,2)
        client.read_gplugk_states=grid
        for _ in range(3):
            below=self.advance(client,diag,water=54)
        self.assertNotEqual(below['control_state'],'COMFORT_BACKUP')
        self.assertGreater(below['requested_boiler_w'],0)
        self.assertLessEqual(below['requested_boiler_w'],diag.options['max_power_w'])
        for temp in (55,56):
            result=self.advance(client,diag,water=temp)
            self.assertEqual(result['requested_boiler_w'],0)
            self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_return_day_resumes_normal_due_plan(self):
        client,diag=self.configure()
        diag._experimental_absence=Absence.from_settings(
            {'enabled':True,'departure':'2026-12-10','arrival':'2026-12-11'})
        during=self.advance(client,diag,water=47)
        self.assertNotEqual(during['control_state'],'COMFORT_BACKUP')
        client.now += timedelta(days=1)
        after=self.advance(client,diag,water=47)
        self.assertEqual(after['control_state'],'COMFORT_BACKUP')

    def test_thermal_failure_never_invokes_rescue(self):
        client,diag=self.configure()
        self.advance(client,diag,water=47)
        with patch.object(diag,'_rescue_existing_appointment',side_effect=AssertionError('rescue invoked')):
            result=self.advance(client,diag,water=-100)
        self.assertNotEqual(result['control_state'],'COMFORT_BACKUP')
        self.assertEqual(result['requested_boiler_w'],0)


if __name__=='__main__':
    unittest.main()
