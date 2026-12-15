"""Packaged dashboard through the real HTTP handler and read-only synthetic archives."""
import os
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from test_dashboard_assets_http import ingress_fixture

TODAY = '2026-12-05'
OLDER = '2026-12-04'
SITE_DAY = '2026-12-03'
INDEX_DAY = '2026-12-02'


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
        if day == INDEX_DAY:
            day_snapshot = archive(day,4.,split=False)
            day_snapshot['data']['counter_pv'] = dict(seconds=28805, through=day+'T07:00:05+00:00',
                boiler_kwh=1.,other_kwh=.5,unknown_kwh=1.5,export_kwh=1.,import_kwh=2.,production_kwh=4.)
        return route.fulfill(json={'day': day, 'snapshot': day_snapshot})
    return route.continue_()


with ingress_fixture() as (base, fixture), sync_playwright() as playwright:
    for width in (360, 390):
        fixture.pv_w, fixture.meter_w, fixture.alarm = 3200, -800, True
        fixture.washer_view = SimpleNamespace(snapshot=lambda: {
          'status':'online', 'connected':True, 'operation':'run', 'selected':'laundry_care_washer_program_mix',
          'active':'Mixte', 'power':True, 'progress':0, 'finish':TODAY+'T15:00:00+00:00', 'reported_duration_s':13560,
        })
        chromium = playwright.chromium.launch(executable_path=os.getenv('SPV_CHROMIUM'),
            args=['--no-sandbox', '--disable-dev-shm-usage', '--single-process', '--no-zygote'])
        try:
            page = chromium.new_page(viewport={'width': width, 'height': 800}, timezone_id='Europe/Zurich')
            page.route('**/*', lambda route: request(route, base))
            page.goto(base, wait_until='domcontentloaded')
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,20 kW')
            expect(page.locator('#pv-accueil-export')).to_have_text('0,80 kW')
            expect(page.locator('#application-health-state')).to_have_text('ALARME')
            expect(page.locator('#application-health-state')).to_be_visible()
            expect(page.locator('#accueil')).to_be_visible()
            expect(page.locator('#pilotage')).to_be_hidden()
            page.locator('.bottom [href="#systeme"]').click()
            expect(page.locator('#systeme #health-version')).to_have_text('Surplus PV · fixture')
            expect(page.locator('#systeme #health-version')).to_be_visible()
            page.locator('.bottom [href="#accueil"]').click()
            expect(page.locator('#pilotage #energy-day')).to_have_count(0)
            expect(page.locator('#pilotage #pv-home-bar')).to_have_count(0)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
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
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,20 kW')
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
            expect(page.locator('#pv-home-total')).to_have_text('4,0 kWh')
            expect(page.locator('#pv-home-status')).to_contain_text('Index réseau')
            expect(page.locator('#pv-home-status')).to_contain_text('08:00:05')
            expect(page.locator('#pv-home-self')).to_contain_text('3,0 kWh')
            expect(page.locator('#pv-home-bar .ce-segment')).to_have_count(4)
            expect(page.locator('#pv-home-legend')).not_to_contain_text('Import')
            expect(page.locator('#pv-home-note')).to_be_hidden()
            page.get_by_role('button', name='Jour précédent').click()
            expect(page.locator('#pv-home-total')).to_have_text('—')
            expect(page.locator('#pv-home-bar .ce-segment')).to_have_count(0)
            page.get_by_role('button', name='Aujourd’hui', exact=True).click()
            expect(page.locator('#pv-home-total')).to_have_text('8,6 kWh')
            page.get_by_role('link', name='Maison', exact=True).click()
            expect(page).to_have_url(base+'#pilotage')
            expect(page.locator('#home-boiler-temperature')).to_have_text('21 °C')
            page.locator('#washer-link').click()
            expect(page.locator('#washer-status')).to_have_text('En cours')
            expect(page.locator('#washer-selected')).to_have_text('Mixte')
            expect(page.locator('#washer-duration')).to_contain_text('3 h 46 min')
            expect(page.locator('#washer-duration')).to_contain_text('à vérifier')
            expect(page.locator('#washer-details')).to_be_hidden()
            expect(page.locator('#washer-duration-source')).to_be_hidden()
            page.clock.set_fixed_time("2026-12-05T12:00:00+01:00")
            page.locator('#washer-finish-day').fill('2026-12-05')
            page.locator('#washer-finish-time').fill('18:00')
            expect(page.locator('#washer-deadline')).to_have_text('—')
            page.locator('#washer-minutes').fill('226')
            expect(page.locator('#washer-deadline')).to_contain_text('13:59')
            expect(page.locator('#washer-plan-note')).to_contain_text('appoint réseau')
            page.locator('#close-drawer').click()
            page.locator('.bottom [href="#systeme"]').click()
            page.locator('#diagnostic-switch').click()
            page.locator('.bottom [href="#pilotage"]').click()
            page.locator('#washer-link').click()
            expect(page.locator('#washer-duration-source')).to_be_visible()
            expect(page.locator('#washer-percent')).to_have_text('0 %')
            page.locator('#close-drawer').click()
            page.locator('.bottom [href="#systeme"]').click()
            page.locator('#diagnostic-switch').click()
            page.locator('.bottom [href="#pilotage"]').click()
            expect(page.locator('#lave-linge button')).to_have_count(0)
            fixture.washer_view.snapshot=lambda:{'status':'offline','connected':False}
            page.reload(wait_until='domcontentloaded')
            expect(page.locator('#washer-status')).to_have_text('Déconnecté')
            expect(page.locator('#washer-details')).to_be_hidden()
            page.get_by_role('link', name='Courbes', exact=True).click()
            expect(page.locator('#profil')).to_have_attribute('open','')
            # Real dashboard over the same Ingress handler, with the field values.
            terrain = {'production_kwh':1.1, 'production_through':'2026-12-09T14:50:00Z',
                'boiler_total':{'kwh':6.7,'seconds':10000,'elapsed_seconds':57000,
                    'status':'ACK_EXPIRED','source_seconds':{'estimated':10000},
                    'through':'2026-12-09T14:41:35Z'},
                'boiler_attribution':{'subset_of_boiler_total':True,'seconds':540,
                    'total_kwh':.014,'boiler_kwh':.014,'grid_kwh':0,'unknown_kwh':0,
                    'other_kwh':.030,'export_kwh':.018,'through':'2026-12-09T14:41:35Z'}}
            page.route(base+'api/comfort-energy', lambda route: route.fulfill(json={
                'local_day':TODAY,'energy_snapshot':{'day':TODAY,'captured_at':TODAY+'T15:48:00Z','data':terrain}}))
            page.goto(base, wait_until='domcontentloaded')
            expect(page.locator('#pv-home-total')).to_have_text('1,1 kWh')
            expect(page.locator('#pv-home-status')).to_contain_text('Bilan partiel : 62 Wh')
            expect(page.locator('#ce-provided')).to_contain_text('6,7 kWh')
            expect(page.locator('#ce-status')).to_contain_text('import attribué uniquement sur cette période')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            print(f'HTTP/Chromium {width}px : parcours, état, couleurs, archives, direct et commandes intactes')
        finally:
            chromium.close()
