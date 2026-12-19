"""Monotone bounded interpolation for a confirmed static calibration."""
from bisect import bisect_right
from math import isfinite

class MonotoneCurve:
    def __init__(self, points):
        if len(points)<2: raise ValueError('two points required')
        self.points=tuple((float(i),float(p)) for i,p in points)
        if not all(isfinite(i) and isfinite(p) for i,p in self.points): raise ValueError('finite points required')
        self.x=[i for i,_ in self.points];self.y=[p for _,p in self.points]
        self.h=[b-a for a,b in zip(self.x,self.x[1:])]
        if any(h<=0 for h in self.h) or any(b<=a for a,b in zip(self.y,self.y[1:])): raise ValueError('strictly increasing required')
        delta=[(b-a)/h for a,b,h in zip(self.y,self.y[1:],self.h)]
        if len(self.x)==2: self.d=[delta[0],delta[0]];return
        def endpoint(h0,h1,d0,d1):
            m=((2*h0+h1)*d0-h0*d1)/(h0+h1)
            if m*d0<=0:return 0.
            if d0*d1<0 and abs(m)>3*abs(d0):return 3*d0
            return m
        self.d=[endpoint(self.h[0],self.h[1],delta[0],delta[1])]
        for k in range(1,len(self.x)-1):
            if delta[k-1]*delta[k]<=0:self.d.append(0.);continue
            w1=2*self.h[k]+self.h[k-1];w2=self.h[k]+2*self.h[k-1]
            self.d.append((w1+w2)/(w1/delta[k-1]+w2/delta[k]))
        self.d.append(endpoint(self.h[-1],self.h[-2],delta[-1],delta[-2]))
    def power(self,current):
        if not isfinite(current) or not self.x[0]<=current<=self.x[-1]:raise ValueError('outside calibration')
        if current==self.x[-1]:return self.y[-1]
        k=bisect_right(self.x,current)-1;h=self.h[k];t=(current-self.x[k])/h
        return ((2*t**3-3*t**2+1)*self.y[k]+(t**3-2*t**2+t)*h*self.d[k]
                +(-2*t**3+3*t**2)*self.y[k+1]+(t**3-t**2)*h*self.d[k+1])
    def current(self,power):
        if not isfinite(power) or not self.y[0]<=power<=self.y[-1]:raise ValueError('outside calibration')
        if power==self.y[0]:return self.x[0]
        if power==self.y[-1]:return self.x[-1]
        k=bisect_right(self.y,power)-1
        lo,hi=self.x[k],self.x[k+1]
        for _ in range(60):
            mid=(lo+hi)/2
            if self.power(mid)<power:lo=mid
            else:hi=mid
        return (lo+hi)/2
