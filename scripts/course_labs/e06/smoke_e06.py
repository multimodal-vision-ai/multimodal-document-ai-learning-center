#!/usr/bin/env python3
"""Real Chromium smoke test for the E06 V1.2 student page and interactions."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

if len(sys.argv) != 2:
    raise SystemExit("Usage: smoke_e06.py <site/resources/course-labs/intelligent-perception/e06-app>")
app = Path(sys.argv[1]).resolve()
if not (app / "index.html").is_file():
    raise SystemExit(f"E06 app directory not found: {app}")
site = app.parents[3]

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
server = subprocess.Popen(
    [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(site)],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
base = f"http://127.0.0.1:{port}/resources/course-labs/intelligent-perception"
try:
    time.sleep(1)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        page.goto(f"{base}/e06-app/index.html", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_function(
            'document.getElementById("notebook-status")?.textContent.includes("37 个单元格")',
            timeout=45000,
        )
        status = page.locator("#notebook-status").inner_text()
        assert "20 个 Markdown" in status and "17 个 Python" in status and "16 个代码单元格含输出" in status, status
        assert page.locator(".nb-markdown-cell").count() == 20
        assert page.locator(".nb-code-cell").count() == 17
        assert page.locator("details.code-cell[open]").count() == 0, "Python source must be collapsed by default"
        page.locator(".output img").evaluate_all("images => images.forEach(image => { image.loading = 'eager'; })")
        page.wait_for_function(
            'Array.from(document.querySelectorAll(".output img")).filter(i => i.complete && i.naturalWidth > 100).length === 6',
            timeout=45000,
        )
        assert page.locator(".output img").count() == 6
        assert page.locator(".nb-md table").count() >= 5, "Notebook Markdown tables did not render"
        assert "独立测试成功率" in page.locator("#mode-study").inner_text()
        assert "E04 的检测框和测距 CSV 没有直接接入 PPO" in page.locator("#mode-study").inner_text()
        assert "PPT 中的 100/500 epoch 教学示例" in page.locator("#mode-study").inner_text()
        risk_event = page.locator("#risk-monitor-frame")
        assert risk_event.count() == 1
        assert "CRITICAL" in risk_event.inner_text()

        page.locator("#toggle-codes").click()
        assert page.locator("details.code-cell[open]").count() == 17
        page.locator("#toggle-codes").click()
        assert page.locator("details.code-cell[open]").count() == 0

        page.locator('.mode-tab[data-mode="interactive"]').click()
        assert page.locator("#mode-interactive").is_visible()
        assert "risk_score = max" in page.locator("#mode-interactive").inner_text()
        assert "THW" in page.locator("#mode-interactive").inner_text()
        page.locator('.lab-tab[data-lab="state"]').click()
        page.locator('.channel-button[data-channel="4"]').click()
        assert "CHANNEL 4" in page.locator("#channel-index").inner_text()
        assert page.locator("#channel-graphic svg").count() == 1

        page.locator('.lab-tab[data-lab="action"]').click()
        page.locator("#steering").evaluate("e => { e.value = '-0.65'; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.locator("#throttle").evaluate("e => { e.value = '-0.40'; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        assert page.locator("#steering-label").inner_text() == "左转"
        assert page.locator("#throttle-label").inner_text() == "制动"
        assert "左转" in page.locator("#action-explanation").inner_text()

        page.locator('.lab-tab[data-lab="reward"]').click()
        page.locator("#risk-score").evaluate("e => { e.value = '1'; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        assert page.locator("#penalty-result").inner_text() == "0.80"
        assert page.locator("#shaped-result").inner_text() == "-0.20"

        page.locator('.mode-tab[data-mode="run"]').click()
        assert page.locator("#mode-run").is_visible()
        download = page.locator('#mode-run a[href="downloads/E06_MetaDrive_Notebook_V1.2.ipynb"]')
        assert download.count() == 1
        download_result = page.evaluate(
            """async (url) => {
              const response = await fetch(url, {cache: 'no-store'});
              if (!response.ok) return {ok:false, status:response.status};
              const blob = await response.blob();
              return {ok:true, size:blob.size, type:blob.type};
            }""",
            "downloads/E06_MetaDrive_Notebook_V1.2.ipynb",
        )
        assert download_result.get("ok") and download_result.get("size", 0) > 800000, download_result

        page.goto(f"{base}/e06-notebook.html", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_url("**/e06-app/index.html", timeout=10000)
        assert "自动驾驶决策与控制" in page.title()

        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{base}/e06-app/index.html", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_function('document.getElementById("notebook-status")?.textContent.includes("37 个单元格")', timeout=45000)
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        if overflow > 4:
            offenders = page.evaluate("""() => Array.from(document.querySelectorAll('body *')).map(el => {
              const r = el.getBoundingClientRect();
              return {tag:el.tagName,id:el.id,className:String(el.className || ''),left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width),scrollWidth:el.scrollWidth,clientWidth:el.clientWidth,text:(el.innerText || '').slice(0,80)};
            }).filter(x => x.right > innerWidth + 4 || x.left < -4 || x.scrollWidth > x.clientWidth + 20).sort((a,b) => (b.right-innerWidth)-(a.right-innerWidth)).slice(0,15)""")
            print("Mobile overflow diagnostics:", offenders)
            page.screenshot(path=str(Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "e06-mobile-overflow.png"), full_page=True)
        assert overflow <= 4, f"Mobile horizontal overflow: {overflow}px"

        if errors:
            raise AssertionError("E06 JavaScript runtime errors: " + repr(errors))
        screenshot_dir = Path(os.environ.get("RUNNER_TEMP", "/tmp"))
        page.screenshot(path=str(screenshot_dir / "e06-student-mobile.png"), full_page=True)
        browser.close()
        print("E06 Chromium smoke PASS")
        print("Notebook rendering, six real image outputs, collapsed code, three learning modes, state/action/reward controls, download, redirect, and mobile layout: PASS")
finally:
    server.terminate()
    server.wait(timeout=15)
