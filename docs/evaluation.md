# Active Bench 评测接口

使用[任务目录](task_ideas.md)选择任务。[TaskEnv](../env/task_env.py) 按种子装配场景，外部策略读取指令、三路相机与关节状态。两台操作臂各带一台腕相机，头部相机可以安装在相机臂上或固定在立柱上。[命令行入口](../scripts/evaluate.py)支持单任务、整套运行、断点续跑和配对比较。设计依据和实验边界见[主动感知分析](active_perception.md)。

| 需要查看的环节 | 实现位置 |
| --- | --- |
| 发现任务、载入定义与配置 | [tasks/registry.py](../tasks/registry.py) |
| 根据任务、实验种子和轮号确定布局 | [tasks/rounds.py](../tasks/rounds.py) |
| 选择轮次、搭配场景、调整执行顺序 | [scripts/episode_plan.py](../scripts/episode_plan.py) |
| 加载策略、执行动作和提交结果 | [scripts/evaluate.py](../scripts/evaluate.py) |
| 保存进度与断点续跑 | [scripts/episode_log.py](../scripts/episode_log.py) |
| 汇总任务成绩、配对主动与固定相机结果 | [scripts/episode_report.py](../scripts/episode_report.py) |

## 先确认安装和布局

在仓库根目录使用 `requirements.lock` 对应的 Python 3.11 环境。仿真需要本地机器人、相机、房间、材质、任务物体、NVIDIA GPU 和已完成许可确认的 Isaac Sim 5.1。`list`、`describe` 和 `plan` 不启动 Kit。

```bash
.venv/bin/python -m scripts.evaluate list core
.venv/bin/python -m scripts.evaluate list
.venv/bin/python -m scripts.evaluate describe insert_usb
.venv/bin/python -m scripts.evaluate plan insert_usb --seed 0 --rounds 50
```

`core` 选取 13 种观察与操作方式有差异的任务，`all` 包含全部 29 项。省略选择时 `list` 列出全部任务。`plan` 和 `run` 接受任务名或任务集。分组依据见[任务目录](task_ideas.md)。

`list` 每行依次给出任务编号、线索类别、首轮指令示例和供评测者阅读的信息缺口。`describe` 校验配置和物体入口。若缺少任务物体，用 `bash scripts/usd_python.sh -m code_assets_gen.objects.build` 从源码重建。房间、基础材质、灯具与桌面的生成过程见[场景说明](scenes.md)。机器人、相机和 HDR 等原始文件仍需本地准备。

`list`、`describe`、`plan` 和 `compare` 无需启动仿真。运行策略时可用 `--renderer-gpu` 指定物理设备。

### 迁移到另一台机器

运行需要 [env/](../env/)、[env_cfg/](../env_cfg/)、[scripts/](../scripts/) 和 [tasks/](../tasks/) 中的现役代码与配置，以及配套的 `assets/` 资产库。物体源文件和生成器位于 [code_assets_gen/](../code_assets_gen/)。在目标机器上重建 Python 环境。开发工具和停用任务可整体省略。

本版使用 Isaac Lab `3c6e67bb5c7ada942a6d1884ab69338f57596f77` 和 cuRobo `42498cf4e7d0d6fbd4ef9fbcec1243c00c888a83`，路径见 [Git 子模块配置](../.gitmodules)。在有 Git 历史的仓库中可运行 `git submodule update --init --recursive`。若使用已附带两个子模块源码的本地快照，可直接使用其中的目录。无 Git 元数据的快照在安装时可以设置 `SETUPTOOLS_SCM_PRETEND_VERSION_FOR_NVIDIA_CUROBO=0.9.0`，以便构建工具识别 cuRobo 的版本。详见 [setuptools-scm 的版本覆盖说明](https://setuptools-scm.readthedocs.io/en/latest/overrides/)。依赖安装需要兼容的 Python 3.11、Linux、CUDA 驱动和 Isaac Sim 运行条件。可从本页开头的命令检查环境和任务配置。

## 选择机器人

| 运行参数 | 主相机 | 策略提交的动作 |
| --- | --- | --- |
| 默认，等价于 `--rig camera_arm --robot x5` | [PiPER 相机臂](../env_cfg/robot/dual_arm_with_camera_arm/x5.yaml)随策略移动 | 左、右臂各 7 维，相机臂 6 维 |
| `--rig camera_arm --fixed-camera` | 同一台相机臂，保持初始关节目标 | 仍需提交 20 维，忽略相机臂目标 |
| `--rig fixed_camera` | [双臂中间的固定主相机](../env_cfg/robot/dual_arm_with_fixed_camera/x5.yaml) | 仅左、右臂各 7 维，共 14 维 |

`--robot` 指定两台操作臂的型号。两种安装方式都默认用 X5，都可以换成 `--robot piper`。相机臂始终用 PiPER。两种装配共用任务、布局和判分。换臂后关节限制、夹爪和可达范围会变，策略需要匹配本体。[人形机器人目录](../env_cfg/robot/humanoid)仅作预留。

```bash
.venv/bin/python -m scripts.evaluate run stamp_carton --rig fixed_camera --seeds 0 --policy my_adapter:Policy
.venv/bin/python -m scripts.evaluate run stamp_carton --rig fixed_camera --robot piper --seeds 0 --policy my_adapter:Policy
```

在已启动的 Isaac 进程中可用以下方式创建同一配置。低层 `Environment` 也接受相同的 `robot_config` 路径。

```python
from env.robot.config import profile_path
from env.task_env import TaskEnv

with TaskEnv("stamp_carton", robot_config=profile_path("fixed_camera", "x5")) as env:
    obs, _ = env.reset(seed=0)
    assert set(obs["state"]) == {"left_arm", "right_arm"}
    assert set(obs["vision"]) == {"cam_head", "cam_left_wrist", "cam_right_wrist"}
```

固定主相机负责总览。比如左手提着印章时，右手可以移到纸箱侧面，从 `cam_right_wrist` 读取字样，左手保持夹持。动作始终同时发给两臂。安装尺寸和选择依据见[场景说明](scenes.md#固定主相机)，复现这个动作见[腕相机检查](../test/guide.md#固定主相机与双腕观察)。

## 接入 VLA

在可导入的外部模块中提供无参工厂或类。以下是适配器的接口示意。模型的图像预处理、归一化、推理和输出到绝对关节目标的转换由适配器负责。

```python
class Policy:
    def __init__(self):
        self.model = load_my_model()

    def reset(self):
        self.model.reset()

    def act(self, obs):
        return self.model.predict(obs["instruction"], obs["vision"], obs["state"])
```

每个运行进程只构造一次策略，每个新回合开始时调用 `reset()` 清空记忆。`act(obs)` 只接收这一帧的公开观测。可以返回一个动作字典、按执行顺序组成的非空列表或元组，或返回 `None` 提交当前结果。动作块中途终止时丢弃剩余动作。要根据每帧图像调整控制，逐次返回一个动作。

### 什么时候结束

**策略决定完成时，在一次 `act(obs)` 调用中返回 `None`。** 这会立即对已经观察到的最后一帧结算，不增加物理步。需要释放、回弹或稳定的任务，策略应在提交前让环境走完相应时间。动作块是连续的目标字典，不在块内插入 `None`。没有提交信号的适配器可以一直输出动作到时限，最后一帧决定成绩。

中途达到正确状态不会触发成功终止或泄露奖励。例如旋钮经过正确刻度但没有停下，提交时读数超差仍会失败。不可恢复的错误可以提前结束。这样避免用“是否提前停下”探测隐藏答案。以前依赖自动成功停机的适配器要改为自行提交，或在结束动作后保持最终状态。不同终止协议的成绩不宜合并。

### 模型能看到什么

| 字段 | 默认值的形式 |
| --- | --- |
| `instruction` | 当前回合自然语言指令，字符串 |
| `vision[name]["rgb"]` | `uint8[480,640,3]`，原始方向的 RGB |
| `vision[name]["intrinsics"]` | `float32[3,3]`，像素单位的相机内参 |
| `state["left_arm"]`、`state["right_arm"]` | 各 `float32[7]`，实测 joint1 至 joint6 的角度和归一化夹爪开度 |
| `state["camera_arm"]` | 仅 `camera_arm` 配置提供，`float32[6]`，相机臂实测 joint1 至 joint6 的角度 |

相机名为 `cam_head`、`cam_left_wrist` 和 `cam_right_wrist`。数组均为独立的 NumPy 数据。默认启用 RGB，在相机配置中显式启用深度才增加米制 `depth`。比较时要固定模态设置。仿真器读出的相机世界位姿只用于评测端的运动统计，不随图像发给模型。模型可以使用公开的机器人结构和固定标定参数。

重置时先等各路相机和可见性掩码在同一帧齐全，再继续渲染，让桌面和房间纹理加载完毕。若通道仍缺数据，评测端会标明名称，最多额外等待 30 秒。手机镜头也有独立的 30 秒启动时间。预热期间只渲染，不推进物理仿真，也不累计评测步数和可见性。超时或正式观测缺帧都会报错。

**策略接口不传递**种子、任务配置、隐藏变体、物体坐标、分割图、接触力、成功标记或判分指标。命令行入口在载入和执行适配器期间从 `sys.argv` 暂时移除评测参数，以免适配器误读同名参数。判分器可读取仿真状态检查真实结果。适配器与仿真共享进程，只加载可信代码。正式评测时应隔离模型进程，使其无法访问仿真舞台、答案、日志或跨回合状态。有独立依赖的模型可由适配器通过外部推理服务调用。

### 动作与步长

动作字典和 `state` 同名同形。关节命令是绝对目标角，单位弧度。两只夹爪最后一个分量为开度，0 闭合，1 全开。范围由 `env.action_space` 给出。所有组必须同时提交。固定立柱配置中多传 `camera_arm` 也会报错。控制器先验证整个动作，再限制各关节单帧行程并插值。缺键、形状错误、非有限数或越界目标会报错。接触和负载可能使实测关节角偏离目标。

每步 40 ms 仿真时间，包含 10 个 4 ms 物理步。任务在各控制步采样，环境在决策帧末返回最新结果。初始化时先让物体落稳 0.4 s。模型推理的墙钟耗时不计入任务预算。动作块内部照常推进物理和相机，下一次 `act` 只能看到块结束时的图像。建议记录实际输出的动作块长度，尤其是按下快门或放开游码后等待指针稳定时。

## 实验种子、轮次和场景

**一个实验种子对应每个任务 50 轮。** 同一个任务、实验种子和轮号总是指向同一个布局。主动相机和固定相机共用轮次计划。单独运行某项、切换任务集、缩短运行或续跑都保留相同的轮号与布局对应关系。

| 参数 | 含义 |
| --- | --- |
| `--seed 0` | 选择一组实验，默认 0。轮号从 0 到 49 |
| `--rounds 5` | 只执行该组的前五轮，可填 1 到 50 |
| `--seeds 137 205` | 按顺序直接回放两个布局编号。只接受互不重复的非负整数，与 `--seed`、`--rounds`、`--order-seed` 互斥 |
| `--order-seed 7` | 仅打乱执行顺序，报告仍保留原有轮号 |

```bash
.venv/bin/python -m scripts.evaluate plan all --seed 0
.venv/bin/python -m scripts.evaluate plan insert_usb --seed 0 --rounds 5
.venv/bin/python -m scripts.evaluate plan balance_scale --seeds 137 205
```

当前版本通过[轮次计划](../tasks/rounds.py)确定布局种子，再由各任务在重置时装配场景。物体位置、姿态、目标与操作条件使用[独立的采样流](../env/seed.py)。显示器插电分别抽取机身、指代表达、电源口位置和线头起点，同一指令允许对应不同的插口位置。策略看不到种子、轮号和隐藏变体。

双屏对齐的五个机械档位共有 256 种组合，按组合去重。天平、定时器、调音台、定量器和挂画在每组内排除相近摆位。起始档位相同时，至少一个独立部件的位置要相差 1 mm。若物体变体和目标也相同，该间距提高到 3 mm。直接传入 `--seeds` 可逐个复现指定布局，不受摆位间距限制。

### 场景模式

默认 `clean` 固定房间与表面，每轮改变任务布局。`random` 默认按该轮的布局种子独立抽取背景。显式传入 `--scene-seeds` 时才将每个布局与指定的所有背景交叉组合。每种模式都保留任务所需的桌型和照明。参考房间见[场景说明](scenes.md)。

| 单个实验种子的运行方式 | 每项回合数 | 全部 29 项 | 核心 13 项 |
| --- | ---: | ---: | ---: |
| `clean` 或 `random` | 50 | 1,450 | 650 |
| `--scene-mode random --scene-seeds 7 22` | 100 | 2,900 | 1,300 |

手动重现指定背景可用 `TaskEnv("insert_usb", scene_mode="random")` 和 `env.reset(seed=0, options={"scene_seed": 24})`。`clean` 不接受场景种子。

### 定稿后的 X5 评测布局

当前由运行时代码确定初态，跨版本复现还需固定代码、资产和依赖。任务、资产和判据定稿后，再统一生成和核验 X5 的固定布局。计划按 `assets/eval_layout/x5/<实验种子>/<任务名>_<轮号>.json` 保存。每项任务为实验 0、1、2 各准备 50 轮，核对组内和跨组的真实初态、可达性及接触行为。所有参评者和相机模式按相同索引读取同一份文件。当前评测命令不读写这批文件。

## 运行和续跑

将 `/path/to/adapter` 替换成适配器所在目录。下面分别运行三组主动和固定相机对照，保留每组报告。

```bash
export PYTHONPATH="/path/to/adapter:${PYTHONPATH:-}"
for seed in 0 1 2; do
    args=(run all --seed "$seed" --rounds 50 --policy my_adapter:Policy)
    .venv/bin/python -m scripts.evaluate "${args[@]}" --output "/tmp/active-$seed.json"
    .venv/bin/python -m scripts.evaluate "${args[@]}" --fixed-camera --output "/tmp/fixed-$seed.json"
    .venv/bin/python -m scripts.evaluate compare "/tmp/active-$seed.json" "/tmp/fixed-$seed.json"
done
```

结果报告保留实验种子、轮号和实际使用的布局种子。重放某一轮时，用该轮的 `seed` 作为 `--seeds` 的参数。

下面两份报告都包含同一个布局在三个指定背景中的实际场景记录。

```bash
.venv/bin/python -m scripts.evaluate run set_audio_mix --scene-mode random --scene-seeds 1 24 49 --seeds 0 --policy my_adapter:Policy --output /tmp/mix-active.json
.venv/bin/python -m scripts.evaluate run set_audio_mix --scene-mode random --scene-seeds 1 24 49 --seeds 0 --policy my_adapter:Policy --fixed-camera --output /tmp/mix-fixed.json
.venv/bin/python -m scripts.evaluate compare /tmp/mix-active.json /tmp/mix-fixed.json
```

省略 `--output` 时最终结果打印到终端。指定路径后，每个已结束的回合先写入临时文件，刷新到磁盘后再替换同目录的 `<文件名>.partial`，成功完成后写入正式 JSON 并移除进度文件。若中断，保持原命令参数并追加 `--resume`。只有完成过至少一个回合才有可恢复的记录。复用结果路径时，旧报告会保留到新评测完成。`compare` 发现同名进度文件时会提示先续跑，以免误用旧报告。

```bash
.venv/bin/python -m scripts.evaluate run all --seed 0 --rounds 50 --policy my_adapter:Policy --output /tmp/active-0.json --resume
```

续跑会检查任务与环境配置、结算协议、策略入口、相机模式、可见性设置与控制周期。进度还保存整份布局与场景种子配对顺序，包括未完成的部分。跳过完整回合，重新开始当前未完成的回合。已有进度时另起实验应使用不同文件名。进度文件不含模型内部状态。保持同一权重、随机性控制、资产、环境与软件版本，避免随机策略依赖跨回合的随机数流。脚本无法从相同的工厂名确认权重是否相同，也不校验模型与资产文件的字节内容。

### 直接在 Python 中使用

```python
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.evaluate import evaluate
from my_adapter import Policy

with application(renderer_gpu=0):
    with TaskEnv("serve_tea_tin") as env:
        results = evaluate(env, Policy(), seed=0, rounds=50)
        print(results["summary"], flush=True)
```

`application` 用于独立命令行进程，退出时 Kit 结束进程。它使用 `isaacsim.exp.base.zero_delay.kit` 同步渲染。自行启动 Isaac 时应配置同样的同步设置，再直接构造 `TaskEnv`。同一时刻只有一个环境占用舞台，切换种子时重新装配。

手动访问第 8 轮可用 `env.reset(seed=0, options={"round": 7})`。它和 `plan` 在下标 7 给出的布局一致，不受此前重置次数影响。省略 `round` 时，`env.reset(seed=0)` 直接回放布局 0。无参数重置会新取一个种子。对照实验请使用相同的轮次计划。

复现实验时核对任务名、轮号、布局编号、指令和物体落稳后的位姿。即使这些数据相同，重新启动渲染器后也可能出现轻微的像素差异。不要用 RGB 文件的哈希值统计独立布局数。

交互接口遵循 Gymnasium 的 `obs, info = env.reset(seed=0)` 与 `obs, reward, terminated, truncated, info = env.step(action)`。直接控制环境时调用 `info = env.finish()` 提交，读取 `info["success"]`。`None` 是策略回调的返回值，不能直接传给 `step`。未提交时，中间帧奖励为 0。不可恢复的失败或在时限处成功会触发 `terminated`，只有成功才返回奖励 1。到时未完成会触发 `truncated`。提前提交但尚未达标时原因是 `incomplete`，到时未完成是 `timeout`。终止或提交后需先重置。重置和未结束步骤的 `info` 为空。最终 `info` 供评测端记录，不作为策略回调参数。

## 怎样解读结果

| 结果位置 | 含义 |
| --- | --- |
| 单任务 `environment` | 解析后的相机与曝光、机器人、场景和仿真配置，以及 `scoring=submit_or_final_frame` 结算协议。记录各路实际配置的模态、分辨率和视场，不保存模板绝对路径 |
| 单任务 `summary.success_rate` | 该任务实际成功回合比例，范围 0 到 1 |
| 全套 `summary.macro_success_rate` | 先算每项成功率，再把任务等权平均 |
| 全套 `by_cue.hidden`、`by_cue.viewpoint`、`by_cue.glare`、`by_cue.probe` | 按主要信息获取方式分组的任务数、回合数和组内等权平均 |
| 全套 `tasks[任务名]` | 完整单任务结果，含配置、策略标识、相机模式、预算、洗牌参数 `order_seed` 与每个回合的记录 |
| 单任务 `summary.mean_steps`、`mean_policy_calls` | 每回合的平均环境步数与模型调用次数。两者允许不同 |
| 单任务 `summary.mean_head_travel_m`、`mean_head_rotation_rad` | 每回合主相机累计平移距离和累计相对旋转角的平均值。往返移动也计入 |
| 单任务 `experiment_seed`、`rounds` | 实验种子和每个场景的轮数。显式布局列表的实验种子为 `null` |
| 单任务 `episodes` | 各回合的轮号 `round`、布局种子 `seed`、实际场景 `scene`、指令、结束原因、步数、模拟秒数、模型调用次数、相机运动量、`metrics` 和可选 `visibility` |

同一套输出格式也适用于单任务对照。`compare` 在 CPU 上配对，要求输入顺序为主动、固定，检查任务集合、任务与环境配置、策略标识、步长、步数上限、布局与场景种子对、实际场景和逐回合指令。固定场景仍按整数布局种子列出结果，随机场景返回 `{seed, scene_seed}` 组合。例如，仅固定组加了深度通道时会拒绝比较。单任务 `success_delta_pp` 是主动减固定的百分点差。`seeds` 分列仅主动成功、仅固定成功、均成功、均失败。全套 `summary.macro_success_delta_pp` 对任务差值等权平均，同时给出两组各自的平均成功率。进度文件不参与比较。

`--fixed-camera` 维持相机臂的初始目标，腕相机仍随操作臂运动。这个对照估计的是允许控制相机臂带来的差异。手腕观察、开盒、转动物体、碰触和重试都可能帮助固定组。不要把相机运动、看到某种颜色或访问某个机位直接计为成功。

固定立柱和锁定相机臂都记作 `camera="fixed"`。前者在 `environment.robot.fixed_camera` 中记录型号、高度与俯角，且 `environment.robot.robots` 只有两臂。后者仍有三臂。两者的机位、碰撞体和动作空间不同，`compare` 和断点续跑都会校验装配，切换硬件时请另存报告。

### 可选的网格诊断

默认不挂载实例分割器，`visibility` 为空字典，`summary.head_visibility_rate` 为 `null`。单独运行 `insert_usb`、`complete_domino_chain`、`stamp_carton`、`clear_printer_jam` 或 `hang_picture` 时，可在 `check` 或 `run` 命令中加 `--measure-visibility`。这五项分别配置了三个插口编号、骨牌两端、箱侧印字、黄色底纸和画框背面两只挂件的网格路径。其余任务及 `core`、`all` 不支持这个开关。

启用时为每路相机记录初始像素数、最大像素数和首次达到阈值的步数。多处独立线索设置 `cue.require_all` 后，`by_path` 分别保存每处线索，首次达标步数取各处首次达标的最晚一步。允许分帧观察。覆盖率只描述渲染像素，无法证明模型读懂了线索。动作块中间的渲染帧也可能从未传入模型。

### 插 U 盘任务

[配置](../tasks/config/insert_usb.yaml)在机箱和 U 盘的可达范围内单独改变两件物品的平面位置，机箱直接放在桌面上，背面有三个带编号、可插入的 USB-A 插口。指令指定本轮的插口编号，只有插入对应插口才成功。单次预算 1500 步，即 60 s。抬升超过 20 mm 后插入，允许深度 9.6–10.5 mm，横向与竖向误差分别限制在 0.30、0.35 mm，旋转误差不超过 2.5°。释放后需检测到插接接触，两个刚体低速稳定至少 0.5 s。`metrics` 记录 `layout`、`port` 和两件物品各自的 X、Y 偏移。

### 补齐骨牌链任务

[牌座](../tasks/definitions/complete_domino_chain.py)上三张牌竖向摆放，横向并排。两个开口都朝向机器人，左窗对应中间牌近端，右窗对应远端。两座牌架各有三张备选牌。从 1–6 中选两个不同点数作为外端，其余四种点数组成六张不同的候选牌。单独看一个隐藏端仍有三张可选。目标两端覆盖 30 种有序组合，牌架、牌座、备选牌次序及朝向随布局改变。

单次预算 1000 步，即 40 s。夹起后抬升超过 20 mm。整张牌的外接盒投影落在 86 × 46 mm 框内，中心高度误差不超过 0.6 mm，朝向误差不超过 4°。松开后朝上支撑至少 0.20 N，牌和牌座低速稳定至少 0.5 s。移动牌座超过 6 mm 或其他牌超过 10 mm 会提前失败。`metrics.ends` 按机械臂所见的从左到右顺序记录答案，`slot` 标记目标牌的初始位置。

### 拍清作业

[拍照任务](../tasks/definitions/photograph_homework.py)只在有接触且快门行程达到 1.5 mm 时曝光。松开到行程小于 0.35 mm 才可重拍。以最近一次曝光为准。拍完再挪灯不会改变已有照片的分数。按键回弹、双手释放并稳定至少 0.45 s 后方可提交成功。

相机臂可以俯看手机屏幕，手机后摄的 900 × 1200 图像以原分辨率写入屏幕纹理。快门接触后更新缩略图，拍摄失败也会更新。屏幕有一帧显示延迟，没有向策略增加相机通道。台灯在初始状态已照亮作业。

按手机镜头的实际内参投影纸张四角。纸张中心距光轴不超过 7.5 mm，向上方向误差不超过 2.5°。四角均须入镜，纸面占画幅至少 60%，支架倾斜不超过 6°。在正文区域取 33 × 23 个采样点，检查各点和四角到镜头的视线。每个正文点还须看见台灯发光面上 19 个样本的至少 80%，计入入射角、出光角及距离衰减后，相对照度至少为 0.28。参考值取 450 mm 处正对光源且无遮挡时的照度。

[遮挡检测](../tasks/core/sightlines.py)按物体和机器人各连杆的碰撞体包围盒近似。这个判据衡量构图、遮挡与台灯直射光，不评估文字识别率、传感器噪声或自动曝光。手机成片只在录制演示时保存。策略仍接收头部和两腕的相机观测。
