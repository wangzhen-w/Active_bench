# Active Bench 评测接口

使用[任务目录](task_ideas.md)选择任务。[TaskEnv](../env/task_env.py) 按种子装配场景，外部策略读取指令、三路相机与关节状态，同时控制两台操作臂和一台相机臂。[命令行入口](../scripts/evaluate.py)支持单任务、整套运行、断点续跑和配对比较。设计依据和实验边界见[主动感知分析](active_perception.md)。

## 先确认安装和布局

在仓库根目录使用 `requirements.lock` 对应的 Python 3.11 环境。仿真需要本地机器人、相机、房间、材质、任务物体、NVIDIA GPU 和已完成许可确认的 Isaac Sim 5.1。`list`、`describe` 和 `plan` 不启动 Kit。

```bash
.venv/bin/python -m scripts.evaluate list core
.venv/bin/python -m scripts.evaluate list
.venv/bin/python -m scripts.evaluate describe insert_usb
.venv/bin/python -m scripts.evaluate plan insert_usb --seed 0 --rounds 50
```

`core` 选取 13 种观察与操作方式有差异的任务，共 832 个布局。省略选择时 `list` 列出全部任务。`check` 和 `run` 均接受 `core`、`all` 或单个任务编号。分组依据见[任务目录](task_ideas.md)。

`list` 每行依次给出任务编号、线索类别、首个登记布局的指令示例和供评测者阅读的信息缺口。`describe` 校验配置和物体入口。若缺少任务物体，用 `bash scripts/usd_python.sh -m code_assets_gen.objects.build` 从源码重建。房间、基础材质、灯具与桌面的生成过程见[场景说明](scenes.md)。机器人、相机和 HDR 等原始文件仍需本地准备。

```bash
.venv/bin/python -m scripts.evaluate check insert_usb --seed 0 --rounds 2
.venv/bin/python -m scripts.evaluate check all --rounds 1
```

`check` 在 Isaac 中按布局执行重置、三路相机采集、动作保持和观测空间检查。每个布局输出一行 JSON，包含任务、种子、指令、图像字段和形状、动作形状与可选的像素诊断。默认在固定场景中每项抽取 50 个布局。检查 24 项需要 1,200 回合，检查核心 13 项需要 650 回合。该命令只做接口检查，没有运行模型。

正常环境可用 `--renderer-gpu` 指定 Vulkan 物理设备。若本机容器的 NVIDIA Vulkan 清单为空，可将上面仿真命令开头的 `.venv/bin/python` 换成 `GPU=6 bash test/headless.sh`，按实际空闲设备选择编号，启动器会设置匹配的渲染设备。`list`、`describe` 和 `compare` 直接使用 Python。

### 迁移到另一台机器

Git 收录了 `code_assets_gen/` 中的生成代码、`tasks/definitions/` 中的任务类及其 `play_once` 方法、`test/demos/` 中的演示与录像工具，以及 `test/headless.sh`、`test/task_views.yaml`、[演示测试](../test/test_demos.py)和[评测接口测试](../test/test_evaluation.py)。迁移实验时，除仓库源码外还需复制本机的 `assets/` 模型库。若还要运行本地测试，请一并复制 `test/` 中未纳入 Git 的检查脚本和配置。结果图册可以单独存放。请按目标机器的条件重建虚拟环境。

本版使用 Isaac Lab `3c6e67bb5c7ada942a6d1884ab69338f57596f77` 和 cuRobo `42498cf4e7d0d6fbd4ef9fbcec1243c00c888a83`，路径见 [Git 子模块配置](../.gitmodules)。在有 Git 历史的仓库中可运行 `git submodule update --init --recursive`。若使用已附带两个子模块源码的本地快照，可直接使用其中的目录。无 Git 元数据的快照在安装时可以设置 `SETUPTOOLS_SCM_PRETEND_VERSION_FOR_NVIDIA_CUROBO=0.9.0`，以便构建工具识别 cuRobo 的版本。详见 [setuptools-scm 的版本覆盖说明](https://setuptools-scm.readthedocs.io/en/latest/overrides/)。依赖安装需要兼容的 Python 3.11、Linux、CUDA 驱动和 Isaac Sim 运行条件。先按本页开头检查环境，再执行[场景装配测试](../test/check_scene_catalog.py)。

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
| `state["camera_arm"]` | `float32[6]`，相机臂实测 joint1 至 joint6 的角度 |

相机名为 `cam_head`、`cam_left_wrist` 和 `cam_right_wrist`。数组均为独立的 NumPy 数据。默认启用 RGB，在相机配置中显式启用深度才增加米制 `depth`。比较时要固定模态设置。仿真器读出的相机世界位姿只用于评测端的运动统计，不随图像发给模型。模型可以使用公开的机器人结构和固定标定参数。

重置时先等各路相机和可见性掩码在同一帧齐全，再继续渲染，让桌面和房间纹理加载完毕。若通道仍缺数据，评测端会标明名称，最多额外等待 30 秒。手机镜头也有独立的 30 秒启动时间。预热期间只渲染，不推进物理仿真，也不累计评测步数和可见性。超时或正式观测缺帧都会报错。

**策略接口不传递**种子、任务配置、隐藏变体、物体坐标、分割图、接触力、成功标记或判分指标。命令行入口在载入和执行适配器期间从 `sys.argv` 暂时移除评测参数，以免适配器误读同名参数。判分器可读取仿真状态检查真实结果。适配器与仿真共享进程，只加载可信代码。正式评测时应隔离模型进程，使其无法访问仿真舞台、答案、日志或跨回合状态。有独立依赖的模型可由适配器通过外部推理服务调用。

### 动作与步长

动作字典和 `state` 同名同形。关节命令是绝对目标角，单位弧度。两只夹爪最后一个分量为开度，0 闭合，1 全开。范围由 `env.action_space` 给出。所有组必须同时提交，即使固定相机臂也保留相同输入形状。控制器先验证整个动作，再限制各关节单帧行程并插值。缺键、形状错误、非有限数或越界目标会报错。接触和负载可能使实测关节角偏离目标。

每步 40 ms 仿真时间，包含 10 个 4 ms 物理步。任务在各控制步采样，环境在决策帧末返回最新结果。初始化时先让物体落稳 0.4 s。模型推理的墙钟耗时不计入任务预算。动作块内部照常推进物理和相机，下一次 `act` 只能看到块结束时的图像。建议记录实际输出的动作块长度，尤其是按下快门或放开游码后等待指针稳定时。

## 实验种子、轮次和场景

日常评测用 `clean`。同一间车间里，物体位置、初始姿态、待识别的目标或操作顺序会随轮次改变。每项任务有 64 个登记布局。每轮使用一个布局种子，分别从带名称的采样流产生有界位移、角度和任务条件。譬如 U 盘任务独立抽取机箱偏移、U 盘偏移和目标插口编号。任务可变的数字在该轮的指令中解析，或通过设备上的实体提示卡提供。

```bash
.venv/bin/python -m scripts.evaluate plan all --seed 0 --rounds 50
.venv/bin/python -m scripts.evaluate plan insert_usb --seed 0 --rounds 5
.venv/bin/python -m scripts.evaluate plan core --seed 0 --all-layouts
```

### 当前开发验证

在 `clean` 下分别使用实验种子 **0、1、2**。每次调用用 `--seed` 选一个，默认 0。每项取 50 个组内不重复的布局，轮号从 0 开始。主动和固定相机、单项和整套运行都用同一顺序。缩短运行会得到相同的前缀。

[抽样程序](../env/seed.py)先按任务打乱 64 个布局，再循环取三批各 50 个，并调整批内顺序，让同一轮号在三个实验中对应三种摆位。任意两批共用 36 个布局，三批合起来覆盖全部 64 个，每个出现 2 或 3 次。报告时保留每个种子的结果和三次均值。这 150 轮中有重复布局，不能当作 150 个独立场景。

- `--all-layouts` 遍历全部 64 个。轮数超过登记库大小会报错。开发时可用其他实验种子独立洗牌。
- `--seeds 0 1 2` 仅回放布局编号 0、1、2，共三轮。此选项允许测试库外布局，不能同时指定实验种子、轮数、全量遍历或二次洗牌。库外布局未经逐一验证。
- `run --order-seed N` 可独立打乱已选回合的执行顺序，报告中保留原来的轮号。配对时比较布局和实际场景。模型看不到轮号和种子。

| 运行方式 | 每项回合数 | 全部 24 项 | 核心 13 项 |
| --- | ---: | ---: | ---: |
| `clean`，单个实验种子 | 50 | 1,200 | 650 |
| `clean`，开发验证合计三个种子 | 150 | 3,600 | 1,950 |
| `clean --all-layouts` | 64 | 1,536 | 832 |
| `--scene-mode random`，每个布局配三个参考场景 | 150 | 3,600 | 1,950 |
| `--scene-mode random --scene-seeds 7 22` | 100 | 2,400 | 1,300 |

场景模式单独控制环境。调双屏、清理洗碗机喷淋臂、挂画和从沙发后拔插头使用独立安装台，其他任务使用矩形桌。`random` 默认将每个布局与场景种子 1、24、49 交叉配对，保留任务对桌型和照明的限制。相同布局在三个背景中各出现一次，见[场景对照表](scenes.md)。

手动调试可用 `TaskEnv("insert_usb", scene_mode="random")` 和 `reset(seed=0, options={"scene_seed": 24})`。未传 `scene_seed` 时，随机场景会用该轮的布局种子在独立的流中取样。`clean` 不接受场景种子。

### X5 正式评测布局（待定稿后生成）

等任务、资产和判分规则定稿后，再一次性生成 X5 的评测布局。每个任务按实验种子 `0`、`1`、`2` **各自独立采样 50 轮**，组内和跨组都要检查实际初态，合计 150 个不同布局。相同的目标值可以再次出现，物体摆位、朝向、关节状态和任务条件的完整组合不能重复。每个布局都要通过可达性和任务物理检查。

布局按 `assets/eval_layout/x5/<实验种子>/<任务名>_<轮号>.json` 存放，轮号为 `0` 至 `49`。同一任务、种子和轮号下，各策略和主动、固定相机使用同一份布局。当前版本仅在运行时解析开发布局，不生成或读取这批文件。

## 运行和续跑

将 `/path/to/adapter` 替换成适配器所在目录。下面用第 6 号 GPU 分别运行三组主动和固定相机对照，保留每组报告。按实际分配调整 GPU 编号。

```bash
export PYTHONPATH="/path/to/adapter:${PYTHONPATH:-}"
for seed in 0 1 2; do
    args=(run all --seed "$seed" --rounds 50 --policy my_adapter:Policy)
    GPU=6 bash test/headless.sh -m scripts.evaluate "${args[@]}" --output "/tmp/active-$seed.json"
    GPU=6 bash test/headless.sh -m scripts.evaluate "${args[@]}" --fixed-camera --output "/tmp/fixed-$seed.json"
    .venv/bin/python -m scripts.evaluate compare "/tmp/active-$seed.json" "/tmp/fixed-$seed.json"
done
```

结果报告保留实验种子、轮号和实际使用的布局种子。重放某一轮时，用该轮的 `seed` 作为 `--seeds` 的参数。

在多卡容器中，可以用下面的命令运行指定物理卡上的小规模对照。两份报告都包含同一个布局在三个房间中的实际场景记录。案例只用于检查适配器和运行流程。

```bash
GPU=6 bash test/headless.sh -m scripts.evaluate run set_audio_mix --scene-mode random --seeds 0 --policy my_adapter:Policy --output /tmp/mix-active.json
GPU=6 bash test/headless.sh -m scripts.evaluate run set_audio_mix --scene-mode random --seeds 0 --policy my_adapter:Policy --fixed-camera --output /tmp/mix-fixed.json
.venv/bin/python -m scripts.evaluate compare /tmp/mix-active.json /tmp/mix-fixed.json
```

省略 `--output` 时最终结果打印到终端。指定路径后，每个已结束的回合先写入临时文件，刷新到磁盘后再替换同目录的 `<文件名>.partial`，成功完成后写入正式 JSON 并移除进度文件。若中断，保持原命令参数并追加 `--resume`。只有完成过至少一个回合才有可恢复的记录。复用结果路径时，旧报告会保留到新评测完成。`compare` 发现同名进度文件时会提示先续跑，以免误用旧报告。

```bash
GPU=6 bash test/headless.sh -m scripts.evaluate run all --seed 0 --rounds 50 --policy my_adapter:Policy --output /tmp/active-0.json --resume
```

续跑会检查任务与环境配置、结算协议、策略入口、相机模式、可见性设置与控制周期。进度还保存整份布局与场景种子配对顺序，包括未完成的部分。跳过完整回合，重新开始当前未完成的回合。已有进度时另起实验应使用不同文件名。进度文件不含模型内部状态。保持同一权重、随机性控制、资产、环境与软件版本，避免随机策略依赖跨回合的随机数流。脚本无法从相同的工厂名确认权重是否相同，也不校验模型与资产文件的字节内容。

### 直接在 Python 中使用

```python
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.evaluate import evaluate
from my_adapter import Policy

with application(renderer_gpu=6):
    with TaskEnv("serve_tea_tin") as env:
        results = evaluate(env, Policy(), seed=0, rounds=50)
        print(results["summary"], flush=True)
```

`application` 用于独立命令行进程，退出时 Kit 结束进程。它使用 `isaacsim.exp.base.zero_delay.kit` 同步渲染。自行启动 Isaac 时应配置同样的同步设置，再直接构造 `TaskEnv`。同一时刻只有一个环境占用舞台，切换种子时重新装配。

手动访问第 8 轮可用 `env.reset(seed=0, options={"round": 7})`。它和 `plan` 在下标 7 给出的布局一致，不受此前重置次数影响。省略 `round` 时，`env.reset(seed=0)` 直接回放布局 0。无参数重置会新取一个种子，正式评测请走登记序列。

复现实验时核对任务名、轮号、布局编号、指令和物体落稳后的位姿。即使这些数据相同，重新启动渲染器后也可能出现轻微的像素差异。不要用 RGB 文件的哈希值统计独立布局数。

交互接口遵循 Gymnasium 的 `obs, info = env.reset(seed=0)` 与 `obs, reward, terminated, truncated, info = env.step(action)`。直接控制环境时调用 `info = env.finish()` 提交，读取 `info["success"]`。`None` 是策略回调的返回值，不能直接传给 `step`。未提交时，中间帧奖励为 0。不可恢复的失败或在时限处成功会触发 `terminated`，只有成功才返回奖励 1。到时未完成会触发 `truncated`。提前提交但尚未达标时原因是 `incomplete`，到时未完成是 `timeout`。终止或提交后需先重置。重置和未结束步骤的 `info` 为空。最终 `info` 供评测端记录，不作为策略回调参数。

## 怎样解读结果

| 结果位置 | 含义 |
| --- | --- |
| 单任务 `environment` | 解析后的相机与曝光、机器人、场景和仿真配置，以及 `scoring=submit_or_final_frame` 结算协议。记录各路实际配置的模态、分辨率和视场，不保存模板绝对路径 |
| 单任务 `summary.success_rate` | 该任务实际成功回合比例，范围 0 到 1 |
| 全套 `summary.macro_success_rate` | 先算每项成功率，再把任务等权平均 |
| 全套 `by_cue.hidden`、`by_cue.viewpoint`、`by_cue.glare` | 按主要成像困难分组的任务数、回合数和组内等权平均 |
| 全套 `tasks[任务名]` | 完整单任务结果，含配置、策略标识、相机模式、预算、洗牌参数 `order_seed` 与每个回合的记录 |
| 单任务 `summary.mean_steps`、`mean_policy_calls` | 每回合的平均环境步数与模型调用次数。两者允许不同 |
| 单任务 `summary.mean_head_travel_m`、`mean_head_rotation_rad` | 每回合主相机累计平移距离和累计相对旋转角的平均值。往返移动也计入 |
| 单任务 `experiment_seed`、`rounds` | 实验种子和每个场景的轮数。显式布局列表的实验种子为 `null` |
| 单任务 `episodes` | 各回合的轮号 `round`、布局种子 `seed`、实际场景 `scene`、指令、结束原因、步数、模拟秒数、模型调用次数、相机运动量、`metrics` 和可选 `visibility` |

同一套输出格式也适用于单任务对照。`compare` 在 CPU 上配对，要求输入顺序为主动、固定，检查任务集合、任务与环境配置、策略标识、步长、步数上限、布局与场景种子对、实际场景和逐回合指令。固定场景仍按整数布局种子列出结果，随机场景返回 `{seed, scene_seed}` 组合。例如，仅固定组加了深度通道时会拒绝比较。单任务 `success_delta_pp` 是主动减固定的百分点差。`seeds` 分列仅主动成功、仅固定成功、均成功、均失败。全套 `summary.macro_success_delta_pp` 对任务差值等权平均，同时给出两组各自的平均成功率。进度文件不参与比较。

`--fixed-camera` 维持相机臂的初始目标，腕相机仍随操作臂运动。这个对照估计的是允许控制相机臂带来的差异。手腕观察、开盒、转动物体、碰触和重试都可能帮助固定组。不要把相机运动、看到某种颜色或访问某个机位直接计为成功。

### 可选的网格诊断

默认不挂载实例分割器，`visibility` 为空字典，`summary.head_visibility_rate` 为 `null`。单独运行 `insert_usb`、`complete_domino_chain`、`stamp_carton`、`clear_printer_jam` 或 `hang_picture` 时，可在 `check` 或 `run` 命令中加 `--measure-visibility`。这五项分别配置了三个插口编号、骨牌两端、箱侧印字、黄色底纸和画框背面两只挂件的网格路径。其余任务及 `core`、`all` 不支持这个开关。

启用时为每路相机记录初始像素数、最大像素数和首次达到阈值的步数。多处独立线索设置 `cue.require_all` 后，`by_path` 分别保存每处线索，首次达标步数取各处首次达标的最晚一步。允许分帧观察。覆盖率只描述渲染像素，无法证明模型读懂了线索。动作块中间的渲染帧也可能从未传入模型。

### 插 U 盘任务

[配置](../tasks/config/insert_usb.yaml)在机箱和 U 盘的可达范围内单独改变两件物品的平面位置，机箱背面有三个带编号、可插入的 USB-A 插口。指令指定本轮的插口编号，只有插入对应插口才成功。单次预算 1500 步，即 60 s。抬升超过 20 mm 后插入，允许深度 9.6–10.5 mm，横向与竖向误差分别限制在 0.30、0.35 mm，旋转误差不超过 2.5°。释放后需检测到插接接触，两个刚体低速稳定至少 0.5 s。`metrics` 记录 `layout`、`port` 和两件物品各自的 X、Y 偏移。

### 补齐骨牌链任务

[牌座](../tasks/definitions/complete_domino_chain.py)上三张牌竖向摆放，横向并排。两个开口都朝向机器人，左窗对应中间牌近端，右窗对应远端。两座牌架各有三张备选牌。从 1–6 中选两个不同点数作为外端，其余四种点数组成六张不同的候选牌。单独看一个隐藏端仍有三张可选。目标两端覆盖 30 种有序组合，牌架、牌座、备选牌次序及朝向随布局改变。

单次预算 1000 步，即 40 s。夹起后抬升超过 20 mm。整张牌的外接盒投影落在 86 × 46 mm 框内，中心高度误差不超过 0.6 mm，朝向误差不超过 4°。松开后朝上支撑至少 0.20 N，牌和牌座低速稳定至少 0.5 s。移动牌座超过 6 mm 或其他牌超过 10 mm 会提前失败。`metrics.ends` 按机械臂所见的从左到右顺序记录答案，`slot` 标记目标牌的初始位置。

### 拍清作业

[拍照任务](../tasks/definitions/photograph_homework.py)只在有接触且快门行程达到 1.5 mm 时曝光。松开到行程小于 0.35 mm 才可重拍。以最近一次曝光为准。拍完再挪灯不会改变已有照片的分数。按键回弹、双手释放并稳定至少 0.45 s 后方可提交成功。

相机臂可以俯看手机屏幕，手机后摄的实时图像驱动屏上取景框。快门接触后更新缩略图，拍摄失败也会更新。屏幕有一帧显示延迟，没有向策略增加相机通道。台灯在初始状态已照亮作业。

按手机镜头的实际内参投影纸张四角。纸张中心距光轴不超过 7.5 mm，向上方向误差不超过 2.5°。四角均须入镜，纸面占画幅至少 60%，支架倾斜不超过 6°。在正文区域取 33 × 23 个采样点，检查各点和四角到镜头的视线。每个正文点还须看见台灯发光面上 19 个样本的至少 80%，计入入射角、出光角及距离衰减后，相对照度至少为 0.28。参考值取 450 mm 处正对光源且无遮挡时的照度。

[遮挡检测](../tasks/core/sightlines.py)按物体和机器人各连杆的碰撞体包围盒近似。这个判据衡量构图、遮挡与台灯直射光，不评估文字识别率、传感器噪声或自动曝光。手机成片只在录制演示时保存。策略仍接收头部和两腕的相机观测。

## 工程检查和物理假设

离线测试覆盖配置、采样、观测边界、资产、计分反例、聚合和续跑。机械夹具在独立的 Isaac 进程中检查碰撞、支撑、行程和负载，适合在修改几何或材料后使用。

```bash
bash scripts/usd_python.sh -m unittest discover -s test -v
bash scripts/usd_python.sh -m test.check_scene_catalog
GPU=6 bash test/headless.sh -m test.check_clean_rounds all --seed 0 --rounds 50
.venv/bin/python -m test.check_episode_results
.venv/bin/python -m test.check_usb_fit
.venv/bin/python -m test.check_domino_physics
.venv/bin/python -m test.check_card_house_physics
.venv/bin/python -m test.check_level_physics
.venv/bin/python -m test.check_surface_physics
.venv/bin/python -m test.check_dispatch_physics
.venv/bin/python -m test.check_instrument_physics
.venv/bin/python -m test.check_household_physics
.venv/bin/python -m test.check_audio_mix
.venv/bin/python -m test.check_spare_battery
.venv/bin/python -m test.check_inspection
.venv/bin/python -m test.check_random_episodes
```

`check_random_episodes` 对所有指定了工作台或灯具的任务，分别取第一个登记布局和三组参考场景。当前覆盖四项独立安装台任务和五项有照明限制的任务，共 27 对。检查场景约束、单步相机动作、显式提交，以及固定与可动组按布局和场景配对的结果。

`check_clean_rounds` 逐轮调用普通场景的 `reset`，检查指令、布局编号、观测字段以及落稳后的物体位姿。小于 0.1 mm 和 0.1° 的差异视为相同，避免将仿真噪声当作新布局。再按布局编号、实验种子与轮号分别重放首轮。可以把 `all` 换成单项任务名。命令中的 GPU 编号按实际分配填写。

在固定房间分别采集三个实验种子，再离线生成对照页。保留三个目录的相对位置，即可在浏览器中并排查看任意两轮。

```bash
for seed in 0 1 2; do
    GPU=6 bash test/headless.sh -m test.check_clean_rounds all --seed "$seed" --rounds 50 --output "/tmp/rounds-$seed"
done
.venv/bin/python -m test.round_gallery /tmp/rounds-0 --compare /tmp/rounds-1 /tmp/rounds-2
```

打开 `/tmp/rounds-0/index.html`，选择任务并分别拖动 A、B 的轮次滑块。页面保留两轮实际指令和头部相机原图，用落稳后的实测位姿计算每个刚体的位移与转角。展开“查看模型配置与隐藏条件”可检查插口、划痕、空层等模型配置。只有设置了 USD 变体的任务显示这一项。

在任一侧切换实验种子，轮号会保持不变。两个实验抽到相同布局时，点击“在 B 中查看 A 的布局”可以核对同一布置在不同执行顺序下的落稳位姿。

要对照同一任务的不同录像，将 `--output` 设为[演示图册](demonstrations.md)下的 `validation/`。页面会从图册和 `takes/<任务名>/<布局编号>/` 查找本轮成功的固定场景录像。只有任务、布局编号和指令都匹配，且头部与四视角视频都存在时，才显示跳转按钮。轮次按钮上的数字与滑块使用相同的轮号。

有关键帧索引时，可以把 A、B 设为同一轮，一侧保留初始观测，另一侧点击“主动观察”，直接查看镜头移到目标后的画面。也可以选两个不同轮次，分别查看操作和完成时的画面。初始图来自本次重置，其余三帧来自对应布局的头部录像，时间以录像起点为准。比较页会核对 `frames.json` 中的帧号顺序和源视频校验值。切换轮次后恢复初始图，位姿表始终比较落稳后的初态。电线和肩带的逐段位姿可以单独展开。

复核具体案例时，点击页首“打开当前对照”，可以在新标签页恢复两侧所选的实验、布局和观察阶段。复制该标签页的链接即可再次定位，地址中不含图像或策略状态。打开本地相册时需要保留同一份目录和相对路径。

每题目录中的 `rounds.json` 逐轮记录实验种子、轮号、布局编号、指令、图像校验值与物体位姿。位姿前 3 项是世界坐标，单位为毫米，后 9 项是按行排列的旋转矩阵。`replay.json` 记录两次首轮复现的最大平移误差及旋转矩阵之差的 Frobenius 范数。以上文件仅供离线检查，不能作为模型输入。将对照页写在演示图册的 `validation/` 子目录后，重新生成图册即可从每段录像进入本题的对照页。

`check_episode_results` 单独抽取每项首个布局，在测试进程中把时限缩短为两帧并保持当前关节目标，检查动作块中断、超时、结果写入与恢复。它使用临时目录，不修改正式任务时限。

夹具允许隔离关节和接触面。例如 USB 轴向试验固定机箱以测量插拔，正式任务中的机箱和 U 盘均为受重力的自由刚体。夹具通过代表机械可行性，不能当作真实机械臂完成全程或模型成功的证据。

对要求夹起的物品，检测同一操作臂两指的接触与抬升高度。释放按任务所监测的物体与各机器人连杆之间的力低于阈值判断。休眠时接触报告可能消失，因此有支撑要求的任务还会记录有效接触历史并持续检查几何关系。测得零力不能证明绝对几何分离。摩擦、回弹、阻尼、印压等保留工程近似。运行时加载 USD，`properties.yaml` 供查阅与测试，参见[材质与参数](materials.md)。

## 浏览初始观测与线索

[完整操作视频及复现步骤](demonstrations.md)单独使用已知布局和仿真位姿规划动作。录像保留三个机器人镜头与一台旁观相机。旁观画面、布局信息和用于检查运动的轨迹仅在录制与分析环节可用。

完整的房间、反光、相机臂视频和任务图册可按[场景说明](scenes.md)生成。下面的命令只生成任务图册。

在仓库根目录运行以下两条命令。第一条使用[选定的评测种子与取景位置](../test/task_views.yaml)逐项启动环境，第二条将图片和说明汇成可离线使用的图册。需要 Linux 容器的 Vulkan 启动脚本时，可把第一条命令开头的 `.venv/bin/python -B` 换成 `bash test/headless.sh`。

```bash
.venv/bin/python -B -m test.render_task_views test/results/task_views
.venv/bin/python -B -m test.build_task_gallery test/results/task_views --zip
```

打开输出目录里的 `index.html`，点“总览”或用左右方向键切换任务。每个任务目录的 `cam_head.png`、`cam_left_wrist.png`、`cam_right_wrist.png` 是 `reset` 的三路原始 RGB。画面为 640 × 480，使用默认房间、桌面和灯光，固定曝光 ISO 100、f/5、0.02 s，采样率 25 Hz。详细参数见[相机配置](../env_cfg/camera/default.yaml)和[渲染配置](../env_cfg/sim/default.yaml)。

[展示脚本](../test/render_task_views.py)保存初始观测后才在临时图层改变头部相机位姿。线索图保留相同内参。取茶、清理卡纸、配平天平有脚本设置的展示状态，分别涉及开抽屉、掀打印机盖、移动游码。自由机位和摆拍状态仅说明线索位置。实际相机臂轨迹与抓取过程见[专家演示](demonstrations.md)。
