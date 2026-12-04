#!/usr/bin/env python3
"""Stage and verify the E06 V2.0 browser teaching assets for MkDocs."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import shutil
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

    package_download = APP / "downloads/E06_MetaDrive_Teaching_Assets.zip"
    shutil.copy2(PACKAGE, package_download)

    print("E06 V2.0 teaching assets staged and SHA256 verified.")
    print("Download package:", package_download)
    print("Episodes:", len(episodes), "· seeds:", ", ".join(str(x) for x in sorted(REQUIRED_SEEDS)))
    print("Notebook:", APP / "downloads/E06_MetaDrive_Notebook_V2.0.ipynb")
    print("Public assets contain no PPO checkpoint or historical baseline comparison.")


if __name__ == "__main__":
    main()
