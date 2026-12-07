"""Packaged dashboard through the real HTTP handler and read-only synthetic archives."""
import os
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from test_dashboard_assets_http import ingress_fixture

TODAY = '2026-12-05'
OLDER = '2026-12-04'
SITE_DAY = '2026-12-03'


def archive(day, total, *, split):
    data = {'daily_goal_reached': True, 'production_kwh': total,
            'production_total_context': 'HISTORY', 'production_through': day+'T14:55:00+00:00'}
    if split:
        data.update(provided_kwh=4.2, pv_kwh=2.8, grid_kwh=1.4,
                    other_pv_kwh=3.2, injection_kwh=2.6)
    return {'day': day, 'captured_at': day+'T15:48:00+00:00', 'data': data}


def request(route, base):
    url = route.request.url
    if not url.startswith(base) or route.request.method != 'GET':
        return route.abort()
    if url == base+'api/comfort-energy':
        return route.fulfill(json={'local_day': TODAY, 'energy_snapshot': archive(TODAY, 8.6, split=True),
                                   'production_kwh': 10})
    if url.startswith(base+'api/comfort-energy/archive?'):
        day = parse_qs(urlsplit(url).query)['day'][0]
        day_snapshot = archive(day, 2.2, split=False) if day == OLDER else None
        if day == SITE_DAY:
            day_snapshot = archive(day, 2.9, split=False)
            day_snapshot['data']['unified_pv'] = {
                'seconds':3600,'boiler_kwh':.4,'other_kwh':.2,'unknown_kwh':.6,'export_kwh':.1}
        return route.fulfill(json={'day': day, 'snapshot': day_snapshot})
    return route.continue_()


with ingress_fixture() as (base, fixture), sync_playwright() as playwright:
    for width in (360, 390):
        fixture.pv_w, fixture.meter_w, fixture.alarm = 3200, -800, True
        fixture.washer_view = SimpleNamespace(snapshot=lambda: {
          'status':'online', 'connected':True, 'operation':'run', 'selected':'laundry_care_washer_program_mix',
          'active':'Mixte', 'power':True, 'progress':0, 'finish':TODAY+'T15:00:00+00:00',
        })
        chromium = playwright.chromium.launch(executable_path=os.getenv('SPV_CHROMIUM'),
            args=['--no-sandbox', '--disable-dev-shm-usage', '--single-process', '--no-zygote'])
        try:
            page = chromium.new_page(viewport={'width': width, 'height': 800})
            page.route('**/*', lambda route: request(route, base))
            page.goto(base, wait_until='domcontentloaded')
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,2 kW')
            expect(page.locator('#pv-accueil-export')).to_have_text('800 W')
            expect(page.locator('#accueil #application-health-state')).to_have_text('ALARME')
            expect(page.locator('#detailled-pages #application-health')).to_have_count(0)
            expect(page.locator('#pilotage #energy-day')).to_have_count(0)
            expect(page.locator('#pilotage #pv-home-bar')).to_have_count(0)
            assert page.evaluate("""() => {
              const tops=['accueil','pilotage','entrees','profil'].map(x=>document.getElementById(x).getBoundingClientRect().top);
              return tops.every((x,i)=>!i||x>tops[i-1])&&document.documentElement.scrollWidth<=innerWidth;
            }""")
            expect(page.locator('#pv-home-total')).to_have_text('8,6 kWh')
            expect(page.locator('#pv-home-bar .ce-pv')).to_have_count(1)
            expect(page.locator('#pv-home-bar .ce-pv-grid')).to_have_count(1)
            expect(page.locator('#pv-home-legend')).to_contain_text('Autres usages attribués')
            assert page.evaluate("""() => {
              const l=document.querySelector('#pv-home-bar .ce-pv');
              const e=document.querySelector('#pv-home-bar .ce-pv-grid');
              return getComputedStyle(l).backgroundColor!==getComputedStyle(e).backgroundColor;
            }""")
            page.get_by_role('button', name='Jour précédent').click()
            expect(page.locator('#pv-home-total')).to_have_text('2,2 kWh')
            expect(page.locator('#pv-home-bar .ce-unknown')).to_have_count(1)
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,2 kW')
            page.get_by_role('button', name='Jour précédent').click()
            expect(page.locator('#pv-home-total')).to_have_text('2,9 kWh')
            expect(page.locator('#pv-home-status')).to_contain_text('1,3 kWh sur les périodes couvertes')
            expect(page.locator('#pv-home-bar .ce-pv-local')).to_have_count(1)
            expect(page.locator('#pv-home-bar .ce-pv-grid')).to_have_count(1)
            expect(page.locator('#pv-home-bar .ce-segment')).to_have_count(4)
            page.get_by_role('button',name='Maintenant',exact=True).click()
            expect(page.locator('#pv-home-bar')).to_be_hidden()
            expect(page.locator('#pv-accueil-track')).to_be_visible()
            page.get_by_role('button',name='Par jour',exact=True).click()
            expect(page.locator('#pv-home-bar')).to_be_visible()
            expect(page.locator('#pv-home-total')).to_have_text('2,9 kWh')
            page.get_by_role('button', name='Jour précédent').click()
            expect(page.locator('#pv-home-total')).to_have_text('—')
            expect(page.locator('#pv-home-bar .ce-segment')).to_have_count(0)
            page.get_by_role('button', name='Aujourd’hui', exact=True).click()
            expect(page.locator('#pv-home-total')).to_have_text('8,6 kWh')
            page.get_by_role('link', name='Pilotage', exact=True).click()
            expect(page).to_have_url(base+'#pilotage')
            expect(page.locator('#home-boiler-temperature')).to_have_text('21 °C')
            expect(page.locator('#pilotage #washer-status')).to_have_text('En cours')
            expect(page.locator('#washer-selected')).to_have_text('Mixte')
            expect(page.locator('#washer-percent')).to_have_text('0 %')
            expect(page.locator('#lave-linge button')).to_have_count(0)
            fixture.washer_view.snapshot=lambda:{'status':'offline','connected':False}
            page.reload(wait_until='domcontentloaded')
            expect(page.locator('#washer-status')).to_have_text('Déconnecté')
            expect(page.locator('#washer-details')).to_be_hidden()
            page.get_by_role('link', name='Profil 48 h', exact=True).click()
            expect(page.locator('#profil')).to_have_attribute('open','')
            print(f'HTTP/Chromium {width}px : parcours, état, couleurs, archives, direct et commandes intactes')
        finally:
            chromium.close()
