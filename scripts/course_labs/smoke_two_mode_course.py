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
from urllib.parse import urlsplit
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
        "modules": [
            "interactive/e03.html?module=calibration",
            "interactive/e03.html?module=threshold",
            "interactive/e03.html?module=perspective",
            "interactive/e03.html?module=windows",
            "interactive/e03.html?module=video",
        ],
    },
    "e04": {
        "notebook": "e04-app/downloads/E04_YOLO_Object_Detection_V1.0.ipynb",
        "package": "e04-app/downloads/MVAI_E04_V1.0_student.zip",
        "modules": [
            "e04-app/interactive/e04.html?module=1",
            "e04-app/interactive/e04.html?module=2",
            "e04-app/interactive/e04.html?module=3",
            "e04-app/interactive/e04.html?module=4",
            "e04-app/interactive/e04.html?module=5",
        ],
    },
    "e05": {
        "notebook": "e05-app/downloads/E05_Visual_Transformer_Exploration.ipynb",
        "package": "e05-app/downloads/E05_Notebook_Package.zip",
        "modules": [
            "e05-app/interactive/01-token.html?rev=20261206-2",
            "e05-app/interactive/02-attention.html?rev=20261206-2",
            "e05-app/interactive/03-object-query.html?rev=20261206-2",
            "e05-app/interactive/04-occlusion.html?rev=20261206-2",
            "e05-app/interactive/05-model-compare.html?rev=20261206-2",
            "e05-app/interactive/06-video-compare.html?rev=20261206-2",
        ],
    },
    "e06": {
        "notebook": "e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
        "package": "e06-app/downloads/E06_MetaDrive_Teaching_Assets.zip",
        "modules": [
            "e06-app/labs/replay.html?rev=20261206-2",
            "e06-app/labs/state.html?rev=20261206-2",
            "e06-app/labs/action.html?rev=20261206-2",
            "e06-app/labs/risk.html?rev=20261206-2",
            "e06-app/labs/training.html?rev=20261206-2",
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
        assert page.is_file(), f"Missing course entry page: {page}"
        body = page.read_text(encoding="utf-8")
        assert len(re.findall(r'class="mode-tab(?:\s|")', body)) == 2, f"{lesson} must expose exactly two learning tabs"
        assert "在线实验探索" in body and "Notebook 下载与运行" in body
        assert "在线学习 Notebook" not in body and "三种学习方式" not in body
        assert "mode-study" not in body and "notebook-cells" not in body
        assert meta["notebook"] in body and meta["package"] in body
        if "interactive" in meta:
            assert meta["interactive"].replace("&", "&amp;") in body
        for resource in (meta["notebook"], meta["package"], *meta.get("modules", [])):
            assert (course_root / urlsplit(resource).path).is_file(), f"{lesson} missing staged resource: {resource}"
        expected_cards = {"e03": 5, "e04": 5, "e05": 6, "e06": 5}.get(lesson, 0)
        assert len(re.findall(r'class="lab-card(?:\s|")', body)) == expected_cards, f"{lesson} card count mismatch"
        if lesson in ("e03", "e04"):
            assert "<iframe" not in body, f"{lesson} must not embed the entire experiment application"
        if lesson in ("e03", "e04", "e05", "e06"):
            card_images = re.findall(r'<a class="lab-card"[^>]*>\s*<img ', body)
            assert len(card_images) == expected_cards, f"{lesson} must give every experiment card a thumbnail"
            if lesson == "e04":
                image_sources = re.findall(r'<a class="lab-card"[^>]*>\s*<img src="([^"]+)"', body)
                assert len(image_sources) == 5 and len(set(image_sources)) == 5
                assert all("e04-app/e04-media/comparisons/" in src for src in image_sources), (
                    f"E04 cards must use five distinct real YOLO result composites: {image_sources}"
                )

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
                page.locator('[data-mode="download"]').click()
                assert page.locator("#mode-download").is_visible()
                assert page.locator("#mode-explore").is_hidden()
                assert page.locator('#mode-download a[download]').count() >= 2
                page.locator('[data-mode="explore"]').click()
                assert page.locator("#mode-explore").is_visible()

                expected_cards = {"e03": 5, "e04": 5, "e05": 6, "e06": 5}.get(lesson, 0)
                assert page.locator(".lab-card").count() == expected_cards
                if expected_cards:
                    image_state = page.locator(".lab-card img").evaluate_all(
                        """async imgs => Promise.all(imgs.map(async img => {
                            await img.decode();
                            return {src: img.getAttribute('src'), ok: img.complete && img.naturalWidth > 0};
                        }))"""
                    )
                    broken = [item for item in image_state if not item["ok"]]
                    assert not broken, f"{lesson} card thumbnails failed to load: {broken}"

                if lesson in ("e01", "e02"):
                    frame = page.frame_locator("#experiment-frame")
                    frame.locator("#original").wait_for(state="visible", timeout=45000)
                    frame.locator("#sceneThumb").wait_for(state="visible", timeout=45000)

                elif lesson == "e03":
                    response = page.goto(base + "/interactive/e03.html", wait_until="domcontentloaded")
                    assert response and response.ok, "E03 legacy app route did not load"
                    page.wait_for_url("**/e03-lab.html", timeout=10000)
                    assert page.locator(".lab-card").count() == 5
                    modules = ["calibration", "threshold", "perspective", "windows", "video"]
                    for module in modules:
                        response = page.goto(base + f"/interactive/e03.html?module={module}", wait_until="domcontentloaded")
                        assert response and response.ok, f"E03 module {module} did not load"
                        assert page.locator(".module-back").is_visible()
                        assert page.locator(".tabs").is_hidden(), f"E03 {module} still exposes the combined five-tab page"
                        page.locator("#loadStats[data-state='ready']").wait_for(timeout=60000)
                        assert page.locator("#" + module).is_visible(), f"E03 {module} panel is not visible"
                        for other in modules:
                            if other != module:
                                assert page.locator("#" + other).is_hidden(), f"E03 {other} stacked into the {module} page"
                        assert "ResizeObserver" not in page.locator("#loadStats").inner_text()
                        if module == "perspective":
                            for canvas_id in ("quad", "bird"):
                                page.wait_for_function(
                                    f"document.querySelector('#{canvas_id}')?.dataset.ready === 'true'",
                                    timeout=15000,
                                )
                                assert page.locator("#" + canvas_id).is_visible()

                elif lesson == "e04":
                    topics = {
                        1: "基础目标检测",
                        2: "置信度探索",
                        3: "IoU 与 NMS",
                        4: "分辨率与模型规模",
                        5: "连续视频检测",
                    }
                    for module in range(1, 6):
                        response = page.goto(base + f"/e04-app/interactive/e04.html?module={module}", wait_until="domcontentloaded")
                        assert response and response.ok, f"E04 module {module} did not load"
                        assert page.locator(".module-back").is_visible()
                        assert page.locator(".tabs").is_hidden()
                        assert topics[module] in page.locator("#topic").inner_text()
                        if module == 3:
                            assert page.locator("#geometry").is_visible()
                            page.locator("#offset").evaluate("(e)=>{e.value='0';e.dispatchEvent(new Event('input',{bubbles:true}))}")
                            assert "1.000" in page.locator("#geoIou").inner_text()
                            page.locator("#offset").evaluate("(e)=>{e.value='140';e.dispatchEvent(new Event('input',{bubbles:true}))}")
                            assert "0.000" in page.locator("#geoIou").inner_text()
                        elif module == 4:
                            assert page.locator("#comparison").is_visible()
                        elif module == 5:
                            assert page.locator("#videoPanel").is_visible()
                            # GitHub's headless Chromium may not include an H.264 decoder.
                            # loadVideo() validates the MP4 ftyp signature before assigning
                            # the fetched teaching clip to a local Blob URL.
                            page.wait_for_function(
                                "document.querySelector('#video') && document.querySelector('#video').dataset.scene === 'A' && document.querySelector('#video').src.startsWith('blob:')",
                                timeout=60000,
                            )

                elif lesson == "e05":
                    assert page.locator('.lab-card[href*="06-video-compare.html"]').count() == 1

                elif lesson == "e06":
                    assert page.locator('.lab-card[href*="labs/replay.html"]').count() == 1

                # The download panel must expose working files, not an online Notebook renderer.
                for resource in (meta["notebook"], meta["package"]):
                    head_ok(base + "/" + resource)
                for resource in meta.get("modules", []):
                    head_ok(base + "/" + resource)

                # Return to the course entry before checking the responsive tab bar.
                page.goto(base + f"/{lesson}-lab.html", wait_until="domcontentloaded")
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 4"), f"{lesson} overflows on mobile"
                assert page.evaluate("Array.from(document.querySelectorAll('.mode-tab')).every(el => {const r=el.getBoundingClientRect();return r.left>=-1 && r.right<=window.innerWidth+1})"), f"{lesson} learning tabs are clipped"
                page.set_viewport_size({"width": 1440, "height": 1000})
                print(f"{lesson.upper()} two-mode page, independent browser modules, thumbnails and downloads: PASS")
            if errors:
                raise AssertionError("Browser page errors: " + repr(errors))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("SIX COURSE TWO-MODE ENTRY PAGES: PASS")

if __name__ == "__main__":
    main()
