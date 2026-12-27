"""Proposed #137 simulated API, storage and control tests; no hardware."""
import json
import tempfile
import threading
import unittest
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from haos_diagnostic.app.absence_store import read_absence
from haos_diagnostic.app.diagnostic_server import handler_factory
from test_alpha74_controls import Controls


class AbsenceApiTests(unittest.TestCase):
    fixture = Controls.fixture

    def test_csrf_schedule_poll_restart_cancel_and_telemetry_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            settings=Path(folder)/'settings.json'
            client,diag=self.fixture(settings_path=settings)
            server=ThreadingHTTPServer(('127.0.0.1',0),handler_factory(diag))
            runner=threading.Thread(target=server.serve_forever,daemon=True);runner.start()
            self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
            base='http://127.0.0.1:%d' % server.server_port
            schedule={'enabled':True,'departure':'2026-12-01','arrival':'2026-12-31'}
            def post(token,values):
                data=json.dumps({'token':token,'command':{'absence':values}}).encode()
                req=Request(base+'/api/preferences',data=data,headers={'Content-Type':'application/json'})
                with urlopen(req,timeout=3) as response:return response.status
            with self.assertRaises(HTTPError) as error:
                post('bad-token',schedule)
            self.assertEqual(error.exception.code,403)
            self.assertEqual(post(diag.weather_toggle_token,schedule),200)
            with urlopen(base+'/api/status',timeout=3) as response:status=json.load(response)
            self.assertEqual(status['absence']['state'],'ACTIVE')
            self.assertEqual(status['absence']['departure'],schedule['departure'])
            with urlopen(base+'/api/telemetry',timeout=3) as response:telemetry=response.read().decode()
            self.assertNotIn(schedule['departure'],telemetry)
            self.assertNotIn(schedule['arrival'],telemetry)
            client.now+=timedelta(seconds=2);client.grid_at=client.now
            diag.refresh_control_temperature_once()
            diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
            out=diag.poll_once(client.now)
            self.assertNotEqual(out['control_state'],'COMFORT_BACKUP')
            persisted=read_absence(settings.with_name(settings.name+'.absence'))
            self.assertEqual(persisted.state(client.now),'ACTIVE')
            self.assertEqual(post(diag.weather_toggle_token,{'enabled':False,'departure':None,'arrival':None}),200)
            self.assertEqual(read_absence(settings.with_name(settings.name+'.absence')).state(client.now),'DISABLED')

    def test_invalid_and_failed_write_do_not_replace_active_schedule(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            client,diag=self.fixture(settings_path=Path(folder)/'settings.json')
            good={'enabled':True,'departure':'2026-12-01','arrival':'2026-12-31'}
            diag.set_user_preferences({'absence':good})
            before=diag._experimental_absence
            with self.assertRaises(ValueError):
                diag.set_user_preferences({'absence':{'enabled':True,'departure':'2026-12-02','arrival':'2026-12-02'}})
            with patch('haos_diagnostic.app.diagnostic_server.write_absence',side_effect=OSError('synthetic')):
                with self.assertRaises(OSError):
                    diag.set_user_preferences({'absence':{'enabled':False,'departure':None,'arrival':None}})
            self.assertEqual(diag._experimental_absence,before)

    def test_uncertain_directory_sync_inhibits_grid_and_matches_disk(self):
        # After replacement but before durable commit, a marker protects restart.
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            client,diag=self.fixture(settings_path=Path(folder)/'settings.json')
            active={'enabled':True,'departure':'2026-12-01','arrival':'2026-12-31'}
            diag.set_user_preferences({'absence':active})
            with patch('haos_diagnostic.app.absence_store.sync_directory',side_effect=[None, OSError('synthetic')]):
                with self.assertRaises(OSError):
                    diag.set_user_preferences({'absence':{'enabled':False,'departure':None,'arrival':None}})
            with self.assertRaises(OSError):
                read_absence(Path(folder)/'settings.json.absence')
            saved=read_absence(Path(folder)/'settings.json.absence', allow_pending=True)
            self.assertFalse(saved.enabled)
            self.assertEqual(diag._experimental_absence, saved)
            self.assertTrue(diag._absence_error)
            self.assertTrue(diag._absence_active(client.now))

    def test_boundary_recalculation_discards_obsolete_backup(self):
        class Crossing:
            enabled=True
            departure=arrival=None
            def __init__(self): self.calls=0
            def state(self,now):
                self.calls+=1
                return 'SCHEDULED' if self.calls==1 else 'ACTIVE'
        client,diag=self.fixture()
        diag._experimental_absence=Crossing()
        diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
        client.now+=timedelta(seconds=2);client.grid_at=client.now
        diag.refresh_control_temperature_once()
        result=diag.poll_once(client.now)
        self.assertEqual(result['requested_boiler_w'],0)
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_manual_already_active_at_departure_must_stop(self):
        # An explicit manual session must end at departure without replay.
        client,diag=self.fixture()
        diag.set_output({'action':'mode','mode':'MANUEL_REEL','target_c':60,'confirmed':True})
        diag.set_output({'action':'manual','percent':25})
        diag._experimental_absence=__import__('haos_diagnostic.app.absence_store',fromlist=['Absence']).Absence.from_settings(
            {'enabled':True,'departure':'2026-12-11','arrival':'2026-12-12'})
        client.now+=timedelta(days=1);client.grid_at=client.now
        diag.refresh_control_temperature_once()
        diag.poll_once(client.now)
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)


    def test_lock_boundary_rejects_obsolete_nonzero_auto(self):
        from haos_diagnostic.app.absence_store import Absence
        client,diag=self.fixture()
        diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
        diag._experimental_absence=Absence.from_settings(
            {'enabled':True,'departure':'2026-12-11','arrival':'2026-12-12'})
        client.now+=timedelta(days=1);client.grid_at=client.now
        diag.refresh_control_temperature_once()
        diag._apply_auto(3000,diag.output.revision,True,True,client.now,None,
                         absence_active=False,injected_clock=True)
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_active_refuses_manual_and_stop_stays_stop(self):
        from haos_diagnostic.app.absence_store import Absence
        client,diag=self.fixture()
        diag._experimental_absence=Absence.from_settings(
            {'enabled':True,'departure':'2026-12-01','arrival':'2026-12-31'})
        with self.assertRaises(ValueError):
            diag.set_output({'action':'mode','mode':'MANUEL_REEL','target_c':60,'confirmed':True})
        diag.set_output({'action':'stop'})
        diag.poll_once(client.now)
        self.assertEqual(diag.requested_mode,'ARRET')
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_guard_cuts_existing_auto_command_at_departure(self):
        from haos_diagnostic.app.absence_store import Absence
        client,diag=self.fixture()
        diag.set_output({'action':'mode','mode':'AUTO_REEL','confirmed':True})
        client.now+=timedelta(seconds=2);client.grid_at=client.now
        diag.refresh_control_temperature_once()
        diag.poll_once(client.now)
        self.assertGreater(diag.output.snapshot()['requested_ma'],0)
        diag._experimental_absence=Absence.from_settings(
            {'enabled':True,'departure':'2026-12-11','arrival':'2026-12-12'})
        client.now+=timedelta(days=1);client.grid_at=client.now
        diag.refresh_control_temperature_once()
        diag.guard_output_once()
        self.assertEqual(diag.output.snapshot()['requested_ma'],0)

    def test_absence_suspends_live_goal_without_changing_frozen_snapshot(self):
        from haos_diagnostic.app.diagnostic_server import comfort_bar_data
        client,diag=self.fixture()
        diag._experimental_absence=__import__('haos_diagnostic.app.absence_store',fromlist=['Absence']).Absence.from_settings(
            {'enabled':True,'departure':'2026-12-01','arrival':'2026-12-31'})
        out=comfort_bar_data(diag,client.now,47,diag.options)
        self.assertTrue(out['comfort_goal_suspended'])
        self.assertIsNone(out['remaining_kwh'])
        self.assertFalse(out['daily_goal_reached'])


if __name__=='__main__':
    unittest.main()
