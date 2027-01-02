"""Synthetic counters through the actual runtime, ledger and ingress handler."""
from datetime import datetime,timedelta,timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from test_dashboard_assets_http import Fixture
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.grid_indices import SENSORS
from haos_diagnostic.app.pv_gains_daily import read_daily
from haos_diagnostic.app.pv_gains_runtime import Runtime
from haos_diagnostic.app.pv_value_140 import PVValue
from haos_diagnostic.app.diagnostic_server import handler_factory
import sqlite3
PREFIX='/api/hassio_ingress/synthetic'
with TemporaryDirectory() as d:
 root=Path(d);store=HistoryStore(root/'history.db');hist=PVHistory(store,create=True);start=datetime(2026,12,7,23,tzinfo=timezone.utc);end=start+timedelta(hours=8)
 opts={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today'}
 def put(kind,at,value):hist.record([dict(kind=kind,entity_id=SENSORS.get(kind,'sensor.pv_today'),at=at.isoformat(),observed_at=at.isoformat(),status='OK',reason='fixture',anchor=True,value=value,raw_numeric=value,unit_basis='HA',original_unit='kWh')])
 put('today',start+timedelta(seconds=30),0);put('today',end+timedelta(seconds=5),4)
 for seconds,value in [(-25,200),(20,200),(28800,201),(28810,201)]:put('grid_export',start+timedelta(seconds=seconds),value)
 put('grid_import',start,300);put('grid_import',end+timedelta(seconds=5),302)
 path=root/'surplus_pv_gain_total.sqlite3'
 with sqlite3.connect(path) as db:PVValue(db).set_rates(start,buy='.24',sell='.06',go_eligible=True,go_rate='.02',quarterly_confirmed=True)
 runtime=Runtime(path,Event(),lambda:True,reader=lambda **kw:{'status':'unavailable'},daily_reader=lambda day,now,rates:read_daily(store.path,day,now,opts,rates));runtime.collect_once(start+timedelta(hours=22))
 diag=Fixture();diag.grid_index_probe={'poller':'running','indices':{'grid_import':{'result':'accepted','unit':'kWh','unit_basis':'HA','age_s':3,'persisted':'stored_or_duplicate'},'grid_export':{'result':'unit_missing','unit':'absent','unit_basis':'none','age_s':4,'persisted':'not_attempted'}}};diag.cumul_runtime=SimpleNamespace(ledger_path=root/'cumul.sqlite3');diag.pv_gain_runtime=runtime
 class Handler(handler_factory(diag)):
  def do_GET(self):
   if not self.path.startswith(PREFIX+'/'):self.send_error(404);return
   self.path=self.path[len(PREFIX):]
   if self.path.startswith('/api/') and self.path.partition('?')[0] not in ('/api/status','/api/energy','/api/washer','/api/pv-gains'):self.send_error(503);return
   super().do_GET()
  def do_POST(self):self.send_error(405)
  def log_message(self,*args):pass
 with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
  print(server.server_port,flush=True);server.serve_forever()
