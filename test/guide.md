# 开发与回归检查

在仓库根目录执行命令。评测程序可以在没有本目录的环境中运行。本地草稿放在 `test/scratch/`，生成结果放在 `test/results/`，两处均由 Git 忽略。

| 要做的事 | 入口 |
| --- | --- |
| 查看每项任务的开发种子 | [layouts/seeds.yaml](layouts/seeds.yaml) |
| 复现开发抽样顺序、参考房间 | [layouts/bank.py](layouts/bank.py)、[layouts/scenes.py](layouts/scenes.py) |
| 比较 USD 初态与物理落稳后的刚体位姿 | [layouts/poses.py](layouts/poses.py) |
| 检查任务、环境、判分与接口 | [unit/](unit/) |
| 检查场景装配、相机、重置和报告 | [checks/](checks/) |
| 验证左手持物时右腕能否看到侧面线索 | [固定主相机与双腕观察](#固定主相机与双腕观察) |
| 检验接触、插拔、摩擦和承重 | [physics/](physics/) |
| 固定相机臂，检查手部试探与三路相机原图 | [复查命令](../docs/demonstrations.md#固定相机臂复查手部试探)、[结果说明](../docs/task_review.md#只靠手部操作能否获得证据) |
| 固定摆放，改变支架承重、脚轮故障、CD 顺序、木签干湿或板材分层 | [同位置动作重放](physics/check_probe_pairs.py)、[结果说明](../docs/task_review.md#同一摆放改变隐藏条件) |
| 录制、回放和检查专家演示 | [demos/](demos/)、[演示说明](../docs/demonstrations.md) |
| 渲染任务、物体、材料和多轮对照图册 | [gallery/](gallery/) |
| 查找已经停用的测试和演示 | [deprecated/](deprecated/)，按任务名对应 [tasks/deprecated/](../tasks/deprecated/) |

## 复现小规模开发样例

[开发种子表](layouts/seeds.yaml)按任务名保存有序的整数列表。现有 29 项共 168 个样例。每项首个种子用于演示，再保留能覆盖关键分支和反例的少量种子。运行时根据种子装配物体，每项任务的 YAML 只描述任务本身。定稿后用于跨版本复现的场景文件将单独发布。

```bash
.venv/bin/python -m test.layouts balance_scale --all-layouts
.venv/bin/python -m test.layouts insert_usb --seed 0 --rounds 2
.venv/bin/python -m test.layouts all --seed 2
```

`test.layouts` 默认每项取 2 个。`--seed 0` 保持 YAML 的顺序，其他开发实验种子只打乱保留的样例。`--all-layouts` 列出该项的全部开发样例。

[评测命令](../docs/evaluation.md) `scripts.evaluate plan` 使用独立的轮次计划。两种计划中的同一个实验种子不指向同一组样例。想复现某个开发样例，传入它的布局整数，例如 `env.reset(seed=137)` 或 `scripts.evaluate run balance_scale --seeds 137 --policy my_adapter:Policy`。演示工具的 `--seed` 也直接指布局整数。

在已有的策略评测脚本中复跑整张开发表时，可把下面的代码放到创建 `env` 和 `policy` 之后。

```python
from scripts.evaluate import evaluate
from test.layouts.bank import development_layouts

layouts = development_layouts(env.task_name, seed=0, rounds=None)
report = evaluate(env, policy, seeds=layouts)
```

## 快速检查

```bash
bash scripts/usd_python.sh -m unittest discover -s test
bash scripts/usd_python.sh -m pytest test
.venv/bin/python -m test.checks.check_initial insert_usb --seed 0 --rounds 2
.venv/bin/python -m test.checks.check_initial all --rounds 1
```

前两条任选其一。使用 pytest 时指定 `test`，以便读取该目录中的 [pytest.ini](pytest.ini) 并排除停用任务。后两条在 Isaac Sim 中检查重置、三路相机、动作保持和观测空间。每轮会输出任务、种子、指令、图像字段和尺寸。检查逻辑见 [checks/check_initial.py](checks/check_initial.py)。

在 NVIDIA Vulkan 清单为空的 Linux 容器中，可把仿真命令开头的 `.venv/bin/python` 换成 `GPU=6 bash test/headless.sh`。请按实际可用设备调整编号。

检查开发种子和当前评测计划时，分别执行以下两条命令。两者都只在内存中装配场景，逐一验证换房间是否改变了物体初态或任务指令。第二条还检查跨实验的种子和 USD 初态是否完全相同，并在每组 50 轮内按刚体位姿找出近似重复的布局。若每个刚体的平移都小于 1 mm 且转动都小于 0.1°，检查会报告两个布局编号。开发样例可以有意保留视觉上相似、答案不同的反例。

```bash
bash scripts/usd_python.sh -m test.checks.check_scene_catalog
bash scripts/usd_python.sh -m test.checks.check_scene_catalog --experiment-seeds 0 1 2
```

## 固定主相机与双腕观察

用 [X5 固定主相机](../env_cfg/robot/dual_arm_with_fixed_camera/x5.yaml)跑一条已知动作。左手提起印章并保持夹持，右手移到纸箱侧面露出 `OPEN`，随后退回，左手按已知方向盖章。检查脚本在同一帧核对三路可见性，还检查提起高度、接触、主相机位姿和最终印迹。分割掩码仅供检查，控制器使用预设关节目标。这个例子验证机械臂能取得所需视角，未测量模型能否读字或自主选择动作。

```bash
bash scripts/usd_python.sh -m test.checks.check_scene_catalog --rig fixed_camera
GPU=6 bash test/headless.sh -m test.checks.check_initial stamp_carton --rig fixed_camera --seeds 0
GPU=6 bash test/headless.sh -m test.checks.check_wrist_assist --output /tmp/wrist-assist
GPU=6 bash test/headless.sh -m test.checks.check_episode_results --rig fixed_camera --robot piper
```

第三条命令只适用于 X5 的布局 0。省略 `--output` 时只检查，指定目录后额外保存观察时的三路 RGB 和结束时的主相机画面。其余三条命令接受 `--robot x5` 或 `--robot piper`。最后一条给每个任务执行两步保持动作，覆盖重置、状态、指令、报告和续跑流程。现有[专家演示](../docs/demonstrations.md)仍采用两台 X5 加 PiPER 相机臂的轨迹格式。

已有完整 X5 演示的 `episodes/<任务名>/trace.npz` 时，可以重算[安装高度和俯角对画面覆盖的影响](../docs/scenes.md#固定主相机)。这项检查在 CPU 上装配各候选机位，使用实测关节状态计算两臂工具中心，检查它们在画面里的位置。它不检查遮挡。

```bash
bash scripts/usd_python.sh -m test.checks.check_head_coverage /path/to/gallery/episodes
```

## 离线检查和仿真验证

离线测试覆盖配置、采样、观测边界、资产、计分反例、聚合和续跑。机械夹具在独立的 Isaac 进程中检查碰撞、支撑、行程和负载，适合在修改几何或材料后使用。

```bash
bash scripts/usd_python.sh -m unittest discover -s test -v
GPU=6 bash test/headless.sh -m test.checks.check_clean_rounds all --seed 0 --rounds 50
.venv/bin/python -m test.checks.check_episode_results
.venv/bin/python -m test.checks.check_camera_sync --rig fixed_camera --robot piper
.venv/bin/python -m test.physics.check_usb_fit
.venv/bin/python -m test.physics.check_domino_physics
.venv/bin/python -m test.physics.check_card_house_physics
.venv/bin/python -m test.physics.check_level_physics
.venv/bin/python -m test.physics.check_surface_physics
.venv/bin/python -m test.physics.check_dispatch_physics
.venv/bin/python -m test.physics.check_instrument_physics
.venv/bin/python -m test.physics.check_household_physics
.venv/bin/python -m test.physics.check_audio_mix
.venv/bin/python -m test.physics.check_spare_battery
.venv/bin/python -m test.physics.check_inspection
.venv/bin/python -m test.checks.check_random_episodes
```

`check_random_episodes` 对所有指定了工作台或灯具的任务，分别取第一个登记布局和三组参考场景。当前覆盖四项独立安装台任务和五项有照明限制的任务，共 27 对。检查场景约束、单步相机动作、显式提交，以及固定与可动组按布局和场景配对的结果。

`check_clean_rounds` 逐轮调用普通场景的 `reset`，检查指令、布局编号、观测字段以及落稳后的物体位姿。小于 0.1 mm 和 0.1° 的差异视为相同，避免将仿真噪声当作新布局。随后分别按布局编号和抽样顺序重放首轮。默认使用开发种子表，传入 `--experiment` 时使用评测计划，与 `scripts.evaluate plan` 一致。命令中的 GPU 编号按实际分配填写。

下面同时检查双屏任务的两种抽样方式，页面会分别标注“评测种子 0”和“开发种子 0”。要检查其他任务，替换两条命令中的任务名即可。

```bash
GPU=6 bash test/headless.sh -m test.checks.check_clean_rounds align_dual_monitors --seed 0 --experiment --output /tmp/experiment-0
GPU=6 bash test/headless.sh -m test.checks.check_clean_rounds align_dual_monitors --seed 0 --rounds 3 --output /tmp/development-0
.venv/bin/python -m test.gallery.round_gallery /tmp/experiment-0 --compare /tmp/development-0
```

在固定房间分别采集三组开发抽样，再离线生成对照页。保留三个目录的相对位置，即可在浏览器中并排查看任意两轮。

```bash
for seed in 0 1 2; do
    GPU=6 bash test/headless.sh -m test.checks.check_clean_rounds all --seed "$seed" --rounds 2 --output "/tmp/rounds-$seed"
done
.venv/bin/python -m test.gallery.round_gallery /tmp/rounds-0 --compare /tmp/rounds-1 /tmp/rounds-2
```

打开 `/tmp/rounds-0/index.html`，选择任务并分别拖动 A、B 的轮次滑块。页面保留两轮实际指令和头部相机原图，用落稳后的实测位姿计算每个刚体的位移与转角。展开“查看模型配置与隐藏条件”可检查插口、划痕、空层等模型配置。只有设置了 USD 变体的任务显示这一项。

在任一侧切换实验种子，轮号会保持不变。两个实验抽到相同布局时，点击“在 B 中查看 A 的布局”可以核对同一布置在不同执行顺序下的落稳位姿。

要对照同一任务的不同录像，将 `--output` 设为[演示图册](../docs/demonstrations.md)下的 `validation/`。页面会从图册和 `takes/<任务名>/<布局编号>/` 查找本轮成功的固定场景录像。只有任务、布局编号和指令都匹配，且头部与四视角视频都存在时，才显示跳转按钮。轮次按钮上的数字与滑块使用相同的轮号。

有关键帧索引时，可以把 A、B 设为同一轮，一侧保留初始观测，另一侧点击“主动观察”，直接查看出现线索时的画面。也可以选两个不同轮次，分别查看操作和完成时的画面。初始图来自本次重置，其余三帧来自对应布局的头部、腕部或旁观相机录像，画面注明来源，时间以录像起点为准。比较页会核对 `frames.json` 中的帧号顺序和源视频校验值。切换轮次后恢复初始图，位姿表始终比较落稳后的初态。电源线的逐段位姿可以单独展开。

复核具体案例时，点击页首“打开当前对照”，可以在新标签页恢复两侧所选的实验、布局和观察阶段。复制该标签页的链接即可再次定位，地址中不含图像或策略状态。打开本地相册时需要保留同一份目录和相对路径。

每题目录中的 `rounds.json` 逐轮记录抽样方式（`schedule` 为 `development` 或 `experiment`）、实验种子、轮号、布局编号、指令、图像校验值与物体位姿。位姿前 3 项是世界坐标，单位为毫米，后 9 项是按行排列的旋转矩阵。`replay.json` 记录两次首轮复现的最大平移误差及旋转矩阵之差的 Frobenius 范数。开发记录里的 `development_seed` 和 `round` 先由 [bank.py](layouts/bank.py) 解析为布局编号。评测记录里的 `seed` 和 `options` 可以直接传给 `env.reset`。以上文件仅供离线检查，不能作为模型输入。将对照页写在演示图册的 `validation/` 子目录后，重新生成图册即可从每段录像进入本题的对照页。

`check_episode_results` 单独抽取每项首个布局，在测试进程中把时限缩短为两帧并保持当前关节目标，检查动作块中断、超时、结果写入与恢复。它使用临时目录，不修改正式任务时限。

夹具允许隔离关节和接触面。例如 USB 轴向试验固定机箱以测量插拔，正式任务中的机箱和 U 盘均为受重力的自由刚体。夹具通过代表机械可行性，不能当作真实机械臂完成全程或模型成功的证据。

对要求夹起的物品，检测同一操作臂两指的接触与抬升高度。释放按任务所监测的物体与各机器人连杆之间的力低于阈值判断。休眠时接触报告可能消失，因此有支撑要求的任务还会记录有效接触历史并持续检查几何关系。测得零力不能证明绝对几何分离。摩擦、回弹、阻尼、印压等保留工程近似。运行时加载 USD，`properties.yaml` 供查阅与测试，参见[材质与参数](../docs/materials.md)。

## 浏览初始观测与线索

[完整操作视频及复现步骤](../docs/demonstrations.md)单独使用已知布局和仿真位姿规划动作。录像保留三个机器人镜头与一台旁观相机。旁观画面、布局信息和用于检查运动的轨迹仅在录制与分析环节可用。

完整的房间、反光、相机臂视频和任务图册可按[场景说明](../docs/scenes.md)生成。下面的命令只生成任务图册。

在仓库根目录运行以下两条命令。第一条使用[选定的开发样例与取景位置](./gallery/task_views.yaml)逐项启动环境，第二条将图片和说明汇成可离线使用的图册。需要 Linux 容器的 Vulkan 启动脚本时，可把第一条命令开头的 `.venv/bin/python -B` 换成 `bash test/headless.sh`。

```bash
.venv/bin/python -B -m test.gallery.render_task_views test/results/task_views
.venv/bin/python -B -m test.gallery.build_task_gallery test/results/task_views --zip
```

打开输出目录里的 `index.html`，点“总览”或用左右方向键切换任务。每个任务目录的 `cam_head.png`、`cam_left_wrist.png`、`cam_right_wrist.png` 是 `reset` 的三路原始 RGB。画面为 640 × 480，使用默认房间、桌面和灯光，固定曝光 ISO 100、f/5、0.02 s，采样率 25 Hz。详细参数见[相机配置](../env_cfg/camera/default.yaml)和[渲染配置](../env_cfg/sim/default.yaml)。

[展示脚本](./gallery/render_task_views.py)保存初始观测后才在临时图层改变头部相机位姿。线索图保留相同内参。取茶、清理卡纸、配平天平有脚本设置的展示状态，分别涉及开抽屉、掀打印机盖、移动游码。自由机位和摆拍状态仅说明线索位置。实际相机臂轨迹与抓取过程见[专家演示](../docs/demonstrations.md)。
