"""Software-only calibration tests. No GPIO, I2C or HA network access."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import unittest

from haos_diagnostic.app.night_calibration import NightCalibration, LEVELS
from haos_diagnostic.app.diagnostic_server import Diagnostic
from haos_diagnostic.app.gp8600 import GP8600
from haos_diagnostic.app.measurements import Measurement


BASE = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)


class NightCalibrationPureTests(unittest.TestCase):
    def test_freshness_uses_configured_max_age_instead_of_extra_45s_limit(self):
        service = NightCalibration()
        service.begin(BASE, 0)
        service.phase_wall = BASE - timedelta(seconds=100)
        stamp = BASE - timedelta(seconds=50)
        self.assertIsNone(service.accept(stamp, 220, BASE, 0, max_age_s=60))
        self.assertEqual(len(service.samples), 1)
        other = NightCalibration()
        other.begin(BASE, 0)
        other.phase_wall = BASE - timedelta(seconds=100)
        with self.assertRaisesRegex(ValueError, 'périmé'):
            other.accept(BASE - timedelta(seconds=65), 220, BASE, 0,
                         max_age_s=60)

    def test_start_allowed_at_any_hour(self):
        for hour in (0, 4, 5, 12, 16, 21, 23):
            with self.subTest(hour=hour):
                service = NightCalibration()
                service.begin(BASE.replace(hour=hour), 0)
                self.assertTrue(service.active)

    def test_crossing_former_night_boundary_does_not_abort(self):
        service = NightCalibration()
        start = BASE.replace(hour=4, minute=59)
        service.begin(start, 0)
        service.keepalive(10)
        self.assertIsNone(service.deadline_failure(start + timedelta(seconds=90), 10))

    def test_full_curve_off_on_off_and_distinct_samples(self):
        service = NightCalibration()
        service.begin(BASE, 0)
        for index, estimate in enumerate((100, 400, 900, 1800, 3000)):
            for phase, grid, expected in (
                ('OFF_BEFORE', 220, 'ON'), ('ON', 220 + estimate, 'OFF'),
                ('OFF_AFTER', 220, 'FINISH' if index == 4 else 'NEXT')):
                self.assertEqual(service.phase, phase)
                a = service.phase_wall + timedelta(seconds=15)
                b = service.phase_wall + timedelta(seconds=30)
                # Duplicated gPlugK last_reported is not a second sample.
                self.assertIsNone(service.accept(a, grid, a, 1))
                self.assertIsNone(service.accept(a, grid, a, 1))
                self.assertEqual(service.accept(b, grid, b, 2), expected)
                service.entered(expected, b + timedelta(seconds=1), 3)
        result = service.snapshot()
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(len(result['measurements']), len(LEVELS))
        self.assertTrue(result['proposal_usable'])
        self.assertEqual(result['curve_proposal'][0], [0, 4.0])
        self.assertEqual(result['curve_proposal'][-1], [3000.0, 20.0])
        self.assertFalse(result['applied'])
        self.assertFalse(result['validated'])

    def test_load_change_rejects_measurement(self):
        service = NightCalibration()
        service.begin(BASE, 0)
        a, b = BASE + timedelta(seconds=15), BASE + timedelta(seconds=30)
        service.accept(a, 220, a, 1)
        with self.assertRaisesRegex(ValueError, 'instable'):
            service.accept(b, 400, b, 2)

    def test_deadman_and_max_on_deadline(self):
        service = NightCalibration()
        service.begin(BASE, 0)
        self.assertIn('surveillance', service.deadline_failure(BASE + timedelta(seconds=21), 21))
        service.keepalive(10)
        service.entered('ON', BASE, 10)
        service.lease_until = 200
        self.assertIn('Délai', service.deadline_failure(BASE + timedelta(seconds=131), 131))

    def test_only_one_start_and_no_resume(self):
        service = NightCalibration()
        service.begin(BASE.replace(hour=12), 0)
        with self.assertRaisesRegex(ValueError, 'déjà'):
            service.begin(BASE, 0)
        service.abort('test', BASE)
        self.assertFalse(service.active)
        self.assertIsNone(service.accept(BASE, 0, BASE, 0))


class WireDouble:
    def __init__(self):
        self.commands = []
        self.fail_zero = False

    def write(self, payload):
        if self.fail_zero and tuple(payload) == (2, 0, 0):
            raise OSError('Défaut I2C simulé sur zéro')
        self.commands.append(tuple(payload))

    def close(self):
        pass


class PulseDouble:
    driver_kind = 'GPIO_REEL'
    offset = 17

    def open(self):
        pass

    def set_active(self, active):
        self.active = active

    def close(self):
        self.active = False


class NightCalibrationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.wire = WireDouble()
        path = Path(self.tempdir.name) / 'settings.json'
        self.diag = Diagnostic({
            'boiler_max_temp_c': 70,
            'boiler_temperature_entity': 'sensor.boiler_temperature',
            'pv_actual_power_entity': 'sensor.inverter_power',
        }, dac=GP8600(transport_factory=lambda *args: self.wire),
            user_settings_path=path)
        self.diag._stop_requested_output()  # Persisted ARRÊT before a run.
        now = datetime.now(timezone.utc)
        self.diag.output.observe_temperature(Measurement(40, now), 70, 60, now)
        self.diag._require_watchdog = lambda: None
        self.diag._watchdog_snapshot = lambda: {
            'completed_pulse_count': 1, 'task_timeout_s': 30,
            'task_age_s': {'main': 1, 'thermal': 1, 'guard': 1}}
        self.diag.latest = {'status': 'OK', 'updated_at': now.isoformat(), 'meter_w': 225,
                            'measurement_coverage': 'ONE_RECENT'}
        self.diag.sensor_diagnostics = {
            'pi': {'health': 'FRESH', 'kw': .225, 'reported_at': now.isoformat()},
            'po': {'health': 'STALE', 'kw': 0},
        }
        self.diag.pv_actual.latest['power'] = {
            'status': 'OK', 'value': 0., 'at': now.isoformat(),
            'valid_until': (now + timedelta(seconds=100)).isoformat()}

    def tearDown(self):
        self.diag.output.close()
        if self.diag.calibration:
            self.diag.calibration.close()
        self.tempdir.cleanup()

    def _start(self):
        self.diag.set_night_calibration({
            'action': 'start', 'confirmed': True,
            'grid_import_accepted': True, 'stable_load_confirmed': True})

    def _simulate_running_heartbeat(self):
        self.diag.heartbeat.start(PulseDouble(), ['main'], period=1, width=.1, timeout=30)
        self.diag.heartbeat.progress('main')
        self.diag.heartbeat.tick()
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'NORMAL')

    def test_start_at_zero_then_operator_stop_no_auto_restoration(self):
        self._simulate_running_heartbeat()
        self._start()
        self.assertTrue(self.diag.night_calibration.active)
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertTrue(self.diag.output.calibration_running)
        self.diag.set_output({'action': 'stop'})
        self.assertEqual(self.diag.night_calibration.state, 'ABORTED')
        self.assertFalse(self.diag.output.calibration_running)
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertIsNone(self.diag.heartbeat.pending_fault)
        self.assertFalse(self.diag.heartbeat.pending_stop)
        self.diag.heartbeat.tick()
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'NORMAL')
        self.assertTrue(self.diag.night_calibration_report_path.exists())
        # New instance has only the report; never an active calibration.
        newer = Diagnostic({'boiler_max_temp_c': 70,
                           'boiler_temperature_entity': 'sensor.boiler_temperature'},
                           dac=GP8600(transport_factory=lambda *args: self.wire),
                           user_settings_path=self.diag.user_settings_path)
        self.assertFalse(newer.night_calibration.active)
        self.assertEqual(newer.requested_mode, 'ARRET')
        self.assertEqual(newer.night_calibration_last_report['state'], 'ABORTED')
        if newer.calibration:
            newer.calibration.close()

    def test_other_commands_locked_while_running(self):
        self._start()
        with self.assertRaisesRegex(ValueError, 'Calibration nocturne'):
            self.diag.set_output({'action': 'manual', 'percent': 100})
        with self.assertRaisesRegex(ValueError, 'verrouillés'):
            self.diag.set_user_preferences({'auto_ramp_up_w': 500})
        self.diag.set_night_calibration({'action': 'stop'})

    def test_loss_of_meter_waits_at_zero_without_heartbeat_fault(self):
        self._simulate_running_heartbeat()
        self._start()
        self.diag.sensor_diagnostics['pi']['health'] = 'STALE'
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.night_calibration.state, 'RUNNING')
        self.assertIn('attente', self.diag.night_calibration.reason.lower())
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertFalse(self.diag.heartbeat.pending_stop)
        self.assertIsNone(self.diag.heartbeat.pending_fault)

    def test_stale_pi_at_start_waits_without_heating(self):
        now = datetime.now(timezone.utc)
        self.diag.sensor_diagnostics['pi']['reported_at'] = (
            now - timedelta(seconds=75)).isoformat()
        self._start()
        self.assertTrue(self.diag.night_calibration.active)
        self.assertIn('attente', self.diag.night_calibration.reason.lower())
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.diag._advance_night_calibration()
        self.assertTrue(self.diag.night_calibration.active)

    def test_waiting_for_pi_resumes_only_after_distinct_fresh_reports(self):
        self.diag.sensor_diagnostics['pi']['health'] = 'STALE'
        self._start()
        self.assertEqual(self.diag.night_calibration.phase, 'OFF_BEFORE')
        now = datetime.now(timezone.utc)
        self.diag.night_calibration.phase_wall = now - timedelta(seconds=55)
        self.diag.sensor_diagnostics['pi']['health'] = 'FRESH'
        self.diag.sensor_diagnostics['pi']['reported_at'] = (
            now - timedelta(seconds=24)).isoformat()
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.night_calibration.phase, 'OFF_BEFORE')
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.diag.sensor_diagnostics['pi']['reported_at'] = (
            now - timedelta(seconds=2)).isoformat()
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.night_calibration.phase, 'ON')
        self.assertEqual(self.diag.output.manual_percent, 10)
        self.diag.set_night_calibration({'action': 'stop'})

    def test_pi_report_freshness_uses_configured_60s_not_old_45s(self):
        now = datetime.now(timezone.utc)
        self.diag.sensor_diagnostics['pi']['reported_at'] = (
            now - timedelta(seconds=50)).isoformat()
        stamp, watt, _, _ = self.diag._night_calibration_observation(now)
        self.assertAlmostEqual((now - stamp).total_seconds(), 50, delta=1)
        self.assertEqual(watt, 225.)

    def test_operator_can_restart_calibration_after_ordinary_abort(self):
        self._simulate_running_heartbeat()
        self._start()
        self.diag.set_night_calibration({'action': 'stop'})
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'NORMAL')
        self._start()
        self.assertTrue(self.diag.night_calibration.active)
        self.diag.set_night_calibration({'action': 'stop'})

    def test_zero_command_failure_still_latches_real_watchdog_fault(self):
        self._simulate_running_heartbeat()
        self._start()
        now = datetime.now(timezone.utc)
        self.diag.output.command({'action': 'mode', 'mode': 'MANUEL_REEL',
                                  'target_c': 70, 'confirmed': True}, now)
        self.diag.output.command({'action': 'manual', 'percent': 10}, now)
        self.wire.fail_zero = True
        self.diag.set_night_calibration({'action': 'stop'})
        self.assertTrue(self.diag.dac_fault_latched)
        self.assertIsNotNone(self.diag.heartbeat.pending_fault)
        self.diag.heartbeat.tick()
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'DEFAUT')

    def test_session_timeout_aborts_and_never_restarts(self):
        self._start()
        self.diag.night_calibration.lease_until = monotonic() - 1
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.night_calibration.state, 'ABORTED')
        self.assertFalse(self.diag.resume_pending)
        self.assertEqual(self.diag.output.mode, 'AUTO')

    def test_first_power_step_then_meter_loss_forces_zero(self):
        self._simulate_running_heartbeat()
        self._start()
        session = self.diag.night_calibration
        now = datetime.now(timezone.utc)
        session.phase_wall = now - timedelta(seconds=45)
        # Two distinct recent reports with stable background load; only the
        # second is permitted to issue the first positive DAC command.
        original = self.diag._night_calibration_observation
        self.diag._night_calibration_observation = (
            lambda _: (now-timedelta(seconds=20), 220., 0., 40.))
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.diag._night_calibration_observation = (
            lambda _: (now-timedelta(seconds=2), 220., 0., 40.))
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.output.mode, 'MANUEL_REEL')
        self.assertEqual(self.diag.output.manual_percent, 10)
        self.assertGreater(self.diag.output.requested_ma, 0)
        self.assertEqual(self.diag.output.energy_estimate(60, explain=True)[1],
                         'DAC_NIGHT_CALIBRATION_EXPERIMENT')
        # A failed import channel interrupts immediately; zero is requested.
        self.diag._night_calibration_observation = original
        self.diag.sensor_diagnostics['pi']['health'] = 'STALE'
        self.diag._advance_night_calibration()
        self.assertEqual(self.diag.night_calibration.state, 'ABORTED')
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.assertFalse(self.diag.output.calibration_running)
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertEqual(self.wire.commands[-1], (2, 0, 0))
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'NORMAL')
        self.assertIsNone(self.diag.heartbeat.pending_fault)

    def test_no_night_calibration_energy_attribution(self):
        self._start()
        self.diag.output.power_curve = None
        self.assertIsNone(self.diag.output.energy_estimate(60))
        self.diag.set_night_calibration({'action': 'stop'})

    def test_success_stops_at_zero_but_does_not_apply_curve(self):
        self._simulate_running_heartbeat()
        self._start()
        now = datetime.now(timezone.utc)
        self.diag.output.command({'action': 'mode', 'mode': 'MANUEL_REEL',
                                  'target_c': 70, 'confirmed': True}, now)
        self.diag.output.command({'action': 'manual', 'percent': 0}, now)
        session = self.diag.night_calibration
        session.index = 4
        session._enter('OFF_AFTER', now-timedelta(seconds=40), monotonic()-40)
        session.before = 220.
        session.on = 3220.
        session.records = [
            {'estimated_boiler_w': watts, 'current_ma': ma}
            for watts, ma in ((100., 5.6), (400., 8.), (900., 12.), (1800., 16.))]
        stamp1 = now - timedelta(seconds=20)
        session.accept(stamp1, 220., now, monotonic())
        self.diag._night_calibration_observation = lambda _: (now, 220., 0., 40.)
        self.diag._advance_night_calibration()
        self.assertEqual(session.state, 'COMPLETED')
        self.assertEqual(self.diag.output.mode, 'AUTO')
        self.assertEqual(self.diag.requested_mode, 'ARRET')
        self.assertFalse(self.diag.output.calibration_running)
        self.assertTrue(self.diag.night_calibration_report_path.exists())
        self.assertFalse(self.diag.heartbeat.pending_stop)
        self.assertIsNone(self.diag.heartbeat.pending_fault)
        self.diag.heartbeat.tick()
        self.assertEqual(self.diag.heartbeat.snapshot()['state'], 'NORMAL')
        self.assertTrue(session.snapshot()['proposal_usable'])
        self.assertFalse(session.snapshot()['applied'])
        self.assertEqual(self.wire.commands[-1], (2, 0, 0))

    def test_start_requires_explicit_confirmations_and_arret(self):
        with self.assertRaises(ValueError):
            self.diag.set_night_calibration({'action': 'start', 'confirmed': True})
        self.diag.requested_mode = 'AUTO'
        with self.assertRaisesRegex(ValueError, 'ARRÊT'):
            self._start()
        self.assertEqual(self.diag.night_calibration.state, 'IDLE')

    def test_start_does_not_require_solarman_power(self):
        # The operator—not SolarMan—guarantees a solar-free test period.
        # Neither an absent source nor a nonzero value is used for this run.
        self.diag.pv_actual.latest['power'] = {'status': 'UNAVAILABLE'}
        self._start()
        self.assertTrue(self.diag.night_calibration.active)
        self.diag._advance_night_calibration()
        self.assertIsNone(self.diag.night_calibration.last_pv_w)
        self.diag.set_night_calibration({'action': 'stop'})

    def test_existing_solarman_value_is_ignored_during_calibration(self):
        self.diag.pv_actual.latest['power']['value'] = 100.
        self._start()
        self.assertTrue(self.diag.night_calibration.active)
        self.diag.set_night_calibration({'action': 'stop'})


if __name__ == '__main__':
    unittest.main()
