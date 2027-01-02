"""Separate, prospective PV valuation ledger. No control or frozen-balance writes."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
import sqlite3

def stamp(value):
 if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None: raise ValueError('Horodatage sans fuseau')
 return int(value.astimezone(timezone.utc).timestamp()*1000000)
def number(value,lower,upper):
 if isinstance(value,bool): raise ValueError('Nombre invalide')
 try: x=Decimal(str(value))
 except (InvalidOperation,ValueError): raise ValueError('Nombre invalide') from None
 if not x.is_finite() or not lower<=x<=upper: raise ValueError('Nombre hors limites')
 return x
class PVValue:
 def __init__(self,db):
  self.db=db
  db.execute('CREATE TABLE IF NOT EXISTS pv140_contract (at_us INTEGER PRIMARY KEY, quarterly INTEGER NOT NULL)')
  db.execute('CREATE TABLE IF NOT EXISTS pv140_quarterly (start_us INTEGER PRIMARY KEY, final_rate TEXT, source TEXT)')
  db.execute('CREATE TABLE IF NOT EXISTS pv140_rates (at_us INTEGER PRIMARY KEY, buy TEXT, sell TEXT, go_eligible INTEGER NOT NULL, go_rate TEXT)')
  db.execute('CREATE TABLE IF NOT EXISTS pv140_go (start_us INTEGER PRIMARY KEY, eligible INTEGER NOT NULL, rate TEXT)')
  db.execute('CREATE TABLE IF NOT EXISTS pv140_intervals (start_us INTEGER PRIMARY KEY, end_us INTEGER NOT NULL, pv TEXT NOT NULL, self_kwh TEXT NOT NULL, export_kwh TEXT NOT NULL, buy TEXT, sell TEXT)')
  db.execute("CREATE TABLE IF NOT EXISTS pv140_daily (start_us INTEGER PRIMARY KEY, source TEXT NOT NULL DEFAULT 'index journaliers')")
  db.execute('CREATE TABLE IF NOT EXISTS pv143_import (start_us INTEGER PRIMARY KEY,end_us INTEGER NOT NULL,kwh TEXT NOT NULL)')
  if 'source' not in {row[1] for row in db.execute('PRAGMA table_info(pv140_daily)')}:db.execute("ALTER TABLE pv140_daily ADD COLUMN source TEXT NOT NULL DEFAULT 'index journaliers'")
 def set_rates(self,at,*,buy,sell,go_eligible,go_rate,quarterly_confirmed=False):
  """Store immutable prospective rates. Caller supplies current effective instant."""
  if type(quarterly_confirmed) is not bool:raise ValueError('Contrat trimestriel invalide')
  if type(go_eligible) is not bool or (not go_eligible and go_rate is not None):raise ValueError('Éligibilité GO invalide')
  buy=None if buy is None else str(number(buy,Decimal('-10'),Decimal('10')))
  sell=None if sell is None else str(number(sell,Decimal('-10'),Decimal('10')))
  go_rate=None if go_rate is None else str(number(go_rate,Decimal('0'),Decimal('10')))
  key=stamp(at);row=(key,buy,sell,int(go_eligible),go_rate)
  with self.db:
   latest=self.db.execute('SELECT max(at_us) FROM pv140_rates').fetchone()[0]
   if latest is not None and key<=latest:raise ValueError('Date tarifaire non croissante')
   latest_interval=self.db.execute('SELECT max(end_us) FROM pv140_intervals').fetchone()[0]
   if latest_interval is not None and key<latest_interval:raise ValueError('Tarif antérieur aux données enregistrées')
   self.db.execute('INSERT INTO pv140_rates VALUES (?,?,?,?,?)',row)
   self.db.execute('INSERT INTO pv140_contract VALUES (?,?)',(key,int(quarterly_confirmed)))
 def rates_at(self,at,end):
  a,b=stamp(at),stamp(end)
  row=self.db.execute('SELECT at_us,buy,sell,go_eligible,go_rate FROM pv140_rates WHERE at_us<=? ORDER BY at_us DESC LIMIT 1',(a,)).fetchone()
  crossing=self.db.execute('SELECT 1 FROM pv140_rates WHERE at_us>? AND at_us<? LIMIT 1',(a,b)).fetchone()
  if row is None or crossing:return None
  return {'buy':row[1],'sell':row[2],'go_eligible':bool(row[3]),'go_rate':row[4]}
 def record(self,start,end,pv,self_kwh,export_kwh,buy,sell):
  a,b=stamp(start),stamp(end)
  if b<=a or b-a>900000000:raise ValueError('Intervalle invalide')
  p,c,e=[number(x,0,Decimal('25')) for x in (pv,self_kwh,export_kwh)]
  if abs(p-c-e)>Decimal('0.000001'):raise ValueError('Bilan incohérent')
  buy=None if buy is None else number(buy,Decimal('-10'),Decimal('10'))
  sell=None if sell is None else number(sell,Decimal('-10'),Decimal('10'))
  row=(a,b,str(p),str(c),str(e),None if buy is None else str(buy),None if sell is None else str(sell))
  with self.db:
   old=self.db.execute('SELECT start_us,end_us,pv,self_kwh,export_kwh,buy,sell FROM pv140_intervals WHERE start_us=?',(a,)).fetchone()
   if old:
    if old!=row:raise ValueError('Intervalle déjà enregistré différemment')
    return False
   if self.db.execute('SELECT 1 FROM pv140_intervals WHERE start_us<? AND end_us>? LIMIT 1',(b,a)).fetchone():raise ValueError('Intervalle chevauchant')
   self.db.execute('INSERT INTO pv140_intervals VALUES (?,?,?,?,?,?,?)',row)
  return True
 def record_period(self,start,end,pv,export_kwh,buy,sell,go_eligible,go_rate,quarterly,source="index journaliers"):
  """Store a validated same-day counter period; extend only with monotone evidence."""
  from datetime import timedelta
  a,b=stamp(start),stamp(end);zone=ZoneInfo('Europe/Zurich');local=start.astimezone(zone)
  day_end=(local.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).astimezone(timezone.utc)
  if b<=a or end.astimezone(timezone.utc)>day_end:raise ValueError('Période journalière invalide')
  p=number(pv,0,Decimal('2400'));e=number(export_kwh,0,Decimal('2400'));c=p-e
  if c<0:raise ValueError('Injection supérieure à la production')
  buy=None if buy is None else str(number(buy,Decimal('-10'),Decimal('10')))
  sell=None if sell is None else str(number(sell,Decimal('-10'),Decimal('10')))
  if source not in ('index journaliers','bilan figé estimé'):raise ValueError('Source invalide')
  if type(go_eligible) is not bool or type(quarterly) is not bool:raise ValueError('Contrat invalide')
  if not go_eligible and go_rate is not None:raise ValueError('GO invalide')
  go_rate=None if go_rate is None else str(number(go_rate,0,Decimal('10')))
  with self.db:
   old=self.db.execute('SELECT end_us,pv,self_kwh,export_kwh,buy,sell FROM pv140_intervals WHERE start_us=?',(a,)).fetchone()
   marker=self.db.execute('SELECT source FROM pv140_daily WHERE start_us=?',(a,)).fetchone()
   if old and (not marker or marker[0]!=source):raise ValueError('Source de période contradictoire')
   if self.db.execute('SELECT 1 FROM pv140_intervals WHERE start_us<>? AND start_us<? AND end_us>? LIMIT 1',(a,b,a)).fetchone():raise ValueError('Périodes chevauchantes')
   if old:
    if old[4:]!=(buy,sell):raise ValueError('Tarif contradictoire')
    if b<old[0]:return False
    if b==old[0]:
     if (Decimal(old[1]),Decimal(old[2]),Decimal(old[3]))!=(p,c,e):raise ValueError('Index contradictoires')
     return False
    if p<Decimal(old[1]) or c<Decimal(old[2]) or e<Decimal(old[3]):raise ValueError('Index non monotones')
    self.db.execute('UPDATE pv140_intervals SET end_us=?,pv=?,self_kwh=?,export_kwh=? WHERE start_us=?',(b,str(p),str(c),str(e),a))
   else:
    self.db.execute('INSERT INTO pv140_intervals VALUES (?,?,?,?,?,?,?)',(a,b,str(p),str(c),str(e),buy,sell))
    self.db.execute('INSERT INTO pv140_daily VALUES (?,?)',(a,source))
    self.db.execute('INSERT INTO pv140_go VALUES (?,?,?)',(a,int(go_eligible),go_rate))
    if quarterly:self.db.execute('INSERT INTO pv140_quarterly VALUES (?,NULL,NULL)',(a,))
  return True
 def record_import(self,start,end,kwh):
  """Persist a qualified import on exactly an existing valuation period."""
  a,b=stamp(start),stamp(end);value=number(kwh,0,Decimal('2400'))
  with self.db:
   interval=self.db.execute('SELECT end_us FROM pv140_intervals WHERE start_us=?',(a,)).fetchone()
   if interval is None or interval[0]!=b:raise ValueError('Période import non comparable')
   old=self.db.execute('SELECT end_us,kwh FROM pv143_import WHERE start_us=?',(a,)).fetchone()
   if old:
    if b<old[0] or (b>old[0] and value<Decimal(old[1])):raise ValueError('Index import non monotone')
    if b==old[0]:
     if value!=Decimal(old[1]):raise ValueError('Index import contradictoire')
     return False
    self.db.execute('UPDATE pv143_import SET end_us=?,kwh=? WHERE start_us=?',(b,str(value),a))
   else:self.db.execute('INSERT INTO pv143_import VALUES (?,?,?)',(a,b,str(value)))
  return True
 def record_go(self,start,eligible,rate):
  """Freeze eligibility and rate per interval, independently of energy sale."""
  key=stamp(start)
  if type(eligible) is not bool:raise ValueError('Éligibilité GO inconnue')
  if not eligible and rate is not None:raise ValueError('Taux GO sans éligibilité')
  value=None if rate is None else number(rate,Decimal('0'),Decimal('10'))
  row=(key,int(eligible),None if value is None else str(value))
  with self.db:
   if not self.db.execute('SELECT 1 FROM pv140_intervals WHERE start_us=?',(key,)).fetchone():raise ValueError('Intervalle absent')
   old=self.db.execute('SELECT start_us,eligible,rate FROM pv140_go WHERE start_us=?',(key,)).fetchone()
   if old:
    if old!=row:raise ValueError('GO déjà enregistrée différemment')
    return False
   self.db.execute('INSERT INTO pv140_go VALUES (?,?,?)',row)
  return True
 def mark_quarterly(self,start,*,contract_confirmed,minimum_confirmed):
  if contract_confirmed is not True or minimum_confirmed is not True:raise ValueError('Contrat et plancher non confirmés')
  key=stamp(start)
  with self.db:
   if not self.db.execute('SELECT 1 FROM pv140_intervals WHERE start_us=?',(key,)).fetchone():raise ValueError('Intervalle absent')
   self.db.execute('INSERT OR IGNORE INTO pv140_quarterly VALUES (?,NULL,NULL)',(key,))
 def settle_quarter(self,start,end,rate,*,source):
  """Settle explicitly marked intervals only; energy and GO stay immutable."""
  a,b=stamp(start),stamp(end);value=number(rate,Decimal('-10'),Decimal('10'))
  if b<=a or not isinstance(source,str) or not source.strip():raise ValueError('Référence invalide')
  final=str(max(Decimal('.06'),value))
  with self.db:
   rows=self.db.execute('SELECT q.start_us,q.final_rate,q.source FROM pv140_quarterly q JOIN pv140_intervals i ON i.start_us=q.start_us WHERE i.start_us>=? AND i.end_us<=?',(a,b)).fetchall()
   if not rows:raise ValueError('Aucun intervalle trimestriel')
   for key,old,src in rows:
    if old is not None and (Decimal(old)!=Decimal(final) or src!=source):raise ValueError('Prix définitif contradictoire')
   self.db.executemany('UPDATE pv140_quarterly SET final_rate=?,source=? WHERE start_us=?',[(final,source,key) for key,_,_ in rows])
  return len(rows)
 def summary(self):
  rows=self.db.execute('SELECT start_us,end_us,pv,self_kwh,export_kwh,buy,sell FROM pv140_intervals ORDER BY start_us').fetchall()
  if not rows:return {'status':'unavailable','reason':'Aucun intervalle couvert'}
  pv=own=sold=own_cost=sale=missing=go=go_unknown=Decimal(0);imported=import_cost=Decimal(0);import_missing=import_unpriced=0;gaps=0;previous=None;provisional=0;quarters={};last_applied=None
  has_import=bool(self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pv143_import'").fetchone())
  for a,b,p,c,e,buy,sell in rows:
   if previous is not None and a!=previous:gaps+=1
   previous=b;p,c,e=map(Decimal,(p,c,e));pv+=p;own+=c;sold+=e
   if buy is None:missing+=c
   else:own_cost+=c*Decimal(buy)
   record_import=self.db.execute('SELECT kwh FROM pv143_import WHERE start_us=? AND end_us=?',(a,b)).fetchone() if has_import else None
   if record_import is None:import_missing+=1
   else:
    volume=Decimal(record_import[0]);imported+=volume
    if buy is None:
     if volume>0:import_unpriced+=1
    else:import_cost+=volume*Decimal(buy)
   quarter=self.db.execute('SELECT final_rate,source FROM pv140_quarterly WHERE start_us=?',(a,)).fetchone()
   if quarter is not None:
    local=datetime.fromtimestamp(a/1000000,timezone.utc).astimezone(ZoneInfo('Europe/Zurich'))
    key=(local.year,(local.month-1)//3+1)
    group=quarters.setdefault(key,{'provisional_rates':set(),'final_rates':set(),'provisional_unpriced':False})
    if quarter[0] is None:
     provisional+=1
     if sell is None:group['provisional_unpriced']=True
     else:group['provisional_rates'].add(sell)
    else:
     sell=quarter[0];group['final_rates'].add(sell)
   if sell is None:missing+=e
   else:sale+=e*Decimal(sell)
   record=self.db.execute('SELECT eligible,rate FROM pv140_go WHERE start_us=?',(a,)).fetchone()
   if record is None or (record[0] and record[1] is None):go_unknown+=e
   elif record[0]:go+=e*Decimal(record[1])
   last_applied={'start_us':a,'end_us':b,'pv_kwh':str(p),'export_kwh':str(e),
                 'import_kwh':record_import[0] if record_import else None,'buy_chf_kwh':buy,
                 'sell_chf_kwh':sell,'sell_basis':'quarterly_final' if quarter and quarter[0] is not None else 'quarterly_provisional' if quarter else 'configured',
                 'go_eligible':bool(record[0]) if record else None,'go_chf_kwh':record[1] if record and record[0] else None}
  has_daily=bool(self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pv140_daily'").fetchone())
  daily_count=self.db.execute('SELECT count(*) FROM pv140_daily').fetchone()[0] if has_daily else 0
  if last_applied is not None:
   daily_source=None
   if has_daily:
    cols={r[1] for r in self.db.execute('PRAGMA table_info(pv140_daily)')}
    row=self.db.execute('SELECT '+('source' if 'source' in cols else "'index journaliers'")+' FROM pv140_daily WHERE start_us=?',(last_applied['start_us'],)).fetchone()
    if row:daily_source=row[0]
   last_applied['method']=daily_source or 'quarts couverts'
   last_applied['coverage_seconds']=(last_applied['end_us']-last_applied['start_us'])/1000000
   last_applied['import_coverage']='qualified' if last_applied['import_kwh'] is not None else 'missing'
   last_applied['export_coverage']='qualified'
   if last_applied['sell_basis']=='quarterly_final':
    from .ofen_reference_140 import URL
    last_applied['sell_origin']='ofen' if quarter and quarter[1]==URL else 'other'
   else:last_applied['sell_origin']='configured'
  methods=([r[0] for r in self.db.execute('SELECT DISTINCT source FROM pv140_daily ORDER BY source')] if has_daily and daily_count and 'source' in {r[1] for r in self.db.execute('PRAGMA table_info(pv140_daily)')} else (["index journaliers"] if daily_count else []))+(["quarts couverts"] if len(rows)>daily_count else [])
  quarterly_rates=[{'year':year,'quarter':q,'provisional_rates':sorted(g['provisional_rates'],key=Decimal),'provisional_unpriced':g['provisional_unpriced'],'final_rates':sorted(g['final_rates'],key=Decimal)} for (year,q),g in sorted(quarters.items())]
  comparable=not (import_missing or import_unpriced or missing or go_unknown)
  financial={'import_kwh':str(imported) if not import_missing else None,'house_kwh':str(own+imported) if not import_missing else None,'self_ratio':str(own/pv) if pv>0 else None,'autonomy_ratio':str(own/(own+imported)) if not import_missing and own+imported>0 else None,'import_missing_periods':import_missing,'import_unpriced_periods':import_unpriced,'purchase_chf':str(import_cost) if not (import_missing or import_unpriced) else None,'comparison_chf':str(import_cost-own_cost-sale-go) if comparable else None,'net_bill_chf':str(import_cost-sale-go) if comparable else None}
  return {**financial,'last_applied':last_applied,'methods':methods,'quarterly_rates':quarterly_rates,'status':'partial' if gaps or missing or go_unknown else 'complete','start_us':rows[0][0],'end_us':rows[-1][1],'gaps':gaps,'provisional_intervals':provisional,'quarter_final_rates':[r[0] for r in self.db.execute('SELECT DISTINCT final_rate FROM pv140_quarterly WHERE final_rate IS NOT NULL ORDER BY final_rate')],'pv_kwh':str(pv),'self_kwh':str(own),'export_kwh':str(sold),'self_chf':str(own_cost),'sale_chf':str(sale),'go_chf':str(go),'go_unknown_kwh':str(go_unknown),'total_chf':str(own_cost+sale+go),'unpriced_kwh':str(missing)}

def collect_replay(ledger, slots, *, topology_verified, effective_at, buy, sell, go_eligible, go_rate):
 """Import only complete replay quarters after explicit rate configuration.

 `boiler` is already included in self-consumption. No frozen summary is edited.
 Returns counts of accepted, duplicate and unqualified intervals.
 """
 if topology_verified is not True: raise ValueError('Topologie photovoltaïque non confirmée')
 if type(go_eligible) is not bool or (not go_eligible and go_rate is not None):raise ValueError('Paramètres GO invalides')
 if go_rate is not None:number(go_rate,Decimal('0'),Decimal('10'))
 if buy is not None:number(buy,Decimal('-10'),Decimal('10'))
 if sell is not None:number(sell,Decimal('-10'),Decimal('10'))
 effective=stamp(effective_at);accepted=duplicates=skipped=0
 for row in slots:
  try:
   at=datetime.fromisoformat(row['start_utc'].replace('Z','+00:00'));a=stamp(at)
   if a%900000000 or a<effective:skipped+=1;continue
   p=number(row['pv_kwh'],0,Decimal('25'));e=number(row['export_kwh'],0,Decimal('25'))
   if row.get('import_kwh') is None or e>p:skipped+=1;continue
   number(row['import_kwh'],0,Decimal('25'))
   from datetime import timedelta
  except (KeyError,TypeError,ValueError,OverflowError):
   skipped+=1;continue
  new=ledger.record(at,at+timedelta(minutes=15),p,p-e,e,buy,sell)
  ledger.record_go(at,go_eligible,go_rate)
  ledger.record_import(at,at+timedelta(minutes=15),row['import_kwh'])
  contract=ledger.db.execute('SELECT quarterly FROM pv140_contract WHERE at_us<=? ORDER BY at_us DESC LIMIT 1',(a,)).fetchone()
  if contract and contract[0]:ledger.mark_quarterly(at,contract_confirmed=True,minimum_confirmed=True)
  if new:accepted+=1
  else:duplicates+=1
 return {'accepted':accepted,'duplicates':duplicates,'skipped':skipped}


def read_existing(path, *, now=None):
 """Read only an existing ledger, without creating or migrating a database."""
 if path is None or not path.is_file():return {'status':'unavailable','reason':'Aucun bilan valorisé disponible'}
 try:
  from contextlib import closing
  with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=.2)) as db:
   db.execute('PRAGMA query_only=ON')
   # Bypass schema initialization, which must never run from a GET.
   ledger=object.__new__(PVValue);ledger.db=db
   result=ledger.summary()
   instant=stamp(now if now is not None else datetime.now(timezone.utc))
   query=('SELECT r.at_us,r.buy,r.sell,r.go_eligible,r.go_rate,COALESCE(c.quarterly,0) '
          'FROM pv140_rates r LEFT JOIN pv140_contract c ON c.at_us=r.at_us ')
   fields=('at_us','buy','sell','go_eligible','go_rate','quarterly_confirmed')
   active=db.execute(query+'WHERE r.at_us<=? ORDER BY r.at_us DESC LIMIT 1',(instant,)).fetchone()
   pending=db.execute(query+'WHERE r.at_us>? ORDER BY r.at_us DESC LIMIT 1',(instant,)).fetchone()
   result['active_configuration']=dict(zip(fields,active)) if active else None
   result['scheduled_configuration']=dict(zip(fields,pending)) if pending else None
   result['configuration']=result['scheduled_configuration'] or result['active_configuration']
   return result
 except (OSError,sqlite3.Error,ValueError,TypeError):return {'status':'unavailable','reason':'Registre illisible ou incompatible'}

def collect_dated_replay(ledger,slots,*,topology_verified):
 """Value replay quarters only when one configuration covers the whole interval."""
 from datetime import timedelta
 if topology_verified is not True:raise ValueError('Topologie photovoltaïque non confirmée')
 result={'accepted':0,'duplicates':0,'skipped':0,'unconfigured':0}
 for row in slots:
  try:
   at=datetime.fromisoformat(row['start_utc'].replace('Z','+00:00'));rate=ledger.rates_at(at,at+timedelta(minutes=15))
  except (KeyError,TypeError,ValueError,OverflowError):result['skipped']+=1;continue
  if rate is None:result['unconfigured']+=1;continue
  batch=collect_replay(ledger,[row],topology_verified=True,effective_at=at,**rate)
  for k,v in batch.items():result[k]+=v
 return result
