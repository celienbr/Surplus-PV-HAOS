"""Read-only gPlugK energy-index corroboration for the daily display."""
from contextlib import closing
from datetime import timedelta, timezone
from math import isfinite
import json
import sqlite3

from .comfort_energy import MAX_GAP, ZONE
from .history_store import parse_time
from .energy_balance import strict_rows
from .interval_display_energy import strict_windows

UTC = timezone.utc
SENSORS = {'grid_import': 'sensor.gplugk_z_ei', 'grid_export': 'sensor.gplugk_z_eo'}
UNITS = {'Wh': 0.001, 'kWh': 1.0}
MAX_W = 100_000
BOUNDARY = timedelta(seconds=MAX_GAP)


def enabled(options):
    # Never combine indices from the default meter with custom Pi/Po entities.
    return (options.get('pv_self_consumption_topology_verified') is True
            and options.get('pi_entity') == 'sensor.gplugk_z_pi'
            and options.get('po_entity') == 'sensor.gplugk_z_po'
            and bool(options.get('pv_actual_energy_today_entity')))


def observation(kind, state, now, unit_override, age_limit):
    """Canonical named indices; absent unit is never silently inferred."""
    entity = SENSORS[kind]
    if not isinstance(state, dict) or state.get('entity_id') != entity:
        return None
    raw = state.get('state')
    if raw in (None, '', 'unavailable', 'unknown'):
        return None
    item = {'kind': kind, 'entity_id': entity, 'observed_at': now.isoformat(),
            'at': None, 'value': None, 'raw_numeric': None, 'anchor': False,
            'status': 'INVALID', 'reason': 'Métadonnées ou index réseau invalides'}
    try:
        at = parse_time(state.get('last_reported') or state.get('last_updated'))
        age = (now - at).total_seconds()
        if age < 0 or age > age_limit:
            return None
        item['at'] = at.isoformat()
        attributes = state.get('attributes', {})
        unit = attributes.get('unit_of_measurement')
        unit_basis = 'HA'
        if unit in (None, ''):
            if unit_override == 'auto':
                return None  # Not configured; do not grow history with invalid reads.
            unit = unit_override
            unit_basis = 'explicit'
        elif unit_override != 'auto' and unit != unit_override:
            return item
        if unit not in UNITS or attributes.get('device_class') not in (None, 'energy'):
            return item
        if isinstance(raw, bool):
            return item
        value = float(raw) * UNITS[unit]
        if not isfinite(value) or not 0 <= value <= 1e9:
            return item
        item.update(value=value, raw_numeric=value, status='OK', anchor=True,
                    reason='Index gPlugK', original_unit=unit, unit_basis=unit_basis)
    except (ValueError, TypeError, AttributeError, OverflowError):
        pass
    return item


def index_probe(kind, state, now, unit_override, age_limit, *, api_result='ok'):
    """Bounded, non-sensitive evidence of why the canonical index was rejected."""
    result={'attempted_at':now.isoformat(),'api_result':api_result,'result':'not_attempted',
            'unit':'absent','unit_basis':'none','device_class':'absent',
            'last_reported':None,'last_updated':None,'timestamp_basis':'none',
            'age_s':None,'stationary_report':None,'persisted':'not_attempted'}
    if api_result!='ok':result['result']=api_result;return result
    if not isinstance(state,dict):result['result']='invalid_response';return result
    if state.get('entity_id')!=SENSORS[kind]:result['result']='entity_mismatch';return result
    attrs=state.get('attributes') if isinstance(state.get('attributes'),dict) else {}
    unit=attrs.get('unit_of_measurement');device=attrs.get('device_class')
    result['unit']=unit if isinstance(unit,str) and unit in UNITS else 'absent' if unit in (None,'') else 'other'
    result['unit_basis']='HA' if unit not in (None,'') else 'explicit' if unit_override in UNITS else 'none'
    result['device_class']='energy' if device=='energy' else 'absent' if device in (None,'') else 'other'
    times={}
    for key in ('last_reported','last_updated'):
        raw=state.get(key)
        try:
            parsed=parse_time(raw) if raw else None
            if parsed is not None and parsed.tzinfo is not None:
                times[key]=parsed;result[key]=parsed.isoformat()
        except (ValueError,TypeError,OverflowError,AttributeError):pass
    selected='last_reported' if state.get('last_reported') else 'last_updated'
    result['timestamp_basis']=selected if state.get(selected) else 'none'
    if selected in times:
        delta=(now-times[selected]).total_seconds();result['age_s']=round(delta,1) if -86400<=delta<=31536000 else None
    if 'last_reported' in times and 'last_updated' in times:
        result['stationary_report']=times['last_reported']>times['last_updated']
    value=state.get('state')
    if value in (None,'','unavailable','unknown'):result['result']='state_unavailable';return result
    if result['timestamp_basis']=='none':result['result']='timestamp_missing';return result
    if selected not in times:result['result']='timestamp_invalid';return result
    delta=(now-times[selected]).total_seconds()
    if delta<0:result['result']='timestamp_future';return result
    if delta>age_limit:result['result']='timestamp_stale';return result
    if unit in (None,'') and unit_override=='auto':result['result']='unit_missing';return result
    if unit not in (None,'') and unit_override!='auto' and unit!=unit_override:result['result']='unit_conflict';return result
    selected_unit=unit if unit not in (None,'') else unit_override
    if not isinstance(selected_unit,str) or selected_unit not in UNITS:result['result']='unit_invalid';return result
    if result['device_class']=='other':result['result']='device_class_invalid';return result
    item=observation(kind,state,now,unit_override,age_limit)
    result['result']='accepted' if item is not None and item.get('status')=='OK' else 'value_invalid'
    return result


def boundary_value(rows, when):
    """An exact value, or equal valid indices immediately bracketing it.

    No interpolation, and no carry-forward from a lone older reading. Rows are
    constrained by the caller to reports actually known at the capture time.
    """
    before = None
    for at, value in rows:
        if at == when:
            return value
        if at > when:
            return (value if before and value == before[1]
                    and max(when-before[0], at-when) <= BOUNDARY else None)
        before = (at, value)
    return None


def counter_delta(rows, start, end):
    a, b = boundary_value(rows, start), boundary_value(rows, end)
    if a is None or b is None or b < a:
        return None
    previous = (start, a)
    for at, value in (*rows, (end, b)):
        if not start < at <= end:
            continue
        dt = (at-previous[0]).total_seconds()
        delta = value-previous[1]
        if delta < 0 or delta > MAX_W * dt / 3_600_000 + .002:
            return None
        previous = (at, value)
    return b-a


def _read(db, kind, entity, floor, cutoff, override='auto'):
    result = []
    for event, observed, value, status, metadata in db.execute("""
            SELECT event_at, observed_at, value, status, metadata
            FROM pv_actual_observations_v1
            WHERE kind=? AND entity_id=? AND event_at>=? AND event_at<=?
            ORDER BY event_at, observed_at""",
            (kind, entity, floor.isoformat(), cutoff.isoformat())):
        at = parse_time(event)
        if at > cutoff or parse_time(observed) > cutoff:
            continue
        if kind != 'today' and status == 'OK':
            info = json.loads(metadata)
            basis, unit = info.get('unit_basis'), info.get('original_unit')
            if (basis not in ('HA', 'explicit') or unit not in UNITS
                    or (basis == 'explicit' and unit != override)
                    or (override != 'auto' and unit != override)):
                # Do not reuse indices built on a unit assumption already
                # revoked by the user, including across add-on restarts.
                result.append((at, None))
                continue
        if kind == 'today' and status in ('ERROR', 'UNAVAILABLE', 'STALE'):
            # These reads supply no index value and cannot prove an invalid
            # counter reset. Independent valid readings can still bound a gap.
            continue
        if status != 'OK' or not isinstance(value, (float,int)) or not isfinite(value) or value < 0:
            result.append((at, None))
        elif result and result[-1][0] == at:
            if result[-1][1] != value:
                result[-1] = (at,None)
        else:
            result.append((at,value))
    return result


def _valid_window(rows, start, end):
    # Reject contradicting same timestamps before lookup, and unusable records
    # anywhere within the interval. A sample outside the window isn't needed
    # unless it brackets a boundary; remove no anchors selectively for it.
    if any(v is None and start-BOUNDARY <= at <= end+BOUNDARY for at,v in rows):
        return None
    return rows


def daily_counter_bars(store, now, options, *, known_by=None):
    if not enabled(options):
        return None
    now = now.astimezone(UTC)
    start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    if now <= start:
        return None
    with closing(sqlite3.connect(store.path.absolute().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'pv_actual_observations_v1' not in tables:
            return None
        floor = start-BOUNDARY
        override = options.get('gplugk_energy_index_unit', 'auto')
        export = _read(db, 'grid_export', SENSORS['grid_export'], floor, now, override)
        if not export:
            return None
        imported = _read(db, 'grid_import', SENSORS['grid_import'], floor, now, override)
        pv = _read(db, 'today', options['pv_actual_energy_today_entity'], start, now)
        # Use one common, established endpoint close to (never after) the
        # capture. Exact/equal bracketing can improve coverage, but if the
        # daily production and export do not align no index estimate is shown.
        recent = [at for at,v in pv+export if v is not None and max(start, now-BOUNDARY) < at <= now]
        for end in sorted(set(recent), reverse=True):
            if not _valid_window(pv, start, end) or not _valid_window(export, start, end):
                continue
            # Explicit evidence of the Solarman daily counter's start avoids
            # treating an old previous-day index as a production total.
            first_pv = next(((at,v) for at,v in pv if at >= start), None)
            production = boundary_value(pv, end)
            if (not first_pv or first_pv[0]-start>BOUNDARY or first_pv[1] != 0
                    or production is None
                    or counter_delta(pv, first_pv[0], end) is None):
                continue
            injection = counter_delta(export, start, end)
            if injection is None or injection > production + 1e-9:
                continue
            local = max(0., production-injection)
            # Strict allocations represent a subset of this same interval.
            # Keep only amounts that agree with the site balance; do not scale
            # them and do not add overlapping integrated intervals.
            other = boiler = strict_export = 0.
            attributed_seconds, attribution_through = 0., None
            strict = strict_rows(db, 'end_at,start_at,other_pv,solar_boiler,injection',
                                 (start.isoformat(), end.isoformat()), known_by)
            for left,right,(o,b,e) in strict_windows(strict,start,end):
                attributed_seconds += (right-left).total_seconds()
                attribution_through = right.isoformat()
                other += o
                boiler += b
                strict_export += e
            if other+boiler > local or strict_export > injection + .002:
                other = boiler = 0.
                attributed_seconds, attribution_through = 0., None
            imported_kwh = (counter_delta(imported,start,end)
                            if _valid_window(imported,start,end) else None)
            return dict(seconds=(end-start).total_seconds(), through=end.isoformat(),
                        attribution_available=attributed_seconds > 0, attributed_seconds=attributed_seconds,
                        attribution_through=attribution_through, boiler_kwh=boiler, other_kwh=other, unknown_kwh=max(0.,local-boiler-other),
                        export_kwh=injection, import_kwh=imported_kwh, production_kwh=production)
    return None
