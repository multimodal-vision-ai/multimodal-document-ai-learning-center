#!/usr/bin/env python3
"""Generate real MetaDrive 0.4.3 PPO replay videos and synchronized telemetry.

Inference/recording only. Loads the executed E06 V1.2 Notebook definitions and
E06_ppo_selected.zip; this script never trains or fine-tunes a policy.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "docs/resources/course-labs/intelligent-perception/e06-app"
NOTEBOOK = APP / "downloads/E06_MetaDrive_Notebook_V1.2.ipynb"
DEFAULT_RESULTS = Path.home() / "projects/metadrive/notebooks/E06_Distance_Demo/outputs_e06_v12"
SIM_VERSION = "0.4.3"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def truth(value) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def finite(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def load_v12_runtime(notebook_path: Path, results_dir: Path):
    nb = json.loads(notebook_path.read_text(encoding="utf-8"))
    markers = [
        "# 00.1 环境与依赖检查",
        "# 00.3 V1.2 参数区",
        "# 01.1 带仿真测距与安全奖励的 MetaDrive 环境",
        "# 05.1 按 PPT 结构实现 CNN 特征提取器",
    ]
    cells = {}
    for cell in nb.get("cells", []):
        if cell.get("cell_type") != "code":
            continue
        source = "".join(cell.get("source", []))
        for marker in markers:
            if source.lstrip().startswith(marker):
                cells[marker] = source
    missing = [m for m in markers if m not in cells]
    if missing:
        raise RuntimeError("V1.2 Notebook runtime cells missing: " + ", ".join(missing))

    # Use the actual __main__ namespace because SB3's saved policy references
    # __main__.E06CNNFeaturesExtractor during PPO.load().
    namespace = globals()
    old_cwd = Path.cwd()
    try:
        os.chdir(results_dir.parent)
        for marker in markers:
            exec(compile(cells[marker], str(notebook_path) + ":" + marker, "exec"), namespace)
    finally:
        os.chdir(old_cwd)
    namespace["OUTPUT_DIR"] = results_dir
    return namespace


def select_seeds(holdout_csv: Path) -> list[int]:
    with holdout_csv.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise RuntimeError("E06_holdout_evaluation.csv is empty")
    seeds = []
    by_seed = {int(float(r["seed"])): r for r in rows if r.get("seed")}
    if 3000 in by_seed:
        seeds.append(3000)
    ordered = (
        [int(float(r["seed"])) for r in rows if truth(r.get("arrive_dest", ""))]
        + [int(float(r["seed"])) for r in rows if truth(r.get("crash_vehicle", ""))]
    )
    for seed in ordered:
        if seed not in seeds:
            seeds.append(seed)
        if len(seeds) >= 3:
            break
    return seeds or [int(float(rows[0]["seed"]))]


def ffmpeg_path() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    raise RuntimeError("FFmpeg not found. Install imageio-ffmpeg in the metadrive environment or install system ffmpeg.")


class VideoWriter:
    def __init__(self, path: Path, fps: float, size: tuple[int, int]):
        self.path = path
        w, h = size
        command = [
            ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
            "-r", f"{fps:.8f}", "-i", "-", "-an", "-c:v", "libx264",
            "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(path),
        ]
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        self.count = 0
        self.size = size

    def write(self, frame: Image.Image):
        arr = np.asarray(frame.convert("RGB"), dtype=np.uint8)
        if arr.shape != (self.size[1], self.size[0], 3):
            raise ValueError(f"Unexpected frame shape: {arr.shape}")
        self.proc.stdin.write(arr.tobytes())
        self.count += 1

    def close(self):
        if self.proc.stdin:
            self.proc.stdin.close()
        err = self.proc.stderr.read().decode("utf-8", errors="replace") if self.proc.stderr else ""
        code = self.proc.wait()
        if code:
            raise RuntimeError(f"FFmpeg failed for {self.path.name}: {err[-1500:]}")


def capture(view: str, raw_env, observation, path: Path) -> Image.Image:
    if view == "chase":
        raw_env.capture(str(path))  # Panda3D main-camera frame.
        size = (960, 540)
    else:
        observation.get_screenshot(str(path))  # Real TopDownMultiChannel Pygame frame.
        size = (720, 720)
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"No {view} screenshot was created")
    with Image.open(path) as im:
        frame = ImageOps.pad(im.convert("RGB"), size, method=Image.Resampling.LANCZOS, color=(12, 18, 26))
    arr = np.asarray(frame)
    if arr.std() < 1.0 or arr.max() < 4:
        raise RuntimeError(f"{view} screenshot is blank/black")
    return frame


def holdout_check(seed: int, metrics: dict, holdout_csv: Path) -> dict:
    with holdout_csv.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    row = next((r for r in rows if int(float(r["seed"])) == seed), None)
    if row is None:
        return {"found": False, "matches": False, "differences": ["seed not found in original holdout CSV"]}
    checks = {
        "steps": (metrics["steps"], int(float(row["steps"]))),
        "arrive_dest": (metrics["arrive_dest"], truth(row["arrive_dest"])),
        "crash_vehicle": (metrics["crash_vehicle"], truth(row["crash_vehicle"])),
        "out_of_road": (metrics["out_of_road"], truth(row["out_of_road"])),
    }
    diffs = [f"{k}: replay={a!r}, holdout={b!r}" for k, (a, b) in checks.items() if a != b]
    for key in ("route_completion", "risk_exposure_ratio"):
        a, b = finite(metrics.get(key)), finite(row.get(key))
        if a is not None and b is not None and not math.isclose(a, b, rel_tol=1e-3, abs_tol=1e-3):
            diffs.append(f"{key}: replay={a:.6f}, holdout={b:.6f}")
    return {"found": True, "matches": not diffs, "differences": diffs}


def run_episode(ns, model, seed: int, views: list[str], out: Path, max_steps: int, probe: bool):
    config = dict(ns["BASE_CONFIG"])
    wrapped = ns["make_env"](seed=seed, overrides={"use_render": True, "window_size": (1280, 720)})
    raw = wrapped.unwrapped
    episode_id = f"episode-seed-{seed}"
    video_dir, telemetry_dir, poster_dir = (out / "episodes", out / "telemetry", out / "posters")
    for d in (video_dir, telemetry_dir, poster_dir):
        d.mkdir(parents=True, exist_ok=True)

    dt = 5 * 0.02  # MetaDrive 0.4.3 BaseEnv default: decision_repeat=5, physics step=0.02 s.
    fps = 1.0 / dt
    writers, view_errors, videos, posters = {}, {}, {}, {}
    rows, events, gaps, ttcs, speeds = [], [], [], [], []
    last_level = None
    total_reward, final_info = 0.0, {}

    try:
        obs, _ = wrapped.reset()
        observation = next(iter(raw.observations.values()))
        agent = next(iter(raw.agents.values()))
        with tempfile.TemporaryDirectory(prefix="e06-replay-") as temp:
            temp = Path(temp)
            for idx in range(max_steps):
                action, _ = model.predict(obs, deterministic=True)
                action = np.clip(np.asarray(action, dtype=np.float32).reshape(2), -1, 1)
                obs, reward, terminated, truncated, info = wrapped.step(action)
                info = dict(info)
                final_info = info
                total_reward += float(reward)
                pos = np.asarray(agent.position, dtype=float).reshape(-1)[:2]
                vel = np.asarray(agent.velocity, dtype=float).reshape(-1)[:2]
                heading = np.asarray(agent.heading, dtype=float).reshape(-1)[:2]
                speed = finite(info.get("velocity"))
                if speed is None:
                    speed = float(np.linalg.norm(vel))
                gap, ttc = finite(info.get("risk_gap_m")), finite(info.get("risk_ttc_s"))
                if gap is not None: gaps.append(gap)
                if ttc is not None: ttcs.append(ttc)
                if speed is not None: speeds.append(speed)
                level = str(info.get("risk_level", "NO_TARGET"))
                if level not in {"NO_TARGET", "SAFE", "WARNING", "DANGER", "CRITICAL"}:
                    level = "NO_TARGET"

                row = {
                    "frame_index": idx, "step": idx,
                    "video_time_s": round(idx / fps, 6),
                    "sim_time_s": round((idx + 1) * dt, 6),
                    "speed_mps": speed,
                    "position_xy_m": pos.tolist(), "velocity_xy_mps": vel.tolist(),
                    "heading_xy": heading.tolist(),
                    "steering": float(action[0]), "throttle_brake": float(action[1]),
                    "reward": float(reward),
                    "base_reward": finite(info.get("base_reward_before_safety")),
                    "safety_penalty": finite(info.get("safety_penalty")),
                    "shaped_reward": finite(info.get("shaped_reward", reward)),
                    "center_distance_m": finite(info.get("risk_center_distance_m")),
                    "net_gap_m": gap, "closing_speed_mps": finite(info.get("risk_closing_speed_mps")),
                    "ttc_s": ttc, "risk_score": finite(info.get("risk_score")),
                    "risk_target_count": int(info.get("risk_target_count", 0) or 0),
                    "risk_level": level, "route_completion": finite(info.get("route_completion")),
                    "terminated": bool(terminated), "truncated": bool(truncated),
                    "crash_vehicle": bool(info.get("crash_vehicle", False)),
                    "crash_object": bool(info.get("crash_object", False)),
                    "crash_sidewalk": bool(info.get("crash_sidewalk", False)),
                    "out_of_road": bool(info.get("out_of_road", False)),
                    "arrive_dest": bool(info.get("arrive_dest", False)),
                }
                rows.append(row)

                if level != last_level and level in {"WARNING", "DANGER", "CRITICAL"}:
                    events.append({"frame_index": idx, "step": idx, "time_s": round(idx / fps, 6), "type": level.lower(), "label": level})
                last_level = level
                for flag, kind, label in (
                    (row["crash_vehicle"], "collision", "车辆碰撞"),
                    (row["crash_object"] or row["crash_sidewalk"], "crash_object", "碰撞障碍物"),
                    (row["out_of_road"], "out_of_road", "驶出道路"),
                    (row["arrive_dest"], "arrive_dest", "到达终点"),
                ):
                    if flag and not any(e["type"] == kind for e in events):
                        events.append({"frame_index": idx, "step": idx, "time_s": round(idx / fps, 6), "type": kind, "label": label})

                for view in views:
                    if view in view_errors:
                        continue
                    frame_path = temp / f"{view}-{idx:06d}.png"
                    try:
                        frame = capture(view, raw, observation, frame_path)
                        if view not in writers:
                            name = f"seed-{seed}-{view}"
                            writers[view] = VideoWriter(video_dir / f"{name}.mp4", fps, frame.size)
                            videos[view] = f"episodes/{name}.mp4"
                            posters[view] = f"posters/{name}.jpg"
                            frame.save(out / posters[view], quality=88)
                        writers[view].write(frame)
                    except Exception as exc:
                        view_errors[view] = f"{type(exc).__name__}: {exc}"
                        writer = writers.pop(view, None)
                        if writer:
                            try: writer.close()
                            except Exception: pass
                        (video_dir / f"seed-{seed}-{view}.mp4").unlink(missing_ok=True)
                        (poster_dir / f"seed-{seed}-{view}.jpg").unlink(missing_ok=True)
                        videos.pop(view, None); posters.pop(view, None)
                if terminated or truncated:
                    break
        for writer in writers.values():
            writer.close()
    finally:
        wrapped.close()

    if not rows or not videos:
        raise RuntimeError(f"No usable replay was generated for seed {seed}; view errors={view_errors}")
    warning_steps = sum(r["risk_level"] in {"WARNING", "DANGER", "CRITICAL"} for r in rows)
    metrics = {
        "seed": seed, "episode_return": total_reward, "steps": len(rows),
        "arrive_dest": bool(final_info.get("arrive_dest", False)),
        "crash_vehicle": bool(final_info.get("crash_vehicle", False)),
        "crash_object": bool(final_info.get("crash_object", False)),
        "out_of_road": bool(final_info.get("out_of_road", False)),
        "route_completion": finite(final_info.get("route_completion")),
        "min_gap_m": min(gaps) if gaps else None, "min_ttc_s": min(ttcs) if ttcs else None,
        "warning_steps": warning_steps, "risk_exposure_ratio": warning_steps / max(len(rows), 1),
        "mean_speed_mps": float(np.mean(speeds)) if speeds else None,
    }
    outcome = "arrived" if metrics["arrive_dest"] else (
        "collision" if metrics["crash_vehicle"] or metrics["crash_object"] else
        "out_of_road" if metrics["out_of_road"] else
        "horizon" if rows[-1]["truncated"] else "terminated_other"
    )
    telemetry = {
        "schema_version": "E06-telemetry-1.0", "simulator": f"MetaDrive {SIM_VERSION}",
        "episode_id": episode_id, "seed": seed, "traffic_density": float(config["traffic_density"]),
        "deterministic": True, "checkpoint": "E06_ppo_selected.zip",
        "step_dt_s": dt, "fps": fps, "frames": rows, "events": events,
        "metrics": metrics, "outcome": outcome,
    }
    (telemetry_dir / f"seed-{seed}.json").write_text(json.dumps(telemetry, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "id": episode_id, "seed": seed, "traffic_density": float(config["traffic_density"]),
        "deterministic": True, "checkpoint": "E06_ppo_selected.zip",
        "map": str(config.get("map", "SSSS")), "horizon": int(config.get("horizon", 500)),
        "views": {v: {"video": videos[v], "poster": posters[v]} for v in videos},
        "view_errors": view_errors, "telemetry": f"telemetry/seed-{seed}.json",
        "fps": fps, "frames": len(rows), "duration_s": max(0, len(rows) - 1) / fps,
        "outcome": outcome, "metrics": metrics, "events": events, "probe_only": probe,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", type=Path, default=NOTEBOOK)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--checkpoint", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--seeds", nargs="+", type=int, default=None)
    parser.add_argument("--view", choices=("both", "chase", "topdown"), default="both")
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--probe", action="store_true", help="Short rendering probe only; output is not the publishable manifest")
    args = parser.parse_args()

    notebook = args.notebook.expanduser().resolve()
    results = args.results_dir.expanduser().resolve()
    checkpoint = (args.checkpoint or results / "E06_ppo_selected.zip").expanduser().resolve()
    summary_file, holdout = results / "E06_v12_run_summary.json", results / "E06_holdout_evaluation.csv"
    for path in (notebook, checkpoint, summary_file, holdout):
        if not path.is_file():
            raise FileNotFoundError(f"Required V1.2 file not found: {path}")
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    if "V1.2" not in str(summary.get("notebook", "")) or summary.get("versions", {}).get("MetaDrive") != SIM_VERSION:
        raise RuntimeError("The result summary does not verify the V1.2 Notebook and MetaDrive 0.4.3")
    if int(summary.get("training", {}).get("requested_updates", -1)) != 200 or int(summary.get("training", {}).get("total_timesteps", -1)) != 51200:
        raise RuntimeError("The result summary does not match the verified 200-update / 51,200-step training run")

    ns = load_v12_runtime(notebook, results)
    if args.probe:
        seeds, max_steps = args.seeds or [3000], args.max_steps or 60
        output = (args.output_dir or results / "metadrive_replay_probe").expanduser().resolve()
    else:
        seeds = args.seeds or select_seeds(holdout)
        max_steps = args.max_steps or int(ns["BASE_CONFIG"].get("horizon", 500))
        output = (args.output_dir or APP / "assets/metadrive-replay").expanduser().resolve()
    views = ["chase", "topdown"] if args.view == "both" else [args.view]
    output.mkdir(parents=True, exist_ok=True)

    print(f"Loading selected checkpoint for inference only: {checkpoint}")
    model = ns["PPO"].load(str(checkpoint), device=ns.get("DEVICE", "cpu"))
    episodes = []
    for seed in seeds:
        print(f"Recording seed={seed}, views={views}, steps<={max_steps}")
        episode = run_episode(ns, model, int(seed), views, output, max_steps, args.probe)
        if not args.probe:
            episode["holdout_match"] = holdout_check(int(seed), episode["metrics"], holdout)
            if not episode["holdout_match"]["matches"]:
                print("HOLDOUT MISMATCH:", episode["holdout_match"]["differences"])
        episodes.append(episode)
        print(json.dumps({"seed": seed, "outcome": episode["outcome"], "metrics": episode["metrics"], "views": list(episode["views"])}, ensure_ascii=False))

    manifest = {
        "version": "E06-metadrive-replay-probe-1.0" if args.probe else "E06-metadrive-replay-1.0",
        "simulator": f"MetaDrive {SIM_VERSION}", "policy": "E06 PPO V1.2 selected checkpoint",
        "checkpoint": "E06_ppo_selected.zip", "checkpoint_sha256": sha256(checkpoint),
        "deterministic": True,
        "capture_method": {
            "chase": "MetaDrive 0.4.3 Panda3D env.capture()",
            "topdown": "MetaDrive 0.4.3 TopDownMultiChannel Pygame get_screenshot()",
        },
        "episodes": episodes,
    }
    name = "probe_manifest.json" if args.probe else "manifest.json"
    (output / name).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Replay assets: {output}")
    print(f"Manifest: {output / name}")
    if not args.probe and any(not e.get("holdout_match", {}).get("matches", False) for e in episodes):
        print("WARNING: reconcile replay/holdout differences before publishing.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"E06 replay generation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
