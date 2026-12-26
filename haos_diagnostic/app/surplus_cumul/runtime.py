"""Read-only acquisition from the existing history; independent accounting DB."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock, Thread
import logging
import sqlite3
import time

from .service import CumulativeService

LOG = logging.getLogger(__name__)
UTC = timezone.utc
PERIOD = 30
STALE = 2 * PERIOD + 10

class CumulativeRuntime:
    def __init__(self, source_path, ledger_path, stop):
        self.source_path = Path(source_path).absolute()
        self.ledger_path = Path(ledger_path).absolute()
        if self.source_path.resolve() == self.ledger_path.resolve():
            raise ValueError('Le registre doit être indépendant de la source')
        self.stop = stop
        self.io = Lock()
        self.cache_lock = Lock()
        self.cached = {'status': 'initializing'}
        self.last_good = None

    def start(self):
        Thread(target=self.run, name='spv-cumulative', daemon=True).start()

    def _connect(self):
        return sqlite3.connect(self.ledger_path, timeout=1)

    @staticmethod
    def _mark_gap(service):
        service.ledger.db.execute('INSERT INTO pv135_quality VALUES (1,1) ON CONFLICT(id) DO UPDATE SET incomplete=1')
        service.ledger.db.commit()

    def _publish(self, service, now, status):
        data = service.snapshot(now)
        previous_scan = service.ledger.db.execute('SELECT last_scan FROM pv135_collection WHERE id=1').fetchone()
        if not previous_scan and status != 'available' and not data['consumers']:
            data['periods'] = None
        data.update(status=status, observed_at=now.isoformat())
        with self.cache_lock:
            self.cached = data
            if status == 'available':
                self.last_good = time.monotonic()

    def snapshot(self):
        with self.cache_lock:
            data = dict(self.cached)
            if data['status'] == 'available' and (self.last_good is None or time.monotonic() - self.last_good > STALE):
                data['status'] = 'stale'
            return data

    def collect_once(self, now=None):
        now = now or datetime.now(UTC)
        with self.io, closing(self._connect()) as db:
            # The ledger never shares a DB connection or lock with control.
            # WAL writes remain crash-durable (FULL); no shared DB migration.
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA synchronous=FULL')
            service = CumulativeService(db, now)
            db.execute('CREATE TABLE IF NOT EXISTS pv135_collection(id INTEGER PRIMARY KEY CHECK(id=1), last_scan TEXT)')
            previous = db.execute('SELECT last_scan FROM pv135_collection WHERE id=1').fetchone()
            if (previous and now - datetime.fromisoformat(previous[0]) > timedelta(hours=72)
                    or not previous and now - datetime.fromtimestamp(service.ledger.start / 1e6, UTC) > timedelta(hours=72)):
                self._mark_gap(service)
            try:
                with closing(sqlite3.connect(self.source_path.as_uri() + '?mode=ro', uri=True, timeout=1)) as source:
                    # Limited catch-up keeps the workload independent of the regulation loop.
                    result = None
                    for _ in range(4):
                        result = service.collect(source, now, 256)
                        if not result['batch_full'] or result['unresolved'] or result['waiting'] or self.stop.is_set():
                            break
                    status = 'partial' if result['unresolved'] else ('catching_up' if result['batch_full'] else 'available')
                if status == 'available':
                    db.execute('INSERT INTO pv135_collection VALUES (1,?) ON CONFLICT(id) DO UPDATE SET last_scan=excluded.last_scan', (now.isoformat(),))
                    db.commit()
                service.ledger.compact(now - timedelta(hours=73), as_of=now)
            except (OSError, sqlite3.Error, ValueError, TypeError):
                db.rollback()
                self._publish(service, now, 'unavailable')
                return
            self._publish(service, now, status)

    def set_tariff(self, command):
        if not isinstance(command, dict) or set(command) != {'delta_chf_per_kwh'}:
            raise ValueError('Seul le différentiel CHF/kWh est modifiable')
        if self.stop.is_set():
            raise OSError('Service arrêté')
        if not self.io.acquire(timeout=2):
            raise OSError('Cumul occupé, réessayez')
        try:
            now = datetime.now(UTC)
            if not self.ledger_path.is_file():
                raise OSError('Registre indisponible')
            with closing(self._connect()) as db:
                db.execute('PRAGMA synchronous=FULL')
                service = CumulativeService(db, now)
                db.execute('CREATE TABLE IF NOT EXISTS pv135_collection(id INTEGER PRIMARY KEY CHECK(id=1), last_scan TEXT)')
                db.commit()
                service.set_tariff(command['delta_chf_per_kwh'], now)
                self._publish(service, now, self.snapshot()['status'])
        finally:
            self.io.release()

    def run(self):
        failed = False
        while not self.stop.is_set():
            try:
                self.collect_once()
                failed = False
            except Exception:
                with self.cache_lock:
                    self.cached = {**self.cached, 'status': 'unavailable'}
                if not failed:
                    LOG.warning('Registre cumulatif indisponible; régulation inchangée')
                failed = True
            self.stop.wait(PERIOD)
