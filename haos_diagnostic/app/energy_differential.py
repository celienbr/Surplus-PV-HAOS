"""Passive two-plateau DAC/load comparison for troubleshooting only.

Never controls outputs and never supplies a value to the energy allocator.
Grid/PV differences include all household loads, so the result is indicative,
not a boiler power measurement or a DAC calibration.
"""
from collections import deque
from datetime import datetime
from math import isfinite


MIN_COMMAND_CHANGE_W = 200
MAX_PLATEAU_GAP_S = 90
MAX_COMPARE_GAP_S = 180
MAX_PLATEAU_LOAD_DRIFT_W = 80
MAX_PLATEAU_PV_DRIFT_W = 150
MAX_BETWEEN_PV_CHANGE_W = 300
MAX_REPORT_SPREAD_S = 30


class PassiveDifferentialDiagnostic:
    def __init__(self):
        self._points = deque(maxlen=8)
        self._baseline = None
        self._last_point_at = None
        self._grid_epoch = None
        self._last_comparison = None
        self._compared_count = 0
        self._point_count = 0
        self._state = 'WAITING_VALID_REPORTS'

    def _reset_comparison_window(self, state):
        self._points.clear()
        self._baseline = None
        self._state = state

    def observe(self, point):
        """Consume a quality-gated, read-only power snapshot.

        Called before the original allocation gate: an impossible absolute
        balance must not hide the data needed to diagnose its cause.
        """
        try:
            at, pv_at = point['at'], point['pv_at']
            if (not isinstance(at, datetime) or at.tzinfo is None or
                    not isinstance(pv_at, datetime) or pv_at.tzinfo is None):
                self._state = 'INVALID_TIMESTAMPS'
                return
            pv = point['pv_w']
            grid = point['grid_w']
            boiler = point['boiler_w']
            spread = point['sync_spread_seconds']
            revision = point['revision']
            epoch = point['grid_epoch']
            if (point['source'] != 'estimated' or not isinstance(revision, tuple)
                    or len(revision) != 2 or not isinstance(epoch, int)
                    or isinstance(epoch, bool)
                    or any(not isinstance(w, (int, float)) or isinstance(w, bool)
                           or not isfinite(w) for w in (pv, grid, boiler, spread))
                    or min(pv, boiler) < 0 or spread < 0
                    or spread > MAX_REPORT_SPREAD_S):
                self._state = 'NON_COMPARABLE_SOURCE'
                return
            total = pv + grid
            if not isfinite(total) or total < 0:
                self._state = 'INVALID_POWER'
                return
        except (KeyError, TypeError, ValueError):
            self._state = 'INVALID_POINT'
            return

        if self._last_point_at is not None:
            gap = (at-self._last_point_at).total_seconds()
            if gap <= 0:
                self._state = 'REPORT_NOT_ADVANCING'
                return
            if self._grid_epoch != epoch or gap > MAX_COMPARE_GAP_S:
                self._reset_comparison_window('NEW_GRID_PERIOD_OR_GAP')
        self._last_point_at = at
        self._grid_epoch = epoch
        self._point_count = min(self._point_count+1, 1000000)
        self._points.append({'at': at, 'pv_at': pv_at, 'pv_w': pv,
                             'load_w': total, 'boiler_w': boiler,
                             'revision': revision, 'spread': spread})
        if len(self._points) < 2:
            self._state = 'WAITING_SECOND_REPORT'
            return
        first, last = self._points[-2], self._points[-1]
        if first['revision'] != last['revision']:
            self._state = 'WAITING_STABLE_PLATEAU'
            return
        if (last['at']-first['at']).total_seconds() > MAX_PLATEAU_GAP_S:
            self._state = 'PLATEAU_REPORTS_TOO_FAR'
            return
        if last['pv_at'] <= first['pv_at']:
            self._state = 'PV_REPORT_NOT_ADVANCING'
            return
        if abs(last['load_w']-first['load_w']) > MAX_PLATEAU_LOAD_DRIFT_W:
            self._state = 'LOAD_NOT_STABLE'
            return
        if abs(last['pv_w']-first['pv_w']) > MAX_PLATEAU_PV_DRIFT_W:
            self._state = 'PV_NOT_STABLE'
            return
        plateau = {
            'at': last['at'], 'start_at': first['at'],
            'revision': last['revision'],
            'commanded_w': (first['boiler_w']+last['boiler_w'])/2,
            'observed_load_w': (first['load_w']+last['load_w'])/2,
            'pv_w': (first['pv_w']+last['pv_w'])/2,
            'spread_s': max(first['spread'], last['spread']),
        }
        if self._baseline is None:
            self._baseline = plateau
            self._state = 'WAITING_COMMAND_CHANGE'
            return
        old = self._baseline
        if old['revision'] == plateau['revision']:
            # Keep a nearby pre-transition baseline during long stable runs.
            self._baseline = plateau
            self._state = 'WAITING_COMMAND_CHANGE'
            return
        seconds = (plateau['at']-old['at']).total_seconds()
        if not 0 < seconds <= MAX_COMPARE_GAP_S:
            self._baseline = plateau
            self._state = 'PLATEAUS_TOO_FAR'
            return
        change = plateau['commanded_w']-old['commanded_w']
        if abs(change) < MIN_COMMAND_CHANGE_W:
            self._state = 'COMMAND_CHANGE_TOO_SMALL'
            return
        if abs(plateau['pv_w']-old['pv_w']) > MAX_BETWEEN_PV_CHANGE_W:
            self._baseline = plateau
            self._state = 'PV_CHANGED_TOO_MUCH'
            return
        observed = plateau['observed_load_w']-old['observed_load_w']
        ratio = observed/change
        self._last_comparison = {
            'before_at': old['at'].isoformat(),
            'after_at': plateau['at'].isoformat(),
            'command_before_w': round(old['commanded_w'], 1),
            'command_after_w': round(plateau['commanded_w'], 1),
            'observed_before_w': round(old['observed_load_w'], 1),
            'observed_after_w': round(plateau['observed_load_w'], 1),
            'command_delta_w': round(change, 1),
            'observed_delta_w': round(observed, 1),
            'residual_w': round(observed-change, 1),
            'observed_to_command_ratio': round(ratio, 3),
            'pv_delta_w': round(plateau['pv_w']-old['pv_w'], 1),
            'max_report_spread_seconds': round(max(old['spread_s'],plateau['spread_s']), 1),
            'method': 'TWO_STABLE_PLATEAUS_INDICATIVE_ONLY',
            'conclusion': ('DIRECTION_OPPOSITE_INCONCLUSIVE' if ratio <= 0 else
                           'OBSERVED_TOTAL_LOAD_DELTA_NOT_BOILER_MEASUREMENT'),
        }
        self._compared_count = min(self._compared_count+1, 1000000)
        self._baseline = plateau
        self._state = 'COMPARISON_AVAILABLE'

    def status(self):
        return {
            'state': self._state,
            'points_observed_since_start': self._point_count,
            'comparisons_since_start': self._compared_count,
            'last_point_at': (self._last_point_at.isoformat()
                              if self._last_point_at is not None else None),
            'last_comparison': (dict(self._last_comparison)
                                if self._last_comparison is not None else None),
            'thresholds': {
                'min_command_change_w': MIN_COMMAND_CHANGE_W,
                'max_plateau_gap_seconds': MAX_PLATEAU_GAP_S,
                'max_comparison_gap_seconds': MAX_COMPARE_GAP_S,
                'max_plateau_load_drift_w': MAX_PLATEAU_LOAD_DRIFT_W,
                'max_plateau_pv_drift_w': MAX_PLATEAU_PV_DRIFT_W,
                'max_between_pv_change_w': MAX_BETWEEN_PV_CHANGE_W,
            },
        }
