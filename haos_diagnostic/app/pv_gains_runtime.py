"""Independent bounded PV-gains collector; never controls hardware."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threading import Lock,Thread
import sqlite3
from zoneinfo import ZoneInfo
from .pv_value_140 import PVValue,collect_dated_replay
from .simulation.real_data import read

class Runtime:
 def __init__(self,path,stop,topology,reader=read,reference=None):
  self.path=Path(path);self.stop=stop;self.topology=topology;self.reader=reader;self.lock=Lock();self.status='unconfigured';self.reference=reference;self.ofen_status='not_checked'
 def configure(self,command):
  if not isinstance(command,dict) or set(command) not in ({'buy','sell','go_eligible','go_rate'},{'buy','sell','go_eligible','go_rate','quarterly_confirmed'}):raise ValueError('Paramètres invalides')
  now=datetime.now(timezone.utc);now=now.replace(second=0,microsecond=0)+timedelta(minutes=(-now.minute)%15)
  with self.lock,closing(sqlite3.connect(self.path,timeout=1)) as db:
   PVValue(db).set_rates(now,**command)
  self.status='waiting'
 def collect_once(self,now=None):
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
