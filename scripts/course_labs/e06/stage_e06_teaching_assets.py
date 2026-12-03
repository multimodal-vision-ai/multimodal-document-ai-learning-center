#!/usr/bin/env python3
"""Stage and verify the single-file E06 V2.0 teaching asset package for MkDocs."""
from __future__ import annotations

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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_target(root: Path, name: str) -> Path:
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise SystemExit(f"Unsafe path in E06 asset package: {name}")
    target = (root / Path(*relative.parts)).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        raise SystemExit(f"Asset path escapes staging directory: {name}")
    return target


def main() -> None:
    if not PACKAGE.is_file():
        print("E06 V2.0 teaching asset package not present; staging deferred.")
        return

    with tempfile.TemporaryDirectory(prefix="e06-stage-") as temporary:
        temp = Path(temporary)
        with zipfile.ZipFile(PACKAGE) as archive:
            names = archive.namelist()
            required = {
                "asset_manifest.json",
                "assets/metadrive-replay/manifest.json",
                "evaluation/teaching_summary.json",
                "downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
            }
            missing = sorted(required - set(names))
            if missing:
                raise SystemExit("E06 teaching ZIP is missing: " + ", ".join(missing))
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
        for relative, metadata in integrity.get("files", {}).items():
            path = safe_target(temp, relative)
            if not path.is_file():
                raise SystemExit(f"E06 asset missing after extraction: {relative}")
            if path.stat().st_size != int(metadata["bytes"]) or sha256(path) != metadata["sha256"]:
                raise SystemExit(f"E06 asset integrity mismatch: {relative}")

        replay_manifest = json.loads(
            (temp / "assets/metadrive-replay/manifest.json").read_text(encoding="utf-8")
        )
        if replay_manifest.get("version") != "E06-teaching-assets-2.1":
            raise SystemExit("E06 replay manifest version mismatch")
        for episode in replay_manifest.get("episodes", []):
            telemetry = safe_target(temp / "assets/metadrive-replay", episode["telemetry"])
            if not telemetry.is_file():
                raise SystemExit(f"Missing telemetry for {episode.get('id')}")
            for view_name in ("chase", "observation"):
                view = episode.get("views", {}).get(view_name)
                if not view:
                    raise SystemExit(f"{episode.get('id')} is missing {view_name} view")
                for key in ("video", "poster"):
                    if not safe_target(temp / "assets/metadrive-replay", view[key]).is_file():
                        raise SystemExit(f"Missing {view_name} {key} for {episode.get('id')}")
            state_file = episode.get("state_observations_binary")
            if not state_file or not safe_target(temp / "assets/metadrive-replay", state_file).is_file():
                raise SystemExit(f"Missing browser observation tensor for {episode.get('id')}")

        APP.mkdir(parents=True, exist_ok=True)
        for folder in ("assets/metadrive-replay", "evaluation", "downloads"):
            source = temp / folder
            destination = APP / folder
            destination.mkdir(parents=True, exist_ok=True)
            for path in source.rglob("*"):
                if path.is_dir():
                    continue
                relative = path.relative_to(source)
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)

    print("E06 V2.0 teaching assets staged and SHA256 verified.")
    print("Episodes:", len(replay_manifest.get("episodes", [])))
    print("Notebook:", APP / "downloads/E06_MetaDrive_Notebook_V2.0.ipynb")


if __name__ == "__main__":
    main()
