"""Bounds and hypotheses for visual energy bars only, never a ledger input.

There is no validated simultaneous boiler energy meter. The *maximum possible*
PV share of logged boiler requests is therefore shown as an upper hypothesis,
NOT actual attribution. Export is integrated on observed grid intervals only.
"""
from math import isfinite


def energy(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value >= 0)


def indicative_display(pv_daily, export_observed, requested, *,
                       request_seconds=0, grid_seconds=0, elapsed_seconds=0,
                       topology_verified=False):
    """Never interpolate a missing value or silently treat it as zero."""
    result = {'kind': 'indicative_upper_hypothesis',
              'pv_daily_kwh': float(pv_daily) if energy(pv_daily) else None,
              'export_observed_kwh': float(export_observed) if energy(export_observed) and grid_seconds > 0 else None,
              'requested_observed_kwh': float(requested) if energy(requested) and request_seconds > 0 else None,
              'requested_covered_seconds': max(0, request_seconds),
              'grid_covered_seconds': max(0, grid_seconds),
              'elapsed_seconds': max(0, elapsed_seconds),
              'pv_to_boiler_upper_kwh': None,
              'boiler_non_pv_hypothesis_kwh': None,
              'pv_other_unattributed_kwh': None,
              'export_shown_kwh': None,
              'export_exceeds_pv': False}
    pv, exported, boiler = (result[key] for key in
                            ('pv_daily_kwh', 'export_observed_kwh', 'requested_observed_kwh'))
    if pv is None or exported is None:
        return result
    # Export may include metering noise, a different perimeter, or stale PV.
    # Do not invent negative residuals; flag mismatched observations to the UI.
    result['export_exceeds_pv'] = exported > pv + 0.001
    if result['export_exceeds_pv']:
        return result
    result['export_shown_kwh'] = min(exported, pv)
    if boiler is None or not topology_verified:
        return result
    potential = max(0.0, pv - exported)
    upper = min(boiler, potential)
    result['pv_to_boiler_upper_kwh'] = upper
    result['boiler_non_pv_hypothesis_kwh'] = boiler - upper
    result['pv_other_unattributed_kwh'] = potential - upper
    return result
