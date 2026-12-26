"""Passive #135 accounting core."""
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from threading import RLock
from zoneinfo import ZoneInfo

UTC=timezone.utc
ZONE=ZoneInfo('Europe/Zurich')
SECOND=1_000_000
MAX_INTERVAL=180*SECOND

def micros(value):
    if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('aware timestamp required')
    epoch=datetime(1970,1,1,tzinfo=UTC)
    delta=value.astimezone(UTC)-epoch
    return (delta.days*86400+delta.seconds)*SECOND+delta.microseconds

def instant(value):
    return datetime(1970,1,1,tzinfo=UTC)+timedelta(microseconds=value)

def amount(value, upper):
    if isinstance(value,bool): raise ValueError('boolean amount')
    try: result=Decimal(str(value))
    except (InvalidOperation,ValueError): raise ValueError('invalid amount')
    if not result.is_finite() or result<0 or result>upper: raise ValueError('amount outside range')
    return result

class Ledger:
    """Isolated SQLite prototype; caller must establish ACK and surplus proof."""
    def __init__(self, db, start):
        self.db=db
        self.lock=RLock()
        self.start=micros(start)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS pv135_meta(start_us INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS pv135_rates(at_us INTEGER PRIMARY KEY, chf_per_kwh TEXT);
          CREATE TABLE IF NOT EXISTS pv135_events(
              consumer TEXT NOT NULL, start_us INTEGER NOT NULL, end_us INTEGER NOT NULL,
              first_w TEXT NOT NULL, last_w TEXT NOT NULL,
              PRIMARY KEY(consumer,start_us,end_us));
          CREATE TABLE IF NOT EXISTS pv135_parts(
              consumer TEXT NOT NULL, start_us INTEGER NOT NULL, end_us INTEGER NOT NULL,
              day TEXT NOT NULL, kwh TEXT NOT NULL, chf TEXT,
              PRIMARY KEY(consumer,start_us,end_us));
          CREATE TABLE IF NOT EXISTS pv135_daily(
              consumer TEXT NOT NULL, day TEXT NOT NULL, kwh TEXT NOT NULL,
              priced_chf TEXT NOT NULL, unpriced_kwh TEXT NOT NULL,
              PRIMARY KEY(consumer,day));
          CREATE TABLE IF NOT EXISTS pv135_sealed(
              consumer TEXT PRIMARY KEY, through_us INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS pv135_quality(
              id INTEGER PRIMARY KEY CHECK(id=1), incomplete INTEGER NOT NULL);
        """)
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                rows=self.db.execute('SELECT start_us FROM pv135_meta').fetchall()
                if not rows:self.db.execute('INSERT INTO pv135_meta VALUES (?)',(self.start,))
                elif len(rows)!=1:raise ValueError('invalid ledger metadata')
                else:self.start=rows[0][0]
                self.db.commit()
            except Exception:self.db.rollback();raise

    def set_rate(self, price, effective):
        when=micros(effective)
        if when<self.start:raise ValueError('rate precedes activation')
        value=None if price is None else amount(price,Decimal('100'))
        if value is not None and value.as_tuple().exponent < -6:
            raise ValueError('too many rate decimals')
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                existing=self.db.execute('SELECT chf_per_kwh FROM pv135_rates WHERE at_us=?',(when,)).fetchone()
                if existing is not None:
                    previous=None if existing[0] is None else Decimal(existing[0])
                    if previous != value: raise ValueError('conflicting tariff retry')
                    self.db.commit();return False
                last=self.db.execute('SELECT MAX(end_us) FROM pv135_events').fetchone()[0]
                sealed=self.db.execute('SELECT MAX(through_us) FROM pv135_sealed').fetchone()[0]
                last=max((x for x in (last,sealed) if x is not None),default=None)
                current=self.db.execute('SELECT MAX(at_us) FROM pv135_rates').fetchone()[0]
                if (last is not None and when<last) or (current is not None and when<=current):
                    raise ValueError('rate cannot change recorded past')
                self.db.execute('INSERT INTO pv135_rates VALUES (?,?)',(when,None if value is None else str(value)))
                self.db.commit();return True
            except Exception:self.db.rollback();raise

    def observe(self, consumer, start, end, first_w, last_w, *, origin, ack_confirmed):
        if not isinstance(consumer,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,31}',consumer):
            raise ValueError('invalid consumer')
        a,b=micros(start),micros(end)
        first,last=amount(first_w,Decimal('100000')),amount(last_w,Decimal('100000'))
        if a<self.start or not 0<b-a<=MAX_INTERVAL:raise ValueError('invalid interval')
        if origin!='SURPLUS' or ack_confirmed is not True:return False
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                sealed=self.db.execute('SELECT through_us FROM pv135_sealed WHERE consumer=?',(consumer,)).fetchone()
                if sealed and a<sealed[0]:
                    # This might be a replay or unseen late evidence. Do not
                    # guess: retain totals and mark coverage incomplete.
                    self.db.execute('INSERT INTO pv135_quality VALUES (1,1) ON CONFLICT(id) DO UPDATE SET incomplete=1')
                    self.db.commit();return False
                existing=self.db.execute('SELECT first_w,last_w FROM pv135_events WHERE consumer=? AND start_us=? AND end_us=?',(consumer,a,b)).fetchone()
                if existing:
                    if tuple(map(Decimal,existing))!=(first,last):raise ValueError('conflicting duplicate')
                    self.db.commit();return False
                overlap=self.db.execute('SELECT 1 FROM pv135_events WHERE consumer=? AND start_us<? AND end_us>? LIMIT 1',(consumer,b,a)).fetchone()
                if overlap:raise ValueError('overlapping interval')
                # Late proven intervals use the tariff effective at their own
                # timestamp. Existing events and past tariffs remain immutable.
                edges=[a,b]
                edges.extend(r[0] for r in self.db.execute('SELECT at_us FROM pv135_rates WHERE at_us>? AND at_us<? ORDER BY at_us',(a,b)))
                if len(edges)>130:raise ValueError('too many tariff transitions')
                local=instant(a).astimezone(ZONE)
                tomorrow=local.date()+timedelta(days=1)
                midnight=micros(datetime(tomorrow.year,tomorrow.month,tomorrow.day,tzinfo=ZONE))
                if a<midnight<b:edges.append(midnight)
                edges=sorted(set(edges))
                self.db.execute('INSERT INTO pv135_events VALUES (?,?,?,?,?)',(consumer,a,b,str(first),str(last)))
                width=Decimal(b-a)
                for left,right in zip(edges,edges[1:]):
                    p=first+(last-first)*Decimal(left-a)/width
                    q=first+(last-first)*Decimal(right-a)/width
                    kwh=(p+q)*Decimal(right-left)/Decimal(7_200_000_000_000)
                    rate=self.db.execute('SELECT chf_per_kwh FROM pv135_rates WHERE at_us<=? ORDER BY at_us DESC LIMIT 1',(left,)).fetchone()
                    price=None if rate is None or rate[0] is None else Decimal(rate[0])
                    chf=None if price is None else str(kwh*price)
                    day=instant(left).astimezone(ZONE).date().isoformat()
                    self.db.execute('INSERT INTO pv135_parts VALUES (?,?,?,?,?,?)',(consumer,left,right,day,str(kwh),chf))
                self.db.commit();return True
            except Exception:self.db.rollback();raise

    def compact(self, cutoff, *, as_of, limit=256):
        """Consolidate old rows in bounded transactions, never recent data."""
        end=micros(cutoff);now=micros(as_of)
        if end>now-72*3600*SECOND or type(limit) is not int or not 1<=limit<=256:
            raise ValueError('compaction boundary or batch invalid')
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                events=self.db.execute('SELECT consumer,start_us,end_us FROM pv135_events WHERE end_us<=? ORDER BY end_us LIMIT ?',(end,limit)).fetchall()
                for consumer,a,b in events:
                    parts=self.db.execute('SELECT start_us,end_us,day,kwh,chf FROM pv135_parts WHERE consumer=? AND start_us>=? AND end_us<=? ORDER BY start_us',(consumer,a,b)).fetchall()
                    if not parts:raise ValueError('missing accounted parts')
                    for left,right,day,kwh,chf in parts:
                        old=self.db.execute('SELECT kwh,priced_chf,unpriced_kwh FROM pv135_daily WHERE consumer=? AND day=?',(consumer,day)).fetchone()
                        total,priced,unpriced=map(Decimal,old) if old else (Decimal(0),Decimal(0),Decimal(0))
                        val=Decimal(kwh);total+=val
                        if chf is None:unpriced+=val
                        else:priced+=Decimal(chf)
                        self.db.execute("""INSERT INTO pv135_daily VALUES (?,?,?,?,?)
                          ON CONFLICT(consumer,day) DO UPDATE SET kwh=excluded.kwh,
                          priced_chf=excluded.priced_chf,unpriced_kwh=excluded.unpriced_kwh""",
                          (consumer,day,str(total),str(priced),str(unpriced)))
                        self.db.execute('DELETE FROM pv135_parts WHERE consumer=? AND start_us=? AND end_us=?',(consumer,left,right))
                    self.db.execute('DELETE FROM pv135_events WHERE consumer=? AND start_us=? AND end_us=?',(consumer,a,b))
                    self.db.execute("""INSERT INTO pv135_sealed VALUES (?,?)
                      ON CONFLICT(consumer) DO UPDATE SET through_us=MAX(through_us,excluded.through_us)""",(consumer,b))
                self.db.commit();return len(events)
            except Exception:self.db.rollback();raise

    def summary(self, day):
        if not isinstance(day,str):raise ValueError('day required')
        datetime.strptime(day,'%Y-%m-%d')
        with self.lock:
            self.db.execute('BEGIN')
            try:
                return self._summary_locked(day)
            finally:
                self.db.rollback()

    def _summary_locked(self, day):
        current=self.db.execute('SELECT chf_per_kwh FROM pv135_rates ORDER BY at_us DESC LIMIT 1').fetchone()
        quality=self.db.execute('SELECT incomplete FROM pv135_quality WHERE id=1').fetchone()
        totals={}
        def accumulate(consumer,date,val,priced,unpriced):
            for key,condition in (('all',True),('today',date==day),('month',date[:7]==day[:7])):
                if not condition:continue
                item=totals.setdefault((key,consumer),{'kwh':Decimal(0),'priced_chf':Decimal(0),'unpriced_kwh':Decimal(0)})
                item['kwh']+=val;item['priced_chf']+=priced;item['unpriced_kwh']+=unpriced
        for consumer,date,kwh,priced,unpriced in self.db.execute('SELECT consumer,day,kwh,priced_chf,unpriced_kwh FROM pv135_daily'):
            accumulate(consumer,date,Decimal(kwh),Decimal(priced),Decimal(unpriced))
        for consumer,date,kwh,chf in self.db.execute('SELECT consumer,day,kwh,chf FROM pv135_parts'):
            val=Decimal(kwh)
            accumulate(consumer,date,val,Decimal(0) if chf is None else Decimal(chf),val if chf is None else Decimal(0))
        return {'started_at':instant(self.start).isoformat(),'rate':None if not current or current[0] is None else Decimal(current[0]),
                'coverage_incomplete':bool(quality and quality[0]),'totals':totals}

