# E06 V2.0 教学平台构建与发布说明

本目录维护《智能感知与自动驾驶技术》课程的 E06 V2.0 教学平台。开发只在专用分支 `dev-e06-notebook-v1.2` 进行；正式发布前必须经过人工验收，不自动合并 main。

## 1. 输入材料

- 已运行的 V2.0.2 MetaDrive Notebook；
- `E06_V2.0_final_teaching_materials.zip`；
- 四组真实教学案例：seed 3000、3001、3105、3114。

学生公开版 Notebook 位于：

```text
docs/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb
```

Notebook 只保留 V2.0 实验流程，不包含历史版本性能对照、教师专用补录代码或本地绝对路径。

## 2. 构建公开教学素材

在已经安装 `numpy` 和 `imageio-ffmpeg`（或系统 FFmpeg）的 Python 环境执行：

```bash
python scripts/course_labs/e06/build_teaching_assets.py \
  --results-zip E06_V2.0_final_teaching_materials.zip \
  --notebook docs/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb \
  --output scripts/course_labs/e06/E06-teaching-assets.zip
```

构建脚本不训练 PPO，也不加载模型权重。它只处理已生成的真实仿真素材：

- 将 3D Chase 视频统一为 768×432、10 FPS；
- 从视频中段提取封面，避免使用仿真启动画面；
- 将同一 episode 的逐帧遥测转为 gzip JSON；
- 将 NPZ 中的真实 84×84×5 PPO 状态张量转为 gzip 二进制；
- 生成 V2.0 训练、验证、holdout、交通密度和扩展测试资料；
- 生成 SHA256 清单；
- 过滤 checkpoint 文件名、哈希和本地路径。

Top-down 道路网络截图不作为完整交通场景视图发布。

## 3. 教学数据边界

- Seed 3000、3001 属于原始五组 holdout 测试；Seed 3105、3114 是扩展测试中的补充教学案例。
- 原始五组 holdout 结果为 0 次成功、5 次碰撞；20 组扩展测试成功率为 40%、碰撞率为 60%。两组数据不能混为一组。
- 视频、遥测和状态张量必须来自同一个真实 episode。
- 视频与遥测按 `floor(video.currentTime * fps)` 同步；视频统一为 10 FPS。
- 84×84×5 是 PPO 输入观测，不是 RGB 相机画面。
- TTC 是纵向恒定相对速度假设下的接近时间估计，不是碰撞概率。
- THW = 净间距 / 自车速度，不能与 TTC 混用。
- 风险暴露比例是 WARNING、DANGER、CRITICAL 状态步数占比，不等于碰撞概率。
- 网页播放的是预录仿真视频，不是浏览器实时仿真。
- PPO checkpoint 不进入学生公开资源。

## 4. DEV 自动化流程

工作流 `.github/workflows/e06-dev-preview.yml` 会：

1. 从 `package_chunks/` 重建教学素材 ZIP；
2. 校验 ZIP 内 SHA256 清单、Notebook 和四组真实案例；
3. 将资源暂存到 `e06-app/assets/`、`evaluation/` 和 `downloads/`；
4. 运行 E06 静态检查；
5. 构建 MkDocs 完整站点；
6. 使用 Chromium 检查 Notebook、五个独立实验、真实视频、逐帧同步、状态张量、图表和移动端布局；
7. 只发布到 `dev-preview-e06` 分支。

DEV 预览地址：

```text
https://raw.githack.com/multimodal-vision-ai/multimodal-document-ai-learning-center/dev-preview-e06/resources/course-labs/intelligent-perception/e06-app/index.html
```

该地址只用于人工验收，不是正式发布站点。

## 5. 五个独立浏览器实验

| 模块 | 内容 |
|---|---|
| 01 | MetaDrive 真实 3D 仿真回放与事件跳转 |
| 02 | 84×84×5 状态空间逐帧可视化 |
| 03 | Steering、Throttle/Brake 与速度曲线 |
| 04 | 净间距、TTC、THW 和风险等级时间轴 |
| 05 | PPO 训练曲线、验证历史、holdout 与扩展测试 |

实验入口沿用 E05 V1.3 的组织方式：左侧纵向导航、右侧动态预览；五个模块各自拥有独立页面，不把所有交互挤在同一个长页面内。

## 6. 人工验收与正式发布

DEV 页面验收通过后，再由项目负责人批准 PR 合并。研发期间不修改 main，不提前发布正式站点。
