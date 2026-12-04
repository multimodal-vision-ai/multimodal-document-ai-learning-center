#!/usr/bin/env python3
"""Chromium regression checks for the six two-mode course entry pages."""
from __future__ import annotations
import argparse
import functools
import http.server
import re
import threading
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

COURSE = "/resources/course-labs/intelligent-perception"
LESSONS = {
    "e01": {
        "notebook": "downloads/E01_Image_Processing_V2.0.ipynb",
        "package": "downloads/MVAI_E01_Lab.zip",
        "interactive": "interactive/index.html?lab=e01&single=1&embed=1",
    },
    "e02": {
        "notebook": "downloads/E02_Lane_Detection_V2.0.ipynb",
        "package": "downloads/MVAI_E02_Lab.zip",
        "interactive": "interactive/index.html?lab=e02&single=1&embed=1",
    },
    "e03": {
        "notebook": "downloads/E03_Advanced_Lane_Finding_V2.0.ipynb",
        "package": "downloads/MVAI_E03_Advanced_Lane_Finding_V2.0.zip",
        "interactive": "interactive/e03.html?embed=1",
    },
    "e04": {
        "notebook": "e04-app/downloads/E04_YOLO_Object_Detection_V1.0.ipynb",
        "package": "e04-app/downloads/MVAI_E04_V1.0_student.zip",
        "interactive": "e04-app/interactive/e04.html",
    },
    "e05": {
        "notebook": "e05-app/downloads/E05_Visual_Transformer_Exploration.ipynb",
        "package": "e05-app/downloads/E05_Notebook_Package.zip",
        "modules": [
            "e05-app/interactive/01-token.html",
            "e05-app/interactive/02-attention.html",
            "e05-app/interactive/03-object-query.html",
            "e05-app/interactive/04-occlusion.html",
            "e05-app/interactive/05-model-compare.html",
            "e05-app/interactive/06-video-compare.html",
        ],
    },
    "e06": {
        "notebook": "e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
        "package": "e06-app/downloads/E06_MetaDrive_Teaching_Assets.zip",
        "modules": [
            "e06-app/labs/replay.html",
            "e06-app/labs/state.html",
            "e06-app/labs/action.html",
            "e06-app/labs/risk.html",
            "e06-app/labs/training.html",
        ],
    },
}

def head_ok(url: str) -> None:
    request = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise AssertionError(f"Resource HEAD failed: {url} -> {response.status}")
        length = int(response.headers.get("Content-Length", "0"))
        if length <= 1000:
            raise AssertionError(f"Resource is unexpectedly small: {url} ({length} bytes)")

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("site_dir", type=Path)
    args = parser.parse_args()
    site = args.site_dir.expanduser().resolve()
    course_root = site / COURSE.lstrip("/")
    assert (course_root / "index.html").is_file()
    for lesson, meta in LESSONS.items():
        page = course_root / f"{lesson}-lab.html"
        assert page.is_file(), f"Missing new course entry page: {page}"
        body = page.read_text(encoding="utf-8")
        assert len(re.findall(r'class="mode-tab(?:\s|")', body)) == 2, f"{lesson} must expose exactly two learning tabs"
        assert "在线实验探索" in body and "Notebook 下载与运行" in body
        assert "在线学习 Notebook" not in body and "三种学习方式" not in body
        assert "mode-study" not in body and "notebook-cells" not in body
        assert meta["notebook"] in body and meta["package"] in body
        if "interactive" in meta:
            assert meta["interactive"].replace("&", "&amp;") in body
        for resource in (meta["notebook"], meta["package"], *meta.get("modules", [])):
            assert (course_root / resource).is_file(), f"{lesson} missing staged resource: {resource}"

    index_text = (course_root / "index.html").read_text(encoding="utf-8")
    assert "两种学习载体" in index_text
    for lesson in LESSONS:
        assert f'href="{lesson}-lab.html"' in index_text, f"Course home does not link to {lesson}-lab.html"
    assert "在线阅读 Notebook" not in index_text

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site)),
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}{COURSE}"
    errors: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))
            response = page.goto(base + "/index.html", wait_until="domcontentloaded")
            assert response and response.ok
            for lesson, meta in LESSONS.items():
                response = page.goto(base + f"/{lesson}-lab.html", wait_until="domcontentloaded")
                assert response and response.ok, f"{lesson} entry page failed to load"
                assert page.locator(".mode-tab").count() == 2
                assert page.locator("#mode-explore").is_visible()
                assert page.locator("#mode-download").is_hidden()
                assert page.locator(".lab-card").count() == (6 if lesson == "e05" else 5 if lesson == "e06" else 0)
                page.locator('[data-mode="download"]').click()
                assert page.locator("#mode-download").is_visible()
                assert page.locator("#mode-explore").is_hidden()
                assert page.locator('#mode-download a[download]').count() >= 2
                page.locator('[data-mode="explore"]').click()
                assert page.locator("#mode-explore").is_visible()
                if lesson in ("e01", "e02"):
                    frame = page.frame_locator("#experiment-frame")
                    frame.locator("#original").wait_for(state="visible", timeout=45000)
                    frame.locator("#sceneThumb").wait_for(state="visible", timeout=45000)
                elif lesson == "e03":
                    frame = page.frame_locator("#experiment-frame")
                    frame.locator("#loadStats").wait_for(state="visible", timeout=45000)
                    frame.locator("#bird").wait_for(state="attached", timeout=10000)
                    frame.locator("#scene").wait_for(state="visible", timeout=10000)
                elif lesson == "e04":
                    frame = page.frame_locator("#experiment-frame")
                    frame.locator("#status").wait_for(state="visible", timeout=30000)
                    frame.locator('[data-tab="3"]').click()
                    frame.locator("#geometry").wait_for(state="visible", timeout=10000)
                    frame.locator("#offset").evaluate("(e)=>{e.value='0';e.dispatchEvent(new Event('input',{bubbles:true}))}")
                    assert "1.000" in frame.locator("#geoIou").inner_text()
                    frame.locator("#offset").evaluate("(e)=>{e.value='140';e.dispatchEvent(new Event('input',{bubbles:true}))}")
                    assert "0.000" in frame.locator("#geoIou").inner_text()
                elif lesson == "e05":
                    assert page.locator(".lab-card").count() == 6
                    assert page.locator('.lab-card[href*="06-video-compare.html"]').count() == 1
                elif lesson == "e06":
                    assert page.locator(".lab-card").count() == 5
                    assert page.locator('.lab-card[href*="labs/replay.html"]').count() == 1

                # The download panel must expose working files, not an online Notebook renderer.
                for resource in (meta["notebook"], meta["package"]):
                    head_ok(base + "/" + resource)
                for resource in meta.get("modules", []):
                    head_ok(base + "/" + resource)

                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 4"), f"{lesson} overflows on mobile"
                page.set_viewport_size({"width": 1440, "height": 1000})
                print(f"{lesson.upper()} two-mode page, browser entry and downloads: PASS")
            if errors:
                raise AssertionError("Browser page errors: " + repr(errors))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("SIX COURSE TWO-MODE ENTRY PAGES: PASS")

if __name__ == "__main__":
    main()
