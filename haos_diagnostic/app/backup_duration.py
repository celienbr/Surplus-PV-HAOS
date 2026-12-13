"""Inert monotonic duration object; not connected to a control path."""
from math import isfinite


class BackupDuration:
    def __init__(self, budget_kwh, *, monotonic_now, window_remaining_s):
        values = (budget_kwh,monotonic_now,window_remaining_s)
        if any(isinstance(value, bool) or not isinstance(value,(float,int)) or not isfinite(value)
               for value in values):
            raise ValueError('Durée et budget finis requis')
        if budget_kwh <= 0 or monotonic_now < 0 or window_remaining_s <= 0:
            raise ValueError('Durée et budget positifs requis')
        self.start = monotonic_now
        self.last = monotonic_now
        self.duration_s = min(budget_kwh * 3600 / 6, window_remaining_s)
        if not isfinite(self.duration_s) or self.duration_s <= 0:
            raise ValueError('Durée non représentable')
        self.deadline = self.start + self.duration_s
        if not isfinite(self.deadline) or self.deadline <= self.start:
            raise ValueError('Échéance non représentable')
        self.stopped = False

    def check(self, tick, *, stop=False):
        if (self.stopped or stop or isinstance(tick,bool) or not isinstance(tick,(int,float))
                or not isfinite(tick) or tick < self.last or tick >= self.deadline):
            self.stopped = True
            return False
        self.last = tick
        return True
