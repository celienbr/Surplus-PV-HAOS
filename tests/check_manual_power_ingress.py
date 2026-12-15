"""#77: accepted boiler setpoints in the shipped mobile dashboard and Boiler iframe."""
import os
from playwright.sync_api import expect, sync_playwright
from test_dashboard_assets_http import ingress_fixture


def check(browser, base, diag):
    context = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True,
                                  has_touch=True, locale='fr-CH', service_workers='block')
    page = context.new_page()
    page.set_default_timeout(6500)
    frame = page.frame_locator('#boiler-frame')
    mode = page.locator('#home-boiler-mode')
    summary = page.locator('#home-boiler-power-value')
    slider = page.locator('#home-boiler-power')
    calc = page.locator('#calc-heat')
    quick = frame.locator('#boiler-quick-power')
    gauge = frame.locator('#power-track')
    error = frame.locator('#output-error')
    fresh = {'status': 'FRESH'}
    accepted = dict(mode='MANUEL_REEL', enabled=True, revision=1, token='fixture', manual_percent=0,
                    max_power_w=3200, thermal_ceiling_c=70, temperature_c=40, heat_requested=False,
                    boiler_temperature_diagnostic=fresh, dac={'communication': 'ACK'}, reason='MANUEL')
    offline = False
    refuse = False
    commands = []
    blocked = []

    def route_request(route):
        req = route.request
        if not req.url.startswith(base):
            blocked.append(req.url)
            return route.abort()
        path = req.url[len(base):].partition('?')[0]
        if path == 'api/output' and req.method == 'POST':
            cmd = req.post_data_json['command']
            commands.append(cmd)
            if cmd.get('action') == 'manual_target' and not refuse:
                assert cmd['revision'] == accepted['revision']
                accepted.update(target_c=cmd['target_c'],revision=accepted['revision']+1)
                return route.fulfill(json=accepted)
            if refuse or cmd != {'action': 'manual', 'percent': 25}:
                return route.fulfill(status=409, json={'error': 'Réglage refusé (double)'})
            accepted.update(manual_percent=25, heat_requested=True, revision=accepted['revision']+1)
            return route.fulfill(json=accepted)
        if req.method != 'GET':
            blocked.append(req.method + ' ' + path)
            return route.abort()
        if path in ('api/status', 'api/output'):
            if offline:
                return route.fulfill(status=503, json={'error': 'Panne simulée'})
            if path == 'api/output':
                return route.fulfill(json=accepted)
            return route.fulfill(json=dict(diag.snapshot(), output_control=accepted,
                                           boiler_temperature_diagnostic=accepted['boiler_temperature_diagnostic']))
        return route.continue_()  # only the read-only loopback Ingress fixture

    def refresh(**changes):
        accepted.update(changes, revision=accepted['revision']+1)
        page.evaluate('window.surplusRefreshDashboard()')

    def manual(percent, watts):
        # Match the independent expected W values using French-Swiss formatting.
        text = page.evaluate("n => n.toLocaleString('fr-CH') + ' W'", watts)
        expect(mode).to_have_text('MANUEL')
        expect(summary).to_have_text(f'{percent} % DAC · {text} estimés')
        expect(calc).to_have_text(text)
        expect(page.locator('#calc-heat-state')).to_have_text(f'Consigne nominale estimée · {percent} % DAC')
        expect(quick).to_have_text(f'{percent} % DAC')
        expect(frame.locator('#manual-percent')).to_have_text(f'{percent} %')
        expect(gauge).to_have_attribute('aria-valuenow', str(percent))
        expect(frame.locator('#power-detail')).to_contain_text('état physique non vérifié')

    def unknown():
        for value in (summary, calc, quick):
            expect(value).to_have_text('—')
        expect(gauge).to_have_attribute('aria-valuetext', 'Indisponible')
        assert gauge.get_attribute('aria-valuenow') is None

    context.route('**/*', route_request)
    try:
        page.goto(base+'#pilotage')
        expect(summary).to_be_visible()
        expect(page.locator('html')).to_have_attribute('data-view-mode','normal')
        page.locator('#manual-link').click()
        target = frame.locator('#manual-target')
        apply = frame.locator('#manual-apply-target')
        expect(apply).to_be_visible()
        target.fill('56')
        page.wait_for_timeout(1300)  # allow one output poll
        expect(target).to_have_value('56')
        assert not commands
        apply.click()
        expect(frame.locator('#manual-target-result')).to_contain_text('56 °C')
        refuse = True
        target.fill('54')
        apply.click()
        expect(error).to_be_visible()
        expect(error).to_contain_text('Réglage refusé')
        expect(target).to_have_value('54')
        assert [c['action'] for c in commands] == ['manual_target','manual_target']
        page.locator('#close-drawer').click()
        commands.clear()
        refuse = False
        page.locator('.bottom [href="#systeme"]').click()
        page.locator('#diagnostic-switch').click()
        page.locator('a[href="#sorties"]').click()
        expect(calc).to_be_visible()
        page.locator('#close-drawer').click()
        page.locator('.bottom [href="#pilotage"]').click()
        page.locator('a[href="#output-panel"]').click()
        expect(gauge).to_be_visible()
        page.locator('#close-drawer').click()
        manual(0, 0)
        refresh(manual_percent=24, heat_requested=True)
        expect(slider).to_have_value('24')
        slider.press('ArrowRight')
        manual(25, 800)
        for percent, watts in ((50, 1600), (75, 2400), (100, 3200)):
            refresh(manual_percent=percent)
            manual(percent, watts)
        page.reload()
        page.locator('.bottom [href="#systeme"]').click()
        page.locator('#diagnostic-switch').click()
        page.locator('a[href="#sorties"]').click()
        expect(calc).to_be_visible()
        page.locator('#close-drawer').click()
        page.locator('.bottom [href="#pilotage"]').click()
        manual(100, 3200)
        refresh(max_power_w=4800, manual_percent=75)
        manual(75, 3600)
        refuse = True
        slider.press('ArrowRight')
        expect(page.locator('#home-boiler-command-result')).to_contain_text('Réglage refusé')
        manual(75, 3600)
        expect(slider).to_have_value('75')

        refresh(enabled=False, heat_requested=False, reason='MANUEL en attente de consigne')
        unknown()
        expect(page.locator('#calc-heat-state')).to_contain_text('non confirmée')
        refresh(mode='AUTO', manual_percent=0, reason='Protection thermique ; retour ARRÊT')
        expect(mode).to_have_text('ARRÊT')
        for value in (summary, calc, quick):
            expect(value).to_have_text('0 W')
        expect(gauge).to_have_attribute('aria-valuenow', '0')
        expect(frame.locator('#output-state')).to_contain_text('Protection thermique')
        refresh(error='Défaut I²C simulé', dac_recovery={'pending': True})
        unknown()
        expect(error).to_contain_text('Défaut I²C')
        refresh(error=None, dac_recovery={'pending': False}, startup_pending=True, requested_mode='MANUEL',
                saved_manual_percent=75, reason='Reprise suspendue : température non validée')
        unknown()
        expect(mode).to_have_text('Reprise en attente')
        expect(frame.locator('#manual-percent')).to_have_text('75 %')
        expect(page.locator('#calc-heat-state')).to_contain_text('Reprise suspendue')
        expect(frame.locator('#boiler-brief')).to_contain_text('non confirmée')

        refresh(mode='AUTO_REEL', requested_mode='AUTO', startup_pending=False, enabled=True,
                heat_requested=True, auto_requested_power_w=960, reason='AUTO')
        expect(mode).to_have_text('AUTO')
        for value in (summary, calc, quick):
            expect(value).to_have_text('960 W')
        expect(gauge).to_have_attribute('aria-valuenow', '20')
        offline = True
        refresh()
        unknown()
        expect(error).to_contain_text('Communication perdue')
        expect(page.locator('#calc-heat-state')).to_contain_text('connexion perdue')
        offline = False
        refresh(mode='MANUEL_REEL', requested_mode='MANUEL', manual_percent=50, reason='MANUEL')
        manual(50, 2400)
        expect(error).to_be_empty()
        assert commands == [{'action': 'manual', 'percent': n} for n in (25, 76)], commands
        assert not blocked, blocked
        print('390 px · cinq points, deux plafonds, curseur accepté/refusé, reprise suspendue, '
              'thermique, I²C, AUTO/ARRÊT et panne/rétablissement API : OK')
    finally:
        context.close()


if __name__ == '__main__':
    with ingress_fixture() as (base, diag), sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get('SPV_CHROMIUM'))
        check(browser, base, diag)
        browser.close()
