from playwright.sync_api import sync_playwright
import threading, os, time, cv2, tempfile
import uvicorn
from pathlib import Path

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp.name) / "smoke.db")
os.environ["NEXUS_STREAMS"] = "{}"
from server import app, db

host = "http://127.0.0.1:8764"
server = uvicorn.Server(
    uvicorn.Config(app, host="127.0.0.1", port=8764, log_level="error")
)
threading.Thread(target=server.run, daemon=True).start()
for _ in range(100):
    if server.started:
        break
    time.sleep(0.05)
assert server.started
clip = str(Path(tmp.name) / "people.webm")
out = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"VP80"), 10, (480, 640))
img = cv2.resize(cv2.imread("test-bus.jpg"), (480, 640))
for _ in range(90):
    out.write(img)
out.release()
with sync_playwright() as p:
    browser = p.chromium.launch(args=["--enable-unsafe-swiftshader"])
    page = browser.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(host)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def fill(name, v):
        page.locator("[name=" + name + "]").fill(v)

    try:
        click("Explore simulation →")
        page.locator(".twin canvas").wait_for()
        page.wait_for_timeout(1300)
        if os.getenv("NEXUS_SCREENSHOTS"):
            Path("docs").mkdir(exist_ok=True)
            page.screenshot(path="docs/overview.png", full_page=True)
        click("Exit")
        click("Create account")
        fill("name", "tester")
        fill("password", "test-only-password")
        click("Register")
        click("Add first camera")
        fill("name", "Entry")
        fill("warn", "1")
        fill("danger", "2")
        click("Save camera")
        page.locator("input[accept='video/*']").set_input_files(clip)
        page.get_by_text("Critical", exact=True).first.wait_for()
        click("Assistant")
        fill("q", "how many people?")
        click("Ask")
        page.get_by_text("3 people across", exact=False).wait_for()
        click("Analytics")
        with page.expect_response("**/api/history/*?hours=24") as history:
            page.get_by_label("History range").select_option("24")
        assert sum(history.value.json()["heat"]) >= 3
        with page.expect_download() as download:
            page.get_by_text("Last 7 days", exact=False).click()
        assert "Entry" in download.value.path().read_text()
        click("Alerts")
        page.get_by_role("button", name="Review", exact=True).first.click()
        page.get_by_text("Reviewed", exact=True).first.wait_for()
        click("Settings")
        page.locator("input[accept='.txt,.md']").set_input_files(
            {
                "name": "manual.md",
                "mimeType": "text/markdown",
                "buffer": b"Umbrellas belong in the green cabinet.",
            }
        )
        page.wait_for_function("document.querySelector('textarea').value.length>10")
        click("Index document")
        page.get_by_text("Document indexed").wait_for()
        click("Assistant")
        fill("q", "Where are umbrellas?")
        click("Ask")
        page.get_by_text("green cabinet", exact=False).wait_for()
        click("Overview")
        page.locator(".twin canvas").wait_for()
        page.wait_for_timeout(1700)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=390")
        click("tester")
        page.get_by_text("Sign in", exact=True).wait_for()
        fill("name", "tester")
        fill("password", "test-only-password")
        click("Sign in")
        click("Settings")
        click("Edit")
        fill("building", "West")
        fill("floor", "2")
        click("Save camera")
        page.get_by_text("West · Floor 2", exact=True).wait_for()
        page.locator("input[accept='video/webm,video/mp4,video/quicktime,.avi,.mkv']").set_input_files(clip)
        page.get_by_text("Stop recording playback", exact=True).wait_for()
        click("Overview")
        page.get_by_text("Critical", exact=True).first.wait_for()
        click("Cameras")
        click("Stop recording playback")
        page.get_by_text("Stop recording playback", exact=True).wait_for(
            state="detached"
        )
        click("Settings")
        page.once("dialog", lambda d: d.accept())
        click("Remove")
        page.get_by_role("button", name="Remove").wait_for(state="detached")
        assert not errors, errors
        print("Browser pipeline passed")
    finally:
        print(
            page.locator("body").inner_text()[:450].encode("ascii", "replace"), errors
        )
        browser.close()
        server.should_exit = True
        db.dispose()

