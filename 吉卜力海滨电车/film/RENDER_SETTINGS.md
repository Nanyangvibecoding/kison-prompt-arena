# 潮光号 30 秒短片（Saltlight Line）成片渲染参数说明

本文件是 [`saltlight_short.blend`](saltlight_short.blend) 交付给外部 GPU 渲染节点（如 Google Colab T4 / L4 / A100、工作站或渲染农场）的正式渲染参数规范与命令行指南。**不在仓库内附带 Colab `.ipynb` 笔记本，也不建议在无 GPU 的云端 CPU 环境跑全片。**

---

## 一、核心成片参数表

| 参数项 | 主交付默认值（已写入 `.blend`） | 可选档位 / 说明 |
| :--- | :--- | :--- |
| **工程文件** | `吉卜力海滨电车/film/saltlight_short.blend`（约 7.1 MB） | 压缩保存；**全部 149 个内置贴图块已打包进文件，外部链接库 = 0** |
| **渲染引擎** | `CYCLES`（`GPU` 设备） | 脚本自动按 `OPTIX → CUDA → HIP → ONEAPI → METAL → CPU` 探测并仅启用 GPU |
| **分辨率** | **`1920 × 1080`**（100%） | 可选 4K：`--width 3840 --height 2160`（显存 ≥ 16 GB 建议） |
| **帧率** | **`24 fps`** | 电影感 24 帧标准 |
| **总帧数 / 时长** | **`720 帧`**（F1–F720，**30.0 秒**） | 含 4 段连续分镜，时间轴 Marker 自动切镜 |
| **采样数（SPP）** | **`256 spp`** + 自适应采样 `adaptive_threshold = 0.015` | 快览/试片：`128 spp`（`0.020`）；最高画质母版：`384 spp`（`0.010`） |
| **降噪器** | **`OPENIMAGEDENOISE`（OIDN）** | `denoising_input_passes = RGB_ALBEDO_NORMAL`、`denoising_prefilter = ACCURATE`；若不可用自动回退 `OPTIX` |
| **光线反弹上限** | `max=8`、`diffuse=4`、`glossy=4`、`transmission=6`、`transparent=8` | 平衡玻璃穹顶折射、海面反射与树叶透明层 |
| **体积光 / 积云** | `volume_bounces=4`、`volume_step_rate=1.0`、`volume_max_steps=256` | 显存或耗时吃紧时可降至 `volume_bounces=2 --vol-step 1.5 --vol-max-steps 160` |
| **采样夹紧** | `sample_clamp_direct = 10.0`、`sample_clamp_indirect = 3.0` | 抑制高光萤火噪点 |
| **色彩管理** | **`AgX`** / **`AgX - Punchy`** | 各镜曝光由关键帧 `CONSTANT` 锁定（见下表） |
| **合成器辉光** | 并行 HDR 限幅支路（R/G/B `MINIMUM = 5.5`）→ `FOG_GLOW`（`threshold=1.15`, `size=8`, `mix=1.0`）→ `ADD Fac=0.32` | 保留完整 HDR 画面，消除超亮日轮引发的圆盘截断硬边；接 `ColorBalance` 与微弱 `Lensdist` |
| **运动模糊** | 开启，`shutter = 0.45`，**`motion_blur_position = START`** | 快门区间 `[F, F+0.45]` 严格留在当前镜头内，防止切镜首帧（F193/F361/F553）电车位置跳变产生拖影 |
| **输出格式** | **`16-bit RGBA PNG`**（`saltlight_####.png`） | 适合直接调色与压制；脚本亦支持 `--format exr16`（ZIP 压缩）与 `png8` |
| **默认输出路径** | `//frames/saltlight_` | 可用 `--out-dir` 指向挂载盘（如 Google Drive），默认开启断点续渲 |

---

## 二、四段镜头帧段划分（Timeline Markers 自动切镜）

| 镜头编号 | 帧范围 | 时长 | 关键帧 | 绑定相机 | 镜头参数 | 曝光 | 光影氛围与动画内容 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **S01 清晨云海高架** | `F1 – F192` | 8.0 s（192 帧） | `F96` | `Cam_01_Morning` | `28 mm` / `f/4.8` | `-0.30` | Nishita 澄蓝晨空（`elev=21°`, `rot=212°`, `ozone=5.2`）、斜向光栅形成电车日光走廊、热气球与风车村落、西端覆林桥台、翻涌云海 |
| **S02 水雾虹桥** | `F193 – F360` | 7.0 s（168 帧） | `F276` | `Cam_02_Waterfall` | `26 mm` / `f/4.2` | `-0.48` | 明亮夏日逆光（`elev=25°`, `rot=86°`）、双股羽化瀑布倾泻入半透水雾、棱镜彩虹跨越车顶穹顶、右下拱洞显露海面 |
| **S03 黄昏云鲸** | `F361 – F552` | 8.0 s（192 帧） | `F468` | `Cam_03_DuskWhale` | `40 mm` / `f/4.5` | `-0.25` | 低角度熔金落日（`elev=2.6°`, `rot=29°`, `dust=2.25`）、Ocean 波光铺满两侧桥洞、层叠晚霞云带、宽侧身云鲸（`yaw=72°`）伴随尾鳍摆动跃过落日；电车与车窗暖光剪影 |
| **S04 蓝调灯塔与萤火虫** | `F553 – F720` | 7.0 s（168 帧） | `F648` | `Cam_04_BlueHour` | `30 mm` / `f/2.6` | `+0.22` | 钴蓝→紫粉→珊瑚暮色天际与微星、琥珀暖光灯塔光束斜扫海面、圆润萤火虫光带（摄像机射线可见）伴行电车进站 |

> 跨镜衔接说明：电车在 `F192`、`F360`、`F552` 采用 `CONSTANT` 插值切段，世界天光、体积域可见性与曝光同步采用 `CONSTANT` 切镜；结合 `motion_blur_position = START`，`F192 → F193`、`F360 → F361`、`F552 → F553` 均为硬切且无跨镜运动模糊残留。

---

## 三、外部 GPU / Colab 渲染环境与命令速查

### 1. 推荐 Blender 版本
请使用 **官方 Linux 压缩包版的 Blender `4.0.2` – `4.2 LTS`**（内置 `OpenImageDenoise` 与 OptiX/CUDA 运行库）。**不要使用 Ubuntu `apt install blender` 打包版**（该版本裁剪了 OIDN 降噪器，会导致体积雾与暗部保留颗粒）。

### 2. 使用 [`scripts/render_film.py`](scripts/render_film.py) 批量渲染

脚本默认启用断点续渲（已存在且大于 1 KB 的帧自动跳过）、实时打印 ETA、严格按 Timeline Marker 绑定每帧相机，且默认输出 16-bit RGBA PNG。

- **渲染前自检（设备 / 降噪 / 贴图打包 / 帧数）**：
  ```bash
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- \
    --shot all --dry-run
  ```

- **全片最高质量直出（1920×1080, 256 spp, 16-bit RGBA PNG, 自动 GPU + OIDN）**：
  ```bash
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- \
    --shot all --out-dir /path/to/saltlight_frames
  ```

- **按四段镜头分批渲染（适合多卡并发或 Colab 分段防掉线）**：
  ```bash
  # 示例：仅渲 S01（也可替换为 s02 / s03 / s04），重复执行自动断点续渲
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- \
    --shot s01 --out-dir /path/to/saltlight_frames
  ```

- **可选：更高采样母版 / 抽帧预检 / 显式指定 OptiX 与步长**：
  ```bash
  # 每 24 帧抽 1 张做整片色彩连贯性快检
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- \
    --start 1 --end 720 --step 24 --samples 128 --out-dir /path/to/check_frames

  # 384 spp 极限画质档（A100 / L40S 推荐）
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- \
    --shot all --samples 384 --adaptive-threshold 0.010 --device optix --denoiser oidn \
    --out-dir /path/to/saltlight_frames_master
  ```

- **不用脚本、直接调用 Blender 原生命令（参数已固化在 `.blend` 中）**：
  ```bash
  blender --background 吉卜力海滨电车/film/saltlight_short.blend -s 1 -e 720 -a
  ```

### 3. `ffmpeg` 合成 24 fps 视频命令

- **高码率审片 / 分享用 H.264（MP4, yuv420p, CRF 16）**：
  ```bash
  ffmpeg -y -framerate 24 -start_number 1 \
    -i /path/to/saltlight_frames/saltlight_%04d.png \
    -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -movflags +faststart \
    saltlight_short_1080p24.mp4
  ```

- **后期调色 / 存档母版 ProRes 422 HQ（MOV, 10-bit）**：
  ```bash
  ffmpeg -y -framerate 24 -start_number 1 \
    -i /path/to/saltlight_frames/saltlight_%04d.png \
    -c:v prores_ks -profile:v 3 -vendor apl0 -bits_per_mb 8000 -pix_fmt yuv422p10le \
    saltlight_short_1080p24_prores422hq.mov
  ```

---

## 四、工程自包含与资产校验摘要

- **外部依赖**：`LIBRARIES = 0`（无外部 `.blend` 链接）。
- **贴图打包**：`IMAGES = 149`（全部 `packed = True`，`unpacked = 0`，`zero_size = 0`）。
- **投影与构图**：构建时运行 `verify_shot_projections` 通过，`0 warning(s)`；四段首/中/尾帧均保持电车在画面安全框内（S03 云鲸全程位于右上方天际）。
- **验收标准**：严格遵循仓库根目录 [`QA_CHECKLIST.md`](../../QA_CHECKLIST.md)（零 UI/收集星星、零粗糙车内或人物特写、零圆锥岛/球云/橡皮泥树、零悬空穿模）。
