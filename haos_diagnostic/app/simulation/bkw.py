"""Explicit BKW retrieval primitive, disabled by default; no scheduler or storage."""
import json
import math
import socket
import ssl
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlencode

ENDPOINT = 'https://api.bkw.ch/api/dyntariffs/v1/tariffs?tariff_type=feed_in'
MAX_RESPONSE = 512 * 1024

class BkwError(ValueError):
    def __init__(self, message, code='invalid_data'):
        super().__init__(message); self.code=code

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch(*, enabled=False, opener=None, day=None):
    """Fetch only when explicitly enabled. Return unmodified JSON, not tariff conclusions."""
    if enabled is not True:
        raise BkwError('récupération BKW désactivée')
    if opener is None:
        opener = build_opener(_NoRedirect())
    url=ENDPOINT
    if day is not None:
        if not isinstance(day,date) or isinstance(day,datetime): raise BkwError('jour invalide')
        zone=ZoneInfo('Europe/Zurich')
        start=datetime.combine(day,time.min,zone);end=datetime.combine(day+timedelta(days=1),time.min,zone)
        url+='&'+urlencode({'start_timestamp':start.isoformat(),'end_timestamp':end.isoformat()})
    request = Request(url, headers={'Accept':'application/json'}, method='GET')
    try:
        with opener.open(request, timeout=5) as response:
            if response.status != 200:
                raise BkwError('réponse HTTP inattendue','http_error')
            if response.headers.get_content_type() != 'application/json':
                raise BkwError('type de réponse inattendu','content_type')
            body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise BkwError('réponse trop volumineuse','response_limit')
        result = json.loads(body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('non-finite')))
        if not isinstance(result, dict) or not isinstance(result.get('prices'), list):
            raise BkwError('format BKW non reconnu','invalid_data')
        return result
    except BkwError:
        raise
    except HTTPError as exc:
        exc.close();raise BkwError('service HTTP indisponible','http_error') from None
    except URLError as exc:
        reason=exc.reason
        code='tls_error' if isinstance(reason,ssl.SSLError) else 'dns_error' if isinstance(reason,socket.gaierror) else 'timeout' if isinstance(reason,(TimeoutError,socket.timeout)) else 'network_error'
        raise BkwError('connexion BKW indisponible',code) from None
    except (TimeoutError,socket.timeout): raise BkwError('délai BKW dépassé','timeout') from None
    except ssl.SSLError: raise BkwError('certificat ou connexion TLS','tls_error') from None
    except OSError: raise BkwError('connexion BKW indisponible','network_error') from None
    except (ValueError,UnicodeError): raise BkwError('réponse BKW invalide','invalid_data') from None


def validate_day(payload, local_day, retrieved_at):
    """Validate a single local day; missing intervals remain absent, never zero-filled."""
    def aware(value):
        try:
            d = datetime.fromisoformat(value.replace('Z','+00:00'))
            if d.tzinfo is None or d.utcoffset() is None: raise ValueError
            return d.astimezone(timezone.utc)
        except (ValueError, TypeError, AttributeError):
            raise BkwError('horodatage BKW sans fuseau ou invalide') from None
    if not isinstance(local_day, date) or isinstance(local_day, datetime): raise BkwError('jour invalide')
    if not isinstance(retrieved_at, datetime) or retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None: raise BkwError('date de récupération sans fuseau')
    try:
        published=aware(payload['publication_timestamp']);rows=payload['prices']
        if not isinstance(rows,list): raise BkwError('prix indisponibles')
        if published>retrieved_at.astimezone(timezone.utc): raise BkwError('publication future')
        zone=ZoneInfo('Europe/Zurich')
        start=datetime.combine(local_day,time.min,zone).astimezone(timezone.utc)
        end=datetime.combine(local_day+timedelta(days=1),time.min,zone).astimezone(timezone.utc)
        count=int((end-start).total_seconds()//900)
        if count not in (92,96,100): raise BkwError('jour inattendu')
        slots={}
        for row in rows:
            a=aware(row['start_timestamp']);b=aware(row['end_timestamp']);components=row['feed_in']
            if a<start or b>end or (a-start).total_seconds()%900 or b-a!=timedelta(minutes=15): raise BkwError('intervalle invalide')
            if a.isoformat() in slots: raise BkwError('intervalle dupliqué')
            if not isinstance(components,list) or len(components)!=1: raise BkwError('composante de reprise ambiguë')
            component=components[0];unit=component['unit'];value=component['value']
            if unit not in ('CHF/kWh','CHF_kWh'): raise BkwError('unité non reconnue')
            if type(value) not in (float,int) or not math.isfinite(value): raise BkwError('prix invalide')
            slots[a.isoformat()]={'value':value,'unit_original':unit}
        return {'day':local_day.isoformat(),'published_at':published.isoformat(),'retrieved_at':retrieved_at.astimezone(timezone.utc).isoformat(),'expected':count,'available':len(slots),'missing':count-len(slots),'complete':len(slots)==count,'slots':slots}
    except (KeyError, TypeError, OverflowError) as error:
        raise BkwError('format BKW non reconnu') from error
