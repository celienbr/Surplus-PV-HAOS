"""Regression of independent live grid and manual acknowledgement on HAOS.
All HTTP operations are local fixture reads or intercepted browser requests."""
import os
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright, expect
from test_dashboard_assets_http import ingress_fixture

def check(browser, base, diag, theme):
    ctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True,
                              has_touch=True, locale='fr-CH', color_scheme=theme)
    page = ctx.new_page()
    page.set_default_timeout(3500)
    original = diag.snapshot
    grid = dict(meter_w=2355, measurement_coverage='ONE_RECENT', communication_healthy=True)
    diag.pv_w = None
    status = dict(mode='MANUEL_REEL', requested_mode='MANUEL', enabled=True, manual_percent=24,
                  revision=10,i2c_writes=20, requested_ma=7.84, max_power_w=3200,
                  last_i2c={'result':'ACK','end_ns':100},last_ack_age_s=0.1,
                  dac={'driver':'gp8600','ready':True,'communication':'ACK','last_acknowledged_ma':7.84})
    temp = {'status':'FRESH'}
    channels = [(2.355,3),(0,70)]
    offline = False
    session = 'fixture'
    action = 'ack'
    commands=[]
    def state():
        now=datetime.now(timezone.utc)
        def sensor(kw, age):
            return dict(kw=kw,health='FRESH' if age<60 else 'STALE',
                        reported_at=(now-timedelta(seconds=age)).isoformat())
        return dict({**original(), **grid}, sensors={'pi':sensor(*channels[0]),'po':sensor(*channels[1])},
                    output_control=status, weather_toggle_token=session,
                    boiler_temperature_diagnostic=temp,
                    application_health={'state':'ALARME','alarms':[
                       {'id':'A006','name':'Prévisions solaires','state':'DEFAUT','description':'Double'}]})
    def route(r):
        req=r.request
        assert req.url.startswith(base),req.url
        path=req.url[len(base):].partition('?')[0]
        if path=='api/status':
            return r.fulfill(status=503) if offline else r.fulfill(json=state())
        if req.method=='POST':
            nonlocal session
            cmd=req.post_data_json['command'];commands.append(cmd)
            assert cmd=={'action':'manual','percent':25},cmd
            if action=='refuse': return r.fulfill(status=400,json={'error':'Refus simulé'})
            if action=='stop': status.update(mode='AUTO',enabled=False,revision=11)
            elif action in ('ack','extra-write','wrong-current','new-session'):
                status.update(manual_percent=25,requested_ma=8,revision=11,i2c_writes=21,
                              last_i2c={'result':'ACK','end_ns':200},last_ack_age_s=0,
                              dac=dict(status['dac'],last_acknowledged_ma=8))
                if action=='extra-write':status.update(i2c_writes=22)
                if action=='wrong-current':status.update(dac=dict(status['dac'],last_acknowledged_ma=7.84))
                if action=='new-session':session='new-fixture'
            elif action=='fault':
                status.update(error='I²C',dac_recovery={'pending':True})
            elif action=='late':
                page.clock.fast_forward(13000)
            elif action=='old':
                status.update(manual_percent=25,requested_ma=8)
            return r.fulfill(json={'ok':True})
        return r.continue_()
    ctx.route('**/*',route)
    try:
        page.clock.install()
        page.goto(base)
        f=page.locator
        def refresh(): page.evaluate('window.surplusRefreshDashboard()')
        if os.getenv('SPV_126_CASE')!='dac':
            f('#pv-view-live').click()
            expect(f('#pv-accueil-import')).to_have_text('2,355 kW')
            expect(f('#pv-accueil-export')).to_have_text('Indisponible')
            expect(f('#pv-accueil-local')).to_have_text('Indisponible')
            channels[:]=[(0,70),(.8,3)]
            grid.update(meter_w=-800);refresh()
            expect(f('#pv-accueil-export')).to_have_text('0,80 kW')
            expect(f('#pv-accueil-import')).to_have_text('Indisponible')
            channels[:]=[(0,3),(.8,3)]
            grid.update(measurement_coverage='TWO_RECENT',meter_w=-800);refresh()
            expect(f('#pv-accueil-export')).to_have_text('0,80 kW')
            expect(f('#pv-accueil-import')).to_have_text('0,00 kW')
            channels[:]=[(0,3),(0,70)]
            grid.update(measurement_coverage='ONE_RECENT',meter_w=0);refresh()
            expect(f('#pv-accueil-import')).to_have_text('0,00 kW')
            expect(f('#pv-accueil-export')).to_have_text('Indisponible')
            channels[:]=[(0,70),(0,3)];refresh()
            expect(f('#pv-accueil-export')).to_have_text('0,00 kW')
            expect(f('#pv-accueil-import')).to_have_text('Indisponible')
            grid.update(meter_age_s=61);refresh()
            expect(f('#pv-accueil-export')).to_have_text('Indisponible')
            grid.update(meter_age_s=3,meter_w=None);refresh()
            expect(f('#pv-accueil-export')).to_have_text('Indisponible')
        if os.getenv('SPV_126_CASE')=='grid': return
        f('.bottom [href="#pilotage"]').click()
        slider=f('#home-boiler-power'); result=f('#home-boiler-command-result')
        initial=dict(status)
        def baseline():
            status.clear();status.update(initial);refresh()
            expect(slider).to_have_value('24')
        def apply():
            slider.press('ArrowRight')
        apply()
        expect(result).to_contain_text('DAC acquitté')
        expect(result).to_contain_text('chauffe non vérifiée')
        expect(f('#application-health-state')).to_contain_text('A006')
        expect(f('#application-action')).to_contain_text('A006')
        status['last_ack_age_s']=61;refresh()
        expect(result).not_to_contain_text('DAC acquitté')
        baseline();action='old';apply()
        expect(result).to_contain_text('acquittement DAC non confirmé')
        for action in ('extra-write','wrong-current'):
            baseline();apply()
            expect(result).to_contain_text('acquittement DAC non confirmé')
        baseline();action='new-session';apply()
        expect(result).to_contain_text('Session modifiée')
        baseline();action='refuse';apply()
        expect(result).to_contain_text('Refus simulé')
        baseline();action='fault';apply()
        expect(result).to_contain_text('Défaut actif')
        baseline();action='late';apply()
        expect(result).to_contain_text('Réponse tardive')
        baseline();action='stop';apply()
        expect(result).to_contain_text('ARRÊT')
        offline=True;refresh()
        expect(result).to_contain_text('Communication indisponible')
        assert len(commands)==9
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        print(theme,'#126: grid and DAC display OK')
    finally:
        ctx.close()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('SPV_CHROMIUM','/usr/bin/chromium'))
    with ingress_fixture() as (base,diag):
        for theme in ('dark','light'): check(browser,base,diag,theme)
    browser.close()
