"""Independent boiler accounting from diagnostic observations only."""
from collections import Counter, deque
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import logging
from math import isclose, isfinite
import sqlite3
from threading import Lock
from time import monotonic_ns

from .comfort_energy import MAX_GAP, ZONE
from .history_store import parse_time
from .energy_balance import CONVENTIONAL_ZERO, strict_rows
from .export_solar_evidence import export_evidence, export_pair, nonoverlapping_export, _witness_emit

UTC = timezone.utc
WS_PER_KWH = 3_600_000
DAC_GAP = 6
FLUSH_INTERVAL = timedelta(seconds=30)
RETENTION = timedelta(hours=72)
PRUNE_INTERVAL = timedelta(hours=1)
PENDING_LIMIT = 120
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reading:
    at: datetime
    status: str
    source: str = ''
    watts: float = 0
    identity: tuple = ()
    tick: int = 0
    writes: int = 0
    started: int = 0
    ack: int = 0
    ttl: float = 0
    origin_key: tuple | None = None


def dac_reading(output, max_age, *, fault=False, backup=False):
    """Copy existing evidence without waiting for a control write."""
    if not output.lock.acquire(blocking=False):
        return Reading(datetime.now(UTC), 'OUTPUT_BUSY')
    try:
        at, tick = datetime.now(UTC), monotonic_ns()
        i2c = output.last_i2c or {}
        command = output.energy_command
        curve = output.power_curve
        mode, revision = output.mode, output.revision
        writes = output.i2c_writes
        enabled, suspended = output.enabled, output.auto_suspended
        requested = output.requested_ma
        error = output.error
        dac = output.dac.snapshot()
    finally:
        output.lock.release()

    if fault or error or i2c.get('result') in ('ERROR', 'NACK'):
        return Reading(at, 'DAC_FAILED')
    if not command or i2c.get('result') != 'ACK':
        return Reading(at, 'ACK_ABSENT')
    started, ack = i2c['start_ns'], i2c['end_ns']
    if not 0 <= started <= ack <= tick:
        return Reading(at, 'INCOMPATIBLE')
    if (tick - ack) / 1e9 > max_age:
        return Reading(at, 'ACK_EXPIRED')
    current = command[0]
    if dac['driver'] != 'gp8600' or current != requested or current != dac['last_acknowledged_ma']:
        return Reading(at, 'INCOMPATIBLE')
    # A successful explicit zero write (including fallback) is separate
    # from a driver initialization or a mere request of zero watts.
    if current == 0:
        watts, status = 0., 'ZERO_CONFIRMED'
    else:
        if mode not in ('AUTO_REEL', 'MANUEL_REEL') or not enabled or suspended or not dac['ready']:
            return Reading(at, 'MODE_BOUNDARY')
        if curve is None or not curve.validated:
            return Reading(at, 'CALIBRATION_UNAVAILABLE')
        watts = curve.power_for_current(current)
        if watts is None:
            return Reading(at, 'INCOMPATIBLE')
        status = 'ZERO_CONFIRMED' if watts == 0 else 'BACKUP_CONFIRMED' if backup else 'DAC_CONFIRMED'
    identity = mode, revision, curve.points if curve and curve.validated else None
    return Reading(at, status, 'estimated', watts, identity, tick, writes, started, ack, max_age)


def meter_reading(item, now):
    if item.get('status') != 'OK':
        return None
    at = parse_time(item['at'])
    if not at <= now <= parse_time(item['valid_until']):
        return None
    watts = item['value']
    return Reading(at, 'ZERO_CONFIRMED' if watts == 0 else 'METER_CONFIRMED',
                   'measured', watts, (item['entity_id'], item['original_unit']),
                   ttl=(parse_time(item['valid_until']) - at).total_seconds())


def segments(old, new):
    """Return supported pieces and a continuity status for this pair."""
    if old is None:
        return [], 'SESSION_START'
    if not old.source or not new.source:
        return [], 'EVIDENCE_MISSING'
    if old.source != new.source:
        return [], 'SOURCE_BOUNDARY'
    if old.identity != new.identity:
        return [], 'MODE_OR_CALIBRATION_BOUNDARY' if new.source == 'estimated' else 'INCOMPATIBLE'
    width = (new.at - old.at).total_seconds()
    if new.source == 'measured':
        if width == 0 and old.watts == new.watts:
            return [], 'WAITING_METER_REPORT'
        if width <= 0:
            return [], 'INCOMPATIBLE'
        if width > min(MAX_GAP, old.ttl):
            return [], 'GAP'
        return [(old.at, new.at, old.watts, new.watts)], 'COVERED'

    ticks = (new.tick - old.tick) / 1e9
    if not 0 < ticks <= DAC_GAP or not 0 < width or abs(width - ticks) > 0.05:
        return [], 'GAP_OR_CLOCK_CHANGE'
    old_expiry = old.at + timedelta(seconds=(old.ack - old.tick) / 1e9 + old.ttl)
    if new.writes == old.writes:
        if new.ack != old.ack or new.watts != old.watts:
            return [], 'INCOMPATIBLE'
        end = min(new.at, old_expiry)
        return ([(old.at, end, old.watts, old.watts)] if old.at < end else [],
                'COVERED' if end == new.at else 'ACK_COVERAGE_LIMIT')
    if new.writes < old.writes or not old.tick <= new.started <= new.ack <= new.tick:
        return [], 'INCOMPATIBLE'

    def wall(tick):
        return new.at - timedelta(seconds=(new.tick - tick) / 1e9)

    result = []
    if new.writes == old.writes + 1:
        stop = min(wall(new.started), old_expiry)
        if old.at < stop:
            result.append((old.at, stop, old.watts, old.watts))
    if wall(new.ack) < new.at:
        result.append((max(old.at, wall(new.ack)), new.at, new.watts, new.watts))
    return result, 'WRITE_BOUNDARY' if new.writes == old.writes + 1 else 'INTERMEDIATE_WRITES_UNKNOWN'


def power_at(left, right, pair, when):
    return pair[0] + (pair[1] - pair[0]) * ((when - left) / (right - left))


class BoilerEnergy:
    """Batch transient intervals into a sidecar, separate from frozen archives."""

    def __init__(self, store):
        self.history_path = store.path.absolute()
        self.path = self.history_path.with_name(self.history_path.name + '.boiler-energy-v1.sqlite3')
        self.previous = None
        self.last_observed = None
        self.meter_not_before = None
        self.last_event = None
        self.last_event_date = None
        self.pending = deque(maxlen=PENDING_LIMIT)
        self.pending_lock = Lock()
        self.flush_due = self.prune_due = None
        self.initialized = False
        self.export_previous = None
        self.export_identity = None
        self.export_pending = deque(maxlen=PENDING_LIMIT)
        self.origin_pending = deque(maxlen=PENDING_LIMIT)

    @staticmethod
    def initialize(db):
        db.execute('PRAGMA journal_mode=WAL')
        db.execute("""CREATE TABLE IF NOT EXISTS boiler_energy_segments_v1(
            start_at TEXT PRIMARY KEY, end_at TEXT NOT NULL,
            start_w REAL NOT NULL, end_w REAL NOT NULL, source TEXT NOT NULL,
            observed_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS export_solar_evidence_v1(
            start_at TEXT PRIMARY KEY, end_at TEXT NOT NULL, power_w REAL NOT NULL,
            available_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS boiler_energy_events_v1(
            observed_at TEXT PRIMARY KEY, status TEXT NOT NULL, continuity TEXT NOT NULL,
            meter_status TEXT NOT NULL)""")

    @staticmethod
    def initialize_origin(db):
        db.execute("""CREATE TABLE IF NOT EXISTS boiler_energy_origin_v1(
            start_at TEXT PRIMARY KEY, end_at TEXT NOT NULL,
            origin TEXT NOT NULL, observed_at TEXT NOT NULL)""")

    def capture_export(self, grid, command, reading, options, now, state, new_report):
        """Only memory operations on the control thread; persistence is deferred."""
        valid = (reading is not None and reading.status == 'DAC_CONFIRMED' and
                 reading.source == 'estimated' and command is not None and
                 command[0] == reading.watts and command[3][0] == reading.identity[1] and
                 reading.identity[0] == 'AUTO_REEL' and state == 'AUTO_READY')
        if not valid:
            self.export_previous = self.export_identity = None
            return
        # Receipt time cannot precede the atomic DAC observation, even when
        # the control cycle was timestamped a few milliseconds earlier.
        now = max(now, reading.at)
        identity = (reading.identity, reading.writes, reading.ack, grid.get('balance_grid_epoch'))
        if self.export_identity != identity:
            self.export_previous = None
            self.export_identity = identity
        ack_at = reading.at - timedelta(seconds=(reading.tick - reading.ack) / 1e9)
        if self.export_previous is not None:
            old_ack = self.export_previous.ack_at
            if abs((old_ack - ack_at).total_seconds()) > 0.05:
                self.export_previous = None
            else:
                ack_at = old_ack
        if not new_report:
            return
        command = (command[0], command[1], command[2], (identity,))
        proof = export_evidence(grid, command, options, now, available_at=now,
                                ack_at=ack_at, mode='AUTO_REEL', state=state)
        pair = export_pair(self.export_previous, proof, MAX_GAP)
        self.export_previous = proof
        if pair:
            with self.pending_lock:
                self.export_pending.append(pair)

    def observe(self, reading, observed, meter_status):
        if self.last_observed is not None and observed <= self.last_observed:
            self.previous = None
            return
        if reading.source != 'measured':
            self.meter_not_before = observed
        elif self.meter_not_before is not None and reading.at <= self.meter_not_before:
            reading = Reading(observed, 'METER_REPORT_BEFORE_BOUNDARY')
        previous = self.previous
        pieces, continuity = segments(previous, reading)
        self.previous = None if continuity == 'INCOMPATIBLE' else reading
        self.last_observed = observed
        event = reading.status, continuity, meter_status
        day = observed.astimezone(ZONE).date()
        stamp = observed.isoformat()
        event_row = (stamp, *event) if (event, day) != (self.last_event, self.last_event_date) else None
        rows = [(left.isoformat(), right.isoformat(), a, b, reading.source, stamp)
                for left, right, a, b in pieces if left < right]
        if rows or event_row:
            with self.pending_lock:
                self.pending.append((rows, event_row))
                # Tag only pieces already admitted by segments().  At a write
                # boundary the old and new ACK each prove their own side; the
                # I2C write itself and any intermediate writes remain uncovered.
                if previous is not None and reading.source == 'estimated':
                    for left, right, _, _ in pieces:
                        origin = None
                        if reading.writes == previous.writes:
                            if previous.ack == reading.ack and previous.origin_key == reading.origin_key:
                                origin = reading.origin_key
                        elif reading.writes > previous.writes:
                            start = reading.at - timedelta(seconds=(reading.tick-reading.started)/1e9)
                            ack = reading.at - timedelta(seconds=(reading.tick-reading.ack)/1e9)
                            if reading.writes == previous.writes+1 and right <= start:
                                origin = previous.origin_key
                            elif left >= ack:
                                origin = reading.origin_key
                        if origin is not None and left < right:
                            self.origin_pending.append((left.isoformat(), right.isoformat(), origin[0], stamp))
            self.last_event, self.last_event_date = event, day

        if self.flush_due is None or observed >= self.flush_due:
            self.flush_due = observed + FLUSH_INTERVAL
            try:
                self.flush(observed)
            except (OSError, sqlite3.Error):
                self.previous = None
                self.last_event = None
                raise

    def flush(self, now):
        """Only the diagnostic writer calls this; readers also see queued samples."""
        with self.pending_lock:
            pending = tuple(self.pending)
            export_pending = tuple(self.export_pending)
            origin_pending = tuple(self.origin_pending)
        prune = self.prune_due is None or now >= self.prune_due
        if not pending and not export_pending and not origin_pending and not prune:
            return
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            if not self.initialized:
                self.initialize(db)
            db.executemany('INSERT OR IGNORE INTO boiler_energy_events_v1 VALUES (?,?,?,?)',
                           (event for _, event in pending if event is not None))
            db.executemany('INSERT OR IGNORE INTO boiler_energy_segments_v1 VALUES (?,?,?,?,?,?)',
                           (row for rows, _ in pending for row in rows))
            db.executemany('INSERT OR IGNORE INTO export_solar_evidence_v1 VALUES (?,?,?,?)',
                           ((a.isoformat(), b.isoformat(), w, c.isoformat()) for a,b,w,c in export_pending))
            # Origin is optional. A bad/old sidecar schema must never roll
            # back the already existing boiler accounting transaction.
            try:
                db.execute('SAVEPOINT optional_origin')
                self.initialize_origin(db)
                db.executemany('INSERT OR IGNORE INTO boiler_energy_origin_v1 VALUES (?,?,?,?)', origin_pending)
                if prune:
                    db.execute('DELETE FROM boiler_energy_origin_v1 WHERE end_at < ?', ((now - RETENTION).isoformat(),))
                db.execute('RELEASE optional_origin')
            except sqlite3.Error:
                try:
                    db.execute('ROLLBACK TO optional_origin')
                    db.execute('RELEASE optional_origin')
                except sqlite3.Error:
                    pass
                LOG.warning('Provenance comptable indisponible')
            if prune:
                cutoff = (now - RETENTION).isoformat()
                db.execute('DELETE FROM boiler_energy_segments_v1 WHERE start_at < ? AND end_at < ?',
                           (cutoff, cutoff))
                db.execute('DELETE FROM boiler_energy_events_v1 WHERE observed_at < ?', (cutoff,))
                db.execute('DELETE FROM export_solar_evidence_v1 WHERE end_at < ?', (cutoff,))
        self.initialized = True
        if prune:
            self.prune_due = now + PRUNE_INTERVAL
        with self.pending_lock:
            self.pending.clear()
            for _ in export_pending:
                self.export_pending.popleft()
            for _ in origin_pending:
                self.origin_pending.popleft()

    def origin_spans(self, now):
        """Stream and compact optional surplus provenance available by cutoff."""
        now = now.astimezone(UTC)
        start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        with self.pending_lock:
            pending_segments = {(row[0], row[1]) for rows, _ in self.pending for row in rows}
            pending = {r[0]:r for r in self.origin_pending if (r[0],r[1]) in pending_segments
                       and start.isoformat()<r[1]<=now.isoformat() and r[3]<=now.isoformat()}
        merged=[]
        def append(row):
            if row[2]!='SURPLUS': return True
            if merged and merged[-1][1]==row[0]:
                merged[-1]=(merged[-1][0],row[1],'SURPLUS',max(merged[-1][3],row[3]))
            else:
                merged.append(row)
            return len(merged)<=4096
        if self.path.is_file():
            with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='boiler_energy_origin_v1'").fetchone():
                    cursor = db.execute("""SELECT o.start_at,o.end_at,o.origin,o.observed_at
                        FROM boiler_energy_origin_v1 o JOIN boiler_energy_segments_v1 s
                        ON s.start_at=o.start_at AND s.end_at=o.end_at AND s.source='estimated'
                        WHERE o.end_at>? AND o.end_at<=? AND o.observed_at<=?
                        ORDER BY o.start_at""", (start.isoformat(),now.isoformat(),now.isoformat()))
                    for row in cursor:
                        pending.pop(row[0],None)
                        if not append(row): return None
        # At most 120 pending rows; a final sort handles concurrent flushes.
        combined=sorted([*merged,*pending.values()])
        merged=[]
        for row in combined:
            if not append(row): return None
        return merged

    def origin_spans_packed(self, now):
        """Read ordered, confirmed surplus intervals in bounded packed form.

        Beyond the bound, retain the proven prefix; never relabel it. The
        unobserved suffix remains eligible only for the ordinary fallback.
        """
        from array import array
        from heapq import merge
        now = now.astimezone(UTC)
        start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        with self.pending_lock:
            segments = {(row[0], row[1]) for rows, _ in self.pending for row in rows}
            pending = sorted((r for r in self.origin_pending if (r[0],r[1]) in segments
                              and start.isoformat()<r[1]<=now.isoformat() and r[3]<=now.isoformat()), key=lambda r:r[0])
        output=array('d'); last_start=None
        def collect(db_rows):
            nonlocal last_start
            for a,b,kind,observed in merge(db_rows,pending,key=lambda r:r[0]):
                if a == last_start: continue  # database entry wins duplicate
                last_start=a
                if kind != 'SURPLUS': continue
                left,right=parse_time(a).timestamp(),parse_time(b).timestamp()
                if left>=right or (output and left<output[-1]): raise ValueError('overlapping origin intervals')
                if output and left==output[-1]: output[-1]=right
                elif len(output)<172800: output.extend((left,right))
                else: break
        if self.path.is_file():
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='boiler_energy_origin_v1'").fetchone():
                    rows=db.execute("""SELECT o.start_at,o.end_at,o.origin,o.observed_at
                        FROM boiler_energy_origin_v1 o JOIN boiler_energy_segments_v1 s
                        ON s.start_at=o.start_at AND s.end_at=o.end_at AND s.source='estimated'
                        WHERE o.end_at>? AND o.end_at<=? AND o.observed_at<=? ORDER BY o.start_at""",
                        (start.isoformat(),now.isoformat(),now.isoformat()))
                    collect(rows)
                else: collect(())
        else: collect(())
        return output

    def daily(self, now, *, attribute, known_by=None, observer=None, unattributed_observer=None, witness=None):
        # One-shot, per-attempt context; absent by default and never global.
        if witness is not None:
            try:
                if witness.claim() is not True:
                    witness = None
            except Exception:
                try:
                    witness.cancel('OBSERVER_ERROR')
                except Exception:
                    pass
                witness = None
        if witness is not None and not attribute and not getattr(witness, 'allow_unqualified', False):
            _witness_emit(witness, 'cancel', 'NOT_APPLICABLE')
            witness = None
        try:
            result = self._daily_impl(now, attribute=attribute, known_by=known_by, observer=observer,
                                      unattributed_observer=unattributed_observer, witness=witness)
            if witness is not None:
                _witness_emit(witness, 'finish')
            return result
        except Exception:
            if witness is not None:
                _witness_emit(witness, 'cancel', 'ACCOUNTING_ERROR')
            raise

    def _daily_impl(self, now, *, attribute, known_by, observer, unattributed_observer, witness):
        now = now.astimezone(UTC)
        start = now.astimezone(ZONE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        bounds = start.isoformat(), now.isoformat()
        low = (start - timedelta(seconds=MAX_GAP)).isoformat()
        # Copy the queue before opening the read transaction: a concurrent commit
        # may yield duplicates, which the primary-key merge below removes.
        with self.pending_lock:
            pending = tuple(self.pending)
            pending_export = tuple(self.export_pending)
        rows, event, exports = [], None, []
        if self.path.is_file():
            with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
                db.execute('BEGIN')
                rows = db.execute("""SELECT start_at,end_at,start_w,end_w,source
                    FROM boiler_energy_segments_v1 WHERE start_at>=? AND end_at>?
                        AND end_at<=? AND observed_at<=? ORDER BY start_at""",
                                  (low, *bounds, bounds[1])).fetchall()
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='export_solar_evidence_v1'").fetchone():
                    exports = [(parse_time(a), parse_time(b), p, parse_time(t)) for a,b,p,t in
                               db.execute('SELECT start_at,end_at,power_w,available_at FROM export_solar_evidence_v1 WHERE end_at>? AND end_at<=?',bounds)]
                event = db.execute("""SELECT observed_at,status,continuity,meter_status
                    FROM boiler_energy_events_v1 WHERE observed_at BETWEEN ? AND ?
                    ORDER BY observed_at DESC LIMIT 1""", bounds).fetchone()
        exports.extend(pending_export)
        by_start = {row[0]: row for row in rows}
        for queued, status in pending:
            for begin, end, a, b, source, stamp in queued:
                if begin >= low and bounds[0] < end <= bounds[1] and stamp <= bounds[1]:
                    by_start.setdefault(begin, (begin, end, a, b, source))
            if status and bounds[0] <= status[0] <= bounds[1] and (event is None or status[0] > event[0]):
                event = status
        rows = [by_start[key] for key in sorted(by_start)]
        qualified = []
        qualified_ok = True
        if attribute:
            try:
                qualified = self.qualified_windows(bounds, known_by)
            except (sqlite3.Error, OSError):
                qualified_ok = False
                if witness is not None:
                    _witness_emit(witness, 'cancel', 'INPUT_UNAVAILABLE')
                LOG.warning('Bilan qualifié du boiler illisible')
        windows = []
        cursor = start
        seconds = Counter()
        ws = 0.
        for begin, end, a, b, source in rows:
            left, right = parse_time(begin), parse_time(end)
            clip = max(cursor, left)
            if clip >= right:
                continue
            first = power_at(left, right, (a, b), clip)
            width = (right - clip).total_seconds()
            seconds[source] += width
            ws += (first + b) * width / 2
            windows.append((clip, right, first, b, source))
            cursor = right
        duration = sum(seconds.values())
        if witness is not None:
            for lo, hi, first, last, source in windows:
                _witness_emit(witness, 'window', lo, hi, first, last)
        result = dict(kwh=ws / WS_PER_KWH if duration else None, seconds=duration,
                      source_seconds=dict(seconds), elapsed_seconds=(now-start).total_seconds(),
                      period_start=start.isoformat(), cutoff=now.isoformat(),
                      through=cursor.isoformat() if duration else None,
                      status=event[1] if event else 'ABSENT',
                      observed_at=event[0] if event else None,
                      continuity=event[2] if event else 'ABSENT',
                      meter_status=event[3] if event else None)
        try:
            share = attribution(windows, qualified, observer=observer,
                                unattributed_observer=unattributed_observer, witness=witness)
            if attribute and qualified_ok:
                overlay = nonoverlapping_export(windows, qualified, exports, known_by=known_by or now, witness=witness)
                if overlay['seconds']:
                    if share is None:
                        share = dict(subset_of_boiler_total=True, seconds=0., through=None,
                                     boiler_kwh=0., grid_kwh=0., other_kwh=None, export_kwh=None,
                                     total_kwh=0., unknown_kwh=0.)
                    added = overlay['solar_wh'] / 1000
                    share['boiler_kwh'] += added
                    share['total_kwh'] += added
                    share['seconds'] += overlay['seconds']
                    share['through'] = max(filter(None, [share['through'], overlay['through'].isoformat()]))
                    share['boiler_only_export'] = True
        except (ValueError, TypeError, OverflowError):
            LOG.warning('Données du bilan qualifié incompatibles')
            if witness is not None:
                _witness_emit(witness, 'cancel', 'ACCOUNTING_ERROR')
            share = None
        return result, share

    def qualified_windows(self, bounds, known_by=None):
        with closing(sqlite3.connect(self.history_path.as_uri() + '?mode=ro',
                                     uri=True, timeout=2)) as history:
            columns = 'start_at,end_at,other_pv,solar_boiler,grid_boiler,injection,source'
            strict = strict_rows(history, columns, bounds, known_by)
            if not history.execute('SELECT 1 FROM sqlite_master WHERE type="table" AND name=?',
                                   ('boiler_grid_convention_v1',)).fetchone():
                return strict
            cutoff = known_by.astimezone(UTC).isoformat() if known_by else bounds[1]
            estimates = history.execute(
                f'SELECT {columns} FROM boiler_grid_convention_v1 '
                'WHERE end_at > ? AND end_at <= ? AND available_at <= ? ORDER BY end_at',
                (*bounds, cutoff)).fetchall()
            return sorted(strict + estimates, key=lambda row: (row[1], row[6].endswith(CONVENTIONAL_ZERO)))


def attribution(windows, qualified, observer=None, unattributed_observer=None, witness=None):
    """Reuse qualified allocations only where they match the independent series."""
    seconds = total = solar = grid = other = export = convention_grid = 0.
    through = cursor = None
    index = 0
    for begin, end, *values, source in qualified:
        left, right = parse_time(begin), parse_time(end)
        if witness is not None:
            _witness_emit(witness, 'candidate', left, right)
        if right <= left or (right - left).total_seconds() > MAX_GAP:
            continue
        try:
            pairs = [json.loads(value) for value in values]
            if any(len(pair) != 2 or not all(isfinite(x) and x >= 0 for x in pair) for pair in pairs):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        while index < len(windows) and windows[index][1] <= left:
            index += 1
        for window_index in range(index, len(windows)):
            lo, hi, a, b, method = windows[window_index]
            if lo >= right:
                break
            start, end = max(lo, left, cursor or lo), min(hi, right)
            if start >= end or source.split('_', 1)[0] != method:
                continue
            accum = []
            for when in (start, end):
                parts = [power_at(left, right, pair, when) for pair in pairs]
                house, sun, rest, injection = parts
                watt = power_at(lo, hi, (a, b), when)
                if not isclose(watt, sun + rest, rel_tol=1e-9, abs_tol=1e-6):
                    break
                accum.append((watt, sun, max(0., watt - sun - house), house, injection))
            if len(accum) != 2:
                continue
            if witness is not None:
                _witness_emit(witness, 'accepted_slice', start, end,
                              accum[0][1] + accum[0][2], accum[1][1] + accum[1][2])
                if callable(getattr(witness, 'accepted_parts', None)):
                    _witness_emit(witness, 'accepted_parts', start, end,
                                  accum[0][1], accum[1][1], accum[0][2], accum[1][2])
            width = (end - start).total_seconds()
            t, s, g, o, x = [(v + w) * width / (2 * WS_PER_KWH) for v, w in zip(*accum)]
            if unattributed_observer is not None:
                try:
                    unattributed_observer(start, end, max(0., t-s-g)*1000)
                except Exception:
                    pass  # Optional evidence never changes accounting.
            if observer is not None:
                try:
                    observer(start, end, s * 1000, g * 1000,
                             source.endswith(CONVENTIONAL_ZERO))
                except Exception:
                    pass  # Optional observation cannot affect attribution.
            seconds += width
            total += t
            solar += s
            grid += g
            if source.endswith(CONVENTIONAL_ZERO):
                convention_grid += g
            other += o
            export += x
            through = cursor = end
    return dict(subset_of_boiler_total=True, seconds=seconds, through=through.isoformat() if through else None,
                boiler_kwh=solar, grid_kwh=grid, grid_convention_kwh=convention_grid,
                other_kwh=other, export_kwh=export,
                total_kwh=total, unknown_kwh=max(0., total - solar - grid)) if seconds else None
