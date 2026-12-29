# 场景、光照与视角复现

默认评测使用任务选定的固定房间。普通任务默认在装配车间，抓娃娃使用专用机厅。改变背景时，给同一布局配上不同的房间、材质与灯光。模型仍然只获得指令、图像、相机内参和关节状态。场景选择、灯的位置、相机世界位姿和布局编号留在评测端。运行接口见[评测说明](evaluation.md)，题目与信息需求见[任务目录](task_ideas.md)。

## 房间和工作台

[房间生成器](../code_assets_gen/rooms)将建筑和陈设写入各自的 `interior.usdc`，用 `room.usda` 装配桌型、灯具和天空。室内统一为米制，+X 指向工作区前方，+Y 向左，+Z 向上。地面在 z = 0，工作面在 z = 0.765 m。外圈的陈设是静态布景，任务涉及的可动机构由任务单独装配。

| 房间 | 可辨别的结构与用途 | 层高 | 可选工作面 |
| --- | --- | ---: | --- |
| [装配车间](../code_assets_gen/rooms/workshop.py) `maker_workshop` | 卷边风管、明装线管、卷帘门、穿孔工具板、带紧固件的料盒和冲孔货架 | 3.45 m | 白橡木、白蜡木、深色层压板 |
| [茶水间](../code_assets_gen/rooms/pantry.py) `pantry_studio` | 窗下水槽、沥水架、旧木柜、毛巾、冰箱便笺、咖啡角和植物图版 | 2.85 m | 胡桃木、白橡木、浅色层压板 |
| [检验室](../code_assets_gen/rooms/lab.py) `inspection_lab` | 百叶窗、回风口、带线缆拖链的测量机、操作台、光学工作台和校准记录板 | 3.16 m | 浅色或深色层压板 |
| [娃娃机厅](../code_assets_gen/rooms/arcade.py) `arcade_hall` | 漆面木地板、双色墙裙、灯箱、彩旗、机顶公仔、并排的奖品机和扭蛋柜 | 3.12 m | 暖灰或缎面金属安装台 |

房间各处按实物尺度设置纹理。条形木地板每 2 m 排 15 块木条，车间地坪每 2.6 m 切一道缝。木工台板上的拼缝、刮痕和反射变化来自同一组纹理坐标。玻璃镶在窗框与密封条中。桌架调平脚、接线盒和电缆都在工作面以下。细小印刷、表盘刻度和屏幕图形只影响外观。检验室屏幕显示测量机上固定样块的示意图，与当前任务及答案无关。

[工作台](../assets/table)有矩形、圆形、半圆和半环形。[半环桌](../code_assets_gen/tables.py)以两台操作臂的底座中点为圆心，覆盖前方 180°，内外半径分别为 400 和 840 mm。两台操作臂和主相机的支撑机构装在独立的 272 × 740 mm 中心台上。`robot_island` 只保留这块有落地支脚的安装台。调双屏、挂画、车门检验和抓娃娃采用这种工位。屏架、画墙、车门检修架和娃娃机各自由地面支撑。环面和中心台使用各自的静态碰撞体，保留中间的空隙。切换材质时，[装配代码](../env/scene/composition.py)同时更换可见表面与碰撞体的接触材质。默认配置中的相机臂由 [250 mm 高的立柱](../code_assets_gen/pedestal.py)支撑，立柱外形有底板、槽和紧固件，碰撞用 120 × 120 mm 的保守包络。两台操作臂直接安装在桌上。

## 固定主相机

[X5](../env_cfg/robot/dual_arm_with_fixed_camera/x5.yaml) 和 [PiPER](../env_cfg/robot/dual_arm_with_fixed_camera/piper.yaml) 都把 Gemini 345Lg 的前面板中心放在两个操作臂底座中点正上方，离桌面 **600 mm**，从水平向下俯 **60°**。底座在 (−0.45, ±0.30, 0.765) m，主相机位于 (−0.45, 0, 1.365) m。相机朝 +X，画面右方朝 −Y。两个 D405 随腕部连杆运动。三路内参、曝光和分辨率与相机臂配置相同。

此前复查固定支架时，把当时 22 项任务的 X5 代表演示中左右夹爪的工具中心[投影到 640 × 480 的候选画面](../test/checks/check_head_coverage.py)。表中距离取两臂全部 63,152 个采样点中最小的一个，负值表示出画。投影只检查几何范围。夹指、持有物和线索是否被挡住，还要查看实际画面。用相机臂做[初始位固定对照](demonstrations.md#对照固定和主动视角)时，镜头位置与独立支架有差别。

| 离安装面高度 | 俯角 | 工具中心到最近画边的最小距离 |
| --- | --- | ---: |
| 600 mm | 50° | −6.8 px |
| **600 mm** | **60°** | **9.8 px** |
| 650 mm | 45° | 6.6 px |
| 700 mm | 43° | 23.2 px |
| 720 mm | 44° | 34.5 px |
| 750 mm | 45° | 40.7 px |

这组投影数字来自改版前的 X5 演示，未覆盖新加的场景。固定镜头位于底座中点正上方，相机臂的初始镜头向前伸出约 18 cm。两者高度与俯角相同，画面仍有差异。需要针对本版逐项复查腕相机可见范围。

[固定支架](../code_assets_gen/camera_stand.py)使用 40 mm 方形铝型材、底板和锁紧俯仰座。转轴位于型材顶端上方 84 mm，给俯角达到 60° 时的安装板和相机后盖留出间隙。支架的碰撞形状用静态盒近似，机身沿用原厂模型的碰撞体。调整 YAML 的 `height`（米）或 `pitch_down`（度）时，只改变立柱长度和支架位姿。支架后移以抵消镜头相对转轴的前伸量，安装脚必须完整落在同一支撑面上。俯角允许 0° 至 60°。未模拟线缆、螺纹和支架弹性。切换光学原点为 `rgb_optical_center` 时，镜头按机身中彩色镜头的实际偏移取景。

## 灯光怎样参与任务

[房间照明](../code_assets_gen/lighting.py)由窗外日光、两盏固定顶灯、随家具安装的局部灯和一组可更换的吊轨灯组成。工作台两侧的顶灯为阴影补光，装配车间每盏的 USD intensity 为 8510（4670 K），茶水间为 4260（3960 K），检验室为 4820（5610 K）。吊轨在 z = 2.60 m，矩形光源在 z = 2.48 m，长边沿 Y 轴。条灯有独立灯管、插座和折边反射罩。渲染时，灯管或扩散板给出可见轮廓，灯壳下的面光源负责照明。

[局部灯](../code_assets_gen/rooms/geometry.py)的铝槽或喷涂外壳固定在工具板支架、层板和测量机横梁上。可见的矩形发光面位于扩散板下方 1 mm，朝 −Z 照射。它们随房间固定。下表给出每盏灯的尺寸与设置，色温和强度是渲染设计值。

| 房间 | 安装位置 | 数量 | 发光面 | USD intensity | 色温 |
| --- | --- | ---: | --- | ---: | ---: |
| 装配车间 | 工具板上方 | 1 | 120 × 1804 mm | 9850 | 4350 K |
| 茶水间 | 水槽两侧的下层木架 | 2 | 22 × 694 mm | 14800 | 3000 K |
| 检验室 | 测量机横梁下 | 1 | 60 × 1304 mm | 8920 | 5500 K |

| 吊轨灯 | 发光面与中心 x 坐标 | USD intensity | 色温 |
| --- | --- | --- | --- |
| `bench_key` | 主灯 160 × 820 mm，+340 mm。辅灯 320 × 1120 mm，−300 mm | 25200、2350 | 5010 K、5310 K |
| `inspection_bars` | 三条 115 × 1080 mm，依次在 +340、−320、0 mm | 27300、5310、3320 | 5510 K |
| `softbox` | 850 × 1150 mm，居中 | 2320 | 4450 K |
| `card_spot` | 圆灯直径 330 mm，+536 mm。辅灯 280 × 900 mm，−300 mm | 42000、825 | 5100 K、5350 K |
| `rear_fill` | 400 × 1100 mm，−230 mm | 10000 | 4850 K |

[圆灯](../assets/lighting/ceiling_lamp/card_spot.usda)的双侧支架通过转轴夹紧灯壳，背部有散热片。发光面中心为 (0.536, −0.009, 2.445) m，光轴从竖直向下朝 −X 偏转 20.35°。在默认头部视角下，圆灯的倒影覆盖水平图卡中间的图案。相机臂移向图卡上方时，倒影移出图案区。侧面辅灯保留低强度补光，以免读图时出现第二块强反光。灯位和角度在整个回合内固定。

[桌面检验灯](../code_assets_gen/objects/inspection.py)放在三块样片后面。底座、立柱、锁紧的灯头及发光面组成一个刚体。发光面为 24 × 166 mm，离桌面 286 mm，光轴向 −X 下倾 30°，USD intensity 为 17000，色温为 5200 K。初始视角能看到亮着的灯头，倒影落在样片近边。移动相机时，白色窄带依次经过三个样片中心。吊轨灯 `rear_fill` 只从机器人一侧补光，避开这三条镜面光路。桌灯在任务装配时由 `/World/Lamp/Strip` 加载，房间的 `rect_lights` 只记录装配任务前已有的灯。

[娃娃机](../code_assets_gen/objects/claw_machine.py)采用独立落地机柜。游戏厅里其他机台承担背景陈设，目标机的摇杆、按键、小车、吊头、三爪、玩偶与取物挡板都有物理实体。机柜顶灯照亮玩偶，墙面灯带、灯箱和室内灯负责环境光。[默认渲染配置](../env_cfg/sim/default.yaml)使用原生分辨率抗锯齿。为让相机透过两层玻璃看到展台和奖品，[抓娃娃任务](../tasks/definitions/play_claw_machine.py)在运行期间将光线总反弹次数和镜面反射与透射次数的上限设为 8。显式配置的上限优先，任务结束后恢复原设置。

每个房间的[室外光](../assets/lighting/environment_light)有三张独立的日间全景。每次只加载一张，穹顶光提供窗外景色和环境光。下表链接到 Poly Haven 的原始照片，括号内为 USD intensity 和绕 +Z 的旋转角度。全景的亮度范围不同，强度按窗户开口所见的景物和天空分别调整。朝向固定，画面不会随相机移动产生近景视差。

| 房间 | 阴天 `overcast` | 多云 `cloudy` | 晴天 `sunny` |
| --- | --- | --- | --- |
| 装配车间 | [工业院落](https://polyhaven.com/a/overcast_industrial_courtyard)（1960，134°） | [工厂货场](https://polyhaven.com/a/factory_yard)（1840，292°） | [砖场](https://polyhaven.com/a/brick_factory_02)（5040，246°） |
| 茶水间 | [住宅花园](https://polyhaven.com/a/residential_garden)（2850，71°） | [绿篱庭院](https://polyhaven.com/a/quadrangle_cloudy)（6150，282°） | [树荫小院](https://polyhaven.com/a/studio_garden)（4520，254°） |
| 检验室 | [城市庭院](https://polyhaven.com/a/urban_courtyard_02)（1480，124°） | [滨水办公区](https://polyhaven.com/a/canary_wharf)（1480，47°） | [现代建筑群](https://polyhaven.com/a/modern_buildings_2)（3450，18°） |

两处窗洞内侧各放一盏与开口同向的矩形光源，模拟窗外散射光。平行光从窗户方向投射，阴天、多云、晴天的角直径分别为 7.5°、5°、0.85°，相应色温为 5900、5400、5010 K。阴天和多云的平行光只贡献漫反射与软阴影，避免玻璃中多出一轮白色光盘。晴天保留窄角高光。日光组独立于全景图的旋转。`scene` 中的 `rect_lights`、`distant_lights` 记录各个光源的几何和强度。

全景照片按 [Poly Haven 的 CC0 许可](https://polyhaven.com/license)随项目提供。[来源清单](../assets/lighting/environment_light/hdri/sources.yaml)记录作者、原始页面、下载地址和 SHA-256 校验值。运行和重建都使用本地的 2K、4K 文件。夜景 `night` 与影棚 `brown_photostudio` 仅在自定义配置将它们加入 `sky.include` 时可选。

矩形与圆形光源的 `normalize` 为假，光源面积会影响总出光量。桌面照度还受法向、距离、遮挡、间接光和渲染实现影响，目前没有做实物照度计标定。参数定义见 [OpenUSD LightAPI](https://openusd.org/release/api/class_usd_lux_light_a_p_i.html) 和 [Omniverse 光照说明](https://docs.omniverse.nvidia.com/materials-and-rendering/latest/lighting.html)。

四项反光任务通过 `cue.lamps` 限制吊轨灯。备用电池使用 `bench_key` 或 `inspection_bars`，车门与样片检验使用 `rear_fill`，积木小屋使用 `card_spot`。

- [车门检验](../tasks/config/mark_door_dent.yaml)把车门水平固定在落地架上，检验灯的平行倒影会随观察位置移动。灯纹经过凹坑时发生局部折弯。
- [备用电池](../tasks/config/pack_spare_battery.yaml)先读三个充电格的电量，再按极性装入电池盒。
- [表面检验](../tasks/config/mark_surface_defect.yaml)的三块样片保持相同外形和底色。擦痕只改变局部法线与粗糙度。观察桌灯倒影扫过时的变形，将标记放入对应槽内。
- [积木小屋](../tasks/config/build_card_house.yaml)要先避开覆膜图卡上的圆形高光，辨认门窗墙板的左右顺序和烟囱方向，再按图搭建。

相机曝光不随任务调整。`lamps.task_only` 中的 `card_spot` 与 `rear_fill` 仅在任务或手动场景参数明确指定时启用，普通场景在其余三组吊轨灯中抽样。关于反射如何提供或遮盖信息，见[主动观察分析](active_perception.md)。

## 配对场景和种子

[默认配置](../env_cfg/scene/default.yaml)为每个房间设置两种地板、两种墙面和两到三种工作面。房间、桌型、天空、灯组和各表面分别使用[独立随机流](../env/seed.py)。普通任务使用矩形桌。`table: robot_island` 只为机械臂提供独立支架，给落地的娃娃机、车门检验架等设备留出空间。任务还可以单独选用 `annular_table`。

不限制房间和灯组时，在三个常规房间内共有 288 种配置。备用电池有 192 种，样片检验和积木小屋各有 96 种。若指定房间，随机化只在该房间允许的范围内进行，例如抓娃娃始终在机厅。组合数描述可装配的资源，未逐一做操控实验。先抽房间，再抽该房间可用的表面，因此各组合的概率可能不同。下表列出普通任务与备用电池的示例。

| 模式或场景种子 | 房间 | 桌型与饰面 | 地板与墙面 | 室外光 | 工作灯 |
| --- | --- | --- | --- | --- | --- |
| `clean` | 装配车间 | 矩形，白橡木 | 混凝土、冷灰漆 | 阴天 | 主辅灯 |
| `random` 1 | 装配车间 | 矩形，白橡木 | 水磨石、冷灰漆 | 晴天 | 三条灯 |
| `random` 24 | 检验室 | 矩形，深色层压板 | 水磨石、象牙白漆 | 多云 | 主辅灯 |
| `random` 49 | 茶水间 | 矩形，胡桃木 | 条形木地板、暖色灰泥 | 阴天 | 普通任务用柔光箱，条灯反光任务用三条灯 |

[正式评测](../scripts/episode_plan.py)默认使用装配车间、白橡木饰面和任务指定的桌型。`--scene-mode random` 默认每轮按布局种子独立采样一个背景。需要对照表中三个背景时，追加 `--scene-seeds 1 24 49`，让每个布局都在三个房间里出现。直接调用环境时，`env.reset(seed=0, options={"scene_seed": 24})` 表示布局 0、场景 24，需用 `scene_mode="random"` 构造环境。省略 `scene_seed` 时随机模式沿用布局种子，适合单次调试。切换桌面可能改变接触响应，见[材质实测](materials.md)。若只想比较光照，应固定表面、桌型、房间和布局。

### 如何单独比较窗外光照

[日光对照组](../test/gallery/render_scene_views.py)在每一行固定任务布局、房间、工作灯、室内材料与桌型，三个场景种子只改变日光组。每个天气预设包含穹顶 HDR、朝向、窗光以及平行光的设置。光照数值未经照度计标定。全景和反向全景采用固定的展示机位，`cam_head.png` 来自正常重置后相机臂的观测。

| 房间 | 任务和布局 | 阴天 | 多云 | 晴天 |
| --- | --- | --- | --- | --- |
| 装配车间 | `insert_usb` 0 | `clean` | 1538 | 1533 |
| 检验室 | `fit_clevis_pin` 0 | 415 | 24 | 577 |
| 茶水间 | `clear_printer_jam` 0 | 49 | 2394 | 4722 |

以下命令会输出九套各含三个机位的 PNG 和对应的 `views.json`。这些种子专用于日光对照，与上面的模型评测配对种子分开。

```bash
GPU=6 bash test/headless.sh -m test.gallery.render_scene_views test/results/daylight --daylight
```

## 渲染与图册

要观察相机臂在抓取、对准、释放过程中怎样移动，见[完整操作示范](demonstrations.md)。以下命令用于检查布景和线索。

[默认相机](../env_cfg/camera/default.yaml)为三路 640 × 480 RGB，头部水平视场 96°，左右腕部约 72.93°。ISO 100、f/5、曝光 1/50 s，关闭自动曝光。使用 [Isaac Lab quality 设置](../env_cfg/sim/default.yaml)，每个物理步 4 ms，每 10 步产生一帧观测，频率 25 Hz。

默认三路相机均为方形像素，沿用 USD 原生透视投影，避免零畸变的 OpenCV 镜头在光心附近产生拼接细线。当自定义镜头的水平、垂直像素焦距相差超过 0.001 像素时，仍使用 OpenCV 针孔模型保留两轴视场角。

在 [default.yaml](../env_cfg/sim/default.yaml) 选择抗锯齿，重新启动仿真后生效。两项同时为 `true` 会报错。切换时无需修改相机分辨率、观测频率或物理步长。

| `DLSS` | `DLAA` | 渲染方式 |
| --- | --- | --- |
| `false` | `true` | 默认。按相机原生分辨率做时序抗锯齿，便于辨认刻线、铭牌和接口 |
| `true` | `false` | 以较低分辨率渲染并超分到相机输出尺寸，适合快速预览 |
| `false` | `false` | 关闭抗锯齿和依赖它的光线重建，便于检查时序残影。细边可能出现锯齿和闪烁 |

以上模式均关闭帧生成。生成一张图的实际耗时决定采集速度。[演示录像](demonstrations.md)按仿真时间编码，播放速度不随 GPU 负载变化。

在仓库根目录运行。下面的 Linux 容器示例让 CUDA 与 Vulkan 指向同一张物理卡 6。三条 `GPU=6` 命令分别启动 Kit，应串行执行。`--video` 需要 FFmpeg 的 H.264 编码器，`--webm` 另生成 VP9 兼容副本。最后一条命令在 CPU 上检查任务和场景元数据、相机内参、原图规格、每段轨迹及视频帧数。检查视频时需安装 `ffprobe`。

```bash
out=test/results/review
GPU=6 bash test/headless.sh -m test.gallery.render_task_views "$out/tasks"
GPU=6 bash test/headless.sh -m test.gallery.render_scene_views "$out/scenes" --video
GPU=6 bash test/headless.sh -m test.gallery.render_material_samples "$out/materials"
bash scripts/usd_python.sh -m test.gallery.object_gallery "$out/objects"
.venv/bin/python -B -m test.gallery.build_studio "$out" --webm --zip
bash scripts/usd_python.sh -m test.gallery.check_studio "$out"
```

- `tasks` 中每题的 `cam_head.png` 和两张腕部图取自真实 `reset`。`cue_*.png` 在记录完初始观测后借用相同镜头自由取景。开抽屉、开盖、拨动游码等状态由展示夹具设置，具体操作在[视角配置](../test/gallery/task_views.yaml)和[拍摄脚本](../test/gallery/render_task_views.py)中。它们说明线索位置，不证明某条机械臂轨迹可行。
- `scenes` 包含九组房间照片。上表四组和场景 7、13、22 使用矩形桌。场景 5 展示挂画，`room_arcade` 展示落地娃娃机。这两组都使用独立安装台。全景和反向图采用自由机位。另有电池、样片、积木小屋各四组[相机臂运动序列](../test/gallery/render_scene_views.py)。相机臂通过 `TaskEnv.step` 到达两个观察位置，两只操作臂保持初始目标。第 0、36、100 帧分别记录初始、平移和近看，合计 101 帧。
- 可选的第三个渲染命令生成[材质样片](../test/gallery/render_material_samples.py)和 `materials/samples.json`。该命令复用默认装配车间和相机参数，只在展示场景中加上检视台。打包时若有完整样片，首页会提供材质对照入口。详见[材质说明](materials.md)。
- 可选的[物体目录导出命令](../test/gallery/object_gallery.py)读取任务实际引用的物体和着色器，复制原始贴图、材质图层与属性记录。打开 `objects/index.html` 可查看各物体、刚体部件和表面。三款接电显示器都用中间电源口和相同的线头偏移，方便比较外观。其他物体显示所属任务的线索图。更新资产后应重新导出，再逐项对照 USD 引用与安装文件。
- 每组任务和场景的 `views.json` 包含任务与场景记录、相机内参和 USD 镜头坐标变换。运动序列还包含逐帧关节目标与实测值。任务与场景的相机 PNG 为原始 RGB，视频有编码损失。测量像素时以 PNG 为准。
- 断开后可以指定任务名重拍，例如在第一个渲染命令末尾追加 `insert_usb hang_picture`。第二个命令末尾可追加 `--studies room_arcade pack_spare_battery_clean`。重拍后重新打包。浏览器打开 `index.html`，打印首页生成场景页，打印 `tasks/index.html` 的全部详情生成任务图册。将 PDF 分别保存为 `Scenes.pdf` 与 `Active_Bench_20.pdf` 放在输出根目录，再执行打包命令即可随离线包附上。任务图册文件名中的数字取自[视角配置](../test/gallery/task_views.yaml)的任务总数。

## 重建和检查

需要本地机器人、相机、共享材质、圆桌源文件、[材质扫描原图](../code_assets_gen/finishes/scans.yaml)、日光全景和双屏的 [HDR](../assets/object/dual_monitors/material/lago_disola_4k.hdr)。这些源文件与导出的资产一起保存在 `assets/` 下。运行时直接使用已导出的 USD。关闭正在使用这些资产的场景后，可按下列顺序离线重建。`scripts/usd_python.sh` 载入项目环境内的 OpenUSD 与 PhysX 模式定义，不启动 Kit。

```bash
bash scripts/usd_python.sh -m code_assets_gen.finishes.build
bash scripts/usd_python.sh -m code_assets_gen.laminate
bash scripts/usd_python.sh -m code_assets_gen.surface_details
bash scripts/usd_python.sh -m code_assets_gen.scene_materials
bash scripts/usd_python.sh -m code_assets_gen.robot_finishes
bash scripts/usd_python.sh -m code_assets_gen.camera_finishes
bash scripts/usd_python.sh -m code_assets_gen.tables
bash scripts/usd_python.sh -m code_assets_gen.lighting
bash scripts/usd_python.sh -m code_assets_gen.pedestal
bash scripts/usd_python.sh -m code_assets_gen.camera_stand
bash scripts/usd_python.sh -m code_assets_gen.rooms.build
bash scripts/usd_python.sh -m code_assets_gen.objects.build

bash scripts/usd_python.sh -m unittest discover -s test -p 'test_*.py'
bash scripts/usd_python.sh -m test.checks.check_scene_catalog
GPU=6 bash test/headless.sh -m test.checks.check_random_episodes
```

[离线场景检查](../test/checks/check_scene_catalog.py)对照 18 项评测任务的 114 个开发样例在四组环境下写入的 USD 内容和任务指令，共 456 次场景装配。检查几何、变体及关节初态是否重复，任务指定的房间、工作台和灯具是否保留，以及切换场景时任务配置与几何是否一致。装配检查不执行抓取。
