"""Read-only advice from explicitly covered net surplus. No actuator access."""
from datetime import datetime, time, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo
from .adaptive_temperature import SurplusOutlook, adaptive_temperature
from .auto_target import resolve_auto_target

ZONE = ZoneInfo('Europe/Zurich')
STEP = timedelta(minutes=15)

def advise(*, now, slots, forecast_updated_at, water_c, options, weather, predictive,
           minimum_c, volume_l, demand_kwh, comfort_buffer_c, confidence):
    """Compare existing AUTO fallback with an advisory estimated thermal ceiling.

    Each slot contains aware `start`, solar `pv_kwh` and estimated priority
    demand `priority_kwh`, all covering the same 15 minutes. A value of zero
    must be supplied explicitly. Both days require continuous coverage from
    the decision instant to tomorrow's local midnight. No tariffs are used.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('aware decision time required')
    witness = resolve_auto_target(options, weather, predictive, now)
    start = now.astimezone(timezone.utc)
    if start.second or start.microsecond or start.minute % 15:
        raise ValueError('decision must be at a quarter boundary')
    local_day = now.astimezone(ZONE).date()
    tomorrow = local_day + timedelta(days=1)
    midnight = datetime.combine(tomorrow, time.min, ZONE).astimezone(timezone.utc)
    end = datetime.combine(tomorrow + timedelta(days=1), time.min, ZONE).astimezone(timezone.utc)
    values = {}
    try:
        if not isinstance(forecast_updated_at, datetime) or forecast_updated_at.tzinfo is None:
            raise ValueError('horodatage de prévision absent')
        if not isinstance(slots, list) or len(slots) > 200:
            raise ValueError('série indisponible')
        for row in slots:
            stamp = row['start']
            if not isinstance(stamp, datetime) or stamp.tzinfo is None:
                raise ValueError('horodatage de quart invalide')
            stamp = stamp.astimezone(timezone.utc)
            if stamp in values:
                raise ValueError('quart dupliqué')
            pv, priority = row['pv_kwh'], row['priority_kwh']
            if any(isinstance(v, bool) or not isinstance(v, (int,float)) or not isfinite(v) or not 0 <= v <= 25 for v in (pv,priority)):
                raise ValueError('donnée de surplus invalide')
            values[stamp] = max(0.0, pv-priority)
        cursor = start; today = tomorrow_sum = 0.0
        while cursor < end:
            if cursor not in values:
                raise ValueError('couverture du surplus net incomplète')
            if cursor < midnight: today += values[cursor]
            else: tomorrow_sum += values[cursor]
            cursor += STEP
        outlook = SurplusOutlook(updated_at=forecast_updated_at,remaining_today_kwh=today,
                                 tomorrow_kwh=tomorrow_sum,covers_tomorrow=True)
        reason = None
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        outlook = None
        reason = str(exc)
    advice = adaptive_temperature(now=now, water_temperature_c=water_c,minimum_c=minimum_c,
        high_limit_c=options['boiler_max_temp_c'], forecast_enabled=True, outlook=outlook,
        volume_l=volume_l,comfort_buffer_c=comfort_buffer_c,
        estimated_demand_tomorrow_kwh=demand_kwh,solar_confidence=confidence)
    return {'auto_witness': witness, 'advice': advice, 'coverage': 'COMPLETE' if outlook and advice.state == 'ADAPTIVE' else 'UNAVAILABLE',
            'reason': reason, 'start': start, 'end': end,
            'quality': 'Surplus net estimé, puisages et stratification non mesurés. Conseil sans commande.'}
