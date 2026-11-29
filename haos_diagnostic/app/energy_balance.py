"""Daily Sofar / gPlugK / boiler attribution, independent of regulation."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from math import isfinite
import sqlite3
from collections import Counter
from threading import Lock

from .comfort_energy import ZONE, MAX_GAP
from .energy_dashboard import live_grid
from .history_store import parse_time
from .pv_actual import SYNC_SECONDS

# No additional watt tolerance: preserve the three balance identities exactly.
# Use the existing gPlugK and PV quality gates before comparing powers.
def allocate(pv, grid, boiler):
    if not all(isfinite(value) for value in (pv, grid, boiler)):
        return None
    other = pv + grid - boiler
    injection = max(0, -grid)
    if min(pv, boiler, other) < 0 or injection > pv:
        return None
    other_pv = min(pv, other)
    solar = min(boiler, max(0, pv - other))
    return other_pv, solar, boiler - solar, injection


def diagnostic_report(status, timestamp, now):
    """Bounded, read-only observation metadata; never infer a fresh report."""
    try:
        at = parse_time(timestamp.isoformat() if isinstance(timestamp, datetime) else timestamp)
        return {'status': status, 'reported_at': at.isoformat(),
                'age_seconds': round((now - at).total_seconds(), 1)}
    except (ValueError, TypeError, AttributeError):
        return {'status': status, 'reported_at': None, 'age_seconds': None}


def synchronized_sample(pv, grid, meter, command, options, now, reject=None):
    def rejected(reason):
        if reject is not None:
            reject(reason)
        return None
    if not options['pv_self_consumption_topology_verified']:
        return rejected('TOPOLOGY_UNVERIFIED')
    if pv['status'] != 'OK':
        return rejected('PV_INVALID_OR_STALE')
    live = live_grid(grid, options['max_age_seconds'], now)
    if live['status'] != 'OK' or live['coverage'] != 'TWO_RECENT':
        return rejected('GRID_NOT_TWO_RECENT')
    sensors = grid.get('sensors', {})
    try:
        if now > parse_time(pv['valid_until']):
            return rejected('PV_STALE')
        reports = [parse_time(pv['at'])]
        pi, po = sensors.get('pi') or {}, sensors.get('po') or {}
        reports.extend(parse_time(channel['reported_at']) for channel in (pi, po))
        grid_w = 1000 * (pi['kw'] - po['kw'])
        if (pi['kw'] > 0 and po['kw'] > 0) or round(grid_w) != live['grid_w']:
            return rejected('GRID_INCONSISTENT')
        if not (0 <= (now - min(reports[1:])).total_seconds() <= options['max_age_seconds']
                and max(reports) <= now):
            return rejected('GRID_STALE_OR_FUTURE')
        if meter is not None:
            if meter['status'] != 'OK' or now > parse_time(meter['valid_until']):
                return rejected('BOILER_METER_INVALID')
            reports.append(parse_time(meter['at']))
            watts, source, revision = meter['value'], 'measured', None
        else:
            if command is None:
                return rejected('DAC_ESTIMATE_UNAVAILABLE')
            watts, changed_at, source, revision = command
            if changed_at >= min(reports):
                return rejected('COMMAND_CHANGED_AFTER_REPORT')
        if (max(reports) - min(reports)).total_seconds() > SYNC_SECONDS or max(reports) > now:
            return rejected('CLOCK_SKEW')
    except (ValueError, TypeError, KeyError):
        return rejected('INVALID_OBSERVATION')
    parts = allocate(pv['value'], grid_w, watts)
    if parts is None:
        return rejected('BALANCE_INCONSISTENT')
    return max(reports), tuple(reports), parts, source, revision, grid['balance_grid_epoch'], grid_w


class DailyEnergyBalance:
    """Store verified intervals only. A new process starts without an anchor."""

    def __init__(self, store):
        self.store = store
        self.previous = None
        self._diagnostic_lock = Lock()
        self._diagnostic_counts = Counter()
        self._diagnostic_inputs = None
        self._diagnostic_last_event = None
        self._diagnostic_last_rejection = None
        self._diagnostic_last_accepted = None
        with store.lock, store.db:
            store.db.execute('''CREATE TABLE IF NOT EXISTS daily_energy_balance_v1(
                end_at TEXT PRIMARY KEY, start_at TEXT NOT NULL,
                other_pv TEXT NOT NULL, solar_boiler TEXT NOT NULL,
                grid_boiler TEXT NOT NULL, injection TEXT NOT NULL, source TEXT NOT NULL)''')

    def reject(self, reason):
        with self._diagnostic_lock:
            self._diagnostic_counts[reason] = min(1000000, self._diagnostic_counts[reason] + 1)
            checked_at = (self._diagnostic_inputs or {}).get('checked_at')
            event = {'reason': reason, 'at': checked_at}
            self._diagnostic_last_event = event
            if reason == 'INTERVAL_ACCEPTED':
                self._diagnostic_last_accepted = event
            else:
                self._diagnostic_last_rejection = event

    def observe_inputs(self, pv, grid, meter, command, dac_reason, now):
        """Record the sources of one attempted balance, without changing gates."""
        sensors = grid.get('sensors') or {}
        pi, po = sensors.get('pi') or {}, sensors.get('po') or {}
        boiler = (diagnostic_report(meter.get('status', 'UNKNOWN'), meter.get('at'), now)
                  if meter is not None else
                  diagnostic_report('OK' if command is not None else 'UNAVAILABLE',
                                    command[1] if command is not None else None, now))
        boiler['source'] = 'measured' if meter is not None else 'estimated_dac'
        if meter is None and command is None:
            boiler['reason'] = dac_reason
        snapshot = {
            'checked_at': now.isoformat(), 'sync_tolerance_seconds': SYNC_SECONDS,
            'grid_coverage': grid.get('measurement_coverage') or 'UNKNOWN',
            'pv': diagnostic_report(pv.get('status', 'UNKNOWN'), pv.get('at'), now),
            'pi': diagnostic_report(pi.get('health', 'UNKNOWN'), pi.get('reported_at'), now),
            'po': diagnostic_report(po.get('health', 'UNKNOWN'), po.get('reported_at'), now),
            'boiler': boiler,
        }
        report_times = [snapshot[key]['reported_at'] for key in ('pv', 'pi', 'po')]
        if meter is not None:
            report_times.append(boiler['reported_at'])
        snapshot['report_spread_seconds'] = (
            round((max(parse_time(at) for at in report_times) -
                   min(parse_time(at) for at in report_times)).total_seconds(), 1)
            if all(report_times) else None)
        with self._diagnostic_lock:
            self._diagnostic_inputs = snapshot

    def observe(self, sample):
        previous = self.previous
        self.previous = sample
        if sample is None or previous is None:
            if sample is not None:
                with self._diagnostic_lock:
                    self._diagnostic_last_event = {
                        'reason': 'WAITING_NEXT_SAMPLE',
                        'at': (self._diagnostic_inputs or {}).get('checked_at')}
            return
        end, reports, parts, source, revision, epoch, grid = sample
        start, old_reports, old_parts, old_source, old_revision, old_epoch, old_grid = previous
        if old_reports == reports and (old_source, old_revision, old_epoch) == (source, revision, epoch):
            self.reject('TIMESTAMPS_UNCHANGED')
            return
        if not 0 < (end - start).total_seconds() <= MAX_GAP:
            self.reject('INTERVAL_INVALID_OR_TOO_LONG')
            return
        if not all(after > before for after, before in zip(reports, old_reports)):
            self.reject('TIMESTAMP_NOT_ADVANCING')
            return
        if (source, revision) != (old_source, old_revision):
            self.reject('COMMAND_OR_SOURCE_CHANGED')
            return
        if epoch != old_epoch or grid * old_grid < 0:
            self.reject('GRID_DIRECTION_OR_EPOCH_CHANGED')
            return

        # Linear interpolation also allows exact clipping at Swiss midnight.
        # Store endpoint powers together so daylight-saving days use elapsed UTC seconds.
        with self.store.lock, self.store.db:
            cursor = self.store.db.execute('''INSERT OR IGNORE INTO daily_energy_balance_v1
                VALUES(?,?,?,?,?,?,?)''', (end.isoformat(), start.isoformat(),
                    *(json.dumps([a, b]) for a, b in zip(old_parts, parts)), source))
        self.reject('INTERVAL_ACCEPTED' if cursor.rowcount else 'INTERVAL_DUPLICATE')

    def daily(self, now):
        start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        result = {'balance_status': 'Couverture incomplète', 'balance_through': None,
                  'balance_covered_seconds': 0}
        with self._diagnostic_lock:
            result['balance_diagnostics_since_start'] = dict(self._diagnostic_counts)
            result['balance_diagnostic'] = {
                'inputs': dict(self._diagnostic_inputs) if self._diagnostic_inputs else None,
                'last_event': dict(self._diagnostic_last_event) if self._diagnostic_last_event else None,
                'last_rejection': (dict(self._diagnostic_last_rejection)
                                   if self._diagnostic_last_rejection else None),
                'last_accepted': (dict(self._diagnostic_last_accepted)
                                  if self._diagnostic_last_accepted else None),
            }
        latest = self.previous
        with closing(sqlite3.connect(self.store.path.absolute().as_uri() + '?mode=ro',
                                     uri=True, timeout=5)) as db:
            rows = db.execute('''SELECT * FROM daily_energy_balance_v1
                WHERE end_at > ? AND end_at <= ? ORDER BY end_at''',
                (start.isoformat(), now.isoformat())).fetchall()
        totals = [0.] * 4
        cursor = start
        continuous = True
        estimated = False
        first = None
        for end_at, start_at, *values in rows:
            left, right = parse_time(start_at), parse_time(end_at)
            clip = max(start, left, cursor)
            if right <= clip:
                continue
            continuous &= clip == cursor
            width = (right - clip).total_seconds()
            if first is None:
                first = clip
            result['balance_covered_seconds'] += width
            fraction = (clip - left) / (right - left)
            for index, pair in enumerate(values[:4]):
                a, b = json.loads(pair)
                totals[index] += (a + (b-a)*fraction + b)/2 * width/3600000
            estimated |= values[4] != 'measured'
            cursor = right
        if cursor > start:
            result['balance_through'] = cursor.isoformat()
            result['balance_from'] = first.isoformat()
            other, solar, grid, injection = totals
            result.update(covered_provided_kwh=solar + grid, covered_pv_kwh=solar,
                          covered_grid_kwh=grid, covered_production_kwh=other + solar + injection,
                          covered_other_pv_kwh=other, covered_injection_kwh=injection,
                          balance_source='Commande DAC confirmée et étalonnée (estimation)' if estimated
                          else 'Mesure dédiée du boiler')
        complete = (continuous and latest is not None and cursor == latest[0]
                    and cursor > start and now - cursor <= timedelta(seconds=MAX_GAP))
        result['balance_complete'] = complete
        if complete:
            other, solar, grid, injection = totals
            result.update(balance_status='Couverture complète jusqu’au dernier relevé',
                          balance_source='Commande DAC confirmée et étalonnée (estimation)' if estimated
                          else 'Mesure dédiée du boiler',
                          provided_kwh=solar + grid, pv_kwh=solar, grid_kwh=grid,
                          production_kwh=other + solar + injection, other_pv_kwh=other,
                          injection_kwh=injection, through=cursor.isoformat())
        elif cursor > start:
            result['balance_status'] = 'Données partielles : périodes non couvertes ou dernier relevé ancien'
        return result
