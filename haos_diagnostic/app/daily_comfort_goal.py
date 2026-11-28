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
