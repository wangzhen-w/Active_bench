# Active Bench

当前开发内容是桌面房间的 3D 建模、PBR 材质和灯光。每间房的 `room.usda` 都可以直接用 USD 查看器打开。开发预览使用 Isaac Sim 的 RTX 路径追踪渲染静帧。

## 项目目录

| 目录 | 职责 |
| --- | --- |
| `env/` | 组合静态 USD 房间，按指定参数或种子选择桌型、材质和光照。 |
| `env_cfg/` | `scene/default.yaml` 集中设置场景默认值和随机候选规则。 |
| `assets/` | 房间、桌子、光照和材质的可加载资产。 |
| `tasks/` | 当前为空。以后每个任务的代码和 YAML 定义任务物体、初始摆放、执行逻辑与成功条件。 |
| `test/` | 开发预览入口、看房用的相机参数、测试代码和测试专用道具。可整体移除。 |
| `scripts/` | 预留正式 benchmark 命令入口。当前预览入口在 `test/render.py`。 |
| `policy/` | 预留策略适配代码。 |
| `code_gen/` | 预留资产制作工具。 |

### 场景代码放在哪里

新增功能时，先看现有模块能否承接。功能有独立职责时，再随第一份实现、配置或资产一起创建对应目录。

| 目录 | 职责 | 当前内容 |
| --- | --- | --- |
| `env/scene_manager/` | 从资产库选择本局配置，并将房间、家具、外观和光照组合进 USD 场景 | `layout_manager.py` 负责选择，`scene.py` 负责加载和绑定 |
| `env/seed_manager/` | 按种子重复采样，对房间、桌子和光照等选项使用独立随机序列 | `seed.py` |

看房用的 `room` 和 `overview` 两个机位由 `test/camera_config.yaml` 定义。调整看图角度时改这里。要修改模型、桌面纹理或顶灯本身，改 `assets/` 下对应的 USD、MDL 或贴图。

## 安装与开发预览

在装有 NVIDIA RTX 显卡及驱动的 Linux 主机上使用 Python 3.11 和 Isaac Sim 5.1。已有项目环境时可直接运行渲染命令。

```bash
cd /workspace/code/Active_bench
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

```bash
.venv/bin/python test/render.py --list
.venv/bin/python test/render.py --mode clean --camera room --gpu 0
.venv/bin/python test/render.py --room open_ceiling_room --camera room
.venv/bin/python test/render.py --mode random --seed 7 --table round_pedestal --camera room
.venv/bin/python test/render.py --room wide_window_room --lamps single_disk_neutral --camera room
```

首次启动请按 Isaac Sim 提示确认许可。开发预览默认从 `room` 机位拍摄空桌房间。`--camera overview` 切换全景，`--camera-pos X Y Z` 临时调整所选机位的位置。`--output` 指定图片路径，默认是 `/workspace/tmp/active_bench/scene.png`。`--save-scene` 导出组合后的房间 USD，保留对项目资产的引用。

## 房间如何加载

1. 打开 `assets/room/<房名>/room.usda` 即可查看默认房间。Python 中调用 `env/scene_manager/scene.py` 的 `load_room(stage, room=DEFAULT_ROOM, *, layers=())`，会把指定房间引用到场景的 `/World`。例如 `load_room(Usd.Stage.CreateInMemory(), room="offset_window_room")` 加载偏窗房及其默认外观。
2. `compose_scene` 引用同一文件中的 `/RoomStructure`，选择它的 `table` 变体，并装入本局选中的顶灯、环境光和材质。`layout_manager.py` 读取 `env_cfg/scene/default.yaml`，扫描资产目录并应用文件里的候选规则。`clean` 默认选择 `wide_window_room`，`random` 按种子采样。
3. `test/render.py` 导出组合后的静态场景。RTX 渲染器打开该场景，在临时会话中添加相机，并保存图片。新版导出的 USD 可直接重开。旧导出若依赖已移除的房间变体，需要按该局记录的 `sky`、`lamps`、`finish`、`floor`、`wall` 和桌型重新导出，才能重现原来的非默认外观。

| 模式 | 房间选择 | 局内变化 |
| --- | --- | --- |
| `clean` | 默认 `wide_window_room`。调用方传入的条件与它不兼容时，顺序选取第一间兼容房间。 | 三间房共用一组默认外观，包括矩形白橡木桌、晴天庭院 HDR 和中性色温长灯。 |
| `random` | 默认按 seed 抽房间。`--room <名称>` 可固定一间，显式传 `--room random` 与省略房名等效。 | 三间房均可按种子分别抽桌型、桌面、地板、墙面、天空和室内灯。每个因素使用独立随机序列，固定桌型后其余因素仍能成对比较。 |
| `preview` | 直接指定房间、桌子或光照即可进入预览，也可显式指定模式。 | 开发脚本把手动选择作为本次加载的约束，其余选项采用同一份 YAML 的默认值。 |

逐项控制使用 `--table`、`--finish`、`--sky`、`--lamps`、`--floor` 和 `--wall`。下面两局只有桌面材质不同，可以直接比较纹理和窗光在桌面上的反射。

```bash
.venv/bin/python test/render.py --room wide_window_room --camera room \
  --table round_pedestal --finish white_oak --output /workspace/tmp/active_bench/oak.png
.venv/bin/python test/render.py --room wide_window_room --camera room \
  --table round_pedestal --finish marble --output /workspace/tmp/active_bench/marble.png
```

在 Python 中调用 `compose_scene` 时，可以传入 `limits={"room": ["offset_window_room"], "sky": ["sunny"]}` 这样的环境约束。随机局需要单独调整灯光时，`random_layer` 可指定环境 USD 覆盖层。加载器会扫描已安装的房间和桌型。在 `default.yaml` 中，每个组件都有自己的 `default`。可在同一项下写 `include` 或 `exclude` 来限定候选，例如在 `room` 下设置 `exclude: [open_ceiling_room]`，即可只在两间有窗房之间采样。

### 怎样选择环境光与顶灯

在 `env_cfg/scene/default.yaml` 中，`sky.default` 设置为 `sunny`，`lamps.default` 设置为 `linear_strip_uplights_neutral`。所有房间共用这两个默认值。加载器扫描 `assets/lighting/environment_light/*.usda` 和 `assets/lighting/ceiling_lamp/*.usda`，以文件名作为预设名。环境光预设包含 HDR、亮度和方向，顶灯预设包含灯体、发光面和色温。新预设放进对应目录便会参与采样。

`random` 用房间、天空、顶灯三个独立的种子序列，分别等概率抽取一个兼容候选。顶灯的每个预设文件算一个候选，因此同一灯型有多个色温时，抽中该灯型的总概率也更高。指定完整灯名可以跨房间复现同一款灯，例如 `--room wide_window_room --lamps single_disk_neutral`。配置和命令行均使用顶灯 USD 去掉扩展名后的完整文件名。运行 `.venv/bin/python test/render.py --list` 可以查看资产候选，指定 `--room <名称> --list` 还可查看该房间的光照默认值。

房间的 `/RoomStructure` 记录以米为单位的天花板安装中心 `activeBench:ceilingMount` 和可用长宽 `activeBench:ceilingSpan`。`env/scene_manager/fixtures.py` 测量灯具的实际包围盒，跨房安装时将灯体顶面贴齐安装高度，必要时水平旋转。只有按原尺寸仍放不进安装区域的灯才会从这个房间的候选中剔除。当前三间房均可搭配四种环境光和十种顶灯预设。

直接打开 `room.usda` 时，文件末尾的默认房间引用一套预览光，USD 查看器也能照亮房间。bench 加载同文件中名为 `RoomStructure` 的结构部分，因此更改 YAML 的默认值或切换灯具时，预览光不会叠加到本局光照上。

### 怎样增加可选材质

1. 在 `assets/material/<名称>/` 下放一款材质。每个目录有自己的 `material.usda`、MDL 和所用贴图。USD 入口提供一个默认 Material，MDL 文件导出一个材质。例如冷色涂料的入口是 `assets/material/cool_paint/material.usda`，命令行用 `--wall cool_paint`。
2. 地板、墙面、桌面会按目录名自动发现新材质。在 `default.yaml` 中分别编辑 `floor.exclude`、`wall.exclude` 和 `tabletop.exclude`。三份名单独立生效，例如将 `wall.exclude` 改为 `[]` 只会放开墙面。
3. 运行 `.venv/bin/python test/render.py --list` 查看实际候选，或用 `--mode random --seed 3` 渲染一局。`--finish` 对应配置的 `tabletop`。要比较另一套场景预设，可以传 `--scene-config <路径>`，Python 入口对应 `compose_scene(..., scene_config=路径)`。复制 `default.yaml` 即可得到含默认值和候选规则的完整预设。

表面对应哪些 USD 网格由 `env/scene_manager/layout_manager.py` 中的 `SURFACE_BINDINGS` 指定。例如，开顶房的墙板和窗框共用材质槽，换墙面时只匹配墙板。随机模式对每个表面分别从排序后的候选中等概率选一项。相同资产库、预设和 seed 可以复现同一局；增加候选或修改其名称会改变排序，同一个旧 seed 也可能选到不同材质。每局实际选中的名称都保存在导出的 USD 的 `activeBench:environment` 中。

## 房间与桌面资产

| 房间目录 | 直接打开 `room.usda` 时可辨认的特征 | 模型自带的预览环境光 |
| --- | --- | --- |
| `wide_window_room` | 圆角房，大窗居中，宽约 4.80 米，窗台高约 0.33 米，带百叶、矮柜和一套长条顶灯。灯带的上下出光分开建模。 | `sunny` |
| `offset_window_room` | 直角房，窗洞偏左，宽约 3.08 米，窗台高约 1 米。默认两盏矩形面板灯，也可换装一盏圆盘灯。 | `sunny` |
| `open_ceiling_room` | 开顶房，带木饰面、拼花地板和一盏长条顶灯。地面上表面对齐到基准高度零。 | `brown_photostudio` 天空预设，穹顶灯强度 1000。默认顶灯为白光，`lamps=single_rect_strip_original`。 |

两间有窗房都朝 +Y，窗外近景是露台、花槽和灌木网格，远景和入射光使用同一张 HDR。庭院天空和近景数据源见 [Studio Garden](https://polyhaven.com/a/studio_garden)、[Residential Garden](https://polyhaven.com/a/residential_garden)、[Courtyard Night](https://polyhaven.com/a/courtyard_night)、[Planter Box 02](https://polyhaven.com/a/planter_box_02) 与 [Shrub 02](https://polyhaven.com/a/shrub_02)。

三间房均配有 `rectangular_worktable` 和 `round_pedestal`。矩形桌为 1.20 × 0.70 米，圆桌直径为 0.96 米。圆桌有 3 毫米桌沿倒角、单柱、铸造底盘、橡胶脚圈和安装件。顶面使用与形状匹配的箱体或圆柱碰撞体。两种桌型使用相同的桌面纹理方向和每米纹理密度。静摩擦和动摩擦系数均固定为 0.85，恢复系数为零，便于单独评估视觉变化。默认桌面为 `white_oak`，随机外观还包括胡桃木、大理石、搪瓷和不锈钢等。带纹理的桌面材质提供基础色、切线空间法线和粗糙度，均匀表面使用着色器常量。红木的粗糙度在 ORM 贴图的绿色通道中。颜色按 sRGB 读取，法线与粗糙度按线性数据读取。

两间有窗房的矮柜台面使用胡桃木 PBR。偏置窗房的软木板和纸张各使用一套匹配的基础色、法线和粗糙度，软木另外使用环境遮蔽通道。两间房的柜上盆栽使用同一款扫描模型，共同引用材质库中的 2K 贴图。玻璃、金属紧固件等均匀表面直接在着色器中设置折射率、金属度或粗糙度。[盆栽素材](https://polyhaven.com/a/potted_plant_04)

### 目录与加载

```text
assets/
  room/<房名>/
    room.usda              房间结构、桌型变体，以及独立打开时使用的默认预览组合
    models/                房壳和房间内的其他固定模型
      shell.usda 或 .usdc   墙、地板、窗洞等实际网格
      credenza.usda        有窗房的矮柜，包含柜体、台面和拉手
      potted_plant.usdc    有窗房的柜上盆栽
      window_terrace.usdc  有窗房的窗外露台
  table/                   两种操作桌的网格、碰撞体与接触参数
  material/
    white_oak/             white_oak.mdl、贴图和 USD 材质入口
    mahogany/              原版 Mahogany_Planks.mdl、配套贴图和 USD 材质入口
    wood_strip_flooring/   三间房共用的木条拼接地板，含 MDL、4K 贴图和 USD 入口
    white_plastic/         暖色哑光塑料
    neutral_white_plastic/ 中性白塑料
    dim_white_plastic/     暗白塑料
    wood_wall/             大窗房的 2K 橡木饰面
    pale_wood_panel/       开顶房的 4K 浅色木板，有独立的木纹和法线
    plaster/               基础石膏
    cool_paint/            冷色涂料
    warm_plaster/          暖色石膏
  lighting/
    environment_light/     环境光预设，每个 .usda 定义一盏穹顶灯
      hdri/                穹顶灯采样的 .hdr 全景图
    ceiling_lamp/          顶灯预设，每种布局与色温一个 .usda
      models/              灯罩、外框等可见部件的 .usdc 模型
```

`room.usda` 直接引用 `models/` 里的固定模型，设置它们的位置，并定义该房型可用的桌型。两间有窗房的入口都把房壳、矮柜、盆栽和露台放在 `Room`、`Cabinet`、`Planter` 和 `WindowTerrace` 四个同级节点。移动柜子时改入口中 `Cabinet` 的变换，换柜面材质时改该房间 `models/credenza.usda` 中的 `Looks/counter_wood`。墙体、窗框和百叶在 `models/shell.usda` 里，开顶房的房壳使用 `models/shell.usdc`。`--room` 使用 `assets/room/` 下包含 `room.usda` 的目录名。

每个表面都有自己的 `material/<名称>/material.usda`，在空场景里也能单独加载。模型记录哪块网格用哪个材质，材质库记录该表面遇光的样子。拼花和石膏可以平铺到有 UV 坐标的新网格上。盆栽等扫描模型的贴图为花盆、土壤、叶片各留了一块区域，复用时需要匹配模型的 UV 坐标。碰撞体的摩擦等物理参数归桌型或道具管理。

每种材质的 `material.usda` 同时接好两种着色输出。开发预览的 RTX 路径追踪优先使用 MDL 输出，通用查看器可以使用 USD Preview Surface 输出。两者都能读取高分辨率贴图。表面的反射、透射和法线效果由选中的着色器和参数决定。

例如，`wood_strip_flooring/material.usda` 引用同目录的 `wood_strip_flooring_4k.mdl`。MDL 里给 Isaac Sim 内置的 OmniPBR 配上 4096 × 4096 的木纹颜色、法线、粗糙度和环境遮蔽贴图。三间房选择 `--floor wood_strip_flooring` 时都使用这份材质。红木、胡桃木和纸张沿用各自的原版 MDL。玻璃通过自己的 MDL 调用 Isaac Sim 内置的 OmniGlass。

选择 `--sky sunny` 时，`lighting/environment_light/sunny.usda` 创建穹顶灯，将强度设为 1800，并设置全景方位。它读取 `hdri/studio_garden_8k.hdr`，图中每个方向的像素决定从那个方向照进来的光的颜色和相对亮度。两间有窗房共享这份图片和预设。室内摄影棚全景也可以用作环境光。

选择 `--room offset_window_room --lamps dual_rect_panels_warm` 时，场景加载器引用 `lighting/ceiling_lamp/dual_rect_panels_warm.usda`。文件直接定义两盏矩形灯的位置、发光面尺寸、3200 K 色温和每盏 915.2 的强度，并引用 `models/dual_rect_panels.usdc` 作为相机看见的灯体。预设内的 MDL 参数 `inputs:emissive_color` 与 `inputs:emissive_intensity` 控制灯罩的发光外观。USD 的文本格式 .usda 方便直接调整参数，二进制格式 .usdc 用来存储网格数据。`--lamps single_disk_neutral` 选择半径 0.46 米、5000 K 的单圆灯及圆形灯罩。直接打开模型时，大窗房带有长条灯和前后两路向上照明，开顶房带有单长条灯。

## 验证

USD 组合测试检查房间全部变体的依赖路径、桌面碰撞尺寸、PBR 通道、环境约束、同种子对照以及保存和重新打开场景。它们可在独立环境中运行。

```bash
uv run --no-project --isolated --python 3.11 --with usd-core --with PyYAML python -m unittest discover -s test -v
```

组合测试还会将 `test/fixtures/occlusion/` 里的挡板和球作为单独的 USD 布局加载，检查场景组合与材质引用。
