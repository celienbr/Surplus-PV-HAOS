"""Prospective display convention for already accounted boiler energy."""
from math import isfinite

def _number(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0

def estimated_distribution(total, qualified, witness=None, origins=None):
    """Preserve qualified origins and leave unsupported energy unattributed.

    This is a display estimate, not a measurement, and never creates energy
    for intervals absent from the independent boiler ledger.
    """
    if type(total) is not dict or not _number(total.get('kwh')) or not _number(total.get('seconds')):
        return None
    if total['seconds'] <= 0:
        return None
    amount=total['kwh']
    if qualified is None:
        solar=grid=convention=0.
        baseline={}
    elif type(qualified) is dict and qualified.get('subset_of_boiler_total') is True:
        if not all(_number(qualified.get(k)) for k in ('boiler_kwh','grid_kwh','unknown_kwh','total_kwh','seconds')):
            return None
        solar,grid=qualified['boiler_kwh'],qualified['grid_kwh']
        if (qualified['seconds'] > total['seconds']+1e-6 or
            qualified['total_kwh'] > amount+1e-6 or
            abs(solar+grid+qualified['unknown_kwh']-qualified['total_kwh']) > 1e-6):
            return None
        convention=qualified.get('grid_convention_kwh',0.)
        if not _number(convention) or convention > grid+1e-6: return None
        baseline=qualified
    else:
        return None
    remainder=amount-solar-grid
    if remainder < -1e-9: return None
    remainder=max(0.,remainder)
    provenance = surplus_reconciliation(total, qualified, witness, origins)
    surplus_wh = provenance['dac_wh'] if provenance else 0.
    added = (surplus_wh-provenance['solar_already_wh'])/1000 if provenance else 0.
    reclassified = provenance['grid_reclassified_wh']/1000 if provenance else 0.
    if added < -1e-9 or added > remainder+grid+1e-9 or reclassified > grid+1e-9:
        provenance=None;surplus_wh=added=reclassified=0.
    added=max(0.,min(added,remainder+grid))
    solar += added
    # Only the grid portion actually qualified by evidence remains grid.
    # A missing origin is never converted to an electrical import.
    grid=max(0.,grid-reclassified)
    unknown=max(0.,amount-solar-grid)
    return {'subset_of_boiler_total':True,'seconds':total['seconds'],'through':total.get('through'),
            'boiler_kwh':solar,'grid_kwh':grid,'unknown_kwh':unknown,'total_kwh':amount,
            'grid_convention_kwh':None if reclassified > 0 else convention,'other_kwh':baseline.get('other_kwh'),
            'export_kwh':baseline.get('export_kwh'),
            'boiler_only_export':bool(surplus_wh>0 or not baseline or baseline.get('boiler_only_export',False)),
            'grid_fallback_kwh':0.,'unattributed_before_estimation_kwh':remainder,
            'grid_fallback_reason':'UNRESOLVED_ORIGIN',
            'surplus_convention_kwh':surplus_wh/1000, 'grid_reclassified_kwh':reclassified,
            'estimated_origin':True}

def _ordered(rows):
    ordered=sorted(rows,key=lambda row:row.a)
    if any(row.a>=row.b or (i and ordered[i-1].b>row.a) for i,row in enumerate(ordered)):
        raise ValueError('overlapping spans')
    return ordered

def _overlap_wh(values, spans):
    """Integrate linear values only within nonoverlapping selected spans."""
    a=_ordered(values);b=_ordered(spans);i=j=0;total=0.
    while i<len(a) and j<len(b):
        left=max(a[i].a,b[j].a);right=min(a[i].b,b[j].b)
        if left<right: total+=a[i].wh(left,right)
        if a[i].b <= b[j].b:i+=1
        else:j+=1
    return total

def surplus_reconciliation(total, share, witness, origins):
    """Return proven-intent additions and reclassified grid Wh, or None."""
    try:
        from .partition_diagnostic import Slice, safe_partition
        from .history_store import parse_time
        if witness is not None and callable(getattr(witness, 'reconciliation', None)):
            return witness.reconciliation(total, share)
        if witness is None or origins is None or safe_partition(witness,total,share) is None:
            return None
        selected=[]
        for start,end,origin,observed_at in origins:
            if origin=='SURPLUS':
                a,b=parse_time(start).timestamp(),parse_time(end).timestamp()
                selected.append(Slice(a,b))
        if len(selected)>4096:return None
        dac_wh=_overlap_wh(witness.dac,selected)
        solar_wh=_overlap_wh(witness.solar,selected)+_overlap_wh(witness.exported,selected)
        grid_wh=_overlap_wh(witness.grid,selected)
        if min(dac_wh,solar_wh,grid_wh)<-1e-8 or solar_wh+grid_wh>dac_wh+1e-6:
            return None
        return {'dac_wh':max(0.,dac_wh),'solar_already_wh':max(0.,solar_wh),
                'grid_reclassified_wh':max(0.,grid_wh)}
    except Exception:
        return None
