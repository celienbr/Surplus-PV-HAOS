"""Regression: the packaged dashboard must load its scripts through the real HTTP handler."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from threading import RLock, Thread
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import urlopen
import unittest

from haos_diagnostic.app.diagnostic_server import handler_factory
from haos_diagnostic.app.pv_actual import derive


PREFIX = "/api/hassio_ingress/test-session"


class HTMLAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src", "").startswith("./"):
            self.assets[attrs["src"]] = "application/javascript"
        if tag == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href", "").startswith("./"):
            self.assets[attrs["href"]] = "text/css"


class Fixture:
    lock = RLock()
    history = None
    pv_w = 3200
    meter_w = -800
    alarm = False
    temperature = 21
    options = {"max_age_seconds":60, "pv_self_consumption_topology_verified":True,
               "pv_actual_power_entity":"sensor.fixture_power",
               "pv_actual_energy_today_entity":"sensor.fixture_today",
               "pv_actual_energy_total_entity":"sensor.fixture_total"}
    energy_dashboard = SimpleNamespace(query=lambda period, date: {})

    @property
    def pv_actual(self):
        return SimpleNamespace(history=None,snapshot=self.solar_snapshot)

    def solar_snapshot(self):
        now = datetime.now(timezone.utc)
        at = now.isoformat()
        valid_until = (now + timedelta(seconds=60)).isoformat()
        def reading(value):
            return {"status":"OK" if value is not None else "UNAVAILABLE",
                    "value":value,"at":at,"valid_until":valid_until,"source":"Solarman simulé",
                    "reason":"Donnée fictive"}
        power=reading(self.pv_w)
        return {"power":power,"today":reading(9.4),"total":reading(100),
                "self":derive(power,self.snapshot(),self.options,now),"storage_error":None}

    def snapshot(self):
        stamp = datetime.now(timezone.utc).isoformat()
        return {
            "version": "fixture", "updated_at": stamp,
            "status": "OK" if self.meter_w is not None else "POWER_UNKNOWN",
            "meter_w": self.meter_w, "meter_age_s": 3, "communication_healthy": True,
            "measurement_coverage":"TWO_RECENT","application_health":{"state":"ALARME" if self.alarm else "OK","alarms":[]},
            "options": {"weather_min_c": 55, "comfort_time": "17:00", "max_age_seconds": 60},
            "temperature_source": "HOME_ASSISTANT",
            "output_control": {"mode": "AUTO_REEL", "startup_pending": True,
                               "temperature_c": self.temperature, "temperature_at": stamp},
        }


@contextmanager
def ingress_fixture():
    diag = Fixture()

    class Ingress(handler_factory(diag)):
        def do_GET(self):
            if not self.path.startswith(PREFIX + "/"):
                self.send_error(404)
                return
            self.path = self.path[len(PREFIX):]
            # No physical runtime, no network calls, and no POST available.
            if self.path.partition("?")[0] not in ("/api/status", "/api/energy", "/api/washer") and self.path.startswith("/api/"):
                self.send_error(503, "Not available in fixture")
                return
            super().do_GET()

        def do_POST(self):
            self.send_error(405, "Read-only fixture")

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Ingress) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PREFIX}/", diag
        finally:
            server.shutdown()
            thread.join(timeout=2)


class DashboardHTTPAssetsTest(unittest.TestCase):
    def test_dashboard_scripts_resolve_via_ingress(self):
        with ingress_fixture() as (base, _):
            for page in ("", "entrees", "profil", "boiler"):
                url = urljoin(base, page)
                with urlopen(url, timeout=5) as response:
                    assets = HTMLAssets()
                    assets.feed(response.read().decode())
                self.assertTrue(assets.assets, page)
                if page != "boiler":
                    self.assertIn("./home-summary.js", assets.assets)
                for script, content_type in assets.assets.items():
                    with self.subTest(page=page, script=script):
                        with urlopen(urljoin(url, script), timeout=5) as response:
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.headers.get_content_type(), content_type)
                            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
                            self.assertTrue(response.read())
            with self.assertRaises(HTTPError) as failure:
                urlopen(urljoin(base, "non-listed.js"), timeout=5)
            self.assertEqual(failure.exception.code, 404)
