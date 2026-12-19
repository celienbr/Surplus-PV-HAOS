"""Single writer for the real GP8600; mode changes clear old setpoints."""
from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock
from time import monotonic, monotonic_ns
from math import isfinite
from collections import deque
from .backup_duration import BackupDuration

from .gp8600 import number
from .boiler_temperature import valid_boiler_temperature

# Recheck an unchanged AUTO command on a fresh valid control observation.
# This is not a measurement of the output and never applies to MANUEL.
AUTO_I2C_RECHECK_NS = 10_000_000_000

class OutputControl:
    def __init__(self, dac, connection="boiler", auto_timeout=60, max_power=6000):
        if connection != "boiler":
            raise ValueError("Only the boiler output is supported")
        self.dac, self.connection = dac, connection
        self.auto_timeout, self.max_power = auto_timeout, max_power
        self.power_curve = None
        self.lock = RLock()
        self.mode = "AUTO"
        self.revision = 0
        self.enabled = False
        self.requested_ma = self.manual_percent = 0.
        self.target_c = None
        self.auto_deadline = None
        self.auto_suspended = False
        self.reason = "Démarrage sans commande ; état physique inconnu"
        self.auto_power_w = 0.
        self.temperature = None
        self.ceiling = 70.
        self.max_age = 60.
        self.error = None
        self.last_i2c = None
        self.i2c_writes = 0
        self.i2c_avoided = 0
        self.energy_command = None
        self._backup_command_events = deque(maxlen=4096)
        self._backup_permit = None
        self._backup_used = False
        self._backup_forbidden = False

    def _initialize(self):
        self.energy_command = None
        start = monotonic_ns()
        try:
            self.dac.initialize()
            self._record_backup_command(0.)
            self.error = None
            self.last_i2c = {'start_ns': start, 'end_ns': monotonic_ns(), 'result': 'ACK'}
        except OSError as exc:
            self._record_backup_command(None)
            self.error = str(exc)[:160]
            self.last_i2c = {'start_ns': start, 'end_ns': monotonic_ns(), 'result': 'ERROR'}
            self.reason = "I²C indisponible ; sortie physique inconnue"

    def _clear(self, reason):
        self._backup_permit = None
        self.revision += 1
        self.mode, self.enabled = "AUTO", False
        self.requested_ma = self.manual_percent = self.auto_power_w = 0.
        self.target_c = None
        self.auto_deadline = None
        self.auto_suspended = False
        self.reason = reason

    def _write(self, ma):
        start = monotonic_ns()
        self.i2c_writes += 1
        try:
            self.dac.set_current(ma)
        except OSError as exc:
            self._record_backup_command(None)
            self.energy_command = None
            self.last_i2c = {'start_ns': start, 'end_ns': monotonic_ns(), 'result': 'ERROR'}
            if self.mode == 'AUTO_REEL':
                # Retain operator intent while no output is trusted. Recovery
                # must reinitialize at zero and wait for a new meter report.
                self.revision += 1
                self.enabled = False
                self.auto_suspended = True
                self.auto_power_w = self.requested_ma = 0.
                self.auto_deadline = None
                self.reason = 'Erreur DAC ; AUTO inhibé, sortie physique inconnue'
            else:
                self._clear("Erreur DAC ; récupération à zéro en attente")
            self.error = str(exc)[:160]
            raise
        self.last_i2c = {'start_ns': start, 'end_ns': monotonic_ns(), 'result': 'ACK'}
        self._record_backup_command(ma)
        if self.energy_command is None or self.energy_command[0] != ma:
            self.energy_command = ma, datetime.now(timezone.utc)

    def energy_estimate(self, max_age, *, explain=False):
        with self.lock:
            state = self.snapshot()
            dac = state['dac']
            curve = self.power_curve
            def unavailable(reason):
                return (None, reason) if explain else None
            if self.energy_command is None:
                return unavailable('DAC_NO_CONFIRMED_COMMAND')
            if self.error:
                return unavailable('DAC_ERROR')
            if self.auto_suspended:
                return unavailable('DAC_AUTO_SUSPENDED')
            if self.mode not in ('AUTO_REEL', 'MANUEL_REEL') or not self.enabled:
                return unavailable('DAC_OUTPUT_NOT_ENABLED')
            if not dac['ready'] or dac['driver'] != 'gp8600':
                return unavailable('DAC_NOT_READY_OR_UNSUPPORTED')
            if curve is None or not curve.validated:
                return unavailable('DAC_CURVE_NOT_CONFIRMED')
            if state['last_ack_age_s'] is None or state['last_ack_age_s'] > max_age:
                return unavailable('DAC_ACK_ABSENT_OR_STALE')
            ma, changed_at = self.energy_command
            if ma != self.requested_ma or ma != dac.get('last_acknowledged_ma'):
                return unavailable('DAC_ACK_COMMAND_MISMATCH')
            watts = curve.power_for_current(ma)
            if watts is None:
                return unavailable('DAC_CURVE_OUTSIDE_RANGE')
            result = watts, changed_at, 'estimated', (self.revision, changed_at)
            return (result, None) if explain else result

    def _temperature_ok(self, now):
        t = self.temperature
        return valid_boiler_temperature(t, now, self.max_age)

    def _record_backup_command(self, ma):
        # ACK records a command, not measured current or delivered energy.
        curve = self.power_curve
        signature = (tuple(curve.points), curve.validated) if curve is not None else None
        self._backup_command_events.append((datetime.now(timezone.utc), monotonic(), ma, signature))

    def _backup_command_energy_since(self, observed_at, now, tick):
        """Return estimated commanded kWh, or None on any missing evidence."""
        if observed_at is None or observed_at.tzinfo is None or now.tzinfo is None or observed_at > now:
            return None
        events = list(self._backup_command_events)
        preceding = [i for i, event in enumerate(events) if event[0] <= observed_at]
        if not preceding:
            return None
        events = events[preceding[-1]:]
        baseline_wall, baseline_tick, _, _ = events[0]
        if not isfinite(tick) or tick < baseline_tick or abs((now-baseline_wall).total_seconds()-(tick-baseline_tick)) > 1:
            return None
        total = 0.0
        cursor = observed_at
        previous_tick = baseline_tick
        for index, (wall, event_tick, ma, signature) in enumerate(events):
            if (not isfinite(event_tick) or event_tick < previous_tick or wall > now or
                    abs((wall-baseline_wall).total_seconds()-(event_tick-baseline_tick)) > 1 or ma is None):
                return None
            previous_tick = event_tick
            interval_end = events[index+1][0] if index+1 < len(events) else now
            interval_start = max(cursor, wall)
            if interval_end < interval_start:
                return None
            if ma == 0:
                watts = 0.0
            else:
                curve = self.power_curve
                if curve is None or signature != (tuple(curve.points), curve.validated) or not curve.validated:
                    return None
                watts = curve.power_for_current(ma)
                if watts is None or not isfinite(watts) or watts < 0 or watts > self.max_power:
                    return None
            total += watts * (interval_end-interval_start).total_seconds()/3600000
            cursor = interval_end
        return total

    def _admit_backup(self, *, revision, budget_kwh, window_remaining_s, observed_at):
        """Internal only. Caller must persist occurrence and qualify the outage."""
        with self.lock:
            # Diagnostic only: retain values from the existing short-circuit
            # checks, without a second DAC snapshot or a hardware operation.
            unobserved = object()
            zero_request = zero_ack = unobserved
            if (self._backup_used or self._backup_forbidden or self.mode != 'AUTO_REEL' or self.revision != revision
                    or self.temperature is not None or self.error or not self.dac.ready
                    or not self.power_curve or not self.power_curve.validated
                    or (zero_request := self.requested_ma) != 0
                    or (zero_ack := self.dac.snapshot().get('last_acknowledged_ma')) != 0):
                error = ValueError('Secours indisponible')
                error.rescue_stage = ('OUTPUT_PREREQUISITE' if zero_request is unobserved else
                    'ZERO_COMMAND_PENDING' if zero_request != 0 else
                    'ZERO_ACK_UNKNOWN' if zero_ack is None or zero_ack is unobserved else 'ZERO_ACK_PENDING')
                raise error
            tick = monotonic()
            deducted = self._backup_command_energy_since(observed_at,datetime.now(timezone.utc),tick)
            if deducted is None:
                raise ValueError('Historique des commandes incomplet')
            remaining = max(0.0, budget_kwh-deducted)
            if remaining <= 0:
                raise ValueError('Budget théorique épuisé')
            permit = BackupDuration(remaining, monotonic_now=tick,
                                    window_remaining_s=window_remaining_s)
            permit.remaining_budget_kwh = remaining
            permit.pre_admission_estimate_kwh = deducted
            self._backup_used = True
            self._backup_permit = permit
            return permit

    def _invalidate_backup(self):
        with self.lock:
            if self._backup_permit is not None:
                self._backup_permit.stopped = True
                self._backup_permit = None
                self._suspend_auto('Secours interrompu')

    def observe_temperature(self, measurement, ceiling, max_age, now=None):
        now = now or datetime.now(timezone.utc)
        with self.lock:
            valid = valid_boiler_temperature(measurement, now, max_age)
            safe_outage = (measurement is None or
                (isinstance(measurement.value, (int, float)) and not isinstance(measurement.value, bool)
                 and isfinite(measurement.value) and 0 <= measurement.value < min(83, ceiling)))
            if measurement is not None:
                if not safe_outage:
                    self._backup_forbidden = True
                elif valid:
                    self._backup_forbidden = False
            if self._backup_permit is not None and (valid or not safe_outage):
                self._invalidate_backup()
            self.temperature, self.ceiling, self.max_age = measurement if valid else None, ceiling, max_age
            if self.mode == "AUTO_REEL":
                if (not self._temperature_ok(now) or self.temperature.value >= ceiling) and not (
                        self._backup_permit is not None and safe_outage and self._backup_permit.check(monotonic())):
                    self._suspend_auto("Chauffe suspendue : température indisponible ou plafond atteint")
            elif self.mode == "MANUEL_REEL":
                if not self._temperature_ok(now):
                    self._stop("Température invalide ou périmée ; retour ARRÊT")
                elif self.temperature.value >= min(self.target_c, ceiling):
                    # A successful explicit zero precedes the MANUEL transition.
                    zero_possible = self.dac.ready
                    self._stop("Consigne thermique atteinte ; MANUEL terminé")
                    return bool(zero_possible)
            return False

    def check_freshness(self, now=None):
        with self.lock:
            if self._backup_permit is not None and not self._backup_permit.check(monotonic()):
                self._invalidate_backup()
            if self.mode == "AUTO_REEL" and not self._temperature_ok(now or datetime.now(timezone.utc)) and self._backup_permit is None:
                self._suspend_auto("Chauffe suspendue : température périmée")
            elif self.mode == "MANUEL_REEL" and not self._temperature_ok(now or datetime.now(timezone.utc)):
                self._stop("Température périmée ; retour ARRÊT")
            elif self.mode == "AUTO_REEL" and self.auto_deadline is not None and monotonic() > self.auto_deadline:
                self._suspend_auto("Chauffe suspendue : calcul AUTO périmé")

    def inhibit_unready_dac(self):
        """Fail closed when a physical mode loses the initialized DAC."""
        with self.lock:
            if self.mode not in ('AUTO_REEL', 'MANUEL_REEL') or self.dac.ready:
                return False
            if self.mode == 'AUTO_REEL':
                self._suspend_auto('DAC non prêt ; sortie physique inconnue')
            else:
                self._clear('DAC non prêt ; sortie physique inconnue')
            self.error = 'DAC non prêt ; commande inhibée'
            return True

    def probe_zero(self):
        """Reopen I²C and perform only the driver's zero initialization."""
        with self.lock:
            self._clear("Vérification I²C à zéro ; commande suspendue")
            self._initialize()
            self.dac.close()
            if self.error:
                raise OSError(self.error)

    def _suspend_auto(self, reason):
        if self._backup_permit is not None:
            self._backup_permit.stopped = True
            self._backup_permit = None
        if not self.auto_suspended:
            self.revision += 1
            self.auto_suspended = True
            self.enabled = False
            self.auto_power_w = self.requested_ma = 0.
            self.auto_deadline = None
            self.reason = reason
            if self.dac.ready:
                self._write(0)

    def _stop(self, reason):
        self._clear(reason)
        if self.dac.ready:
            try:
                self._write(0)
            finally:
                self.dac.close()

    def prepare_heartbeat(self):
        """Explicit GPIO activation must first clear any retained DAC command.

        An I2C acknowledgement does not prove current or electrical inhibition.
        """
        with self.lock:
            self._stop("Initialisation avant battement ; état physique à vérifier")
            self._initialize()
            if self.error:
                raise OSError(self.error)
            self.dac.close()

    def validate_mode(self, data, now):
        """Validate a mode selection before changing output or preferences."""
        if set(data) - {"action", "mode", "target_c", "confirmed"}:
            raise ValueError("Unexpected mode fields")
        mode = data.get("mode")
        if mode not in ("AUTO", "AUTO_REEL", "MANUEL_REEL"):
            raise ValueError("Unknown output mode")
        if mode in ("AUTO_REEL", "MANUEL_REEL") and data.get("confirmed") is not True:
            raise ValueError("Confirmer explicitement la commande physique sur installation")
        if mode == "MANUEL_REEL":
            target = number(data.get("target_c", self.ceiling), 30, self.ceiling)
            if not self._temperature_ok(now):
                raise ValueError("Une température valide est requise")
            return target
        if mode == "AUTO_REEL":
            if not self._temperature_ok(now) or self.temperature.value >= self.ceiling:
                raise ValueError("Température réelle valide sous le plafond requise")
            if self.power_curve is None or not self.power_curve.validated:
                raise ValueError("Courbe puissance/courant mesurée et validée requise")
        return None

    def command(self, data, now=None):
        """Serialized, synchronous write. Never enqueue an old slider command."""
        now = now or datetime.now(timezone.utc)
        with self.lock:
            action = data.get("action")
            if action == "mode":
                mode = data.get("mode")
                target = self.validate_mode(data, now)
                if mode == "MANUEL_REEL" and self.temperature.value >= target:
                    self._stop("Consigne déjà atteinte ; chauffe suspendue")
                    return
                self._stop("Changement de mode ; anciennes consignes supprimées")
                if mode in ("AUTO_REEL", "MANUEL_REEL"):
                    self._initialize()
                if mode != "AUTO" and not self.dac.ready:
                    raise OSError("Récupération I²C à zéro requise")
                self.mode, self.target_c = mode, target
                if mode == "AUTO_REEL":
                    self.auto_deadline = monotonic() + self.auto_timeout
                self.reason = "Mode " + mode
                # MANUEL starts with no heat request. The slider is a separate command.
            elif action == "manual":
                if set(data) != {"action", "percent"} or self.mode != "MANUEL_REEL":
                    raise ValueError("MANUEL requis")
                percent = number(data["percent"], 0, 100)
                if not self._temperature_ok(now) or self.temperature.value >= min(self.target_c, self.ceiling):
                    self._stop("Protection thermique ; retour ARRÊT")
                    raise ValueError("Température invalide ou cible atteinte")
                ma = 0 if percent == 0 else 4 + 16 * percent / 100
                self._write(ma)
                self.manual_percent, self.requested_ma = percent, ma
                self.enabled = True
                self.revision += 1
            elif action == "stop":
                if set(data) != {"action"}:
                    raise ValueError("Unexpected stop fields")
                self._stop("Arrêt demandé ; état physique à vérifier")
            elif action == "recover":
                if set(data) - {"action", "confirmed"}:
                    raise ValueError("Unexpected recovery fields")
                if data.get("confirmed") is not True:
                    raise ValueError("Confirmer la récupération à zéro")
                self._clear("Récupération explicite à zéro ; ARRÊT")
                self._initialize()
                if self.error:
                    raise OSError(self.error)
                self.dac.close()
            else:
                raise ValueError("Unknown control action")

    def observe_auto(self, power_w, revision, healthy=True, new_sample=True, now=None, *, backup_permit=None):
        with self.lock:
            if backup_permit is not None and backup_permit is self._backup_permit and (
                    self.mode != "AUTO_REEL" or self.revision != revision):
                self._invalidate_backup()
                return
            if self.mode == "AUTO_REEL" and self.revision == revision:
                now = now or datetime.now(timezone.utc)
                backup = (backup_permit is not None and backup_permit is self._backup_permit
                          and backup_permit.check(monotonic()))
                invalid_thermal = (not backup and
                    (not self._temperature_ok(now) or self.temperature.value >= self.ceiling))
                if backup_permit is not None and not backup:
                    if backup_permit is self._backup_permit:
                        self._invalidate_backup()
                    return
                if not healthy or invalid_thermal:
                    self._suspend_auto("Chauffe suspendue : données invalides")
                    return
                if self.auto_suspended and not new_sample:
                    return
                if not self.dac.ready:
                    return
                try:
                    power_w = number(power_w, 0, self.max_power)
                except ValueError:
                    self._stop("Consigne AUTO invalide ; réarmement explicite nécessaire")
                    raise
                ma = 0 if power_w == 0 else self.power_curve.current_for_power(power_w)
                # Re-send only a freshly calculated, authorized AUTO command.
                # This bounds the time a disconnected device can remain
                # undetected while the request is constant. Never replay a
                # stored command without a new measurement or in MANUEL.
                ack = self.last_i2c or {}
                age_ns = monotonic_ns() - ack.get('end_ns', 0)
                recheck = (new_sample and (ack.get('result') != 'ACK' or
                           age_ns < 0 or age_ns >= AUTO_I2C_RECHECK_NS))
                sent = ma != self.requested_ma or recheck
                if sent:
                    try:
                        self._write(ma)
                    except OSError as exc:
                        exc.i2c_timing = dict(self.last_i2c)
                        raise
                else:
                    self.i2c_avoided += 1
                self.auto_power_w, self.requested_ma = power_w, ma
                if self.auto_suspended:
                    self.reason = 'AUTO actif : mesures valides'
                self.auto_suspended = False
                self.enabled = power_w > 0
                self.auto_deadline = monotonic() + self.auto_timeout
                if backup and not backup_permit.check(monotonic()):
                    self._invalidate_backup()
                return dict(self.last_i2c) if sent else None

    def confirm_fallback_zero(self, now=None):
        """Confirm a bounded zero request after a failed AUTO calculation.

        This is a software/I²C acknowledgement, not proof of output current.
        It never permits heat or changes mode and retains the thermal gate.
        """
        with self.lock:
            if self.mode != 'AUTO_REEL' or not self.dac.ready or not self._temperature_ok(now or datetime.now(timezone.utc)):
                raise ValueError('Repli zéro non vérifiable')
            already_suspended = self.auto_suspended
            self._suspend_auto('Calcul indisponible : repli à zéro, confort non garanti')
            if already_suspended:
                self._write(0)
            if self.enabled or self.requested_ma != 0 or self.auto_power_w != 0:
                raise ValueError('Repli zéro incohérent')
            self.reason = 'Calcul indisponible : repli à zéro, confort non garanti'

    def snapshot(self):
        with self.lock:
            i2c = self.last_i2c or {}
            age = (monotonic_ns() - i2c['end_ns']) / 1e9 if i2c.get('result') == 'ACK' else None
            if age is not None and age < 0:
                age = None
            return {"mode": self.mode, "revision": self.revision,
                    "enabled": self.enabled, "requested_ma": self.requested_ma, "max_power_w": self.max_power,
                    "manual_percent": self.manual_percent, "target_c": self.target_c,
                    "heat_requested": ((self.mode == "MANUEL_REEL" and self.manual_percent > 0)
                                       or (self.mode == "AUTO_REEL" and self.auto_power_w > 0)) and self.enabled,
                    "auto_requested_power_w": self.auto_power_w, "auto_physical_enabled": self.mode == "AUTO_REEL",
                    "auto_suspended": self.auto_suspended,
                    "last_i2c": self.last_i2c, "last_ack_age_s": age, "i2c_writes": self.i2c_writes,
                    "i2c_avoided": self.i2c_avoided,
                    "power_mapping": "MESURES_VALIDEES" if self.power_curve and self.power_curve.validated else "NON_CONFIGUREE",
                    "connection": self.connection, "reason": self.reason, "error": self.error,
                    "k2_commanded": False, "power_calibrated": bool(self.power_curve and self.power_curve.validated),
                    "temperature_c": self.temperature.value if self.temperature else None,
                    "temperature_at": self.temperature.measured_at.isoformat() if self.temperature else None,
                    "thermal_ceiling_c": self.ceiling,
                    "dac": self.dac.snapshot()}

    def close(self):
        with self.lock:
            try:
                self._stop("Arrêt de l'application")
            finally:
                self.dac.close()
