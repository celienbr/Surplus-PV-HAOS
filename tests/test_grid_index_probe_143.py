import sqlite3,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from haos_diagnostic.app.grid_indices import SENSORS,index_probe,observation
from haos_diagnostic.app.history_store import HistoryStore
from haos_diagnostic.app.pv_history import PVHistory
from haos_diagnostic.app.diagnostic_server import Diagnostic
UTC=timezone.utc
class IndexProbeTests(unittest.TestCase):
 def setUp(self):
  self.now=datetime.now(UTC).replace(microsecond=0);self.kind='grid_export';self.entity=SENSORS[self.kind]
 def state(self,**changes):
  value={'entity_id':self.entity,'state':'123.5','last_reported':self.now.isoformat(),'last_updated':(self.now-timedelta(hours=8)).isoformat(),'attributes':{'unit_of_measurement':'kWh','device_class':'energy'}};value.update(changes);return value
 def probe(self,state,override='auto',api='ok'):return index_probe(self.kind,state,self.now,override,120,api_result=api)
 def test_stationary_report_and_explicit_unit(self):
  state=self.state();p=self.probe(state);self.assertEqual(p['result'],'accepted');self.assertTrue(p['stationary_report']);self.assertEqual(p['timestamp_basis'],'last_reported');self.assertEqual(p['unit_basis'],'HA');self.assertNotIn('123.5',str(p))
  state=self.state(attributes={'device_class':'energy'});self.assertEqual(self.probe(state)['result'],'unit_missing');self.assertIsNone(observation(self.kind,state,self.now,'auto',120));self.assertEqual(self.probe(state,'kWh')['result'],'accepted');self.assertEqual(self.probe(state,'kWh')['unit_basis'],'explicit')
 def test_stale_unknown_errors_and_alias_mismatch(self):
  state=self.state(last_reported=None);self.assertEqual(self.probe(state)['result'],'timestamp_stale')
  self.assertEqual(self.probe(self.state(state='unknown'))['result'],'state_unavailable')
  self.assertEqual(self.probe(self.state(entity_id='sensor.gplugk_energie_exportee'))['result'],'entity_mismatch')
  self.assertEqual(self.probe(None,api='not_found')['result'],'not_found')
  self.assertEqual(self.probe(self.state(attributes={'unit_of_measurement':'W'}))['result'],'unit_invalid')
  self.assertEqual(self.probe(self.state(attributes={'unit_of_measurement':['malformed']}))['result'],'unit_invalid')
  self.assertEqual(self.probe(self.state(attributes={'unit_of_measurement':'kWh','device_class':'power'}))['result'],'device_class_invalid')
  self.assertEqual(self.probe(self.state(last_reported='bad'))['result'],'timestamp_invalid')
 def test_poller_exact_entities_and_persistence(self):
  with tempfile.TemporaryDirectory() as d:
   store=HistoryStore(Path(d)/'history.db');self.addCleanup(store.close);history=PVHistory(store,create=True);called=[]
   class Client:
    def get_state(_,entity):
     called.append(entity)
     if entity==SENSORS['grid_import']:raise HTTPError('http://fixture',404,'missing',None,None)
     return self.state()
   options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today','gplugk_energy_index_unit':'auto','pv_actual_max_age_seconds':120}
   diag=SimpleNamespace(client=Client(),pv_actual=SimpleNamespace(history=history),options=options,trace_enabled=False)
   Diagnostic.poll_grid_indices(diag);p=diag.grid_index_probe
   self.assertEqual(called,[SENSORS['grid_import'],SENSORS['grid_export']]);self.assertEqual(p['indices']['grid_import']['result'],'not_found');self.assertEqual(p['indices']['grid_export']['result'],'accepted');self.assertEqual(p['indices']['grid_export']['persisted'],'stored_or_duplicate')
   self.assertEqual(store.db.execute("SELECT count(*) FROM pv_actual_observations_v1 WHERE kind='grid_export'").fetchone()[0],1)
   Diagnostic.poll_grid_indices(diag);self.assertEqual(store.db.execute("SELECT count(*) FROM pv_actual_observations_v1 WHERE kind='grid_export'").fetchone()[0],1)
   options['pv_self_consumption_topology_verified']=False;Diagnostic.poll_grid_indices(diag);self.assertEqual(diag.grid_index_probe['poller'],'configuration_disabled')
 def test_probe_failure_does_not_stop_index_acquisition(self):
  from unittest.mock import patch
  class Client:
   def get_state(_,entity):return {**self.state(),'entity_id':entity}
  class History:
   exists=True
   def __init__(self):self.items=[]
   def record(self,items):self.items.extend(items)
  history=History();options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today','gplugk_energy_index_unit':'auto','pv_actual_max_age_seconds':120};diag=SimpleNamespace(client=Client(),pv_actual=SimpleNamespace(history=history),options=options,trace_enabled=False)
  with patch('haos_diagnostic.app.diagnostic_server.index_probe',side_effect=RuntimeError('fixture')):Diagnostic.poll_grid_indices(diag)
  self.assertEqual(len(history.items),2);self.assertEqual(diag.grid_index_probe['indices']['grid_import']['result'],'diagnostic_error');self.assertEqual(diag.grid_index_probe['indices']['grid_import']['persisted'],'stored_or_duplicate')
 def test_observation_failure_is_isolated_per_index(self):
  from unittest.mock import patch
  class Client:
   def get_state(_,entity):return {**self.state(),'entity_id':entity}
  class History:
   exists=True
   def record(_,items):raise AssertionError('unexpected write')
  options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today','gplugk_energy_index_unit':'auto','pv_actual_max_age_seconds':120};diag=SimpleNamespace(client=Client(),pv_actual=SimpleNamespace(history=History()),options=options,trace_enabled=False)
  with patch('haos_diagnostic.app.diagnostic_server.index_observation',side_effect=TypeError('fixture')):Diagnostic.poll_grid_indices(diag)
  self.assertEqual(diag.grid_index_probe['indices']['grid_import']['result'],'observation_error')
 def test_persistence_failure_is_reported_without_guessing(self):
  class Client:
   def get_state(_,entity):return {**self.state(),'entity_id':entity}
  class History:
   exists=True
   def record(_,items):raise sqlite3.OperationalError('synthetic failure')
  options={'pv_self_consumption_topology_verified':True,'pi_entity':'sensor.gplugk_z_pi','po_entity':'sensor.gplugk_z_po','pv_actual_energy_today_entity':'sensor.pv_today','gplugk_energy_index_unit':'auto','pv_actual_max_age_seconds':120}
  diag=SimpleNamespace(client=Client(),pv_actual=SimpleNamespace(history=History()),options=options,trace_enabled=False);Diagnostic.poll_grid_indices(diag)
  for item in diag.grid_index_probe['indices'].values():self.assertEqual(item['result'],'accepted');self.assertEqual(item['persisted'],'write_error')
 def test_telemetry_entry_exposes_only_probe_not_raw_state(self):
  import http.client,json,threading
  from threading import RLock
  from http.server import ThreadingHTTPServer
  from haos_diagnostic.app.diagnostic_server import handler_factory
  from haos_diagnostic.app.telemetry_export import grid_index_probe
  evidence=self.probe(self.state());evidence['persisted']='stored_or_duplicate'
  snapshot={key:None for key in ('version','read_only','physical_outputs','temperature_source','water_temperature_c','updated_at','status','meter_w','requested_boiler_w','control_state','comfort')}
  diag=SimpleNamespace(lock=RLock(),snapshot=lambda:snapshot,trace_enabled=False,grid_index_probe={'poller':'running','indices':{'grid_export':evidence}})
  class H(handler_factory(diag)):
   def log_message(self,*args):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),H);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);conn.request('GET','/api/telemetry');reply=conn.getresponse();raw=reply.read();conn.close();self.assertEqual(reply.status,200)
   view=grid_index_probe(json.loads(raw));self.assertEqual(view['indices']['grid_export']['result'],'accepted');self.assertNotIn('123.5',raw.decode())
  finally:server.shutdown();server.server_close();thread.join()
 def test_http_and_size_bounded_private_projection(self):
  import http.client,json,threading
  from http.server import ThreadingHTTPServer
  from haos_diagnostic.app.diagnostic_server import handler_factory
  from haos_diagnostic.app.telemetry_export import grid_index_probe,index_valuation,latest_blob
  probe=self.probe(self.state());probe['persisted']='stored_or_duplicate';diag=SimpleNamespace(grid_index_probe={'poller':'running','indices':{'grid_export':probe}})
  class H(handler_factory(diag)):
   def log_message(self,*a):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),H);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);conn.request('GET','/api/pv-gains');reply=conn.getresponse();payload=json.loads(reply.read());conn.close();self.assertEqual(reply.status,200);self.assertEqual(payload['grid_index_probe']['indices']['grid_export']['result'],'accepted')
  finally:server.shutdown();server.server_close();thread.join()
  payload['grid_index_probe']['indices']['grid_export']['raw']='do-not-export';projected=grid_index_probe(payload)
  self.assertEqual(projected['indices']['grid_export']['persisted'],'stored_or_duplicate');self.assertNotIn('raw',projected['indices']['grid_export'])
  blob=latest_blob({'sample_at':'2027-01-01T00:00:00Z','available':True,'version':'1.1.24','padding':'x'*20000},{'padding':'x'*20000},self.now.timestamp(),0,False,{'grid_index_probe':projected,'pv_gains_140':{'padding':'x'*20000}})
  self.assertLessEqual(len(blob),16384);out=json.loads(blob);self.assertEqual(out['diagnostics']['grid_index_probe']['indices']['grid_export']['result'],'accepted');self.assertTrue(out['diagnostics']['summary_truncated']);self.assertNotIn('do-not-export',blob.decode())
  at=int(self.now.timestamp()*1000000);v=index_valuation({'last_applied':{'start_us':at,'end_us':at+900000000,'pv_kwh':'1','export_kwh':'.2','import_kwh':None,'buy_chf_kwh':'.24','sell_chf_kwh':'.06','sell_basis':'quarterly_provisional','go_eligible':True,'go_chf_kwh':'.02','raw':'do-not-export'}})
  self.assertEqual(v['sell_basis'],'quarterly_provisional');self.assertIsNone(v['import_kwh']);self.assertNotIn('raw',v)
if __name__=='__main__':unittest.main()
