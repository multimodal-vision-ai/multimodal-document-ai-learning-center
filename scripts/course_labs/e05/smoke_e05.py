"""Browser smoke test for the static E05 DEV app. No local model inference."""
from __future__ import annotations
import functools
import http.server
import os
import sys
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]).resolve()
assert (root / "index.html").is_file(), root
server = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root.parent))
)
threading.Thread(target=server.serve_forever, daemon=True).start()
errors: list[str] = []
try:
    with sync_playwright() as p:
        exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        if not exe and Path("/usr/bin/chromium").is_file():
            exe = "/usr/bin/chromium"
        browser = p.chromium.launch(headless=True, executable_path=exe, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
        base = f"http://127.0.0.1:{server.server_port}/{root.name}"
        response = page.goto(base + "/index.html", wait_until="networkidle", timeout=30000)
        assert response and response.ok, "E05 index did not load"
        page.wait_for_function(
            "document.querySelector('#initStatus')?.textContent.includes('真实教学数据已加载')",
            timeout=30000,
        )
        for image in page.locator("img").all():
            image.scroll_into_view_if_needed()
            image.evaluate("(el) => el.decode()")
            assert image.evaluate("(el) => el.complete && el.naturalWidth > 0"), "lesson image failed"
        for rel in [
            "downloads/E05_Visual_Transformer_Exploration.ipynb",
            "downloads/E05_Notebook_Package.zip",
            "downloads/E05_teacher_guide.pdf",
        ]:
            r = page.request.get(base + "/" + rel)
            assert r.ok and len(r.body()) > 1000, f"download failed: {rel}"

        page.locator("nav [data-tab='interactive']").click()
        page.locator("#patch").select_option("8")
        assert "784" in page.locator("#patchStats").inner_text(), "Patch Size 8 did not produce 784 tokens"
        page.locator("#patch").select_option("32")
        assert "49" in page.locator("#patchStats").inner_text(), "Patch Size 32 did not produce 49 tokens"
        page.wait_for_function("document.querySelector('#vitStats')?.textContent.includes('权重之和')", timeout=20000)
        before = page.locator("#vitStats").inner_text()
        page.locator("#temperature").evaluate(
            "e => {e.value='0.50'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        page.wait_for_function("(old) => document.querySelector('#vitStats')?.innerText !== old", arg=before, timeout=20000)
        after = page.locator("#vitStats").inner_text()
        assert before != after, "Softmax temperature produced no visible change"
        page.locator("#detrQ").evaluate(
            "e => {e.value='37'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        assert "Q37" in page.locator("#detrStats").inner_text(), "Object Query selection did not update"
        page.locator("#detrLayer").select_option("0")
        page.wait_for_function("document.querySelector('#crossStats')?.textContent.includes('第1层')", timeout=20000)
        assert "第1层" in page.locator("#crossStats").inner_text(), "Decoder layer selection did not update"
        page.locator("#cropPreset").select_option("wide")
        wide_stats = page.locator("#cropStats").inner_text()
        page.locator("#cropPreset").select_option("close")
        close_stats = page.locator("#cropStats").inner_text()
        assert wide_stats != close_stats, "Crop presets did not change the input geometry"
        page.locator("#compareModel").select_option("yolo26s")
        assert "yolo26s" in page.locator("#compareYInfo").inner_text(), "YOLO26s historical comparison missing"
        assert not errors, "browser errors: " + " | ".join(errors)
        print("E05 Chromium static and interaction smoke: PASS")
        browser.close()
finally:
    server.shutdown()
