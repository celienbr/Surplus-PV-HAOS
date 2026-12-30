"""Convert explicit SPV telemetry CSV text to conservative quarter-hour estimates."""
import csv
from datetime import datetime, timezone
import io
import math

MAX_BYTES = 5 * 1024 * 1024
MAX_SPAN = 366 * 86400
STEP = 900
REQUIRED = {'sample_at','available','grid_net_w','grid_age_s','grid_coverage','pv_ac_w','pv_at'}

def _stamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z','+00:00'))
        if dt.tzinfo is None: raise ValueError
        return dt.timestamp()
    except (ValueError, TypeError, OverflowError):
        raise ValueError('horodatage absent ou invalide') from None

def _num(value, lo, hi):
    try:
        n = float(value)
        return n if math.isfinite(n) and lo <= n <= hi else None
    except (TypeError, ValueError): return None

def convert(text):
    if len(text.encode('utf-8')) > MAX_BYTES: raise ValueError('fichier trop volumineux')
    reader = csv.DictReader(io.StringIO(text, newline=''))
    if not reader.fieldnames or not REQUIRED.issubset(reader.fieldnames) or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError('colonnes natives absentes ou dupliquées')
    samples=[]
    for row in reader:
        if not row.get('sample_at'): continue  # ligne de trace decision_v2 seule
        t=_stamp(row['sample_at'])
        if samples and t <= samples[-1][0]: raise ValueError('échantillons non croissants ou dupliqués')
        samples.append((t,row))
    if len(samples)<2 or samples[-1][0]-samples[0][0]>MAX_SPAN: raise ValueError('période invalide')
    first=int(samples[0][0]//STEP)*STEP; last=int((samples[-1][0]-1e-6)//STEP)*STEP
    buckets={t:{'pv_s':0.,'grid_s':0.,'pv':0.,'imp':0.,'exp':0.} for t in range(first,last+1,STEP)}
    for (t,r),(end,_) in zip(samples,samples[1:]):
        if end-t>30: continue
        available=r.get('available','').lower()=='true'
        grid=_num(r.get('grid_net_w'),-100000,100000); age=_num(r.get('grid_age_s'),0,60)
        grid_ok=available and r.get('grid_coverage')=='TWO_RECENT' and grid is not None and age is not None and age+(end-t)<=60
        pv=_num(r.get('pv_ac_w'),0,100000)
        try: pv_age=t-_stamp(r.get('pv_at'))
        except ValueError: pv_age=None
        pv_ok=available and pv is not None and pv_age is not None and 0<=pv_age and pv_age+(end-t)<=120
        pos=t
        while pos<end:
            bucket=int(pos//STEP)*STEP; stop=min(end,bucket+STEP); duration=stop-pos; b=buckets[bucket]
            if grid_ok:
                b['grid_s']+=duration; b['imp']+=max(0,grid)*duration/3600000; b['exp']+=max(0,-grid)*duration/3600000
            if pv_ok: b['pv_s']+=duration; b['pv']+=pv*duration/3600000
            pos=stop
    out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\n');writer.writerow(['start_utc','pv_kwh','import_kwh','export_kwh'])
    def value(b,key,covered): return format(b[key],'.9f') if abs(b[covered]-STEP)<1e-6 else ''
    for t,b in buckets.items():
        writer.writerow([datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),value(b,'pv','pv_s'),value(b,'imp','grid_s'),value(b,'exp','grid_s')])
    return out.getvalue()

if __name__=='__main__':
    import sys
    if len(sys.argv)!=2: raise SystemExit('Usage: python -m haos_diagnostic.app.simulation.telemetry_convert fichier.csv > quarts.csv')
    with open(sys.argv[1],encoding='utf-8-sig',newline='') as source:
        text=source.read(MAX_BYTES+1)
    sys.stdout.write(convert(text))
