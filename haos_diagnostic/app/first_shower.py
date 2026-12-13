"""Planning and durable reach latch for the optional first shower.

No actuator or HA access. This module is not yet connected to the controller.
"""
from contextlib import closing
from datetime import datetime, time, timezone
from math import isfinite
from pathlib import Path
import sqlite3
import json

from .comfort_planner import ZURICH, local_deadline, plan_comfort
from .boiler_temperature import valid_boiler_temperature
from .measurements import Measurement


def validate(options, evening):
    if not isinstance(options,dict) or set(options) != {'enabled','time','target_c','grid_enabled'}:
        raise ValueError('Réglages Première douche invalides')
    if type(options['enabled']) is not bool or type(options['grid_enabled']) is not bool:
        raise ValueError('Autorisations invalides')
    text=options['time']
    if not isinstance(text,str) or len(text)!=5 or text[2]!=':' or not (text[:2].isascii() and text[3:].isascii() and text[:2].isdigit() and text[3:].isdigit()):
        raise ValueError('Heure invalide')
    try:
        hour=time(int(text[:2]),int(text[3:]))
    except ValueError:
        raise ValueError('Heure invalide') from None
    target=options['target_c']
    if isinstance(target,bool) or not isinstance(target,(int,float)) or not isfinite(target):
        raise ValueError('Cible invalide')
    if options['enabled'] and not (30 <= target < evening['weather_min_c'] and text < evening['comfort_time'] and target < evening['boiler_max_temp_c']):
        raise ValueError('Première douche doit précéder et rester sous le confort du soir')
    return hour


def plan(options, evening, now, measured_c, reached, profile=None):
    """Plan a single local-day stage; no catch-up and no invented temperature."""
    hour=validate(options,evening)
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Horloge invalide')
    if type(reached) is not bool:
        raise ValueError('État quotidien non fiable')
    instant=now.astimezone(timezone.utc)
    day=instant.astimezone(ZURICH).date()
    deadline=local_deadline(day,hour)
    if options['enabled']:
        evening_text=evening['comfort_time']
        evening_hour=time(int(evening_text[:2]),int(evening_text[3:]))
        if deadline >= local_deadline(day,evening_hour):
            raise ValueError('Échéances locales ambiguës')
    result={'enabled':options['enabled'],'deadline_utc':deadline.isoformat(),'reached':reached,
            'backup_power_w':0.0,'status':'DISABLED'}
    if not options['enabled']:
        return result
    if reached:
        result['status']='REACHED'; return result
    if instant >= deadline:
        result['status']='EXPIRED'; return result
    if measured_c is None:
        result['status']='SENSOR_UNAVAILABLE'; return result
    settings=dict(evening,weather_min_c=options['target_c'],comfort_time=options['time'],
                  grid_backup_enabled=options['grid_enabled'],comfort_grace_minutes=0)
    decision=plan_comfort(settings,instant,measured_c,profile)
    if decision['deadline_utc'] != deadline.isoformat():
        raise ValueError('Période incohérente')
    if decision['forecast_energy_sufficient'] is True:
        decision['backup_power_w']=0.0
    result.update(decision)
    result['reached']=False
    result['enabled']=True
    return result


class FirstShowerStore:
    """Additive, separate DB. Creation must be an explicit provisioning action."""
    def __init__(self,path):
        self.path=Path(path)
    def _open(self,create=False):
        return sqlite3.connect(self.path.resolve().as_uri()+('?mode=rwc' if create else '?mode=rw'),
                               uri=True,isolation_level=None,timeout=0)
    def initialize(self,*,create=False):
        try:
            with closing(self._open(create)) as db:
                if not create:
                    tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if not {'first_shower_v1','first_shower_config_v1'} <= tables:
                        return False
                db.execute('CREATE TABLE IF NOT EXISTS first_shower_v1 (local_day TEXT PRIMARY KEY, reached_at TEXT NOT NULL)')
                db.execute('CREATE TABLE IF NOT EXISTS first_shower_config_v1 (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
                return db.execute('PRAGMA quick_check').fetchone()==('ok',)
        except (OSError,sqlite3.Error):
            return False
    def read_config(self):
        with closing(self._open()) as db:
            row=db.execute('SELECT payload FROM first_shower_config_v1 WHERE id=1').fetchone()
            return None if row is None else json.loads(row[0])
    def save_config(self,options,evening):
        validate(options,evening)
        payload=json.dumps(options,sort_keys=True,allow_nan=False)
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('INSERT INTO first_shower_config_v1 VALUES (1,?) '
                           'ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(payload,))
                db.execute('COMMIT')
            except Exception:
                db.execute('ROLLBACK'); raise

    def reached(self,day):
        with closing(self._open()) as db:
            return db.execute('SELECT 1 FROM first_shower_v1 WHERE local_day=?',(day.isoformat(),)).fetchone() is not None
    def mark(self,now,measurement,*,target_c,ceiling_c,max_age_s):
        if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError('Horloge invalide')
        if (not isinstance(measurement,Measurement) or not valid_boiler_temperature(measurement,now,max_age_s)
                or measurement.measured_at > now or measurement.measured_at.astimezone(ZURICH).date() != now.astimezone(ZURICH).date()
                or not 30 <= target_c < ceiling_c <= 83 or not target_c <= measurement.value <= ceiling_c):
            raise ValueError('Atteinte sans mesure qualifiée interdite')
        day=now.astimezone(ZURICH).date().isoformat()
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('INSERT OR IGNORE INTO first_shower_v1 VALUES (?,?)',(day,now.astimezone(timezone.utc).isoformat()))
                db.execute('COMMIT')
            except Exception:
                db.execute('ROLLBACK'); raise


def select_backup(evening_w, first, *, automatic, measurement_valid, max_power_w):
    """Select at most one demand; existing evening demand has priority.

    This decision helper has no output side effects or access to safety gates.
    """
    if type(automatic) is not bool or type(measurement_valid) is not bool:
        raise ValueError('État de contrôle invalide')
    if (isinstance(max_power_w,bool) or not isinstance(max_power_w,(int,float))
            or not isfinite(max_power_w) or not 0 < max_power_w <= 6000):
        raise ValueError('Plafond de puissance invalide')
    if isinstance(evening_w,bool) or not isinstance(evening_w,(int,float)) or not isfinite(evening_w) or not 0 <= evening_w <= max_power_w:
        raise ValueError('Demande soir invalide')
    if not automatic:
        return 0.0,'INACTIVE'
    if evening_w > 0:
        return float(evening_w),'EVENING'
    if (not measurement_valid or not isinstance(first,dict) or first.get('enabled') is not True
            or first.get('reached') is not False or first.get('status') not in ('BACKUP_DUE','INSUFFICIENT_TIME')):
        return 0.0,'NONE'
    watts=first.get('backup_power_w')
    if isinstance(watts,bool) or not isinstance(watts,(int,float)) or not isfinite(watts) or not 0 <= watts <= max_power_w:
        raise ValueError('Demande premier palier invalide')
    return (float(watts),'FIRST_SHOWER') if watts else (0.0,'NONE')


def evaluate(store, options, evening, now, measurement, *, max_age_s, profile=None):
    """Evaluate and latch only a fresh, valid observation, without outputs."""
    validate(options,evening)
    if not options['enabled']:
        return plan(options,evening,now,None,False,profile)
    if store is None or not store.initialize():
        return {'enabled':True,'status':'STATE_UNAVAILABLE','backup_power_w':0.0,'reached':None}
    try:
        if store.read_config() != options:
            return {'enabled':True,'status':'STATE_UNAVAILABLE','backup_power_w':0.0,'reached':None}
        day=now.astimezone(ZURICH).date()
        reached=store.reached(day)
        current=None
        if (isinstance(measurement,Measurement) and measurement.measured_at <= now
                and valid_boiler_temperature(measurement,now,max_age_s)
                and measurement.measured_at.astimezone(ZURICH).date()==day
                and measurement.value <= evening['boiler_max_temp_c']):
            current=measurement.value
            if not reached and current >= options['target_c']:
                store.mark(now,measurement,target_c=options['target_c'],
                           ceiling_c=evening['boiler_max_temp_c'],max_age_s=max_age_s)
                reached=True
        return plan(options,evening,now,current,reached,profile)
    except (sqlite3.Error,OSError,ValueError,TypeError):
        return {'enabled':True,'status':'STATE_UNAVAILABLE','backup_power_w':0.0,'reached':None}
