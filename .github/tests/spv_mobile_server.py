"""Local-only HTTP fixture for the public package; no Home Assistant or I/O."""
from http.server import ThreadingHTTPServer
from threading import RLock
from types import SimpleNamespace
from datetime import datetime,timezone,timedelta
from haos_diagnostic.app.diagnostic_server import handler_factory
from haos_diagnostic.app.pv_actual import derive
PREFIX='/api/hassio_ingress/synthetic'
class Fixture:
    lock=RLock()
    history=None
    options={'max_age_seconds':60,'pv_self_consumption_topology_verified':True,
             'pv_actual_power_entity':'sensor.fixture_power',
             'pv_actual_energy_today_entity':'sensor.fixture_today',
             'pv_actual_energy_total_entity':'sensor.fixture_total'}
    energy_dashboard=SimpleNamespace(query=lambda period,date:{})
    def snapshot(self):
        now=datetime.now(timezone.utc).isoformat()
        return {'version':'fixture','updated_at':now,'status':'OK','meter_w':-800,'meter_age_s':3,
                'communication_healthy':True,'measurement_coverage':'TWO_RECENT',
                'application_health':{'state':'OK','alarms':[]},
                'options':{'weather_min_c':55,'comfort_time':'17:00','max_age_seconds':60},
                'temperature_source':'HOME_ASSISTANT',
                'output_control':{'mode':'AUTO_REEL','startup_pending':True,
                                  'temperature_c':21,'temperature_at':now}}
    @property
    def pv_actual(self):
        def snapshot():
            now=datetime.now(timezone.utc);at=now.isoformat();until=(now+timedelta(seconds=60)).isoformat()
            def reading(value):return {'status':'OK','value':value,'at':at,'valid_until':until,
                                       'source':'simulation','reason':'fixture'}
            power=reading(3200)
            return {'power':power,'today':reading(9.4),'total':reading(100),
                    'self':derive(power,self.snapshot(),self.options,now),'storage_error':None}
        return SimpleNamespace(history=None,snapshot=snapshot)
diag=Fixture()
class Ingress(handler_factory(diag)):
    def do_GET(self):
        if not self.path.startswith(PREFIX+'/'):
            self.send_error(404);return
        self.path=self.path[len(PREFIX):]
        if self.path.startswith('/api/') and self.path.partition('?')[0] not in ('/api/status','/api/energy','/api/washer'):
            self.send_error(503);return
        super().do_GET()
    def do_POST(self):self.send_error(405)
    def log_message(self,*args):pass
with ThreadingHTTPServer(('127.0.0.1',0),Ingress) as server:
    print(server.server_port,flush=True)
    server.serve_forever()
