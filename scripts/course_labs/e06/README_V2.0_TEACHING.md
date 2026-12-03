# E06 V2.0 教学素材准备与集成

本目录保留 V1.2 的历史回放生成脚本；E06 V2.0 教学网页使用独立的素材打包流程。

## 1. 教学目标

V2.0 的目标是自动驾驶决策与控制教学，不以超过 V1.2 为目标。不要为了追求成功率或降低碰撞率而重新训练模型。成功、风险和碰撞都是教学案例。

## 2. 先补录两个真实教学案例

在已经运行完成的 V2.0 Notebook 当前 Kernel 中，追加并运行下面代码单元格。它只调用已加载的 `selected_model` 做 deterministic inference，不调用 `learn()`，不修改训练模型。

```python
# E06 V2.0 教学案例补录：只推理，不训练
CAPTURE_3D = True
CAPTURE_TOPDOWN = False       # 不发布当前不完整的道路网络单通道截图
SAVE_STATE_OBSERVATIONS = True

SUPPLEMENTARY_DEMO_SEEDS = [3105, 3114]
supplementary_episodes = []

for seed in SUPPLEMENTARY_DEMO_SEEDS:
    print(f"录制 V2.0 教学案例：seed={seed}")
    episode = record_metadrive_episode(
        selected_model,
        seed,
        "V2.0 selected",
        REPLAY_DIR,
        max_steps=REPLAY_MAX_STEPS,
    )
    episode["teaching_role"] = (
        "safe_arrival_case" if seed == 3105 else "risky_arrival_case"
    )
    supplementary_episodes.append(episode)
    print(
        episode["outcome"],
        episode["metrics"]["route_completion"],
        episode["metrics"]["risk_exposure_ratio"],
    )

# 保留原有 V2.0 seed 3000/3001，只把新增 3105/3114 加入教学清单。
all_v20 = [
    e for e in replay_manifest.get("episodes", [])
    if str(e.get("model_label", "")).startswith("V2.0")
]
by_seed = {int(e["seed"]): e for e in all_v20}
for episode in supplementary_episodes:
    by_seed[int(episode["seed"])] = episode

teaching_manifest = dict(replay_manifest)
teaching_manifest["version"] = "E06-v20-teaching-replay-2.1"
teaching_manifest["episodes"] = [
    by_seed[s] for s in sorted(by_seed)
]
teaching_manifest["teaching_note"] = (
    "教学案例集合，不是模型排行榜，也不用于证明相对 V1.2 的性能优劣。"
)
(REPLAY_DIR / "E06_v20_teaching_manifest.json").write_text(
    json.dumps(sanitize_json(teaching_manifest), ensure_ascii=False, indent=2),
    encoding="utf-8",
)
print("教学 manifest：", REPLAY_DIR / "E06_v20_teaching_manifest.json")
```

说明：
- seed 3105：成功到达且扩展测试中风险暴露为 0 的候选案例；
- seed 3114：成功到达但存在较多风险暴露的候选案例；
- 补录结果必须以本次生成的 telemetry / manifest 为准；
- 两个 seed 是补充演示，不得加入原始 5-seed holdout 统计。

## 3. 生成网页素材包

将 V2.0.2 Notebook 文件放在本地可访问位置，然后在已激活的 `metadrive` 环境运行：

```bash
source ~/.venvs/metadrive/bin/activate
cd ~/projects/metadrive/notebooks/E06_Distance_Demo/

python /path/to/multimodal-document-ai-learning-center/scripts/course_labs/e06/build_teaching_assets.py \
  --results-dir outputs_e06_v20/20261203_112902 \
  --notebook E06_MetaDrive_自动驾驶决策与控制_Notebook_V2.0.2_导入错误修复版.ipynb
```

脚本会：
- 只选取 V2.0 教学 episode，不打包 V1.2 性能对比；
- 保留真实 3D 跟车视频；
- 从 NPZ 生成准确标注的 84×84×5 观测回放；
- 生成浏览器可读取的 gzip 逐帧观测数据；
- 校验视频、遥测和状态帧数量一致；
- 将 V2.0 Notebook、训练图表、教学摘要和资源 SHA256 清单打包；
- 不包含 PPO checkpoint。

输出：`E06_MetaDrive_V2.0_teaching_assets.zip`

## 4. 上传到 E06 专用分支

将生成的 ZIP 上传到仓库分支 `dev-e06-notebook-v1.2` 的路径：

```text
scripts/course_labs/e06/E06-teaching-assets.zip
```

现有 `e06-dev-preview.yml` 工作流会调用 staging 脚本，把 Notebook、视频、遥测和观测数据放入学生页面资源目录，并核验 SHA256。

## 5. 重要边界

- 不重新训练 PPO；
- 不把预录视频称为实时仿真；
- 不把 84×84×5 观测回放称为 RGB 鸟瞰相机；
- 不将补充演示 seed 混入原始 holdout 统计；
- 不把 checkpoint 放入公开学生资源；
- 不修改 main，最终只提供 DEV 预览供人工验收。
