"""Local end-to-end qualification of the passive aggregate path, without HA/GitHub."""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from test_136_pv_model import fixture
from haos_diagnostic.app import diagnostic_server as srv, telemetry_export as export
from haos_diagnostic.app.daily_comfort_goal import DailyEnergySnapshots
from haos_diagnostic.app.surplus_cumul.service import CumulativeService
from haos_diagnostic.app.telemetry_transport import Batch, MAX_LATEST


class Pipeline(TestCase):
    def test_actual_snapshot_cumulative_api_local_outbox(self):
        data = fixture()
        frozen_at = datetime.fromisoformat(data['calculation_cutoff'])
        now = frozen_at.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        tick = int(now.timestamp())
        with TemporaryDirectory() as tmp, sqlite3.connect(':memory:') as db:
            hist = srv.HistoryStore(Path(tmp)/'history.sqlite')
            self.addCleanup(hist.close)
            archives = DailyEnergySnapshots(hist)
            archives.capture(frozen_at, data)
            archived = archives.read(data['local_day'])
            start = frozen_at - timedelta(minutes=10)
            service = CumulativeService(db, start)
            service.set_tariff('0.20', start)
            service.ledger.observe('boiler', start, start+timedelta(seconds=120),
                                   3000, 3000, origin='SURPLUS', ack_confirmed=True)
            service.ledger.observe('boiler', start+timedelta(seconds=120), start+timedelta(seconds=180),
                                   6000, 6000, origin='GRID', ack_confirmed=True)
            actual = dict(service.snapshot(now), observed_at=now.isoformat(), status='available')
            self.assertEqual(Decimal(actual['periods']['all']['kwh']), Decimal('0.1'))
            self.assertEqual(Decimal(actual['periods']['all']['estimated_chf']), Decimal('0.02'))
            app = SimpleNamespace(energy_snapshots=archives,
                                  cumul_runtime=SimpleNamespace(snapshot=lambda: actual))
            server = ThreadingHTTPServer(('127.0.0.1',0),srv.handler_factory(app))
            runner=Thread(target=server.serve_forever,daemon=True)
            runner.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            real_connection=export.http.client.HTTPConnection
            with patch.object(export.http.client,'HTTPConnection',
                side_effect=lambda host,port,timeout: real_connection(host,server.server_port,timeout=timeout)):
                source=export.Source()
                cumul=export.cumulative_135(source.read('cumulative'))
                energy=export.read_comfort_summary(source,tick)
            self.assertEqual(cumul['periods'], actual['periods'])
            self.assertEqual(cumul['consumers'], actual['consumers'])
            self.assertEqual(cumul['tariff_chf_per_kwh'], '0.20')
            self.assertEqual(energy['state'],'FROZEN')
            self.assertAlmostEqual(energy['pv_home']['boiler_kwh'],0.963)
            self.assertAlmostEqual(energy['pv_home']['other_kwh'],3.147)
            self.assertEqual(archives.read(data['local_day']), archived)
            self.assertNotIn('pv_home_model',archived['data'])
            local=export.Local(Path(tmp)/'telemetry.sqlite')
            def row(t): return {**{k:None for k in export.CSV},'sample_at':export.stamp(t),'available':True}
            local.record(tick-10,row(tick-10),False)
            self.assertTrue(local.wants_extra(tick))
            local.record(tick,row(tick),False,energy=energy,diagnostics={'cumulative_135':cumul})
            at, latest, table=local.oldest()
            batch=Batch(datetime.fromtimestamp(at,timezone.utc),latest,table)
            self.assertLessEqual(len(batch.latest),MAX_LATEST)
            result=json.loads(batch.latest)
            self.assertEqual(result['energy_estimates']['pv_home'],energy['pv_home'])
            self.assertEqual(result['diagnostics']['cumulative_135'],cumul)
            self.assertEqual(tuple(next(csv.reader(io.StringIO(table.decode())))),export.CSV+('decision_v2',))
            # Restart of only the passive exporter preserves the pending upload.
            self.assertEqual(export.Local(Path(tmp)/'telemetry.sqlite').oldest(),(at,latest,table))
