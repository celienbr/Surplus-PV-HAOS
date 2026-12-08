"""Read-only gPlugK energy-index corroboration for the daily display."""
from contextlib import closing
from datetime import timedelta, timezone
from math import isfinite
import json
import sqlite3

from .comfort_energy import MAX_GAP, ZONE
from .history_store import parse_time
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


def daily_counter_bars(store, now, options):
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
            if 'daily_energy_balance_v1' in tables:
                strict = db.execute("""SELECT end_at,start_at,other_pv,solar_boiler,injection
                    FROM daily_energy_balance_v1 WHERE end_at>? AND end_at<=? ORDER BY end_at""",
                    (start.isoformat(),end.isoformat()))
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
