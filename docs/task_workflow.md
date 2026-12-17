# 给 Active Bench 新增任务

目标是交付一项可以直接交给外部 VLA 的任务。先用[任务目录](task_ideas.md)查重，再用[选题依据](active_perception.md)检查信息是否影响决策。运行与策略接口见[评测说明](evaluation.md)。

## 1. 选出一个有实际意义的信息缺口

先考虑具体使用场景，例如设备检修、备餐、包装和补货。用一句话写清机器人要做什么。再描述两种会让机器人作出不同选择的布局，保持指令和无关的外部特征一致。

| 问题 | 背板插 U 盘 | 取指定茶罐 | 调平工作台 |
| --- | --- | --- | --- |
| 信息缺在哪里 | 看不到背板插口 | 标签在合上的抽屉里面 | 从上面难以判断水平时的净空 |
| 什么动作有帮助 | 绕看背板 | 拉开抽屉，再观察标签 | 从侧面比对座高与垫块厚度 |
| 哪个决策会改变 | 插入位置 | 要抓的罐子 | 选哪一块垫块 |
| 最后如何确认完成 | 真实插深、支撑、松手 | 目标罐落在碟中，其他罐归位，合上抽屉 | 垫块上下都承重，台面保持水平 |

比较最接近的已有任务。只替换物体外观、颜色或文字，通常不会产生新的观察决策。优先考虑不同的取证方式、操作约束、读数精度和反馈时机。若不论布局如何变化，一套相同的动作和终态总能成功，应调整题目。

设计反光题时先判断高光掩盖信息还是提供信息。固定物体、光源和曝光，比较初始图、相机平移后的图和近看图。拼搭板的图样应能在避开高光后读清，检查擦痕则要让倒影经过样片。用实际灯具和材料产生反射，图文固定在物体表面。灯具限制写入 `cue.lamps`，同一任务的所有答案都用同一组候选灯具。详见[场景与光照](scenes.md)。

结合物体尺度、相机安装和手臂工作范围，判断人能否解释一个可信的观察与操作过程。检查明显的遮挡死角、手指间隙、进入方向、关节行程与退出空间。可以查看场景原始画面辅助判断。允许腕相机观察、转动物体、触碰修正和跨帧记忆，不指定必须到达的观察位。

**选题阶段由制作者判断主动观察的必要性和可行性。** 无需编写识别器、规划专家轨迹、逐像素验证遮挡或提交主动与固定相机臂的脚本胜率。机构测试负责排查物理错误。模型能力留给正式 VLA 实验。

## 2. 分开设计指令、布局和判据

- 指令只描述用户目标和必要的操作约束。模型从相机和机器人关节状态获取证据。把目标变体、物体位姿和接触力留给判分器，不把答案、读图位置、内部坐标或随机种子写进指令或观测。
- 用 `from env.seed import sample_choice` 为每个随机因素取独立名称。比如 `sample_choice(seed, "filter.flow", ("positive", "negative"))` 与 `sample_choice(seed, "filter.tab", (0, 180))` 分开决定机身风向和新滤芯初向。
- 在小型离散任务中尽量覆盖完整组合。固定可见因素，核对同一可见摆位下是否覆盖不同答案。换标签时不要让位置、颜色、握柄接缝、无关质量差异或可见零件顺序同步透露答案。
- 例如[按图卡搭木屋](../tasks/tasks/build_card_house.py)分别抽取图中左墙颜色、烟囱方向、起始时左边的墙块颜色和屋顶起点。四个二选一因素组合成 16 个布局。对照[散件摆位相同的四种图样](active_perception.md)，核对墙块顺序和屋顶方向能否独立改变。
- 将成功翻译成可观测的物理事实。明确首次按错、碰球或移走非目标件是否应立即失败，哪些状态允许修正。设定误差时对照尺寸与净空，给接触稳定留出时间。
- 每回合步数按 25 Hz 的环境步计。对需要抓取、观察再投放的长任务预留操作时间。对滚动等动态过程，考虑仿真时间和模型每次返回的动作数。

## 3. 建模并保留可重建源

检查 `assets/object/` 中可复用的模型。自行建模或从可用资产库复制时，保留设计源、来源、授权和修改说明。遵循[资产规范](../assets/AGENTS.md)。当前任务使用参数化几何，不依赖外部资产库的绝对路径。

单个刚体使用下列目录。多个刚体组成的装置由上层 `object.usda` 装配，子件各自使用同样的刚体结构。材质按需带法线、粗糙度和颜色贴图。

```text
assets/object/<asset_id>/
├── object.usda
├── geometry.usdc
├── properties.yaml
└── material/
    ├── material.usda
    ├── basecolor_<Material>.png
    ├── normal.png
    └── roughness.png
```

在[物体描述目录](../scripts/objects/descriptions.yaml)为每个物体和机构子件填写简短描述，键使用相对于 `assets/object/` 的目录名。生成器把描述写入 `properties.yaml` 和 USD 根节点。物体的几何、质量和接触参数要通过生成器修改。设计假设和参考资料保留在 USD 文件头。字段用途、颜色空间及接触材料设置见[材质说明](materials.md)。

1. 把参数化源放到 [scripts/objects](../scripts/objects)。[Model](../scripts/objects/model.py) 用毫米建模，以米、千克、Z 向上导出。`material` 定义材质与密度，`finish` 规定微表面纹理尺寸，`part` 添加闭合实体，`frame` 建立装配基准。使用 `collider` 或 `convex_collider` 单独定义接触面。关键通孔、狭缝、挡板与承重面必须保留。
2. 对照设计尺寸检查壁厚、圆角、功能细节与默认灯光下的外观。质量、质心和惯量由实体体积、密度和实际装配变换计算。改变装配位置的变体应重算惯量。等密度换色印刷可参考 [print_variants](../scripts/objects/craft.py)。多色覆膜可参考[拼搭图卡](../scripts/objects/card_house.py)，在同一层内分割色块并统一表面光泽，避免图案浮雕或接缝透露答案。检查实体重叠、悬空、预期接触和是否重复计重。
3. 带滑轨、铰链、按钮的机构可参考 [Assembly](../scripts/objects/instrument_parts.py)。定义轴线、参考位、上下限和阻尼，检查极限位置。记录静摩擦、动摩擦、回弹与柔顺性，区分标称值和工程估算。无物理依据时不要用吸附、自动对准或隐藏驱动代替操作。
4. 生成器提供 `build()` 和模块入口。把新生成器加入[整套重建入口](../scripts/objects/build.py)，或加入它已有的生成器组。重建前关闭正在使用同一资产的场景。既有房间、机器人、相机和材质环境仍来自本机资产目录。

```bash
bash scripts/usd_python.sh -m scripts.objects.card_house
bash scripts/usd_python.sh -m scripts.objects.build
```

第一条只生成拼搭底板、两块墙和屋顶，第二条重建整套任务物体。项目的 Git 规则忽略本地资产和 `test/`。换机器时要同步测试与基础场景资产，任务物体可从建模源重建。不要改默认灯光、曝光或全局物理参数来掩盖局部建模问题。

## 4. 编写同名配置和任务代码

[任务加载器](../tasks/task_register.py)按文件名自动发现配对文件，无需注册列表或额外的 `__init__.py`。从仓库根目录运行，使用 `from tasks.task_register import list_tasks, load_task`。建议用小写英文和下划线命名，`all` 用于整套命令。

```text
tasks/
├── config/<task_id>.yaml
└── tasks/<task_id>.py
```

按 [TaskConfig](../tasks/base.py) 填写配置。任务特有规则放到自己的配置子类，声明字段类型与物理范围。

| 字段 | 内容 |
| --- | --- |
| `instruction` | 给策略的自然语言指令，同组布局措辞一致 |
| `max_steps` | 本回合允许的环境步数 |
| `evaluation_seeds` | 互不重复的非负整数，覆盖选定组合 |
| `objects` | 物体名到初始配置的映射。`asset` 指向资产目录，`position` 为世界坐标，单位米，`yaw` 为绕 Z 轴的角度，单位度 |
| `cue.kind` | `hidden` 表示关键信息隐藏或须交互才能取得。`viewpoint` 表示分辨、读数或几何对准依赖视角。`glare` 表示与反射方向相关的遮蔽或显现 |
| `cue.lamps` | 可选。光学机制依赖灯型时列出可用灯具。例如调音台用 `[bench_key, inspection_bars]`，拼搭板用 `[card_spot]` |
| `cue.description` | 供设计者查重和分析的信息缺口，不发送给策略 |
| `success` 等自定义字段 | 接触力、误差、动作限值和稳定时间等，字段名注明单位 |

大多数任务只需以上两个 `cue` 字段。仅当网格覆盖率具有明确诊断意义时才成对添加 `cue.paths` 与 `cue.min_pixels`。多个独立网格需分别达标时可设 `cue.require_all: true`。这几项只在显式启用诊断时使用。

### 选择最接近的任务实现

- 一般场景继承 [BaseTask](../tasks/base.py)。独立物体和多阶段操作可参考[取茶](../tasks/tasks/serve_tea_tin.py)、[补套筒](../tasks/tasks/replenish_socket_case.py)。
- 多件堆叠需逐层检查支撑。参考[补杯垫](../tasks/tasks/restock_coasters.py)处理原有层序固定、备用件可互换的情形，参考[按图卡搭木屋](../tasks/tasks/build_card_house.py)处理两个支点同时承重。
- 搬运、选件与放置可继承 [TransferTask](../tasks/handling.py)，实现相对于目标的 `placement`，参考[包裹分拣](../tasks/tasks/route_parcel.py)。
- 带活动部件的仪器可继承 [InstrumentTask](../tasks/instruments.py)，实现 `readout`，参考[计时器](../tasks/tasks/set_timer_dial.py)或[定长挡块](../tasks/tasks/set_length_stop.py)。

每个模块导出 `Task`，在类上指定 `Config`。`setup(stage, *, seed)` 在启动物理前放置物体、选择变体、读取功能基准并为需要受力证据的刚体启用 `report_contacts`。`reset(simulation)` 在 0.4 s 落稳后绑定刚体，记录起点，清空历史与计时器。`evaluate()` 在每个控制步返回 `Outcome(success, metrics, failure=None)`。默认每个决策帧有 10 次控制步，环境采用帧末结果。到达成功状态不会通知模型，提交或用完预算时才确认当时是否成功。应保存瞬时事件和不可恢复的失败，诊断只使用可写入 JSON 的值。

判分函数不能推进时间、改变物体动力学状态或根据得分给出视觉提示。若真实操作会留下可见结果，如[方向章的纸面印迹](../tasks/tasks/stamp_carton.py)，应由实际接触位置和朝向决定，即使方向错误也会留下印迹。

在活动目标的当前局部坐标中判定几何关系。[Contacts](../tasks/contacts.py) 区分手指触碰、同一夹爪两指同时接触和机器人连杆释放。检查支撑的方向和承重面。物体休眠后可能停止报告接触力，只有先前测到支撑且仍处于正确放置关系时才能沿用证据。更换邻接物体、拿起或离座时清除旧状态。可用 [StableRelease](../tasks/base.py) 计连续静止时间。

拼搭任务要验证支撑关系。每块墙先由夹爪夹起，落下后各自受底板支撑。同一物理步内，两墙都要对屋顶施加向上的支撑力。不同时间的单侧接触不能相加。若重新碰到积木、积木离座或屋顶恢复为单侧承重，应重新确认相关支撑。三件都松手并稳定后再计成功。见[双侧承重和错误摆放测试](../test/test_card_house.py)。

## 5. 交付前检查

以下命令以 `build_card_house` 为例。将它替换为新任务名。

```bash
.venv/bin/python -m scripts.evaluate list
.venv/bin/python -m scripts.evaluate describe build_card_house
bash scripts/usd_python.sh -m unittest discover -s test -v
bash scripts/usd_python.sh -m test.check_scene_catalog
.venv/bin/python -m scripts.evaluate check build_card_house
```

离线测试覆盖布局均衡、模型引用、正确结果和关键反例。重点检查错件、悬空、反向、未释放、操作被中断和休眠。`check_scene_catalog` 在固定场景和参考随机场景中检查布局、灯具限制及任务配置的一致性。`scripts.evaluate check` 启动仿真，按布局检查重置、相机和一步控制。

需要考查承载、穿孔或阻挡时，可在 `test/` 中用机械夹具或关节动作核对实际受力与运动。若示范脚本借用了种子、目标或位姿，应标明这些先验，只用它检查操作可行性。正式策略仅接收[公开观测](evaluation.md)。最后更新任务目录的任务数、布局数和近似条件，说明实际检查的范围。
