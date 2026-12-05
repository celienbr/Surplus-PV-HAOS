"""Open the packaged UI via the real handler, using a local read-only Ingress fixture."""
import os
import re
import sys

from playwright.sync_api import sync_playwright, expect

from test_dashboard_assets_http import ingress_fixture


def main():
    with ingress_fixture() as (base, fixture), sync_playwright() as playwright:
        for width in (360, 390):
            chromium = playwright.chromium.launch(
                executable_path=os.environ.get("SPV_CHROMIUM"),
                args=["--no-sandbox", "--disable-dev-shm-usage", "--single-process", "--no-zygote"],
            )
            try:
                fixture.meter_w, fixture.temperature = 2116, 21
                page = chromium.new_page(viewport={"width": width, "height": 800})
                # All assets and dashboard status are served over real local HTTP.
                page.route("**/*", lambda route: route.continue_()
                           if route.request.url.startswith(base) and route.request.method == "GET"
                           else route.abort())
                with page.expect_response(lambda response: response.url.endswith("/home-summary.js")) as asset:
                    page.goto(base, wait_until="domcontentloaded")
                assert asset.value.status == 200
                expect(page.locator("#home-summary-gridTitle")).to_have_text("Import réseau")
                expect(page.locator("#home-summary-gridValue")).to_have_text("2,12 kW")
                expect(page.locator("#home-summary-temperature")).to_have_text("21 °C")
                expect(page.locator("#home-summary-comfort")).to_have_text("55 °C")
                expect(page.locator("#grid-headline")).to_have_text(re.compile(r"^2\s*116 W$"))
                expect(page.locator("#boiler-headline")).to_have_text("21 °C")
                # Startup pending must not turn into a confirmed heating power.
                expect(page.locator("#home-summary-boilerValue")).to_have_text("—")
                fixture.meter_w, fixture.temperature = None, None
                page.evaluate("window.surplusRefreshDashboard()")
                expect(page.locator("#home-summary-gridValue")).to_have_text("Indisponible")
                expect(page.locator("#home-summary-temperature")).to_have_text("—")
                expect(page.locator("#home-summary-comfort")).to_have_text("55 °C")
                page.close()
                print(f"Ingress HTTP, Chromium {width}px : OK")
            finally:
                chromium.close()


if __name__ == "__main__":
    sys.exit(main())
