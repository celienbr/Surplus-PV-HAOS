"""Display-only daily comfort goal. Never used by the output controller."""
from math import isfinite
from .comfort_energy import ZONE


def _energy(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value >= 0)


class DailyComfortGoal:
    def __init__(self, store):
        self.store = store
        with store.lock, store.db:
            store.db.execute('''CREATE TABLE IF NOT EXISTS daily_comfort_goal_v1(
                local_day TEXT NOT NULL, target_c REAL NOT NULL, reference_kwh REAL NOT NULL,
                reached_at TEXT, PRIMARY KEY(local_day, target_c))''')

    def observe(self, now, target_c, water_c, remaining, balance):
        # The reference is fixed at the first fully covered, validated balance
        # of the day. Partial energy cannot establish or complete a goal.
        provided = balance.get('provided_kwh')
        if (not balance.get('balance_complete') or not all(_energy(v) for v in
                (target_c, provided, remaining)) or not isinstance(water_c, (int, float))
                or isinstance(water_c, bool) or not isfinite(water_c) or not -20 <= water_c <= 110):
            return
        day = now.astimezone(ZONE).date().isoformat()
        with self.store.lock, self.store.db:
            self.store.db.execute('''INSERT OR IGNORE INTO daily_comfort_goal_v1
                VALUES(?,?,?,NULL)''', (day, target_c, provided + remaining))
            self.store.db.execute('''UPDATE daily_comfort_goal_v1 SET reached_at=?
                WHERE local_day=? AND target_c=? AND reached_at IS NULL
                AND ? >= target_c AND ? >= reference_kwh''',
                (now.isoformat(), day, target_c, water_c, provided))

    def read(self, now, target_c):
        day = now.astimezone(ZONE).date().isoformat()
        with self.store.lock:
            row = self.store.db.execute('''SELECT reference_kwh, reached_at
                FROM daily_comfort_goal_v1 WHERE local_day=? AND target_c=?''',
                (day, target_c)).fetchone()
        return {'daily_goal_reached': bool(row and row[1]),
                'daily_goal_reference_kwh': row[0] if row else None,
                'daily_goal_reached_at': row[1] if row else None}


class DailyEnergySnapshots:
    """One immutable presentation snapshot per local day, independent of control."""

    def __init__(self, store):
        self.store = store
        with store.lock, store.db:
            store.db.execute("""CREATE TABLE IF NOT EXISTS daily_energy_snapshot_v1(
                local_day TEXT PRIMARY KEY, captured_at TEXT NOT NULL, payload TEXT NOT NULL)""")

    def read(self, day):
        import json
        with self.store.lock:
            row = self.store.db.execute(
                'SELECT captured_at,payload FROM daily_energy_snapshot_v1 WHERE local_day=?',
                (day,)).fetchone()
        if not row:
            return None
        data = json.loads(row[1])
        if type(data) is not dict:
            raise ValueError('Invalid frozen snapshot')
        return {'day': day, 'captured_at': row[0], 'data': data}

    def capture(self, now, data):
        import json
        day = now.astimezone(ZONE).date().isoformat()
        # Neither control fields nor live diagnostic internals belong in the archive.
        keep = {
            'provided_kwh', 'pv_kwh', 'grid_kwh', 'period_start', 'through',
            'reference_kwh', 'daily_goal_reference_kwh', 'production_through',
            'production_kwh', 'production_total_context', 'other_pv_kwh', 'injection_kwh', 'balance_source',
            'balance_status', 'balance_from', 'balance_through', 'balance_covered_seconds',
            'covered_provided_kwh', 'covered_pv_kwh', 'covered_grid_kwh',
            'covered_production_kwh', 'covered_other_pv_kwh', 'covered_injection_kwh',
            'indicative_display', 'site_pv', 'unified_pv', 'counter_pv',
            'boiler_total', 'boiler_attribution', 'estimated_boiler_attribution',
            'pv_home_estimated_schema',
            'pv_home_estimated_identity',
        }
        payload = {key: value for key, value in data.items() if key in keep}
        # Opt-in aggregate only: never persist interval examples or raw inputs.
        evidence = data.get('boiler_interval_evidence')
        if isinstance(evidence, dict):
            fields = ('seconds', 'solar_wh', 'grid_wh', 'convention_wh',
                      'strict_wh', 'strict_seconds', 'convention_seconds')
            bounded = {}
            for key in fields:
                value = evidence.get(key)
                limit = 90000 if key.endswith('seconds') else 5000000
                if type(value) in (int, float) and 0 <= value <= limit and isfinite(value):
                    bounded[key] = value
            def equal(a, b):
                return abs(a-b) <= max(1e-6, 1e-9*max(abs(a),abs(b)))
            if (len(bounded) == len(fields)
                    and equal(bounded['seconds'],bounded['strict_seconds']+bounded['convention_seconds'])
                    and equal(bounded['solar_wh']+bounded['grid_wh'],
                              bounded['strict_wh']+bounded['convention_wh'])
                    and bounded['convention_wh'] <= bounded['grid_wh']+1e-6):
                wh = evidence.get('qualified_unattributed_wh')
                seconds = evidence.get('qualified_unattributed_seconds')
                if (type(wh) in (int,float) and 0 <= wh <= 5000000 and isfinite(wh)
                        and type(seconds) in (int,float) and 0 <= seconds <= bounded['seconds']+1e-6
                        and isfinite(seconds)):
                    bounded.update(qualified_unattributed_wh=wh, qualified_unattributed_seconds=seconds)
                payload['boiler_interval_evidence'] = bounded
        payload.update(daily_goal_reached=True, remaining_kwh=0)
        with self.store.lock, self.store.db:
            self.store.db.execute(
                'INSERT OR IGNORE INTO daily_energy_snapshot_v1 VALUES (?,?,?)',
                (day, now.isoformat(), json.dumps(payload, ensure_ascii=False, allow_nan=False)))
