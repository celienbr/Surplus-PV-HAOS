Warning: truncated output (original token count: 56219)
Total output lines: 3794

"""HAOS measurements, comfort planning and guarded GP8600 control."""
from __future__ import annotations

from collections import deque
from dataclasses import replace
from datetime import date, datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread, Event
from queue import Queue, Full, Empty
import json
import logging
import math
import os
import secrets
import sqlite3
import time

from .controller import Parameters, SurplusRegulator, Decision
from .command_origin import update as update_accounting_origin, tag as accounting_origin_tag
from .user_settings import (read_settings, write_b3_settings, read_ramp_settings, read_curve_method, write_curve_method,
                            read_fine_settings, remember_stop, stop_marker,
                            B3_FIELDS, RAMP_FIELDS, FINE_FIELDS)
from .auto_target import resolve_auto_target
from .comfort_planner import plan_comfort
from .absence_store import Absence, read_absence, write_absence
from .first_shower import FirstShowerStore, validate as validate_first_shower, evaluate as evaluate_first_shower
from .backup_cycle import BackupCycleGuard
from .backup_occurrence import OccurrenceStore
from .ha_client import HomeAssistantClient
from .washer import WasherView
from .gplugk import _read_kw_state, net_grid_power_w, assess_grid_reading
from .forecast_adapter import build_weather_preview, outdoor_forecast_c
from .open_meteo_weather import read_tomorrow_from_ha
from .profile_forecast import make_hourly_profile, read_current_temperature_c
from .predictive_target import predictive_target
from .history_store import HistoryStore, parse_time
from .energy_dashboard import EnergyDashboard, live_grid
from .comfort_energy import ZONE, daily_requested_estimate, daily_partial_requested_energy
from .display_estimates import indicative_display
from .interval_display_energy import daily_interval_estimate
from .boiler_energy import BoilerEnergy, Reading, dac_reading, meter_reading
from .pv_actual import PVAcquisition, read_observation
from .grid_indices import daily_counter_bars, enabled as grid_indices_enabled, observation as index_observation, SENSORS as GRID_INDICES
from .energy_balance import DailyEnergyBalance, synchronized_sample
from .daily_comfort_goal import DailyComfortGoal, DailyEnergySnapshots
from .gp8600 import make_dac, number
from .output_control import OutputControl
from .dac_calibration import CalibrationStore
from .measurements import Measurement
from .boiler_temperature import valid_boiler_temperature
from .heartbeat import HeartbeatService
from .alarms import Alarms
from .power_curve import PowerCurve
from .gpio_v2 import GPIOOutput
from .async_ha import AsyncControlInputs

LOG = logging.getLogger("surplus_pv_diagnostic")
MOBILE_INPUTS = Path(__file__).resolve().parent.parent / "web" / "inputs.html"
PROFILE_VIEW = Path(__file__).resolve().parent.parent / "web" / "profile.html"
BOILER_VIEW = Path(__file__).resolve().parent.parent / "web" / "boiler.html"
THEME_CSS = Path(__file__).resolve().parent.parent / "web" / "theme.css"
THEME_JS = Path(__file__).resolve().parent.parent / "web" / "theme.js"
HISTORY_JS = Path(__file__).resolve().parent.parent / "web" / "history.js"
RECOVERY_INTERVAL_S = 5
DAC_RECOVERY_SAMPLES = 3
DAC_RECOVERY_MAX_DELAY_S = 60


def parse_options(source: dict) -> dict:
    # Only the two entities verified with the user are accepted.
    if source.get("pi_entity", "sensor.gplugk_z_pi") != "sensor.gplugk_z_pi":
        raise ValueError("Import entity must be sensor.gplugk_z_pi")
    if source.get("po_entity", "sensor.gplugk_z_po") != "sensor.gplugk_z_po":
        raise ValueError("Export entity must be sensor.gplugk_z_po")
    options = {
        "pi_entity": "sensor.gplugk_z_pi",
        "po_entity": "sensor.gplugk_z_po",
        "sample_seconds": int(source.get("sample_seconds", 10)),
        "max_age_seconds": int(source.get("max_age_seconds", 60)),
        "boiler_temperature_max_age_seconds": int(source.get("boiler_temperature_max_age_seconds", 60)),
        "boiler_temperature_refresh_enabled": source.get("boiler_temperature_refresh_enabled", False),
        "boiler_temperature_refresh_seconds": int(source.get("boiler_temperature_refresh_seconds", 15)),
        "boiler_max_temp_c": float(source.get("boiler_max_temp_c") if source.get("boiler_max_temp_c") is not None else source.get("demo_max_c", 70)),
        "target_export_w": float(source.get("target_export_w", 100)),
        "max_power_w": float(source.get("max_power_w", 6000)),
        "weather_enabled": source.get("weather_enabled", False),
        "predictive_target_enabled": source.get("predictive_target_enabled", False),
        "auto_target_c": source.get("auto_target_c"),
        "manual_target_c": source.get("manual_target_c"),
        "manual_percent": source.get("manual_percent", 0),
        "comfort_time": source.get("comfort_time", "06:00"),
        "grid_backup_enabled": source.get("grid_backup_enabled", False),
        "use_addon_settings": source.get("use_addon_settings", False),
        "legacy_settings_active": source.get("legacy_settings_active", False),
        "boiler_temperature_entity": source.get("boiler_temperature_entity", ""),
        "comfort_margin_minutes": float(source.get("comfort_margin_minutes", 20)),
        "comfort_grace_minutes": float(source.get("comfort_grace_minutes", 60)),
        "forecast_today_entity": source.get("forecast_today_entity", "sensor.energy_production_today_remaining"),
        "forecast_tomorrow_entity": source.get("forecast_tomorrow_entity", "sensor.energy_production_tomorrow"),
        "forecast_solar_entry_id": source.get("forecast_solar_entry_id", ""),
        "weather_min_c": float(source.get("weather_min_c", 50)),
        "weather_buffer_c": float(source.get("weather_buffer_c", 5)),
        "weather_volume_l": float(source.get("weather_volume_l", 300)),
        "weather_heat_demand_kwh": float(source.get("weather_heat_demand_kwh", 5)),
        "weather_reserve_w": float(source.get("weather_reserve_w", 0)),
        "pac_enabled": source.get("pac_enabled", False),
        "pac_temperature_source": source.get("pac_temperature_source", "open_meteo"),
        "pac_weather_entity": source.get("pac_weather_entity", "weather.maison"),
        "pac_timezone": source.get("pac_timezone", "Europe/Zurich"),
        "pac_forecast_temp_entity": source.get(
            "pac_forecast_temp_entity", "sensor.surplus_pv_temperature_demain"),
        "pac_reference_electric_kwh": float(source.get("pac_reference_electric_kwh", 8)),
        "pac_reference_temp_c": float(source.get("pac_reference_temp_c", 7)),
        "pac_balance_temp_c": float(source.get("pac_balance_temp_c", 16)),
        "pac_reference_cop": float(source.get("pac_reference_cop", 3.5)),
        "pac_cop_change_per_c": float(source.get("pac_cop_change_per_c", 0.1)),
    }
    # The Supervisor may have stripped the old option during an upgrade. A
    # numeric fallback is used only for display/calculation until the original
    # or a new ceiling is known; real output remains inhibited in that case.
    options['boiler_ceiling_configured'] = (source.get('boiler_max_temp_c') is not None
                                             or source.get('demo_max_c') is not None)
    # Automatic compatibility for this installation's obsolete HA options:
    # previous packages saved weather.home; the user confirmed weather.maison.
    options["weather_entity_migrated"] = options["pac_weather_entity"] == "weather.home"
    if options["weather_entity_migrated"]:
        options["pac_weather_entity"] = "weather.maison"
    entry = options["forecast_solar_entry_id"]
    if not isinstance(entry, str) or (entry and (
            not 8 <= len(entry) <= 64 or
            not all(ch.isalnum() or ch in "_-" for ch in entry))):
        raise ValueError("Invalid Forecast.Solar configuration-entry ID")
    if not 5 <= options["sample_seconds"] <= 60:
        raise ValueError("Invalid sample period")
    if not 10 <= options["max_age_seconds"] <= 300:
        raise ValueError("Invalid max age")
    if not 10 <= options["boiler_temperature_max_age_seconds"] <= 300:
        raise ValueError("Invalid boiler temperature max age")
    if not isinstance(options["boiler_temperature_refresh_enabled"], bool):
        raise ValueError("Boiler active refresh must be a boolean")
    if not 10 <= options["boiler_temperature_refresh_seconds"] <= 120:
        raise ValueError("Invalid boiler active refresh period")
    if not 40 <= options["boiler_max_temp_c"] <= 80:
        raise ValueError("Invalid boiler maximum")
    if not 0 <= options["target_export_w"] <= 2000:
        raise ValueError("Invalid target export")
    if not 100 <= options["max_power_w"] <= 6000:
        raise ValueError("Invalid boiler power")
    # AUTO steps are watts per NEW gPlugK report, not watts per polling tick.
    # Reject coercion (including bools and floats) of persisted UI settings.
    for name, default, minimum, maximum in (
            ("auto_ramp_up_w", 1000, 100, 3000),
            ("auto_ramp_down_w", 3000, 100, 6000),
            ("auto_fine_deadband_w", 40, 20, 150),
            ("auto_fine_gain_pct", 50, 20, 100),
            ("auto_fine_step_w", 100, 20, 300)):
        value = source.get(name, default)
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError("Invalid AUTO ramp setting: " + name)
        options[name] = value
    # Params validates values including NaN/Infinity.
    Parameters(
        max_power_w=options["max_power_w"],
        target_export_w=options["target_export_w"],
        temp_limit_c=options["boiler_max_temp_c"],
    )
    if not isinstance(options["pac_enabled"], bool):
        raise ValueError("pac_enabled must be a boolean")
    if not isinstance(options["weather_enabled"], bool):
        raise ValueError("weather_enabled must be a boolean")
    if not isinstance(options["predictive_target_enabled"], bool):
        raise ValueError("predictive_target_enabled must be a boolean")
    if not isinstance(options["grid_backup_enabled"], bool):
        raise ValueError("grid_backup_enabled must be a boolean")
    if type(options['use_addon_settings']) is not bool or type(options['legacy_settings_active']) is not bool:
        raise ValueError('Invalid settings migration choice')
    entity = options["boiler_temperature_entity"]
    if not isinstance(entity, str) or (entity and (not entity.startswith("sensor.")
            or not all(c.isalnum() or c in "._" for c in entity))):
        raise ValueError("Invalid boiler temperature sensor ID")
    comfort = options["comfort_time"]
    if not isinstance(comfort, str) or len(comfort) != 5 or comfort[2] != ":" or not (
            comfort[:2].isdigit() and comfort[3:].isdigit() and
            0 <= int(comfort[:2]) < 24 and 0 <= int(comfort[3:]) < 60):
        raise ValueError("Comfort hour must be HH:MM (Europe/Zurich)")
    for k in ("forecast_today_entity", "forecast_tomorrow_entity",
              "pac_forecast_temp_entity"):
        entity = options[k]
        if not isinstance(entity, str) or not entity.startswith("sensor.") or not all(
                char.isalnum() or char in "._" for char in entity):
            raise ValueError("Invalid weather sensor ID: " + k)
    if options["pac_temperature_source"] not in ("open_meteo", "sensor"):
        raise ValueError("PAC temperature source must be open_meteo or sensor")
    if not isinstance(options["pac_weather_entity"], str) or not (
            options["pac_weather_entity"].startswith("weather.") and
            all(ch.isalnum() or ch in "._" for ch in options["pac_weather_entity"])):
        raise ValueError("PAC weather entity must be weather.*")
    if not isinstance(options["pac_timezone"], str) or len(options["pac_timezone"]) > 80:
        raise ValueError("Invalid PAC timezone name")
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(options["pac_timezone"])
    except (ZoneInfoNotFoundError, ValueError, KeyError) as error:
        raise ValueError("PAC timezone not supported") from error
    if not 30 <= options["weather_min_c"] <= options["boiler_max_temp_c"]:
        raise ValueError("Minimum must not exceed maximum")
    for key in ('auto_target_c', 'manual_target_c'):
        if options[key] is not None:
            options[key] = number(options[key], 30, 80)
            # A Supervisor ceiling lowered after saving always wins.
            options[key] = min(options[key], options['boiler_max_temp_c'])
    options['manual_percent'] = number(options['manual_percent'], 0, 100)
    if options['auto_target_c'] is not None:
        # A new Supervisor minimum can supersede an older stored preference.
        options['auto_target_c'] = max(options['auto_target_c'], options['weather_min_c'])
    limits = {
        "comfort_margin_minutes": (0, 120),
        "comfort_grace_minutes": (0, 120),
        "weather_buffer_c": (0, 20),
        "weather_volume_l": (1, 2000),
        "weather_heat_demand_kwh": (0, 30),
        "weather_reserve_w": (0, 3000),
        "pac_reference_electric_kwh": (0, 70),
        "pac_reference_temp_c": (-15, 15),
        "pac_balance_temp_c": (0, 25),
        "pac_reference_cop": (1.1, 8),
        "pac_cop_change_per_c": (0, 0.3),
    }
    from math import isfinite
    for key, (min_value, max_value) in limits.items():
        value = options[key]
        if not isfinite(value) or not min_value <= value <= max_value:
            raise ValueError("Invalid weather parameter " + key)
    if options["pac_reference_temp_c"] >= options["pac_balance_temp_c"]:
        raise ValueError("PAC reference temperature must be below heating balance")
    if options["weather_reserve_w"] + options["target_export_w"] > 6000:
        raise ValueError("Total export reserve too large")
    for key in ('pv_actual_power_entity', 'pv_actual_energy_today_entity', 'pv_actual_energy_total_entity', 'boiler_actual_power_entity'):
        entity = source.get(key, '')
        if not isinstance(entity, str) or (entity and (
                not entity.startswith('sensor.') or len(entity) > 255 or
                not all(c.isalnum() or c in '._' for c in entity))):
            raise ValueError('Invalid PV sensor ID: ' + key)
        options[key] = entity
    options['gplugk_energy_index_unit'] = source.get('gplugk_energy_index_unit', 'auto')
    if options['gplugk_energy_index_unit'] not in ('auto', 'Wh', 'kWh'):
        raise ValueError('Invalid gPlugK index unit')
    options['pv_actual_max_age_seconds']=int(source.get('pv_actual_max_age_seconds',120))
    options['pv_actual_sample_seconds']=int(source.get('pv_actual_sample_seconds',60))
    options['pv_self_consumption_topology_verified']=source.get('pv_self_consumption_topology_verified',False)
    if not 10<=options['pv_actual_max_age_seconds']<=900:
        raise ValueError('Invalid PV freshness period')
    if not 10<=options['pv_actual_sample_seconds']<=120:
        raise ValueError('Invalid PV sample period')
    if not isinstance(options['pv_self_consumption_topology_verified'],bool):
        raise ValueError('PV topology confirmation must be boolean')
    options['dac_i2c_address'] = source.get('dac_i2c_address', 88)
    if type(options['dac_i2c_address']) is not int or not 88 <= options['dac_i2c_address'] <= 95:
        raise ValueError('GP8600 I2C address must be 88..95')
    options['power_curve_points'] = source.get('power_curve_points', '')
    options['power_curve_confirmed'] = source.get('power_curve_confirmed', False)
    if not isinstance(options['power_curve_points'], str) or type(options['power_curve_confirmed']) is not bool:
        raise ValueError('Invalid power curve settings')
    options['heartbeat_task_timeout_s'] = int(source.get('heartbeat_task_timeout_s', 30))
    options['heartbeat_autostart'] = source.get('heartbeat_autostart', False)
    options['heartbeat_period_s'] = source.get('heartbeat_period_s', 0)
    options['heartbeat_width_s'] = source.get('heartbeat_width_s', 0)
    if type(options['heartbeat_autostart']) is not bool:
        raise ValueError('Invalid watchdog autostart option')
    for name in ('heartbeat_period_s', 'heartbeat_width_s'):
        number(options[name], 0, 3600)
    if not 1 <= options['heartbeat_task_timeout_s'] <= 300:
        raise ValueError('Invalid watchdog timing')
    return options


def describe_sensor(state: dict, entity_id: str, now: datetime, max_age_s: float) -> dict:
    """Describe a single HA sensor without confusing unchanged with fresh.

    Diagnostic values are informational ONLY. The regulator still requires
    both readings to be fresh; a stale zero cannot authorize heating.
    """
    result = {
        "entity_id": entity_id, "kw": None, "age_s": None,
        "reported_at": None, "last_updated": state.get("last_updated"),
        "timestamp_source": None, "health": "INVALID",
    }
    reported = state.get("last_reported")
    result["timestamp_source"] = "last_reported" if reported else "last_updated"
    try:
        measurement = _read_kw_state(state, entity_id)
        age = (now - measurement.measured_at).total_seconds()
        result.update({
            "kw": measurement.value,
            "age_s": round(age, 1),
            "reported_at": measurement.measured_at.isoformat(),
            "health": "FRESH" if measurement.valid(now, max_age_s) else "STALE",
        })
    except (ValueError, TypeError, AttributeError) as exc:
        result["health"] = "INVALID"
        result["reason"] = str(exc)[:160]
    return result


class Diagnostic:
    def __init__(self, options: dict, client=None, history_store=None,
                 user_settings_path=None, dac=None, calibration_store=None, calibration_path=':memory:',
                 backup_store=None):
        self.user_settings_path = (Path(user_settings_path) if
                                   user_settings_path is not None else None)
        self.ramp_settings_path = (self.user_settings_path.with_name(
            self.user_settings_path.name + '.auto_ramps') if
            self.user_settings_path is not None else None)
        self.fine_settings_path = (self.user_settings_path.with_name(
            self.user_settings_path.name + '.auto_fine') if
            self.user_settings_path is not None else None)
        self.curve_settings_path = (self.user_settings_path.with_name(
            self.user_settings_path.name + '.curve_method') if self.user_settings_path is not None else None)
        self.curve_smooth_next = False
        self.curve_smooth_active = False
        if self.curve_settings_path is not None:
            try:
                self.curve_smooth_active,self.curve_smooth_next = read_curve_method(self.curve_settings_path)
            except (OSError, ValueError, TypeError):
                self.curve_smooth_active = None
                self.curve_smooth_next = None
        self.migrated_forecast_solar_entry_id = ""
        self.settings_error = None
        self._absence_path = (self.user_settings_path.with_name(self.user_settings_path.name + '.absence')
                              if self.user_settings_path is not None else None)
        self._experimental_absence = Absence.from_settings({})
        self._absence_error = False
        self._absence_last_applied_active = None
        try:
            self._experimental_absence = read_absence(self._absence_path)
        except (OSError, ValueError, TypeError):
            self._absence_error = True
            LOG.error('Préférences Vacances illisibles ; appoint suspendu')
        self.stop_persistence_pending = False
        # A remembered slider setting is a preference, never a new command.
        self._manual_pending_percent = 0.0
        self.trace_enabled = (options.get('telemetry_preview') is True or
                              (options.get('telemetry_export') is True and
                               options.get('telemetry_private_actions_off_verified') is True))
        self._accounting_origin = None
        self._accounting_origin_epoch = 0
        self.trace_buffer = deque(maxlen=48)
        self.trace_sequence = 0
        self.trace_session = secrets.randbits(48)
        self.trace_state = None
        self.trace_balance = (None, None)
        self.trace_pv = {}
        self.trace_indices = {}
        configured_options = dict(options)
        configured_options.pop("requested_mode", None)
        settings_existed = (self.user_settings_path is not None and
                            self.user_settings_path.exists())
        if self.user_settings_path is not None:
            try:
                options, self.migrated_forecast_solar_entry_id = read_settings(
                    self.user_settings_path, configured_options)
                if self.ramp_settings_path is not None:
                    options = {**options, **read_ramp_settings(self.ramp_settings_path)}
                if self.fine_settings_path is not None:
                    options = {**options, **read_fine_settings(self.fine_settings_path)}
                parse_options(options)
                self.stop_persistence_pending = stop_marker(self.user_settings_path).exists()
            except (OSError, ValueError, TypeError) as exc:
                self.settings_error = str(exc)[:160]
                options = configured_options
                LOG.error('Préférences invalides ou indisponibles ; démarrage en arrêt : %s', exc)
        stored_mode = options.get('requested_mode') if settings_existed else None
        # B3 already persists operator mode selections. Only explicit stops
        # write ARRET. Faults and thermal inhibition leave that intent intact.
        if self.settings_error:
            self.requested_mode = None
        elif (self.stop_persistence_pending or stored_mode == 'ARRET'
              or (settings_existed and stored_mode is None)):
            self.requested_mode = 'ARRET'
        else:
            self.requested_mode = 'AUTO'
        # Only adopt a pending change across a confirmed saved stop. A crash
        # or automatic restart while AUTO/MANUEL retains the prior method.
        if (self.curve_settings_path is not None and self.requested_mode == 'ARRET'
            and stored_mode == 'ARRET' and not self.stop_persistence_pending and not self.settings_error
            and options.get('dac_fault_latched',False) is False
            and self.curve_smooth_active is not None and self.curve_smooth_next is not None
            and self.curve_smooth_active != self.curve_smooth_next):
            try:
                write_curve_method(self.curve_settings_path,self.curve_smooth_next,self.curve_smooth_next)
                self.curve_smooth_active = self.curve_smooth_next
            except (OSError, ValueError, TypeError):
                pass  # retain the previously known method and pending choice
        if self.requested_mode == 'AUTO':
            options = {**options, 'predictive_target_enabled': True}
        self.dac_fault_latched = options.get('dac_fault_latched', False) if not self.settings_error else False
        self.options = parse_options(options)
        self.first_shower_store = (FirstShowerStore(self.user_settings_path.with_name(
            self.user_settings_path.name + '.first-shower.sqlite'))
            if self.user_settings_path is not None else None)
        self.first_shower_options = {'enabled':False, 'time':'16:00', 'target_c':30, 'grid_enabled':False}
        self.first_shower_state = {'status':'DISABLED', 'backup_power_w':0.0}
        self._first_shower_state_fault = False
        self._first_shower_backup_active = False
        if self.first_shower_store is not None and self.first_shower_store.path.exists():
            try:
                if not self.first_shower_store.initialize():
                    raise ValueError('État Première douche indisponible')
                saved_first = self.first_shower_store.read_config()
                if saved_first is not None:
                    validate_first_shower(saved_first, self.options)
                    self.first_shower_options = saved_first
            except (OSError, sqlite3.Error, ValueError, TypeError):
                self.first_shower_state = {'status':'STATE_UNAVAILABLE', 'backup_power_w':0.0}
                self._first_shower_state_fault = True
        self.washer_view = WasherView(client, configured_options.get("washer_entity_prefix", ""))
        self.restore_status = ('Aucun état mémorisé valide ; démarrage en ARRÊT' if self.requested_mode is None else
                               'Mode restauré : ARRÊT' if self.requested_mode == 'ARRET' else
                               'Mode mémorisé : ' + self.requested_mode + ' — reprise en attente')
        if self.settings_error:
            self.restore_status += ' : ' + self.settings_error
        self.client = client
        self.output = OutputControl(dac or make_dac(self.options), 'boiler',
                                    auto_timeout=self.options['max_age_seconds'], max_power=self.options['max_power_w'])
        if self.options['power_curve_confirmed'] and self.curve_smooth_active is not None:
            try:
                points = json.loads(self.options['power_curve_points'])
                curve = PowerCurve(points, source='measurement', validated=True,
                                   smooth=self.curve_smooth_active is True)
                if curve.points[0][0] != 0 or curve.points[-1][0] < self.options['max_power_w']:
                    raise ValueError('La courbe doit couvrir 0 et la puissance maximale configurée')
                self.output.power_curve = curve
            except (TypeError, ValueError) as exc:
                raise ValueError('Courbe puissance/courant invalide : ' + str(exc)) from exc
        self.heartbeat = HeartbeatService()
        self.shutdown_event = Event()
        self.fault_lock = Lock()
        self.dac_events = deque(maxlen=256)
        self.auto_calculation_fault = False
        self.dac_fault_saved = self.dac_fault_latched
        self.dac_recovery_samples = 0
        self.dac_recovery_delay = RECOVERY_INTERVAL_S
        self.dac_next_attempt = 0.0
        self.alarms = Alarms()
        if self.dac_fault_latched:
            self.alarms.observe('A002', 'DEFAUT')
        self.startup_lock = Lock()
        self.dac_startup_self_test = {'result': 'NOT_RUN', 'at': None}
        self.resume_pending = False
        self.startup_reason = None
        self.startup_zeroed = False
        self.startup_next_attempt = 0.0
        self.stop_next_attempt = 0.0
        self.startup_temperature_after = datetime.now(timezone.utc)
        self._session_started_at = self.startup_temperature_after
        self._session_temperature_verified = False
        self._idle_heartbeat_attempted = False
        self.auto_meter_after = None
        self._backup_next_step = None
        self._backup_cycle_deadline = None
        self._backup_completed_deadline = None
        self._backup_pause = None
        self._backup_expired = None
        self._last_comfort_measure = None
        self._thermal_reference_receipt = None
        self._backup_reference_options = None
        # A failed or missing store keeps bounded backup unavailable.
        self._backup_rescue_enabled = backup_store is not None
        self._backup_rescue_confirmed = backup_store is not None
        self._backup_rescue_store = backup_store
        self._backup_rescue = None
        self._rescue_diagnostic = 'NOT_OBSERVED'
        # Process-local latch: a restored SQLite file cannot erase an admission.
        # This does not establish the separate restart quarantine.
        self._backup_occurrence_lock = Lock()
        self._backup_occurrences_attempted = set()
        self._backup_cycle_guard = BackupCycleGuard(datetime.now(timezone.utc), time.monotonic(), self.options)
        self.watchdog_profile = None
        self.watchdog_opening = False
        self.calibration = calibration_store
        if self.calibration is None:
            try:
                self.calibration = CalibrationStore(calibration_path)
            except (OSError, sqlite3.Error) as exc:
                LOG.error('Historique des relevés DAC indisponible : %s', exc)
        self._control_generation = self.output.revision
        self._next_boiler_refresh_monotonic = 0.0
        self._boiler_refresh_result = "NOT_ATTEMPTED"
        self._boiler_refresh_error = None
        self._boiler_refresh_at = None
        self.boiler_temperature_diagnostic = {
            "entity": self.options['boiler_temperature_entity'],
            "status": "STARTING", "reason": "Initial acquisition pending",
            "value_c": None, "report_at": None, "age_s": None,
            "refresh_result": self._boiler_refresh_result,
            "refresh_at": None,
        }
        self._last_thermal_log_status = None
        self.refresh_control_temperature_once()
        self._last_meter_report = None
        self._last_meter_reports = None
        self._last_poll_at = None
        self.control_timing = None
        self.control_sample_count = 0
        self.control_last_sample_ns = None
        self.comfort = {"status": "WAITING", "reason": "En attente de mesures valides.",
                        "backup_power_w": 0}
        self.comfort_estimate = None
        self.water_temperature_c = None
        self.temperature_source = ("HOME_ASSISTANT" if self.options["boiler_temperature_entity"]
                                   else "UNCONFIGURED")
        self.client = client
        self.history_store = history_store
        if self.dac_fault_latched:
            self._dac_event('WARNING', 'DAC_FAULT_RESTORED', 'Défaut DAC retrouvé dans les préférences')
        self.record_queue = None
        self.record_worker = None
        self.record_stop = Event()
        self.record_dropped = 0
        self.energy_dashboard = EnergyDashboard(history_store) if history_store else None
        self.pv_actual = PVAcquisition(self.options, self.client, history_store,
                                       telemetry_enabled=self.trace_enabled)
        self.balance_grid_epoch = 0
        self.balance_grid_direction = 0
        self.energy_balance = None
        self.daily_comfort_goal = None
        self.energy_snapshots = None
        self.boiler_energy = None
        if history_store is not None:
            try:
                self.energy_snapshots = DailyEnergySnapshots(history_store)
            except (sqlite3.Error, OSError):
                LOG.exception('Archives des bargraphes indisponibles')
            try:
                self.boiler_energy = BoilerEnergy(history_store)
            except (sqlite3.Error, OSError):
                LOG.exception('Historique indépendant du boiler indisponible')
        if history_store is not None and self.options['pv_actual_power_entity']:
            try:
                self.energy_balance = DailyEnergyBalance(history_store)
                self.daily_comfort_goal = DailyComfortGoal(history_store)
            except (sqlite3.Error, OSError):
                LOG.exception('Historique du bilan photovoltaïque indisponible')
        self._last_logged_status = None
        self._last_comfort_label = None
        self._last_heartbeat = None
        self._last_alarm_states = {}
        self._last_forecast_archived_at = None
        self.regulator = SurplusRegulator(Parameters(
            max_power_w=self.options["max_power_w"],
            target_export_w=self.options["target_export_w"],
            # AUTO surplus: asymmetric limits per new usable gPlugK report.
            # The separate 300 W comfort-backup ramp remains unchanged.
            gain=1.0,
            max_step_w=self.options["max_power_w"],
            max_rise_step_w=self.options["auto_ramp_up_w"],
            max_fall_step_w=self.options["auto_ramp_down_w"],
            grid_deadband_w=self.options["auto_fine_deadband_w"],
            fine_threshold_w=300.0,
            fine_gain=self.options["auto_fine_gain_pct"] / 100.0,
            fine_step_w=self.options["auto_fine_step_w"],
            temp_limit_c=self.options["boiler_max_temp_c"],
        ))
        self.lock = Lock()
        self.preferences_lock = Lock()
        self.history = deque(maxlen=180)
        self.weather_toggle_token = secrets.token_urlsafe(32)
        self.profile_wake = Event()
        self.weather_enabled = self.options["weather_enabled"]
        self.weather = build_weather_preview(
            self.options, datetime.now(timezone.utc), None, self.weather_enabled)
        self.next_weather_refresh = None
        self.next_profile_refresh = None
        self.profile = {
            "status": "WAITING", "points": [],
            "solar_status": "WAITING", "meteo_status": "WAITING",
            "pac_status": "WAITING"
        }
        self.predictive = {"status": "WAITING", "target_c": None, "fallback": True,
                           "reason": "En attente de prévisions et de température valides."}
        self.auto_applied = None
        self.sensor_diagnostics = {"pi": None, "po": None}
        self.latest = {
            "status": "STARTING",
            "error": None,
            "data_quality": None,
            "communication_healthy": False,
            "measurement_coverage": "NONE",
            "updated_at": None,
            "meter_w": None,
            "requested_boiler_w": 0,
            "meter_age_s": None,
            "control_state": "NOT_STARTED",
        }

    def poll_once(self, now: datetime | None = None) -> dict:
        injected_clock = now is not None
        now = now or datetime.now(timezone.utc)
        with self.startup_lock:
            self._absence_cancel_manual_locked(now)
        generation = self.output.snapshot()['revision']
        meter_observation = None
        new_sample = False
        meter_new_sample = False
        meter_reports = ()
        before_command = self.regulator.command_w
        decision = None
        backup_owner = 'NONE'
        timing = None
        grid_generation = None
        temperature_invalid = False
        failure_stage = 'meter'
        calculation_failed = False
        trace_sensors = {}
        feedback = None
        capped_import = False
        with self.lock:
            absence_active = self._absence_active(now)
            self._rescue_diagnostic = 'NOT_OBSERVED'
            self.auto_applied = None
            if generation != self._control_generation:
                self.regulator.invalid_data('Output mode changed; discard old automatic command')
                self._backup_next_step = None
                if not (self.output.snapshot()['auto_suspended'] and self.output.mode == 'AUTO_REEL'):
                    self._backup_cycle_deadline = None
                if not self.output.snapshot()['auto_suspended']:
                    self._last_meter_report = None
                    self._last_meter_reports = None
                self._control_generation = generation
            # Forecast HTTP work belongs to the profile worker. No forecast
            # dependency may postpone the fast measurement / thermal gate.
            try:
                if absence_active:
                    if self._absence_last_applied_active is not True:
                        self.regulator.invalid_data('Vacances : nouvelle mesure réseau requise')
                        self._last_meter_reports = None
                    if self._backup_cycle_deadline is not None or self._first_shower_backup_active:
                        self.regulator.invalid_data('Absence: appoint terminé')
                    self._backup_cycle_deadline = None
                    self._backup_pause = None
                    self._backup_next_step = None
                    self._first_shower_backup_active = False
                    # Reuse the existing permit invalidation/zero path.
                    self.output._invalidate_backup()
                auto_calculated = False
                measurement_status = "OK"
                measurement_reason = "Current HA reports"
                communication_healthy = True
                measurement_coverage = "TWO_RECENT"
                try:
                    if self.client is None:
                        raise RuntimeError("Home Assistant API unavailable: no Supervisor token")
                    if hasattr(self.client, "read_gplugk_states"):
                        raw_pi, raw_po = self.client.read_gplugk_states(
                            self.options["pi_entity"], self.options["po_entity"])
                        if isinstance(self.client, AsyncControlInputs):
                            grid_generation = self.client.last_grid_read_generation
                        if not injected_clock:
                            now = datetime.now(timezone.utc)
                        self.sensor_diagnostics = {
                            "pi": describe_sensor(raw_pi, self.options["pi_entity"],
                                                  now, self.options["max_age_seconds"]),
                            "po": describe_sensor(raw_po, self.options["po_entity"],
                                                  now, self.options["max_age_seconds"]),
                        }
                        trace_sensors = self.sensor_diagnostics
                        fresh_sensors = [s for s in self.sensor_diagnostics.values() if s['health'] == 'FRESH']
                        if fresh_sensors:
                            meter_observation = {
                                'meter_w': None, 'communication_healthy': True,
                                'coverage': 'TWO_RECENT' if len(fresh_sensors) == 2 else 'ONE_RECENT',
                                'reason': 'Communication gPlugK récente ; bilan à vérifier',
                                'freshness_report': min(datetime.fromisoformat(s['reported_at']) for s in fresh_sensors),
                            }
                        assessment = assess_grid_reading(
                            raw_pi, raw_po, now, self.options["max_age_seconds"])
                        meter_w = assessment["grid_w"]
                        measurement_status = assessment["status"]
                        measurement_reason = assessment["reason"]
                        communication_healthy = assessment["communication_healthy"]
                        measurement_coverage = assessment["coverage"]
                        ages = [sensor["age_s"] for sensor in self.sensor_diagnostics.values()
                                if sensor and sensor["health"] == "FRESH"]
                        age = max(ages) if ages else None
                        reports = [datetime.fromisoformat(s["reported_at"])
                                   for s in self.sensor_diagnostics.values()
                                   if s and s["health"] == "FRESH"]
                        meter_report = max(reports) if reports else None
                        freshness_report = min(reports) if reports else None
                        meter_reports = tuple(_read_kw_state(raw, entity).measured_at for raw, entity in (
                            (raw_pi, self.options['pi_entity']), (raw_po, self.options['po_entity'])))
                        meter_fresh = tuple(self.sensor_diagnostics[name]['health'] == 'FRESH'
                                            for name in ('pi', 'po'))
                    else:
                        # Backward-compatible pure unit-test client.
                        self.sensor_diagnostics = {"pi": None, "po": None}
                        measured = self.client.read_gplugk_grid_w(
                            self.options["pi_entity"], self.options["po_entity"])
                        if isinstance(self.client, AsyncControlInputs):
                            grid_generation = self.client.last_grid_read_generation
                        if not injected_clock:
                            now = datetime.now(timezone.utc)
                        age = (now - measured.measured_at).total_seconds()
                        if not measured.valid(now, self.options["max_age_seconds"]):
                            raise ValueError(f"gPlugK data too old or future-dated ({age:.0f} s)")
                        meter_w = measured.value
                        meter_report = measured.measured_at
                        freshness_report = measured.measured_at
                        meter_reports = (meter_report,)
                        meter_fresh = (True,)

                    # Preserve the meter diagnosis independently of later thermal
                    # or planner failures; it must still be recent when displayed.
                    meter_observation = {
                        'meter_w': meter_w, 'communication_healthy': communication_healthy,
                        'coverage': measurement_coverage, 'reason': measurement_reason,
                        'freshness_report': freshness_report,
                    }
                    self.alarms.observe('A004', 'OK' if communication_healthy and meter_w is not None else
                                        'NON_VERIFIABLE' if communication_healthy else 'DEFAUT', now,
                                        evidence=meter_reports, evidence_ttl=self.options['max_age_seconds'])

                except (ValueError, OSError, RuntimeError, TimeoutError) as exc:
                    # Counter health is independent of the thermal backup.
                    meter_w = None
                    measurement_status = 'FAULT'
                    measurement_reason = str(exc)[:260]
                    communication_healthy = bool(meter_observation and meter_observation['communication_healthy'])
                    measurement_coverage = meter_observation['coverage'] if communication_healthy else 'NONE'
                    meter_report = freshness_report = None
                    meter_reports = ()
                    meter_fresh = ()
                    age = None
                    grid_generation = None
                    self.alarms.observe('A004', 'DEFAUT', now)

                # Historical energy-balance epoch only. A valid ONE_RECENT
                # reading with the other direction confirmed zero is not a
                # loss of network direction, and must not erase attribution
                # continuity. The regulator's safeguards remain below.
                if measurement_status != 'OK' or meter_w is None:
                    self.balance_grid_epoch += 1
                elif meter_w:
                    direction = 1 if meter_w > 0 else -1
                    if direction * self.balance_grid_direction < 0:
                        self.balance_grid_epoch += 1
                    self.balance_grid_direction = direction
                temperature_invalid = True
                failure_stage = 'thermal'
                entity = self.options["boiler_temperature_entity"]
                if not entity:
                    raise ValueError('Sonde réelle du boiler non configurée')
                if entity:
                    if injected_clock:
                        # Preserve deterministic historical simulations using
                        # their explicitly supplied timeline.
                        temperature = self.client.read_temperature_c(entity)
                    else:
                        # One source of truth: use the temperature already
                        # validated by the independent thermal task. A second
                        # HA GET in the regulator can disagree with the guard
                        # and generate intermittent false diagnostic outcomes.
                        guarded = self.output.snapshot()
                        stamp = guarded.get('temperature_at')
                        if stamp is None or guarded.get('temperature_c') is None:
                            reason = self.boiler_temperature_diagnostic.get('reason', 'unavailable')
                            raise ValueError('Boiler temperature invalid: ' + str(reason)[:160])
                        temperature = Measurement(guarded['temperature_c'],
                                                  datetime.fromisoformat(stamp))
                        now = datetime.now(timezone.utc)
                    age_s = (now - temperature.measured_at).total_seconds()
                    if not valid_boiler_temperature(temperature, now, self.options["boiler_temperature_max_age_seconds"]):
                        raise ValueError(f"Boiler temperature invalid or stale (age={age_s:.1f} s; value={temperature.value} °C)")
                    water_c = temperature.value
                temperature_invalid = False
                if injected_clock:
                    self.alarms.observe('A003', 'OK', now, evidence=temperature.measured_at)
                failure_stage = 'calculation'
                # Recheck meter freshness after any slow temperature request.
                meter_usable = (meter_w is not None and freshness_report is not None
                                and -2 <= (now-freshness_report).total_seconds() <= self.options["max_age_seconds"])
                if not meter_usable:
                    grid_generation = None
                if self._last_poll_at is not None and now < self._last_poll_at:
                    raise ValueError("Clock moved backwards; awaiting a new valid cycle")
                self._last_poll_at = now
                if meter_usable and self._last_meter_reports is not None and any(
                        current < previous for current, previous in zip(meter_reports, self._last_meter_reports)):
                    meter_usable = False
                    grid_generation = None
                    measurement_status = 'FAULT'
                    measurement_reason = 'Meter report moved backwards'
                    self.alarms.observe('A004', 'DEFAUT', now)
                new_sample = meter_usable and (self._last_meter_reports is None or any(
                    fresh and current > previous for current, previous, fresh
                    in zip(meter_reports, self._last_meter_reports, meter_fresh)))
                meter_new_sample = new_sample
                if new_sample:
                    receipt = getattr(self.client, 'last_grid_read_stamp', None)
                    validated = time.monotonic_ns()
                    interval_ms = ((validated - self.control_last_sample_ns) / 1e6
                                   if self.control_last_sample_ns is not None else None)
                    self.control_last_sample_ns = validated
                    self.control_sample_count += 1
                    timing = {'ha_report_at': meter_report.isoformat(),
                              'ha_report_ats': [stamp.isoformat() for stamp in meter_reports],
                              'cache_received_ns': int(receipt * 1e9) if receipt is not None else None,
                              'validated_ns': validated, 'validated_sample_count': self.control_sample_count,
                              'interval_since_previous_ms': interval_ms}
                    timing['calculation_start_ns'] = time.monotonic_ns()
                self.water_temperature_c = water_c
                self.comfort_estimate = None
                self.comfort = plan_comfort(self.options, now, water_c, self.profile)
                if absence_active:
                    self.comfort['backup_power_w'] = 0
                    self.comfort['absence_suspended'] = True
                self.comfort["temperature_source"] = self.temperature_source
                observation_at = temperature.measured_at.isoformat()
                if self._last_comfort_measure is None or self._last_comfort_measure['at'] != observation_at:
                    pair = self._thermal_reference_receipt
                    receipt = pair[1] if pair is not None and pair[0] == observation_at else None
                    if injected_clock and not isinstance(self.client, AsyncControlInputs):
                        receipt = now
                    self._last_comfort_measure = {
                        'temperature_c': water_c, 'at': observation_at,
                        'received_at': receipt.isoformat() if receipt else None,
                        'remaining_kwh': self.comfort['energy_needed_kwh'],
                        'plan_start': self.comfort['latest_start'],
                        'plan_deadline': self.comfort['deadline_utc'],
                        'grace_minutes': self.options['comfort_grace_minutes']}
                    self._backup_reference_options = dict(self.options)
                if absence_active:
                    self.first_shower_state = {'enabled': self.first_shower_options['enabled'],
                                               'status':'ABSENCE_SUSPENDED', 'reached':None,
                                               'backup_power_w':0.0}
                elif self.first_shower_options['enabled']:
                    self.first_shower_state = evaluate_first_shower(
                        self.first_shower_store,self.first_shower_options,self.options,now,temperature,
                        max_age_s=self.options['boiler_temperature_max_age_seconds'],profile=self.profile)
                else:
                    self.first_shower_state = {'status':('STATE_UNAVAILABLE' if self._first_shower_state_fault else 'DISABLED'),
                                               'backup_power_w':0.0}
                backup = self.comfort['backup_power_w']
                deadline = self.comfort['deadline_utc']
                automatic = self.output.snapshot()['mode'] == 'AUTO_REEL'
                if self._backup_pause is not None:
                    saved = self._backup_pause
                    if not automatic or not self.options['grid_backup_enabled'] or self.dac_fault_latched:
                        self._backup_pause = None
                    elif now > datetime.fromisoformat(saved) + timedelta(minutes=self.options['comfort_grace_minutes']):
                        self._backup_completed_deadline = self._backup_expired = saved
                        self._backup_pause = None
                    elif water_c >= self.options['weather_min_c']:
                        self._backup_completed_deadline = saved
                        self._backup_pause = None
                    elif (self.requested_mode == 'AUTO' and self.heartbeat.snapshot()['state'] == 'NORMAL'
                          and not self.resume_pending and not self.shutdown_event.is_set()):
                        self._backup_cycle_deadline = saved
                        self._backup_pause = None
                # A latched cycle is not permission for unbounded grid import.
                # Once its original Zurich deadline's grace period has passed,
                # end that occurrence even if water is still below Tmin.
                if (self._backup_cycle_deadline is not None and
                        now > (datetime.fromisoformat(self._backup_cycle_deadline)
                               + timedelta(minutes=self.options['comfort_grace_minutes']))):
                    self._backup_completed_deadline = self._backup_cycle_deadline
                    self.regulator.invalid_data('Comfort backup grace expired')
                    self._backup_cycle_deadline = None
                    self._backup_next_step = None
                if (not automatic or not self.options['grid_backup_enabled']
                        or water_c >= self.options['weather_min_c']
                        or water_c >= self.options['boiler_max_temp_c']):
                    if self._backup_cycle_deadline and water_c >= self.options['weather_min_c']:
                        self._backup_completed_deadline = self._backup_cycle_deadline
                    if self._backup_cycle_deadline:
                        # Never carry an import-backed setpoint into PV control.
                        self.regulator.invalid_data('Comfort backup cycle ended')
                    self._backup_cycle_deadline = None
                if (not absence_active and automatic and self.options['grid_backup_enabled'] and backup > 0
                        and water_c < self.options['weather_min_c']
                        and deadline != self._backup_completed_deadline
                        and self._backup_cycle_deadline is None):
                    self._backup_cycle_deadline = deadline
                    self._backup_expired = None
                backup_due = self._backup_cycle_deadline is not None
                first_due = (automatic and not backup_due and meter_usable and all(meter_fresh)
                             and measurement_status not in ('FAULT','POWER_UNKNOWN')
                             and (self.auto_meter_after is None or all(stamp > self.auto_meter_after for stamp in meter_reports))
                             and self.first_shower_state.get('enabled') is True
                             and self.first_shower_state.get('reached') is False
                             and self.first_shower_state.get('status') in ('BACKUP_DUE','INSUFFICIENT_TIME')
                             and self.first_shower_state.get('backup_power_w',0) > 0)
                if self._first_shower_backup_active and not first_due and not backup_due:
                    self.regulator.invalid_data('Première douche terminée')
                    self._backup_next_step = None
                self._first_shower_backup_active = first_due
                backup_tick = False
                # Regulate only when real AUTO is selected. The meter already
                # includes the current boiler load; never add an invented load.
                if not automatic:
                    self._backup_next_step = None
                    self.regulator.invalid_data('Output not in AUTO')
                    decision = Decision(0, ('FAULT' if measurement_status == 'FAULT' else 'STOPPED') if self.output.snapshot()['mode'] == 'AUTO' else 'MANUAL',
                                        'No automatic output requested')
                elif backup_due or first_due:
                    # Time-based ramp is driven only by the control worker,
                    # never by meter updates or API requests. No catch-up burst.
                    failure_stage = 'auto_calculation'
                    target = resolve_auto_target(self.options, self.weather, self.predictive, now)
                    limit = target['target_c']
                    if limit is None:
                        raise ValueError('Consigne calculée invalide ; AUTO inhibé')
                    old_command = self.regulator.command_w
                    decision = self.regulator.step(0, water_c, temp_limit_c=limit)
                    self.auto_applied = {**target, 'at': now.isoformat()}
                    if decision.state == 'AUTO_READY':
                        # Historical simulations supply their own virtual
                        # timeline; production always uses monotonic time.
                        clock = now.timestamp() if injected_clock else time.monotonic()
                        if self._backup_next_step is None or clock >= self._backup_next_step:
                            backup_tick = True
                            self._backup_next_step = clock + self.options['sample_seconds']
                        stage_limit = (self.first_shower_state['backup_power_w'] if first_due
                                       else self.options['max_power_w'])
                        total = min(self.options['max_power_w'], stage_limit,
                                    old_command + (300 if backup_tick else 0))
                        self.regulator.command_w = total
                        decision = Decision(total, 'COMFORT_BACKUP',
                                            'Appoint Première douche' if first_due else
                                            'Appoint confort indépendant du compteur')
                        backup_owner = 'FIRST_SHOWER' if first_due else 'EVENING'
                    auto_calculated = True
                    new_sample = backup_tick
                    grid_generation = None
                elif not meter_usable:
                    self._backup_next_step = None
                    decision = self.regulator.invalid_data('Données réseau indisponibles')
                elif self.auto_meter_after is not None and (
                        not all(meter_fresh) or any(stamp <= self.auto_meter_after for stamp in meter_reports)):
                    self._backup_next_step = None
                    decision = self.regulator.invalid_data('Attente de nouvelles mesures gPlugK')
                elif measurement_status == 'POWER_UNKNOWN':
                    self._backup_next_step = None
                    decision = self.regulator.invalid_data('Net power ambiguous')
                elif measurement_coverage == 'ONE_RECENT' and meter_w > 0:
                    self._backup_next_step = None
                    decision = self.regulator.invalid_data('Incomplete import measurement: heating inhibited')
                else:
                    self._backup_next_step = None
                    failure_stage = 'auto_calculation'
                    old_command = self.regulator.command_w
                    target = resolve_auto_target(self.options, self.weather, self.predictive, now)
                    limit = self.options['weather_min_c'] if absence_active else target['target_c']
                    if limit is None:
                        raise ValueError('Consigne calculée invalide ; AUTO inhibé')
                    if absence_active:
                        target = {**target, 'target_c': limit, 'absence_suspended': True}
                    reserve = self.options['target_export_w']
                    if self.weather_enabled:
                        reserve += self.options['weather_reserve_w']
                    decision = self.regulator.step(meter_w, water_c, temp_limit_c=limit,
                                                   target_export_w=reserve)
                    self.auto_applied = {**target, 'at': now.isoformat()}
                    feedback = self.regulator.last_correction
                    if decision.state == 'AUTO_READY':
                        if new_sample:
                            # Honor the deadband when balanced. For import
                            # exceeding it, the available-power cap may bypass
                            # the fall ramp to avoid sustained grid purchases.
                            if meter_w + reserve > self.regulator.params.grid_deadband_w:
                                available = old_command - meter_w - reserve
                                capped_import = decision.command_w > max(0, available)
                                self.regulator.command_w = min(decision.command_w, max(0, available))
                        else:
                            # The thermal gate above must still run every cycle,
                            # but one meter report must not drive repeated corrections.
                            self.regulator.command_w = old_command
                        decision = Decision(self.regulator.command_w, decision.state,
                                            'Automatic demand calculated from valid measurements' if new_sample
                                            else 'Holding demand: no new meter report')
                    auto_calculated = True
                if meter_usable:
                    self._last_meter_report = meter_report
                    self._last_meter_reports = meter_reports
                self.comfort["gate_state"] = decision.state
                if self.auto_calculation_fault and not auto_calculated:
                    self.alarms.observe('…26219 tokens truncated…ry_queue_dropped": self.record_dropped,
            "control_timing": self.control_timing,
            "sensors": dict(self.sensor_diagnostics),
            "balance_grid_epoch": self.balance_grid_epoch,
            "weather": dict(self.weather),
            "profile": dict(self.profile),
        }

    def poll_pv_once(self, now=None):
        if not self.pv_actual.enabled:
            return
        with self.lock:
            grid_snapshot = dict(self.latest)
            if self.trace_enabled:
                # Same locked observation as the grid consumed by derive();
                # never attach sensors from the later balance calculation.
                grid_snapshot['sensors'] = dict(self.sensor_diagnostics)
        observations = self.pv_actual.poll(grid_snapshot, now)
        if self.energy_balance is None:
            return
        entity = self.options['boiler_actual_power_entity']
        meter = None
        if entity:
            try:
                state = self.client.get_state(entity) if self.client is not None else None
            except (OSError, RuntimeError, TypeError, ValueError):
                state = None
            meter = read_observation('power', entity, state, now or datetime.now(timezone.utc),
                                     self.options['pv_actual_max_age_seconds'])
        with self.lock:
            grid_snapshot = {**self.latest, 'sensors': dict(self.sensor_diagnostics),
                             'balance_grid_epoch': self.balance_grid_epoch}
            command = None
            dac_reason = 'DAC_ESTIMATE_UNAVAILABLE'
            if meter is None:
                if self.dac_fault_latched:
                    dac_reason = 'DAC_FAULT_LATCHED'
                elif self.resume_pending:
                    dac_reason = 'DAC_RECOVERY_PENDING'
                else:
                    heartbeat = self.heartbeat.snapshot()
                    if heartbeat['state'] != 'NORMAL' or heartbeat['driver'] != 'GPIO_REEL':
                        dac_reason = 'HEARTBEAT_NOT_CONFIRMED'
                    else:
                        command, dac_reason = self.output.energy_estimate(
                            self.options['max_age_seconds'], explain=True)
        if self.trace_enabled:
            power, today = observations['power'], observations['today']
            total, house = observations['total'], observations['self']
            self.trace_pv = dict(pv_w=power.get('value') if power.get('status')=='OK' else None,
                pv_at=power.get('at'), pv_state=power.get('status'),
                pv_total_at=total.get('at'), pv_total_kwh=total.get('value') if total.get('status')=='OK' else None,
                house_estimate_at=house.get('at'), house_estimate_w=house.get('house_w') if house.get('status')=='OK' else None,
                pv_sync_delta_s=house.get('sync_delta_seconds'),
                pv_today_kwh=today.get('value') if today.get('status')=='OK' else None,
                pv_today_at=today.get('at'), meter_boiler_w=(meter or {}).get('value')
                if (meter or {}).get('status')=='OK' else None, meter_boiler_at=(meter or {}).get('at'))
        sample = None
        try:
            now = now or datetime.now(timezone.utc)
            if self.energy_balance.grid_event_mode:
                sample = self.energy_balance.consume_grid_events(
                    observations['power'], meter, self.options, now)
            else:
                # Backward-compatible diagnostic when no eligible network
                # event has been observed yet (also used by isolated tests).
                self.energy_balance.observe_inputs(observations['power'], grid_snapshot,
                                                   meter, command, dac_reason, now)
                def reject(reason):
                    self.energy_balance.reject(dac_reason if reason == 'DAC_ESTIMATE_UNAVAILABLE'
                                               and dac_reason else reason)
                sample = synchronized_sample(observations['power'], grid_snapshot, meter,
                                             command, self.options, now, reject, command_observed_at=now,
                                             on_qualified_powers=(
                                                 self.energy_balance.observe_differential_point))
                self.energy_balance.observe(sample)
        except (sqlite3.Error, OSError, ValueError):
            sample = None
            self.energy_balance.previous = None
            LOG.exception('Écriture du bilan photovoltaïque impossible')
        try:
            if self.trace_enabled:
                self.trace_balance = self.energy_balance.last_result()
            # This display-only state must continue to advance even with no
            # browser connected. It never participates in output decisions.
            if self.daily_comfort_goal is not None and sample is not None:
                with self.lock:
                    with self.output.lock:
                        temperature = self.output.temperature
                        fresh = valid_boiler_temperature(temperature, now, self.output.max_age)
                        water = temperature.value if fresh else None
                    options = dict(self.options)
                    absence_active = self._absence_active(now)
                if water is not None and not absence_active:
                    remaining = plan_comfort(options, now, water)['energy_needed_kwh']
                    balance = self.energy_balance.daily(now)
                    self.daily_comfort_goal.observe(now, options['weather_min_c'], water, remaining, balance)
        except (sqlite3.Error, OSError, ValueError):
            LOG.exception('Objectif quotidien de confort indisponible')

    def poll_grid_indices(self):
        """The optional display worker must not delay power or comfort sampling."""
        history = self.pv_actual.history
        if self.client is None or history is None or not history.exists or not grid_indices_enabled(self.options):
            return
        observed = []
        for kind, entity in GRID_INDICES.items():
            try:
                state = self.client.get_state(entity)
                item = index_observation(kind, state, datetime.now(timezone.utc),
                                         self.options['gplugk_energy_index_unit'],
                                         min(180, self.options['pv_actual_max_age_seconds']))
                if item is not None:
                    observed.append(item)
            except (OSError, ValueError, RuntimeError, TypeError):
                continue
        if self.trace_enabled:
            self.trace_indices = {key: value for item in observed for key, value in (
                (item['kind']+'_kwh', item['value'] if item['status']=='OK' else None),
                (item['kind']+'_at', item['at']))}
        if observed:
            try:
                history.record(observed)
            except (OSError, ValueError, sqlite3.Error):
                LOG.warning('Index réseau non archivés')

    def observe_boiler_energy(self):
        energy = self.boiler_energy
        if energy is None:
            return
        entity = self.options['boiler_actual_power_entity']
        reading, meter_status = None, 'UNCONFIGURED'
        if entity:
            try:
                state = self.client.get_state(entity) if self.client is not None else None
            except (OSError, RuntimeError, TypeError, ValueError):
                state = None
            observed = datetime.now(timezone.utc)
            meter = read_observation('power', entity, state, observed,
                                     self.options['pv_actual_max_age_seconds'])
            reading = meter_reading(meter, observed)
            meter_status = meter['status'] if reading or meter['status'] != 'OK' else 'INCOMPATIBLE'
        if reading is None:
            if not self.lock.acquire(blocking=False):
                reading = Reading(datetime.now(timezone.utc), 'OUTPUT_BUSY')
            else:
                try:
                    if self.resume_pending and not self.dac_fault_latched:
                        reading = Reading(datetime.now(timezone.utc), 'DAC_RECOVERY_PENDING')
                    else:
                        reading = dac_reading(
                            self.output, self.options['max_age_seconds'],
                            fault=self.dac_fault_latched,
                            backup=self.latest.get('control_state') == 'COMFORT_BACKUP')
                        try:
                            heartbeat = self.heartbeat.snapshot()
                            if (heartbeat.get('state') == 'NORMAL' and heartbeat.get('driver') == 'GPIO_REEL'
                                    and not self.shutdown_event.is_set() and not self.resume_pending):
                                reading = replace(reading, origin_key=accounting_origin_tag(reading, self._accounting_origin))
                        except Exception:
                            pass
                finally:
                    self.lock.release()
        energy.observe(reading, datetime.now(timezone.utc), meter_status)

    def boiler_energy_loop(self, stop: Event):
        failed = False
        try:
            while not stop.is_set():
                try:
                    self.observe_boiler_energy()
                except Exception:
                    energy = self.boiler_energy
                    if energy is not None:
                        energy.previous = None
                        now = datetime.now(timezone.utc)
                        try:
                            energy.observe(Reading(now, 'ACQUISITION_FAILED'), now, 'UNKNOWN')
                        except (OSError, sqlite3.Error):
                            pass
                    if not failed:
                        LOG.exception('Acquisition du diagnostic boiler indisponible')
                    failed = True
                else:
                    failed = False
                stop.wait(2)
        finally:
            if self.boiler_energy is not None:
                try:
                    self.boiler_energy.flush(datetime.now(timezone.utc))
                except (OSError, sqlite3.Error):
                    LOG.exception('Dernier lot du diagnostic boiler non enregistré')

    def energy_archive_loop(self, stop: Event):
        while not stop.is_set():
            try:
                self.capture_daily_energy()
            except Exception:
                LOG.exception('Capture du bilan figé indisponible')
            stop.wait(2)

    def capture_daily_energy(self, now=None):
        snapshots = self.energy_snapshots
        if snapshots is None:
            return
        now = now or datetime.now(timezone.utc)
        if Diagnostic._absence_active(self, now):
            self._pending_energy_capture = None
            return
        pending = getattr(self, '_pending_energy_capture', None)
        if pending is None:
            if not self.lock.acquire(blocking=False):
                return
            try:
                if not self.output.lock.acquire(blocking=False):
                    return
                try:
                    temperature = self.output.temperature
                    max_age = self.output.max_age
                finally:
                    self.output.lock.release()
                options = dict(self.options)
            finally:
                self.lock.release()
            if not valid_boiler_temperature(temperature, now, max_age):
                return
            if temperature.measured_at.astimezone(ZONE).date() != now.astimezone(ZONE).date():
                return
            water = temperature.value
            if water < options['weather_min_c']:
                return
            pending = min(now, temperature.measured_at), water, options
            self._pending_energy_capture = pending
        cutoff, water, options = pending
        day = cutoff.astimezone(ZONE).date().isoformat()
        if snapshots.read(day) is None:
            snapshots.capture(cutoff, comfort_bar_data(self, cutoff, water, options, for_snapshot=True))
        self._pending_energy_capture = None

    def loop(self, stop: Event) -> None:
        while not stop.is_set():
            wake = getattr(self.client, 'grid_wake', None)
            if wake is not None:
                wake.clear()
            record = self.poll_once()
            if wake is None:
                stop.wait(self.options["sample_seconds"])
            else:
                # Periodic fallback retains freshness and watchdog checks;
                # changed HA cache entries trigger the next cycle sooner.
                wake.wait(self.options["sample_seconds"])


def comfort_bar_data(diag, now, water, options, *, for_snapshot=False):
    need = plan_comfort(options, now, water)['energy_needed_kwh'] if water is not None else None
    data = {'provided_kwh': None, 'pv_kwh': None, 'grid_kwh': None,
            'period_start': now.astimezone(ZONE).replace(
                hour=0, minute=0, second=0, microsecond=0).isoformat(),
            'through': None, 'timezone': 'Europe/Zurich'}
    if diag.history_store:
        try:
            data.update(daily_requested_estimate(diag.history_store, now))
        except (sqlite3.Error, OSError, ValueError):
            LOG.warning('Cumul estimé du boiler indisponible')
    known_by = now if for_snapshot else None
    if diag.energy_balance:
        try:
            data.update(diag.energy_balance.daily(now, known_by=known_by))
        except (sqlite3.Error, OSError, ValueError):
            data['balance_status'] = 'Historique du bilan indisponible'
    last_pv = None
    if data.get('production_kwh') is None:
        today = diag.pv_actual.snapshot(now)['today']
        status = today['status']
        if for_snapshot:
            # A delayed capture can see a newer cache entry, even when its
            # HA report predates the cutoff. Use only evidence available then.
            try:
                if parse_time(today.get('observed_at')) > now:
                    status = 'NOT_YET_OBSERVED'
            except ValueError:
                if status == 'OK':
                    status = 'OBSERVATION_TIME_UNKNOWN'
        if (status == 'OK' and
                parse_time(today['at']).astimezone(ZONE).date() == now.astimezone(ZONE).date() and
                (not for_snapshot or parse_time(today['at']) <= now)):
            data['production_kwh'] = today['value']
            data['production_through'] = today['at']
        elif for_snapshot:
            history = getattr(diag.pv_actual, 'history', None)
            if history is not None and status not in ('ANOMALY','CONFLICT'):
                try:
                    last_pv = history.validated_day_counter_before(
                        options.get('pv_actual_energy_today_entity'), now)
                except (sqlite3.Error, OSError, ValueError):
                    LOG.warning('Dernier relevé du compteur PV indisponible')
            data['production_total_context'] = 'HISTORY' if last_pv else 'UNAVAILABLE_AT_FREEZE'
    # Prospective display contract; older frozen snapshots have no marker.
    data['pv_home_estimated_schema'] = 1
    data['remaining_kwh'] = need
    data['comfort_met'] = water is not None and water >= options['weather_min_c']
    daily_goal = getattr(diag, 'daily_comfort_goal', None)
    if daily_goal is not None:
        data.update(daily_goal.read(now, options['weather_min_c']))
    if Diagnostic._absence_active(diag, now):
        data.update(remaining_kwh=None, comfort_met=False, daily_goal_reached=False,
                    comfort_goal_suspended=True)
    # Visual fallback only: partial observation of commands and
    # export, not part of the strict acceptance/goal/controller.
    topology_verified = options.get('pv_self_consumption_topology_verified', False)
    # Display-only identity; telemetry remains on its existing allowlist.
    data['pv_home_estimated_identity'] = {
        'day': now.astimezone(ZONE).date().isoformat(),
        'period_start': now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
        'cutoff': now.isoformat(), 'topology_confirmed': topology_verified is True,
    }
    if hasattr(diag, 'boiler_energy'):
        data['boiler_total'], data['boiler_attribution'] = {'status': 'HISTORY_READ_ERROR'}, None
    boiler_energy = getattr(diag, 'boiler_energy', None)
    if boiler_energy is not None:
        witness = None
        try:
            from .command_origin import StreamingDisplayWitness
            witness = StreamingDisplayWitness(boiler_energy.origin_spans_packed(now), detailed=bool(getattr(diag, 'trace_enabled', False)))
        except Exception:
            pass
        try:
            if getattr(diag, 'trace_enabled', False):
                evidence = {'seconds':0.,'solar_wh':0.,'grid_wh':0.,'convention_wh':0.,
                            'strict_wh':0.,'strict_seconds':0.,'convention_seconds':0.,
                            'qualified_unattributed_wh':0.,'qualified_unattributed_seconds':0.,'examples':[]}
                def observe_interval(start, end, solar, grid, convention):
                    evidence['seconds'] += (end-start).total_seconds()
                    evidence['solar_wh'] += solar; evidence['grid_wh'] += grid
                    if convention:
                        evidence['convention_wh'] += grid
                        evidence['convention_seconds'] += (end-start).total_seconds()
                    else:
                        evidence['strict_wh'] += solar+grid
                        evidence['strict_seconds'] += (end-start).total_seconds()
                    evidence['examples'] = (evidence['examples'] + [{'start':start.isoformat(),
                        'end':end.isoformat(),'solar_wh':solar,'grid_wh':grid,
                        'convention':convention}])[-4:]
                def observe_unattributed(start, end, wh):
                    evidence['qualified_unattributed_wh'] += wh
                    if wh > 0:
                        evidence['qualified_unattributed_seconds'] += (end-start).total_seconds()
                data['boiler_total'], data['boiler_attribution'] = boiler_energy.daily(
                    now, attribute=topology_verified, known_by=known_by, observer=observe_interval,
                    unattributed_observer=observe_unattributed, witness=witness)
                data['boiler_interval_evidence'] = evidence
                if witness is not None and topology_verified and not for_snapshot:
                    try:
                        from .partition_diagnostic import safe_partition
                        partition = safe_partition(witness, data['boiler_total'], data['boiler_attribution'])
                        if partition is not None:
                            data['_live_partition'] = partition
                    except Exception:
                        pass  # Diagnostic failure cannot replace accounting results.
            else:
                data['boiler_total'], data['boiler_attribution'] = boiler_energy.daily(
                    now, attribute=topology_verified, known_by=known_by, witness=witness)
        except Exception:
            data['boiler_total'], data['boiler_attribution'] = {'status': 'HISTORY_READ_ERROR'}, None
            LOG.warning('Historique indépendant du boiler illisible')
    if boiler_energy is not None:
        from .estimated_display import estimated_distribution
        try:
            origins = None if callable(getattr(witness, 'reconciliation', None)) else (boiler_energy.origin_spans(now) if witness is not None else None)
            data['estimated_boiler_attribution'] = estimated_distribution(
                data.get('boiler_total'), data.get('boiler_attribution'), witness, origins)
        except Exception:
            data['estimated_boiler_attribution'] = estimated_distribution(
                data.get('boiler_total'), data.get('boiler_attribution'))
    pv_entity = options.get('pv_actual_power_entity')
    interval_estimate = None
    if topology_verified:
        if not pv_entity or not pv_entity.strip():
            interval_estimate = {'seconds': 0., 'status': 'PV_SOURCE_UNCONFIGURED'}
        elif diag.history_store:
            try:
                interval_estimate = daily_interval_estimate(diag.history_store, now, pv_entity, known_by=known_by)
            except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
                LOG.warning('Historique synchronisé indicatif indisponible')
    if diag.history_store and grid_indices_enabled(options):
        try:
            counters = daily_counter_bars(diag.history_store, now, options, known_by=known_by)
            if counters is not None:
                data['counter_pv'] = counters
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
            LOG.warning('Bilan par index réseau indisponible')
    if interval_estimate and interval_estimate.get('site_pv'):
        data['site_pv'] = interval_estimate['site_pv']
    if interval_estimate and interval_estimate.get('unified_pv'):
        data['unified_pv'] = interval_estimate['unified_pv']
    requested, grid_day = {}, {}
    if diag.history_store:
        try:
            requested = daily_partial_requested_energy(diag.history_store, now)
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
            LOG.warning('Historique des consignes indicatives indisponible')
    if diag.energy_dashboard:
        try:
            grid_day = diag.energy_dashboard.query(
                'day', now.astimezone(ZONE).date().isoformat(), now)
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
            LOG.warning('Historique réseau indicatif indisponible')
    data['indicative_display'] = indicative_display(
        data.get('production_kwh'),
        grid_day.get('totals', {}).get('export_kwh'),
        requested.get('requested_covered_kwh'),
        request_seconds=requested.get('requested_covered_seconds', 0),
        grid_seconds=grid_day.get('covered_seconds', 0),
        elapsed_seconds=grid_day.get('elapsed_seconds', 0),
        topology_verified=topology_verified, intervals=interval_estimate)
    # An earlier meter reading is not a denominator for allocations through now.
    if last_pv is not None:
        data['production_kwh'], data['production_through'] = last_pv['value'], last_pv['at']
    provided = data['boiler_total'].get('kwh') if 'boiler_total' in data else data['provided_kwh']
    data['reference_kwh'] = provided + need if provided is not None and need is not None else None
    return data


def last_display_pv_counter(pv_actual, entity, now):
    """Read an explicitly dated last-known daily total, for display only."""
    if not entity:
        return None
    try:
        current = pv_actual.snapshot(now)['today']
        if current['status'] in ('ANOMALY', 'CONFLICT'):
            return None
        row = pv_actual.history.validated_day_counter_before(entity, now, full_day_display=True)
    except (AttributeError, KeyError, TypeError, ValueError, sqlite3.Error, OSError):
        return None
    return None if row is None else {**row, 'day': now.astimezone(ZONE).date().isoformat()}


def handler_factory(diag: Diagnostic):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == '/api/heartbeat-events':
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Accel-Buffering', 'no')
                self.end_headers()
                cursor = diag.heartbeat.pulse_cursor()
                try:
                    while True:
                        events, missed = diag.heartbeat.wait_for_pulses(cursor, timeout=1)
                        snapshot = diag.heartbeat.snapshot()
                        for event in events:
                            payload = json.dumps({'pulse': event, 'missed': missed,
                                                  'state': snapshot['state'],
                                                  'period_s': snapshot.get('period_s'),
                                                  'width_s': snapshot.get('width_s'),
                                                  'pulse_age_s': snapshot.get('last_pulse_age_s')
                                                  if event['at'] == snapshot.get('last_pulse_at') else None}, allow_nan=False)
                            self.wfile.write(('event: pulse\ndata: ' + payload + '\n\n').encode())
                            cursor = event['sequence']
                        payload = json.dumps(snapshot, ensure_ascii=False, allow_nan=False)
                        self.wfile.write(('event: state\ndata: ' + payload + '\n\n').encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                return
            if path == "/api/history.csv":
                if diag.history_store is None:
                    self.send_error(503, "Persistent history not configured")
                    return
                from urllib.parse import parse_qs
                args = parse_qs(self.path.partition("?")[2], keep_blank_values=True)
                try:
                    if set(args) - {"start", "end", "format", "type"}:
                        raise ValueError("Unsupported CSV parameter")
                    if any(len(values) != 1 for values in args.values()):
                        raise ValueError("Repeated CSV parameter")
                    start = args["start"][0]
                    end = args["end"][0]
                    fmt = args.get("format", ["excel"])[0]
                    if fmt not in ("excel", "standard"):
                        raise ValueError("CSV format must be excel or standard")
                    dataset = args.get("type", ["network"])[0]
                    if dataset not in ("network", "forecasts", "logs"):
                        raise ValueError("CSV dataset must be network, forecasts or logs")
                    if dataset == "network":
                        chunks = diag.history_store.iter_export_history_csv(
                            start, end, excel=(fmt == "excel"))
                    else:
                        chunks = diag.history_store.iter_export_auxiliary_csv(
                            start, end, excel=(fmt == "excel"), dataset=dataset)
                    # Consume first chunk BEFORE sending HTTP 200, so errors
                    # from initialization cannot become a corrupt CSV download.
                    first_chunk = next(chunks)
                except (ValueError, KeyError, StopIteration) as error:
                    self.send_error(400, str(error)[:150])
                    return
                # Large exports stream in bounded batches instead of loading
                # entire SQLite history into Raspberry Pi memory.
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition",
                    'attachment; filename="surplus_pv_historique_' +
                    dataset + '_' + start[:10] + '_' + end[:10] +
                    ('_excel' if fmt == "excel" else '_standard') + '.csv"')
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try:
                    self.wfile.write(first_chunk)
                    for chunk in chunks:
                        self.wfile.write(chunk)
                except (OSError, sqlite3.Error, ValueError) as error:
                    LOG.warning("CSV export connection ended: %s", error)
                return
            if path in ("/", "/index.html", "/entrees"):
                body = MOBILE_INPUTS.read_bytes()
                content_type = "text/html; charset=utf-8"
            elif path in ("/profil", "/profil.html"):
                body = MOBILE_INPUTS.read_bytes()
                content_type = "text/html; charset=utf-8"
            elif path == "/simulation.html":
                body = (MOBILE_INPUTS.parent / "simulation.html").read_bytes()
                content_type = "text/html; charset=utf-8"
            elif path == "/simulation.css":
                body = (MOBILE_INPUTS.parent / "simulation.css").read_bytes()
                content_type = "text/css; charset=utf-8"
            elif path in ("/boiler", "/boiler.html"):
                body = BOILER_VIEW.read_bytes()
                content_type = "text/html; charset=utf-8"
            elif path == "/api/simulation/usb":
                if self.path != path:
                    self.send_error(400, "Unexpected parameters")
                    return
                from .simulation.usb_ui import status
                body = json.dumps({'usb': status(), 'token': diag.weather_toggle_token}, ensure_ascii=False).encode('utf-8')
                content_type = "application/json; charset=utf-8"
            elif path == "/api/simulation/real":
                from urllib.parse import parse_qs
                from .simulation.real_data import read, ReplayError
                try:
                    args = parse_qs(self.path.partition('?')[2], keep_blank_values=True)
                    if set(args)-{'day','offset','limit'} or any(len(v)!=1 for v in args.values()): raise ReplayError('Paramètres invalides')
                    day_text=args.get('day',[''])[0]
                    requested=date.fromisoformat(day_text) if day_text else None
                    if requested and requested.isoformat()!=day_text: raise ReplayError('Jour invalide')
                    result = read(day=requested,offset=int(args.get('offset',['0'])[0]),limit=int(args.get('limit',['256'])[0]))
                except ReplayError as error:
                    result = {'status': 'unavailable', 'reason': str(error)[:180]}
                except (OSError, ValueError, TypeError, KeyError, EOFError):
                    result = {'status': 'unavailable', 'reason': 'Archives locales indisponibles, incompatibles ou trop volumineuses'}
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = "application/json; charset=utf-8"
            elif path == "/api/simulation/history":
                from urllib.parse import parse_qs
                from .simulation.worker import ROOT, load_config, read_history
                try:
                    args = parse_qs(self.path.partition('?')[2], keep_blank_values=True)
                    if set(args) != {'first', 'last'} or any(len(v) != 1 for v in args.values()): raise ValueError('Paramètres historiques invalides')
                    first, last = date.fromisoformat(args['first'][0]), date.fromisoformat(args['last'][0])
                    cfg = load_config()
                    if not cfg or cfg.get('bkw_enabled') is not True: raise ValueError('Acquisition BKW désactivée')
                    history = read_history(ROOT, first, last)
                except (OSError, ValueError, TypeError):
                    self.send_error(400, 'Historique local indisponible ou période invalide')
                    return
                body = json.dumps(history, ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = "application/json; charset=utf-8"
            elif path == "/api/simulation/cache":
                if self.path != path:
                    self.send_error(400, "Simulation cache endpoint does not accept parameters")
                    return
                from .simulation.worker import load_config, read_cache, read_status
                cfg = load_config()
                cache = read_cache() if cfg and cfg.get('bkw_enabled') is True else {'status': 'disabled', 'complete': False, 'slots': {}}
                body = json.dumps({'cache': cache, 'worker': read_status() if cfg else {'status': 'disabled'}},
                                  ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = "application/json; charset=utf-8"
            elif path == "/api/cumulative":
                if self.path != path:
                    self.send_error(400, "Cumulative endpoint does not accept parameters")
                    return
                runtime = getattr(diag, "cumul_runtime", None)
                result = runtime.snapshot() if runtime is not None else {"status": "unavailable"}
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif path == "/api/washer":
                # No request parameters, control lock, raw HA response or write API.
                if self.path != path:
                    self.send_error(400, "Washer endpoint does not accept parameters")
                    return
                view = getattr(diag, "washer_view", None)
                result = view.snapshot() if view is not None else {"status": "disabled"}
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif path == "/api/comfort-energy":
                now = datetime.now(timezone.utc)
                with diag.lock:
                    with diag.output.lock:
                        temperature = diag.output.temperature
                        fresh = valid_boiler_temperature(temperature, now, diag.output.max_age)
                        water = temperature.value if fresh else None
                    options = dict(diag.options)
                try:
                    data = comfort_bar_data(diag, now, water, options)
                    # This is the cutoff supplied to this particular live calculation.
                    # known_by remains unknown: the live queries do not constrain it.
                    data['calculation_cutoff'] = now.isoformat()
                except (ValueError, sqlite3.Error, OSError):
                    data = {'provided_kwh': None, 'pv_kwh': None, 'grid_kwh': None,
                            'remaining_kwh': None, 'reference_kwh': None, 'comfort_met': False}
                day = now.astimezone(ZONE).date().isoformat()
                data['local_day'] = day
                snapshots = getattr(diag, 'energy_snapshots', None)
                try:
                    data['energy_snapshot'] = snapshots.read(day) if snapshots is not None else None
                    if data['energy_snapshot'] is not None:
                        from .pv_home_model import decorate_snapshot
                        data['energy_snapshot'] = decorate_snapshot(data['energy_snapshot'])
                except (ValueError, OSError, sqlite3.Error):
                    LOG.warning('Lecture du bilan figé impossible')
                    data['energy_snapshot_error'] = True
                # Optional presentation model only accompanies this LIVE response.
                # Never add it to a frozen snapshot or write it to persistence.
                identity = data.get('pv_home_estimated_identity')
                if (not data.get('energy_snapshot_error') and data.get('energy_snapshot') is None
                        and isinstance(identity, dict) and data.get('calculation_cutoff') == identity.get('cutoff')):
                    try:
                        from .pv_home_model import model as pv_home_model
                        view_model = pv_home_model(data)
                        if view_model is not None:
                            data['pv_home_model'] = view_model
                    except Exception:
                        pass  # Presentation is optional; existing rendering remains available.
                partition = data.pop('_live_partition', None)
                if (partition is not None and not data.get('energy_snapshot_error')
                        and data.get('energy_snapshot') is None
                        and data.get('calculation_cutoff') == now.isoformat()):
                    data['live_partition'] = partition
                frozen_data = (data.get('energy_snapshot') or {}).get('data') or {}
                if not data.get('energy_snapshot_error') and (
                    data.get('production_kwh') is None or
                    (data.get('energy_snapshot') and frozen_data.get('production_kwh') is None)
                ):
                    data['last_daily_pv_display'] = last_display_pv_counter(
                        getattr(diag, 'pv_actual', None), options.get('pv_actual_energy_today_entity'), now)
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = 'application/json; charset=utf-8'
            elif path == "/api/comfort-energy/archive":
                from urllib.parse import parse_qs
                args = parse_qs(self.path.partition('?')[2], keep_blank_values=True)
                values = args.get('day', [])
                try:
                    if set(args) != {'day'} or len(values) != 1:
                        raise ValueError
                    day = date.fromisoformat(values[0]).isoformat()
                    if day != values[0] or day > datetime.now(timezone.utc).astimezone(ZONE).date().isoformat():
                        raise ValueError
                except ValueError:
                    self.send_error(400, 'Date locale attendue : AAAA-MM-JJ')
                    return
                snapshots = getattr(diag, 'energy_snapshots', None)
                try:
                    if snapshots is None:
                        raise sqlite3.OperationalError
                    snapshot = snapshots.read(day)
                    if snapshot is not None:
                        from .pv_home_model import decorate_snapshot
                        snapshot = decorate_snapshot(snapshot)
                except (ValueError, OSError, sqlite3.Error):
                    self.send_error(503, 'Archives des bargraphes indisponibles')
                    return
                body = json.dumps({'day': day, 'snapshot': snapshot},
                                  ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = 'application/json; charset=utf-8'
            elif path == "/api/output":
                body = json.dumps({**diag.output_status(),
                                   "boiler_temperature_diagnostic": dict(diag.boiler_temperature_diagnostic),
                                   "token": diag.weather_toggle_token},
                                  ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = 'application/json; charset=utf-8'
            elif path == "/api/heartbeat":
                body = json.dumps({**diag.heartbeat.snapshot(), "token": diag.weather_toggle_token},
                                  ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = 'application/json; charset=utf-8'
            elif path == "/api/dac-measurements":
                state = diag.output.snapshot()['dac']
                try:
                    if diag.calibration is None:
                        raise sqlite3.OperationalError('DAC measurement history unavailable')
                    measurements = diag.calibration.snapshot(state['driver'], state.get('address'))
                except (OSError, ValueError, sqlite3.Error):
                    self.send_error(503, "DAC measurement history unavailable")
                    return
                body = json.dumps(measurements, ensure_ascii=False, allow_nan=False).encode('utf-8')
                content_type = 'application/json; charset=utf-8'
            elif path == "/theme.css":
                body = THEME_CSS.read_bytes()
                content_type = "text/css; charset=utf-8"
            elif path == "/theme.js":
                body = THEME_JS.read_bytes()
                content_type = "application/javascript; charset=utf-8"
            elif path in ("/ui.js", "/dashboard.js", "/chart.js", "/output.js", "/power-gauge.js", "/heartbeat_status.js", "/home-boiler.js", "/home-summary.js", "/washer.js", "/curve-ui.js", "/cumul.js", "/simulation-engine.js", "/simulation-app.js", "/simulation-import.js", "/simulation-real.js"):
                body = (MOBILE_INPUTS.parent / path[1:]).read_bytes()
                content_type = "application/javascript; charset=utf-8"
            elif path == "/history.js":
                body = HISTORY_JS.read_bytes()
                content_type = "application/javascript; charset=utf-8"
            elif path == '/api/energy':
                if diag.energy_dashboard is None:
                    self.send_error(503, 'Persistent history not configured')
                    return
                from urllib.parse import parse_qs
                from zoneinfo import ZoneInfo
                args = parse_qs(self.path.partition('?')[2], keep_blank_values=True)
                try:
                    if set(args)-{'period','date'} or any(len(v) != 1 for v in args.values()):
                        raise ValueError('Unsupported or repeated energy parameter')
                    period = args.get('period', ['day'])[0]
                    selected = args.get('date', [datetime.now(ZoneInfo('Europe/Zurich')).date().isoformat()])[0]
                    data = dict(diag.energy_dashboard.query(period, selected))
                    with diag.lock:
                        state = diag.snapshot()
                    data['live'] = live_grid(state, diag.options['max_age_seconds'])
                    if diag.pv_actual.history:
                        try:
                            data = diag.pv_actual.history.enrich(data)
                        except (sqlite3.Error, ValueError, OSError):
                            data['pv_history_error'] = 'Historique PV temporairement indisponible'
                    pv = diag.pv_actual.snapshot()
                    power = pv['power']
                    calculated = pv['self']
                    data['pv_actual'] = {
                        'available': power['status']=='OK', 'source':power['source'],
                        'reason': ('Production PV réelle : disponible' if power['status']=='OK' else
                                   'Production PV réelle : non disponible — '+power['reason']),
                        'power':power, 'energy_today':pv['today'], 'energy_total':pv['total'],
                        'storage_error':pv['storage_error'], 'development':'SW-004.2'}
                    data['self_consumption'] = {
                        'available':calculated['status']=='OK',
                        'reason':calculated['reason'], 'power':calculated,
                        'topology_verified':diag.options['pv_self_consumption_topology_verified'],
                        'sync_tolerance_seconds':15}
                    data['forecast_comparison'] = {
                        'mode':'Measured AC kept separate from raw Forecast.Solar predictions',
                        'forecast_api':'./api/forecast-at', 'forecast_view':'./#profil',
                        'correction_applied':False}

                    data['pv_configuration'] = {k:diag.options[k] for k in (
                        'pv_actual_power_entity','pv_actual_energy_today_entity','pv_actual_energy_total_entity')}
                    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
                    content_type = 'application/json; charset=utf-8'
                except (ValueError, OverflowError) as exc:
                    self.send_error(400, str(exc)[:140])
                    return
                except sqlite3.Error:
                    self.send_error(503, 'Energy history temporarily unavailable')
                    return
            elif path in ("/api/history", "/api/archives", "/api/logs",
                              "/api/forecast-at", "/api/archive.csv"):
                if diag.history_store is None:
                    self.send_error(503, "Persistent history not configured")
                    return
                from urllib.parse import parse_qs
                from datetime import timedelta
                args = parse_qs(self.path.partition("?")[2], keep_blank_values=False)
                def param(name, fallback=None):
                    values = args.get(name)
                    if values and len(values) > 1:
                        raise ValueError("Parameter repeated: " + name)
                    return values[0] if values else fallback
                try:
                    if path == "/api/history":
                        end = parse_time(param("end", datetime.now(timezone.utc).isoformat()))
                        start = parse_time(param("start", (end-timedelta(hours=48)).isoformat()))
                        data = diag.history_store.query(start,end)
                        body = json.dumps(data,ensure_ascii=False,allow_nan=False).encode("utf-8")
                        content_type = "application/json; charset=utf-8"
                    elif path == "/api/archives":
                        body = json.dumps(diag.history_store.archives(),
                                          ensure_ascii=False).encode("utf-8")
                        content_type = "application/json; charset=utf-8"
                    elif path == "/api/logs":
                        count = int(param("limit", "300"))
                        body = json.dumps(diag.history_store.logs(limit=count),
                                          ensure_ascii=False).encode("utf-8")
                        content_type = "application/json; charset=utf-8"
                    elif path == "/api/forecast-at":
                        at = parse_time(param("at", datetime.now(timezone.utc).isoformat()))
                        result = diag.history_store.forecast_at(at)
                        body = json.dumps(
                            result if result is not None else
                            {"saved_at":None,"profile":None}, ensure_ascii=False
                        ).encode("utf-8")
                        content_type = "application/json; charset=utf-8"
                    else:
                        day = param("day", "")
                        body = diag.history_store.export_archive_csv(day)
                        content_type = "text/csv; charset=utf-8"
                except (ValueError, OverflowError) as exc:
                    self.send_error(400, str(exc)[:140])
                    return
            elif path in ("/api/status", "/status", "/api/telemetry"):
                with diag.lock:
                    state = diag.snapshot()
                    trace = list(getattr(diag, 'trace_buffer', ())) if path == "/api/telemetry" else None
                if path == "/api/telemetry":
                    # Native HA REST sensors need no settings/session token.
                    control_decision = state.get('control_decision')
                    profile = state.get('profile')
                    health = state.get('application_health')
                    state = {key: state[key] for key in (
                        "version", "read_only", "physical_outputs", "temperature_source",
                        "water_temperature_c", "updated_at", "status", "meter_w",
                        "requested_boiler_w", "control_state", "comfort")}
                    state['control_decision'] = control_decision
                    state['decision_trace_v2'] = trace
                    if getattr(diag, 'trace_enabled', False):
                        profile = profile or {}
                        state['forecast_diagnostic'] = {
                            'profile': {k:profile.get(k) for k in ('generated_at','daily_pv_diagnostic',
                                       'solar_status','solar_hourly_complete_hours')},
                            'health': {'alarms':[{'id':'A006','state':a.get('state')}
                                      for a in (health or {}).get('alarms',[]) if a.get('id')=='A006']}}
                        sample = diag.pv_actual.snapshot().get('self') or {}
                        state['self_diagnostic'] = {k:sample.get(k) for k in
                            ('observed_at','reason','pv_at','grid_at','sync_delta_seconds','grid_capture','pv_capture')}
                body = json.dumps(state, ensure_ascii=False, allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            else:
                self.send_error(404, "Not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            if path == "/api/archive.csv":
                from urllib.parse import parse_qs
                day = parse_qs(self.path.partition("?")[2]).get("day", ["archive"])[0]
                self.send_header("Content-Disposition",
                                 'attachment; filename="surplus_pv_' + day + '.csv"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Authenticated Ingress session. Only OutputControl can write the DAC.
            path = self.path.split("?", 1)[0]
            if path not in ("/api/output", "/api/heartbeat", "/api/preferences", "/api/cumulative", "/api/simulation/usb"):
                self.send_error(405, "No hardware/HA write operations")
                return
            # HA ingress can remove or rewrite Sec-Fetch-Site and Host,
            # so neither header is reliable proof of same-origin access.
            # The GET /api/status API provides an unpredictable, per-process
            # CSRF token. A browser on a foreign origin cannot read it due to
            # HA ingress authentication and no Access-Control-Allow-Origin.
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                self.send_error(415, "Expected application/json")
                return
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                if content_length < 2 or content_length > 1300:
                    self.send_error(413, "Invalid request size")
                    return
                content = json.loads(self.rfile.read(content_length).decode("utf-8"))
                if not isinstance(content, dict) or not isinstance(content.get("token"), str):
                    self.send_error(400, "Missing session token")
                    return
                if not secrets.compare_digest(content["token"], diag.weather_toggle_token):
                    self.send_error(403, "Invalid or expired session token")
                    return
                if set(content) != {'command', 'token'}:
                    raise ValueError('Expected command and token fields')
                if path == '/api/output':
                    diag.set_output(content['command'])
                elif path == '/api/preferences':
                    diag.set_user_preferences(content['command'])
                elif path == '/api/simulation/usb':
                    if self.path != path or not isinstance(content['command'], str): raise ValueError('Action USB invalide')
                    from .simulation.usb_ui import action
                    action(content['command'])
                elif path == '/api/cumulative':
                    if self.path != path:
                        raise ValueError('Paramètres URL non autorisés')
                    runtime = getattr(diag, "cumul_runtime", None)
                    if runtime is None:
                        raise OSError('Registre indisponible')
                    runtime.set_tariff(content['command'])
                else:
                    diag.set_heartbeat(content['command'])
            except (OSError, sqlite3.Error):
                self.send_error(503, "Operation failed; inspect output state")
                return
            except (ValueError, TypeError, UnicodeError) as exc:
                # Browser clients need the actual validation reason. JSON
                # encoding keeps it data, never markup.
                message = str(exc)[:240] or 'Requête invalide'
                body = json.dumps({'error': message}, ensure_ascii=False).encode('utf-8')
                self.send_response(400)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            LOG.debug("web: " + fmt, *args)

    return Handler


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    LOG.info("Démarrage Surplus PV : restauration des modes sous conditions")
    config_file = Path(os.environ.get("SPV_OPTIONS_FILE", "/data/options.json"))
    options = json.loads(config_file.read_text(encoding="utf-8"))
    token = os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HASSIO_TOKEN") or ""
    client = (AsyncControlInputs(HomeAssistantClient(token),
                                 max_cache_age=max(15, 2 * int(options.get('sample_seconds', 10))),
                                 process_isolation=True)
              if token else None)
    store = None
    try:
        store = HistoryStore(os.environ.get("SPV_HISTORY_DB",
                                           "/data/surplus_pv_history.sqlite3"))
        store.log(datetime.now(timezone.utc), "INFO", "START",
                  "Surplus PV diagnostic started, persistent history active")
    except (OSError, sqlite3.Error) as error:
        LOG.error("Persistent storage unavailable: %s", error)
    backup_store = None
    try:
        candidate = OccurrenceStore(os.environ.get('SPV_BACKUP_DB', '/data/surplus_pv_backup_occurrences.sqlite3'))
        if candidate.initialize(create=True):
            backup_store = candidate
    except (OSError, sqlite3.Error, ValueError) as error:
        LOG.error('Comfort backup store unavailable; backup inhibited: %s', error)
    diag = Diagnostic(options, client, history_store=store, backup_store=backup_store,
                      calibration_path=os.environ.get('SPV_DAC_DB', '/data/surplus_pv_dac.sqlite3'),
                      user_settings_path=os.environ.get("SPV_USER_SETTINGS_FILE",
                                                      "/data/surplus_pv_user_settings.json"))
    diag.start_record_worker()
    stop = diag.shutdown_event
    diag.startup_dac_self_test()
    diag.restore_requested_mode()
    def thermal_loop():
        while not stop.is_set():
            diag.refresh_control_temperature_once()
            stop.wait(1)
    def guard_loop():
        while not stop.is_set():
            try:
                diag.guard_output_once()
            except OSError:
                LOG.error('DAC stop failure; physical output unknown')
            stop.wait(0.25)
    thermal_worker = Thread(target=thermal_loop, daemon=True)
    guard_worker = Thread(target=guard_loop, daemon=True)
    heartbeat_worker = Thread(target=diag.heartbeat.run, args=(stop,), daemon=True)
    thermal_worker.start()
    guard_worker.start()
    heartbeat_worker.start()
    worker = Thread(target=diag.loop, args=(stop,), daemon=True)
    worker.start()
    profile_worker = Thread(target=diag.profile_loop, args=(stop,), daemon=True)
    profile_worker.start()
    def pv_loop():
        while not stop.is_set():
            diag.poll_pv_once()
            stop.wait(diag.options['pv_actual_sample_seconds'])
    pv_worker = Thread(target=pv_loop, daemon=True)
    pv_worker.start()
    boiler_worker = Thread(target=diag.boiler_energy_loop, args=(stop,),
                           daemon=True, name='spv-boiler-energy')
    archive_worker = Thread(target=diag.energy_archive_loop, args=(stop,),
                            daemon=True, name='spv-energy-archives')
    boiler_worker.start()
    archive_worker.start()
    # Independent display-only counter; failure cannot block startup or actuation.
    try:
        from .surplus_cumul.runtime import CumulativeRuntime
        if diag.boiler_energy is not None:
            source = diag.boiler_energy.path
            cumul_path = os.environ.get("SPV_CUMUL_DB", str(source.with_name("surplus_pv_cumul.sqlite3")))
            diag.cumul_runtime = CumulativeRuntime(source, cumul_path, stop)
            diag.cumul_runtime.start()
    except Exception:
        LOG.warning("Cumul des économies indisponible; régulation inchangée")
    if grid_indices_enabled(diag.options) and client is not None:
        def grid_index_loop():
            while not stop.is_set():
                diag.poll_grid_indices()
                stop.wait(diag.options['pv_actual_sample_seconds'])
        Thread(target=grid_index_loop, daemon=True, name='spv-grid-indices').start()
    # The watchdog autostart setting also applies to ARRET / no saved mode.
    # Physical-mode restoration starts it separately after its zero checks.
    diag.autostart_idle_heartbeat()
    server = ThreadingHTTPServer(("0.0.0.0", 8099), handler_factory(diag))
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        stop.set()
        if isinstance(client, AsyncControlInputs):
            client.close()
        server.server_close()
        try:
            diag.heartbeat.stop()
        except OSError:
            LOG.error('Heartbeat GPIO stop failed; physical level unknown')
        try:
            diag.output.close()
        except OSError:
            LOG.error('Shutdown DAC zero failed; independent isolation required')
        thermal_worker.join(timeout=2)
        guard_worker.join(timeout=2)
        heartbeat_worker.join(timeout=2)
        if diag.calibration is not None:
            diag.calibration.close()
        worker.join(timeout=5)
        profile_worker.join(timeout=5)
        pv_worker.join(timeout=15)
        boiler_worker.join(timeout=5)
        archive_worker.join(timeout=5)
        if (store is not None and not worker.is_alive() and not archive_worker.is_alive()
                and diag.stop_record_worker()):
            store.close()
        elif store is not None:
            LOG.error('Control or telemetry worker still blocked at shutdown; database left open')


if __name__ == "__main__":
    main()

