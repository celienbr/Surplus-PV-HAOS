"""Qualification read-only d'un export ; ne crée aucune attribution à elle seule.

La confirmation documentée de topologie est requise. Les décisions
retournées sont provisoires jusqu'au recouvrement d'un segment boiler prouvé.
"""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from .energy_dashboard import live_grid
from .history_store import parse_time

@dataclass(frozen=True)
class ExportEvidence:
    at: datetime
    available_at: datetime
    power_w: float
    revision: object
    grid_epoch: object
    ack_at: datetime


def export_evidence(grid, command, options, now, *, available_at, ack_at, mode, state):
    """Refuse toute preuve ambiguë ; n'écrit rien et ne commande rien."""
    if (options.get('pv_self_consumption_topology_verified') is not True or
            mode != 'AUTO_REEL' or state != 'AUTO_READY' or command is None):
        return None
    try:
        observed = live_grid(grid, options['max_age_seconds'], now)
        if observed['status'] != 'OK' or observed['coverage'] not in ('TWO_RECENT', 'ONE_RECENT'):
            return None
        pi, po = grid['sensors']['pi'], grid['sensors']['po']
        pi_w, po_w = pi['kw'], po['kw']
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0 for v in (pi_w, po_w)):
            return None
        if pi_w != 0 or po_w <= 0 or observed['grid_w'] != round(1000 * (pi_w-po_w)):
            return None
        if observed['coverage'] == 'TWO_RECENT':
            if pi.get('health') != 'FRESH' or po.get('health') != 'FRESH':
                return None
            reports = [parse_time(pi['reported_at']), parse_time(po['reported_at'])]
        elif pi.get('health') == 'STALE' and po.get('health') == 'FRESH':
            reports = [parse_time(po['reported_at'])]
        else:
            return None
        if any(not 0 <= (now - t).total_seconds() <= options['max_age_seconds'] for t in reports):
            return None
        if (max(reports) - min(reports)).total_seconds() > 15:
            return None
        # Po is the export report; an unchanged Pi timestamp is never a new export.
        at = reports[-1]
        power, changed_at, source, revision = command
        if (source != 'estimated' or isinstance(power, bool) or not isinstance(power, (int, float))
                or not isfinite(power) or power <= 0 or not isinstance(revision, tuple)
                or not changed_at < min(reports) or not ack_at < min(reports)
                or not at <= available_at <= now):
            return None
        return ExportEvidence(at, available_at, float(power), revision, grid['balance_grid_epoch'], ack_at)
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def export_pair(left, right, max_gap):
    """Deux rapports distincts et continus ; aucune transition n'est interpolée."""
    if left is None or right is None:
        return None
    width = (right.at - left.at).total_seconds()
    if (not 0 < width <= max_gap or left.revision != right.revision or
            left.grid_epoch != right.grid_epoch or left.power_w != right.power_w or left.ack_at != right.ack_at or
            right.available_at < left.available_at):
        return None
    return left.at, right.at, left.power_w, max(left.available_at, right.available_at)


def _witness_emit(witness, method, *args):
    """Optional observation: failures never affect the accounting result."""
    if witness is None:
        return
    try:
        getattr(witness, method)(*args)
    except Exception:
        try:
            witness.cancel('OBSERVER_ERROR')
        except Exception:
            pass


def nonoverlapping_export(windows, qualified, exports, *, known_by, witness=None):
    """Somme séparée d'intervalles non déjà couverts, en Wh.

    Les segments boiler sont la preuve indépendante de puissance ; seules les
    périodes déjà présentes au gel et intégralement conformes sont retenues.
    Cette projection n'alimente ni production ni registre réseau.
    """
    blocked = sorted((parse_time(row[0]), parse_time(row[1])) for row in qualified)
    cutoff = parse_time(known_by) if isinstance(known_by, str) else known_by
    total = seconds = 0.0
    through = None
    cursor = None
    last_window_end = None
    for lo, hi, a, b, source in windows:
        if lo >= hi or (last_window_end is not None and lo < last_window_end):
            return {'solar_wh': 0., 'seconds': 0., 'through': None}
        last_window_end = hi
    # The qualified intervals are already sorted above. Merge overlaps once;
    # cursors below only move forward as accepted exports cannot overlap.
    merged = []
    for left, right in blocked:
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    window_index = block_index = 0
    for start, end, power, available in sorted(exports):
        if (available < end or available > cutoff or start >= end or end > cutoff or
                isinstance(power, bool) or not isinstance(power, (int, float)) or
                not isfinite(power) or power <= 0):
            continue
        if cursor is not None:
            start = max(start, cursor)
        if start >= end:
            continue
        while window_index < len(windows) and windows[window_index][1] <= start:
            window_index += 1
        i = window_index
        while i < len(windows) and windows[i][0] < end:
            lo, hi, a, b, source = windows[i]
            i += 1
            left, right = max(start, lo), min(end, hi)
            if left >= right or source not in ('estimated', 'measured') or a != power or b != power:
                continue
            while block_index < len(merged) and merged[block_index][1] <= left:
                block_index += 1
            j = block_index
            x = left
            pieces = []
            while j < len(merged) and merged[j][0] < right:
                block_start, block_end = merged[j]
                if x < block_start:
                    pieces.append((x, min(right, block_start)))
                x = max(x, block_end)
                if x >= right:
                    break
                j += 1
            if x < right:
                pieces.append((x, right))
            for x, y in pieces:
                if witness is not None:
                    _witness_emit(witness, 'export_slice', x, y, power)
                elapsed = (y-x).total_seconds()
                seconds += elapsed
                total += power * elapsed / 3600
                through = max(through, y) if through else y
        cursor = end
    return {'solar_wh': total, 'seconds': seconds, 'through': through}
