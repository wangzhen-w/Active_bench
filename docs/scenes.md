# 场景、光照与视角复现

默认评测使用一个固定房间，便于对照模型。改变背景时，给同一布局配上不同的房间、材质与灯光。模型仍然只获得指令、图像、相机内参和关节状态。场景选择、灯的位置、相机世界位姿和布局编号留在评测端。运行接口见[评测说明](evaluation.md)，题目与信息需求见[任务目录](task_ideas.md)。

## 房间和工作台

[房间生成器](../code_assets_gen/rooms)将建筑和陈设写入各自的 `interior.usdc`，用 `room.usda` 装配桌型、灯具和天空。室内统一为米制，+X 指向工作区前方，+Y 向左，+Z 向上。地面在 z = 0，工作面在 z = 0.765 m。外圈的陈设是静态布景，任务涉及的可动机构由任务单独装配。

| 房间 | 可辨别的结构与用途 | 层高 | 可选工作面 |
| --- | --- | ---: | --- |
| [装配车间](../code_assets_gen/rooms/workshop.py) `maker_workshop` | 卷帘门、卷管器、穿孔工具板、分类料盒和货架 | 3.45 m | 白橡木、白蜡木、深色层压板 |
| [茶水间](../code_assets_gen/rooms/pantry.py) `pantry_studio` | 窗下水槽、挂巾、砧板、冰箱和带咖啡机的餐边柜 | 2.85 m | 胡桃木、白橡木、浅色层压板 |
| [检验室](../code_assets_gen/rooms/lab.py) `inspection_lab` | 百叶窗、测量机、显示器、光学工作台和校准记录板 | 3.16 m | 浅色或深色层压板 |

房间各处按实物尺度设置纹理。例如条形木地板每 2 m 排 15 块木条，织物的经纬纹理每 160 mm 重复一次。细小印刷、表盘刻度和屏幕图形只影响外观。检验室屏幕显示测量机上固定样块的示意图，与当前任务及答案无关。

[工作台](../assets/table)有矩形、圆形、半圆和带后侧缺口的半环形。半环内缘采用实际凹形静态碰撞面。切换材质时，[装配代码](../env/scene/composition.py)同时更换可见表面与碰撞体的接触材质。相机臂由 [250 mm 高的立柱](../code_assets_gen/pedestal.py)支撑，立柱外形有底板、槽和紧固件，碰撞用 120 × 120 mm 的保守包络。两台操作臂直接安装在桌上。

## 灯光怎样参与任务

[照明](../code_assets_gen/lighting.py)由室外 HDR、两盏固定顶灯、随家具安装的局部灯和一组可更换的工作灯组成。顶灯色温分别为装配车间 5150 K、茶水间 4150 K、检验室 5750 K。工作灯固定在 z = 2.60 m 的吊轨上，灯壳、边框和透光面有独立几何。吊轨灯的发光面位于透光面前方 2 mm。矩形工作灯水平安装，发光面在 z = 2.48 m，长边沿 Y 轴。

[局部灯](../code_assets_gen/rooms/geometry.py)的铝槽或喷涂外壳固定在工具板支架、层板和测量机横梁上。可见的矩形发光面位于扩散板下方 1 mm，朝 −Z 照射。它们随房间固定。切换眩光任务时只换吊轨灯。下表给出每盏灯的尺寸与设置，色温和强度是渲染设计值。

| 房间 | 安装位置 | 数量 | 发光面 | USD intensity | 色温 |
| --- | --- | ---: | --- | ---: | ---: |
| 装配车间 | 工具板上方 | 1 | 120 × 1804 mm | 9850 | 4350 K |
| 茶水间 | 水槽两侧的下层木架 | 2 | 22 × 694 mm | 14800 | 3000 K |
| 检验室 | 测量机横梁下 | 1 | 60 × 1304 mm | 8920 | 5500 K |

| 工作灯 | 发光面与中心 x 坐标 | USD intensity | 色温 |
| --- | --- | --- | --- |
| `bench_key` | 主灯 160 × 820 mm，+340 mm。辅灯 320 × 1120 mm，−300 mm | 18000、3800 | 5250 K、5550 K |
| `inspection_bars` | 三条 115 × 1080 mm，依次在 +340、−320、0 mm | 19500、5800、4000 | 5650 K |
| `softbox` | 850 × 1150 mm，居中 | 3270 | 4350 K |
| `card_spot` | 圆灯直径 330 mm，+332.5 mm。辅灯 280 × 900 mm，−300 mm | 30000、5000 | 5100 K、5350 K |

[圆灯](../assets/lighting/ceiling_lamp/card_spot.usda)的双侧支架通过转轴夹紧灯壳，背部有散热片。发光面中心为 (0.3325, −0.009, 2.445) m，光轴从竖直向下朝 −X 偏转 15.75°。在默认头部视角下，圆灯的倒影覆盖水平图卡中间的图案。相机向 +X 平移约 105 mm 后，倒影移出图案区。灯位和角度在整个回合内固定。

每个房间的[室外光](../assets/lighting/environment_light)有三张独立的日间全景。每次只加载一张，窗外景色和入射光来自同一个穹顶光源。下表链接到 Poly Haven 的原始照片，括号内为 USD intensity 和绕 +Z 的旋转角度。全景的亮度范围不同，强度按窗户开口所见的景物和天空分别调整。朝向固定，画面不会随相机移动产生近景视差。

| 房间 | 阴天 `overcast` | 多云 `cloudy` | 晴天 `sunny` |
| --- | --- | --- | --- |
| 装配车间 | [工业院落](https://polyhaven.com/a/overcast_industrial_courtyard)（1250，134°） | [工厂货场](https://polyhaven.com/a/factory_yard)（1530，292°） | [砖场](https://polyhaven.com/a/brick_factory_02)（4370，246°） |
| 茶水间 | [住宅花园](https://polyhaven.com/a/residential_garden)（2850，71°） | [绿篱庭院](https://polyhaven.com/a/quadrangle_cloudy)（6150，282°） | [树荫小院](https://polyhaven.com/a/studio_garden)（4520，254°） |
| 检验室 | [城市庭院](https://polyhaven.com/a/urban_courtyard_02)（1480，124°） | [滨水办公区](https://polyhaven.com/a/canary_wharf)（1480，47°） | [现代建筑群](https://polyhaven.com/a/modern_buildings_2)（3450，18°） |

全景照片按 [Poly Haven 的 CC0 许可](https://polyhaven.com/license)随项目提供。[来源清单](../assets/lighting/environment_light/hdri/sources.yaml)记录作者、原始页面、下载地址和 SHA-256 校验值。运行和重建都使用本地的 2K、4K 文件。夜景 `night` 与影棚 `brown_photostudio` 仅在自定义配置将它们加入 `sky.include` 时可选。

矩形与圆形光源的 `normalize` 为假，光源面积会影响总出光量。桌面照度还受法向、距离、遮挡、间接光和渲染实现影响，目前没有做实物照度计标定。参数定义见 [OpenUSD LightAPI](https://openusd.org/release/api/class_usd_lux_light_a_p_i.html) 和 [Omniverse 光照说明](https://docs.omniverse.nvidia.com/materials-and-rendering/latest/lighting.html)。

四项反光任务通过 `cue.lamps` 限制工作灯。下列前三项使用 `bench_key` 或 `inspection_bars`，积木小屋使用 `card_spot`。

- [调音台](../tasks/config/set_audio_mix.yaml)的两个目标数值在同一块高光泽提示牌上。读清后操作独立的 MIC 和 MUSIC 推子。
- [备用电池](../tasks/config/pack_spare_battery.yaml)先读三个充电格的电量，再按极性装入电池盒。
- [表面检验](../tasks/config/mark_surface_defect.yaml)的三块样片保持相同外形和底色。擦痕只改变局部法线与粗糙度。应观察条灯倒影在表面扫过时的变形，然后将标记放入对应槽内。
- [积木小屋](../tasks/config/build_card_house.yaml)要先避开覆膜图卡上的圆形高光，辨认门窗墙板的左右顺序和烟囱方向，再按图搭建。

相机曝光不随任务调整。宽面柔光会削弱可追踪的反射边缘，因此保留给普通任务。`lamps.task_only` 中的圆灯仅在任务或手动场景参数明确指定时启用，普通场景仍在原有三组工作灯中抽样。关于反射如何提供或遮盖信息，见[主动观察分析](active_perception.md)。

## 配对场景和种子

[默认配置](../env_cfg/scene/default.yaml)为每个房间设置两种地板、两种墙面和两到三种工作面。房间、桌型、天空、灯组和各表面的选择分别使用[独立随机流](../env/seed.py)。默认只启用矩形桌。显式开启场景随机化后，普通任务有 288 个组合，调音台、备用电池、表面检验各有 192 个，积木小屋有 96 个。这些是资源组合数，并未逐一做操控实验。先抽房间，再在该房间可用的表面中抽样，所以每个组合的概率未必相同。下表列出普通任务与三项条灯反光任务的灯组，积木小屋在四个场景中均用偏轴圆灯。

| 模式或场景种子 | 房间 | 桌型与饰面 | 地板与墙面 | 室外光 | 工作灯 |
| --- | --- | --- | --- | --- | --- |
| `clean` | 装配车间 | 矩形，白橡木 | 混凝土、冷灰漆 | 阴天 | 主辅灯 |
| `random` 1 | 装配车间 | 矩形，白橡木 | 水磨石、冷灰漆 | 晴天 | 三条灯 |
| `random` 24 | 检验室 | 矩形，深色层压板 | 水磨石、象牙白漆 | 多云 | 主辅灯 |
| `random` 49 | 茶水间 | 矩形，胡桃木 | 条形木地板、暖色灰泥 | 阴天 | 普通任务用柔光箱，条灯反光任务用三条灯 |

[正式评测](../scripts/episode_plan.py)默认固定在装配车间的白橡木矩形桌。显式指定 `--scene-mode random` 后，才对每个任务布局分别复用以上三个场景种子。这样可防止背景预测物体答案。直接调用环境时，`env.reset(seed=0, options={"scene_seed": 24})` 表示布局 0、场景 24，需用 `scene_mode="random"` 构造环境。省略 `scene_seed` 时随机模式沿用布局种子，适合单次调试。切换桌面可能改变接触响应，见[材质实测](materials.md)。若只想比较光照，应固定表面、桌型、房间和布局。

### 如何单独比较窗外光照

[日光对照组](../test/render_scene_views.py)在每一行固定任务布局、房间、工作灯、室内材料与桌型，三个场景种子只改变穹顶光的 HDR 及其朝向和强度。阴天、多云和晴天表示三张不同的日间全景。光照数值未经照度计标定。全景和反向全景采用固定的展示机位，`cam_head.png` 来自正常重置后相机臂的观测。

| 房间 | 任务和布局 | 阴天 | 多云 | 晴天 |
| --- | --- | --- | --- | --- |
| 装配车间 | `insert_usb` 0 | `clean` | 1538 | 1533 |
| 检验室 | `set_dosing_volume` 3 | 415 | 24 | 577 |
| 茶水间 | `serve_tea_tin` 0 | 49 | 2394 | 4722 |

以下命令会输出九套各含三个机位的 PNG 和对应的 `views.json`。这些种子专用于日光对照，与上面的模型评测配对种子分开。

```bash
GPU=6 bash test/headless.sh -m test.render_scene_views test/results/daylight --daylight
```

## 渲染与图册

要观察相机臂在抓取、对准、释放过程中怎样移动，见[完整操作示范](demonstrations.md)。以下命令用于检查布景和线索。

[默认相机](../env_cfg/camera/default.yaml)为三路 640 × 480 RGB，头部水平视场 96°，左右腕部约 72.93°。ISO 100、f/5、曝光 1/50 s，关闭自动曝光。使用 [Isaac Lab quality 设置](../env_cfg/sim/default.yaml)，每个物理步 4 ms，每 10 步产生一帧观测，频率 25 Hz。

在仓库根目录运行。下面的 Linux 容器示例让 CUDA 与 Vulkan 指向同一张物理卡 6。三条 `GPU=6` 命令分别启动 Kit，应串行执行。`--video` 需要 FFmpeg 的 H.264 编码器，`--webm` 另生成 VP9 兼容副本。最后一条命令在 CPU 上检查任务和场景元数据、相机内参、原图规格、每段轨迹及视频帧数。检查视频时需安装 `ffprobe`。

```bash
out=test/results/review
GPU=6 bash test/headless.sh -m test.render_task_views "$out/tasks"
GPU=6 bash test/headless.sh -m test.render_scene_views "$out/scenes" --video
GPU=6 bash test/headless.sh -m test.render_material_samples "$out/materials"
bash scripts/usd_python.sh -m test.object_gallery "$out/objects"
.venv/bin/python -B -m test.build_studio "$out" --webm --zip
bash scripts/usd_python.sh -m test.check_studio "$out"
```

- `tasks` 中每题的 `cam_head.png` 和两张腕部图取自真实 `reset`。`cue_*.png` 在记录完初始观测后借用相同镜头自由取景。开抽屉、开盖、释放滚珠、拨动游码等状态由展示夹具设置，具体操作在[视角配置](../test/task_views.yaml)和[拍摄脚本](../test/render_task_views.py)中。它们说明线索位置，不证明某条机械臂轨迹可行。
- `scenes` 中有 7 组房间照片，包含上述四组与场景 7、13、22，展示同一矩形桌在不同背景与饰面下的效果。全景和反向图采用自由机位。另有 4 项反光任务各 4 组[相机臂运动序列](../test/render_scene_views.py)。每段由相同任务的固定关节目标通过 `TaskEnv.step` 驱动，两只操作臂保持初始目标。第 0、36、100 帧分别记录初始、近似平移和近看，合计 101 帧。相机臂只执行观察动作，不完成物体操作。
- 可选的第三个渲染命令生成[材质样片](../test/render_material_samples.py)和 `materials/samples.json`。该命令复用默认装配车间和相机参数，只在展示场景中加上检视台。打包时若有完整样片，首页会提供材质对照入口。详见[材质说明](materials.md)。
- 可选的[物体目录导出命令](../test/object_gallery.py)读取任务实际引用的物体和着色器，复制原始贴图、材质图层与属性记录。打包后可按任务进入 `objects/index.html`，查看各物体、刚体部件和表面。更新任务资产后应重新导出。最后一步还会逐一核对这些文件和安装目录中的原件。
- 每组任务和场景的 `views.json` 包含任务与场景记录、相机内参和 USD 镜头坐标变换。运动序列还包含逐帧关节目标与实测值。任务与场景的相机 PNG 为原始 RGB，视频有编码损失。测量像素时以 PNG 为准。
- 断开后可以指定任务名重拍，例如在第一个渲染命令末尾追加 `insert_usb hang_mug`。第二个命令末尾可追加 `--studies room_random_13 set_audio_mix_clean`。重拍后重新打包。浏览器打开 `index.html`，打印首页生成场景页，打印 `tasks/index.html` 的全部详情生成任务图册。将 PDF 分别保存为 `Scenes.pdf` 与 `Active_Bench_24.pdf` 放在输出根目录，再执行打包命令即可随离线包附上。任务图册文件名中的数字取自[视角配置](../test/task_views.yaml)的任务总数。

## 重建和检查

需要本地机器人与相机、共享材质、原有圆桌源文件及 HDR。请先关闭正在使用相关资产的场景。以下前八条命令会重建资产，日常运行可直接使用已导出的 USD。`scripts/usd_python.sh` 载入项目环境内的 OpenUSD 与 PhysX 模式定义，不启动 Kit。

```bash
bash scripts/usd_python.sh -m code_assets_gen.laminate
bash scripts/usd_python.sh -m code_assets_gen.surface_details
bash scripts/usd_python.sh -m code_assets_gen.scene_materials
bash scripts/usd_python.sh -m code_assets_gen.tables
bash scripts/usd_python.sh -m code_assets_gen.lighting
bash scripts/usd_python.sh -m code_assets_gen.pedestal
bash scripts/usd_python.sh -m code_assets_gen.rooms.build
bash scripts/usd_python.sh -m code_assets_gen.objects.build

bash scripts/usd_python.sh -m unittest discover -s test -p 'test_*.py'
bash scripts/usd_python.sh -m test.check_scene_catalog
GPU=6 bash test/headless.sh -m test.check_random_episodes
```

[离线场景检查](../test/check_scene_catalog.py)对照 24 个任务的 244 个布局在四种背景下写入的 USD 内容和任务指令，共 976 次场景装配。[随机回合检查](../test/check_random_episodes.py)通过真实相机和动作接口检查配对、重置和结算。这些是工程检查，模型的主动感知增益仍需用独立的 VLA 配对实验报告。
