"""Exercise the private PostgreSQL/RTSP stack in Chromium using stack_test's fixture account."""

from pathlib import Path
from playwright.sync_api import sync_playwright
import os

with sync_playwright() as p:
    browser = p.chromium.launch(args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:8173")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    page.locator("input[name=name]").fill("stack_test")
    page.locator("input[name=password]").fill(Path(".env.verify-user").read_text())
    click("Sign in")
    page.get_by_text("Critical", exact=True).first.wait_for()
    page.locator(".filters select").nth(0).select_option("Atrium")
    page.locator(".filters select").nth(1).select_option("1")
    click("Digital twin")
    page.locator(".twin canvas").wait_for()
    click("Reset view")
    click("Cameras")
    page.get_by_text("1 vehicles", exact=False).first.wait_for()
    click("Calibrate floor")
    canvas=page.locator("canvas.feed")
    for x,y in [(0.1,0.1),(0.9,0.1),(0.9,0.9),(0.1,0.9)]:
        b=canvas.bounding_box()
        canvas.click(position={"x":x*b["width"],"y":y*b["height"]})
    click("Save mapping")
    page.get_by_text("Floor mapping saved").wait_for()
    click("Remove mapping")
    page.get_by_text("Floor mapping removed").wait_for()
    click("Analytics")
    with page.expect_download(timeout=150000) as pdf:
        page.get_by_text("AI briefing PDF",exact=True).click()
    assert pdf.value.path().read_bytes().startswith(b"%PDF")
    assert "High episodes" in page.locator("body").inner_text()
    page.get_by_label("History range").select_option("24")
    page.get_by_text("Highest hourly average", exact=False).wait_for()
    assert "Mean occupancy" in page.locator("body").inner_text()
    assert page.locator(".heat div").count() == 96
    click("Alerts")
    page.get_by_text("Signal lost", exact=False).first.wait_for()
    click("Assistant")
    page.locator('input[name="q"]').fill("How many people are in Atrium?")
    click("Ask")
    page.get_by_text("3 people across", exact=False).wait_for()
    if os.getenv("TEST_MODELS"):
        page.locator('input[name="q"]').fill("Give me a daily brief")
        click("Ask")
        page.get_by_text("Observed data", exact=False).wait_for(timeout=150000)
        page.locator('input[name="q"]').fill(
            "What does facility policy say about umbrellas?"
        )
        click("Ask")
        page.get_by_text("cobalt", exact=False).wait_for(timeout=150000)
    click("stack_test")
    page.get_by_text("Sign in", exact=True).wait_for()
    assert not errors, errors
    browser.close()
    print("Container browser test passed")

