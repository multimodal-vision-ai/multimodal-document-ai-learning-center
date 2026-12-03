#!/usr/bin/env python3
"""Build a student-facing E06 V2.0 teaching asset ZIP from real MetaDrive results.

This utility does not train or load PPO. It converts recorded NPZ observations to
browser-friendly gzip bytes and an explicitly labelled 84x84x5 observation replay.
The source results remain unchanged.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np
from PIL import Image, ImageDraw

DEFAULT_RESULTS = (
    Path.home()
    / "projects/metadrive/notebooks/E06_Distance_Demo/outputs_e06_v20/20261203_112902"
)
CHANNEL_ORDER = [
    "road_network", "past_pos", "traffic_t", "traffic_t-1", "traffic_t-2"
]
CHANNEL_LABELS = [
    "0 Road network", "1 Ego past position", "2 Traffic t",
    "3 Traffic t-1", "4 Traffic t-2",
]
TEACHING_ROLES = {
    3000: "collision_case",
    3001: "additional_collision_case",
    3105: "safe_arrival_case",
    3114: "risky_arrival_case",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ffmpeg_executable() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        executable = shutil.which("ffmpeg")
        if executable:
            return executable
    raise RuntimeError(
        "FFmpeg not found. Install imageio-ffmpeg in the metadrive environment."
    )


def panel_frame(observation_hwc: np.ndarray, telemetry_row: dict, frame_index: int) -> Image.Image:
    if observation_hwc.shape != (84, 84, 5):
        raise ValueError(f"Unexpected observation shape: {observation_hwc.shape}")

    scale, header, footer = 3, 38, 48
    tile = 84 * scale
    canvas = Image.new("RGB", (tile * 5, header + tile + footer), (246, 248, 250))
    draw = ImageDraw.Draw(canvas)
    draw.text((10, 8), "MetaDrive PPO observation · 84x84x5 · not an RGB camera", fill=(25, 43, 58))

    for channel, label in enumerate(CHANNEL_LABELS):
        plane = Image.fromarray(observation_hwc[:, :, channel], mode="L")
        plane = plane.resize((tile, tile), Image.Resampling.NEAREST)
        canvas.paste(plane.convert("RGB"), (channel * tile, header))
        draw.text((channel * tile + 5, header - 18), label, fill=(35, 52, 68))

    gap = telemetry_row.get("net_gap_m")
    ttc = telemetry_row.get("ttc_s")
    risk = telemetry_row.get("risk_level", "NO_TARGET")
    gap_text = "N/A" if gap is None else f"{float(gap):.2f} m"
    ttc_text = "N/A" if ttc is None else f"{float(ttc):.2f} s"
    step = telemetry_row.get("step", frame_index + 1)
    draw.rectangle((0, header + tile, tile * 5, header + tile + footer), fill=(32, 48, 64))
    draw.text(
        (12, header + tile + 16),
        f"Step {step} | Net gap {gap_text} | TTC {ttc_text} | Risk {risk}",
        fill=(255, 255, 255),
    )
    return canvas


class RawVideoWriter:
    def __init__(self, path: Path, fps: float, size: tuple[int, int], crf: int = 25):
        self.path = path
        width, height = size
        self.process = subprocess.Popen(
            [
                ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{width}x{height}", "-r", f"{fps:.8f}", "-i", "-",
                "-an", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path),
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.count = 0

    def write(self, image: Image.Image) -> None:
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
        self.process.stdin.write(rgb.tobytes())
        self.count += 1

    def close(self) -> None:
        if self.process.stdin:
            self.process.stdin.close()
        stderr = self.process.stderr.read().decode("utf-8", errors="replace")
        code = self.process.wait()
        if code:
            raise RuntimeError(f"FFmpeg failed: {stderr[-2000:]}")


def stable_chase_poster(video: Path, poster: Path, fps: float) -> None:
    # Avoid the MetaDrive startup logo: choose a stable frame around five seconds.
    seconds = 5.0 if video.stat().st_size > 0 else 0.0
    subprocess.run(
        [
            ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", str(seconds), "-i", str(video), "-frames:v", "1",
            "-q:v", "3", str(poster),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def safe_zip_name(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe asset path: {value}")
    return str(path)


def build(args: argparse.Namespace) -> Path:
    results_dir = args.results_dir.expanduser().resolve()
    replay_dir = results_dir / "metadrive_replay"
    teaching_manifest_path = replay_dir / "E06_v20_teaching_manifest.json"
    manifest_path = (
        teaching_manifest_path if teaching_manifest_path.is_file()
        else replay_dir / "manifest.json"
    )
    notebook_path = args.notebook.expanduser().resolve()

    for required in (manifest_path, results_dir / "E06_v20_run_summary.json", notebook_path):
        if not required.is_file():
            raise FileNotFoundError(f"Required E06 teaching input is missing: {required}")

    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    episodes = [
        dict(item) for item in source_manifest.get("episodes", [])
        if str(item.get("model_label", "")).startswith("V2.0")
    ]
    if not episodes:
        raise RuntimeError("No V2.0 episodes were found in metadrive_replay/manifest.json")

    # Prefer the requested teaching cases; keep any existing V2.0 collision episode.
    seeds = {int(item["seed"]) for item in episodes}
    missing = sorted({3000, 3105, 3114} - seeds)
    if missing:
        raise RuntimeError(
            "Missing teaching episodes " + ", ".join(map(str, missing))
            + ". Record these seeds in the V2.0 Notebook before packaging."
        )

    stage = Path(tempfile.mkdtemp(prefix="e06-teaching-assets-"))
    assets_root = stage / "assets" / "metadrive-replay"
    for folder in ("episodes", "telemetry", "posters", "state", "state_panels"):
        (assets_root / folder).mkdir(parents=True, exist_ok=True)
    (stage / "evaluation").mkdir(parents=True, exist_ok=True)
    (stage / "downloads").mkdir(parents=True, exist_ok=True)

    public_episodes = []
    for item in sorted(episodes, key=lambda row: int(row["seed"])):
        seed = int(item["seed"])
        episode_id = str(item["id"])
        telemetry_rel = safe_zip_name(item["telemetry"])
        state_rel = safe_zip_name(item["state_observations"])
        telemetry_src = replay_dir / telemetry_rel
        state_src = replay_dir / state_rel
        if not telemetry_src.is_file() or not state_src.is_file():
            raise FileNotFoundError(
                f"Episode {episode_id} requires telemetry and NPZ observations."
            )

        telemetry = json.loads(telemetry_src.read_text(encoding="utf-8"))
        telemetry_frames = telemetry.get("frames", [])
        archive = np.load(state_src, allow_pickle=False)
        observations = archive["observations"]
        channel_order = archive["channel_order"].astype(str).tolist()

        if observations.ndim != 4 or observations.shape[1:] != (84, 84, 5):
            raise ValueError(f"{episode_id}: expected (T,84,84,5), got {observations.shape}")
        if len(observations) != len(telemetry_frames) or len(observations) != int(item["frames"]):
            raise ValueError(
                f"{episode_id}: video/telemetry/state frame mismatch "
                f"({item['frames']}/{len(telemetry_frames)}/{len(observations)})"
            )
        if channel_order != CHANNEL_ORDER:
            raise ValueError(f"{episode_id}: unexpected channel order {channel_order}")

        # Copy the synchronized telemetry unchanged.
        shutil.copy2(telemetry_src, assets_root / telemetry_rel)

        # Copy the real 3D chase video; do not publish the incomplete road-only capture.
        chase = item.get("views", {}).get("chase")
        if not chase:
            raise RuntimeError(f"{episode_id}: no real 3D chase video is available")
        chase_rel = safe_zip_name(chase["video"])
        chase_src = replay_dir / chase_rel
        if not chase_src.is_file():
            raise FileNotFoundError(chase_src)
        shutil.copy2(chase_src, assets_root / chase_rel)

        chase_poster_rel = safe_zip_name(chase.get("poster", f"posters/{episode_id}-chase.jpg"))
        chase_poster = assets_root / chase_poster_rel
        chase_poster.parent.mkdir(parents=True, exist_ok=True)
        stable_chase_poster(chase_src, chase_poster, float(item.get("fps", 10.0)))

        fps = float(item.get("fps", 10.0))
        observation_video_rel = f"episodes/{episode_id}-observation.mp4"
        observation_poster_rel = f"posters/{episode_id}-observation.jpg"
        observation_video = assets_root / observation_video_rel
        observation_poster = assets_root / observation_poster_rel

        writer = None
        poster_index = min(len(observations) - 1, max(0, int(round(5.0 * fps))))
        for index, observation in enumerate(observations):
            row = telemetry_frames[index]
            frame = panel_frame(observation, row, index)
            if writer is None:
                writer = RawVideoWriter(observation_video, fps, frame.size)
            writer.write(frame)
            if index == poster_index:
                frame.save(observation_poster, quality=90)
        if writer is None:
            raise RuntimeError(f"{episode_id}: no observation frames")
        writer.close()

        # Browser-friendly binary: uint8, C-order [T,84,84,5], gzip-compressed.
        binary_rel = f"state/{episode_id}-observations.bin.gz"
        binary_path = assets_root / binary_rel
        with gzip.open(binary_path, "wb", compresslevel=6) as stream:
            stream.write(np.ascontiguousarray(observations, dtype=np.uint8).tobytes(order="C"))

        # Four real five-channel stills for preview cards and teaching callouts.
        panel_indices = sorted(set([0, len(observations) // 3, 2 * len(observations) // 3, len(observations) - 1]))
        panel_paths = []
        for index in panel_indices:
            panel_rel = f"state_panels/{episode_id}-frame-{index:04d}.png"
            panel_path = assets_root / panel_rel
            panel_frame(observations[index], telemetry_frames[index], index).save(panel_path)
            panel_paths.append(panel_rel)

        public_item = {
            key: value for key, value in item.items()
            if key not in {"view_errors", "views", "state_observations"}
        }
        public_item["teaching_role"] = TEACHING_ROLES.get(seed, "supplementary_case")
        public_item["telemetry"] = telemetry_rel
        public_item["views"] = {
            "chase": {
                "video": chase_rel,
                "poster": chase_poster_rel,
                "width": int(chase.get("width", 960)),
                "height": int(chase.get("height", 540)),
                "frames": int(chase.get("frames", len(observations))),
                "label": "3D 跟车视角",
            },
            "observation": {
                "video": observation_video_rel,
                "poster": observation_poster_rel,
                "width": 1260,
                "height": 338,
                "frames": int(len(observations)),
                "label": "84×84×5 鸟瞰观测回放",
            },
        }
        public_item["state_observations_binary"] = binary_rel
        public_item["state_shape"] = [int(x) for x in observations.shape]
        public_item["state_dtype"] = "uint8"
        public_item["state_channel_order"] = channel_order
        public_item["state_panels"] = panel_paths
        public_episodes.append(public_item)

    public_manifest = {
        "version": "E06-teaching-assets-2.1",
        "simulator": "MetaDrive 0.4.3",
        "policy": "E06 PPO V2.0 selected checkpoint",
        "checkpoint": source_manifest.get("checkpoint", "E06_ppo_selected_v20.zip"),
        "checkpoint_sha256": source_manifest.get("checkpoint_sha256"),
        "deterministic": True,
        "capture_method": {
            "chase": "MetaDrive 0.4.3 Panda3D BaseEnv.capture()",
            "observation": "Generated from the saved real 84x84x5 PPO observation tensor; not an RGB camera.",
        },
        "episodes": public_episodes,
        "teaching_note": (
            "These episodes are selected for teaching different driving outcomes. "
            "They are not a model leaderboard or a V1.2 performance comparison."
        ),
    }
    (assets_root / "manifest.json").write_text(
        json.dumps(public_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Publish only V2.0 teaching metrics; do not include V1.2 comparison tables.
    summary = json.loads((results_dir / "E06_v20_run_summary.json").read_text(encoding="utf-8"))
    teaching_summary = {
        "schema_version": "E06-teaching-summary-2.1",
        "simulator": "MetaDrive 0.4.3",
        "training": summary.get("training", {}),
        "v20_holdout_summary": summary.get("v20_holdout_summary"),
        "density_test_summary": summary.get("density_test_summary", []),
        "extended_test_summary": summary.get("extended_test_summary"),
        "validation_summary": [],
        "episodes": [
            {
                "seed": e["seed"], "teaching_role": e["teaching_role"],
                "outcome": e["outcome"], "metrics": e.get("metrics", {}),
            }
            for e in public_episodes
        ],
        "interpretation": (
            "用于教学过程分析；训练、验证和测试结果描述本次运行，不用于证明相对其他版本的性能优劣。"
        ),
    }
    validation_csv = results_dir / "E06_validation_summary_v20.csv"
    if validation_csv.is_file():
        with validation_csv.open("r", encoding="utf-8-sig", newline="") as stream:
            teaching_summary["validation_summary"] = list(csv.DictReader(stream))
    (stage / "evaluation" / "teaching_summary.json").write_text(
        json.dumps(teaching_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for filename in (
        "E06_training_return_v20.png",
        "E06_training_outcomes_v20.png",
        "E06_v20_holdout_evaluation.csv",
        "E06_v20_traffic_density_summary.csv",
        "E06_v20_extended_test.csv",
        "E06_validation_summary_v20.csv",
    ):
        source = results_dir / filename
        if source.is_file():
            shutil.copy2(source, stage / "evaluation" / filename)

    shutil.copy2(notebook_path, stage / "downloads" / "E06_MetaDrive_Notebook_V2.0.ipynb")

    # Integrity manifest covers every staged file except itself.
    files = {}
    for path in sorted(stage.rglob("*")):
        if path.is_file():
            relative = path.relative_to(stage).as_posix()
            files[relative] = {"bytes": path.stat().st_size, "sha256": sha256(path)}
    (stage / "asset_manifest.json").write_text(
        json.dumps({"version": "E06-teaching-assets-2.1", "files": files}, indent=2),
        encoding="utf-8",
    )

    output = args.output.expanduser().resolve()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive_zip:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                archive_zip.write(path, arcname=path.relative_to(stage).as_posix())
    shutil.rmtree(stage, ignore_errors=True)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--notebook", type=Path, required=True, help="Executed V2.0.2 Notebook file")
    parser.add_argument(
        "--output", type=Path,
        default=Path("E06_MetaDrive_V2.0_teaching_assets.zip"),
    )
    args = parser.parse_args()
    output = build(args)
    print("E06 teaching asset package:", output)
    print("Size:", f"{output.stat().st_size / (1024 * 1024):.2f} MB")
    print("Upload this single ZIP to:")
    print("scripts/course_labs/e06/E06-teaching-assets.zip")


if __name__ == "__main__":
    main()
