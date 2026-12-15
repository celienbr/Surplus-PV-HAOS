"""#112/#99: automatic recovery and Normal/Diagnostic on the real mobile UI."""
import errno
import os
import socket
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from playwright.sync_api import expect, sync_playwright
from test_dashboard_assets_http import ingress_fixture


def require_loopback_only():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise RuntimeError('A private loopback-only network namespace is required')
    for family, host in [(socket.AF_INET, '192.0.2.1'), (socket.AF_INET6, '2001:db8::1')]:
        with socket.socket(family) as sock:
            sock.settimeout(1)
            if sock.connect_ex((host, 443)) != errno.ENETUNREACH:
                raise RuntimeError('Expected an unreachable external route')
    print('Isolation: lo only; IPv4 and IPv6 external routes unreachable', flush=True)


def check(browser, width):
    with ingress_fixture() as (base, fixture):
        context = browser.new_context(viewport={'width': width, 'height': 844}, has_touch=True,
                                      is_mobile=True, locale='fr-CH', timezone_id='Europe/Zurich',
                                      service_workers='block')
        page = context.new_page()
        frame = page.frame_locator('#boiler-frame')
        picker = page.locator('#diagnostic-switch')
        stage = 'outage'
        blocked = []
        responses = []
        snapshot = fixture.snapshot
        solar_snapshot = fixture.solar_snapshot
        fixture.washer_view = SimpleNamespace(snapshot=lambda: {'status': 'disabled'})

        def status():
            data = snapshot()
            data['sensors'] = {'pi': {'kw': 0, 'health': 'FRESH'}, 'po': {'kw': -fixture.meter_w/1000, 'health': 'FRESH'}}
            data['application_health'] = {'state': 'ALARME', 'alarms': [
                {'id': 'A003', 'name': 'Température boiler', 'state': 'DEFAUT',
                 'description': 'Défaut simulé pour le contrôle de rendu.'}]}
            if stage == 'stale':
                data['output_control']['temperature_at'] = (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
            return data

        def energy():
            readings = solar_snapshot()
            if stage == 'stale':
                readings['power'].update(status='STALE', valid_until=(
                    datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat())
            return readings

        fixture.snapshot = status
        fixture.solar_snapshot = energy

        def route_request(route):
            req = route.request
            if not req.url.startswith(base) or req.method != 'GET':
                blocked.append((req.method, req.url))
                return route.abort()
            path = req.url[len(base):]
            if stage == 'outage' and path in ('api/status', 'api/energy?period=day'):
                return route.fulfill(status=503, json={'error': 'Indisponibilité simulée'})
            if path == 'api/output':
                return route.fulfill(json=dict(mode='AUTO', revision=1, enabled=False, reason='ARRÊT',
                                               manual_percent=0, thermal_ceiling_c=70,
                                               dac={'communication': 'INACTIVE'}))
            return route.continue_()

        def pv(expected_card, expected_detail, badge):
            expect(page.locator('#pv-accueil-pv')).to_have_text(expected_card)
            for key in ('summary-pv-actual', 'solarman-power-detail'):
                expect(page.locator('#'+key)).to_have_text(expected_detail)
            expect(page.locator('#solarman-tag')).to_have_text(badge)

        def refresh():
            page.evaluate('Promise.all([surplusRefreshDashboard(), updateSolarActual()])')

        context.route('**/*', route_request)
        page.on('response', lambda r: responses.append((r.url[len(base):], r.status)))
        try:
            page.clock.install()
            page.goto(base, wait_until='domcontentloaded')
            page.locator('#pv-view-live').click()
            pv('Indisponible', '—', 'Non vérifiable')
            expect(page.locator('#home-boiler-mode')).to_contain_text('connexion perdue')
            expect(page.locator('#home-boiler-temperature')).to_have_text('— °C')

            stage = 'online'
            page.clock.fast_forward(30000)  # status and energy polls; no reload or manual retry
            pv('3,20 kW', '3 200 W', 'Mesure disponible')
            expect(page.locator('#home-boiler-temperature')).to_have_text('21 °C')
            expect(page.locator('#input-water')).to_have_text('21 °C')
            expect(page.locator('#home-boiler-comfort')).to_contain_text('55 °C')
            for path in ('api/status', 'api/energy?period=day'):
                statuses = [code for url, code in responses if url == path]
                assert statuses[0] == 503 and 200 in statuses[1:], (path, statuses)
            for path in ('home-summary.js', 'dashboard.js', 'boiler.html?embed=1'):
                assert (path, 200) in responses, path

            page.locator('.bottom [href="#systeme"]').click()
            page.locator('#card-grid > summary').click()
            comment = page.locator('#card-grid').get_by_text('Communication confirmée si Pi OU Po', exact=False)
            for mode in ('diagnostic', 'normal'):
                picker.click()
                expect(frame.locator('html')).to_have_attribute('data-view-mode', mode)
                expect(page.locator('html')).to_have_attribute('data-view-mode', mode)
                for key, value in [('g-pi','0 kW'), ('g-po','0,8 kW'), ('g-grid','-800 W')]:
                    expect(page.locator('#'+key)).to_be_visible()
                    expect(page.locator('#'+key)).to_have_text(value)
                action = page.locator('#application-action')
                expect(action).to_be_visible()
                expect(action).to_contain_text('A003 : Température boiler — défaut')
                expect(page.locator('#application-health-state')).to_contain_text('ALARME')
                if mode=='diagnostic':
                    expect(comment).to_be_visible()
                else:
                    expect(comment).to_be_hidden()
                page.locator('a[href="#application-health"]').click()
                for note in (page.locator('#application-health-mode'),):
                    if mode == 'diagnostic':
                        expect(note).to_be_visible()
                    else:
                        expect(note).to_be_hidden()

                page.locator('#close-drawer').click()
                page.locator('.bottom [href="#pilotage"]').click()
                if mode == 'diagnostic':
                    page.locator('a[href="#output-panel"]').click()
                    expect(frame.locator('#boiler-brief')).to_be_visible()
                    page.locator('#close-drawer').click()
                else:
                    expect(frame.locator('#boiler-brief')).to_be_hidden()
                page.locator('.bottom [href="#systeme"]').click()

            stage = 'stale'
            refresh()
            pv('Indisponible', '—', 'Données périmées')
            expect(page.locator('#home-boiler-temperature')).to_have_text('— °C')
            stage = 'missing'
            fixture.pv_w = None
            refresh()
            pv('Indisponible', '—', 'Indisponible')
            stage = 'zero'
            fixture.pv_w = 0
            fixture.meter_w = 0
            refresh()
            pv('0,00 kW', '0 W', 'Mesure disponible')
            expect(page.locator('#grid-headline')).to_have_text('0 W')
            assert not blocked, blocked
            print(f'{width}px: 503 → 200, Normal/Diagnostic, raw readings, alert, stale/missing/zero OK')
        finally:
            context.close()


if __name__ == '__main__':
    require_loopback_only()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get('SPV_CHROMIUM'))
        for width in (360, 390):
            check(browser, width)
        browser.close()
