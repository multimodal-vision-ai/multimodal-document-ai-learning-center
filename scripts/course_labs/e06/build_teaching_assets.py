#!/usr/bin/env python3
"""Build a student-facing E06 V2.0 teaching asset package from the supplied results ZIP.

This script does not train PPO or load model weights. It converts already recorded
MetaDrive videos, telemetry, and NPZ observations into browser-friendly assets.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np


CORE_SEEDS = (3000, 3001, 3105, 3114)
POSTER_TIMES = {3000: 23.6, 3001: 15.1, 3105: 17.4, 3114: 31.1}
CHANNEL_ORDER = ["road_network", "past_pos", "traffic_t", "traffic_t-1", "traffic_t-2"]
TRAINING_KEYS = (
    "run_profile", "requested_updates", "steps_per_update", "requested_timesteps",
    "actual_model_timesteps", "training_wall_time_seconds", "training_num_scenarios",
    "curriculum_enabled", "curriculum_densities", "reward_profile", "safety_penalty_max",
    "learning_rate", "batch_size", "n_steps", "n_epochs", "gamma", "gae_lambda",
    "clip_range", "target_kl", "ent_coef", "cnn_features_dim",
)


def safe_name(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe ZIP path: {name}")
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_ffmpeg() -> str:
    import shutil as _shutil
    path = _shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError("FFmpeg is required to optimize the 3D teaching videos.") from exc


def extract_zip(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            relative = safe_name(info.filename)
            if info.is_dir():
                continue
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def read_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def transcode_video(ffmpeg: str, source: Path, output: Path, poster: Path, poster_time: float) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    poster.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-vf", "scale=768:-2:flags=lanczos,fps=10",
        "-c:v", "libx264", "-preset", "medium", "-crf", "28",
        "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(output),
    ], check=True)
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-ss", str(poster_time), "-i", str(output), "-frames:v", "1", "-q:v", "2", str(poster),
    ], check=True)
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"Video transcode produced no output: {output}")
    if not poster.is_file() or poster.stat().st_size == 0:
        raise RuntimeError(f"Poster extraction produced no output: {poster}")


def public_episode(source: dict, output_root: Path, source_root: Path, ffmpeg: str) -> dict:
    seed = int(source["seed"])
    if seed not in CORE_SEEDS:
        raise ValueError(f"Unexpected teaching seed: {seed}")
    episode_id = f"seed-{seed}"
    telemetry_path = source_root / "metadrive_replay" / source["telemetry"]
    state_path = source_root / "metadrive_replay" / source["state_observations"]
    chase = source.get("views", {}).get("chase")
    if not chase:
        raise ValueError(f"Seed {seed} has no real 3D Chase video.")
    video_source = source_root / "metadrive_replay" / chase["video"]
    poster_source = source_root / "metadrive_replay" / chase["poster"]
    for path in (telemetry_path, state_path, video_source, poster_source):
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Missing E06 source asset: {path}")

    telemetry = json.loads(telemetry_path.read_text(encoding="utf-8"))
    frames = telemetry.get("frames", [])
    frame_count = int(source["frames"])
    if len(frames) != frame_count:
        raise ValueError(f"Seed {seed} telemetry frame count mismatch.")
    if any(int(frame.get("frame_index", i)) != i for i, frame in enumerate(frames)):
        raise ValueError(f"Seed {seed} frame_index is not continuous.")
    if any(int(frame.get("step", i + 1)) != i + 1 for i, frame in enumerate(frames)):
        raise ValueError(f"Seed {seed} step is not continuous.")

    npz = np.load(state_path, allow_pickle=False)
    observations = npz["observations"]
    if observations.dtype != np.uint8 or list(observations.shape) != [frame_count, 84, 84, 5]:
        raise ValueError(f"Seed {seed} state observation shape/dtype mismatch.")

    video_rel = f"episodes/{episode_id}-chase.mp4"
    poster_rel = f"posters/{episode_id}-poster.jpg"
    video_out = output_root / video_rel
    poster_out = output_root / poster_rel
    transcode_video(ffmpeg, video_source, video_out, poster_out, POSTER_TIMES[seed])

    # Keep only telemetry fields used by the teaching UI; never publish model identifiers.
    for key in ("checkpoint", "checkpoint_sha256", "views", "state_observations"):
        telemetry.pop(key, None)
    telemetry["teaching_note"] = "Per-frame telemetry from the same real MetaDrive episode as the 3D Chase video."
    telemetry_rel = f"telemetry/{episode_id}.json.gz"
    telemetry_bytes = json.dumps(telemetry, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (output_root / telemetry_rel).write_bytes(gzip.compress(telemetry_bytes, compresslevel=9, mtime=0))

    state_rel = f"state/{episode_id}.bin.gz"
    (output_root / state_rel).write_bytes(gzip.compress(observations.tobytes(order="C"), compresslevel=9, mtime=0))

    role = {
        3000: "collision_case",
        3001: "supplementary_collision_case",
        3105: "safe_arrival_case",
        3114: "risky_arrival_case",
    }[seed]
    split = "holdout" if seed in (3000, 3001) else "extended_test_supplementary"
    return {
        "id": episode_id,
        "seed": seed,
        "outcome": source["outcome"],
        "teaching_role": role,
        "evaluation_split": split,
        "included_in_original_holdout": seed in (3000, 3001),
        "traffic_density": source.get("traffic_density"),
        "safety_penalty_max": source.get("safety_penalty_max"),
        "deterministic": bool(source.get("deterministic", True)),
        "fps": 10.0,
        "frames": frame_count,
        "duration_s": round((frame_count - 1) / 10.0, 1),
        "views": {
            "chase": {
                "video": video_rel,
                "poster": poster_rel,
                "width": 768,
                "height": 432,
                "frames": frame_count,
                "label": "真实 MetaDrive 3D 跟车视角",
            }
        },
        "telemetry": telemetry_rel,
        "state_observations_binary": state_rel,
        "state_shape": [frame_count, 84, 84, 5],
        "state_dtype": "uint8",
        "state_channel_order": CHANNEL_ORDER,
        "metrics": source["metrics"],
        "events": source.get("events", []),
    }


def build(args: argparse.Namespace) -> Path:
    source_zip = args.results_zip.expanduser().resolve()
    notebook_path = args.notebook.expanduser().resolve()
    if not source_zip.is_file():
        raise FileNotFoundError(source_zip)
    if not notebook_path.is_file():
        raise FileNotFoundError(notebook_path)

    notebook_text = notebook_path.read_text(encoding="utf-8")
    for forbidden in ("V1.2", "/home/", "gptan"):
        if forbidden in notebook_text:
            raise ValueError(f"Student Notebook contains forbidden content: {forbidden}")
    notebook = json.loads(notebook_text)
    if notebook.get("nbformat") != 4:
        raise ValueError("Student Notebook is not nbformat 4.")

    ffmpeg = find_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="e06-source-") as source_tmp, tempfile.TemporaryDirectory(prefix="e06-assets-") as assets_tmp:
        source_root = Path(source_tmp)
        extract_zip(source_zip, source_root)
        manifest_path = source_root / "metadrive_replay" / "manifest.json"
        summary_path = source_root / "evaluation" / "E06_v20_run_summary.json"
        if not summary_path.is_file():
            summary_path = source_root / "E06_v20_run_summary.json"
        if not manifest_path.is_file() or not summary_path.is_file():
            raise FileNotFoundError("Input ZIP must contain metadrive_replay/manifest.json and E06_v20_run_summary.json.")
        source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        by_seed = {int(ep["seed"]): ep for ep in source_manifest.get("episodes", [])}
        missing = sorted(set(CORE_SEEDS) - set(by_seed))
        if missing:
            raise ValueError(f"Input ZIP is missing teaching seeds: {missing}")

        package_root = Path(assets_tmp)
        stage = package_root / "assets" / "metadrive-replay"
        for folder in ("episodes", "posters", "telemetry", "state"):
            (stage / folder).mkdir(parents=True, exist_ok=True)
        episodes = [public_episode(by_seed[seed], stage, source_root, ffmpeg) for seed in CORE_SEEDS]

        public_manifest = {
            "version": "E06-teaching-assets-2.1",
            "simulator": "MetaDrive 0.4.3",
            "policy": "E06 PPO V2.0 selected policy; model weights are not distributed",
            "training_profile": source_manifest.get("training_profile"),
            "reward_profile": source_manifest.get("reward_profile"),
            "deterministic": True,
            "capture_method": {
                "chase": "MetaDrive 0.4.3 Panda3D BaseEnv.capture()",
                "observation": "Generated from saved real 84x84x5 PPO observation tensors; not an RGB camera.",
            },
            "episodes": episodes,
            "teaching_note": (
                "Seeds 3000 and 3001 are holdout examples; seeds 3105 and 3114 are supplementary "
                "extended-test teaching episodes and are not included in the original five-seed "
                "holdout statistics. Videos, telemetry, and state tensors refer to the same episode."
            ),
        }
        (stage / "manifest.json").write_text(json.dumps(public_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        evaluation = package_root / "evaluation"
        evaluation.mkdir()
        training = source_summary.get("training", {})
        public_training = {key: training[key] for key in TRAINING_KEYS if key in training}
        validation_path = source_root / "evaluation" / "E06_validation_summary_v20.csv"
        if not validation_path.is_file():
            validation_path = source_root / "E06_validation_summary_v20.csv"
        validation_rows = read_csv_rows(validation_path) if validation_path.is_file() else []
        validation_public = []
        for row in validation_rows:
            row.pop("checkpoint", None)
            row["became_best_so_far"] = row.pop("selected_as_best", "False")
            validation_public.append(row)
        write_csv(evaluation / "E06_validation_history_v20.csv", validation_public)

        for filename in (
            "E06_v20_holdout_evaluation.csv",
            "E06_v20_traffic_density_summary.csv",
            "E06_v20_extended_test.csv",
            "E06_training_return_v20.png",
            "E06_training_outcomes_v20.png",
        ):
            source = source_root / "evaluation" / filename
            if not source.is_file():
                source = source_root / filename
            if source.is_file():
                shutil.copy2(source, evaluation / filename)

        public_summary = {
            "schema_version": "E06-teaching-summary-2.1",
            "simulator": "MetaDrive 0.4.3",
            "training": public_training,
            "holdout_summary": source_summary.get("v20_holdout_summary"),
            "density_test_summary": source_summary.get("density_test_summary", []),
            "extended_test_summary": source_summary.get("extended_test_summary"),
            "validation_history": validation_public,
            "episodes": [
                {
                    "seed": ep["seed"],
                    "outcome": ep["outcome"],
                    "teaching_role": ep["teaching_role"],
                    "frames": ep["frames"],
                    "route_completion": ep["metrics"].get("route_completion"),
                    "risk_exposure_ratio": ep["metrics"].get("risk_exposure_ratio"),
                }
                for ep in episodes
            ],
            "teaching_notes": [
                "PPO policy input is MetaDrive 84x84x5 observation, not RGB camera frames.",
                "E04 monocular road-distance estimates are not concatenated into the PPO observation.",
                "Risk monitoring uses MetaDrive simulator state ground truth.",
                "TTC is a longitudinal constant-relative-speed estimate, not collision probability.",
                "THW is net gap divided by ego speed and is distinct from TTC.",
                "Risk exposure ratio is not collision probability.",
                "Replay videos are pre-recorded local MetaDrive simulations, not live browser simulations.",
                "The five-episode holdout result and four curated teaching episodes are different groups.",
            ],
        }
        (evaluation / "teaching_summary.json").write_text(json.dumps(public_summary, ensure_ascii=False, indent=2), encoding="utf-8")

        downloads = package_root / "downloads"
        downloads.mkdir()
        shutil.copy2(notebook_path, downloads / "E06_MetaDrive_Notebook_V2.0.ipynb")

        files = []
        for path in sorted(package_root.rglob("*")):
            if path.is_file():
                files.append({
                    "path": path.relative_to(package_root).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": sha256(path),
                })
        (package_root / "asset_manifest.json").write_text(
            json.dumps({"version": "E06-teaching-assets-2.1", "files": files}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(package_root.rglob("*")):
                if path.is_file():
                    archive.write(path, arcname=path.relative_to(package_root).as_posix())

    print("E06 teaching asset package:", output)
    print("Size:", f"{output.stat().st_size / (1024 * 1024):.2f} MB")
    print("Episodes:", ", ".join(str(x) for x in CORE_SEEDS))
    print("No PPO checkpoint is included.")
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-zip", type=Path, required=True, help="Uploaded final V2.0 teaching ZIP")
    parser.add_argument("--notebook", type=Path, required=True, help="Sanitized V2.0 student Notebook")
    parser.add_argument("--output", type=Path, default=Path("E06-teaching-assets.zip"))
    args = parser.parse_args()
    build(args)


if __name__ == "__main__":
    main()
