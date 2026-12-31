"""Construct weather advice inputs from qualified local replay, never prices."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo
from .weather_advice import advise

ZONE=ZoneInfo('Europe/Zurich')
def _instant(s):
 d=datetime.fromisoformat(s.replace('Z','+00:00'))
 if d.tzinfo is None or d.utcoffset() is None: raise ValueError('Horodatage sans fuseau')
 return d.astimezone(timezone.utc)
def _valid(v):
 return not isinstance(v,bool) and isinstance(v,(int,float)) and isfinite(v) and 0<=v<=25

def from_sources(*, now, history, profile, water_c, options, weather, predictive,
                 minimum_c, volume_l, demand_kwh, comfort_buffer_c, confidence):
 """Use complete quarter replay, exclude estimated boiler consumption.

 Mean of at least two prior distinct local days per local quarter. Each complete
 hourly Forecast.Solar energy is distributed evenly across its four quarters.
 This assumes all non-boiler usage remains priority, including unlabelled loads.
 """
 if now.tzinfo is None or now.utcoffset() is None: raise ValueError('Date invalide')
 now=now.astimezone(timezone.utc)
 if now.second or now.microsecond or now.minute%15: raise ValueError('Date hors quart')
 groups=defaultdict(dict);conflicts=set()
 for r in history:
  try:
   at=_instant(r['start_utc']); vals=[r[k] for k in ('pv_kwh','import_kwh','export_kwh','boiler_kwh')]
   if at>=now or not all(_valid(x) for x in vals):continue
   load=vals[0]+vals[1]-vals[2]-vals[3]
   if load<0:continue
   local=at.astimezone(ZONE);key=(local.hour,local.minute);d=local.date()
   if d in groups[key] and abs(groups[key][d]-load)>1e-8:conflicts.add((key,d))
   else:groups[key][d]=load
  except (KeyError,TypeError,ValueError,OverflowError):continue
 for key,d in conflicts:groups[key].pop(d,None)
 solar={};duplicated=set()
 for p in profile.get('points',[]):
  try:
   at=_instant(p['at']);value=p['pv_wh']
   if at.minute or at.second or p.get('solar_coverage_seconds')!=3600 or not _valid(value/1000):continue
   if at in solar:duplicated.add(at)
   else:solar[at]=value/4000
  except (KeyError,TypeError,ValueError,OverflowError):continue
 for at in duplicated:solar.pop(at,None)
 enddate=now.astimezone(ZONE).date()+timedelta(days=2)
 end=datetime(enddate.year,enddate.month,enddate.day,tzinfo=ZONE).astimezone(timezone.utc)
 slots=[];at=now
 while at<end:
  loc=at.astimezone(ZONE);observed=groups[(loc.hour,loc.minute)];hour=at.replace(minute=0,second=0,microsecond=0)
  if len(observed)>=2 and hour in solar:slots.append({'start':at,'pv_kwh':solar[hour],'priority_kwh':sum(observed.values())/len(observed)})
  at+=timedelta(minutes=15)
 try: updated=_instant(profile['forecast_source_generated_at'])
 except (KeyError,ValueError,TypeError,AttributeError):updated=None
 result=advise(now=now,slots=slots,forecast_updated_at=updated,water_c=water_c,options=options,weather=weather,predictive=predictive,minimum_c=minimum_c,volume_l=volume_l,demand_kwh=demand_kwh,comfort_buffer_c=comfort_buffer_c,confidence=confidence)
 result['quality']+=' Charge moyenne de deux jours locaux ou plus, boiler estimé exclu ; production horaire répartie uniformément. Tous les usages restants sont prioritaires.'
 return result
