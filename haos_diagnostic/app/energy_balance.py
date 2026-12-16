"""Daily Sofar / gPlugK / boiler attribution, independent of regulation."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from math import isfinite
import sqlite3
from collections import Counter, deque
from threading import Lock, local

from .comfort_energy import ZONE, MAX_GAP
from .energy_differential import PassiveDifferentialDiagnostic
from .energy_dashboard import live_grid
from .history_store import parse_time
from .pv_actual import SYNC_SECONDS

# Historical-only matching of asynchronous Home Assistant observations.
# The live PV self-consumption display and all control gates retain 15 s.
BALANCE_SYNC_SECONDS = 30
CONVENTIONAL_ZERO = "_pv_missing_zero"
_USE_LOCAL_CONTEXT = object()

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


def diagnostic_powers(pv, pi, po, meter, command):
    """Expose operands of the *existing* allocation gate, without changing it.

    Only finite, numeric power measurements/estimates are exported to JSON.
    Missing operands are displayed as unavailable, never imputed as zero.
    """
    def watts(value, multiplier=1):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            result = value * multiplier
            return float(result) if isfinite(result) else None
        except (OverflowError, ValueError, TypeError):
            return None

    try:
        boiler_value = meter.get('value') if meter is not None else (
            command[0] if command is not None else None)
    except (IndexError, TypeError):
        boiler_value = None
    result = {
        'pv_w': watts(pv.get('value')),
        'pi_w': watts(pi.get('kw'), 1000),
        'po_w': watts(po.get('kw'), 1000),
        'boiler_w': watts(boiler_value),
        'boiler_source': 'measured' if meter is not None else 'estimated_dac',
    }
    pv_w, pi_w, po_w, boiler_w = (result[key] for key in
                                    ('pv_w', 'pi_w', 'po_w', 'boiler_w'))
    result.update(grid_w=None, other_w=None, injection_w=None, violations=[])
    if None in (pv_w, pi_w, po_w, boiler_w):
        return result
    grid_w = pi_w - po_w
    other_w = pv_w + grid_w - boiler_w
    injection_w = max(0., -grid_w)
    if not all(isfinite(power) for power in (grid_w, other_w, injection_w)):
        return result
    result.update(grid_w=grid_w, other_w=other_w, injection_w=injection_w)
    result['violations'] = ([name for name, invalid in (
        ('PV_NEGATIVE', pv_w < 0),
        ('BOILER_NEGATIVE', boiler_w < 0),
        ('OTHER_LOAD_NEGATIVE', other_w < 0),
        ('EXPORT_EXCEEDS_PV', injection_w > pv_w),
    ) if invalid])
    return result


def synchronized_sample(pv, grid, meter, command, options, now, reject=None,
                        *, sync_limit_seconds=SYNC_SECONDS, grid_anchor=False,
                        on_qualified_powers=None, command_observed_at=None):
    def rejected(reason):
        if reject is not None:
            reject(reason)
        return None
    if not options['pv_self_consumption_topology_verified']:
        return rejected('TOPOLOGY_UNVERIFIED')
    if pv['status'] != 'OK':
        return rejected('PV_INVALID_OR_STALE')
    live = live_grid(grid, options['max_age_seconds'], now)
    if live['status'] != 'OK' or live['coverage'] not in ('TWO_RECENT', 'ONE_RECENT'):
        return rejected('GRID_NOT_TWO_RECENT')
    sensors = grid.get('sensors', {})
    try:
        if now > parse_time(pv['valid_until']):
            return rejected('PV_STALE')
        reports = [parse_time(pv['at'])]
        pi, po = sensors.get('pi') or {}, sensors.get('po') or {}
        pi_w, po_w = pi['kw'], po['kw']
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool)
                   and isfinite(value) and value >= 0 for value in (pi_w, po_w)):
            return rejected('GRID_INCONSISTENT')
        if live['coverage'] == 'TWO_RECENT':
            # The live-grid gate has already certified TWO_RECENT. Preserve
            # historical snapshots where per-channel health is not present.
            reports.extend(parse_time(channel['reported_at']) for channel in (pi, po))
        elif po.get('health') == 'FRESH' and pi.get('health') == 'STALE' and pi_w == 0:
            # gPlugK directions are exclusive: Po>0 implies Pi=0, even if
            # Home Assistant did not republish the inactive zero. Do NOT use
            # its old timestamp as a new measurement or as a sync anchor.
            active = parse_time(po['reported_at'])
            reports.extend((active, active))
        elif pi.get('health') == 'FRESH' and po.get('health') == 'STALE' and po_w == 0:
            active = parse_time(pi['reported_at'])
            reports.extend((active, active))
        else:
            return rejected('GRID_INACTIVE_DIRECTION_UNVERIFIED')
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
            # Require a post-ACK grid report: a newer PV report alone cannot
            # prove that the commanded boiler load was reflected on the grid.
            # A transition inside the window is clipped later.
            if changed_at >= max(reports[1:3]):
                return rejected('COMMAND_CHANGED_AFTER_REPORT')
        spread = (max(reports) - min(reports)).total_seconds()
        if spread > sync_limit_seconds or max(reports) > now:
            return rejected('CLOCK_SKEW')
    except (ValueError, TypeError, KeyError):
        return rejected('INVALID_OBSERVATION')
    # Diagnostic only: after the original freshness/time/source gates, but
    # BEFORE the absolute balance consistency gate. A rejected balance still
    # contains useful *observations* for comparing successive DAC plateaux.
    # Best effort; this callback cannot alter acceptance or physical outputs.
    if on_qualified_powers is not None and source == 'estimated':
        try:
            powers = diagnostic_powers(pv, pi, po, meter, command)
            if powers['other_w'] is not None:
                on_qualified_powers({
                    'at': max(reports[1:3]) if grid_anchor else max(reports),
                    'pv_at': reports[0],
                    'pv_w': powers['pv_w'], 'grid_w': powers['grid_w'],
                    'boiler_w': powers['boiler_w'], 'source': source,
                    'revision': revision, 'grid_epoch': grid.get('balance_grid_epoch'),
                    'sync_spread_seconds': spread,
                })
        except Exception:
            # Non-critical read-only telemetry must never block the ledger.
            pass
    parts = allocate(pv['value'], grid_w, watts)
    if parts is None:
        return rejected('BALANCE_INCONSISTENT')
    metadata = {'coverage': live['coverage'], 'pv_w': pv['value'],
                'boiler_w': watts, 'command_changed_at': (
                    changed_at.isoformat() if source == 'estimated' else None),
                'asynchronous': spread > SYNC_SECONDS,
                'sync_spread_seconds': round(spread, 1)}
    # Report times date the energy. Receipt times establish when all operands
    # could be used, even if this queued sample is processed much later.
    try:
        receipts = [parse_time(pv.get('observed_at')), parse_time(grid.get('updated_at'))]
        if meter is not None:
            receipts.append(parse_time(meter.get('observed_at')))
        else:
            # Qualifying the estimate can occur after the command last changed.
            receipts.append(command_observed_at)
            receipts.append(changed_at)
        metadata['available_at'] = max(*reports, *receipts)
    except (TypeError, ValueError):
        pass  # Keep the live sample, with no claim of availability at a past cutoff.
    # When pairing old network events with later PV reports, store the interval
    # at the network measurement time, not at the later acquisition time.
    end_at = max(reports[1:3]) if grid_anchor else max(reports)
    return (end_at, tuple(reports), parts, source, revision,
            grid['balance_grid_epoch'], grid_w, metadata)


def strict_rows(db, columns, bounds, known_by=None):
    """Read ledger columns on (start, end], optionally as known at a freeze."""
    table = 'daily_energy_balance_v1'
    if not db.execute('SELECT 1 FROM sqlite_master WHERE type="table" AND name=?', (table,)).fetchone():
        return []
    query = f'SELECT {columns} FROM {table} AS ledger WHERE end_at > ? AND end_at <= ?'
    if known_by is not None:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                          "AND name='strict_interval_receipts_v1'").fetchone():
            return []
        query += """ AND EXISTS (SELECT 1 FROM strict_interval_receipts_v1 AS receipt
                                  WHERE receipt.end_at=ledger.end_at AND receipt.available_at<=?)"""
        bounds = (*bounds, known_by.astimezone(timezone.utc).isoformat())
    return db.execute(query + ' ORDER BY end_at', bounds).fetchall()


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
        self._diagnostic_last_inconsistent = None
        self._diagnostic_context = local()
        self._differential = PassiveDifferentialDiagnostic()
        self._grid_events = deque(maxlen=16)
        self._pv_events = deque(maxlen=12)
        self._last_grid_event_at = None
        self._last_pv_event_at = None
        self.grid_event_mode = False
        self._convention_since = None
        with store.lock, store.db:
            store.db.execute('''CREATE TABLE IF NOT EXISTS daily_energy_balance_v1(
                end_at TEXT PRIMARY KEY, start_at TEXT NOT NULL,
                other_pv TEXT NOT NULL, solar_boiler TEXT NOT NULL,
                grid_boiler TEXT NOT NULL, injection TEXT NOT NULL, source TEXT NOT NULL)''')
            # Older releases insert seven positional values into the ledger.
            store.db.execute('''CREATE TABLE IF NOT EXISTS strict_interval_receipts_v1(
                end_at TEXT PRIMARY KEY, available_at TEXT NOT NULL)''')

        with store.lock, store.db:
            # Separate from the strict ledger; old releases never read these as PV measurements.
            store.db.execute('''CREATE TABLE IF NOT EXISTS boiler_grid_convention_v1(
                end_at TEXT PRIMARY KEY, start_at TEXT NOT NULL,
                other_pv TEXT NOT NULL, solar_boiler TEXT NOT NULL,
                grid_boiler TEXT NOT NULL, injection TEXT NOT NULL,
                source TEXT NOT NULL, available_at TEXT NOT NULL)''')

    def last_result(self):
        with self._diagnostic_lock:
            event = self._diagnostic_last_event or {}
            return event.get('reason'), event.get('at')

    def reject(self, reason, *, at=None, inputs=_USE_LOCAL_CONTEXT, interval=None):
        # Diagnostics must never interrupt accounting or influence regulation.
        try:
            self._record_diagnostic(reason, at=at, inputs=inputs, interval=interval)
        except Exception:
            pass

    def _record_diagnostic(self, reason, *, at, inputs, interval):
        if inputs is _USE_LOCAL_CONTEXT:
            inputs = getattr(self._diagnostic_context, 'inputs', None)
        with self._diagnostic_lock:
            self._diagnostic_counts[reason] = min(1000000, self._diagnostic_counts[reason] + 1)
            checked_at = at.isoformat() if at is not None else (inputs or {}).get('checked_at')
            event = {'reason': reason, 'at': checked_at,
                     'interval': deepcopy(interval), 'inputs': deepcopy(inputs)}
            self._diagnostic_last_event = event
            if reason in ('INTERVAL_ACCEPTED', 'PV_CONVENTION_INTERVAL_ACCEPTED'):
                self._diagnostic_last_accepted = event
            else:
                self._diagnostic_last_rejection = event
            if reason == 'BALANCE_INCONSISTENT':
                # Retain the last *rejected* operands when subsequent attempts
                # fail a different gate; no measurements or secrets are stored.
                powers = (inputs or {}).get('powers')
                self._diagnostic_last_inconsistent = {
                    'checked_at': checked_at,
                    'powers': deepcopy(powers) if powers is not None else None,
                }

    def observe_inputs(self, pv, grid, meter, command, dac_reason, now,
                       *, sync_limit_seconds=SYNC_SECONDS, pv_convention=False):
        """Record the sources of one attempted balance, without changing gates."""
        self._diagnostic_context.inputs = None
        try:
            return self._observe_inputs(pv, grid, meter, command, dac_reason, now,
                                        sync_limit_seconds=sync_limit_seconds, pv_convention=pv_convention)
        except Exception:
            return None

    def _observe_inputs(self, pv, grid, meter, command, dac_reason, now,
                        *, sync_limit_seconds, pv_convention):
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
            'checked_at': now.isoformat(), 'sync_tolerance_seconds': sync_limit_seconds,
            'pv_convention': pv_convention,
            'grid_coverage': grid.get('measurement_coverage') or 'UNKNOWN',
            'pv': diagnostic_report(pv.get('status', 'UNKNOWN'), pv.get('at'), now),
            'pi': diagnostic_report(pi.get('health', 'UNKNOWN'), pi.get('reported_at'), now),
            'po': diagnostic_report(po.get('health', 'UNKNOWN'), po.get('reported_at'), now),
            'boiler': boiler,
            'powers': diagnostic_powers(pv, pi, po, meter, command),
        }
        report_times = [snapshot[key]['reported_at'] for key in ('pv', 'pi', 'po')]
        # Keep both the raw three-source spread and the effective synchronous
        # spread: an unchanged zero on the inactive gPlugK direction is not a
        # second fresh observation and must not skew the acceptance display.
        snapshot['raw_report_spread_seconds'] = (
            round((max(parse_time(at) for at in report_times) -
                   min(parse_time(at) for at in report_times)).total_seconds(), 1)
            if all(report_times) else None)
        if snapshot['grid_coverage'] == 'ONE_RECENT':
            pi_data, po_data = sensors.get('pi') or {}, sensors.get('po') or {}
            if (pi_data.get('health') == 'FRESH' and po_data.get('health') == 'STALE'
                    and po_data.get('kw') == 0):
                report_times = [snapshot['pv']['reported_at'], snapshot['pi']['reported_at']]
            elif (po_data.get('health') == 'FRESH' and pi_data.get('health') == 'STALE'
                    and pi_data.get('kw') == 0):
                report_times = [snapshot['pv']['reported_at'], snapshot['po']['reported_at']]
        if meter is not None:
            report_times.append(boiler['reported_at'])
        snapshot['report_spread_seconds'] = (
            round((max(parse_time(at) for at in report_times) -
                   min(parse_time(at) for at in report_times)).total_seconds(), 1)
            if all(report_times) else None)
        with self._diagnostic_lock:
            self._diagnostic_inputs = snapshot
        self._diagnostic_context.inputs = snapshot
        return snapshot

    def observe_differential_point(self, point):
        """Memory-only telemetry: never feeds back to the allocator or AUTO."""
        with self._diagnostic_lock:
            self._differential.observe(point)

    def record_grid_event(self, grid, command, dac_reason, *, command_observed_at=None):
        """Capture the pre-control ACK for one newly reported grid sample.

        Called by the control worker BEFORE it may issue the next DAC write;
        this is an independent, read-only copy for energy attribution.
        """
        try:
            sensors = grid['sensors']
            fresh = [parse_time(sensors[k]['reported_at']) for k in ('pi', 'po')
                     if (sensors.get(k) or {}).get('health') == 'FRESH']
            if grid.get('status') != 'OK' or not fresh:
                return False
            at = max(fresh)
        except (KeyError, ValueError, TypeError):
            return False
        overflow = False
        with self._diagnostic_lock:
            if self._last_grid_event_at is not None and at <= self._last_grid_event_at:
                return False
            self.grid_event_mode = True
            self._last_grid_event_at = at
            overflow = len(self._grid_events) == self._grid_events.maxlen
            if overflow:
                # Dropped events make the intervening history unprovable.
                self._grid_events.clear()
            self._grid_events.append((at, deepcopy(grid), command, dac_reason, command_observed_at))
        if overflow:
            self.previous = None
            with self._diagnostic_lock:
                self._diagnostic_inputs = None
            self.reject('GRID_EVENT_QUEUE_OVERFLOW', inputs=None)
        return True

    def _consume_conventional_zero(self, pv, meter, options, now):
        # No time or sample is invented for gPlugK. The zero is accounting only.
        if self._convention_since is None:
            try:
                cutoff = min(now, parse_time(pv.get('valid_until'))) if pv.get('status') == 'STALE' else now
            except (TypeError, ValueError):
                cutoff = now
            self._convention_since = cutoff
            self.previous = None
        with self._diagnostic_lock:
            self._pv_events.clear()
            self._last_pv_event_at = None
            events = tuple(self._grid_events)
            self._grid_events.clear()
        for at, grid, command, reason, command_seen in events:
            if not self._convention_since <= at <= now:
                continue
            estimate = {'status': 'OK', 'value': 0., 'at': at.isoformat(),
                        'valid_until': now.isoformat(), 'observed_at': now.isoformat()}
            # Record the actual missing/stale PV observation, not the synthetic
            # accounting zero or the previous event's inputs.
            self.observe_inputs(pv, grid, meter, command, reason, now,
                                sync_limit_seconds=BALANCE_SYNC_SECONDS, pv_convention=True)
            def reject(code):
                self.reject(reason if code == 'DAC_ESTIMATE_UNAVAILABLE' and reason else code, at=now)
            sample = synchronized_sample(estimate, grid, meter, command, options, now, reject,
                                         sync_limit_seconds=BALANCE_SYNC_SECONDS,
                                         grid_anchor=True, command_observed_at=command_seen)
            if sample is not None:
                sample[7]['conventional_zero'] = True
            self.observe(sample)
        return None

    def consume_grid_events(self, pv, meter, options, now):
        """Pair queued network events with nearby PV reports; no controls.

        No network report is counted twice. Missing/remote PV observations
        expire without inventing energy, while a newer PV sample can match an
        older (but still fresh) network event within the 30-second bound.
        """
        if (options.get('pv_self_consumption_topology_verified')
                and pv.get('status') in ('UNAVAILABLE', 'ERROR', 'STALE')):
            return self._consume_conventional_zero(pv, meter, options, now)
        if self._convention_since is not None:
            self._convention_since = None
            self.previous = None
        if pv.get('status') != 'OK':
            with self._diagnostic_lock:
                self._pv_events.clear()
                self._grid_events.clear()
                self._last_pv_event_at = None
                self._diagnostic_inputs = None
            self.previous = None
            self.reject('PV_INVALID_OR_STALE', at=now, inputs=None)
            return None
        try:
            pv_at = parse_time(pv['at']) if pv.get('status') == 'OK' else None
        except (ValueError, TypeError):
            pv_at = None
        with self._diagnostic_lock:
            if (pv_at is not None and (self._last_pv_event_at is None
                                       or pv_at > self._last_pv_event_at)):
                self._pv_events.append((pv_at, deepcopy(pv)))
                self._last_pv_event_at = pv_at
        latest_sample = None
        while True:
            with self._diagnostic_lock:
                if not self._grid_events:
                    break
                at, grid, command, reason, command_seen = self._grid_events[0]
                candidate = (min(self._pv_events, key=lambda item: abs((item[0]-at).total_seconds()))
                             if self._pv_events else None)
                eligible = (candidate is not None and
                            abs((candidate[0]-at).total_seconds()) <= BALANCE_SYNC_SECONDS)
                expired = ((now-at).total_seconds() > options['max_age_seconds'] or
                           (candidate is not None and
                            (candidate[0]-at).total_seconds() > BALANCE_SYNC_SECONDS))
                if not eligible and not expired:
                    break
                self._grid_events.popleft()
            if not eligible:
                self.previous = None
                self.observe_inputs(pv, grid, meter, command, reason, now,
                                    sync_limit_seconds=BALANCE_SYNC_SECONDS)
                self.reject('GRID_EVENT_NO_PV_PAIR', at=now)
                continue
            paired_pv = candidate[1]
            self.observe_inputs(paired_pv, grid, meter, command, reason, now,
                                sync_limit_seconds=BALANCE_SYNC_SECONDS)

            def reject(code):
                self.reject(reason if code == 'DAC_ESTIMATE_UNAVAILABLE' and reason else code)

            sample = synchronized_sample(paired_pv, grid, meter, command,
                                         options, now, reject,
                                         sync_limit_seconds=BALANCE_SYNC_SECONDS,
                                         grid_anchor=True, command_observed_at=command_seen,
                                         on_qualified_powers=self.observe_differential_point)
            self.observe(sample)
            if sample is not None:
                latest_sample = sample
        return latest_sample

    def observe(self, sample):
        inputs = getattr(self._diagnostic_context, 'inputs', None)
        interval = None
        def reject(reason, *, at=None):
            self.reject(reason, at=at, inputs=inputs, interval=interval)
        previous = self.previous
        self.previous = sample
        if sample is None or previous is None:
            if sample is not None:
                try:
                    with self._diagnostic_lock:
                        self._diagnostic_last_event = {
                            'reason': 'WAITING_NEXT_SAMPLE',
                            'at': (inputs or {}).get('checked_at'),
                            'inputs': deepcopy(inputs), 'interval': None}
                except Exception:
                    pass
            return
        end, reports, parts, source, revision, epoch, grid = sample[:7]
        metadata = sample[7] if len(sample) > 7 else {}
        start, old_reports, old_parts, old_source, old_revision, old_epoch, old_grid = previous[:7]
        try:
            interval = {'start_at': start.isoformat(), 'end_at': end.isoformat()}
        except Exception:
            interval = None
        old_metadata = previous[7] if len(previous) > 7 else {}
        if old_reports == reports and (old_source, old_revision, old_epoch) == (source, revision, epoch):
            reject('TIMESTAMPS_UNCHANGED')
            return
        if not 0 < (end - start).total_seconds() <= MAX_GAP:
            reject('INTERVAL_INVALID_OR_TOO_LONG')
            return
        if len(reports) != len(old_reports) or not all(
                after > before for after, before in zip(reports, old_reports)):
            reject('TIMESTAMP_NOT_ADVANCING')
            return
        if source != old_source:
            reject('COMMAND_OR_SOURCE_CHANGED')
            return
        if epoch != old_epoch or grid * old_grid < 0:
            reject('GRID_DIRECTION_OR_EPOCH_CHANGED')
            return

        left, left_parts = start, old_parts
        if revision != old_revision:
            # The current DAC ACK gives a reliable bound for the *last*
            # command only. Earlier transitions may have occurred, so discard
            # the prefix and integrate only after that ACK, never across it.
            if (source != 'estimated' or not isinstance(revision, tuple)
                    or not isinstance(old_revision, tuple) or
                    len(revision) != 2 or len(old_revision) != 2 or
                    revision[0] != old_revision[0]):
                reject('COMMAND_OR_SOURCE_CHANGED')
                return
            try:
                changed_at = revision[1]
                if not start < changed_at < end:
                    raise ValueError('Command transition cannot be clipped')
                fraction = (changed_at-start)/(end-start)
                old_pv = sum(old_parts[i] for i in (0, 1, 3))
                new_pv = metadata['pv_w']
                new_boiler = metadata['boiler_w']
                pv_at = old_pv + (new_pv-old_pv)*fraction
                grid_at = old_grid + (grid-old_grid)*fraction
                left_parts = allocate(pv_at, grid_at, new_boiler)
                if left_parts is None:
                    raise ValueError('Invalid interpolated transition')
            except (ValueError, TypeError, KeyError, ZeroDivisionError):
                reject('COMMAND_TRANSITION_UNCOVERED')
                return
            left = changed_at

        try:
            interval = {'start_at': left.isoformat(), 'end_at': end.isoformat()}
        except Exception:
            interval = None

        # A one-direction zero inference is never presented as two fresh
        # measurements. Keep its provenance in the existing source column.
        inferred_zero = ('ONE_RECENT' in (metadata.get('coverage'),
                                          old_metadata.get('coverage')))
        asynchronous = bool(metadata.get('asynchronous') or old_metadata.get('asynchronous'))
        stored_source = source + ('_derived_zero' if inferred_zero else '') + (
            '_asynchronous' if asynchronous else '')

        # Linear interpolation also allows exact clipping at Swiss midnight.
        # Store endpoint powers together so daylight-saving days use elapsed UTC seconds.
        if metadata.get('conventional_zero'):
            if not old_metadata.get('available_at') or not metadata.get('available_at'):
                reject('PV_CONVENTION_RECEIPT_MISSING')
                return
            available = max(old_metadata['available_at'], metadata['available_at'])
            with self.store.lock, self.store.db:
                cursor = self.store.db.execute('''INSERT OR IGNORE INTO boiler_grid_convention_v1
                    VALUES(?,?,?,?,?,?,?,?)''', (end.isoformat(), left.isoformat(),
                        *(json.dumps([a,b]) for a,b in zip(left_parts, parts)),
                        stored_source + CONVENTIONAL_ZERO, available.astimezone(timezone.utc).isoformat()))
            reject('PV_CONVENTION_INTERVAL_ACCEPTED' if cursor.rowcount else 'INTERVAL_DUPLICATE',
                        at=end)
            return
        with self.store.lock, self.store.db:
            cursor = self.store.db.execute('''INSERT OR IGNORE INTO daily_energy_balance_v1
                VALUES(?,?,?,?,?,?,?)''', (end.isoformat(), left.isoformat(),
                    *(json.dumps([a, b]) for a, b in zip(left_parts, parts)), stored_source))
            if cursor.rowcount and old_metadata.get('available_at') and metadata.get('available_at'):
                available = max(old_metadata['available_at'], metadata['available_at'])
                self.store.db.execute('INSERT INTO strict_interval_receipts_v1 VALUES (?,?)',
                                      (end.isoformat(), available.astimezone(timezone.utc).isoformat()))
        reject('INTERVAL_ACCEPTED' if cursor.rowcount else 'INTERVAL_DUPLICATE')

    def daily(self, now, *, known_by=None):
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
                'last_balance_inconsistent': (deepcopy(self._diagnostic_last_inconsistent)
                                              if self._diagnostic_last_inconsistent else None),
                'differential': self._differential.status(),
            }
        latest = self.previous
        with closing(sqlite3.connect(self.store.path.absolute().as_uri() + '?mode=ro',
                                     uri=True, timeout=5)) as db:
            rows = strict_rows(db, 'ledger.*', (start.isoformat(), now.isoformat()), known_by)
        totals = [0.] * 4
        cursor = start
        continuous = True
        estimated = False
        inferred_zero = False
        asynchronous = False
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
            estimated |= values[4].startswith('estimated')
            inferred_zero |= '_derived_zero' in values[4]
            asynchronous |= '_asynchronous' in values[4]
            cursor = right
        if cursor > start:
            result['balance_through'] = cursor.isoformat()
            result['balance_from'] = first.isoformat()
            other, solar, grid, injection = totals
            result.update(covered_provided_kwh=solar + grid, covered_pv_kwh=solar,
                          covered_grid_kwh=grid, covered_production_kwh=other + solar + injection,
                          covered_other_pv_kwh=other, covered_injection_kwh=injection,
                          balance_source=('Commande DAC confirmée et étalonnée (estimation)'
                                          if estimated else 'Mesure dédiée du boiler') +
                          (' · zéro du canal réseau inactif déduit (ONE_RECENT)'
                           if inferred_zero else '') +
                          (' · synchronisation PV/réseau jusqu’à 30 s (estimation)'
                           if asynchronous else ''))
        # A later live anchor (or a restart) cannot change the end of a
        # historical sum. The frozen total extends only through the last
        # contiguous, recently measured interval with both receipts.
        at_last = known_by is not None or (latest is not None and cursor == latest[0])
        complete = (continuous and at_last
                    and cursor > start and now - cursor <= timedelta(seconds=MAX_GAP))
        result['balance_complete'] = complete
        if complete:
            other, solar, grid, injection = totals
            result.update(balance_status='Couverture complète jusqu’au dernier relevé',
                          balance_source=('Commande DAC confirmée et étalonnée (estimation)'
                                          if estimated else 'Mesure dédiée du boiler') +
                          (' · zéro du canal réseau inactif déduit (ONE_RECENT)'
                           if inferred_zero else '') +
                          (' · synchronisation PV/réseau jusqu’à 30 s (estimation)'
                           if asynchronous else ''),
                          provided_kwh=solar + grid, pv_kwh=solar, grid_kwh=grid,
                          production_kwh=other + solar + injection, other_pv_kwh=other,
                          injection_kwh=injection, through=cursor.isoformat())
        elif cursor > start:
            result['balance_status'] = 'Données partielles : périodes non couvertes ou dernier relevé ancien'
        return result
