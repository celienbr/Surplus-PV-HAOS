"""Passive passive reader of durable #118 ACK-qualified provenance."""
from datetime import datetime,timezone

UTC=timezone.utc

def ingest_persisted(ledger,source,cutoff,limit=256):
    """Import an ordered, bounded batch; caller schedules outside control."""
    if not isinstance(cutoff,datetime) or cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError('aware cutoff required')
    if type(limit) is not int or not 1<=limit<=256:raise ValueError('batch outside limit')
    cutoff=cutoff.astimezone(UTC)
    ledger.db.execute("""CREATE TABLE IF NOT EXISTS pv135_cursor(
      consumer TEXT PRIMARY KEY, source_rowid INTEGER NOT NULL,
      start_at TEXT, end_at TEXT)""")
    ledger.db.commit()
    cursor=ledger.db.execute('SELECT source_rowid,start_at,end_at FROM pv135_cursor WHERE consumer=?',('boiler',)).fetchone()
    rowid=cursor[0] if cursor else 0
    reset=False
    if cursor and rowid and not source.execute(
       'SELECT 1 FROM boiler_energy_origin_v1 WHERE rowid=? AND start_at=? AND end_at=?',
       (rowid,cursor[1],cursor[2])).fetchone():
        # Prune/recreation or a prior-version run: replay retained evidence.
        # The independent event table makes replay idempotent.
        rowid=0;reset=True
        ledger.db.execute('DELETE FROM pv135_cursor WHERE consumer=?',('boiler',));ledger.db.commit()
    # No source lock is held while the independent ledger is written.
    rows=source.execute("""
       SELECT o.rowid,o.start_at,o.end_at,o.origin,o.observed_at,
              s.start_w,s.end_w,s.source,s.observed_at
       FROM boiler_energy_origin_v1 AS o
       LEFT JOIN boiler_energy_segments_v1 AS s ON s.start_at=o.start_at AND s.end_at=o.end_at
       WHERE o.rowid>? ORDER BY o.rowid LIMIT ?
    """,(rowid,limit)).fetchall()
    count=0;unresolved=False;waiting=False
    from .cumulative import micros
    for rid,start_at,end_at,origin,observed_at,p0,p1,kind,segment_observed in rows:
        begin=datetime.fromisoformat(start_at);end=datetime.fromisoformat(end_at)
        available=datetime.fromisoformat(observed_at)
        if available.tzinfo is None or begin.tzinfo is None or end.tzinfo is None:
            raise ValueError('source timestamp lacks timezone')
        if available>cutoff or end>cutoff:
            waiting=True;break
        if origin=='SURPLUS' and micros(begin)>=ledger.start:
            if segment_observed is None:
                unresolved=True;break
            known=datetime.fromisoformat(segment_observed)
            if known.tzinfo is None:raise ValueError('source timestamp lacks timezone')
            if known>cutoff:
                waiting=True;break
            if kind=='estimated' and ledger.observe('boiler',begin,end,p0,p1,origin='SURPLUS',ack_confirmed=True):
                count+=1
        # Commit cursor after accounting. A crash before this write causes
        # replay, which the interval primary key handles without double count.
        ledger.db.execute("""INSERT INTO pv135_cursor VALUES (?,?,?,?)
            ON CONFLICT(consumer) DO UPDATE SET source_rowid=excluded.source_rowid,
                start_at=excluded.start_at,end_at=excluded.end_at""",
            ('boiler',rid,start_at,end_at));ledger.db.commit()
    return {'imported':count,'batch_full':len(rows)==limit,
            'unresolved':unresolved,'waiting':waiting,'cursor_reset':reset}

