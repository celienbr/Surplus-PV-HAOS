"""Time-aligned estimates for visual energy bars only, never a ledger input."""
from math import isfinite


def energy(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value >= 0)


def indicative_display(pv_daily, export_observed, requested, *,
                       request_seconds=0, grid_seconds=0, elapsed_seconds=0,
                       topology_verified=False, intervals=None):
    """Never interpolate a missing value or silently treat it as zero."""
    seconds = intervals.get('seconds') if intervals is not None else None
    if not topology_verified:
        interval_status, seconds = 'TOPOLOGY_UNCONFIRMED', 0.
    elif intervals is None:
        interval_status = 'HISTORY_READ_ERROR'
    else:
        interval_status = intervals.get('status', 'COVERED' if energy(seconds) and seconds > 0
                                        else 'NO_COMMON_INTERVALS')
    result = {'interval_status': interval_status,
              'interval_seconds': float(seconds) if energy(seconds) else None,
              'kind': 'indicative_interval_estimate',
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
    if pv is None:
        result['interval_pv_split_status'] = 'PV_TOTAL_UNAVAILABLE'
        return result
    # Export may include metering noise, a different perimeter, or stale PV.
    # Do not invent negative residuals; flag mismatched observations to the UI.
    result['export_exceeds_pv'] = exported is not None and exported > pv + 0.001
    if exported is not None and not result['export_exceeds_pv']:
        result['export_shown_kwh'] = min(exported, pv)
    # Never assign a daily PV ceiling to the boiler. Only a common-window
    # estimate may be displayed, with an explicitly unknown remainder.
    if not topology_verified or not intervals or not energy(intervals.get('seconds')) or intervals['seconds'] <= 0:
        return result
    keys = ('boiler_pv', 'boiler_grid', 'other_pv', 'injection')
    if not all(energy(intervals.get(key)) for key in keys):
        return result
    solar, network, other, injection = (intervals[key] for key in keys)
    if boiler is not None and solar + network <= boiler:
        result.update(interval_boiler_pv_kwh=solar, interval_boiler_grid_kwh=network,
                      interval_boiler_unknown_kwh=max(0., boiler-solar-network))
    if solar + other + injection <= pv:
        result.update(interval_pv_boiler_kwh=solar, interval_pv_house_kwh=other,
                      interval_pv_injection_kwh=injection,
                      interval_pv_unknown_kwh=max(0., pv-solar-other-injection))
    else:
        result['interval_pv_split_status'] = 'INTERVAL_PARTS_EXCEED_PV_TOTAL'
    return result
