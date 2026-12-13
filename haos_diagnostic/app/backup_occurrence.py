"""Durable occurrence reservation for a future bounded backup.

This module has no output, clock, or controller integration. Reservations are
consumed before an authorization could be issued, including after a crash.
"""
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
import json


class OccurrenceStore:
    def __init__(self, path):
        self.path = path

    def _open(self, *, create=False):
        uri = Path(self.path).resolve().as_uri() + ('?mode=rwc' if create else '?mode=rw')
        connection = sqlite3.connect(uri, timeout=0, isolation_level=None, uri=True)
        connection.execute('PRAGMA synchronous=FULL')
        connection.execute('PRAGMA busy_timeout=0')
        return connection

    def initialize(self, *, create=False):
        # No startup may recreate a missing latch by accident. The explicit
        # creation mode is not wired to an endpoint or to startup.
        try:
            db = self._open(create=create)
        except sqlite3.OperationalError:
            if not create and not Path(self.path).exists():
                return False
            raise
        with closing(db):
            if not create and not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='backup_occurrence_v1'").fetchone():
                return False
            db.execute('CREATE TABLE IF NOT EXISTS backup_occurrence_v1 ('
                       'id INTEGER PRIMARY KEY CHECK(id=1), '
                       'last_occurrence TEXT, fresh_since INTEGER NOT NULL CHECK(fresh_since IN (0,1)), '
                       'last_observation TEXT, last_reservation_at TEXT, plan_payload TEXT)')
            columns = {row[1] for row in db.execute('PRAGMA table_info(backup_occurrence_v1)')}
            if 'last_observation' not in columns:
                db.execute('ALTER TABLE backup_occurrence_v1 ADD COLUMN last_observation TEXT')
                # An old latch does not prove when its last measurement arrived.
                db.execute('UPDATE backup_occurrence_v1 SET fresh_since=0')
            if 'last_reservation_at' not in columns:
                db.execute('ALTER TABLE backup_occurrence_v1 ADD COLUMN last_reservation_at TEXT')
                db.execute('UPDATE backup_occurrence_v1 SET fresh_since=0')
            if 'plan_payload' not in columns:
                db.execute('ALTER TABLE backup_occurrence_v1 ADD COLUMN plan_payload TEXT')
            db.execute('INSERT OR IGNORE INTO backup_occurrence_v1 '
                       '(id,last_occurrence,fresh_since) VALUES (1,NULL,0)')
            return True

    def note_valid_measurement(self, observed_at, received_at):
        """Record a strictly newer independently validated measurement timestamp."""
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None:
            raise ValueError('Horodatage de mesure requis')
        if not isinstance(received_at, datetime) or received_at.tzinfo is None:
            raise ValueError('Horodatage de réception requis')
        measured = observed_at.astimezone(timezone.utc)
        received = received_at.astimezone(timezone.utc)
        if measured > received:
            raise ValueError('Mesure future interdite')
        stamp = measured.isoformat(timespec='microseconds')
        receipt = received.isoformat(timespec='microseconds')
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                row = db.execute('SELECT last_observation,last_reservation_at,last_occurrence FROM backup_occurrence_v1 WHERE id=1').fetchone()
                if (row is None or ((row[0] is None or stamp > row[0]) and
                                    (row[2] is None or (row[1] is not None and stamp > row[1] and receipt > row[1])))):
                    db.execute('INSERT INTO backup_occurrence_v1 '
                               '(id,last_occurrence,fresh_since,last_observation) VALUES (1,NULL,1,?) '
                               'ON CONFLICT(id) DO UPDATE SET fresh_since=1,last_observation=excluded.last_observation',
                               (stamp,))
                db.execute('COMMIT')
            except Exception:
                db.execute('ROLLBACK')
                raise

    def reserve(self, occurrence, reserved_at, *, plan=None):
        """Persist the latch before any use; a duplicate fails across restarts."""
        if not isinstance(occurrence, str) or date.fromisoformat(occurrence).isoformat() != occurrence:
            raise ValueError('Date locale invalide')
        if not isinstance(reserved_at, datetime) or reserved_at.tzinfo is None:
            raise ValueError('Horodatage de réservation requis')
        stamp = reserved_at.astimezone(timezone.utc).isoformat(timespec='microseconds')
        payload = json.dumps(plan, allow_nan=False, sort_keys=True) if plan is not None else None
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                row = db.execute('SELECT last_occurrence,fresh_since,last_observation,last_reservation_at FROM backup_occurrence_v1 WHERE id=1').fetchone()
                # A missing record or recreated database cannot authorize.
                permitted = (row is not None and row[1] == 1 and row[2] is not None and
                             (row[0] is None or (occurrence > row[0] and row[3] is not None
                                                  and stamp > row[3])))
                if permitted:
                    db.execute('INSERT INTO backup_occurrence_v1 (id,last_occurrence,fresh_since,last_reservation_at,plan_payload) VALUES (1,?,0,?,?) '
                               'ON CONFLICT(id) DO UPDATE SET last_occurrence=excluded.last_occurrence, fresh_since=0, last_reservation_at=excluded.last_reservation_at, plan_payload=excluded.plan_payload',
                               (occurrence,stamp,payload))
                db.execute('COMMIT')
                return permitted
            except Exception:
                db.execute('ROLLBACK')
                raise

    def reservation_matches(self, occurrence, reserved_at, *, plan):
        """Fail closed if the committed reservation is absent or was changed."""
        stamp = reserved_at.astimezone(timezone.utc).isoformat(timespec='microseconds')
        payload = json.dumps(plan, allow_nan=False, sort_keys=True)
        with closing(self._open()) as db:
            row = db.execute('SELECT last_occurrence,fresh_since,last_reservation_at,plan_payload '
                             'FROM backup_occurrence_v1 WHERE id=1').fetchone()
        return row == (occurrence, 0, stamp, payload)
