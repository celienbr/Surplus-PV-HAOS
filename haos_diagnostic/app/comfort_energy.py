"""Conservative daily estimate from logged boiler power requests, never a meter.

Only intervals with two valid requests from the same process and no gap over
180 seconds are integrated. A complete estimate requires coverage from local
midnight to a recent recorded point; legacy rows have no restart identity.
"""
from datetime import datetime, timezone
from math import isfinite
from zoneinfo import ZoneInfo
import sqlite3

from .history_store import parse_time

ZONE = ZoneInfo('Europe/Zurich')
MAX_GAP = 180


def estimate_requests(rows, start, now):
    total = 0.0
    cursor = start
    previous = None
    for stamp, power, session in rows:
        at = parse_time(stamp)
        if at > now:
            break
        valid = (isinstance(power, (int, float)) and not isinstance(power, bool)
                 and isfinite(power) and 0 <= power <= 6000 and bool(session))
        if previous:
            old_at, old_power, old_session, old_valid = previous
            dt = (at-old_at).total_seconds()
            left = max(old_at, start)
            if at > left:
                if (not old_valid or not valid or session != old_session or
                        not 0 < dt <= MAX_GAP or left > cursor):
                    return None, None
                # Linear interpolation is an estimate of requested, not measured power.
                vleft = old_power + (power-old_power)*(left-old_at).total_seconds()/dt
                total += (vleft+power)/2 * (at-left).total_seconds()/3600000
                cursor = at
        previous = (at, power, session, valid)
    if cursor <= start or (now-cursor).total_seconds() > MAX_GAP:
        return None, None
    return total, cursor


def daily_requested_estimate(store, now):
    local = now.astimezone(ZONE)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    db = sqlite3.connect('file:'+store.path.absolute().as_posix()+'?mode=ro', uri=True, timeout=5)
    try:
        rows = db.execute('''SELECT timestamp,requested_w,session FROM comfort_energy_samples
            WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp''',
            (datetime.fromtimestamp(start.timestamp()-MAX_GAP, timezone.utc).isoformat(), now.isoformat())).fetchall()
    finally:
        db.close()
    total, through = estimate_requests(rows, start, now)
    return {'provided_kwh': total, 'through': through.isoformat() if through else None,
            'period_start': start.isoformat(), 'timezone': 'Europe/Zurich',
            'pv_kwh': None, 'grid_kwh': None,
            'method': 'Estimation de la puissance demandée, non mesurée ; répartition indisponible'}


def partial_requested_energy(rows, start, now):
    """Display-only integral of observed request intervals, without gap filling.

    This is NOT a delivered-energy total. Unknown periods, sessions and invalid
    commands are discarded, never counted as 0 W or extrapolated.
    """
    total = 0.0
    seconds = 0.0
    previous = None
    for stamp, power, session in rows:
        at = parse_time(stamp)
        if at > now:
            break
        valid = (isinstance(power, (int, float)) and not isinstance(power, bool)
                 and isfinite(power) and 0 <= power <= 6000 and bool(session))
        if previous:
            old_at, old_power, old_session, old_valid = previous
            dt = (at - old_at).total_seconds()
            left = max(old_at, start)
            if (old_valid and valid and old_session == session and
                    0 < dt <= MAX_GAP and at > left):
                vleft = old_power + (power - old_power) * (left - old_at).total_seconds() / dt
                width = (at - left).total_seconds()
                total += (vleft + power) / 2 * width / 3600000
                seconds += width
        previous = (at, power, session, valid)
    return (total if seconds > 0 else None), seconds


def daily_partial_requested_energy(store, now):
    """Read the same request log as the strict estimator, for display only."""
    start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0,
                                         microsecond=0).astimezone(timezone.utc)
    db = sqlite3.connect('file:' + store.path.absolute().as_posix() + '?mode=ro',
                         uri=True, timeout=5)
    try:
        rows = db.execute('''SELECT timestamp,requested_w,session FROM comfort_energy_samples
            WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp''',
            (datetime.fromtimestamp(start.timestamp()-MAX_GAP, timezone.utc).isoformat(),
             now.isoformat())).fetchall()
    finally:
        db.close()
    energy, covered = partial_requested_energy(rows, start, now)
    return {'requested_covered_kwh': energy,
            'requested_covered_seconds': covered,
            'requested_elapsed_seconds': (now - start).total_seconds()}
