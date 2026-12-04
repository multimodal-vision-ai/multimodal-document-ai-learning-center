# E06 MetaDrive 真实仿真回放生成

本目录中的 `generate_metadrive_replay.py` 使用已验收的 E06 V1.2 Notebook 定义、MetaDrive 0.4.3 环境和 `E06_ppo_selected.zip`，执行 deterministic policy rollout，生成真实仿真视频及逐步遥测。

**脚本只做推理和采集，不训练、不微调 PPO。** 模型 checkpoint 不会复制到网站资源目录。

## 1. 本地环境

在已经验证过的 WSL2 环境中运行：

```bash
source ~/.venvs/metadrive/bin/activate
cd /path/to/multimodal-document-ai-learning-center
```

默认读取：

```text
Notebook:  docs/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Notebook_V1.2.ipynb
结果目录:  ~/projects/metadrive/notebooks/E06_Distance_Demo/outputs_e06_v12/
模型:      outputs_e06_v12/E06_ppo_selected.zip
摘要:      outputs_e06_v12/E06_v12_run_summary.json
测试记录:  outputs_e06_v12/E06_holdout_evaluation.csv
```

脚本会检查 `run_summary.json` 是否明确记录 V1.2、MetaDrive 0.4.3、200 次 PPO updates 和 51,200 个训练环境步；不符合时会停止，避免误用旧版 V1 结果。

## 2. 先做 60 步画面探针

```bash
python scripts/course_labs/e06/generate_metadrive_replay.py --probe --view both --max-steps 60
```

探针只运行 seed 3000 的前 60 步，输出到：

```text
outputs_e06_v12/metadrive_replay_probe/
```

默认同时尝试两种真实视角：

- `chase`：MetaDrive 0.4.3 Panda3D 主相机，通过 `env.capture()` 截图；
- `topdown`：MetaDrive 0.4.3 `TopDownMultiChannel` 的 Pygame 鸟瞰画面，通过 `get_screenshot()` 截图。

检查视频是否有真实运动、是否黑屏、画面是否完整。若 3D 视角失败，可单独执行 `--view topdown`，不使用人工绘制的车辆动画替代。

## 3. 生成正式候选回放

探针确认后再运行：

```bash
python scripts/course_labs/e06/generate_metadrive_replay.py
```

脚本从 `E06_holdout_evaluation.csv` 选择 seed 3000、高风险/碰撞案例，以及真实存在的成功案例（如果有），默认最多三个 episode。也可以显式指定：

```bash
python scripts/course_labs/e06/generate_metadrive_replay.py --seeds 3000 3001
```

正式候选素材写入：

```text
docs/resources/course-labs/intelligent-perception/e06-app/assets/metadrive-replay/
├── manifest.json
├── episodes/
├── telemetry/
└── posters/
```

每一条遥测记录都带有 `frame_index`，与对应视频帧一一对齐；同时保留仿真 Step、仿真时间、速度、位置、航向、动作、奖励、净间距、TTC、风险等级和终止事件。视频使用 H.264 MP4。

脚本会把重新运行的 episode 指标与原始 holdout CSV 对照。出现不一致时会在 manifest 中标记，**不应直接发布**，必须先查明差异。

## 4. 视频编码依赖

优先使用 `imageio-ffmpeg` 提供的 FFmpeg；若未安装，则使用系统 `ffmpeg`。如两者都没有，在 `metadrive` 环境安装：

```bash
python -m pip install imageio-ffmpeg
```

不要升级 MetaDrive、PyTorch、Gymnasium 或 Stable-Baselines3。

## 5. 重要边界

- 不执行 PPO 训练，不调用 `model.learn()`。
- 不修改 V1.2 Notebook 和原始测试统计。
- 不把 E04 的 YOLO/ByteTrack 测距数据拼接到 PPO 输入。
- 预录回放不能称为实时仿真。
- 不将模型 checkpoint 放入公开学生资源。
- 正式回放素材应先人工检查真实性，再进入 E06 页面重构和 DEV 发布。