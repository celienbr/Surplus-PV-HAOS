"""Independent bounded PV-gains collector; never controls hardware."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threading import Lock,Thread
import sqlite3
from zoneinfo import ZoneInfo
from .pv_value_140 import PVValue,collect_dated_replay
from .simulation.real_data import read

def split_rates(rates,quarters,start,end):
 """Keep covered quarters disjoint from index-valued periods."""
 cuts={max(start,r['at']) for r in rates if r['at']<end}
 for a,b in quarters:cuts.update((max(start,a),min(end,b)))
 result=[]
 for at in sorted(x for x in cuts if start<=x<end):
  candidates=[r for r in rates if r['at']<=at]
  if not candidates:continue
  result.append({**candidates[-1],'at':at,'skip':any(a<=at<b for a,b in quarters)})
 return result

class Runtime:
 def __init__(self,path,stop,topology,reader=read,reference=None,daily_reader=None):
  self.path=Path(path);self.stop=stop;self.topology=topology;self.reader=reader;self.lock=Lock();self.status='unconfigured';self.reference=reference;self.daily_reader=daily_reader;self.index_diagnostics=[];self.ofen_status='not_checked'
 def configure(self,command):
  if not isinstance(command,dict) or set(command) not in ({'buy','sell','go_eligible','go_rate'},{'buy','sell','go_eligible','go_rate','quarterly_confirmed'}):raise ValueError('Paramètres invalides')
  now=datetime.now(timezone.utc);now=now.replace(second=0,microsecond=0)+timedelta(minutes=(-now.minute)%15)
  with self.lock,closing(sqlite3.connect(self.path,timeout=1)) as db:
   PVValue(db).set_rates(now,**command)
  self.status='waiting'
 def collect_once(self,now=None):
  self.index_diagnostics=[]
  if not self.topology():self.status='topology_unconfirmed';return
  if not self.path.is_file():self.status='unconfigured';return
  now=now or datetime.now(timezone.utc)
  try:
   with self.lock,closing(sqlite3.connect(self.path,timeout=1)) as db:
    ledger=PVValue(db)
    if not db.execute('SELECT 1 FROM pv140_rates LIMIT 1').fetchone():self.status='unconfigured';return
    incomplete=False;readable=False
    for ago in (1,0):
     day=now.astimezone(ZoneInfo('Europe/Zurich')).date()-timedelta(days=ago)
     if self.daily_reader is not None:
      from datetime import time
      z=ZoneInfo('Europe/Zurich');start=datetime.combine(day,time.min,tzinfo=z).astimezone(timezone.utc);end=datetime.combine(day+timedelta(days=1),time.min,tzinfo=z).astimezone(timezone.utc)
      us=lambda t:int(t.timestamp()*1000000)
      existing=db.execute('SELECT i.start_us,i.end_us FROM pv140_intervals i LEFT JOIN pv140_daily d ON d.start_us=i.start_us WHERE i.start_us<? AND i.end_us>? AND d.start_us IS NULL ORDER BY i.start_us',(us(end),us(start))).fetchall()
      quarters=[(datetime.fromtimestamp(a/1000000,timezone.utc),datetime.fromtimestamp(b/1000000,timezone.utc)) for a,b in existing]
      raw=db.execute('SELECT r.at_us,r.buy,r.sell,r.go_eligible,r.go_rate,COALESCE(c.quarterly,0) FROM pv140_rates r LEFT JOIN pv140_contract c ON c.at_us=r.at_us WHERE r.at_us<? AND (r.at_us>=? OR r.at_us=(SELECT max(at_us) FROM pv140_rates WHERE at_us<?)) ORDER BY r.at_us',(us(end),us(start),us(start))).fetchall()
      base=[dict(at=datetime.fromtimestamp(a/1000000,timezone.utc),buy=b,sell=s,go_eligible=bool(g),go_rate=gr,quarterly=bool(q)) for a,b,s,g,gr,q in raw]
      rates=split_rates(base,quarters,start,end)
      try:daily=self.daily_reader(day,now,rates)
      except (OSError,ValueError,TypeError,sqlite3.Error):daily={'periods':[],'incomplete':True}
      for item in daily.get('imports',[]):
       try:ledger.record_import(**item)
       except ValueError:incomplete=True
      info=daily.get('diagnostic')
      if isinstance(info,dict):self.index_diagnostics.append({'day':day.isoformat(),**info})
      for period in daily.get('periods',[]):
       item=dict(period);incoming=item.pop('import_kwh',None);ledger.record_period(**item)
       if incoming is not None:ledger.record_import(item['start'],item['end'],incoming)
      if daily.get('periods'):
       readable=True;incomplete=incomplete or daily.get('incomplete',True);continue
      if db.execute('SELECT 1 FROM pv140_daily d JOIN pv140_intervals i ON i.start_us=d.start_us WHERE i.start_us<? AND i.end_us>? LIMIT 1',(us(end),us(start))).fetchone():
       readable=True;incomplete=True;continue
     try:data=self.reader(day=day,combine=True)
     except (OSError,ValueError,TypeError):incomplete=True;continue
     if data.get('status')!='ok' or data.get('page',{}).get('partial'):
      incomplete=True;continue
     readable=True
     counts=collect_dated_replay(ledger,data.get('slots',[]),topology_verified=True)
     incomplete = incomplete or counts['skipped']>0 or bool(data.get('invalid_archives'))
    self.status=('partial' if incomplete else 'available') if readable else 'source_incomplete'
  except (OSError,ValueError,TypeError,sqlite3.Error):self.status='source_unavailable'
 def settle_once(self,now=None):
  from .ofen_reference_140 import fetch,URL
  now=now or datetime.now(timezone.utc)
  if not self.path.is_file():return
  with self.lock,closing(sqlite3.connect(self.path,timeout=1)) as db:
   ledger=PVValue(db);pending=db.execute('SELECT q.start_us FROM pv140_quarterly q WHERE q.final_rate IS NULL ORDER BY q.start_us LIMIT 50000').fetchall()
  periods=set()
  for (us,) in pending:
   date=datetime.fromtimestamp(us/1000000,timezone.utc).astimezone(ZoneInfo('Europe/Zurich'));periods.add((date.year,(date.month-1)//3+1))
  for year,quarter in sorted(periods)[:8]:
   begin=datetime(year,3*(quarter-1)+1,1,tzinfo=ZoneInfo('Europe/Zurich'));end=datetime(year+1,1,1,tzinfo=ZoneInfo('Europe/Zurich')) if quarter==4 else datetime(year,3*quarter+1,1,tzinfo=ZoneInfo('Europe/Zurich'))
   if now<end.astimezone(timezone.utc):continue
   try:
    value=(self.reference or fetch)(year,quarter)
    if value is None:self.ofen_status='not_published';continue
    with self.lock,closing(sqlite3.connect(self.path,timeout=1)) as db:PVValue(db).settle_quarter(begin,end,value,source=URL)
    self.ofen_status='updated'
   except (OSError,ValueError,TypeError,sqlite3.Error):self.ofen_status='unavailable'
 def start(self):
  def run():
   while not self.stop.is_set():
    self.collect_once()
    self.stop.wait(300)
  def settle():
   while not self.stop.is_set():
    try:self.settle_once()
    except (OSError,ValueError,sqlite3.Error):self.ofen_status='unavailable'
    self.stop.wait(21600)
  Thread(target=settle,name='pv-ofen',daemon=True).start()
  Thread(target=run,name='pv-gains',daemon=True).start()
