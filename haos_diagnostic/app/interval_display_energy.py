"""Display-only time-aligned estimate using existing history, never control input."""
from datetime import timedelta, timezone
from math import isfinite
from contextlib import closing
import sqlite3

from .comfort_energy import ZONE, MAX_GAP
from .history_store import parse_time


def valid_power(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


def intervals(rows, start, now, valid):
    """Yield adjacent valid intervals, clipped at the civil day boundary."""
    previous = None
    for row in rows:
        at = parse_time(row[0])
        if at > now:
            break
        if previous:
            before, old = previous
            left = max(start, before)
            if (left < at and 0 < (at-before).total_seconds() <= MAX_GAP
                    and valid(old, row)):
                yield before, at, left, old, row
        previous = at, row


def estimate(grid_rows, pv_rows, start, now):
    """Integrate only common intervals; other loads receive PV first.

    Grid rows: timestamp, signed W, requested W, session, status, coverage.
    PV rows: timestamp, W, entity, status.
    Request is not a measured load, including at zero. Reject incompatible
    balances rather than forcing negative residuals or crossing gaps.
    """
    def grid_valid(a, b):
        # Use the persisted acquisition-session marker only to avoid crossing
        # a restart. A missing or unattributable boiler command is not a
        # missing meter measurement. ONE_RECENT/OK is already qualified by
        # the meter reader: the inactive channel was reported exactly zero.
        return (a[3] and a[3] == b[3] and all(
            r[4] == 'OK' and r[5] in ('TWO_RECENT', 'ONE_RECENT')
            and valid_power(r[1]) for r in (a, b)))

    def pv_valid(a, b):
        return a[2] == b[2] and all(
            r[3] == 'OK' and valid_power(r[1]) and r[1] >= 0 for r in (a, b))
    def interp(segment, index, t):
        a, b, _, old, new = segment
        return old[index] + (new[index]-old[index]) * (t-a).total_seconds() / (b-a).total_seconds()
    grid = iter(intervals(grid_rows, start, now, grid_valid))
    pv = iter(intervals(pv_rows, start, now, pv_valid))
    g, p = next(grid, None), next(pv, None)
    result = dict(seconds=0., boiler_pv=0., boiler_grid=0., other_pv=0., injection=0.,
                  status='NO_COMMON_INTERVALS' if p is not None else 'PV_READINGS_UNUSABLE')
    site = dict(seconds=0., self_kwh=0., export_kwh=0.)
    while g and p:
        left, right = max(g[2], p[2]), min(g[1], p[1])
        if left < right:
            has_request = all(valid_power(row[2]) and 0 <= row[2] <= 6000 for row in g[3:])
            # Midpoint integration, subdividing into at most ten-second steps.
            # Independent estimated history, not a certified balance.
            while left < right:
                end = min(right, left+timedelta(seconds=10))
                mid = left + (end-left)/2
                pv_w, net = interp(p, 1, mid), interp(g, 1, mid)
                export = max(0., -net)
                seconds = (end-left).total_seconds()
                factor = seconds/3600000
                if export <= pv_w:
                    site['seconds'] += seconds
                    site['self_kwh'] += (pv_w-export)*factor
                    site['export_kwh'] += export*factor
                boiler = interp(g, 2, mid) if has_request else None
                other = pv_w + net - boiler if boiler is not None else None
                if other is not None and other >= 0 and export <= pv_w:
                    other_pv = min(other, pv_w)
                    solar = min(boiler, max(0., pv_w-other_pv))
                    result['seconds'] += seconds
                    result['boiler_pv'] += solar*factor
                    result['boiler_grid'] += (boiler-solar)*factor
                    result['other_pv'] += other_pv*factor
                    result['injection'] += export*factor
                left = end
        if g[1] <= p[1]:
            g = next(grid, None)
        else:
            p = next(pv, None)
    if result['seconds'] > 0:
        result['status'] = 'COVERED'
    if site['seconds'] > 0:
        result['site_pv'] = site
    return result


def daily_interval_estimate(store, now, entity):
    if not entity or not entity.strip():
        return {'seconds': 0., 'status': 'PV_SOURCE_UNCONFIGURED'}
    start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    bounds = ((start-timedelta(seconds=MAX_GAP)).isoformat(), now.isoformat())
    with closing(sqlite3.connect(store.path.absolute().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
        grid = db.execute("""SELECT m.timestamp, m.grid_w, c.requested_w, c.session, m.status, m.coverage
            FROM (
                SELECT timestamp,grid_w,status,coverage FROM measurements WHERE timestamp BETWEEN ? AND ?
                UNION
                SELECT timestamp,grid_w,status,coverage FROM archived_measurements WHERE timestamp BETWEEN ? AND ?
            ) m LEFT JOIN comfort_energy_samples c ON c.timestamp=m.timestamp ORDER BY m.timestamp""", bounds+bounds).fetchall()
        pv = db.execute("""SELECT event_at,value,entity_id,status FROM pv_actual_observations_v1
            WHERE kind='power' AND entity_id=? AND event_at BETWEEN ? AND ? AND observed_at<=?
            ORDER BY event_at,observed_at""", (entity,*bounds,now.isoformat())).fetchall()
    # Conflicting duplicate timestamps invalidate an anchor, never bridge it.
    def unique(rows, invalid):
        out = []
        for row in rows:
            if out and out[-1][0] == row[0]:
                if out[-1] != row:
                    out[-1] = invalid(row)
            else:
                out.append(row)
        return out
    return estimate(unique(grid, lambda r: (r[0],None,None,None,'INVALID','NONE')),
                    unique(pv, lambda r: (r[0],None,r[2],'INVALID')), start, now)
