"""Packaged product, real HTTP, and a read-only synthetic measurement source."""
import os
import re
from playwright.sync_api import sync_playwright, expect
from test_dashboard_assets_http import ingress_fixture

with ingress_fixture() as (base, fixture), sync_playwright() as playwright:
    for width in (360, 390):
        fixture.pv_w,fixture.meter_w,fixture.alarm=3200,-800,False
        chromium=playwright.chromium.launch(executable_path=os.getenv('SPV_CHROMIUM'),
            args=['--no-sandbox','--disable-dev-shm-usage','--single-process','--no-zygote'])
        try:
            page=chromium.new_page(viewport={'width':width,'height':800})
            page.route('**/*',lambda route: route.continue_()
                if route.request.url.startswith(base) and route.request.method=='GET' else route.abort())

            def load():
                with page.expect_response(lambda r: r.url.endswith('/api/energy?period=day')) as energy:
                    page.goto(base,wait_until='domcontentloaded')
                assert energy.value.status==200

            load()
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,2 kW')
            expect(page.locator('#pv-accueil-today')).to_have_text('9,4 kWh')
            expect(page.locator('#pv-accueil-local')).to_have_text('2,4 kW')
            expect(page.locator('#pv-accueil-export')).to_have_text('800 W')
            expect(page.locator('#pv-accueil-share')).to_contain_text('75 %')
            expect(page.locator('#pv-accueil-unallocated')).to_have_text('2,4 kW')
            expect(page.locator('#accueil a')).to_have_count(0)
            expect(page.locator('#home-boiler-temperature')).to_be_hidden()
            assert page.locator('#accueil').evaluate('(el) => el.scrollWidth <= el.clientWidth')
            page.get_by_role('link',name='Pilotage',exact=True).click()
            expect(page.locator('#home-boiler-temperature')).to_have_text('21 °C')
            expect(page.locator('#energy-day')).to_be_visible()
            expect(page.locator('#boiler-frame')).to_be_attached()
            expect(page.locator('#accueil')).to_be_hidden()
            page.get_by_role('link',name='Entrée',exact=True).click()
            expect(page.locator('#grid-headline')).to_have_text(re.compile(r'^[-−]\s*800 W$'))
            page.get_by_role('link',name='Profil 48 h',exact=True).click()
            expect(page.locator('#profil')).to_have_attribute('open','')
            page.get_by_role('link',name='Accueil',exact=True).click()
            expect(page.locator('#accueil')).to_be_visible()
            fixture.meter_w,fixture.alarm=None,True
            load()
            expect(page.locator('#pv-accueil-pv')).to_have_text('3,2 kW')
            expect(page.locator('#pv-accueil-local')).to_have_text('Indisponible')
            expect(page.locator('#pv-accueil-remainder')).to_be_hidden()
            expect(page.locator('#pv-accueil-alert')).to_be_visible()
            fixture.pv_w,fixture.meter_w=0,0
            load()
            expect(page.locator('#pv-accueil-pv')).to_have_text('0 W')
            expect(page.locator('#pv-accueil-share')).to_have_text('Pas de production en cours.')
            print(f'Accueil, répartition, navigation et alarme, HTTP/Chromium {width}px : OK')
        finally:
            chromium.close()
