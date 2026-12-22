# 材质、物体描述与运行时参数

## 从一个物体看加载过程

以 [U 盘](../assets/object/usb_drive/object.usda)为例。[任务配置](../tasks/config/insert_usb.yaml)给出物体名、初始位置和评测指令，[place_object](../tasks/core/base_task.py) 引用该目录的 `object.usda`。USD 再组合几何、着色器、碰撞体和物理参数。机构的入口还装配各刚体和关节，见[茶箱](../assets/object/tea_chest/object.usda)。

| 文件或字段 | 含义 | 对评测的作用 |
| --- | --- | --- |
| `object.usda` | 物体入口，含变体、质量、质心、惯量或机构装配 | 仿真直接读取 |
| `geometry.usdc` | 几何、UV、碰撞形状、材质绑定、装配基准 | 供渲染、接触和任务判定使用 |
| `material/material.usda` 与所引用的贴图 | 表面着色网络和接触材料 | 渲染器读取外观，物理引擎读取接触属性 |
| `properties.yaml` 的 `description` | 一句不含回合答案的物体或部件描述 | 供检索、编写指令和检查资产使用，同时写入物体根节点的 `documentation` |
| 完整物体的 `description.json` | `caption` 列出名称、颜色、材质、尺寸、形状和用途，`description` 提供两条名词短语 | 物体浏览页读取导出文件，任务指令使用相同的[词汇源](../env_cfg/object/captions.yaml) |
| `materials`、`parts`、`bodies` | 材料密度和接触参数、各部件的体积与质量、刚体各变体的质量分布 | 导出记录，供测试核对 USD 和物理引擎中的数值 |
| `links` | 装配件引用的子刚体名 | 子目录各有自己的属性记录 |
| USD 文件头的 `doc` | 设计假设、简化、来源和参考链接 | 保留建模依据，便于审查和重建 |

当前评测不读取 `properties.yaml`。手改其中的摩擦或质量不会改变仿真。要修改物体，编辑[对应生成器](../code_assets_gen/objects)并重新导出。过去的 `assumptions` 和 `references` 已移出属性表，设计依据保留在生成器和 USD 图层文档中。USD 的 `references` 负责组合几何及材质，需保留。

[物体描述目录](../code_assets_gen/objects/descriptions.yaml)以资产相对路径为键。65 款现役物体共包含 99 个刚体条目和 14 个机构装配条目。描述固定外观和用途。砝码的资产说明可以写明实际刻字，天平的通用说明和任务指令不透露本轮两枚砝码的克数与总重。

[TaskEnv](../env/task_env.py) 只把任务解析后的指令、相机观测及关节状态发给策略。[显示器插电](../tasks/definitions/connect_monitor_power.py)从实际选中的型号中抽取一条短语替换 `{monitor}`。例如象牙白款可以写作 “ivory monitor” 或 “off-white desktop display with a champagne-coloured metal stand”。这两种说法都能配上三种插口位置。颜色和材料描述用于指代真实的机身，改变外观需要更换 USD 实例或材质。其他任务仍按各自的目标模板生成指令。`cue.description` 和完整的资产记录留在评测端。

[词汇解析](../env/object_language.py)与[模型导出](../code_assets_gen/objects/model.py)共用词汇源，因此离线查询指令不依赖本地 USD。共有 65 份完整物体说明。装配中的独立商品也有自己的条目，如天平从 `calibration_weight/` 引用的四款砝码。三个长度的刮刀共用指代表达，避免通过文字透露篮底情况。

## 外观与接触各用哪些数据

[material.usda](../assets/object/mini_pc/material/material.usda) 是一个可以直接阅读的 USD 图层，记录着色器、贴图相对路径、UV、色彩空间和参数连接。渲染时加载它引用的图片。当前任务物体引用 872 张 PNG，包含 410 张底色、230 张法线、230 张粗糙度和两张用于[表面检测](../assets/object/inspection_tray/material)的磨损贴图。另有一张双屏共用的 HDR。机箱拉丝、注塑纹、锤纹漆、纸纤维、织物和木纹使用[可重建纹理](../code_assets_gen/objects/surface.py)。同一表面的图样、微小起伏与光泽变化共用纹理坐标。`tile_mm` 控制重复一格的物理长度，种子固定，保持同一产品在不同回合的外观一致。

- `basecolor_*.png` 使用 sRGB 存储颜色，避免将高光或场景阴影烘进底色。
- `normal*.png` 是切线空间法线，按 `raw` 读取并由 [0, 1] 映射至 [−1, 1]。
- `roughness*.png` 按 `raw` 读取，以各材质指定的粗糙度为中心变化。视觉粗糙度控制反射，接触摩擦另行指定。
- 一组编号零件共用相同的纹理种子，避免让随机纹路暴露编号。磁盘文件名带零件名，例如 `normal_deep_socket_13.png`，以免同时载入多个副本时争用同名的 RTX 纹理缓存。
- 简单色块、印字和标记可以使用常量材质或嵌色几何。插孔、凹槽和承重面由实际几何与碰撞形状表达。纹理不会产生碰撞起伏。

[建模接口](../code_assets_gen/objects/model.py)把每个刚体的承重主体、薄表面细节与碰撞形状分开。`Visuals` 下的实体参与质量、质心和惯量计算，`Finish` 下的细节随所属部件一起运动，用于表现接缝、压纹、铭牌、沉头螺钉和其他外观细节。这些细节的质量归入主体的等效材料，导出时不重复计算。`surface_only` 标记仅用于外观的材质。`Collision` 单独定义受力和接触面。需要判断遮挡时，应把可见的主体与细节都纳入光线相交检查。

图像连接和色彩空间遵循 [OpenUSD UsdPreviewSurface 规范](https://openusd.org/release/spec_usdpreviewsurface.html)。[环境材质生成器](../code_assets_gen/finishes/export.py)让 OmniPBR 和 UsdPreviewSurface 引用相同的底色、法线和粗糙度贴图。每个带物理参数的材质还应用 [UsdPhysicsMaterialAPI](https://openusd.org/release/api/class_usd_physics_material_a_p_i.html)。碰撞体使用 [physics 用途的材质绑定](https://openusd.org/release/api/class_usd_shade_material_binding_a_p_i.html)，包括不可见的桌面、地面和窗玻璃碰撞体。

## 怎样查看物体实际引用的图片

按[场景复现步骤](scenes.md)导出物体目录并打包。在总览中选择一个任务，点击“本题物体与贴图”。也可以直接打开 `objects/index.html`。选择天平砝码或插电显示器时，左侧展示所选型号的自由机位图和布局编号。其他物体使用任务线索图。随录像发布的目录使用该任务的录像帧，画面可能只包含部分物体。展开“名称、颜色、材质与其他属性”可查看所选实例的六组英文词汇，也可以下载该实例的 `description.json`。

[目录生成器](../test/gallery/object_gallery.py)遍历任务实际引用的 65 款物体。99 个刚体文件夹共声明 661 个材质，其中 410 个连接底色、法线和粗糙度，两个 LCD 使用同一张自发光贴图，249 个使用常量。部分材质共享图片。页面从 USD 着色器连接中读取文件名、色彩空间、缩放与偏置。点开贴图可以查看原图，下载链接会提供对应的 `material.usda` 和 `properties.yaml`。离线包保留相对路径。单独移动材质图层时也要复制对应的图片，并保持相对路径不变。

- **双屏**的两个 `LCD` 从 [Lago d’Isola](https://polyhaven.com/a/lago_disola) 全景中各取一段，中间跳过对应两侧边框的 20 mm。屏幕倾斜或滑动时，湖岸、山脊和屏框一起移动。[生成器](../code_assets_gen/objects/dual_monitor.py)在建模时校验本地 HDR 的 SHA-256。

- **反光窗**。选择“挑出满电电池装入旅行盒”对应的 `battery_charger`，查看 `Window` 和 `Segments`。两者的透明涂层粗糙度都为 0.06。连续的反光可以遮住两种底色之间的差异。
- **擦痕**。对比 `inspection_tray` 的 `Polish` 和 `Wear`。两张底色图逐字节相同，法线和粗糙度图不同。图中的蓝紫色表示切线空间法线，灰度值要结合各自着色器的缩放和偏置解释。
- **装配件**。`beam_balance` 的两个盘位各自引用 `calibration_weight/` 下的 5、10、20、50 g 砝码。两处可选同一型号，各有独立的刚体和接触。核对总重时只计入两处实际装上的砝码。

带接触参数的表面在导出时会逐项核对 USD 与属性记录。没有独立接触参数的材质在网页上用横线表示。只为质量计算设置的密度也会显示出来。图册的数据仅面向资产审查，评测接口不会读取这份目录。

## 机械臂和相机外壳

[机械臂外观层](../code_assets_gen/robot_finishes.py)为 X5、Piper 和 Franka Panda 的可见网格提供局部 UV、涂层和微观起伏。X5 还使用按折角分开的逐面顶点法线。外观层通过 `robot.usda` 引用，与原始 CAD 转出的网格分开保存。壳体的喷涂、拉丝件与弹性体采用不同的粗糙度和金属度。这些设置是视觉估计，未经实物样片标定。

[相机外观层](../code_assets_gen/camera_finishes.py)在 D405、D435、D455 和 Gemini 345Lg 的原始外壳上按面分配外壳、边框和光学窗材质。单体前盖的镜筒图案以本机 CAD 和光学基线为参考。`finishes.usdc` 随各机型的 `.usda` 装配，运行时读取同名 `.usdc`。这些覆盖层只改外观，原始三角形、光心、镜头内参、关节、碰撞和驱动仍由原模型和装配配置提供。

## 场景材料如何选值

[脚本中的完整清单](../code_assets_gen/scene_materials.py)对应 `assets/material` 的 62 种共享材质。以下数值面向干燥、清洁的室内接触，属于工程估计。密度按实体材料、涂层基材或多孔材料的等效体积密度取值。静态地板和桌面不会因密度改变而运动。任务物体仍使用各自的建模密度和导出的质量、惯量。

| 共享材质 | 静摩擦 | 动摩擦 | 恢复系数 | 密度 kg/m³ |
| --- | ---: | ---: | ---: | ---: |
| `white_oak` 默认桌面 | 0.50 | 0.36 | 0.12 | 755 |
| `walnut` | 0.47 | 0.33 | 0.11 | 640 |
| `ash` | 0.49 | 0.34 | 0.12 | 680 |
| `linen_laminate`、`basalt_laminate` | 0.44 | 0.32 | 0.09 | 1400 |
| `mahogany` | 0.46 | 0.32 | 0.10 | 620 |
| `concrete` 默认地面 | 0.72 | 0.55 | 0.08 | 2350 |
| `terrazzo` | 0.50 | 0.37 | 0.12 | 2350 |
| `wood_strip_flooring` | 0.49 | 0.35 | 0.09 | 680 |
| `wood_tiles_fineline` | 0.48 | 0.34 | 0.09 | 700 |
| `cork` | 0.61 | 0.47 | 0.12 | 250 |
| `black_rubber` | 0.92 | 0.72 | 0.16 | 1120 |
| `satin_steel` | 0.38 | 0.27 | 0.15 | 7900 |
| `thin_window_glass` | 0.38 | 0.26 | 0.22 | 2500 |
| `neutral_white_plastic` | 0.42 | 0.30 | 0.14 | 1050 |

[共享饰面配方](../code_assets_gen/finishes/build.py)包含 22 种饰面。17 组扫描材质按 [Poly Haven 的 CC0 许可](https://polyhaven.com/license)使用。[清单](../code_assets_gen/finishes/scans.yaml)列出作者、来源页、尺寸、下载地址和 SHA-256。每组的原始底色、粗糙度、OpenGL 法线保存在 `assets/material/scans/`。生成器离线读取这些文件，旋转木纹时同步变换法线方向。原图供重建使用，运行时只需生成后的贴图。

默认白橡木台面将 [Wood Table Large](https://polyhaven.com/a/wood_table_large) 的拼板、木皮纹理和旧工作台磨痕合成在 1.55 m 的纹理周期内。白蜡木保留缎面外观。混凝土地坪使用骨料、切缝和局部磨亮的封层。浅亚麻纹和深玄武岩纹均为同类高压装饰层压板，使用相同的接触参数。`basalt_laminate` 的名称指花色，密度取层压板的值。

实际摩擦与配对材料、表面处理和工况有关。[材料对照表](https://www.physlink.com/reference/frictioncoefficients.cfm)可用于了解量级，无法据此唯一确定单个表面的系数。双方都采用默认组合模式时，PhysX 对两个系数取算术平均。有一方显式指定其他模式时按组合优先级计算。详见 [Isaac Sim 5.1 的接触规则](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)、[PhysX 默认值](https://nvidia-omniverse.github.io/PhysX/physx/5.4.1/_api_build/classPxMaterial.html)与[组合公式](https://nvidia-omniverse.github.io/PhysX/physx/5.4.1/_api_build/structPxCombineMode.html)。

## 怎样检查同一材质的外观和参数

[表面细节生成器](../code_assets_gen/surface_details.py)给 19 种纯色材料增加切线法线与粗糙度变化。钢和铝有同向的细磨痕，喷粉与搪瓷表面起伏尺度不同，织带则有经纬交错和线间遮蔽。保留色料参数，便于在房间中给同种涂层或织物配不同颜色。生成器从有长度单位的周期性高度场求梯度。纹理尺度按每米一个 UV 单元的家具约定给出，其他 UV 展开比例下纹理也会相应缩放。它描述表观起伏，不改变碰撞面。

按[场景复现步骤](scenes.md)生成样片后，打开 `materials/index.html` 选择 A、B 两种材质。页面列出各表面的参数与默认组合时的接触系数。样片图直接来自 Isaac RTX。左边是直径 92 mm 的球体，便于观察反射轮廓。右边是 144 × 136 × 18 mm 的圆角平板，底部衬黑白条纹，可观察透光和折射。标尺总长 50 mm，纹理在平面上的一格为 400 mm。球和平板只是对比外观的试样，例如薄窗玻璃在球面上仍按自己的薄片着色模型渲染。

[拍摄脚本](../test/gallery/render_material_samples.py)为每种样片重新装配同一个车间，在启动渲染前给球和平板绑定对应的材质。这样能避免在同一个模型上切换材质时残留上一张贴图。黑白条纹位于平板下方 4.5 mm。两种玻璃平板沿用房间窗玻璃的 `primvars:doNotCastShadows` 设置，避免渲染器给底板投下不透明阴影。这个近似适合观察折射，不能用来测量玻璃透光率。

脚本从装配好的 `UsdPhysics.MaterialAPI` 读取接触参数，核对镜头位姿、内参和场景设置，静止渲染 60 帧后保存原图。样片使用独立的展示机位，评测相机沿用正常的复位流程。打包后的检查会将每种样片的贴图清单和物理参数与独立加载的 USD 源文件逐一比对。

[打包脚本](../test/gallery/build_studio.py)核对记录和材料清单。当前 62 种共享材质中有 58 种在 USD 中直接引用图片。玻璃与扩散板的 4 种材质使用专用着色参数。网页只列出 USD 直接引用的贴图。花箱、盆栽和灌木材质使用原模型的专用 UV 图集，球面上局部透明和不同图案的拼接反映这些图集的布局。三者不在默认桌面、墙面和地板候选池内。这些外观参数和贴图不会改变刚体接触。

## 仿真检查

平底物体落到桌面或平台时，窄倒角的凸包可能让接触点突然从一侧移到另一侧。木屋、遥控器、作业板、红色标记块等使用独立的平面碰撞体承重，周边保留倒角轮廓。[几何检查](../test/unit/test_objects.py)核对承重面与可见物体底面齐平，接缝处不留空隙。质量、质心和惯量按主体实体计算。

PhysX 生成凸包时可能合并窄倒角上的顶点，让夹持面略微倾斜。可移动的骨牌保留两片平行夹持面，黄铜砝码的足缘、缩颈和顶钮分别生成碰撞凸包。[建模接口](../code_assets_gen/objects/model.py)的 `convex_collider` 可用 `cook_scale` 等比放大送给 PhysX 的局部网格，再用 USD 网格上的逆缩放还原尺寸。刚体变换、质量属性和接触预测距离保持原值。读取这类网格时，先应用其局部变换，再比较它与外观模型的位置。

[建模接口](../code_assets_gen/objects/model.py)中的 `contact_offset_mm` 指求解器开始预测接触的距离。常用值为 0.04 mm。部分落物承重面取 0.16 mm，挂画下沿的毡垫取 0.5 mm。风扇电线松开后一节线在一个 4 ms 物理步内能下落约 2 mm，线节采用 2.5 mm。所有这些碰撞体的 `restOffset` 均为零。接触报告中要区分只进入预测范围、实际传递了冲量，以及松手后是否仍有支撑。

电源口簧片和 USB 卡扣采用柔顺接触。电线采用多段刚体与被动关节，纸张采用薄刚体。求解器报告的接触深度会受到碰撞形状、材料模型和物理步长影响。复查异常时需同时检查受力、持续时间、可见网格的距离和最终稳定性。

同一块骨牌动摩擦为 0.31，与白橡木、黑橡胶组合后分别为 0.335 和 0.515。[滑动夹具](../test/physics/check_domino_physics.py)让它从 0.3 m/s 自由滑停，按 `v² / (2 μ g)` 预期走过 13.69 mm 和 8.91 mm。在 4 ms 步长下，默认矩形木桌上测得 13.66 mm，使用独立碰撞体的圆形橡胶桌上测得 8.88 mm。

[起滑与回弹夹具](../test/physics/check_surface_physics.py)固定同一矩形桌，比较五种随机桌面与四种对照表面。向静止骨牌施加水平力，在 120 ms 内逐渐增加到自重的 55%，再保持 136 ms，测量累计位移。另将直径 18 mm 的聚甲醛滚珠从离桌面 125 mm 处自由落下，比较首次碰撞前后的法向速度大小。滚珠自身的恢复系数为 0.25。

| 桌面 | 骨牌水平位移 | 回弹速度比 | 按材料组合预期 |
| --- | ---: | ---: | ---: |
| 白橡木 | 26.49 mm | 0.185 | 0.185 |
| 胡桃木 | 27.87 mm | 0.180 | 0.180 |
| 白蜡木 | 27.50 mm | 0.185 | 0.185 |
| 浅亚麻纹层压板 | 29.40 mm | 0.170 | 0.170 |
| 深玄武岩纹层压板 | 29.40 mm | 0.170 | 0.170 |
| 桃花心木 | 29.84 mm | 0.175 | 0.175 |
| 黑橡胶 | < 0.01 mm | 0.205 | 0.205 |
| 透明玻璃 | 34.98 mm | 0.235 | 0.235 |
| 软木 | 17.61 mm | 0.185 | 0.185 |

表中是一次实测结果。同机复测更换外观前后的九种桌面，夹具输出的位移与回弹速度比均一致。不同仿真环境的接触求解可能有数值差异。静摩擦组合值只宜用于估计起滑范围。以默认白橡木桌上的骨牌为例，组合值为 `(0.43 + 0.50) / 2 = 0.465`。上述试验检查仿真绑定与响应，实物摩擦、反弹、滚动损耗及柔顺接触仍需单独标定。

## 修改和检查

在仓库根目录运行。第一条更新共享材质中的物理属性，保留着色网络。第二条重建全部任务物体。若只更改一种资产，可以按[建模流程](task_workflow.md)单独重建对应物体。先关闭正在使用待改资产的场景。

```bash
bash scripts/usd_python.sh -m code_assets_gen.scene_materials
bash scripts/usd_python.sh -m code_assets_gen.objects.build
bash scripts/usd_python.sh -m unittest test.unit.test_scene_materials test.unit.test_objects
GPU=6 bash test/headless.sh -m test.physics.check_domino_physics
GPU=6 bash test/headless.sh -m test.physics.check_surface_physics
```

[场景组合](../env/scene/composition.py)在切换表面时同步可见材质与物理绑定。测试在临时配置中开放全部桌型并切换到黑橡胶桌面，不改动[默认场景](../env_cfg/scene/default.yaml)。桌面与房间重建方法见[场景与光照](scenes.md)。比较模型成绩时应固定同一版资产，尤其要留意水平推拉、插接和释放后的滑动。
