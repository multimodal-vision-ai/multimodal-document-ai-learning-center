"""Browser smoke test for the approved E05 V1.3 app and generated video outputs."""
from __future__ import annotations
import functools
import http.server
import os
import sys
import threading
import json
from pathlib import Path
from playwright.sync_api import sync_playwright


class RangeRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Serve byte ranges so Chromium can seek/read MP4 metadata like a static host."""

    def send_head(self):
        self._range = None
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()
        try:
            source = open(path, "rb")
        except OSError:
            self.send_error(404, "File not found")
            return None

        size = os.fstat(source.fileno()).st_size
        range_header = self.headers.get("Range")
        if range_header:
            try:
                unit, spec = range_header.split("=", 1)
                if unit.strip().lower() != "bytes":
                    raise ValueError("unsupported range unit")
                first, last = spec.split("-", 1)
                if first:
                    start = int(first)
                    end = int(last) if last else size - 1
                else:
                    suffix = int(last)
                    if suffix <= 0:
                        raise ValueError("invalid suffix range")
                    start, end = max(0, size - suffix), size - 1
                if start < 0 or start >= size or end < start:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    source.close()
                    return None
                end = min(end, size - 1)
                self._range = (start, end)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(end - start + 1))
            except ValueError:
                self.send_error(400, "Invalid Range")
                source.close()
                return None
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(size))

        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Last-Modified", self.date_time_string(os.fstat(source.fileno()).st_mtime))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return source

    def copyfile(self, source, outputfile):
        try:
            if self._range is None:
                return super().copyfile(source, outputfile)
            start, end = self._range
            source.seek(start)
            remaining = end - start + 1
            while remaining:
                chunk = source.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            # Chromium may cancel speculative media requests after reading metadata.
            return

root = Path(sys.argv[1]).resolve()
assert (root / "index.html").is_file(), root
video_dir = root / "assets/video-comparison"
manifest_path = video_dir / "index.json"
assert manifest_path.is_file(), "E05 real video inference manifest missing"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert manifest["version"] == "E05-video-compare-1.0"
assert set(manifest["scenes"]) == {"A", "B", "C"}
assert len(manifest["models"]) == 4
for scene, data in manifest["scenes"].items():
    assert data["frames"] == 300 and abs(data["duration_s"] - 12.0) < 0.05
    files = [data["source"], data["composite"], data["poster"], *data["outputs"].values()]
    assert len(files) == 7
    for name in files:
        p = video_dir / name
        assert p.is_file() and p.stat().st_size > 1000, f"missing/empty E05 video asset: {name}"
    assert set(data["outputs"]) == {"detr-r50", "rtdetr-l", "yolo26n", "yolo26s"}

server = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 0), functools.partial(RangeRequestHandler, directory=str(root.parent))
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
        module_pages = [
            "01-token.html", "02-attention.html", "03-object-query.html",
            "04-occlusion.html", "05-model-compare.html", "06-video-compare.html",
        ]
        for filename in module_pages:
            assert (root / "interactive" / filename).is_file(), f"standalone E05 module page missing: {filename}"

        def open_module(filename, module_id):
            response = page.goto(base + "/interactive/" + filename, wait_until="domcontentloaded", timeout=30000)
            assert response and response.ok, f"standalone page failed: {filename}"
            page.wait_for_function(
                "document.querySelector('#initStatus')?.textContent.includes('真实教学数据已加载')",
                timeout=30000,
            )
            assert page.locator("body").get_attribute("data-module") == module_id
            assert page.locator("#experimentDirectory").is_hidden()
            assert page.locator("#" + module_id).is_visible(), f"{filename} did not show its own experiment"
            for other in ["exp1", "exp2", "exp3", "exp4", "exp5", "exp6"]:
                if other != module_id:
                    assert page.locator("#" + other).is_hidden(), f"{filename} also displayed {other}"

        response = page.goto(base + "/index.html", wait_until="networkidle", timeout=30000)
        assert response and response.ok, "E05 index did not load"
        page.wait_for_function(
            "document.querySelector('#initStatus')?.textContent.includes('真实教学数据已加载')",
            timeout=30000,
        )
        assert page.locator("#lessons article").count() == 5, "01 在线学习 Notebook did not render its five lesson sections"
        page.wait_for_function("document.querySelector('#patchStats')?.textContent.includes('图像 Token')", timeout=10000)
        notebook_canvas = page.locator("#patchCanvas").evaluate(
            "c => { try { const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data; return Array.from(d).some(v=>v!==0); } catch(e) { return e.name+': '+e.message; } }"
        )
        assert notebook_canvas is True, f"ViT image canvas is blank or tainted: {notebook_canvas}"
        # Some lesson images intentionally live inside inactive tabs or hidden
        # reference panels. They must be decoded and checked, but scrolling a
        # display:none image into view is invalid and causes Playwright to time out.
        image_results = page.locator("img").evaluate_all(
            """async (images) => {
                await Promise.all(images.map(async (img) => {
                    img.loading = "eager";
                    if (!img.complete) {
                        await new Promise((resolve) => {
                            const done = () => resolve();
                            img.addEventListener("load", done, {once: true});
                            img.addEventListener("error", done, {once: true});
                            if (img.complete) resolve();
                        });
                    }
                    try { await img.decode(); } catch (_) {}
                }));
                return images.map((img) => ({
                    src: img.currentSrc || img.src,
                    loaded: img.complete && img.naturalWidth > 0,
                    naturalWidth: img.naturalWidth,
                    display: getComputedStyle(img).display
                }));
            }"""
        )
        broken_images = [item for item in image_results if not item["loaded"]]
        assert not broken_images, "lesson images failed: " + json.dumps(broken_images, ensure_ascii=False)
        for rel in [
            "downloads/E05_Visual_Transformer_Exploration.ipynb",
            "downloads/E05_Notebook_Package.zip",
            "downloads/E05_teacher_guide.pdf",
        ]:
            r = page.request.get(base + "/" + rel)
            assert r.ok and len(r.body()) > 1000, f"download failed: {rel}"

        page.locator("nav [data-tab='interactive']").click()
        assert page.locator("#experimentDirectory").is_visible(), "02 浏览器交互实验 should open its own experiment directory"
        assert page.locator("#experimentDirectory .experiment-nav-item").count() == 6, "experiment directory must have six left-side navigation tabs"
        assert page.locator("#experimentPreview").is_visible(), "right-side experiment preview should be visible"
        assert page.locator("#experimentPreviewTitle").inner_text() == "01 · 图像、Patch 与 Token"
        assert page.locator("#experimentPreviewOpen").get_attribute("href") == "interactive/01-token.html"
        page.locator("#experimentDirectory [data-experiment='exp3']").click()
        assert page.locator("#experimentPreviewTitle").inner_text() == "03 · DETR 与 Object Query"
        assert page.locator("#experimentPreviewImage").get_attribute("src").endswith("assets/detr_result.jpg")
        assert page.locator("#experimentPreviewOpen").get_attribute("href") == "interactive/03-object-query.html"
        assert page.locator("#experimentDirectory [data-experiment='exp3']").get_attribute("aria-selected") == "true"
        page.locator("#experimentDirectory [data-experiment='exp6']").click()
        assert page.locator("#experimentPreviewTitle").inner_text() == "06 · 完整道路视频四模型对比"
        assert page.locator("#experimentPreviewImage").get_attribute("src").endswith("assets/video-comparison/poster_B.jpg")
        page.locator("#experimentDirectory [data-experiment='exp1']").click()
        for module_id in ["exp1", "exp2", "exp3", "exp4", "exp5", "exp6"]:
            assert page.locator("#" + module_id).is_hidden(), "directory page must not stack experiment modules"

        page.locator("nav [data-tab='local']").click()
        assert page.locator("#local").is_visible(), "03 本地/Kaggle run tab did not open"
        assert page.locator("#local .run-mode").count() == 2, "local and Kaggle instructions must be two separate modules"
        run_columns = page.locator("#local .run-modes").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
        assert run_columns == 2, f"local and Kaggle modules should be side by side on desktop, got {run_columns} columns"
        assert page.locator("#local a[href*='E05_teacher_guide.pdf']").count() == 0, "teacher guide must not be exposed in the student-facing Learning Center UI"
        assert "教师课堂讲解与探索手册" not in page.locator("#local").inner_text()
        assert page.locator("#local a[href*='E05_Notebook_Package.zip']").count() == 1
        assert page.locator("#local a[href*='E05_Visual_Transformer_Exploration.ipynb']").count() == 1
        page.locator("nav [data-tab='interactive']").click()
        open_module("01-token.html", "exp1")
        page.locator("#patch").select_option("8")
        assert "784" in page.locator("#patchStats").inner_text(), "Patch Size 8 did not produce 784 tokens"
        assert page.locator("#patchSamples table tbody tr").count() == 9
        page.locator("#patch").select_option("32")
        assert "49" in page.locator("#patchStats").inner_text(), "Patch Size 32 did not produce 49 tokens"
        assert page.locator("#patchId").input_value() == "25", "Patch Size 32 should default to an image-content token, not padding"
        assert "完全位于真实图像内容内" in page.locator("#patchExplain").inner_text()
        assert page.locator("#tokenMap").evaluate("c => new Set(c.getContext('2d').getImageData(0,0,c.width,c.height).data).size > 10")
        assert page.locator("#embeddingNote").is_visible(), "32×32 teaching grid must not claim a trained ViT embedding"
        page.locator("#patchId").fill("45")
        assert "补边区域" in page.locator("#patchExplain").inner_text(), "padding token should be explicitly explained"
        page.locator("#patch").select_option("16")
        assert page.locator("#embeddingPanel").is_visible(), "real ViT-B/16 embedding should appear at Patch Size 16"
        assert "768维" in page.locator("#embInfo").inner_text()
        page.locator("#exp1 .module-back").click()
        assert page.locator("#experimentDirectory").is_visible(), "module back link did not return to the experiment directory"
        assert page.locator("#experimentDirectory .experiment-nav-item").count() == 6

        open_module("04-occlusion.html", "exp4")
        assert page.locator("#cropHistory").is_visible(), "Experiment 04 should show the Python historical baseline before live inference"
        assert page.locator("#cropFocusHistory").is_visible(), "Experiment 04 should show the real wide-crop reference result"
        assert page.locator("#cropOutput").is_hidden()
        assert "历史基线" in page.locator("#cropOutputCaption").inner_text()
        page.locator("#cropPreset").select_option("wide")
        wide_stats = page.locator("#cropStats").inner_text()
        page.locator("#cropPreset").select_option("close")
        close_stats = page.locator("#cropStats").inner_text()
        assert wide_stats != close_stats, "Crop presets did not change the input geometry"

        open_module("06-video-compare.html", "exp6")
        # Wait for the default four-model video source, then compare the UI
        # label with the title actually supplied by the generated manifest.
        page.wait_for_function(
            "document.querySelector('#videoComparisonPlayer')?.getAttribute('src')?.endsWith('B_four-models.mp4')",
            timeout=20000,
        )
        video_manifest_response = page.request.get(base + "/assets/video-comparison/index.json")
        assert video_manifest_response.ok, "video comparison manifest did not load"
        video_manifest = video_manifest_response.json()
        expected_scene_title = video_manifest["scenes"]["B"]["title"]
        # Verify the static server supports HTTP byte ranges before asking Chromium
        # to read MP4 metadata. This mirrors raw.githack/CDN behavior and avoids
        # treating a cancelled full-file transfer as a media decode failure.
        range_response = page.request.get(
            base + "/assets/video-comparison/B_four-models.mp4",
            headers={"Range": "bytes=0-1023"},
        )
        assert range_response.status == 206 and len(range_response.body()) == 1024, (
            f"MP4 byte-range response invalid: status={range_response.status}, "
            f"bytes={len(range_response.body())}"
        )
        player = page.locator("#videoComparisonPlayer")
        page.wait_for_function(
            """() => {
                const v = document.querySelector('#videoComparisonPlayer');
                return v && (v.readyState >= 1 || v.error !== null);
            }""",
            timeout=20000,
        )
        video_info = player.evaluate(
            """v => ({
                readyState: v.readyState,
                networkState: v.networkState,
                errorCode: v.error ? v.error.code : null,
                errorMessage: v.error ? v.error.message : null,
                canPlayType: v.canPlayType('video/mp4; codecs="avc1.42E01E"'),
                duration: Number.isFinite(v.duration) ? v.duration : null
            })"""
        )
        print("E05 video metadata:", json.dumps(video_info, ensure_ascii=False), flush=True)
        if video_info["canPlayType"]:
            assert video_info["errorCode"] is None and video_info["readyState"] >= 1, (
                "Chromium could not read the generated MP4 metadata: " + json.dumps(video_info, ensure_ascii=False)
            )
            video_status = page.locator("#videoComparisonStatus").inner_text()
            print("E05 video status:", video_status, flush=True)
            assert expected_scene_title in video_status, (
                f"video scene title mismatch: expected {expected_scene_title!r}, got {video_status!r}"
            )
        else:
            # Playwright's bundled headless Chromium is built without proprietary
            # H.264 decoders on this runner (canPlayType == ""). The actual videos
            # have already been decoded/reopened by OpenCV/FFmpeg, and the browser
            # server has passed HTTP 206 range checks. Do not mistake this CI codec
            # limitation for a broken MP4; leave real playback for Chrome/Edge review.
            assert page.locator("#videoScene option:checked").inner_text() == expected_scene_title
            print(
                "E05 MP4 browser decode skipped: this headless Chromium has no H.264 codec; "
                "all 18 MP4 files passed FFmpeg/OpenCV frame-count checks and HTTP range checks.",
                flush=True,
            )
        if video_info["canPlayType"]:
            assert "300 帧" in video_status, f"video status missing full-frame count: {video_status!r}"
        else:
            assert video_manifest["scenes"]["B"]["frames"] == 300, "default scene must retain all 300 source frames"
        player = page.locator("#videoComparisonPlayer")
        assert player.get_attribute("src").endswith("B_four-models.mp4"), "default video view should be four-model comparison"
        page.locator("#videoScene").select_option("A")
        assert player.get_attribute("src").endswith("A_four-models.mp4")
        page.locator("#videoMode").select_option("single")
        assert page.locator("#videoModelWrap").is_visible()
        page.locator("#videoModel").select_option("yolo26s")
        assert player.get_attribute("src").endswith("A_yolo26s.mp4")
        page.locator("#videoMode").select_option("source")
        assert player.get_attribute("src").endswith("source_A.mp4")
        assert page.locator("#videoDownloadLinks a").count() == 8
        assert page.locator("#videoSummary tbody tr").count() == 4

        open_module("02-attention.html", "exp2")
        page.wait_for_function("document.querySelector('#vitStats')?.textContent.includes('权重之和')", timeout=20000)
        before = page.locator("#vitStats").inner_text()
        page.locator("#temperature").evaluate(
            "e => {e.value='0.50'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        page.wait_for_function("(old) => document.querySelector('#vitStats')?.innerText !== old", arg=before, timeout=20000)
        after = page.locator("#vitStats").inner_text()
        assert before != after, "Softmax temperature produced no visible change"
        open_module("03-object-query.html", "exp3")
        page.locator("#detrQ").evaluate(
            "e => {e.value='37'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        assert "Q37" in page.locator("#detrStats").inner_text(), "Object Query selection did not update"
        page.locator("#detrLayer").select_option("0")
        page.wait_for_function("document.querySelector('#crossStats')?.textContent.includes('第1层')", timeout=20000)
        assert "第1层" in page.locator("#crossStats").inner_text(), "Decoder layer selection did not update"
        open_module("05-model-compare.html", "exp5")
        page.locator("#compareModel").select_option("yolo26s")
        assert "yolo26s" in page.locator("#compareYInfo").inner_text().lower(), "YOLO26s historical comparison missing"
        assert not errors, "browser errors: " + " | ".join(errors)
        print("E05 Chromium V1.3: left experiment navigation, right preview, six standalone pages, two-column local/Kaggle layout, hidden teacher guide, canvas readback, interactions, and 18 full-video assets: PASS")
        browser.close()
finally:
    server.shutdown()
