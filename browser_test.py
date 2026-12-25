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
        click("Create account")
        fill("name", "tester")
        fill("password", "test-only-password")
        click("Register")
        click("Add first camera")
        fill("name", "Entry")
        fill("warn", "1")
        fill("danger", "2")
        click("Save camera")
        page.locator("input[type=file]").set_input_files(clip)
        page.get_by_text("Critical", exact=True).first.wait_for()
        click("Assistant")
        fill("q", "how many people?")
        click("Ask")
        page.get_by_text("3 people across", exact=False).wait_for()
        click("Overview")
        page.locator(".twin canvas").wait_for()
        page.wait_for_timeout(1700)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=390")
        assert not errors, errors
        print("Browser pipeline passed")
    finally:
        print(
            page.locator("body").inner_text()[:450].encode("ascii", "replace"), errors
        )
        browser.close()
        server.should_exit = True
        db.dispose()
