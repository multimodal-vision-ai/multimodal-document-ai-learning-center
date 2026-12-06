#!/usr/bin/env python3
"""Stage and verify the E06 V2.0 browser teaching assets for MkDocs."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import shutil
import numpy as np
from PIL import Image, ImageDraw
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PACKAGE = HERE / "E06-teaching-assets.zip"
APP = ROOT / "docs/resources/course-labs/intelligent-perception/e06-app"
REQUIRED_SEEDS = {3000, 3001, 3105, 3114}
CHANNEL_ORDER = ["road_network", "past_pos", "traffic_t", "traffic_t-1", "traffic_t-2"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_target(root: Path, name: str) -> Path:
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise SystemExit(f"Unsafe path in E06 package: {name}")
    target = (root / Path(*relative.parts)).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        raise SystemExit(f"Asset path escapes package root: {name}")
    return target


def reject_private_metadata(value, label: str) -> None:
    text = json.dumps(value, ensure_ascii=False)
    for token in ("V1.2", "baseline_v12", "checkpoint_sha256", "/home/", "gptan"):
        if token in text:
            raise SystemExit(f"{label} contains forbidden metadata: {token}")
    if '"checkpoint"' in text or '"checkpoint_path"' in text:
        raise SystemExit(f"{label} exposes PPO checkpoint metadata")



def _number(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _draw_series_panel(draw, box, title, values, color):
    x1, y1, x2, y2 = box
    draw.rounded_rectangle(box, radius=12, fill="#f8fafc", outline="#dce6ef", width=2)
    draw.text((x1 + 14, y1 + 12), title, fill="#20384d")
    left, top, right, bottom = x1 + 18, y1 + 48, x2 - 14, y2 - 30
    for index in range(5):
        y = top + (bottom - top) * index / 4
        draw.line((left, y, right, y), fill="#e5ebf0", width=1)
    valid = [value for value in values if value is not None]
    if len(valid) < 2:
        draw.text((left + 8, top + 18), "Not enough recorded values", fill="#7b8794")
        return
    low, high = min(valid), max(valid)
    if abs(high - low) < 1e-9:
        pad = max(abs(high) * 0.05, 0.5)
        low, high = low - pad, high + pad
    points = []
    count = max(1, len(values) - 1)
    for index, value in enumerate(values):
        if value is None:
            if len(points) > 1:
                draw.line(points, fill=color, width=4)
            points = []
            continue
        px = left + (right - left) * index / count
        py = bottom - (value - low) / (high - low) * (bottom - top)
        points.append((int(px), int(py)))
    if len(points) > 1:
        draw.line(points, fill=color, width=4)
    draw.text((left, bottom + 7), f"{low:.2f}", fill="#718096")
    draw.text((right - 48, bottom + 7), f"{high:.2f}", fill="#718096")


def _write_multi_chart(path, title, frames, specs):
    image = Image.new("RGB", (960, 540), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.text((26, 20), title, fill="#20384d")
    draw.text((26, 48), "Real per-frame telemetry · MetaDrive episode seed 3000", fill="#718096")
    gap, margin = 16, 24
    panel_width = (960 - 2 * margin - 2 * gap) // 3
    for index, (label, key, color) in enumerate(specs):
        x = margin + index * (panel_width + gap)
        values = [_number(row.get(key)) for row in frames]
        _draw_series_panel(draw, (x, 92, x + panel_width, 500), label, values, color)
    image.save(path, format="PNG", optimize=True)


def _write_state_preview(path, state_path, frame_count):
    with gzip.open(state_path, "rb") as stream:
        raw = stream.read()
    expected = int(frame_count) * 84 * 84 * 5
    if len(raw) != expected:
        raise SystemExit(f"State preview tensor size mismatch: expected {expected}, got {len(raw)}")
    observations = np.frombuffer(raw, dtype=np.uint8).reshape(int(frame_count), 84, 84, 5)
    frame_index = min(int(frame_count) - 1, max(0, int(frame_count * 0.15)))
    frame = observations[frame_index]
    labels = ["ROAD NETWORK", "EGO PAST", "TRAFFIC T", "TRAFFIC T-1", "TRAFFIC T-2"]
    image = Image.new("RGB", (960, 540), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.text((26, 20), "84 × 84 × 5 · REAL PPO STATE INPUT", fill="#20384d")
    draw.text((26, 48), f"Actual observation tensor · frame {frame_index + 1} / {frame_count}", fill="#718096")
    tile_size, gap, left = 132, 24, 24
    resampling = getattr(Image, "Resampling", Image).NEAREST
    for channel, label in enumerate(labels):
        x = left + channel * (tile_size + gap)
        draw.rounded_rectangle((x - 8, 112, x + tile_size + 8, 360), radius=10, fill="#f8fafc", outline="#dce6ef", width=2)
        draw.text((x, 128), label, fill="#355d7c")
        tile = Image.fromarray(frame[:, :, channel], mode="L").resize((tile_size, tile_size), resampling).convert("RGB")
        image.paste(tile, (x, 166))
    draw.text((26, 405), "Five channels are extracted from the same recorded MetaDrive episode.", fill="#718096")
    image.save(path, format="PNG", optimize=True)


def write_card_previews(temp_root, replay_root, episodes):
    episode = next((item for item in episodes if int(item["seed"]) == 3000), None)
    if episode is None:
        raise SystemExit("E06 card previews require the real seed-3000 teaching episode.")
    preview_root = APP / "assets" / "card-previews"
    preview_root.mkdir(parents=True, exist_ok=True)

    poster = safe_target(replay_root, episode["views"]["chase"]["poster"])
    shutil.copy2(poster, preview_root / "replay.jpg")

    state_path = safe_target(replay_root, episode["state_observations_binary"])
    _write_state_preview(preview_root / "state-channels.png", state_path, int(episode["frames"]))

    telemetry_path = safe_target(replay_root, episode["telemetry"])
    with gzip.open(telemetry_path, "rt", encoding="utf-8") as stream:
        telemetry = json.load(stream)
    frames = telemetry.get("frames", [])
    if len(frames) != int(episode["frames"]):
        raise SystemExit("E06 card preview telemetry frame count mismatch.")

    _write_multi_chart(
        preview_root / "action-control.png",
        "CONTINUOUS ACTION & VEHICLE CONTROL",
        frames,
        [("STEERING", "steering", "#1767ac"),
         ("THROTTLE / BRAKE", "throttle_brake", "#0f8b73"),
         ("SPEED · m/s", "speed_mps", "#6941c6")],
    )
    _write_multi_chart(
        preview_root / "risk-monitoring.png",
        "TTC · GAP · RISK MONITORING",
        frames,
        [("NET GAP · m", "net_gap_m", "#1767ac"),
         ("TTC · s", "ttc_s", "#b42318"),
         ("THW · s", "thw_s", "#0f8b73")],
    )
    shutil.copy2(temp_root / "evaluation/E06_training_return_v20.png", preview_root / "training-return.png")

    required = ["replay.jpg", "state-channels.png", "action-control.png", "risk-monitoring.png", "training-return.png"]
    for name in required:
        path = preview_root / name
        if not path.is_file() or path.stat().st_size < 1000:
            raise SystemExit(f"E06 card preview missing or too small: {path}")
    print("E06 five card thumbnails generated from real MetaDrive replay, PPO state, telemetry and training results.")



def main() -> None:
    if not PACKAGE.is_file():
        raise SystemExit(f"Required E06 V2.0 teaching package is missing: {PACKAGE}")

    with tempfile.TemporaryDirectory(prefix="e06-stage-") as temporary:
        temp = Path(temporary)
        with zipfile.ZipFile(PACKAGE) as archive:
            names = archive.namelist()
            required = {
                "asset_manifest.json",
                "assets/metadrive-replay/manifest.json",
                "evaluation/teaching_summary.json",
                "downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
                "evaluation/E06_v20_holdout_evaluation.csv",
                "evaluation/E06_v20_traffic_density_summary.csv",
                "evaluation/E06_v20_extended_test.csv",
                "evaluation/E06_validation_history_v20.csv",
                "evaluation/E06_training_return_v20.png",
                "evaluation/E06_training_outcomes_v20.png",
            }
            missing = sorted(required - set(names))
            if missing:
                raise SystemExit("E06 package is missing: " + ", ".join(missing))
            if any(name.lower().endswith(".zip") or "checkpoint" in name.lower() for name in names):
                raise SystemExit("Public E06 teaching package must not contain checkpoint or nested ZIP files.")
            for name in names:
                if name.endswith("/"):
                    continue
                target = safe_target(temp, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)

        integrity = json.loads((temp / "asset_manifest.json").read_text(encoding="utf-8"))
        if integrity.get("version") != "E06-teaching-assets-2.1":
            raise SystemExit("E06 asset package version mismatch")
        entries = integrity.get("files", [])
        if not isinstance(entries, list):
            raise SystemExit("E06 asset manifest must use a list of file records.")
        for item in entries:
            relative = item["path"]
            path = safe_target(temp, relative)
            if not path.is_file():
                raise SystemExit(f"E06 asset missing after extraction: {relative}")
            if path.stat().st_size != int(item["bytes"]) or sha256(path) != item["sha256"]:
                raise SystemExit(f"E06 asset integrity mismatch: {relative}")

        replay_root = temp / "assets/metadrive-replay"
        replay_manifest = json.loads((replay_root / "manifest.json").read_text(encoding="utf-8"))
        summary = json.loads((temp / "evaluation/teaching_summary.json").read_text(encoding="utf-8"))
        reject_private_metadata(replay_manifest, "Public replay manifest")
        reject_private_metadata(summary, "Public teaching summary")
        if replay_manifest.get("version") != "E06-teaching-assets-2.1":
            raise SystemExit("E06 replay manifest version mismatch")
        episodes = replay_manifest.get("episodes", [])
        seeds = {int(ep["seed"]) for ep in episodes}
        if seeds != REQUIRED_SEEDS:
            raise SystemExit(f"Expected exactly teaching seeds {sorted(REQUIRED_SEEDS)}, got {sorted(seeds)}")

        for episode in episodes:
            episode_id = episode["id"]
            if episode.get("state_shape") != [int(episode["frames"]), 84, 84, 5]:
                raise SystemExit(f"{episode_id} state shape mismatch")
            if episode.get("state_channel_order") != CHANNEL_ORDER:
                raise SystemExit(f"{episode_id} channel order mismatch")
            if set(episode.get("views", {}).keys()) != {"chase"}:
                raise SystemExit(f"{episode_id} should expose only the real 3D Chase view")
            for key in ("video", "poster"):
                relative = episode["views"]["chase"][key]
                if not safe_target(replay_root, relative).is_file():
                    raise SystemExit(f"{episode_id} missing chase {key}")
            telemetry_path = safe_target(replay_root, episode["telemetry"])
            state_path = safe_target(replay_root, episode["state_observations_binary"])
            if not telemetry_path.is_file() or not state_path.is_file():
                raise SystemExit(f"{episode_id} missing telemetry or state observation binary")
            with gzip.open(telemetry_path, "rt", encoding="utf-8") as stream:
                telemetry = json.load(stream)
            frames = telemetry.get("frames", [])
            expected = int(episode["frames"])
            if len(frames) != expected:
                raise SystemExit(f"{episode_id} telemetry frame count mismatch")
            if any(int(row.get("frame_index", i)) != i for i, row in enumerate(frames)):
                raise SystemExit(f"{episode_id} telemetry frame_index discontinuity")
            with gzip.open(state_path, "rb") as stream:
                state_bytes = stream.read()
            if len(state_bytes) != expected * 84 * 84 * 5:
                raise SystemExit(f"{episode_id} compressed state tensor byte count mismatch")
            reject_private_metadata(telemetry, f"{episode_id} telemetry")

        notebook_path = temp / "downloads/E06_MetaDrive_Notebook_V2.0.ipynb"
        notebook_text = notebook_path.read_text(encoding="utf-8")
        for token in ("V1.2", "/home/", "gptan"):
            if token in notebook_text:
                raise SystemExit(f"Student Notebook contains forbidden content: {token}")
        notebook = json.loads(notebook_text)
        if notebook.get("nbformat") != 4:
            raise SystemExit("Student Notebook must be nbformat 4.")
        if len(notebook.get("cells", [])) != 55:
            raise SystemExit("Student Notebook cell count mismatch.")

        # Copy only browser-visible resources into the E06 app.
        for folder in ("assets/metadrive-replay", "evaluation", "downloads"):
            source = temp / folder
            destination = APP / folder
            if destination.exists():
                shutil.rmtree(destination)
            destination.mkdir(parents=True, exist_ok=True)
            for path in source.rglob("*"):
                if path.is_dir():
                    continue
                relative = path.relative_to(source)
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)

        write_card_previews(temp, replay_root, episodes)

    package_download = APP / "downloads/E06_MetaDrive_Teaching_Assets.zip"
    shutil.copy2(PACKAGE, package_download)

    legacy_index = APP / "index.html"
    legacy_index.write_text("""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><meta http-equiv="refresh" content="0;url=../e06-lab.html?rev=20261206-2"><link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='12' fill='%232b6cb0'/%3E%3Cpath d='M13 47V17h8l11 14 11-14h8v30h-8V29L32 43 21 29v18z' fill='white'/%3E%3C/svg%3E"><title>E06 · 实验目录</title></head>
<body><p>E06 已统一为“在线实验探索”和“Notebook 下载与运行”两种学习载体。<a href="../e06-lab.html">进入 E06 实验目录</a>。</p><script>location.replace("../e06-lab.html?rev=20261206-2");</script></body></html>""", encoding="utf-8")

    print("E06 V2.0 teaching assets staged and SHA256 verified.")
    print("Download package:", package_download)
    print("Episodes:", len(episodes), "· seeds:", ", ".join(str(x) for x in sorted(REQUIRED_SEEDS)))
    print("Notebook:", APP / "downloads/E06_MetaDrive_Notebook_V2.0.ipynb")
    print("Public assets contain no PPO checkpoint or historical baseline comparison.")


if __name__ == "__main__":
    main()
