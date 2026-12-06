#!/usr/bin/env python3
"""Static and data-integrity checks for the E06 V2.0 teaching platform."""
from __future__ import annotations

import ast
import gzip
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "docs/resources/course-labs/intelligent-perception/e06-app"
LABS = APP / "labs"
NOTEBOOK = APP / "downloads/E06_MetaDrive_Notebook_V2.0.ipynb"
REPLAY = APP / "assets/metadrive-replay"
EVALUATION = APP / "evaluation"
SEEDS = {3000, 3001, 3105, 3114}
CHANNEL_ORDER = ["road_network", "past_pos", "traffic_t", "traffic_t-1", "traffic_t-2"]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("E06 check failed: " + message)


for relative in (
    "index.html", "e06.js",
    "labs/e06-labs.css", "labs/e06-labs.js",
    "labs/replay.html", "labs/state.html", "labs/action.html",
    "labs/risk.html", "labs/training.html",
):
    path = APP / relative
    require(path.is_file() and path.stat().st_size > 0, f"missing app file: {relative}")

html = (APP / "index.html").read_text(encoding="utf-8")
course_html = (APP.parent / "e06-lab.html").read_text(encoding="utf-8")
app_js = (APP / "e06.js").read_text(encoding="utf-8")
labs_js = (LABS / "e06-labs.js").read_text(encoding="utf-8")
require('url=../e06-lab.html?rev=20261206-2' in html and 'location.replace("../e06-lab.html?rev=20261206-2")' in html,
        "legacy app index does not route to the versioned two-mode E06 course page")
require("ONE NOTEBOOK" not in html and "THREE LEARNING WAYS" not in html and "在线学习 Notebook" not in html,
        "legacy app index still exposes the obsolete three-way learning navigation")
for token in ('id="mode-explore"', 'id="mode-download"', 'class="run-card"',
              '在线实验探索', 'Notebook 下载与运行',
              'E06_MetaDrive_Notebook_V2.0.ipynb', 'E06_MetaDrive_Teaching_Assets.zip'):
    require(token in course_html, f"e06-lab.html missing {token}")
require(course_html.count('class="run-card"') == 2, "E06 must combine local and Kaggle instructions into two run cards")
require(len(re.findall(r'class="lab-card"', course_html)) == 5, "E06 must show five independent experiment cards")
require("ONE NOTEBOOK" not in course_html and "THREE LEARNING WAYS" not in course_html and "在线学习 Notebook" not in course_html,
        "E06 course page still exposes the obsolete three-way learning navigation")
for name in ("replay.jpg", "state-channels.png", "action-control.png", "risk-monitoring.png", "training-return.png"):
    require(f"e06-app/assets/card-previews/{name}" in course_html, f"E06 course page missing card preview: {name}")
    preview = APP / "assets/card-previews" / name
    require(preview.is_file() and preview.stat().st_size > 1000, f"E06 real-data card preview missing: {name}")
require("E06_MetaDrive_Notebook_V2.0.ipynb" in app_js, "Notebook URL is not V2.0")
require("LESSON_GROUPS" in app_js and "renderNotebookLessons" in app_js and "lessonHtml" in app_js and "selectLesson" in app_js,
        "six-unit E05-style Notebook navigator is missing")
lesson_ranges = [(int(a), int(b)) for a, b in re.findall(
    r"\{id:'[^']+',navTitle:'[^']+',navHint:'[^']+',title:'[^']+',start:(\d+),end:(\d+),summary:",
    app_js
)]
require(lesson_ranges == [(0, 6), (7, 14), (15, 24), (25, 34), (35, 47), (48, 54)],
        f"Notebook lesson groups must cover all 55 cells in order: {lesson_ranges}")
require("lesson-teaching-focus" in app_js and "lesson-task" in app_js and "lesson-notebook-details" in app_js,
        "teaching focus, exploration task, and expandable Notebook source are missing")
require("output-details" in app_js and "details.code-cell" in app_js,
        "collapsible long logs and Python source controls are missing")
require('e06-app/downloads/E06_MetaDrive_Teaching_Assets.zip' in course_html and
        'e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb' in course_html,
        "full teaching ZIP and standalone Notebook download links are missing from the two-mode course page")
for lab_page in ("labs/replay.html", "labs/state.html", "labs/action.html",
                 "labs/risk.html", "labs/training.html"):
    course_link = "e06-app/" + lab_page
    require(course_link in course_html, f"E06 course page does not link to independent module: {course_link}")
    standalone = (APP / lab_page).read_text(encoding="utf-8")
    require('href="../../e06-lab.html?rev=20261206-2"' in standalone,
            f"E06 independent module has no versioned return link: {lab_page}")
require("Math.floor((video.currentTime || 0)*Number(active.fps || 10))" in labs_js,
        "video-to-telemetry frame synchronization is missing")
require("DecompressionStream" in labs_js, "gzip reader is missing")
require("ttc_s" in labs_js and "thw_s" in labs_js, "TTC / THW presentation is missing")
require("risk_exposure_ratio" in labs_js, "risk exposure display is missing")

notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
require(notebook.get("nbformat") == 4, "Notebook nbformat is not 4")
cells = notebook.get("cells", [])
md_cells = [c for c in cells if c.get("cell_type") == "markdown"]
code_cells = [c for c in cells if c.get("cell_type") == "code"]
require((len(cells), len(md_cells), len(code_cells)) == (55, 29, 26),
        f"Notebook structure mismatch: {len(cells)} / {len(md_cells)} / {len(code_cells)}")
require(sum(bool(c.get("outputs")) for c in code_cells) >= 20,
        "Notebook saved outputs are missing; show V2.0 evaluation charts instead of claiming cell outputs.")
notebook_text = json.dumps(notebook, ensure_ascii=False)
require("CAPTURE_3D" in notebook_text and "CAPTURE_TOPDOWN" in notebook_text,
        "Notebook no longer contains the documented 3D/top-down capture controls")
for forbidden in ("V1.2", "baseline_v12", "/home/", "gptan"):
    require(forbidden not in notebook_text, f"Notebook contains {forbidden}")
for index, cell in enumerate(code_cells, 1):
    try:
        ast.parse("".join(cell.get("source", [])))
    except SyntaxError as exc:
        raise SystemExit(f"E06 code cell {index} syntax error: {exc}") from exc


package_download = APP / "downloads/E06_MetaDrive_Teaching_Assets.zip"
require(package_download.is_file() and package_download.stat().st_size > 500_000,
        "complete E06 teaching ZIP is missing or unexpectedly small")
with zipfile.ZipFile(package_download) as archive:
    package_names = set(archive.namelist())
    for required in ("asset_manifest.json", "downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
                     "assets/metadrive-replay/manifest.json", "evaluation/teaching_summary.json"):
        require(required in package_names, f"downloadable teaching ZIP missing: {required}")
    require(not any(name.lower().endswith(".zip") or "checkpoint" in name.lower()
                    for name in package_names),
            "downloadable teaching ZIP contains nested ZIP or PPO checkpoint")

manifest_path = REPLAY / "manifest.json"
summary_path = EVALUATION / "teaching_summary.json"
require(manifest_path.is_file() and summary_path.is_file(), "public manifest or teaching summary missing")
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
summary = json.loads(summary_path.read_text(encoding="utf-8"))
require(manifest.get("version") == "E06-teaching-assets-2.1", "asset manifest version mismatch")
require({int(e["seed"]) for e in manifest.get("episodes", [])} == SEEDS, "four teaching seeds are not present")
for data, label in ((manifest, "manifest"), (summary, "summary")):
    serialized = json.dumps(data, ensure_ascii=False)
    for forbidden in ("V1.2", "baseline_v12", "checkpoint_sha256", "/home/", "gptan"):
        require(forbidden not in serialized, f"public {label} contains {forbidden}")
    require('"checkpoint"' not in serialized and '"checkpoint_path"' not in serialized,
            f"public {label} exposes a checkpoint")

for episode in manifest["episodes"]:
    seed = int(episode["seed"])
    require(episode["state_shape"] == [int(episode["frames"]), 84, 84, 5], f"seed {seed} state shape mismatch")
    require(episode["state_channel_order"] == CHANNEL_ORDER, f"seed {seed} channel order mismatch")
    require(set(episode["views"]) == {"chase"}, f"seed {seed} has a non-Chase view")
    for key in ("video", "poster"):
        path = REPLAY / episode["views"]["chase"][key]
        require(path.is_file() and path.stat().st_size > 0, f"seed {seed} missing {key}")
    telemetry_path = REPLAY / episode["telemetry"]
    state_path = REPLAY / episode["state_observations_binary"]
    require(telemetry_path.is_file() and state_path.is_file(), f"seed {seed} missing telemetry/state")
    with gzip.open(telemetry_path, "rt", encoding="utf-8") as stream:
        telemetry = json.load(stream)
    frames = telemetry.get("frames", [])
    require(len(frames) == int(episode["frames"]), f"seed {seed} telemetry frame count mismatch")
    require(all(int(row.get("frame_index", i)) == i for i, row in enumerate(frames)),
            f"seed {seed} frame_index discontinuity")
    with gzip.open(state_path, "rb") as stream:
        raw = stream.read()
    require(len(raw) == int(episode["frames"]) * 84 * 84 * 5, f"seed {seed} state tensor length mismatch")

holdout = summary.get("holdout_summary") or {}
extended = summary.get("extended_test_summary") or {}
require(float(holdout.get("success_rate", -1)) == 0.0, "holdout success rate changed from source")
require(float(holdout.get("collision_rate", -1)) == 1.0, "holdout collision rate changed from source")
require(float(extended.get("success_rate", -1)) == 0.4, "extended-test success rate changed from source")
require(float(extended.get("collision_rate", -1)) == 0.6, "extended-test collision rate changed from source")
require(int(extended.get("episodes", 0)) == 20, "extended-test episode count changed from source")

for filename in ("E06_training_return_v20.png", "E06_training_outcomes_v20.png",
                 "E06_v20_holdout_evaluation.csv", "E06_v20_traffic_density_summary.csv",
                 "E06_v20_extended_test.csv", "E06_validation_history_v20.csv"):
    require((EVALUATION / filename).is_file(), f"evaluation asset missing: {filename}")

for path in [APP / "index.html", APP / "e06.js", *LABS.glob("*.html"), *LABS.glob("*.js"), *LABS.glob("*.css")]:
    content = path.read_text(encoding="utf-8")
    require("cdn.jsdelivr.net" not in content and "unpkg.com" not in content,
            f"external CDN dependency in {path.relative_to(ROOT)}")

for script in (
    ROOT / "scripts/course_labs/e06/build_teaching_assets.py",
    ROOT / "scripts/course_labs/e06/reconstruct_teaching_assets.py",
    ROOT / "scripts/course_labs/e06/stage_e06_teaching_assets.py",
    ROOT / "scripts/course_labs/e06/smoke_e06.py",
):
    ast.parse(script.read_text(encoding="utf-8"))

node = shutil.which("node")
if node:
    subprocess.run([node, "--check", str(APP / "e06.js")], check=True)
    subprocess.run([node, "--check", str(LABS / "e06-labs.js")], check=True)

print("E06 V2.0 static checks passed.")
print(f"Notebook: {len(cells)} cells ({len(md_cells)} Markdown, {len(code_cells)} Python).")
print("Four real episodes, 3D videos, telemetry, 84x84x5 tensors, and V2.0 evaluation data: PASS.")
print("No checkpoint metadata, local paths, or cross-version comparison content in public assets.")

# E06 V2.0.3: layout checks target rendered markup, not retained CSS selectors.
