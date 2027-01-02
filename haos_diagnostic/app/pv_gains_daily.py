"""Read-only, prospective site-counter periods for PV valuation."""
from contextlib import closing
from datetime import datetime,time,timedelta,timezone
import sqlite3
import json
from math import isfinite
from zoneinfo import ZoneInfo
from .grid_indices import SENSORS, BOUNDARY, _read, _valid_window, boundary_value, counter_delta, enabled

UTC=timezone.utc
ZONE=ZoneInfo('Europe/Zurich')

def diagnosed(result,reason,solar=(),exported=(),imported=()):
    """Only bounded counts and categorical causes; never raw index values."""
    count=lambda rows:sum(value is not None for _,value in rows)
    result['diagnostic']={'reason':reason,'solar_valid':min(100000,count(solar)),
                          'export_valid':min(100000,count(exported)),
                          'import_valid':min(100000,count(imported)),
                          'invalid':min(100000,sum(value is None for rows in (solar,exported,imported) for _,value in rows))}
    return result

def skipped_imports(rates,start,cutoff,imported):
    """Revisit exact existing-quarter windows, without recalculating PV."""
    result=[]
    for index,rate in enumerate(rates):
        if not rate.get('skip'):continue
        a=max(start,rate['at']);b=min(cutoff,rates[index+1]['at'] if index+1<len(rates) else cutoff)
        if a>=b or not _valid_window(imported,a,b):continue
        try:value=counter_delta(imported,a,b)
        except (TypeError,ValueError,OverflowError):continue
        if value is not None:result.append({'start':a,'end':b,'kwh':value})
    return result

def read_daily(path,day,now,options,rates):
    """Only use exactly bounded counters. No interpolation or synthetic prices."""
    if path is None or not enabled(options):return diagnosed({'periods':[],'incomplete':True},'configuration_incomplete')
    start=datetime.combine(day,time.min,tzinfo=ZONE).astimezone(UTC)
    end=datetime.combine(day+timedelta(days=1),time.min,tzinfo=ZONE).astimezone(UTC)
    cutoff=min(end,now.astimezone(UTC))
    if cutoff<=start:return diagnosed({'periods':[],'incomplete':True},'period_not_started')
    try:
        with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            override=options.get('gplugk_energy_index_unit','auto')
            solar=_read(db,'today',options['pv_actual_energy_today_entity'],start,cutoff)
            exported=_read(db,'grid_export',SENSORS['grid_export'],start-BOUNDARY,cutoff,override)
            imported=_read(db,'grid_import',SENSORS['grid_import'],start-BOUNDARY,cutoff,override)
    except (OSError,ValueError,TypeError,sqlite3.Error):
        fallback=frozen_daily(path,day,now,options,rates)
        return diagnosed(fallback,'frozen_fallback' if fallback['periods'] else 'history_unavailable')
    if not rates:return diagnosed({'periods':[],'incomplete':True},'tariff_absent',solar,exported,imported)
    imports=skipped_imports(rates,start,cutoff,imported)
    if not solar or not exported:
        fallback=frozen_daily(path,day,now,options,rates);fallback['imports']=imports
        return diagnosed(fallback,'frozen_fallback' if fallback['periods'] else ('solar_absent' if not solar else 'export_absent'),solar,exported,imported)
    # A confirmed zero shortly after midnight proves zero at midnight for a
    # non-negative daily counter; no such inference is made for network indices.
    if solar[0][0]>start and solar[0][0]-start<=BOUNDARY and solar[0][1]==0:
        solar.insert(0,(start,0.))
    groups=[];incomplete=not rates or rates[0]['at']>start
    for index,rate in enumerate(rates):
        if rate.get('skip'):continue
        a=max(start,rate['at']);b=min(cutoff,rates[index+1]['at'] if index+1<len(rates) else cutoff)
        if a>=b:continue
        # If the tariff boundary is not evidenced, start at the first later
        # common counter instant and explicitly mark the omitted prefix.
        starts=[a]+sorted({at for at,v in solar+exported if v is not None and a<at<b})
        first=next((at for at in starts if boundary_value(solar,at) is not None
                    and boundary_value(exported,at) is not None),None)
        if first is None:incomplete=True;continue
        if first>a:incomplete=True
        a=first
        # Prefer the latest evidenced endpoint, including at dusk. A tariff
        # boundary is never crossed; an uncovered suffix stays a visible gap.
        candidates=sorted({at for at,v in solar+exported if v is not None and a<at<=b}|{b},reverse=True)
        found=None
        for stop in candidates:
            if not _valid_window(solar,a,stop) or not _valid_window(exported,a,stop):continue
            try:
                pv=counter_delta(solar,a,stop);out=counter_delta(exported,a,stop)
            except (TypeError,ValueError,OverflowError):continue
            if pv is None or out is None or out>pv+1e-9:continue
            incoming=None
            if _valid_window(imported,a,stop):
                try:incoming=counter_delta(imported,a,stop)
                except (TypeError,ValueError,OverflowError):pass
            found={'start':a,'end':stop,'pv':pv,'export_kwh':out,'import_kwh':incoming,**{k:rate[k] for k in ('buy','sell','go_eligible','go_rate','quarterly')}};break
        if found is None:incomplete=True
        else:
            groups.append(found)
            if found['end']<b:incomplete=True
    if groups:
        reason='import_incomplete' if any(p.get('import_kwh') is None for p in groups) else 'bounds_partial' if incomplete else 'covered'
        return diagnosed({'periods':groups,'imports':imports,'incomplete':incomplete},reason,solar,exported,imported)
    fallback=frozen_daily(path,day,now,options,rates);fallback['imports']=imports
    return diagnosed(fallback,'frozen_fallback' if fallback['periods'] else 'no_common_bounds',solar,exported,imported)


def frozen_daily(path,day,now,options,rates):
    """Fallback only for a frozen same-period index balance under one tariff."""
    empty={'periods':[],'incomplete':True}
    if not enabled(options) or not rates or any(r.get('skip') for r in rates):return empty
    start=datetime.combine(day,time.min,tzinfo=ZONE).astimezone(UTC)
    end=datetime.combine(day+timedelta(days=1),time.min,tzinfo=ZONE).astimezone(UTC)
    try:
        with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            row=db.execute('SELECT captured_at,payload FROM daily_energy_snapshot_v1 WHERE local_day=?',(day.isoformat(),)).fetchone()
        if not row:return empty
        captured=datetime.fromisoformat(row[0]);data=json.loads(row[1]);counter=data.get('counter_pv')
        if not isinstance(counter,dict):return empty
        through=datetime.fromisoformat(counter['through']);seconds=counter['seconds'];pv=counter['production_kwh'];exported=counter['export_kwh']
        if captured.tzinfo is None or through.tzinfo is None or captured>now or through>captured or not start<through<=end:return empty
        if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in (seconds,pv,exported)):return empty
        if abs(seconds-(through-start).total_seconds())>1 or exported>pv or pv>2400:return empty
        applicable=[r for r in rates if r['at']<=start]
        if not applicable or any(start<r['at']<through for r in rates):return empty
        incoming=counter.get('import_kwh');incoming=incoming if type(incoming) in (int,float) and isfinite(incoming) and 0<=incoming<=2400 else None
        rate=applicable[-1];period={'start':start,'end':through,'pv':pv,'export_kwh':exported,'import_kwh':incoming,'source':'bilan figé estimé',**{k:rate[k] for k in ('buy','sell','go_eligible','go_rate','quarterly')}}
        return {'periods':[period],'incomplete':True}
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,OverflowError):return empty
