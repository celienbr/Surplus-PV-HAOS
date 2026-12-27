"""Versioned absence schedule with an independent atomic sidecar."""
from dataclasses import dataclass
import fcntl
import json
import os
import tempfile
from pathlib import Path

from .user_settings import sync_directory
from datetime import date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Zurich')


def _day(value):
    if type(value) is not str or len(value) != 10:
        raise ValueError('date must use YYYY-MM-DD')
    try:
        result = date.fromisoformat(value)
    except ValueError:
        raise ValueError('invalid calendar date') from None
    if result.isoformat() != value:
        raise ValueError('date must use YYYY-MM-DD')
    return result


@dataclass(frozen=True)
class Absence:
    enabled: bool
    departure: date | None
    arrival: date | None

    @classmethod
    def from_settings(cls, settings):
        if type(settings) is not dict:
            raise ValueError('settings must be an object')
        enabled = settings.get('enabled', False)
        if type(enabled) is not bool:
            raise ValueError('enabled must be boolean')
        if not enabled:
            return cls(False, None, None)
        departure, arrival = _day(settings.get('departure')), _day(settings.get('arrival'))
        if arrival <= departure:
            raise ValueError('arrival must be after departure')
        return cls(True, departure, arrival)

    def state(self, now):
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError('aware datetime required')
        if not self.enabled:
            return 'DISABLED'
        today = now.astimezone(ZONE).date()
        if today < self.departure:
            return 'SCHEDULED'
        if today < self.arrival:
            return 'ACTIVE'
        return 'FINISHED'


def policy(absence, now, *, measured_temperature, fresh, comfort_ceiling):
    """Describe policy only. None means 'no change' outside an active absence."""
    state = absence.state(now)
    if state != 'ACTIVE':
        return {'state': state, 'backup_inhibited': None,
                'comfort_goal_suspended': None, 'first_shower_suspended': None,
                'solar_candidate': None, 'reason': 'NORMAL_SCHEDULE'}
    if (type(comfort_ceiling) not in (int, float) or
            not isfinite(comfort_ceiling) or not 0 < comfort_ceiling <= 90):
        candidate, reason = False, 'INVALID_CEILING'
    elif (fresh is not True or type(measured_temperature) not in (int, float) or
            not isfinite(measured_temperature) or not 0 <= measured_temperature <= 90):
        candidate, reason = False, 'TEMPERATURE_UNAVAILABLE'
    elif measured_temperature >= comfort_ceiling:
        candidate, reason = False, 'COMFORT_CEILING'
    else:
        candidate, reason = True, 'SUBJECT_TO_EXISTING_GATES'
    return {'state': state, 'backup_inhibited': True,
            'comfort_goal_suspended': True, 'first_shower_suspended': True,
            'solar_candidate': candidate, 'reason': reason}


def read_absence(path, *, allow_pending=False):
    if path is not None and not allow_pending and Path(str(path)+'.pending').exists():
        raise OSError('Enregistrement Vacances incomplet ; confirmer les dates')
    if path is None or not Path(path).exists():
        return Absence.from_settings({})
    raw = json.loads(Path(path).read_text(encoding='utf-8'))
    if type(raw) is not dict or set(raw) != {'schema','enabled','departure','arrival'} or type(raw['schema']) is not int or raw['schema'] != 1:
        raise ValueError('Préférences Vacances invalides')
    return Absence.from_settings({k:raw[k] for k in ('enabled','departure','arrival')})


def write_absence(path, settings):
    if path is None or type(settings) is not dict or set(settings) != {'enabled','departure','arrival'}:
        raise ValueError('Préférences Vacances invalides')
    candidate = Absence.from_settings(settings)
    if not candidate.enabled and (settings['departure'] is not None or settings['arrival'] is not None):
        raise ValueError('Annulation attend des dates vides')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + '.lock')
    with lock_path.open('a+b') as lock:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        pending = Path(str(path)+'.pending')
        # Durable intent marker before replacement. After an interrupted save
        # neither an old nor a new schedule may silently allow grid heating.
        with pending.open('wb') as marker:
            os.fchmod(marker.fileno(), 0o600)
            marker.write(b'pending\n')
            marker.flush()
            os.fsync(marker.fileno())
        sync_directory(path.parent)
        fd, tmp = tempfile.mkstemp(prefix='.spv-absence-', dir=path.parent)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump({'schema':1, **settings}, out, allow_nan=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, path)
            sync_directory(path.parent)
            pending.unlink()
            sync_directory(path.parent)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    return candidate
