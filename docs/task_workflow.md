# 给 Active Bench 新增任务

目标是交付一项可以直接交给外部 VLA 的任务。先用[任务目录](task_ideas.md)查重，再用[选题依据](active_perception.md)检查信息是否影响决策。运行与策略接口见[评测说明](evaluation.md)。

## 1. 选出一个有实际意义的信息缺口

先用一句话写清人为什么会做这件事、日常怎样完成、怎样才算做完。例如，找到满电的相机电池后，还要按极性标记把它装进旅行盒。若需要编造罕见故障、反常的产品结构或特意遮挡，换一个题目。

**从需要获取的信息出发。** 描述换视角、试探或使用工具如何改变下一步的判断。优先选日常操作中自然需要的证据，例如检验灯纹的弯折、拨动后线缆的响应，或浸水后连续冒出的气泡。交互要产生可观察的区别，最后还要完成有用的操作。

再描述两种会让机器人作出不同选择的布局，保持指令和无关的外部特征一致。

| 问题 | 背板插 U 盘 | 抓娃娃 | 标出内胎漏点 |
| --- | --- | --- | --- |
| 信息缺在哪里 | 看不到背板插口 | 正面看不清爪子前后的距离 | 干燥的橡胶表面找不到针孔 |
| 什么动作有帮助 | 绕看背板 | 转向机台侧窗，比较进深 | 逐段浸水，侧看气泡源 |
| 哪个决策会改变 | 插入位置 | 摇杆方向和松手时机 | 落笔位置 |
| 最后如何确认完成 | 真实插深、支撑、松手 | 取物仓里是指定玩偶 | 橡胶上只有一处靠近漏点的记号 |

先想想人会怎样操作。娃娃机里的目标要能用几个词唯一描述，单次落爪机会来自机台规则。查漏时水盆应放在手边，观察气泡的具体顺序由操作者决定。

如果正面已经看得清，换个角度还需要解决什么问题？例如透过正面玻璃能认出围巾，但前后两排在画面里可能重合。从侧窗比较爪尖与熊的相对距离，才能判断摇杆往哪边推。精细操作时尽量让手和参照物同时留在画面里。

比较最接近的已有任务。只替换物体外观、颜色或文字，通常不会产生新的观察决策。优先考虑不同的取证方式、操作约束、读数精度和反馈时机。若不论布局如何变化，一套相同的动作和终态总能成功，应调整题目。

给新任务选一对只改变关键答案的布局。用初始头部与两只腕部相机检查是否有捷径，再用专家的实际镜头确认手伸进来后线索是否仍可辨。把同一段动作原样换到另一布局，检查错误选项、错误方向和暂时成功后掉落是否都被判失败。与现有读表题高度相似时，优先作为专项保留。[核心集](../tasks/registry.py)单独列出有代表性的任务，新增定义仍由 `all` 自动发现。

设计反光题时先判断高光掩盖信息还是提供信息。固定物体、光源和曝光，比较初始图、相机平移后的图和近看图。拼搭板的图样应能在避开高光后读清，检查擦痕则要让倒影经过样片。用实际灯具和材料产生反射，图文固定在物体表面。灯具限制写入 `cue.lamps`，同一任务的所有答案都用同一组候选灯具。详见[场景与光照](scenes.md)。

结合物体尺度、相机安装和手臂工作范围，判断人能否解释一个可信的观察与操作过程。检查明显的遮挡死角、手指间隙、进入方向、关节行程与退出空间。可以查看场景原始画面辅助判断。允许腕相机观察、转动物体、触碰修正和跨帧记忆，不指定必须到达的观察位。

**选题阶段由制作者判断主动观察的必要性和可行性。** 无需编写识别器、规划专家轨迹、逐像素验证遮挡或提交主动与固定相机臂的脚本胜率。机构测试负责排查物理错误。模型能力留给正式 VLA 实验。

## 2. 分开设计指令、布局和判据

- 指令只描述用户目标和必要的操作约束。模型从相机和机器人关节状态获取证据。把目标变体、物体位姿和接触力留给判分器，不把答案、读图位置、内部坐标或随机种子写进指令或观测。
- 用独立名称为每个随机因素取样。[插入 U 盘](../tasks/definitions/insert_usb.py)用 `sample_choice(seed, "requested_port", (1, 2, 3))` 决定目标编号，用 `rear_wiring` 决定背板上三个编号的排列。
- 在小型离散任务中尽量覆盖完整组合。固定可见因素，核对同一可见摆位下是否覆盖不同答案。换标签时不要让位置、颜色、握柄接缝、无关质量差异或可见零件顺序同步透露答案。
- [按图卡搭木屋](../tasks/definitions/build_card_house.py)的两层墙块顺序与烟囱方向组成八种图样。散件起始次序也有八种，共组成 64 个布局。每块另有小幅位置变化。参阅[设计分析](active_perception.md)。
- 用 `sample_xy` 和 `sample_uniform` 在可达范围内给各物体单独取样。保持固连件的相对变换，留出手腕和关节的行程。桌沿、立柱、机壳和其他物体也要参加碰撞检查。
- 每项任务根据布局种子装配初态。`scripts.evaluate plan` 用一个实验种子确定 50 轮。核对不同指令和种子对应的实际初态，等基准定稿后再生成[正式评测布局](evaluation.md)。
- 当机构只有有限档位时，参照[双屏对齐](../tasks/definitions/align_dual_monitors.py)声明 `layout_count`，让 `layout_key(seed)` 返回由真实档位构成的 [LayoutKey](../tasks/core/base_task.py)。摆放空间狭窄时，可像[天平](../tasks/definitions/balance_scale.py)一样分别提供游码起点、膏罐余量和底座偏移量。多个独立移动的零件分别给出毫米偏移量，参照[挂画](../tasks/definitions/hang_picture.py)。`layout_key` 与 `setup` 要调用相同的取样函数。
- 将成功翻译成可观测的物理事实。明确首次按错、碰球或移走非目标件是否应立即失败，哪些状态允许修正。设定误差时对照尺寸与净空，给接触稳定留出时间。
- 每回合步数按 25 Hz 的环境步计。对需要抓取、观察再投放的长任务预留操作时间。对滚动等动态过程，考虑仿真时间和模型每次返回的动作数。

## 3. 建模并保留可重建源

检查 `assets/object/` 中可复用的模型。自行建模或从可用资产库复制时，保留设计源、来源、授权和修改说明。遵循[资产规范](../assets/AGENTS.md)。当前任务使用参数化几何，不依赖外部资产库的绝对路径。

单一型号可以直接使用 `assets/object/<asset_id>/`。同类物体的不同实例放在 `assets/object/<family>/<instance>/`，如 `calibration_weight/5g`、`calibration_weight/20g` 和 `desktop_monitor/ivory`。每款完整物体有自己的入口。多个刚体组成的装置由上层 `object.usda` 装配，子件有独立的几何与物理记录。

```text
assets/object/<asset_id>/
├── object.usda
├── geometry.usdc
├── properties.yaml
├── description.json
└── material/
    ├── material.usda
    ├── basecolor_<Material>.png
    ├── normal.png
    └── roughness.png
```

在[物体描述目录](../code_assets_gen/objects/descriptions.yaml)为每个物体和机构子件填写简短描述，键使用相对于 `assets/object/` 的目录名。生成器把描述写入 `properties.yaml` 和 USD 根节点。物体的几何、质量和接触参数要通过生成器修改。设计假设和参考资料保留在 USD 文件头。字段用途、颜色空间及接触材料设置见[材质说明](materials.md)。

完整物体的外观词汇写入[实例说明](../env_cfg/object/captions.yaml)。每款写两组确实匹配的名称和颜色，第一项材料用能跟在英文 `with` 后面的可见特征，如 `a brushed aluminium stand`。生成器为每款导出 `description.json`，其中的 `caption` 列出名称、颜色、材质、尺寸、形状和用途，`description` 包含两条可直接放入指令的名词短语。子件使用上面的单句说明。正确端口、短脚位置和图卡上的搭法都应由策略观察确认，不能通过物件描述提前透露。

固定实例直接写 `asset: house_wall/jade`。需要在同一任务中抽取型号时，按[显示器配置](../tasks/config/connect_monitor_power.yaml)写 `asset: desktop_monitor` 和 `instances: [graphite, ivory, teal]`。[装配器](../tasks/core/base_task.py)按物体名与布局种子选定型号。若模板需要指代该实例，可在 `instruction_for` 中用同名、同种子的 `resolve` 取得型号，再调用 [describe](../env/object_language.py)。型号、措辞、位置和隐藏答案分别采样。开发样例时还要检查交叉覆盖，避免外观或文字成为答案的捷径。

1. 把参数化源放到 [code_assets_gen/objects](../code_assets_gen/objects)。[Model](../code_assets_gen/objects/model.py) 用毫米建模，以米、千克、Z 向上导出。`material` 定义材质与密度，`finish` 规定微表面纹理尺寸，`part` 添加闭合实体，`frame` 建立装配基准。使用 `collider` 或 `convex_collider` 单独定义接触面。关键通孔、狭缝、挡板与承重面必须保留。
2. 对照设计尺寸检查壁厚、圆角、功能细节与默认灯光下的外观。质量、质心和惯量由实体体积、密度和实际装配变换计算。改变装配位置的变体应重算惯量。等密度换色印刷可参考 [print_variants](../code_assets_gen/objects/craft.py)。多色覆膜可参考[拼搭图卡](../code_assets_gen/objects/card_house.py)，在同一层内分割色块并统一表面光泽，避免图案浮雕或接缝透露答案。检查实体重叠、悬空、预期接触和是否重复计重。
3. 带滑轨、铰链、按钮的机构可参考 [Assembly](../code_assets_gen/objects/instrument_parts.py)。定义轴线、参考位、上下限和阻尼，检查极限位置。记录静摩擦、动摩擦、回弹与柔顺性，区分标称值和工程估算。无物理依据时不要用吸附、自动对准或隐藏驱动代替操作。
4. 生成器提供 `build()` 和模块入口。把新生成器加入[整套重建入口](../code_assets_gen/objects/build.py)，或加入它已有的生成器组。重建前关闭正在使用同一资产的场景。既有房间、机器人、相机和材质环境仍来自本机资产目录。

```bash
bash scripts/usd_python.sh -m code_assets_gen.objects.card_house
bash scripts/usd_python.sh -m code_assets_gen.objects.build
```

第一条只生成拼搭底板、四块墙和屋顶，第二条重建整套任务物体。Git 保留可复用的专家、录制工具与取景配置。换机器时需要同步本地测试与基础场景资产，任务物体可从建模源重建。不要改默认灯光、曝光或全局物理参数来掩盖局部建模问题。

## 4. 编写同名配置和任务代码

[任务加载器](../tasks/registry.py)按文件名自动发现配对文件，无需额外的 `__init__.py`。从仓库根目录运行，使用 `from tasks.registry import list_tasks, load_task`。建议用小写英文和下划线命名，保留 `all` 和 `core` 作为任务集名称。新任务会自动加入 `all`。评估它能否补充核心集缺少的观察方式后，再决定是否更新 `CORE_TASKS`。

```text
tasks/
├── config/<task_id>.yaml
├── deprecated/<retired_task_id>/
└── definitions/<task_id>.py
```

按 [TaskConfig](../tasks/core/base_task.py) 填写配置。任务特有规则放到自己的配置子类，声明字段类型与物理范围。

| 字段 | 内容 |
| --- | --- |
| `instruction` | 给策略的自然语言指令。目标数值或编号可由任务的 `instruction_for(seed)` 填入 |
| `max_steps` | 本回合允许的环境步数 |
| `table` | 普通任务默认使用矩形桌。落地设备前的机械臂使用 `robot_island`。需要沿半环分布物件时可以选择 `annular_table`，尺寸见[工作台说明](scenes.md)，可用组合见[场景配置测试](../test/unit/test_environment_config.py)。 |
| `objects` | 物体名到初始配置的映射。`asset` 指向资产目录，`position` 为世界坐标，单位米，`yaw` 为绕 Z 轴的角度，单位度 |
| `cue.kind` | `hidden` 表示关键信息被遮挡。`viewpoint` 表示分辨、读数或几何对准依赖视角。`glare` 表示反射改变可见性。`probe` 表示通过试探动作或工具制造可观察的反馈，例如浸水冒泡或掠射光下的长影。 |
| `cue.lamps` | 可选。证据依赖灯型时列出可用灯具。例如备用电池用 `[bench_key, inspection_bars]`，车门和样片用 `[rear_fill]`。 |
| `cue.description` | 供设计者查重和分析的信息缺口，不发送给策略 |
| `success` 等自定义字段 | 接触力、误差、动作限值和稳定时间等，字段名注明单位 |

大多数任务只需以上两个 `cue` 字段。仅当网格覆盖率具有明确诊断意义时才成对添加 `cue.paths` 与 `cue.min_pixels`。多个独立网格需分别达标时可设 `cue.require_all: true`。这几项只在显式启用诊断时使用。

### 选择最接近的任务实现

- 一般场景继承 [BaseTask](../tasks/core/base_task.py)。独立物体和多阶段操作可参考[抓娃娃](../tasks/definitions/play_claw_machine.py)和[查漏](../tasks/definitions/mark_tube_leak.py)。
- 多件堆叠需逐层检查支撑。参考[按图卡搭木屋](../tasks/definitions/build_card_house.py)处理两个支点同时承重。
- 搬运、选件与放置可继承 [TransferTask](../tasks/core/transfer_task.py)，实现相对于目标的 `placement`，参考[圈出车门凹坑](../tasks/definitions/mark_door_dent.py)。
- 带活动部件的仪器可继承 [InstrumentTask](../tasks/core/instrument_task.py)，实现 `readout`，参考[配平天平](../tasks/definitions/balance_scale.py)。

任务类名由文件名按下划线分词、各词首字母大写后拼接而成。例如 [balance_scale.py](../tasks/definitions/balance_scale.py) 定义 `BalanceScale`，[insert_usb.py](../tasks/definitions/insert_usb.py) 定义 `InsertUsb`。在类上指定 `Config`，并在同一个类中编写专家动作与判分逻辑。

`setup(stage, *, seed)` 在启动物理前放置物体、选择变体、读取功能基准并为需要受力证据的刚体启用 `report_contacts`。基类 `reset(simulation)` 在 0.4 s 落稳后清空判分结果，调用 `_reset(simulation)` 绑定刚体并重置历史。任务用 `_evaluate()` 返回 `Outcome(success, metrics, failure=None)`。基类 `evaluate()` 每个控制步保存一次结果。`check_success()` 可重复读取最近判定，无需触发物理步。默认每个决策帧有 10 次控制步，环境采用帧末结果。到达成功状态不会通知模型，提交或用完预算时才确认当时是否成功。应保存瞬时事件和不可恢复的失败，诊断只使用可写入 JSON 的值。

需要临时调整仿真设置时，任务可在 `simulation_options(stage)` 中提供上下文管理器。环境在创建物理场景后、初始化前进入，在停止仿真后退出。例如，[抓娃娃](../tasks/definitions/play_claw_machine.py)在本次运行中提高光线反弹次数上限，便于透过玻璃观察机柜内部，退出时恢复原设置。场景的变体、隐藏答案和物体质量等始终留在任务内部。

判分函数不能推进时间、改变物体动力学状态或根据得分给出视觉提示。真实操作留下的可见结果应由实际接触产生。例如[查内胎漏点](../tasks/definitions/mark_tube_leak.py)在笔尖处按压力转移蜡痕，偏离漏点时照样留下记号。

在活动目标的当前局部坐标中判定几何关系。[Contacts](../tasks/core/contact_sensors.py) 区分手指触碰、同一夹爪两指同时接触和机器人连杆释放。检查支撑的方向和承重面。物体休眠后可能停止报告接触力，只有先前测到支撑且仍处于正确放置关系时才能沿用证据。更换邻接物体、拿起或离座时清除旧状态。可用 [StableRelease](../tasks/core/base_task.py) 计连续静止时间。

拼搭任务要验证支撑关系。每块墙先由夹爪夹起，落下后各自受底板支撑。同一物理步内，两墙都要对屋顶施加向上的支撑力。不同时间的单侧接触不能相加。若重新碰到积木、积木离座或屋顶恢复为单侧承重，应重新确认相关支撑。三件都松手并稳定后再计成功。见[双侧承重和错误摆放测试](../test/unit/test_card_house.py)。

### 选择开发样例

把用于覆盖分支和反例的布局种子按任务名加入 [test/layouts/seeds.yaml](../test/layouts/seeds.yaml)，任务配置无需增加测试字段。开发阶段每项只保留少量样例。先挑出要求采取不同动作的分支，再加上最容易误判的反例。多因素任务分别覆盖各因素的取值，暂缓生成完整的组合。只有测试工具读取这份表。已有演示所用的种子也应在表内，变动时同步核对镜头与指令。详见[开发检查](../test/guide.md)。

### 编写专家动作

在任务类中实现 `play_once(self, p)`。[演示程序](../test/demos/runner.py) 在环境重置后传入 [Pilot](../test/demos/driver.py) 实例 `p`。任务通过 `p` 观察和操作，无需导入测试模块。正式评测不调用 `play_once`。

在 [paths.json](../test/demos/paths.json) 和 [catalog.yaml](../test/demos/catalog.yaml) 中分别配置观察动作和演示布局。相机与夹爪的动作按实际操作先后编排。视线不受阻时保留当前视角，有跟踪需求时用 `track` 让相机与手同步。用真实接触完成操作。详见[专家与判分](demonstrations.md#专家与判分)。

## 5. 交付前检查

以下命令以 `build_card_house` 为例。将它替换为新任务名。各类测试的用途和运行方式见[开发检查指南](../test/guide.md)。

```bash
.venv/bin/python -m scripts.evaluate list
.venv/bin/python -m scripts.evaluate describe build_card_house
bash scripts/usd_python.sh -m unittest discover -s test -v
bash scripts/usd_python.sh -m test.checks.check_scene_catalog
bash scripts/usd_python.sh -m test.checks.check_scene_catalog --experiment-seeds 0 1 2
GPU=6 bash test/headless.sh -m test.physics.check_collision_hulls all
.venv/bin/python -m test.checks.check_initial build_card_house --rounds 2
```

离线测试覆盖布局均衡、模型引用、正确结果和关键反例。重点检查错件、悬空、反向、未释放、操作被中断和休眠。`check_scene_catalog` 在固定场景和参考随机场景中检查布局、灯具限制及任务配置的一致性。`test.checks.check_initial` 启动仿真，按布局检查重置、相机和一步控制。

[凸包检查](../test/physics/check_collision_hulls.py)逐项装配开发样例，从 PhysX 取回处理过的碰撞凸包。同一任务内重复出现的相同网格只测一次。检查两组凸包各面的法线方向，用处理前的投影厚度归一化外缘位移。如果位移达到厚度的一半，或体积变化达到原体积的一半，检查会报告任务、布局和出错零件。这里的阈值用来发现几何严重失真。插口、卡扣等精密配合仍要在实际插拔时检查可见间隙和接触力。命令中的 GPU 编号可按实际分配更换。

体积变化很小时，受力边缘也可能缺角。新增类似物件时，用实际夹持面或承力面的尺寸设定容差，再看夹持和放手时的可见网格与载荷。[局部缩放与接触预测](materials.md#仿真检查)会影响这些量的读法。

复查专家动作时，逐段看原始相机画面。小幅偏头足以移开反光时，保持正常工作距离。看清目标后停止巡视，精细对准时持续观察参照物。避免无目的的贴近、来回升降和中途收手归位。检查不同分支的腕部、连杆、相机和立柱有无碰撞，松手后再看成品。

复核夹持时要同时看物件和指腹。夹爪靠近掌部的外形和碰撞体可能有细小偏差。对照每个受力步始末的可见表面，区分首次接触前的间隙、抬起后的持续悬空和受力时的穿入。调过腕姿后，复查最偏的摆法、反向推拉和松手后的稳定性。

需要考查承载、穿孔或阻挡时，可在 `test/` 中用机械夹具或关节动作核对实际受力与运动。若示范脚本借用了种子、目标或位姿，应标明这些先验，只用它检查操作可行性。正式策略仅接收[公开观测](evaluation.md)。最后更新任务目录的任务数、布局数和近似条件，说明实际检查的范围。
