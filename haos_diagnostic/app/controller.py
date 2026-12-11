"""Pure, hardware-free PV surplus regulation.

Conventions: grid_w > 0 is import; grid_w < 0 is export.
The grid meter ALREADY includes the boiler's consumption.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Parameters:
    max_power_w: float = 6000.0
    target_export_w: float = 100.0
    gain: float = 0.5
    max_step_w: float = 300.0
    temp_limit_c: float = 60.0  # EXAMPLE only: validate boiler limits before production
    temp_hysteresis_c: float = 3.0
    # Optional independent AUTO limits, expressed per *new* usable meter report.
    # Legacy controllers still use max_step_w for both directions.
    max_rise_step_w: float | None = None
    max_fall_step_w: float | None = None
    grid_deadband_w: float = 0.0
    # Optional fine regulation; None keeps legacy controllers byte-for-byte in
    # their historical proportional mode. Threshold is error at the grid meter.
    fine_threshold_w: float | None = None
    fine_gain: float = 0.5
    fine_step_w: float | None = None

    def __post_init__(self) -> None:
        numeric = (self.max_power_w, self.target_export_w, self.gain,
                   self.max_step_w, self.temp_limit_c, self.temp_hysteresis_c,
                   self.grid_deadband_w, self.fine_gain)
        numeric += tuple(x for x in (self.max_rise_step_w, self.max_fall_step_w)
                         if x is not None)
        numeric += tuple(x for x in (self.fine_threshold_w, self.fine_step_w)
                         if x is not None)
        if not all(isfinite(float(x)) for x in numeric):
            raise ValueError("Controller parameters must be finite")
        if not 0 < self.max_power_w <= 6000:
            raise ValueError("Invalid boiler power")
        if not 0 < self.gain <= 1:
            raise ValueError("Gain must be within (0, 1]")
        if not 0 < self.fine_gain <= 1:
            raise ValueError("Fine gain must be within (0, 1]")
        if (self.fine_threshold_w is None) != (self.fine_step_w is None):
            raise ValueError("Fine settings must be enabled together")
        if self.fine_threshold_w is not None and not (
                0 < self.fine_threshold_w <= 1000 and 0 < self.fine_step_w <= 6000):
            raise ValueError("Invalid fine adjustment limits")
        if self.max_step_w <= 0:
            raise ValueError("Maximum step must be positive")
        if any(x is not None and x <= 0 for x in
               (self.max_rise_step_w, self.max_fall_step_w)):
            raise ValueError("AUTO ramp steps must be positive")
        if not 0 <= self.grid_deadband_w <= 1000:
            raise ValueError("Invalid grid deadband")
        if not 0 <= self.target_export_w <= 2000:
            raise ValueError("Export margin outside prototype envelope")
        if not 30 <= self.temp_limit_c <= 80:
            raise ValueError("Temperature limit outside prototype envelope")
        if not 0 < self.temp_hysteresis_c <= 20:
            raise ValueError("Invalid temperature hysteresis")


@dataclass(frozen=True)
class Decision:
    command_w: float
    state: str
    explanation: str


class SurplusRegulator:
    def __init__(self, params: Parameters):
        self.params = params
        self.last_correction = None
        self.command_w = 0.0
        self.temperature_allows_heating = True
        self._last_temp_limit_c = None

    def invalid_data(self, reason: str) -> Decision:
        """Stop logical AUTO power; a real watchdog would cease toggling.

        Note: when hardware is eventually present, the *physical* relay reverts
        to the S2 manual selection, which may still heat from the grid.
        """
        self.command_w = 0.0
        return Decision(0.0, "FAULT", reason)

    def step(self, grid_w: float, water_temp_c: float, *, temp_limit_c: float | None = None,
             target_export_w: float | None = None) -> Decision:
        self.last_correction = None
        if not (isfinite(grid_w) and -30000 <= grid_w <= 30000):
            return self.invalid_data("Invalid grid power")
        if not (isfinite(water_temp_c) and -20 <= water_temp_c <= 110):
            return self.invalid_data("Invalid water temperature")

        p = self.params
        # An adaptive target is a *ceiling*, never a way to bypass the manual
        # temperature maximum. The value comes from the forecast adviser.
        limit = p.temp_limit_c if temp_limit_c is None else temp_limit_c
        if not isfinite(limit) or not 30 <= limit <= p.temp_limit_c:
            return self.invalid_data("Invalid adaptive temperature ceiling")
        # If the forecast raises the target after a previous thermal shutdown,
        # permit heating again when we are safely below the new limit.
        if (self._last_temp_limit_c is not None
                and limit > self._last_temp_limit_c
                and water_temp_c <= limit - p.temp_hysteresis_c):
            self.temperature_allows_heating = True
        self._last_temp_limit_c = limit
        if water_temp_c >= limit:
            self.temperature_allows_heating = False
        elif water_temp_c <= limit - p.temp_hysteresis_c:
            self.temperature_allows_heating = True

        if not self.temperature_allows_heating:
            # No ramp-down delay on thermal regulation cutoff.
            self.command_w = 0.0
            return Decision(0.0, "THERMAL_LIMIT", "Temperature target reached")

        # A closed-loop correction; do NOT interpret remaining export as an
        # absolute load demand. Nonlinear CELDUC mapping is a separate problem.
        desired_export = p.target_export_w if target_export_w is None else target_export_w
        if not isfinite(desired_export) or not 0 <= desired_export <= 6000:
            return self.invalid_data("Invalid priority export margin")
        target_grid_w = -desired_export
        error_w = target_grid_w - grid_w
        if abs(error_w) <= p.grid_deadband_w:
            correction_w = 0.0
        elif p.fine_threshold_w is None:
            correction_w = p.gain * error_w
        else:
            # Continuous two-slope correction: no jump at the transition from
            # fine to coarse regulation, even when the fine step is saturated.
            magnitude = abs(error_w)
            if magnitude <= p.fine_threshold_w:
                correction = min(p.fine_step_w, p.fine_gain * magnitude)
            else:
                correction = (min(p.fine_step_w, p.fine_gain * p.fine_threshold_w)
                              + p.gain * (magnitude - p.fine_threshold_w))
            correction_w = correction if error_w > 0 else -correction
        desired_w = max(0.0, min(p.max_power_w, self.command_w + correction_w))
        rise_limit = p.max_step_w if p.max_rise_step_w is None else p.max_rise_step_w
        fall_limit = p.max_step_w if p.max_fall_step_w is None else p.max_fall_step_w
        delta_w = max(-fall_limit, min(rise_limit, desired_w - self.command_w))
        # Record actual intermediate values for diagnostics only.
        self.last_correction = (error_w, correction_w, delta_w, desired_export,
                                abs(error_w) <= p.grid_deadband_w,
                                desired_w != self.command_w + correction_w,
                                delta_w != desired_w - self.command_w)
        self.command_w = max(0.0, min(p.max_power_w, self.command_w + delta_w))
        return Decision(self.command_w, "AUTO_READY", "Valid data; logical command only")
