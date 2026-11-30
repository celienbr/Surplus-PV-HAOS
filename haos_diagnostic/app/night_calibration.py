"""Supervised, non-resumable night-time DAC/house-import comparison.

The state machine never writes hardware, changes the configured power curve,
or certifies boiler power. Its caller owns the single GP8600 writer and must
implement the stop command for *every* abnormal transition.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
from statistics import mean
from zoneinfo import ZoneInfo


ZURICH = ZoneInfo('Europe/Zurich')
LEVELS = ((10., 5.6), (25., 8.), (50., 12.), (75., 16.), (100., 20.))
SETTLE_SECONDS = 12
MIN_SAMPLE_SPAN_SECONDS = 12
MIN_SAMPLES = 2
MAX_SPREAD_W = 60
MAX_BASELINE_DRIFT_W = 65
MAX_PHASE_SECONDS = 150
MAX_ON_SECONDS = 120
MAX_SESSION_SECONDS = 35 * 60
LEASE_SECONDS = 20


class NightCalibration:
    """Pure sampling state machine. All time limits use monotonic time."""

    def __init__(self):
        self.state = 'IDLE'
        self.reason = 'Aucune séance lancée'
        self.phase = None
        self.index = 0
        self.samples = []
        self.records = []
        self.started_at = None
        self.finished_at = None
        self.started_tick = None
        self.phase_tick = None
        self.phase_wall = None
        self.last_report = None
        self.lease_until = None
        self.before = None
        self.on = None
        self.last_grid_w = None
        self.last_pv_w = None
        self.last_temperature_c = None

    @property
    def active(self):
        return self.state == 'RUNNING'

    @staticmethod
    def is_night(at):
        hour = at.astimezone(ZURICH).hour
        return hour >= 22 or hour < 5

    def begin(self, now, tick):
        if self.active:
            raise ValueError('Une calibration est déjà en cours')
        if not self.is_night(now):
            raise ValueError('Calibration uniquement entre 22 h et 05 h (Europe/Zurich)')
        self.__init__()
        self.state = 'RUNNING'
        self.reason = 'Préparation : consommation de la maison à stabiliser'
        self.started_at = now.isoformat()
        self.started_tick = tick
        self.lease_until = tick + LEASE_SECONDS
        self._enter('OFF_BEFORE', now, tick)

    def keepalive(self, tick):
        if not self.active:
            raise ValueError('Aucune calibration en cours')
        if tick > self.lease_until:
            raise ValueError('Session de surveillance expirée')
        self.lease_until = tick + LEASE_SECONDS

    def _enter(self, phase, now, tick):
        self.phase = phase
        self.phase_wall = now
        self.phase_tick = tick
        self.samples = []
        self.last_report = None
        self.reason = {
            'OFF_BEFORE': 'Mesure maison avant activation',
            'ON': 'Mesure maison avec palier de commande DAC',
            'OFF_AFTER': 'Mesure maison après retour à zéro',
        }[phase]

    def deadline_failure(self, now, tick):
        if not self.active:
            return None
        if tick > self.lease_until:
            return 'Navigateur absent : surveillance expirée ; arrêt demandé'
        if tick - self.started_tick > MAX_SESSION_SECONDS:
            return 'Durée totale maximale atteinte ; arrêt demandé'
        if not self.is_night(now):
            return 'Fin de la plage nocturne ; arrêt demandé'
        maximum = MAX_ON_SECONDS if self.phase == 'ON' else MAX_PHASE_SECONDS
        if tick - self.phase_tick > maximum:
            return 'Délai de mesure dépassé pendant ' + str(self.phase)
        return None

    def abort(self, reason, now):
        if not self.active:
            return False
        self.state = 'ABORTED'
        self.reason = str(reason)[:200]
        self.finished_at = now.isoformat()
        self.phase = None
        return True

    def _ready(self):
        if len(self.samples) < MIN_SAMPLES:
            return False
        if (self.samples[-1][0] - self.samples[0][0]).total_seconds() < MIN_SAMPLE_SPAN_SECONDS:
            return False
        return True

    def accept(self, report_at, grid_w, now, tick):
        """Process a new import report; return ON, OFF, FINISH or None.

        Command transitions are completed by the coordinator via entered().
        A repeated HA timestamp never creates a second sample.
        """
        if not self.active:
            return None
        if (not isinstance(report_at, datetime) or report_at.tzinfo is None
                or not isinstance(grid_w, (float, int)) or isinstance(grid_w, bool)
                or not isfinite(grid_w) or grid_w < 0):
            raise ValueError('Relevé import réseau inexploitable')
        if report_at < self.phase_wall + timedelta(seconds=SETTLE_SECONDS):
            return None
        if self.last_report is not None and report_at <= self.last_report:
            return None
        if (now - report_at).total_seconds() > 45 or report_at > now:
            raise ValueError('Relevé import réseau périmé ou futur')
        self.last_report = report_at
        self.samples.append((report_at, float(grid_w)))
        if len(self.samples) > 8:
            self.samples.pop(0)
        if not self._ready():
            return None
        powers = [sample[1] for sample in self.samples]
        if max(powers) - min(powers) > MAX_SPREAD_W:
            raise ValueError('Consommation de la maison instable pendant ' + self.phase)
        measured = mean(powers)
        if self.phase == 'OFF_BEFORE':
            self.before = measured
            return 'ON'
        if self.phase == 'ON':
            self.on = measured
            return 'OFF'
        if self.phase == 'OFF_AFTER':
            if abs(measured - self.before) > MAX_BASELINE_DRIFT_W:
                raise ValueError('Consommation hors boiler variable : base avant/après différente')
            delta = self.on - (self.before + measured) / 2
            if not isfinite(delta) or delta < 0 or delta > 6000:
                raise ValueError('Variation non attribuable au boiler : résultat hors plage')
            percent, current = LEVELS[self.index]
            self.records.append({
                'percent': percent, 'current_ma': current,
                'baseline_before_w': round(self.before, 1),
                'during_w': round(self.on, 1),
                'baseline_after_w': round(measured, 1),
                'estimated_boiler_w': round(delta, 1),
                'baseline_drift_w': round(measured - self.before, 1),
                'observed_at': now.isoformat(),
            })
            return 'FINISH' if self.index == len(LEVELS) - 1 else 'NEXT'
        raise ValueError('État de calibration inconnu')

    def entered(self, action, now, tick):
        """Acknowledge a completed hardware command (or unchanged zero)."""
        if not self.active:
            return
        if action == 'ON':
            self._enter('ON', now, tick)
        elif action == 'OFF':
            self._enter('OFF_AFTER', now, tick)
        elif action == 'NEXT':
            self.index += 1
            self._enter('OFF_BEFORE', now, tick)
        elif action == 'FINISH':
            self.state = 'COMPLETED'
            self.reason = 'Mesures terminées ; courbe proposée, non validée'
            self.phase = None
            self.finished_at = now.isoformat()
        else:
            raise ValueError('Transition de calibration inconnue')

    def snapshot(self):
        estimates = [row['estimated_boiler_w'] for row in self.records]
        strictly_increasing = (len(estimates) == len(LEVELS)
                               and all(b > a for a, b in zip(estimates, estimates[1:])))
        # 0 W at 4 mA is a *hypothesis*; 0 mA is the tested off command.
        # Neither that point nor a DAC ACK is an independent power measurement.
        proposed = ([[0, 4.0]] + [[row['estimated_boiler_w'], row['current_ma']]
                    for row in self.records]) if strictly_increasing else None
        return {
            'state': self.state, 'reason': self.reason, 'phase': self.phase,
            'level_index': self.index + 1 if self.active else len(self.records),
            'level_count': len(LEVELS), 'levels_percent': [x[0] for x in LEVELS],
            'started_at': self.started_at, 'finished_at': self.finished_at,
            'measurements': list(self.records), 'phase_samples': len(self.samples),
            'last_grid_w': self.last_grid_w, 'last_pv_w': self.last_pv_w,
            'last_temperature_c': self.last_temperature_c,
            'curve_proposal': proposed, 'proposal_usable': strictly_increasing,
            'applied': False, 'validated': False,
            'source': 'Comparaison indirecte import maison OFF/ON/OFF ; autres charges non mesurées',
            'zero_point': '0 W à 4 mA est extrapolé, jamais mesuré',
        }
