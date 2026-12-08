"""Optional, read-only Home Connect dashboard; independent of control and storage."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import math
import re
from threading import Lock
from time import monotonic

FIELDS = {
    'operation': ('sensor', 'etat'),
    'connected': ('binary_sensor', 'connectivite'),
    'power': ('switch', 'alimentation'),
    'selected': ('select', 'programme_selectionne'),
    'active': ('select', 'programme_actif'),
    'progress': ('sensor', 'progression_du_programme'),
    'finish': ('sensor', 'heure_de_fin_de_programme'),
    'reported_duration_s': ('number', 'delai_avant_la_fin'),
}


def entity_id(prefix, field):
    if not isinstance(prefix, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_]{0,62}', prefix):
        raise ValueError('Invalid washer entity prefix')
    domain, suffix = FIELDS[field]
    return f'{domain}.{prefix}_{suffix}'


def field_value(field, answer):
    if not isinstance(answer, dict):
        return None
    value = answer.get('state')
    if not isinstance(value, str) or len(value) > 144:
        return None
    value = value.strip()
    if not value or value.casefold() in {'unknown', 'unavailable', 'none'}:
        return None
    if field in ('power', 'connected'):
        return {'on': True, 'off': False}.get(value)
    if field == 'progress':
        try:
            percent = float(value)
        except ValueError:
            return None
        attributes = answer.get('attributes')
        if not isinstance(attributes, dict) or attributes.get('unit_of_measurement') != '%':
            return None
        return percent if math.isfinite(percent) and 0 <= percent <= 100 else None
    if field == 'reported_duration_s':
        attributes = answer.get('attributes')
        if not isinstance(attributes, dict) or attributes.get('unit_of_measurement') != 's':
            return None
        try:
            seconds = float(value)
        except ValueError:
            return None
        # A reported value is not evidence of its association to the selected program.
        return math.ceil(seconds) if math.isfinite(seconds) and 1 <= seconds <= 43200 else None
    if field == 'finish':
        try:
            date = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return date.isoformat() if date.tzinfo and date.year >= 2000 else None
        except (ValueError, OverflowError):
            return None
    return value


class WasherView:
    def __init__(self, client, prefix):
        self.client, self.prefix = client, prefix
        self.lock = Lock()
        self.cached = {}
        self.expires = 0
        try:
            self.entities = {field: entity_id(prefix, field) for field in FIELDS} if prefix != '' else {}
            self.configuration = 'ready' if self.entities else 'disabled'
        except (ValueError, TypeError):
            self.entities = {}
            self.configuration = 'invalid'

    def _read(self, field):
        try:
            return field_value(field, self.client.read_washer_state(self.prefix, field))
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def snapshot(self):
        if self.configuration != 'ready':
            return {'status': self.configuration}
        if not self.lock.acquire(blocking=False):
            return {'status': 'pending'}
        try:
            if monotonic() < self.expires:
                return self.cached
            # One bounded, coalesced batch on demand, never from the control loop.
            with ThreadPoolExecutor(max_workers=len(FIELDS)) as pool:
                raw = dict(zip(FIELDS, pool.map(self._read, FIELDS)))
            if raw['connected'] is False:
                result = {'status': 'offline', 'connected': False}
            elif raw['connected'] is not True:
                result = {'status': 'unavailable', 'configured': True}
            else:
                result = {'status': 'online', **raw}
                if raw['power'] is False:
                    result.update(active=None, progress=None, finish=None, reported_duration_s=None)
            self.cached = result
            self.expires = monotonic() + 12
            return result
        finally:
            self.lock.release()
