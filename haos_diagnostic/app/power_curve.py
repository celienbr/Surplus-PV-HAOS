"""Bounded interpolation of independently measured power/current pairs.

This module does not operate a device or assert that zero current inhibits heat.
"""
from __future__ import annotations

from .gp8600 import number
from .pchip import MonotoneCurve

# A measured resistive load can slightly exceed its nominal 6 kW rating.
# This bound describes only calibration DATA, never the AUTO command ceiling.
MAX_MEASURED_POWER_W = 6500


class PowerCurve:
    def __init__(self, points, *, source, validated=False, smooth=False):
        if source != "measurement":
            raise ValueError("Unknown curve provenance")
        if type(validated) is not bool:
            raise ValueError("Only measured curves can be validated")
        if not isinstance(points, (list, tuple)) or len(points) < 2:
            raise ValueError("At least two calibration points are required")
        result = []
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError("Each point must contain power and current")
            power = number(point[0], 0, MAX_MEASURED_POWER_W)
            current = number(point[1], 4, 20)
            if result and (power <= result[-1][0] or current <= result[-1][1]):
                raise ValueError("Calibration power and current must increase strictly")
            result.append((power, current))
        if type(smooth) is not bool: raise ValueError("Invalid interpolation method")
        if smooth and not validated: raise ValueError("Confirmed calibration required")
        self._smooth = MonotoneCurve([(i, p) for p, i in result]) if smooth else None
        self.points = tuple(result)
        self.source = source
        self.validated = validated

    def current_for_power(self, power_w):
        power = number(power_w, self.points[0][0], self.points[-1][0])
        if self._smooth is not None:
            return self._smooth.current(power)
        for (p0, i0), (p1, i1) in zip(self.points, self.points[1:]):
            if power <= p1:
                return i0 + (i1-i0) * (power-p0) / (p1-p0)
        return self.points[-1][1]

    def power_for_current(self, current_ma):
        if not self.points[0][1] <= current_ma <= self.points[-1][1]:
            return None
        if self._smooth is not None:
            return self._smooth.power(current_ma)
        for (p0, i0), (p1, i1) in zip(self.points, self.points[1:]):
            if current_ma <= i1:
                return p0 + (p1-p0) * (current_ma-i0) / (i1-i0)
