"""Bounded read-only weather advice for the local interface."""
from dataclasses import asdict
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo
from .auto_target import resolve_auto_target
from .weather_advice_sources import from_sources

ZONE=ZoneInfo('Europe/Zurich')
def preview(snapshot, now, reader):
 options=snapshot['options']; witness=resolve_auto_target(options,snapshot.get('weather',{}),snapshot.get('predictive',{}),now)
 result={'status':'UNAVAILABLE','reason':None,'auto_witness':witness,'advice':None,'quality':'Conseil informatif, aucune commande.'}
 profile=snapshot.get('profile') or {}
 if not profile.get('forecast_source_generated_at'):
  result['reason']='Date de génération distante Forecast.Solar absente ; fraîcheur de la série horaire non attestée.';return result
 temp=snapshot.get('boiler_temperature_diagnostic') or {}
 if temp.get('status')!='FRESH' or not isinstance(temp.get('value_c'),(int,float)):
  result['reason']='Température boiler indisponible ou périmée.';return result
 # Two completed local days, bounded by the archive reader's existing limits.
 day=now.astimezone(ZONE).date();history=[]
 try:
  for ago in (1,2):
   data=reader(day=day-timedelta(days=ago),combine=True)
   if data.get('status')!='ok' or data.get('page',{}).get('partial'):
    raise ValueError('Archives locales insuffisantes ou incomplètes.')
   history.extend(data.get('slots',[]))
  at=now.astimezone(timezone.utc).replace(second=0,microsecond=0)
  at+=timedelta(minutes=(-at.minute)%15)
  out=from_sources(now=at,history=history,profile=profile,water_c=temp['value_c'],options=options,weather=snapshot.get('weather',{}),predictive=snapshot.get('predictive',{}),minimum_c=options['weather_min_c'],volume_l=options['weather_volume_l'],demand_kwh=options['weather_heat_demand_kwh'],comfort_buffer_c=options['weather_buffer_c'],confidence=.65)
  result.update(status=out['advice'].state,reason=out['reason'] or out['advice'].explanation,advice=asdict(out['advice']),quality=out['quality'],coverage=out['coverage'],start=out['start'].isoformat(),end=out['end'].isoformat(),confidence=.65)
 except (ValueError,TypeError,KeyError,OSError) as error:result['reason']=str(error)[:180]
 return result
