"""Boundary of #135 accumulator. Passive; not connected to the application."""
from datetime import datetime
from decimal import Decimal
from .cumulative import Ledger, ZONE
from .collector import ingest_persisted


class CumulativeService:
    """Call only off the control thread; SQLite connections belong to the caller."""
    def __init__(self, db, started_at):
        self.ledger = Ledger(db, started_at)

    def collect(self, source, now, limit=256):
        result = ingest_persisted(self.ledger, source, now, limit)
        if result['cursor_reset'] or result['unresolved']:
            self.ledger.db.execute(
                'INSERT INTO pv135_quality VALUES (1,1) '
                'ON CONFLICT(id) DO UPDATE SET incomplete=1')
            self.ledger.db.commit()
        return result

    def set_tariff(self, price, now):
        # None means no tariff; zero is a real tariff, not absence.
        return self.ledger.set_rate(price, now)

    def snapshot(self, now):
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError('aware timestamp required')
        data = self.ledger.summary(now.astimezone(ZONE).date().isoformat())
        amounts = {}
        consumers = []
        for period in ('all', 'today', 'month'):
            entries = [(consumer, values) for (kind, consumer), values in data['totals'].items() if kind == period]
            kwh = sum((values['kwh'] for _, values in entries), Decimal(0))
            priced = sum((values['priced_chf'] for _, values in entries), Decimal(0))
            unpriced = sum((values['unpriced_kwh'] for _, values in entries), Decimal(0))
            amounts[period] = {'kwh': str(kwh), 'priced_chf': str(priced),
                               'unpriced_kwh': str(unpriced),
                               'estimated_chf': None if unpriced or (kwh == 0 and data['rate'] is None) else str(priced)}
        for (period, consumer), values in sorted(data['totals'].items()):
            if period == 'all':
                consumers.append({'id': consumer, 'kwh': str(values['kwh'])})
        return {'started_at': data['started_at'],
                'tariff_chf_per_kwh': None if data['rate'] is None else str(data['rate']),
                'coverage_incomplete': data['coverage_incomplete'],
                'periods': amounts, 'consumers': consumers}

