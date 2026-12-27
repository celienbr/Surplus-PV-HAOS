"""Pure, display-only model for the comparable LIVE #115 PV bar.

No I/O. Legacy and frozen snapshots continue on their existing rendering path.
"""
from datetime import datetime
from math import isfinite
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Zurich')


def _number(x):
    return type(x) in (int, float) and isfinite(x) and x >= 0


def _time(x):
    if not isinstance(x, str):
        return None
    try:
        value = datetime.fromisoformat(x.replace('Z', '+00:00'))
        return value.timestamp() if value.tzinfo is not None and value.utcoffset() is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def _comparable(data):
    if type(data) is not dict or data.get('pv_home_estimated_schema') != 1:
        return None
    def obj(x):
        return x if type(x) is dict else {}
    total = obj(data.get('boiler_total'))
    candidate = data.get('estimated_boiler_attribution')
    if candidate is not None and type(candidate) is not dict:
        return None
    share = obj(candidate if candidate is not None else data.get('boiler_attribution'))
    site, index = obj(data.get('site_pv')), obj(data.get('counter_pv'))
    identity = obj(data.get('pv_home_estimated_identity'))
    production, solar = data.get('production_kwh'), share.get('boiler_kwh')
    numbers = [total.get('kwh'), total.get('seconds'), share.get('total_kwh'),
               share.get('seconds'), solar, share.get('grid_kwh'), share.get('unknown_kwh')]
    if not (identity.get('topology_confirmed') is True and share.get('estimated_origin') is True
            and share.get('subset_of_boiler_total') is True and _number(production)
            and all(_number(n) for n in numbers)):
        return None
    if not (share['seconds'] <= total['seconds'] + 1e-6
            and abs(solar + share['grid_kwh'] + share['unknown_kwh'] - share['total_kwh']) < 1e-6
            and share['total_kwh'] <= total['kwh'] + 1e-6):
        return None
    start, cutoff, boiler_end, share_end, production_end, bound_start, bound_cutoff = [
        _time(x) for x in (total.get('period_start'), total.get('cutoff'), total.get('through'),
                           share.get('through'), data.get('production_through'),
                           identity.get('period_start'), identity.get('cutoff'))]
    if any(x is None for x in (start, cutoff, boiler_end, share_end, production_end, bound_start, bound_cutoff)):
        return None
    day = datetime.fromtimestamp(cutoff, ZONE).date().isoformat()
    if not (identity.get('day') == day and start == bound_start and cutoff == bound_cutoff
            and 0 < cutoff - start <= 90000
            and all(start <= x <= cutoff for x in (boiler_end, share_end, production_end))):
        return None
    tolerance = max(.1, .05 * production)
    index_end = _time(index.get('through'))
    ip, ie, seconds = index.get('production_kwh'), index.get('export_kwh'), index.get('seconds')
    good_index = (all(_number(x) for x in (ip, ie, seconds))
                  and ie <= ip and 0 < seconds <= 90000 and index_end is not None
                  and start < index_end <= cutoff and abs(index_end - start - seconds) < .01
                  and ie <= production and abs(ip - production) <= tolerance + 1e-9)
    ss, se, sd = site.get('self_kwh'), site.get('export_kwh'), site.get('seconds')
    good_site = (all(_number(x) for x in (ss, se, sd)) and 0 < sd <= 90000
                 and se <= production and abs(ss + se - production) <= tolerance + 1e-9)
    select_site = good_site and (not good_index or abs(ss+se-production) < abs(ip-production))
    if select_site:
        own, exported, source = ss, se, 'SITE'
    elif good_index:
        own, exported, source = ip-ie, ie, 'INDEX'
    else:
        return None
    return {
        'schema': 1, 'source': source, 'day': day, 'cutoff': identity['cutoff'],
        'period_start': identity['period_start'], 'status': 'LIVE',
        'production_kwh': production, 'self_kwh': own, 'export_kwh': exported,
        'boiler_kwh': solar if solar <= own else None,
        'boiler_separate_kwh': solar if solar > own else None,
        'other_kwh': own-solar if solar <= own else None,
        'coverage_gap_kwh': abs(own+exported-production),
        'coverage_seconds': sd if select_site else seconds,
        'production_age_seconds': cutoff-production_end,
        'coverage_status': 'PARTIAL_ESTIMATED',
        'reason': 'BOILER_EXCEEDS_SELF' if solar > own else 'COMPATIBLE_ESTIMATE',
        'coverage_tolerance_kwh': tolerance,
        'exact_window': bool(source == 'INDEX' and boiler_end <= index_end and share_end <= index_end),
        'production_through': data.get('production_through'),
    }


def model(data, *, status='LIVE', captured_at=None, expected_day=None):
    """Project the displayed PV bar; return None without a verified identity."""
    if type(data) is not dict or data.get('pv_home_estimated_schema') != 1:
        return None
    identity = data.get('pv_home_estimated_identity')
    if type(identity) is not dict or status not in ('LIVE', 'FROZEN'):
        return None
    start, cutoff = _time(identity.get('period_start')), _time(identity.get('cutoff'))
    if start is None or cutoff is None or not 0 < cutoff-start <= 90000:
        return None
    day = datetime.fromtimestamp(cutoff, ZONE).date().isoformat()
    if identity.get('day') != day or (expected_day is not None and expected_day != day):
        return None
    if status == 'FROZEN' and (_time(captured_at) is None or _time(captured_at) != cutoff):
        return None
    comparable = _comparable(data)
    if comparable is not None:
        comparable['status'] = status
        comparable['unattributed_kwh'] = (comparable['self_kwh']
            if comparable['boiler_separate_kwh'] is not None else None)
        return comparable
    def obj(x):
        return x if type(x) is dict else {}
    total = data.get('boiler_total')
    if type(total) is not dict:
        return None  # historical renderer uses a different algorithm
    candidate = data.get('estimated_boiler_attribution')
    if candidate is not None and type(candidate) is not dict:
        return None
    allocation = candidate if candidate is not None else data.get('boiler_attribution')
    if allocation is not None and type(allocation) is not dict:
        return None
    share = obj(allocation)
    site, index = obj(data.get('site_pv')), obj(data.get('counter_pv'))
    solar = share.get('boiler_kwh')
    if not _number(solar):
        solar = None
    ip, ie, iseconds = index.get('production_kwh'), index.get('export_kwh'), index.get('seconds')
    ss, se, sseconds = site.get('self_kwh'), site.get('export_kwh'), site.get('seconds')
    index_present = (all(_number(x) for x in (ip, ie, iseconds))
                     and ie <= ip and iseconds > 0)
    by_index = index_present and (not _number(sseconds) or sseconds <= iseconds)
    valid_site = all(_number(x) for x in (ss,se,sseconds)) and sseconds > 0
    other = share.get('other_kwh')
    other = other if _number(other) else None
    export = share.get('export_kwh')
    export = export if _number(export) else None
    boiler_only = bool(share.get('boiler_only_export'))
    if by_index:
        own, exported, source, duration = ip-ie, ie, 'INDEX_FALLBACK', iseconds
    elif valid_site:
        own, exported, source, duration = ss, se, 'SITE_FALLBACK', sseconds
    elif allocation is not None and not boiler_only:
        own = solar+other if solar is not None and other is not None else None
        exported, source, duration = export, 'ATTRIBUTION', share.get('seconds')
    else:
        own, exported, source, duration = None, None, 'UNAVAILABLE', None
    separated = (by_index or valid_site or boiler_only) and solar is not None
    bar_solar = None if separated else solar
    bar_other = other if source == 'ATTRIBUTION' else None
    unattributed = own if by_index or valid_site or boiler_only else None
    production = data.get('production_kwh')
    production = production if _number(production) else None
    through = data.get('production_through')
    through_at = _time(through)
    if through_at is None or not start <= through_at <= cutoff:
        through, through_at = None, None
    return {
        'schema':1, 'status':status, 'day':day, 'period_start':identity['period_start'],
        'cutoff':identity['cutoff'], 'source':source,
        'coverage_status':'PARTIAL' if _number(own) and _number(exported) else 'UNAVAILABLE',
        'reason':'SEPARATE_BOILER' if separated else ('INCOMPATIBLE_COVERAGE' if source != 'UNAVAILABLE' else 'DATA_UNAVAILABLE'),
        'production_kwh':production, 'self_kwh':own, 'export_kwh':exported,
        'boiler_kwh':bar_solar, 'boiler_separate_kwh':solar if separated else None,
        'other_kwh':bar_other, 'unattributed_kwh':unattributed,
        'coverage_gap_kwh':abs(own+exported-production) if all(_number(x) for x in (own,exported,production)) else None,
        'coverage_tolerance_kwh':max(.1,.05*production) if production is not None else None,
        'coverage_seconds':duration if _number(duration) else None,
        'production_through':through,
        'production_age_seconds':cutoff-through_at if through_at is not None else None,
        'exact_window':False,
    }


def decorate_snapshot(snapshot):
    """Attach a derived view to a copy; the immutable source remains untouched."""
    if type(snapshot) is not dict or type(snapshot.get('data')) is not dict:
        return snapshot
    try:
        result = model(snapshot['data'], status='FROZEN',
                       captured_at=snapshot.get('captured_at'), expected_day=snapshot.get('day'))
    except Exception:
        return snapshot  # An optional display cannot make an archive unreadable.
    if result is None:
        return snapshot
    return {**snapshot, 'data':{**snapshot['data'], 'pv_home_model':result}}
