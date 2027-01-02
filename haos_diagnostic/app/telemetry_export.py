"""Independent, outbound-only Surplus PV diagnostics. Python stdlib only."""
import csv
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
import io
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
from threading import Event, Thread
import time
from zoneinfo import ZoneInfo

from .telemetry_transport import MAX_CSV, Batch, PublishError, Publisher, _read_token

UTC = timezone.utc
COMFORT_ZONE = ZoneInfo("Europe/Zurich")
VERSION = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}(?:-(?:alpha|beta|rc)\.[0-9]{1,5})?")
STAMP = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})")
ALARM_IDS = tuple(f"A{i:03}" for i in range(1, 7))
STATES = {"OK", "DEFAUT", "NON_VERIFIABLE", "ALARME", "WAITING", "FAULT", "UNAVAILABLE",
          "AUTO_READY", "COMFORT_BACKUP", "THERMAL_LIMIT", "STOPPED", "MANUAL", "SENSOR_FAULT",
          "ARRET", "AUTO", "AUTO_REEL", "MANUEL_REEL", "NORMAL", "ACK", "NACK", "ERROR",
          "INACTIVE", "TWO_RECENT", "ONE_RECENT", "ONE_RECENT_OTHER_OLD_ZERO", "NONE",
          "DUE", "HOLDING", "COMPLETE", "NOT_DUE", "ON_TRACK", "DISABLED", "COMFORT_REACHED",
          "ALREADY_COMFORT", "BEFORE_DEADLINE", "MISSED", "DEADLINE_PASSED", "COMFORT_MET",
          "ENOUGH_TEMP", "SLEEPING", "READY", "UNKNOWN", "STALE", "INVALID", "UNCONFIGURED", "FIRST_SHOWER", "EVENING"}
CSV = ("sample_at", "available", "cycle_at", "version", "grid_net_w", "grid_age_s",
       "grid_coverage", "boiler_c", "comfort_min_c", "model_ceiling_c", "backup_allowed",
       "boiler_requested_w", "control_target_w", "mode", "control_state", "dac_ack",
       "heartbeat_state", *ALARM_IDS, "pv_ac_w", "pv_at", "house_estimate_w", "house_estimate_at")
MAX_RESPONSE = 384 * 1024
MAX_LOCAL_ROWS = 48 * 360
MAX_QUEUE = 48


def obj(x):
    return x if type(x) is dict else {}


def enum(x):
    return x if type(x) is str and x in STATES else None


def num(x, lo, hi):
    if type(x) in (int, float) and lo <= x <= hi and math.isfinite(x):
        return round(x, 3)
    return None


def exact_num(x, lo, hi):
    if type(x) in (int, float) and lo <= x <= hi and math.isfinite(x):
        return float(x)
    return None


def flag(x):
    return x if type(x) is bool else None


def parse_stamp(x):
    if type(x) is str and STAMP.fullmatch(x):
        try:
            return datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            pass
    return None


def stamp(t):
    return datetime.fromtimestamp(t, UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def age(t, at, maximum):
    return at is not None and -2 <= t - at.timestamp() <= maximum


def reg(payload, t):
    node = obj(payload)
    d = obj(node.get("control_decision"))
    c = obj(node.get("comfort"))
    alarms = obj(d.get("alarms"))
    cycle = parse_stamp(node.get("updated_at"))
    v = node.get("version")
    v = v if type(v) is str and VERSION.fullmatch(v) else None
    current = age(t, cycle, 45) and v is not None
    minimum_age = num(d.get("meter_age_s"), -2, 86400)
    grid_age = minimum_age + t - cycle.timestamp() if current and minimum_age is not None else None
    grid = (num(node.get("meter_w"), -100000, 100000)
            if current and grid_age is not None and -2 <= grid_age <= 60 and node.get("status") == "OK"
            else None)
    out = {
        "sample_at": stamp(t), "available": current, "cycle_at": stamp(cycle.timestamp()) if cycle else None,
        "version": v, "grid_net_w": grid, "grid_age_s": num(grid_age, -2, 86400),
        "grid_coverage": enum(d.get("coverage")) if current else None,
        "boiler_c": (num(node.get("water_temperature_c"), 0, 90)
                     if current and node.get("temperature_source") == "HOME_ASSISTANT" else None),
        "comfort_min_c": num(c.get("minimum_c"), 30, 85) if current else None,
        "model_ceiling_c": num(c.get("maximum_c"), 30, 85) if current else None,
        "backup_allowed": flag(c.get("grid_backup_enabled")) if current else None,
        "boiler_requested_w": num(node.get("requested_boiler_w"), 0, 10000) if current else None,
        "control_target_w": num(d.get("command_after_w"), 0, 10000) if current else None,
        "mode": enum(d.get("mode")) if current else None,
        "control_state": enum(node.get("control_state")) if current else None,
        "dac_ack": enum(d.get("dac_ack")) if current else None,
        "heartbeat_state": enum(d.get("heartbeat_state")) if current else None,
    }
    out.update({k: enum(alarms.get(k)) if current else None for k in ALARM_IDS})
    return out


# Issue #136: bounded projection of the exact /api/cumulative view model.
# Decimal strings remain strings, preserving the UI value without binary rounding.
CUMUL_NUMBER = re.compile(r"^\d{1,12}(?:\.\d{1,28})?(?:[eE][+-]?\d{1,2})?$")
CUMUL_STATUS = frozenset(("initializing", "available", "unavailable", "stale", "catching_up", "partial"))
CUMUL_CONSUMERS = frozenset(("boiler",))


def pv_gains_140(payload):
    """Allowlisted aggregates only, never raw price series or configuration."""
    body=obj(payload)
    if body.get('status') not in ('complete','partial','unavailable'):return None
    result={'status':body['status'],'provenance':'estimated'}
    allowed=('available','partial','source_incomplete','source_unavailable','topology_unconfirmed','unconfigured','waiting','unavailable')
    result['collector']=body.get('collector') if body.get('collector') in allowed else 'unavailable'
    gaps=body.get('gaps');result['gaps']=gaps if type(gaps) is int and 0<=gaps<=1000000 else None
    for key in ('import_missing_periods','import_unpriced_periods'):
        value=body.get(key);result[key]=value if type(value) is int and 0<=value<=1000000 else None
    reasons=('configuration_incomplete','period_not_started','history_unavailable','solar_absent','export_absent','tariff_absent','no_common_bounds','frozen_fallback','import_incomplete','bounds_partial','covered')
    diagnostics=body.get('index_diagnostics');result['index_diagnostics']=[]
    if isinstance(diagnostics,list):
        for item in diagnostics[-2:]:
            if not isinstance(item,dict) or item.get('reason') not in reasons or not isinstance(item.get('day'),str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',item['day']):continue
            entry={'day':item['day'],'reason':item['reason']}
            for key in ('solar_valid','export_valid','import_valid','invalid'):
                value=item.get(key);entry[key]=value if type(value) is int and 0<=value<=100000 else None
            result['index_diagnostics'].append(entry)
    for field in ('pv_kwh','self_kwh','export_kwh','unpriced_kwh','go_unknown_kwh','self_chf','sale_chf','go_chf','total_chf','import_kwh','house_kwh','self_ratio','autonomy_ratio','purchase_chf','comparison_chf','net_bill_chf'):
        raw=body.get(field)
        try:
            val=float(raw) if type(raw) is str and len(raw)<=48 else None
            if val is None or not math.isfinite(val) or abs(val)>1e12 or (field.endswith('_kwh') and val<0) or (field.endswith('_ratio') and not 0<=val<=1):val=None
        except (ValueError,OverflowError):val=None
        result[field]=val
    return result

def index_valuation(payload):
    """One applied fixed/quarterly rate and qualified deltas; never a price series."""
    data=obj(obj(payload).get('last_applied'));out={}
    for key in ('start_us','end_us'):
        value=data.get(key)
        try:out[key[:-3]+'_at']=stamp(value/1000000) if type(value) is int and 0<=value<=4102444800000000 else None
        except (ValueError,OverflowError,OSError):out[key[:-3]+'_at']=None
    if not out.get('start_at') or not out.get('end_at') or out['start_at']>=out['end_at']:return None
    for key in ('pv_kwh','export_kwh','import_kwh','buy_chf_kwh','sell_chf_kwh','go_chf_kwh'):
        value=data.get(key)
        try:
            n=float(value) if type(value) is str and len(value)<=48 else None
            out[key]=n if n is not None and math.isfinite(n) and (-10<=n<=10 if key.endswith('chf_kwh') else 0<=n<=2400) else None
        except (ValueError,OverflowError):out[key]=None
    out['method']=data.get('method') if data.get('method') in ('index journaliers','bilan figé estimé','quarts couverts') else None
    out['coverage_seconds']=num(data.get('coverage_seconds'),0,90000)
    out['import_coverage']=data.get('import_coverage') if data.get('import_coverage') in ('qualified','missing') else None
    out['export_coverage']=data.get('export_coverage') if data.get('export_coverage') in ('qualified','missing') else None
    out['sell_origin']=data.get('sell_origin') if data.get('sell_origin') in ('ofen','configured','other') else None
    out['go_eligible']=flag(data.get('go_eligible'))
    out['sell_basis']=data.get('sell_basis') if data.get('sell_basis') in ('configured','quarterly_provisional','quarterly_final') else None
    return out

def grid_index_probe(payload,valuation=None,valuation_checked_at=None):
    """Allowlist compact poll diagnostics; no raw readings or entity identifiers."""
    raw=obj(obj(payload).get('grid_index_probe'));poller=raw.get('poller')
    pollers=('not_started','configuration_disabled','client_missing','history_missing','running')
    checked=parse_stamp(valuation_checked_at)
    safe=None
    if isinstance(valuation,dict):
        begin=parse_stamp(valuation.get('start_at'));end=parse_stamp(valuation.get('end_at'))
        if begin and end and begin<end:
            safe={'start_at':stamp(begin.timestamp()),'end_at':stamp(end.timestamp())}
            for key in ('pv_kwh','export_kwh','import_kwh'):safe[key]=exact_num(valuation.get(key),0,2400)
            for key in ('buy_chf_kwh','sell_chf_kwh','go_chf_kwh'):safe[key]=exact_num(valuation.get(key),-10,10)
            safe['coverage_seconds']=num(valuation.get('coverage_seconds'),0,90000)
            safe['go_eligible']=flag(valuation.get('go_eligible'))
            for key,allowed in (('method',('index journaliers','bilan figé estimé','quarts couverts')),('import_coverage',('qualified','missing')),('export_coverage',('qualified','missing')),('sell_origin',('ofen','configured','other')),('sell_basis',('configured','quarterly_provisional','quarterly_final'))):
                safe[key]=valuation.get(key) if valuation.get(key) in allowed else None
    result={'poller':poller if poller in pollers else 'source_unavailable','indices':{},'valuation':safe,'valuation_checked_at':stamp(checked.timestamp()) if checked else None}
    valid_results=('not_attempted','not_found','http_error','read_error','invalid_response','entity_mismatch','state_unavailable','timestamp_missing','timestamp_invalid','timestamp_future','timestamp_stale','unit_missing','unit_conflict','unit_invalid','device_class_invalid','value_invalid','accepted','diagnostic_error','observation_error')
    for kind in ('grid_import','grid_export'):
        item=obj(obj(raw.get('indices')).get(kind));row={}
        for key in ('attempted_at','last_reported','last_updated'):
            at=parse_stamp(item.get(key));row[key]=stamp(at.timestamp()) if at else None
        row['api_result']=item.get('api_result') if item.get('api_result') in ('ok','not_found','http_error','read_error') else None
        row['result']=item.get('result') if item.get('result') in valid_results else 'not_attempted'
        row['unit']=item.get('unit') if item.get('unit') in ('Wh','kWh','absent','other') else None
        row['unit_basis']=item.get('unit_basis') if item.get('unit_basis') in ('HA','explicit','none') else None
        row['device_class']=item.get('device_class') if item.get('device_class') in ('energy','absent','other') else None
        row['timestamp_basis']=item.get('timestamp_basis') if item.get('timestamp_basis') in ('last_reported','last_updated','none') else None
        row['age_s']=num(item.get('age_s'),-86400,31536000);row['stationary_report']=flag(item.get('stationary_report'))
        row['persisted']=item.get('persisted') if item.get('persisted') in ('not_attempted','pending','stored_or_duplicate','write_error') else 'not_attempted'
        result['indices'][kind]=row
    return result


def cumulative_135(payload):
    """Explicitly allowlisted aggregate; never return raw API fields."""
    body = obj(payload)
    def value(x):
        return (x if type(x) is str and len(x) <= 48 and CUMUL_NUMBER.fullmatch(x)
                and math.isfinite(float(x)) and 0 <= float(x) <= 1e12 else None)
    def date(x):
        parsed = parse_stamp(x)
        return stamp(parsed.timestamp()) if parsed else None
    periods = obj(body.get("periods"))
    projected_periods = {}
    for period in ("today", "month", "all"):
        item = obj(periods.get(period))
        projected_periods[period] = {
            field: value(item.get(field))
            for field in ("kwh", "estimated_chf", "priced_chf", "unpriced_kwh")
        } if item else None
    rows = body.get("consumers")
    found = {}
    if type(rows) is list and len(rows) <= 8:
        for item in rows:
            if type(item) is not dict:
                continue
            identity = item.get("id")
            if type(identity) is str and identity in CUMUL_CONSUMERS and identity not in found:
                found[identity] = {"id": identity, "kwh": value(item.get("kwh"))}
    # cumul.js renders a zero boiler row when there are periods but no
    # boiler entry. Mark that UI placeholder explicitly; it is not a reading.
    placeholder = False
    if (type(body.get("periods")) is dict and 'boiler' not in found
            and (rows is None or type(rows) is list and len(rows) <= 8)):
        found['boiler'] = {'id': 'boiler', 'kwh': '0'}
        placeholder = True
    return {
        "schema": 1, "units": {"energy": "kWh", "money": "CHF", "tariff": "CHF/kWh"},
        "provenance": "estimated",
        "status": body.get("status") if type(body.get("status")) is str and body.get("status") in CUMUL_STATUS else None,
        "started_at": date(body.get("started_at")), "observed_at": date(body.get("observed_at")),
        "coverage_incomplete": flag(body.get("coverage_incomplete")),
        "tariff_chf_per_kwh": value(body.get("tariff_chf_per_kwh")),
        "periods": projected_periods,
        "consumers": ([found[k] for k in sorted(found)] if
                      (type(rows) is list and len(rows) <= 8 or rows is None and placeholder) else None),
        "consumers_complete": (len(found) - int(placeholder) == len(rows)
                               if type(rows) is list and len(rows) <= 8 else None),
        "boiler_zero_source": "UI_PLACEHOLDER" if placeholder else None,
    }


def pv_from_energy(payload, t):
    body = obj(payload)
    pv = obj(obj(body.get("pv_actual")).get("power"))
    sc = obj(body.get("self_consumption"))
    house = obj(sc.get("power"))

    def fresh(row):
        at = parse_stamp(row.get("at"))
        until = parse_stamp(row.get("valid_until"))
        ok = row.get("status") == "OK" and age(t, at, 120) and until and t <= until.timestamp()
        return stamp(at.timestamp()) if ok else None

    pv_at = fresh(pv)
    pv_w = num(pv.get("value"), 0, 100000) if pv_at and pv.get("unit") == "W" else None
    house_at = fresh(house)
    house_w = (num(house.get("house_w"), 0, 150000)
               if sc.get("topology_verified") is True and house_at and pv_w is not None
               and num(house.get("sync_delta_seconds"), 0, 15) is not None else None)
    return {"pv_ac_w": pv_w, "pv_at": pv_at if pv_w is not None else None,
            "house_estimate_w": house_w, "house_estimate_at": house_at if house_w is not None else None}


def pv_home_projection(body, day, cutoff, status):
    """Allowlist a same-response display model; never copy raw snapshot fields."""
    item = obj(body.get('pv_home_model'))
    sources = ('SITE', 'INDEX', 'SITE_FALLBACK', 'INDEX_FALLBACK', 'ATTRIBUTION', 'UNAVAILABLE')
    reasons = ('BOILER_EXCEEDS_SELF', 'COMPATIBLE_ESTIMATE', 'SEPARATE_BOILER',
               'INCOMPATIBLE_COVERAGE', 'DATA_UNAVAILABLE')
    if (item.get('schema') != 1 or status not in ('LIVE', 'FROZEN')
            or item.get('status') != status or item.get('source') not in sources
            or item.get('day') != day or cutoff is None
            or parse_stamp(item.get('cutoff')) != cutoff):
        return None
    start, through = parse_stamp(item.get('period_start')), parse_stamp(item.get('production_through'))
    if start is None or not start < cutoff or (through is not None and not start <= through <= cutoff):
        return None
    limits = {
        'production_kwh':5000, 'self_kwh':5000, 'export_kwh':5000,
        'boiler_kwh':5000, 'boiler_separate_kwh':5000, 'other_kwh':5000,
        'unattributed_kwh':5000, 'coverage_gap_kwh':5000, 'coverage_tolerance_kwh':5000,
        'coverage_seconds':90000, 'production_age_seconds':90000,
    }
    values = {}
    for field, limit in limits.items():
        raw = item.get(field)
        value = exact_num(raw, 0, limit)
        if raw is not None and value is None:
            return None
        values[field] = value
    return {'schema':1, 'status':status, 'day':day, 'cutoff':cutoff.isoformat(),
            'period_start':start.isoformat(), 'production_through':through.isoformat() if through else None,
            'source':item['source'], 'provenance':'estimated', 'unit':'kWh',
            'coverage_status':item.get('coverage_status') if item.get('coverage_status') in ('PARTIAL','PARTIAL_ESTIMATED','UNAVAILABLE') else None,
            'reason':item.get('reason') if item.get('reason') in reasons else None,
            'exact_window':flag(item.get('exact_window')), **values}


def comfort_energy(payload, t):
    if payload is None:
        return {"state": "COMFORT_READ_UNAVAILABLE"}
    x = obj(payload)
    day = x.get("local_day")
    if type(day) is not str or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", day):
        return {"state": "COMFORT_RESPONSE_INVALID"}
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return {"state": "COMFORT_RESPONSE_INVALID"}
    if x.get("energy_snapshot_error") is True:
        return {"state": "ARCHIVE_UNAVAILABLE", "local_day": day}
    frozen = obj(x.get("energy_snapshot"))
    at = parse_stamp(frozen.get("captured_at"))
    valid = (at and at.timestamp() <= t + 2 and at.astimezone(COMFORT_ZONE).date().isoformat() == day
             and frozen.get("day") == day and type(frozen.get("data")) is dict)
    if x.get("energy_snapshot") is not None and not valid:
        return {"state": "ARCHIVE_UNAVAILABLE", "local_day": day}
    d = obj(frozen.get("data")) if valid else x
    total = obj(d.get('boiler_total'))
    share = obj(d.get('boiler_attribution'))
    total_kwh = num(total.get('kwh'),0,5000)
    pv, grid = (num(share.get(key),0,5000) for key in ('boiler_kwh','grid_kwh'))
    unknown = None
    if total_kwh is not None:
        if d.get('boiler_attribution') is None:
            unknown = total_kwh
        elif share.get('subset_of_boiler_total') is True and pv is not None and grid is not None:
            unknown = num(max(0,total['kwh']-share['boiler_kwh']-share['grid_kwh']),0,5000)
    evidence = obj(d.get('boiler_interval_evidence'))
    examples = evidence.get('examples') if isinstance(evidence.get('examples'), list) else []
    intervals = []
    for item in examples[-4:]:
        item=obj(item); a=parse_stamp(item.get('start')); b=parse_stamp(item.get('end'))
        if a and b and a < b and (b-a).total_seconds() <= 180:
            intervals.append({'start':stamp(a.timestamp()),'end':stamp(b.timestamp()),
                'solar_wh':num(item.get('solar_wh'),0,5000),'grid_wh':num(item.get('grid_wh'),0,5000),
                'convention':flag(item.get('convention'))})
    interval_evidence = ({'seconds':num(evidence.get('seconds'),0,90000),
        'solar_wh':num(evidence.get('solar_wh'),0,5000000),
        'grid_wh':num(evidence.get('grid_wh'),0,5000000),
        'convention_wh':num(evidence.get('convention_wh'),0,5000000),
        'strict_wh':num(evidence.get('strict_wh'),0,5000000),
        'strict_seconds':num(evidence.get('strict_seconds'),0,90000),
        'convention_seconds':num(evidence.get('convention_seconds'),0,90000),
        'examples':intervals} if evidence else None)
    exact_unknown_wh = None
    if interval_evidence is not None and 'qualified_unattributed_wh' in evidence:
        interval_evidence['qualified_unattributed_wh'] = num(evidence.get('qualified_unattributed_wh'),0,5000000)
        interval_evidence['qualified_unattributed_seconds'] = num(evidence.get('qualified_unattributed_seconds'),0,90000)
        raw_total=exact_num(total.get('kwh'),0,5000)
        if raw_total is not None and d.get('boiler_attribution') is None:
            exact_unknown_wh=num(raw_total*1000,0,5000000)
        elif raw_total is not None and share.get('subset_of_boiler_total') is True:
            raw_solar=exact_num(share.get('boiler_kwh'),0,5000)
            raw_grid=exact_num(share.get('grid_kwh'),0,5000)
            if raw_solar is not None and raw_grid is not None and raw_solar+raw_grid <= raw_total+1e-9:
                exact_unknown_wh=num(max(0.,raw_total-raw_solar-raw_grid)*1000,0,5000000)
    live_cutoff = parse_stamp(x.get('calculation_cutoff')) if not valid else None
    if live_cutoff and (live_cutoff.timestamp() > t + 2 or
                        live_cutoff.astimezone(COMFORT_ZONE).date().isoformat() != day):
        return {"state": "COMFORT_RESPONSE_INVALID"}
    # Legacy snapshots do not establish the exact knowledge boundary.  Do not
    # manufacture one; the captured_at instant and source status are retained.
    identity = {"day": day, "status": "FROZEN" if valid else "LIVE",
                "cutoff": stamp((at if valid else live_cutoff).timestamp()) if (valid or live_cutoff) else None,
                "known_by": None}
    estimated_origin = None
    estimate = obj(d.get('estimated_boiler_attribution'))
    keys = ('boiler_kwh','grid_kwh','total_kwh','grid_fallback_kwh',
            'surplus_convention_kwh','grid_reclassified_kwh','unattributed_before_estimation_kwh')
    values = {key:exact_num(estimate.get(key),0,5000) for key in keys}
    unknown=exact_num(estimate.get('unknown_kwh'),0,5000)
    if unknown is not None and unknown>0:values['unknown_kwh']=unknown
    if (estimate.get('estimated_origin') is True and estimate.get('subset_of_boiler_total') is True
            and unknown is not None
            and (valid or live_cutoff is not None) and all(value is not None for value in values.values())
            and total_kwh is not None and abs(values['total_kwh']-total_kwh)<=.0011
            and abs(values['boiler_kwh']+values['grid_kwh']+unknown-values['total_kwh'])<=1e-6
            and values['grid_fallback_kwh']<=values['grid_kwh']+1e-6
            and values['surplus_convention_kwh']<=values['boiler_kwh']+1e-6
            and values['grid_reclassified_kwh']<=values['surplus_convention_kwh']+1e-6
            and values['grid_fallback_kwh']<=values['unattributed_before_estimation_kwh']+1e-6):
        estimated_origin = {'identity':identity, **{key:num(value,0,5000) for key,value in values.items()}}
    partition = None
    if not valid and live_cutoff is not None and x.get('live_partition') is not None:
        try:
            from .partition_diagnostic import validate_partition
            partition = validate_partition(x['live_partition'], x.get('boiler_total'), x.get('boiler_attribution'))
        except Exception:
            pass
    pv_home = pv_home_projection(d, day, at if valid else live_cutoff, 'FROZEN' if valid else 'LIVE')
    return {"state": "FROZEN" if valid else "LIVE", "local_day": day,
            "capture_identity": identity,
            'pv_home': pv_home, 'pv_home_status': 'AVAILABLE' if pv_home is not None else 'MODEL_UNAVAILABLE',
            **({'estimated_origin': estimated_origin} if estimated_origin is not None else {}),
            **({'live_partition': {'identity': identity, **partition}} if partition is not None else {}),
            "captured_at": stamp(at.timestamp()) if valid else None,
            **{k: num(d.get(k), 0, 5000) for k in
               ("provided_kwh", "pv_kwh", "grid_kwh", "production_kwh", "remaining_kwh", "reference_kwh")},
            "covered_seconds": num(d.get("balance_covered_seconds"), 0, 90000),
            "boiler_total_kwh": num(obj(d.get("boiler_total")).get("kwh"), 0, 5000),
            "boiler_unknown_kwh": unknown,
            "boiler_seconds": num(obj(d.get("boiler_total")).get("seconds"), 0, 90000),
            **{"qualified_"+key: num(obj(d.get("boiler_attribution")).get(key), 0, 90000)
               for key in ("seconds","grid_kwh","grid_convention_kwh","boiler_kwh","unknown_kwh","other_kwh","export_kwh")},
            **{key: stamp(parsed.timestamp()) if (parsed:=parse_stamp(value)) else None
               for key,value in (("period_start", d.get("period_start")),("production_through",d.get("production_through")),
                                 ("boiler_through",obj(d.get("boiler_total")).get("through")),
                                 ("qualified_through",obj(d.get("boiler_attribution")).get("through")))},
            **({'interval_evidence':interval_evidence} if interval_evidence is not None else {}),
            **({'boiler_unknown_exact_wh':exact_unknown_wh} if 'qualified_unattributed_wh' in evidence else {})}


# Outbound projection: accept only bounded scalars, finite codes and ISO dates.
TRACE_NUMBERS = ("net_w before_w final_w min_c ceiling_c target_c temperature_c last_valid_c "
                 "need_kwh grace_min ack_age_s requested_ma sent_ma ack_ma writes deadband_w threshold_w "
                 "fine_gain fine_step_w max_w rise_w fall_w reserve_w pi_kw po_kw pi_age_s po_age_s "
                 "net_error_w correction_w limited_delta_w effective_reserve_w revision grid_seq "
                 "validation_to_decision_ms receipt_to_validation_ms write_ms pv_w pv_today_kwh meter_boiler_w "
                 "grid_import_kwh grid_export_kwh configured_gain forecast_reserve_w effective_target_c requested_percent "
                 "pv_total_kwh house_estimate_w pv_sync_delta_s").split()
TRACE_DATES = "at deadline last_valid_at probe_at pi_reported_at po_reported_at balance_at write_started_at write_ended_at received_at validated_at decision_at weather_at predictive_at pv_at pv_today_at pv_total_at house_estimate_at meter_boiler_at grid_import_at grid_export_at".split()
TRACE_ENUMS = ("state mode requested_mode coverage cycle backup_owner probe heartbeat ack write pi_health po_health "
               "branch balance_reason weather_state predictive_state pv_state grid_inhibit rescue_stage").split()
TRACE_CODES = STATES | set(("OFF ADAPTIVE ANOMALY CONFLICT LATE ACTIVE IDLE WAITING_SENSOR EXPIRED FRESH OUT_OF_RANGE FUTURE UNAVAILABLE "
    "MANUEL WRITE NO_WRITE UNVERIFIED GRID_UNAVAILABLE GRID_WAIT_NEW_REPORT GRID_AMBIGUOUS INCOMPLETE_IMPORT INHIBITED HOLD IMPORT_CAP RAMP POWER_LIMIT DEADBAND FINE PROPORTIONAL "
    "PV_CONVENTION_INTERVAL_ACCEPTED PV_CONVENTION_RECEIPT_MISSING INTERVAL_ACCEPTED WAITING_NEXT_SAMPLE GRID_EVENT_NO_PV_PAIR PV_INVALID_OR_STALE PV_STALE "
    "GRID_STALE_OR_FUTURE CLOCK_SKEW DAC_ACK_ABSENT_OR_STALE DAC_ACK_COMMAND_MISMATCH "
    "DAC_FAULT_LATCHED DAC_RECOVERY_PENDING HEARTBEAT_NOT_CONFIRMED DAC_NO_CONFIRMED_COMMAND "
    "TOPOLOGY_UNVERIFIED GRID_NOT_TWO_RECENT BOILER_METER_INVALID INVALID_OBSERVATION "
    "BALANCE_INCONSISTENT COMMAND_CHANGED_AFTER_REPORT COMMAND_OR_SOURCE_CHANGED "
    "TIMESTAMP_NOT_ADVANCING INTERVAL_INVALID_OR_TOO_LONG GRID_DIRECTION_OR_EPOCH_CHANGED "
    "NOT_OBSERVED SENSOR_RECOVERED GATE_NOT_MET CHECKING REFERENCE_OPTIONS_CHANGED RESCUE_ACTIVE "
    "RESCUE_EXPIRED_OR_INVALID REFERENCE_UNAVAILABLE REFERENCE_TIME_INVALID REFERENCE_TOO_OLD WINDOW_CLOSED OCCURRENCE_MISMATCH "
    "OUTPUT_REVISION_INVALID HEARTBEAT_NOT_CONFIRMED WINDOW_GUARD OCCURRENCE_USED RESERVATION_REFUSED "
    "RESERVATION_NOT_CONFIRMED POST_RESERVATION_GUARD OUTPUT_ADMISSION RESCUE_ADMITTED OUTPUT_GUARD "
    "COMMAND_LEDGER_UNAVAILABLE BUDGET_EXHAUSTED OUTPUT_ADMISSION_ERROR REFERENCE_OR_STORAGE_ERROR "
    "OUTPUT_PREREQUISITE ZERO_COMMAND_PENDING ZERO_ACK_UNKNOWN ZERO_ACK_PENDING STORE_UNAVAILABLE "
    "SESSION_REFERENCE_UNVERIFIED BACKUP_DISABLED THERMAL_NOT_ELIGIBLE CONTROL_INHIBITED").split())
RESCUE_STAGES = frozenset(('NOT_OBSERVED SENSOR_RECOVERED GATE_NOT_MET CHECKING REFERENCE_OPTIONS_CHANGED '
    'RESCUE_ACTIVE RESCUE_EXPIRED_OR_INVALID REFERENCE_UNAVAILABLE REFERENCE_TIME_INVALID REFERENCE_TOO_OLD '
    'WINDOW_CLOSED OCCURRENCE_MISMATCH OUTPUT_REVISION_INVALID HEARTBEAT_NOT_CONFIRMED WINDOW_GUARD '
    'OCCURRENCE_USED RESERVATION_REFUSED RESERVATION_NOT_CONFIRMED POST_RESERVATION_GUARD OUTPUT_ADMISSION '
    'RESCUE_ADMITTED OUTPUT_GUARD COMMAND_LEDGER_UNAVAILABLE BUDGET_EXHAUSTED OUTPUT_ADMISSION_ERROR '
    'REFERENCE_OR_STORAGE_ERROR OUTPUT_PREREQUISITE ZERO_COMMAND_PENDING ZERO_ACK_UNKNOWN ZERO_ACK_PENDING '
    'STORE_UNAVAILABLE SESSION_REFERENCE_UNVERIFIED BACKUP_DISABLED THERMAL_NOT_ELIGIBLE CONTROL_INHIBITED').split())


def trace_rows(payload):
    events = obj(payload).get('decision_trace_v2')
    if not isinstance(events, list):
        return
    for raw in events[-48:]:
        data = obj(raw)
        session, seq = data.get('session'), data.get('seq')
        if any(type(i) is not int or not 0 <= i < 2**53 for i in (session, seq)):
            continue
        result = dict(session=session, seq=seq, new_report=flag(data.get('new_report')))
        for key in TRACE_NUMBERS:
            result[key] = num(data.get(key), -100000, 2**53-1)
        for key in TRACE_ENUMS + list(ALARM_IDS):
            value = data.get(key)
            allowed = RESCUE_STAGES if key == 'rescue_stage' else TRACE_CODES
            result[key] = value if type(value) is str and value in allowed else None
        for key in TRACE_DATES:
            date = parse_stamp(data.get(key))
            result[key] = date.isoformat() if date else None
        if result['at']:
            yield result


class Source:
    """No credentials, proxy, redirects, dynamic paths, listeners or writes."""

    def read(self, kind, *, day=None):
        if kind == "archive":
            if type(day) is not str or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", day):
                return None
            path = "/api/comfort-energy/archive?day=" + day
        else:
            path = {"status": "/api/telemetry", "comfort": "/api/comfort-energy",
                    "energy": "/api/energy?period=day", "cumulative": "/api/cumulative", "pv_gains": "/api/pv-gains"}[kind]
        conn = http.client.HTTPConnection("127.0.0.1", 8099, timeout=10.0 if kind == "comfort" else 1.5)
        try:
            conn.request("GET", path, headers={"Accept": "application/json", "Connection": "close"})
            reply = conn.getresponse()
            if reply.status != 200 or not (reply.getheader("Content-Type") or "").startswith("application/json"):
                return None
            data = reply.read(MAX_RESPONSE + 1)
            return json.loads(data) if len(data) <= MAX_RESPONSE else None
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            return None
        finally:
            conn.close()


def read_comfort_summary(src, t):
    # The archive route does not recompute the day. A timeout in live
    # aggregation must not prevent exporting an already committed snapshot.
    day = datetime.fromtimestamp(t, COMFORT_ZONE).date().isoformat()
    archive = src.read("archive", day=day)
    # A failed or malformed read is not evidence that no snapshot exists.
    if (type(archive) is not dict or archive.get("day") != day
            or "snapshot" not in archive):
        return {"state": "ARCHIVE_UNAVAILABLE", "local_day": day}
    if archive["snapshot"] is not None:
        projected = comfort_energy({"local_day": day, "energy_snapshot": archive["snapshot"]}, t)
        return projected if projected["state"] == "FROZEN" else {
            "state": "ARCHIVE_UNAVAILABLE", "local_day": day}
    payload = src.read("comfort")
    if type(payload) is dict and payload.get("local_day") != day:
        return {"state": "ARCHIVE_UNAVAILABLE", "local_day": day}
    return comfort_energy(payload, time.time() if payload is not None else t)



def latest_blob(sample, energy, t, lost, exceptional, diagnostics=None):
    body = {"schema": 2, "created_at": stamp(t), "sample": sample,
            "energy_estimates": energy, "expired_local_batches": lost,
            "exceptional": exceptional, **({'diagnostics': diagnostics} if diagnostics is not None else {})}
    encoded = json.dumps(body, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()
    # The added optional projection must never make an otherwise valid batch
    # exceed the transport's existing 16 KiB limit.
    if len(encoded) > 16 * 1024 and isinstance(diagnostics, dict) and 'bkw_collection' in diagnostics:
        body['diagnostics'] = {k: v for k, v in diagnostics.items() if k != 'bkw_collection'}
        diagnostics = body['diagnostics']
        encoded = json.dumps(body, allow_nan=False, separators=(',', ':'), sort_keys=True).encode()
    if len(encoded) > 16 * 1024 and isinstance(diagnostics, dict) and 'pv_gains_140' in diagnostics:
        body['diagnostics'] = {k: v for k, v in diagnostics.items() if k != 'pv_gains_140'}
        diagnostics = body['diagnostics']
        encoded = json.dumps(body, allow_nan=False, separators=(',', ':'), sort_keys=True).encode()
    if len(encoded) > 16 * 1024 and isinstance(diagnostics, dict) and 'cumulative_135' in diagnostics:
        body['diagnostics'] = {k: v for k, v in diagnostics.items() if k != 'cumulative_135'}
        encoded = json.dumps(body, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()
    if len(encoded) > 16 * 1024 and isinstance(energy, dict) and 'pv_home' in energy:
        body['energy_estimates'] = {k: v for k, v in energy.items() if k not in ('pv_home', 'pv_home_status')}
        encoded = json.dumps(body, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()
    if len(encoded)>16*1024 and isinstance(diagnostics,dict) and 'grid_index_probe' in diagnostics:
        # Preserve the compact index evidence under transport pressure. Older
        # optional aggregates remain in the local queue/archives, not this summary.
        body['diagnostics']={'grid_index_probe':diagnostics['grid_index_probe'],'summary_truncated':True}
        body['energy_estimates']=None
        encoded=json.dumps(body,allow_nan=False,separators=(',',':'),sort_keys=True).encode()
        if len(encoded)>16*1024:
            body['sample']={k:sample.get(k) for k in ('sample_at','available','version') if isinstance(sample,dict) and k in sample}
            body['exceptional']=False
            encoded=json.dumps(body,allow_nan=False,separators=(',',':'),sort_keys=True).encode()
    return encoded


class DiagnosticEvidence:
    """Small in-memory opt-in summary; never infer missing origins or quota."""
    FORECAST = {'OK','NOT_READ','READ_ERROR','STALE','UNAVAILABLE','INVALID','INVALID_UNIT',
                'TIMESTAMP_MISSING','TIMESTAMP_INVALID','FUTURE'}
    HOURLY = {'OK','PARTIAL','UNAVAILABLE','NOT_CONFIGURED','WAITING'}
    REASONS = {
        'Calcul sur mesures synchronisées ; topologie confirmée':'ACCEPTED',
        'Autoconsommation : non disponible — topologie non confirmée':'TOPOLOGY_UNVERIFIED',
        'Autoconsommation : non disponible — production AC non valide':'PV_UNAVAILABLE',
        'Autoconsommation : non disponible — deux canaux réseau récents requis':'GRID_UNAVAILABLE',
        'Autoconsommation : non disponible — mesures non synchronisées (15 s)':'CLOCK_SKEW',
        'Autoconsommation : non disponible — export supérieur à la production AC':'EXPORT_EXCEEDS_PV',
    }
    def __init__(self):
        self.forecast_events=[]; self.last_forecast=None; self.last_good=None
        self.counts={}; self.examples=[]; self.last_self=None; self.last_accepted=None

    def observe(self, payload, t):
        data=obj(payload); forecast=obj(data.get('forecast_diagnostic')); p=obj(forecast.get('profile'))
        health=obj(forecast.get('health')); alarms=health.get('alarms')
        alarm=next((obj(a).get('state') for a in alarms if obj(a).get('id')=='A006'),None) if isinstance(alarms,list) else None
        alarm=alarm if alarm in ('OK','DEFAUT','NON_VERIFIABLE','DESACTIVE') else None
        daily=obj(p.get('daily_pv_diagnostic')); generated=parse_stamp(p.get('generated_at'))
        def day(name):
            entry=obj(daily.get(name)); status=entry.get('status'); n=num(entry.get('age_s'),-300,604800)
            elapsed=t-generated.timestamp() if generated else None
            return {'status':status if status in self.FORECAST else None,
                    'age_s':num(n+elapsed,-300,604800) if n is not None and elapsed is not None and 0<=elapsed<=604800 else None}
        hourly=p.get('solar_status'); hourly=hourly if hourly in self.HOURLY else None
        f={'at':stamp(t),'alarm':alarm,'today':day('today'),'tomorrow':day('tomorrow'),
           'hourly':hourly,'covered_hours':num(p.get('solar_hourly_complete_hours'),0,48)}
        if (alarm=='OK' and hourly=='OK' and f['today']['status']=='OK' and
                f['tomorrow']['status']=='OK' and generated is not None and generated.timestamp()<=t):
            self.last_good=stamp(generated.timestamp())
        signature=(alarm,f['today']['status'],f['tomorrow']['status'],hourly)
        if signature!=self.last_forecast:
            self.forecast_events=(self.forecast_events+[f])[-8:];self.last_forecast=signature
        self.forecast=f
        source=obj(data.get('self_diagnostic')); reason=self.REASONS.get(source.get('reason'),'UNKNOWN')
        if not source: return
        captured=parse_stamp(source.get('observed_at'))
        captured_t=captured.timestamp() if captured is not None and captured.timestamp()<=t+2 else None
        def channel(name):
            raw=obj(obj(source.get('grid_capture')).get(name)); at=parse_stamp(raw.get('reported_at'))
            status=raw.get('health')
            return {'status':status if status in ('FRESH','STALE','UNAVAILABLE','UNKNOWN','ERROR') else None,
                    'at':stamp(at.timestamp()) if at else None,
                    'age_s':num(captured_t-at.timestamp(),-2,604800) if at and captured_t is not None else None}
        def ts(name):
            x=parse_stamp(source.get(name));return stamp(x.timestamp()) if x else None
        event={'at':stamp(t),'capture_at':stamp(captured_t) if captured_t is not None else None,
               'reason':reason,'pv_at':ts('pv_at'),'grid_at':ts('grid_at'),
               'delta_s':num(source.get('sync_delta_seconds'),0,86400),'pi':channel('pi'),'po':channel('po')}
        pv=obj(source.get('pv_capture')); pv_at=parse_stamp(pv.get('at')); status=pv.get('status')
        event['pv']={'status':status if status in ('OK','STALE','UNAVAILABLE','ERROR','INVALID','UNCONFIGURED','ANOMALY','CONFLICT','LATE') else None,
                     'at':stamp(pv_at.timestamp()) if pv_at else None,
                     'age_s':num(captured_t-pv_at.timestamp(),-2,604800) if pv_at and captured_t is not None else None}
        signature=(event['reason'],event['pv_at'],event['grid_at'],event['pi']['at'],event['po']['at'])
        if signature!=self.last_self:
            self.counts[reason]=min(1000000,self.counts.get(reason,0)+1)
            self.examples=(self.examples+[event])[-8:];self.last_self=signature
            if reason=='ACCEPTED': self.last_accepted=event

    def snapshot(self):
        return {'forecast':{'current':getattr(self,'forecast',None),'last_good_at':self.last_good,
                            'transitions':self.forecast_events},
                'self_consumption':{'counts':dict(self.counts),'examples':list(self.examples),
                                    'last_accepted':self.last_accepted}}


def comfort_diagnostic(energy):
    """Project known totals only; no Wh can be invented for unknown intervals."""
    if energy is None:
        return {'state':'NOT_READ'}
    value=obj(energy); state=value.get('state')
    if state in ('COMFORT_READ_UNAVAILABLE','COMFORT_RESPONSE_INVALID','ARCHIVE_UNAVAILABLE'):
        return {'state':'READ_ERROR','reason':state}
    if state not in ('LIVE','FROZEN'):
        return {'state':'UNKNOWN'}
    total=num(value.get('boiler_total_kwh'),0,5000)
    day=value.get('local_day')
    day=day if type(day) is str and re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',day) else None
    captured=parse_stamp(value.get('captured_at'))
    if total is None:
        return {'state':'ABSENT','local_day':day}
    def wh(key):
        n=num(value.get(key),0,5000)
        return num(n*1000,0,5000000) if n is not None else None
    qualified = value.get('boiler_unknown_kwh') is not None
    raw=obj(value.get('interval_evidence'))
    bounded=[]
    for entry in (raw.get('examples') if isinstance(raw.get('examples'),list) else [])[-4:]:
        entry=obj(entry); start=parse_stamp(entry.get('start')); end=parse_stamp(entry.get('end'))
        if start and end and 0 < (end-start).total_seconds() <= 180:
            bounded.append({'start':stamp(start.timestamp()),'end':stamp(end.timestamp()),
                'solar_wh':num(entry.get('solar_wh'),0,5000),'grid_wh':num(entry.get('grid_wh'),0,5000),
                'convention':flag(entry.get('convention'))})
    intervals = ({**{key:num(raw.get(key),0,90000 if key.endswith('seconds') else 5000000)
                        for key in ('seconds','solar_wh','grid_wh','convention_wh',
                                    'strict_wh','strict_seconds','convention_seconds',
                                    'qualified_unattributed_wh','qualified_unattributed_seconds')},
                  'examples':bounded} if raw else None)
    reason_aggregates = None
    if intervals and all(intervals.get(k) is not None for k in
                         ('seconds','solar_wh','grid_wh','strict_wh','strict_seconds',
                          'convention_wh','convention_seconds')) and (
            abs(intervals['seconds']-intervals['strict_seconds']-intervals['convention_seconds']) <= .005
            and abs(intervals['solar_wh']+intervals['grid_wh']-intervals['strict_wh']-intervals['convention_wh']) <= .005
            and intervals['convention_wh'] <= intervals['grid_wh']+.005):
        reason_aggregates = {
            'scope':'QUALIFIED_ONLY',
            'qualified_strict':{'wh':intervals['strict_wh'],'seconds':intervals['strict_seconds']},
            'qualified_pv_missing_convention':{'wh':intervals['convention_wh'],
                                               'seconds':intervals['convention_seconds']}}
    unattributed_reasons = None
    if intervals:
        known = intervals.get('qualified_unattributed_wh')
        duration = intervals.get('qualified_unattributed_seconds')
        exact_total = num(value.get('boiler_unknown_exact_wh'),0,5000000)
        total_seconds = intervals.get('seconds')
        if (known is not None and duration is not None and exact_total is not None
                and total_seconds is not None and duration <= total_seconds+.005
                and known <= exact_total+.005):
            # Independent 0.001 Wh/second rounding must not make a subset
            # exceed its total, even by a fraction of the displayed unit.
            known=min(known,exact_total)
            duration=min(duration,total_seconds)
            unattributed_reasons = {
                'scope':'COUNTED_UNATTRIBUTED_ONLY',
                'counted_unattributed_wh':exact_total,
                'qualified_inputs_remainder_wh':known,
                'qualified_remainder_interval_seconds':duration,
                'duration_semantics':'INTERVALS_WITH_REMAINDER_NOT_ADDITIVE',
                'reason_not_determined_wh':num(max(0.,exact_total-known),0,5000000)}
    estimated = obj(value.get('estimated_origin'))
    fields = ('boiler_kwh','grid_kwh','total_kwh','grid_fallback_kwh',
              'surplus_convention_kwh','grid_reclassified_kwh','unattributed_before_estimation_kwh')
    if 'unknown_kwh' in estimated:fields=(*fields,'unknown_kwh')
    ident = obj(estimated.get('identity'))
    numbers = {key:num(estimated.get(key),0,5000) for key in fields}
    if not (set(estimated)==set(fields)|{'identity'} and set(ident)=={'day','status','cutoff','known_by'}
            and ident==value.get('capture_identity') and ident.get('day')==day and ident.get('status')==state
            and ident.get('known_by') is None and parse_stamp(ident.get('cutoff')) is not None
            and parse_stamp(ident.get('cutoff')).astimezone(COMFORT_ZONE).date().isoformat()==day
            and (state!='FROZEN' or (captured is not None and ident['cutoff']==stamp(captured.timestamp())))
            and all(v is not None for v in numbers.values()) and total is not None
            and abs(numbers['total_kwh']-total)<=.0011
            and abs(numbers['boiler_kwh']+numbers['grid_kwh']+numbers.get('unknown_kwh',0)-numbers['total_kwh'])<=.0011
            and numbers['grid_fallback_kwh']<=numbers['grid_kwh']+.0011
            and numbers['surplus_convention_kwh']<=numbers['boiler_kwh']+.0011
            and numbers['grid_reclassified_kwh']<=numbers['surplus_convention_kwh']+.0011
            and numbers['grid_fallback_kwh']<=numbers['unattributed_before_estimation_kwh']+.0011):
        estimated = None
    else:
        estimated = {'identity':dict(ident),**numbers}
    return {'state':state,'local_day':day,'captured_at':stamp(captured.timestamp()) if captured else None,
            **({'estimated_origin': estimated} if estimated else {}),
            'total_wh':wh('boiler_total_kwh'),'solar_wh':wh('qualified_boiler_kwh') if qualified else None,
            'grid_wh':wh('qualified_grid_kwh') if qualified else None,'unattributed_wh':wh('boiler_unknown_kwh'),
            'grid_convention_wh':wh('qualified_grid_convention_kwh') if qualified else None,
            'uncovered_wh':None,'reason_aggregates':reason_aggregates,
            'qualified_intervals':intervals,'unattributed_reasons':unattributed_reasons}


class Local:
    def __init__(self, path):
        self.path = path
        # Limit each write lock to the companion database only.
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS trace_v2(session INTEGER, seq INTEGER, t INTEGER, v TEXT,
                    PRIMARY KEY(session,seq));
                CREATE INDEX IF NOT EXISTS trace_time ON trace_v2(t);
                CREATE TABLE IF NOT EXISTS sample(t INTEGER PRIMARY KEY, v TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS outbox(t INTEGER PRIMARY KEY, j BLOB NOT NULL, c BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS state(k TEXT PRIMARY KEY, v INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS frozen_summaries_v1(day TEXT PRIMARY KEY, v TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=1.0)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def read_state(db, key, default):
        value = db.execute("SELECT v FROM state WHERE k=?", (key,)).fetchone()
        return value[0] if value else default

    @staticmethod
    def write_state(db, key, value):
        db.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (key, value))

    def record(self, t, row, exceptional, energy=None, preview=None, traces=(), diagnostics=None):
        with self.connect() as db:
            if diagnostics is not None:
                frozen=comfort_diagnostic(energy)
                if frozen.get('state')=='FROZEN' and frozen.get('local_day'):
                    db.execute('INSERT OR IGNORE INTO frozen_summaries_v1 VALUES (?,?)',
                               (frozen['local_day'],json.dumps(frozen,allow_nan=False,separators=(',',':'))))
                    db.execute('DELETE FROM frozen_summaries_v1 WHERE day NOT IN '
                               '(SELECT day FROM frozen_summaries_v1 ORDER BY day DESC LIMIT 8)')
                diagnostics=dict(diagnostics, frozen_summaries=[json.loads(row[0]) for row in db.execute(
                    'SELECT v FROM frozen_summaries_v1 ORDER BY day DESC LIMIT 2')])
            session = self.read_state(db, 'trace_session', -1)
            sequence = self.read_state(db, 'trace_seq', 0)
            missed = self.read_state(db, 'trace_missed', 0)
            for event in traces:
                if event['session'] != session:
                    session, sequence = event['session'], 0
                if event['seq'] <= sequence:
                    continue
                missed += event['seq'] - sequence - 1
                sequence = event['seq']
                event_time = int(datetime.fromisoformat(event['at']).timestamp())
                if t-3600 <= event_time <= t+12:
                    db.execute("INSERT OR IGNORE INTO trace_v2 VALUES (?,?,?,?)",
                               (event['session'],event['seq'],event_time,json.dumps(event,separators=(',',':'))))
            for key,value in (('trace_session',session),('trace_seq',sequence),('trace_missed',missed)):
                self.write_state(db,key,value)
            db.execute("DELETE FROM trace_v2 WHERE t < ?", (t-3600,))
            db.execute("DELETE FROM trace_v2 WHERE rowid IN (SELECT rowid FROM trace_v2 "
                       "ORDER BY t DESC,seq DESC LIMIT -1 OFFSET 3600)")
            db.execute("INSERT OR IGNORE INTO sample VALUES (?,?)", (t, json.dumps(row, allow_nan=False)))
            db.execute("DELETE FROM sample WHERE t < ?", (t - 172800,))
            db.execute("DELETE FROM sample WHERE t < (SELECT min(t) FROM (SELECT t FROM sample ORDER BY t DESC LIMIT ?))",
                       (MAX_LOCAL_ROWS,))
            utc_slot = t // 3600
            previous_slot = self.read_state(db, "slot", utc_slot)
            last_alarm = self.read_state(db, "last_alarm", 0)
            due = utc_slot > previous_slot
            utc_day = t // 86400
            alarm_day = self.read_state(db, "alarm_day", utc_day)
            alarm_count = self.read_state(db, "alarm_count", 0) if utc_day <= alarm_day else 0
            alarm_due = exceptional and t - last_alarm >= 3600 and alarm_count < 4
            self.write_state(db, "slot", max(utc_slot, previous_slot))
            if exceptional:
                self.write_state(db, 'trace_anomaly_at', t)
            if not (due or alarm_due or preview is not None):
                return
            if alarm_due:
                self.write_state(db, "last_alarm", t)
                self.write_state(db, "alarm_day", max(utc_day, alarm_day))
                self.write_state(db, "alarm_count", alarm_count + 1)
            last = self.read_state(db, "batched_at", t - 3600)
            export = due or alarm_due
            if not export and preview is not None:
                # Preview before enabling cloud output, without filling the outbox.
                j = latest_blob(row, energy, t, self.read_state(db, "expired", 0), False, diagnostics)
                preview.write_bytes(j)
                return
            points = db.execute("SELECT v FROM sample WHERE t > ? AND t <= ? ORDER BY t LIMIT 360",
                                (max(last, t - 3600), t)).fetchall()
            out = io.StringIO(newline="")
            w = csv.DictWriter(out, fieldnames=CSV + ('decision_v2',))
            w.writeheader()
            for (payload,) in points:
                w.writerow(json.loads(payload))
            # Newest events first for selection; serialize selected events chronologically.
            # JSON projection is ASCII, including escaped strings; count CSV quoting exactly.
            remaining = MAX_CSV - len(out.getvalue().encode())
            selected = []
            skipped = 0
            anomaly = self.read_state(db, 'trace_anomaly_at', 0)
            for event_at, seq, event in db.execute(
                    "SELECT t,seq,v FROM trace_v2 WHERE t>? AND t<=? "
                    "ORDER BY (abs(t-?) <= 600) DESC,t DESC,seq DESC", (max(last,t-3600),t,anomaly)):
                line = ','*len(CSV) + '"' + event.replace('"','""') + '"\r\n'
                if len(line) > remaining:
                    skipped += 1
                    continue
                selected.append((event_at,seq,line))
                remaining -= len(line)
            out.writelines(line for _,_,line in sorted(selected))
            row = dict(row, trace_missed_sequences=missed, trace_selected=len(selected), trace_omitted_by_byte_limit=skipped,
                       pending_batches=db.execute("SELECT count(*) FROM outbox").fetchone()[0],
                       batch_csv_bytes=len(out.getvalue().encode()))
            lost = self.read_state(db, "expired", 0)
            if last < t - 3600:
                lost += 1
            if preview is None:
                while db.execute("SELECT count(*) FROM outbox").fetchone()[0] >= MAX_QUEUE:
                    db.execute("DELETE FROM outbox WHERE t=(SELECT min(t) FROM outbox)")
                    lost += 1
            self.write_state(db, "expired", lost)
            self.write_state(db, "batched_at", t)
            j = latest_blob(row, energy, t, lost, alarm_due, diagnostics)
            if preview is not None:
                preview.write_bytes(j)
                preview.with_suffix(".csv").write_bytes(out.getvalue().encode())
                return
            db.execute("INSERT OR IGNORE INTO outbox VALUES (?,?,?)", (t, j, out.getvalue().encode()))

    def oldest(self):
        with self.connect() as db:
            return db.execute("SELECT t,j,c FROM outbox ORDER BY t LIMIT 1").fetchone()

    def acknowledge(self, t):
        with self.connect() as db:
            db.execute("DELETE FROM outbox WHERE t=?", (t,))

    def wants_extra(self, t):
        with self.connect() as db:
            return t // 3600 > self.read_state(db, "slot", t // 3600)


def outbox(local, publisher, stop, once=False, usb_data=None):
    delay = 5
    while not stop.is_set():
        usb = None
        try:
            batch = local.oldest()
            if batch:
                t, j, c = batch
                message = Batch(datetime.fromtimestamp(t, UTC), j, c)
                usb = None
                if usb_data is not None:
                    try:
                        from .simulation import usb_export
                        usb = usb_export.pending_payload(usb_data)
                    except (OSError, ValueError, TypeError, KeyError):
                        usb = None  # A damaged optional lot must never block the existing queue.
                if usb is None:
                    publisher.publish(message)
                else:
                    try:
                        publisher.publish(message, usb_document=usb)
                    except PublishError as error:
                        if error.code not in ('invalid_batch_format', 'invalid_batch_size', 'credential_in_payload'):
                            raise
                        publisher.publish(message)  # Reject the optional lot, preserve normal telemetry.
                    else:
                        try:
                            usb_export.acknowledge(usb_data, usb)
                        except (OSError, ValueError, TypeError, KeyError):
                            pass  # A repeat uses the same content-addressed archive path.
                local.acknowledge(t)
            delay = 5
        except PublishError as error:
            if usb_data is not None and usb is not None:
                usb_export.report_failure(usb_data, error.retryable)
            if not error.retryable:
                if not once:
                    print("Surplus PV telemetry: export paused; check local authorization or repository", flush=True)
                return
            delay = min(600, delay * 2)
        except (OSError, sqlite3.Error):
            delay = min(600, delay * 2)
        if once:
            return
        stop.wait(delay)


class AlarmEdges:
    def __init__(self):
        self.previous = frozenset()
        self.reported = frozenset()

    def observe(self, row):
        if not row["available"]:
            self.previous = frozenset()
            return False
        severe = frozenset(k for k in (*ALARM_IDS, "heartbeat_state") if row.get(k) == "DEFAUT")
        new = bool((severe & self.previous) - self.reported)
        self.reported = (self.reported & severe) | (severe & self.previous)
        self.previous = severe
        return new


def main(option_file=Path("/data/options.json"), data=Path("/data/surplus_pv_telemetry"),
         token_path=Path("/config/spv-github-pat"), parent=None):
    os.umask(0o077)
    opts = obj(json.loads(option_file.read_text(encoding="utf-8")))
    preview = opts.get("telemetry_preview") is True
    requested = opts.get("telemetry_export") is True
    if not preview and not requested:
        return
    enabled = requested and opts.get("telemetry_private_actions_off_verified") is True
    if requested:
        if not enabled:
            print("Surplus PV telemetry: confirmation dépôt/Actions manquante", flush=True)
            return
        try:
            _read_token(token_path)
        except PublishError:
            print("Surplus PV telemetry: jeton local absent ou permissions incompatibles", flush=True)
            return
    # This process is intentionally lower priority than the regulator.
    try:
        os.nice(10)
    except OSError:
        pass
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    src = Source()
    local = Local(data / ("queue.sqlite" if enabled else "preview.sqlite"))
    stop = Event()
    alarms = AlarmEdges()
    evidence = DiagnosticEvidence()
    if enabled:
        p = Publisher(token_path, enabled=True)
        Thread(target=outbox, args=(local, p, stop), kwargs={"usb_data": data}, daemon=True).start()
        # Prepare locally; the existing outbox sends the lot with its ordinary bounded commit.
        from .simulation import usb_export
        Thread(target=usb_export.loop, args=(data, stop), daemon=True).start()
    print(f"Surplus PV telemetry: {'export opt-in' if enabled else 'local preview only'}", flush=True)
    previous_health = None
    index_value_cache = None
    index_value_checked_at = None
    misses = 0
    next_read = 0
    try:
        while parent is None or os.getppid() == parent:
            tick = time.monotonic()
            t = int(time.time()) // 10 * 10
            payload = None
            if tick >= next_read:
                payload = src.read("status")
                misses = misses + 1 if not isinstance(payload, dict) else 0
                next_read = tick + (60 if misses >= 3 else 0)
            row = reg(payload, time.time())
            try:
                evidence.observe(payload, time.time())
            except (ValueError, TypeError, OverflowError, AttributeError):
                pass  # Optional diagnostics must not stop the opt-in worker.
            row["sample_at"] = stamp(t)
            if row["available"] != previous_health:
                label = "read route ready" if row["available"] else "diagnostics unavailable"
                print(f"Surplus PV telemetry: {label}", flush=True)
                previous_health = row["available"]
            try:
                extra = local.wants_extra(t)
                energy = None
                cumulative = None
                if extra and row["available"]:
                    cumulative = cumulative_135(src.read("cumulative"))
                    energy = read_comfort_summary(src, time.time())
                    if opts.get("telemetry_include_hourly_pv") is True:
                        row.update(pv_from_energy(src.read("energy"), time.time()))
                diagnostic = evidence.snapshot()
                try:
                    from .simulation.usb_export import bkw_metadata
                    diagnostic['bkw_collection'] = bkw_metadata()
                except (OSError,ValueError,TypeError,KeyError):
                    diagnostic['bkw_collection'] = {'status':'unavailable'}
                diagnostic['comfort'] = comfort_diagnostic(energy)
                if extra:
                    raw_gains=src.read('pv_gains')
                    pv_gains = pv_gains_140(raw_gains)
                    index_value_cache=index_valuation(raw_gains)
                    index_value_checked_at=stamp(time.time()) if isinstance(raw_gains,dict) else None
                    if pv_gains is not None: diagnostic['pv_gains_140'] = pv_gains
                diagnostic['grid_index_probe']=grid_index_probe(payload,index_value_cache,index_value_checked_at)
                if cumulative is not None:
                    diagnostic['cumulative_135'] = cumulative
                local.record(t, row, alarms.observe(row), energy,
                             None if enabled else data / "preview.json", trace_rows(payload), diagnostic)
            except (OSError, sqlite3.Error):
                # Local disk/lock failures affect only this optional worker.
                stop.wait(30)
                continue
            stop.wait(max(0.1, 10 - (time.monotonic() - tick)))
    finally:
        stop.set()

if __name__ == "__main__":
    try:
        main(parent=int(sys.argv[1]))
    except (ValueError, OSError, sqlite3.Error, IndexError):
        print("Surplus PV telemetry: stopped; check local configuration/storage", flush=True)
        raise SystemExit(1)
