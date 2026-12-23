"""Bounded accounting-only summary of selected slices."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from json import dumps
from math import floor, isfinite, isclose

MAX_INPUT = 4096
MAX_BYTES = 2048
KINDS = ('no_candidate','source_mismatch','power_mismatch','mixed_rejection',
         'undetermined','qualified_attributed','qualified_remainder',
         'export_attributed','export_remainder')

@dataclass(frozen=True)
class Slice:
    a: float
    b: float
    p: float = 0.
    q: float = 0.
    reason: str = 'unknown'

    def wh(self, a, b):
        return (2*self.p+(self.q-self.p)*(a+b-2*self.a)/(self.b-self.a))*(b-a)/7200

def bounded_summary(dac, candidates, accepted, exported, *, limit=MAX_INPUT):
    """Lists are already clipped at the same local-day/cutoff bounds.

    Winning slices must be the original production selection, not the output
    of a second join on shortened endpoints. Candidate reasons are optional.
    No inference is made about a portion lacking a DAC segment.
    """
    groups = dac, candidates, accepted, exported
    if sum(map(len, groups)) > limit:
        return {'state':'INPUT_LIMIT'}
    events = defaultdict(list)
    for g, rows in enumerate(groups):
        for idx, r in enumerate(rows):
            if not isinstance(r, Slice) or not all(
                type(v) in (float,int) and isfinite(v) and abs(v)<=1e10
                for v in (r.a,r.b,r.p,r.q)
            ) or r.a>=r.b or not (0<=r.p<=100000 and 0<=r.q<=100000):
                return {'state':'INVALID_INPUT'}
            events[r.a].append((g, idx, True))
            events[r.b].append((g, idx, False))
    totals, active, total = Counter(), [set() for _ in groups], 0.
    reasons_active=Counter()
    edges = sorted(events)
    for a,b in zip(edges,edges[1:]):
        for g,idx,on in events[a]:
            if g==1:
                raw=candidates[idx].reason
                key=raw if type(raw) is str and raw in ('source','power') else 'unknown'
                reasons_active[key]+=1 if on else -1
            if on:
                active[g].add(idx)
            else:
                active[g].remove(idx)
        d,c,q,e=active
        if len(d)>1 or len(q)>1 or len(e)>1 or (e and (q or c)) or ((q or e) and not d):
            return {'state':'OVERLAP_OR_OUTSIDE_DAC'}
        if not d:
            continue
        w=dac[next(iter(d))].wh(a,b)
        total+=w
        if q or e:
            src, label = (accepted[next(iter(q))],'qualified') if q else (exported[next(iter(e))],'export')
            x=src.wh(a,b)
            if x>w and not isclose(x,w,rel_tol=1e-10,abs_tol=1e-9):
                return {'state':'POWER_INCONSISTENT'}
            x=min(x,w)
            totals[label+'_attributed']+=x
            totals[label+'_remainder']+=w-x
        else:
            reasons={r for r,n in reasons_active.items() if n>0}
            if not c: key='no_candidate'
            elif len(reasons)>1: key='mixed_rejection'
            elif reasons=={'source'}: key='source_mismatch'
            elif reasons=={'power'}: key='power_mismatch'
            else: key='undetermined'
            totals[key]+=w
    if not isclose(sum(totals.values()),total,rel_tol=1e-10,abs_tol=1e-8):
        return {'state':'NON_CONSERVATION'}
    units={k:floor(totals[k]*1000) for k in KINDS}
    target=round(total*1000)
    residual=target-sum(units.values())
    if not 0<=residual<=len(KINDS):
        return {'state':'ROUNDING_INCONSISTENT'}
    for k in sorted(KINDS,key=lambda k:totals[k]*1000-units[k],reverse=True)[:residual]:
        units[k]+=1
    result={'state':'OK','scope':'DAC_COVERED_ONLY','counted_wh':target/1000,'coverage_gaps_wh':None,
            'wh':{k:units[k]/1000 for k in KINDS}}
    if len(dumps(result, separators=(',',':'),allow_nan=False).encode())>MAX_BYTES:
        return {'state':'PAYLOAD_LIMIT'}
    return result


from threading import Lock

class AttemptContext:
    def __init__(self, limit=MAX_INPUT):
        self.limit=limit
        self.state='OK'
        self.dac=[]; self.candidates=[]; self.accepted=[]; self.exported=[]
        self._lock=Lock(); self._claimed=False; self._complete=False
    def claim(self):
        if not self._lock.acquire(blocking=False): return False
        try:
            if self._claimed: return False
            self._claimed=True
            return True
        finally: self._lock.release()
    def cancel(self, reason='INPUT_LIMIT'):
        self.state=reason
        self.dac.clear(); self.candidates.clear(); self.accepted.clear(); self.exported.clear()
    def add(self, group, a, b, p=0., q=0.):
        if self.state != 'OK': return
        try:
            if sum(map(len,(self.dac,self.candidates,self.accepted,self.exported))) >= self.limit:
                self.cancel(); return
            if a>=b: return
            getattr(self,group).append(Slice(a.timestamp(),b.timestamp(),p,q))
        except Exception: self.cancel('OBSERVER_ERROR')
    def window(self, start, end, first, last): self.add('dac',start,end,first,last)
    def candidate(self, start, end): self.add('candidates',start,end)
    def accepted_slice(self, start, end, first, last): self.add('accepted',start,end,first,last)
    def export_slice(self, start, end, power): self.add('exported',start,end,power,power)
    def finish(self): self._complete=True
    def summary(self):
        if self.state != 'OK': return {'state':self.state}
        if not self._complete: return {'state':'PENDING'}
        return bounded_summary(self.dac,self.candidates,self.accepted,self.exported)

EXCLUSIVE = ('no_candidate','undetermined','qualified_attributed','qualified_remainder',
             'export_attributed','export_remainder')
UNOBSERVED = ('source_mismatch','power_mismatch','mixed_rejection')

def safe_partition(context, total, share):
    """Return only conservative, reconciled accounting aggregates, or None."""
    try:
        if context is None or not context.dac or type(total) is not dict:
            return None
        sources = total.get('source_seconds')
        if type(sources) is not dict or set(sources) != {'estimated'}:
            return None
        result = context.summary()
        if (type(result) is not dict or result.get('state') != 'OK' or
                result.get('scope') != 'DAC_COVERED_ONLY' or result.get('coverage_gaps_wh') is not None):
            return None
        wh = result.get('wh')
        if type(wh) is not dict or set(wh) != set(KINDS): return None
        if any(type(wh[k]) not in (int,float) or not isfinite(wh[k]) or not 0 <= wh[k] <= 5000000 for k in KINDS): return None
        if any(wh[k] != 0 for k in UNOBSERVED): return None
        counted = result.get('counted_wh')
        total_kwh = total.get('kwh')
        if type(counted) not in (int,float) or not isfinite(counted) or not 0 <= counted <= 5000000: return None
        if type(total_kwh) not in (int,float) or not isfinite(total_kwh) or abs(counted-total_kwh*1000) > .002: return None
        if abs(sum(wh.values())-counted) > .002: return None
        if share is None:
            attributed = 0.
        elif type(share) is dict and share.get('subset_of_boiler_total') is True:
            solar,grid = share.get('boiler_kwh'),share.get('grid_kwh')
            if any(type(v) not in (int,float) or not isfinite(v) or v < 0 for v in (solar,grid)): return None
            attributed = (solar+grid)*1000
        else: return None
        if abs(wh['qualified_attributed']+wh['export_attributed']-attributed) > .004: return None
        safe={'scope':'DAC_COVERED_ONLY','counted_wh':counted,'coverage_gaps_wh':None,
              'wh':{k:wh[k] for k in EXCLUSIVE},'unobserved_rejection_causes':True}
        return safe if len(dumps(safe,separators=(',',':'),allow_nan=False).encode()) <= MAX_BYTES else None
    except Exception:
        return None

def validate_partition(raw, total, share):
    """Revalidate the bounded wire form against the accompanying accounting."""
    try:
        if type(raw) is not dict or set(raw) != {'scope','counted_wh','coverage_gaps_wh','wh','unobserved_rejection_causes'}:
            return None
        wh = raw.get('wh')
        if type(wh) is not dict or set(wh) != set(EXCLUSIVE) or raw.get('unobserved_rejection_causes') is not True:
            return None
        class Received:
            dac = (True,)
            def summary(self):
                return {'state':'OK','scope':raw['scope'],'counted_wh':raw['counted_wh'],
                        'coverage_gaps_wh':raw['coverage_gaps_wh'],
                        'wh':{**wh, **{k:0 for k in UNOBSERVED}}}
        return safe_partition(Received(), total, share)
    except Exception:
        return None
