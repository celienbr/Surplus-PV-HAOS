"""Best-effort in-memory provenance for already acknowledged commands.

No I/O and no effect on command execution. A marker is valid only after a
fresh, successful decision and is invalidated by any change of identity.
"""

def update(previous, output, state, power, new_sample, allowed):
    try:
        ack=output.get('last_i2c') or {}; dac=output.get('dac') or {}
        label={'AUTO_READY':'SURPLUS','COMFORT_BACKUP':'COMFORT'}.get(state)
        if (not allowed or label is None or output.get('mode')!='AUTO_REEL'
                or not output.get('enabled') or output.get('auto_suspended') or output.get('error')
                or not dac.get('ready') or ack.get('result')!='ACK'
                or type(ack.get('end_ns')) is not int or ack['end_ns']<=0
                or output.get('requested_ma') in (None,0)
                or dac.get('last_acknowledged_ma')!=output.get('requested_ma')
                or power is None or power!=output.get('auto_requested_power_w')):
            return None
        value=(label,ack['end_ns'],output['revision'],output['requested_ma'])
        if new_sample:
            return value
        return value if value==previous else None
    except Exception:
        return None

def tag(reading, marker):
    try:
        if reading.source!='estimated' or reading.status not in ('DAC_CONFIRMED','BACKUP_CONFIRMED'):
            return None
        mode,revision=reading.identity[:2]
        if mode=='MANUEL_REEL' and reading.status=='DAC_CONFIRMED':
            return ('MANUAL',reading.ack,revision)
        if (mode=='AUTO_REEL' and marker is not None and marker[1]==reading.ack
                and marker[2]==revision and
                ((marker[0]=='SURPLUS' and reading.status=='DAC_CONFIRMED') or
                 (marker[0]=='COMFORT' and reading.status=='BACKUP_CONFIRMED'))):
            return (marker[0],reading.ack,revision,marker[4])
    except (TypeError,IndexError,AttributeError):
        pass
    return None

# The calculation witness is per call and never enters the control loop.
from .partition_diagnostic import AttemptContext, Slice, bounded_summary

class DisplayWitness(AttemptContext):
    allow_unqualified = True
    def __init__(self, limit=20000):
        super().__init__(min(limit,20000))
        self.solar=[]; self.grid=[]
    def cancel(self, reason='INPUT_LIMIT'):
        super().cancel(reason)
        self.solar.clear(); self.grid.clear()
    def summary(self):
        if self.state != 'OK': return {'state':self.state}
        if not self._complete: return {'state':'PENDING'}
        return bounded_summary(self.dac,self.candidates,self.accepted,self.exported,limit=self.limit)
    def accepted_parts(self, start, end, solar_a, solar_b, grid_a, grid_b):
        if self.state!='OK': return
        try:
            if sum(map(len,(self.dac,self.candidates,self.accepted,self.exported,self.solar,self.grid)))+2>self.limit:
                self.cancel();return
            self.add('solar',start,end,solar_a,solar_b)
            self.add('grid',start,end,grid_a,grid_b)
        except Exception:
            self.cancel('OBSERVER_ERROR')
    def add(self, group, a, b, p=0., q=0.):
        if self.state != 'OK': return
        try:
            rows=getattr(self,group)
            # Joining adjacent constant slices is exact and keeps ordinary
            # multi-hour plateaus within the observation budget.
            left,right=a.timestamp(),b.timestamp()
            if rows and rows[-1].b == left and rows[-1].p == rows[-1].q == p == q and left < right:
                last=rows[-1];rows[-1]=Slice(last.a,right,p,q);return
            if sum(map(len,(self.dac,self.candidates,self.accepted,self.exported,self.solar,self.grid))) >= self.limit:
                self.cancel();return
            super().add(group,a,b,p,q)
        except Exception:
            self.cancel('OBSERVER_ERROR')

class StreamingDisplayWitness(DisplayWitness):
    """Per-calculation overlap totals; the diagnostic trace retains its own cap."""
    def __init__(self, origins, *, detailed=True):
        super().__init__()
        if not detailed: self.state = 'NOT_COLLECTED'
        from .history_store import parse_time
        self.streaming_ok = False
        self.stream_totals = {k: [0., 0.] for k in ('dac','solar','grid','export')}
        self.stream_end = {}
        self.origin_bounds = []
        try:
            if origins is None: return
            from array import array
            if isinstance(origins, array):
                if origins.typecode != 'd' or len(origins)%2 or len(origins)>172800:return
                self.origin_bounds=origins
                self.streaming_ok=True
                return
            if len(origins)>4096:return
            for a,b,kind,_ in origins:
                if kind != 'SURPLUS': continue
                a,b=parse_time(a).timestamp(),parse_time(b).timestamp()
                if a >= b or (self.origin_bounds and self.origin_bounds[-1][1] > a): return
                self.origin_bounds.append((a,b))
            self.streaming_ok = True
        except Exception:
            self.streaming_ok = False

    def _stream(self, kind, start, end, p, q):
        if not self.streaming_ok: return
        try:
            from bisect import bisect_right
            from math import isfinite
            a,b=start.timestamp(),end.timestamp()
            if not all(isfinite(x) for x in (a,b,p,q)) or a>=b or p<0 or q<0 or a < self.stream_end.get(kind,a):
                self.streaming_ok=False; return
            self.stream_end[kind]=b
            scale=(q-p)/(b-a)
            self.stream_totals[kind][0]+=(p+q)*(b-a)/7200
            # Tuple bisection begins at the last range that may overlap.
            if self.origin_bounds and not isinstance(self.origin_bounds[0], tuple):
                bounds=self.origin_bounds; low=0; high=len(bounds)//2
                while low<high:
                    mid=(low+high)//2
                    if bounds[2*mid]<=a:low=mid+1
                    else:high=mid
                i=max(0,low-1); count=len(bounds)//2
                def pair(index):return bounds[2*index],bounds[2*index+1]
            else:
                bounds=self.origin_bounds; i=max(0,bisect_right(bounds,(a,float('inf')))-1);count=len(bounds)
                def pair(index):return bounds[index]
            while i<count and pair(i)[0]<b:
                lo,hi=pair(i); left,right=max(a,lo),min(b,hi)
                if left<right:self.stream_totals[kind][1]+=(2*p+scale*(left+right-2*a))*(right-left)/7200
                i+=1
        except Exception:
            self.streaming_ok=False

    def window(self, a, b, p, q):
        self._stream('dac',a,b,p,q)
        super().window(a,b,p,q)
    def accepted_parts(self,a,b,sp,sq,gp,gq):
        self._stream('solar',a,b,sp,sq);self._stream('grid',a,b,gp,gq)
        super().accepted_parts(a,b,sp,sq,gp,gq)
    def export_slice(self,a,b,p):
        self._stream('export',a,b,p,p)
        super().export_slice(a,b,p)
    def cancel(self, reason='INPUT_LIMIT'):
        # INPUT_LIMIT affects detailed diagnostic slices, not the independent
        # bounded streaming aggregate. Other failures invalidate both.
        super().cancel(reason)
        if reason != 'INPUT_LIMIT':self.streaming_ok=False
    def reconciliation(self,total,share):
        from math import isclose
        if not self.streaming_ok or not self._complete or set(total.get('source_seconds',{})) != {'estimated'}: return None
        t=self.stream_totals
        solar=share.get('boiler_kwh',0)*1000 if share else 0.
        grid=share.get('grid_kwh',0)*1000 if share else 0.
        if not (isclose(t['dac'][0],total['kwh']*1000,rel_tol=1e-10,abs_tol=.004)
                and isclose(t['solar'][0]+t['export'][0],solar,rel_tol=1e-10,abs_tol=.004)
                and isclose(t['grid'][0],grid,rel_tol=1e-10,abs_tol=.004)):
            return None
        d=t['dac'][1];s=t['solar'][1]+t['export'][1];g=t['grid'][1]
        if s+g>d+.004:return None
        return {'dac_wh':d,'solar_already_wh':s,'grid_reclassified_wh':g}
