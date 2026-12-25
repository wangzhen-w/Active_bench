# 录制和检查任务演示

默认图册为每个任务选取一个已登记的开发样例，在固定场景下从重置后的第一帧录到提交。也可以单独指定种子或遍历所有布局。29 段演示用于审查线索、相机运动、抓取接触与完成状态。演示脚本知晓布局，可以查询仿真物体位姿。它们与[正式评测](evaluation.md)中的模型分开运行。演示通过，只能说明这些具体布局上出现过满足判据的执行轨迹，不能据此估算 VLA 成功率、主动相机收益或其余布局的可解率。

## 专家与判分

在[任务目录](task_ideas.md)点击类名，即可在同一文件中查看专家动作和物理判据。例如，对孔穿销的任务编号是 `fit_clevis_pin`，类名是 [`FitClevisPin`](../tasks/definitions/fit_clevis_pin.py)。

- `play_once(self, p)` 编排观察、调整滑块、复查和推入销钉的全过程。
- `readout(self, relative, contacts)` 测量内孔偏差、销头伸出量并检查操作顺序。[仪器任务基类](../tasks/core/instrument_task.py)检查松手与稳定。[任务配置](../tasks/config/fit_clevis_pin.yaml)列出指令、布局、物体位置和判据阈值。

[演示程序](../test/demos/runner.py)在重置环境后创建 [`Pilot`](../test/demos/driver.py) 实例 `p`，调用 `env._task.play_once(p)`。正式评测不调用该方法。

六项交互任务的专家脚本也只对机械臂发送关节命令，物体运动由接触与物理求解产生。浇水用腕相机拍到的木签上下两处亮度做判断。找 CD 先用盒顶间隙定位露出的封面，再读取这一张的封面元数据代替文字识别。其余脚本可以从物体位姿估计滑移、转角或另一只衣架是否被带起。示范中的这些辅助信息均不进入模型观测。

浇水使用 GPU 粒子与折射水面，录制速度会慢一些。`--mode probe` 在检查木签时也会刷新腕相机。`--all-layouts` 只运行[当前保留的开发样例](../test/layouts/seeds.yaml)。

`p.move` 的位置用相对安装平面的毫米数，独立安装台也保持该基准。`p.pair` 让两只手按同一个时间进度沿直线移动，`p.grip` 的参数是两指间距。`p.hold` 的单位为秒。`paths.json` 里带 `track` 的动作可以和接下来的手部轨迹同步，其他动作完成后会留出观察时间。`result.json` 的 `views` 记录每次观察的启动帧和名称。

- [显示器插电](../tasks/definitions/connect_monitor_power.py)先夹起线头，同步低头寻找电源口。进给时移到侧面让开手腕，最后对准、插入和释放都看着同一个插口。
- [拔风扇插头](../tasks/definitions/unplug_fan.py)越过边柜后沿，沿电线找到沙发背后搁板上的风扇插头。换到对侧观察拔出过程，确认收音机的插头还在原位。
- [插 U 盘](../tasks/definitions/insert_usb.py)绕到桌面机箱背后，查看三个 USB-A 插口的编号。移到机箱侧面同时跟看接头和目标插口。松开夹爪时复查插入深度。若接头回弹且仍与插口对齐，重新夹住并沿插口轴线补推。
- [给帆船画打光](../tasks/definitions/aim_spotlight.py)抬头找出独立支架上的帆船画，低头调灯，松手后再看光斑。
- [清理卡纸](../tasks/definitions/clear_printer_jam.py)先开盖，再从辊侧看黄色底纸。保持侧视直到平抽完成，抬起后跟随纸叠移向废纸盘。
- [找遥控器](../tasks/definitions/recover_remote.py)从音响脚间看清遥控器，从旁边下钩，拉出时抬头跟看。
- [取茶](../tasks/definitions/serve_tea_tin.py)读抽屉面板上的固定名牌，再随开抽屉的动作抬高视点，按格取出无字罐。
- [穿销](../tasks/definitions/fit_clevis_pin.py)先看夹具和滑块。沿销轴看时，初始孔内全暗。移动橙色手柄，观察亮弧。导光芯比销细，露出完整的亮圆时仍可能偏心。将滑块的孔对准亮圆，再用蓝色手柄推进定位销。
- [表面检查](../tasks/definitions/mark_surface_defect.py)从初始画面可见的桌灯开始，横移镜头，让窄条倒影依次扫过三块样片。所有布局都看完三块，再取标记。
- [配平天平](../tasks/definitions/balance_scale.py)先看左盘两枚砝码的顶面刻字，再正视红针、半度刻线和游码尺。专家脚本用两枚砝码的标称质量之和确定第一次推移的刻度，松手后按横梁偏角微调。
- [积木搭建](../tasks/definitions/build_card_house.py)靠近图卡并偏头避开反光。按图搭下面两块和上层两块，移动镜头避让当前工作臂。最后旋转屋顶对好烟囱，从正面复核两层。
- [方向章](../tasks/definitions/stamp_carton.py)逐面查看箱壁，见到 OPEN 后用章顶箭头定向。方柄允许从两对相对的平面中选择抓取方向。
- [骨牌链](../tasks/definitions/complete_domino_chain.py)从正面看横排的两个窗口。左窗读近端点数，右窗读远端点数。抬高视点比较两座牌架上的六张牌，再夹起其中一张按要求的方向翻平放入缺口。
- [调齐双屏](../tasks/definitions/align_dual_monitors.py)先看正面高差，侧移看两条内沿和远端屏角。右手调好支架后，镜头退回正面。
- [整理洗碗机](../tasks/definitions/clear_spray_arm.py)先从拉出的上篮下方检查哪片刮刀挡住喷臂，再移回篮口定位握柄。只把挡住喷臂的刮刀移到空端槽，推回上篮，再轻拨喷臂检查转动。
- [挂画](../tasks/definitions/hang_picture.py)从画框上方同时看两处背挂和墙钩。双手夹实画框两侧的凸起把手，越过钩尖后下放，再退到正面。
- [垫稳增高架](../tasks/definitions/steady_monitor_riser.py)观察轻压和松开时的脚垫间隙、水平仪滚珠的位置。垫稳后再检查架面倾角、滚珠回中与楔垫承重。
- [拍作业](../tasks/definitions/photograph_homework.py)俯看手机上的实时取景框，夹住纸板的夹子调整位置及角度。对好四边后按快门，在屏幕上复查缩略图。

每次控制步由 `TaskEnv` 调用任务的 `evaluate()` 更新判据。[基类](../tasks/core/base_task.py)的 `check_success()` 只读最近结果，多次查询不会改变保压或放稳时长。成功状态以提交时为准，脚本可在保持成功后撤手。模型端使用 `None` 提交，无法访问示范脚本、物体真值和中间判定。

## 怎样看视频

在输出目录本地打开 `index.html`。可按核心任务、补充任务或线索类型筛选。选择任务后可切换单路和四视角，在初始状态、线索、操作和最终状态之间跳转。四视角与单路共享时间轴。选择“对照原帧”可以并排检查初始画面和线索画面，或切换至操作和完成画面。六项交互任务默认并排显示两个试探时刻，可比较潮湿和干燥的木签、薄板边沿是否错开、轮架是否转向等。点图可查看原分辨率的 PNG。连播按当前筛选顺序前进。浏览器不支持 H.264 时可制作 VP9 副本，也可以直接用本地播放器看 MP4。

| 文件 | 内容和用途 |
| --- | --- |
| `<任务>.mp4` | 640 × 480 的头部相机连续原速画面，默认 50 帧/秒，H.264 |
| `multiview/<任务>.mp4` | 1280 × 960。左上为同一头部帧，右上为固定旁观相机，左下和右下为左右腕部相机 |
| `instruction.yaml` | 任务名到该段录像实际英文指令的映射，包含这一轮的端口编号、目标分钟数或容量 |
| `episodes/<任务>/result.json` | 实际指令、布局、场景、动作阶段、帧数和环境返回的完整判分结果 |
| `episodes/<任务>/actions.npy` | 逐步发送的三臂目标，N × 20 |
| `episodes/<任务>/trace.npz` | 每个视频帧对应一组实测关节状态 `state` 和一个 4 × 4 的镜头到世界齐次变换 `world_from_lens_usd`，平移单位为米 |
| `initial.png`、`cue.png`、`action.png`、`outcome.png`、`frames.json` | 位于各自的 `episodes/<任务>/` 下。按清单从主视角或四视角 MP4 解码四个时刻，记录来源、SHA-256 和起算于 0 的帧号 |
| `episodes/photograph_homework/phone.mp4`、`phone_*.png` | 手机镜头的 900 × 1200 同步取景录像及三张原图。初始、纸张摆正和按快门时的帧号见 `result.json` 的 `phone_frames`。独立手机录像只供复核。策略可以从自己的相机中看见手机屏幕，不会获得手机传感器的原始数据 |
| `highlights.mp4`、`highlights.json` | 每项 4.4 秒的原速片段和两张静帧。JSON 标出片段对应的源文件及首尾帧号，包含这两帧 |
| `collections/head.mp4`、`four.mp4` | 逐段原样串接，章节名是任务名，可选加载同目录的 `tasks.srt` 中文提示字幕 |
| `objects/index.html`、`objects/catalog.json` | 可选的物体检视页，按影片顺序列出物体描述、刚体质量、材质、接触参数和贴图 |
| `materials/index.html`、`materials/samples.json` | 可选的共享材质样片，比较同一照明下的表面反射、纹理、透光与估计接触参数 |
| `index.md` | 由检查脚本写出的 Markdown 目录。包含影片链接、线索原帧、种子、镜头停留时长和重放结果 |
| `results.json`、`verification.json` | 全部条目的目录信息与逐段文件、姿态检查报告 |

右上旁观相机仅由[录制器](../test/demos/record.py)创建，不接入模型观测。两个 MP4 直接从同一组 RGB 数组编码，采用 `libx264`、CRF 15 和 `yuv420p`，没有剪切、旋转、补帧或事后调整曝光。压缩会造成细小像素差异。网页中的关键帧默认取自主视角。[清单](../test/demos/catalog.yaml)的 `panels` 可以为指定时刻选择左腕、右腕或旁观相机。程序在同一帧号从四视角视频取出完整的 640 × 480 画面，显示相机名称，并在验收时逐像素比对。速览和打印图册用于导航，逐帧审查请打开完整影片。

### 逐帧观察头部相机

展开“相机运动”可查看镜头到初始光心的直线距离以及画面侧倾。拖动曲线上的时间线，或选中它后按方向键，可在对应帧暂停。直线距离变小表示镜头更接近初始位置，不能据此判断观察方向。结合画面和侧倾曲线才能看出镜头是否仍对着目标。两条曲线都来自实际位姿，图中精度为 0.1 mm 和 0.01°。任务详情中的相机行程另按相邻帧之间的距离累加。

## 复现一条或全部轨迹

按[评测环境说明](evaluation.md)配置依赖，安装带 `libx264` 的 FFmpeg 和 `ffprobe`。以下命令从仓库根目录执行。`GPU` 填写本机已分配的物理卡号。`test/headless.sh` 配置适合无显示器容器的 Vulkan 和 CUDA 环境。示例先录制一个任务，再补齐其余任务。

```bash
out="$PWD/test/results/demos"
GPU=6 bash test/headless.sh -m test.demos.runner "$out" insert_usb
GPU=6 bash test/headless.sh -m test.demos.runner "$out" all --resume
bash scripts/usd_python.sh -m test.demos.gallery "$out"
bash scripts/usd_python.sh -m test.demos.verify "$out"
```

在显存有限的机器上，可分多批运行，命令行列出本批的任务名。进程中的每项任务都会重新创建场景。录制失败的临时目录保留在输出位置，便于排查。已经发布的条目默认不会被覆盖。`--resume` 检查文件、种子和相机轨迹后跳过完整条目。修改场景、动作或材质后要换一个空输出目录，避免复用旧视频。

录制默认使用 50 帧/秒。快速预览可给 `test.demos.runner` 加 `--video-fps 25`。同一图册中的所有录像需要使用相同帧率。`--resume` 会检查帧率和抗锯齿设置。DLAA 和 DLSS 的选择见[相机与场景说明](scenes.md)。

[演示清单](../test/demos/catalog.yaml)指定每个任务用于录制的布局和两个中间时刻。清单按动作阶段和相对动作步数定位，说明文字对应所选布局。演示统一使用 `clean` 场景。常规桌面为白橡木矩形桌，部分任务使用独立安装台，保留地面和设备前方的空间。光照跟随任务约束，积木图卡使用偏轴圆灯。

### 指定布局

例如，单独录制方向章的第 8 号布局，检查两路视频，并在新环境中重放保存的关节指令。

```bash
GPU=6 bash test/headless.sh -m test.demos.runner "$out" stamp_carton --seed 8
bash scripts/usd_python.sh -m test.demos.check "$out/takes/stamp_carton/8" --seed 8
GPU=6 bash test/headless.sh -m test.demos.replay "$out" stamp_carton --seed 8
```

录制、重放和生成 WebM 时，任务名可以换成 `core` 来处理 13 个代表任务。使用 `core --mode probe --all-layouts` 可检查保留的 87 个核心集样例。这里的 `--seed` 直接指定一个任务的布局。复查开发阶段的实验种子 0、1、2 时，先用 [开发抽样工具](../test/guide.md) `python -m test.layouts 任务名 --seed 0` 查看各轮布局，再把某一轮的布局编号交给演示程序。完整图册使用 `all`。

如果只看核心集，在单独目录中生成 `--suite core` 图册。速览、合辑和检查程序按图册中记录的任务集核对顺序和完整性。

```bash
core_out="$PWD/test/results/core"
GPU=6 bash test/headless.sh -m test.demos.runner "$core_out" core
GPU=6 bash test/headless.sh -m test.demos.replay "$core_out" core
bash scripts/usd_python.sh -m test.demos.gallery "$core_out" --suite core
bash scripts/usd_python.sh -m test.demos.verify "$core_out"
```

### 单独复查场景操作和主动探测

录制、重放、生成 WebM 和图册都能用 `probes` 选择六项交互任务。它按任务配置中的 `cue.kind` 筛选，保留演示清单顺序。`--mode probe` 则控制是否仅跑物理排练。录制以下六个回合时，模型看到的相机与原有任务相同。播放器默认打开四视角，便于比较两只手的观察。

```bash
probe_out="$PWD/test/results/active_probes"
GPU=6 bash test/headless.sh -m test.demos.runner "$probe_out" probes --check-contacts --resume
GPU=6 bash test/headless.sh -m test.demos.replay "$probe_out" probes
bash scripts/usd_python.sh -m test.demos.compat "$probe_out" probes
bash scripts/usd_python.sh -m test.demos.gallery "$probe_out" --suite probes
bash scripts/usd_python.sh -m test.demos.verify "$probe_out"
bash scripts/usd_python.sh -m test.demos.gallery "$probe_out" --suite probes
```

### 单独保存非默认演示

显式选择 `--seed` 或 `--all-layouts` 时，每段录像写入 `takes/<任务>/<种子>/`。其中有 `head.mp4`、`four.mp4`、阶段原帧、动作、实测轨迹和判分结果，重放后会增加 `replay.json`。这些录像与图册分开保存，避免把图册布局的线索说明套到其他布局上。`--resume` 会按任务和种子检查已有录像。批量运行可以把上面的 `--seed 7` 换成 `--all-layouts`，检查单段录像时仍需指定对应种子。

### 用同一条指令对照两种布局

先用默认示例，再用 `--seed` 录制对照。下表数值是布局编号。两次采用同一条任务指令和同一室内环境，物体起点也可能随布局改变。适合检查换位后是否还能读到线索、操作是否跟着改变。若要估计主动观察的收益，应在**同一布局**对照主动和固定相机。

| 任务 | 默认 / 对照 | 可观察的差别 |
| --- | --- | --- |
| `connect_monitor_power` | 1 / 3 | 青绿色机身与指令相同，电源口从 Socket1 换到 Socket2。两次线头都在同一档位 |
| `clear_spray_arm` | 2 / 3 | 握柄位置与空槽相同，篮下挡住喷臂的刮刀换到另一个内槽 |
| `mark_surface_defect` | 2 / 1 | 划痕由第 1 块换到第 3 块，仍需看清三块表面的倒影 |
| `pack_spare_battery` | 13 / 7 | 满电电池从左槽换到右槽，盒子也换到另一侧 |
| `serve_tea_tin` | 0 / 1 | MINT 从左格换到右格，三只茶罐仍无文字 |
| `stamp_carton` | 1 / 24 | OPEN 从左面换到背面，印章的初始朝向也改变 |
| `complete_domino_chain` | 3377 / 210 | 需要的牌从 2、4 换到 3、4，手牌顺序也变化 |
| `align_dual_monitors` | 6 / 1 | 两屏的相对高低、前后关系和初始偏转方向都改变 |
| `steady_monitor_riser` | 3 / 2 | 短脚都短 8 mm，位置从右后换到右前 |
| `photograph_homework` | 0 / 15 | 纸板向相反方向倾斜，手机和纸板位置也改变 |
| `water_basil` | 9 / 0 | 左边的木签都潮湿，第二支木签决定是否需要浇水 |
| `select_acrylic_sheet` | 0 / 1 | 总厚度相同，整块板左右互换 |
| `inspect_casters` | 0 / 2 | 近排转向卡住，或近排都正常、远排轮轴卡住 |
| `separate_hangers` | 0 / 3 | 试提时都带起另一只，横向移动后只有一种状态还钩在一起 |
| `find_album` | 8 / 1 | 中间打开时读到的艺人不同，向前回拨或向后翻 |
| `load_device_stands` | 0 / 1 | 开始都试放右支架，松手时的后仰幅度决定要不要换边 |

插 U 盘、定时和调容还会改变指令中的目标。调音的目标写在场景里的提示卡上。导出时应保存该轮的 `result.json` 中已经展开的 `instruction` 字段。

### 快速检查物理动作

用 `--mode probe` 跑物理动作，或用 `--mode sample` 保留动作阶段的相机画面。两种排练模式都可以测试未登记的新布局，或按[开发种子表](../test/layouts/seeds.yaml)遍历全部开发样例。正式录制使用已登记的开发样例。每次运行创建独立目录。`--log-phases` 会输出物体真值，日志需要与模型隔离。

```bash
GPU=6 bash test/headless.sh -m test.demos.runner "$out/probes" fit_clevis_pin --mode sample --seed 0
GPU=6 bash test/headless.sh -m test.demos.runner "$out/probes" balance_scale stamp_carton --mode probe --all-layouts
GPU=6 bash test/headless.sh -m test.demos.runner "$out/interaction" probes --mode probe --all-layouts --check-contacts
GPU=6 bash test/headless.sh -m test.demos.runner "$out/probes" all --mode probe --all-layouts --check-contacts
```

`--check-contacts` 在动作执行期间订阅 PhysX 接触报告。两侧夹指可接触任务物体，同一只夹爪也可合拢。若腕部、臂杆或相机臂发生受力接触，夹指碰到桌面、两臂互撞，或整段动作都没有夹指接触任务物体，检查会报错。只有位于接触预测范围内但未产生冲量的近邻不会触发。检查只用于示范，不改变判分。

`result.json` 的 `arm_contacts` 按接触双方列出合计接触点冲量大小除以物理步长得到的峰值力、对应的动作索引和最大受力接触深度。峰值力的单位为 N，深度单位为 mm。力和深度的极值可能出现在不同的物理步。检查不会自动判断应有的握力、夹持是否稳固或物体之间的承重，这些还需结合各题的物理判据和独立夹具测试核对。

[同位置对照](../test/physics/check_probe_pairs.py)固定初始摆放，分别改变承重铰链、卡滞轴承、箱内 CD 的封面、埋在土里的木签状态或两份板材的内部结构。程序先执行专家策略，再在新条件下完整重放原先的电机指令，最后让专家在同一新条件下重新判断。比较三次落稳后的物体位姿，核对重放指令逐点相同，并检查两段成功轨迹从哪一步出现差异。板材的比较对齐左右两份料各自的上半层和下半层。可在命令末尾只列要复查的任务名。

```bash
GPU=6 bash test/headless.sh -m test.physics.check_probe_pairs
```

### 固定相机臂复查手部试探

用下面的命令各跑一次六项交互任务。环境和模型评测一样忽略相机臂的目标关节角，双腕相机仍随手移动。每个动作边界都记录头部镜头的实际位姿。相对最后一帧，任意一次位置偏差超过 0.1 mm 或朝向偏差超过 0.05° 就报错。结果保存在 `result.json` 的 `fixed_camera` 字段。

```bash
GPU=6 bash test/headless.sh -m test.demos.runner "$out/fixed" probes --mode sample --fixed-camera --check-contacts
```

按 `phases` 中的动作编号查看 `frames/` 下的图片。以第 131 步为例，`0131.png`、`0131_left.png`、`0131_right.png` 分别来自头部、左腕和右腕。若只想检查动作和镜头位姿，可改用 `--mode probe` 省去存图。两种方式都使用专家脚本，不能据此推断模型在固定镜头下也能判断正确。

### 生成图册和合辑

如需兼容不带 H.264 解码器的浏览器，安装带 `libvpx-vp9` 的 FFmpeg。下列命令会补充 WebM 副本，并可选生成带章节的 1600 × 900 速览。`font` 指向支持简体中文的本地字体。只录制一部分任务时运行 `gallery` 加 `--partial`，可省略全册速览和全量检查。

```bash
bash scripts/usd_python.sh -m test.demos.compat "$out"
bash scripts/usd_python.sh -m test.demos.gallery "$out"
bash scripts/usd_python.sh -m test.demos.compilation "$out"
bash scripts/usd_python.sh -m test.demos.highlights "$out" --font "$font" --webm
bash scripts/usd_python.sh -m test.demos.gallery "$out"
bash scripts/usd_python.sh -m test.demos.verify "$out"
```

如果还要给每部影片添加“本题物体与贴图”入口，可以在全册影片的四帧预览都生成后执行以下两条命令。物体页使用视频里的线索帧，点击图片即可回到相应任务。这里的贴图和物体属性是离线审查材料，换了资产需要重新导出。

```bash
bash scripts/usd_python.sh -m test.gallery.object_gallery "$out/objects" --videos
bash scripts/usd_python.sh -m test.demos.gallery "$out"
```

要对照桌面、地板、室内涂层等 62 种共享材质，可在装配车间的固定光照下单独渲染样片。样片使用固定的自由机位。球面用来检查反射，平板用来查看纹理。下方组合值按两种材质都采用平均模式估算。它们的适用范围见[材质说明](materials.md)。

```bash
GPU=6 bash test/headless.sh -m test.gallery.render_material_samples "$out/materials"
bash scripts/usd_python.sh -m test.demos.gallery "$out"
```

[完整合辑](../test/demos/compilation.py)使用 FFmpeg 直接复制视频流，检查每段的起止帧与章节，并逐帧对比合辑和原视频的解码像素哈希。`collections/chapters.json` 给出以毫秒为单位的时间表，结束时刻不含在该章节内。检查完成后重跑 `gallery` 可以在页脚加入检查报告的入口。在浏览器中打印页面可另存四帧图册，文件名用 `overview.pdf`。

## 动作和时间对齐

[操作脚本](../test/demos/driver.py)通过与模型相同的 `TaskEnv.step` 发送三臂绝对目标。根据[装配后的 cuRobo 运动链](../test/demos/kinematics.py)，用 NumPy 与 SciPy 计算正运动学、雅可比和局部逆解，沿关节或末端路径插值。这里没有调用 MotionGen。示范中的拾取、插入、滑动、旋转与释放通过关节驱动和仿真接触完成。脚本不能直接搬动物体。动作结束后由环境判分，沿用任务自己的几何、接触、次序和稳定时间要求。

每个动作包含 10 个 4 ms 物理步，指令和评测观测固定为 25 Hz。默认录像在第 5 步和第 10 步各拍摄一帧。中间帧取自真实仿真状态，仅供录制使用。启用 DLAA 或 DLSS 时，50 帧/秒的录制会在同一姿态额外渲染一次来减轻拖影，只写入最后一次采样。25 帧/秒的录制只拍每个动作的末帧。FFmpeg 使用固定的仿真时间间隔写入视频，渲染耗时只影响生成录像的等待时间。

第 0 帧是初始化落稳后的观测。令 `s = fps / 25`，则 N 步有 `N × s + 1` 帧，播放时长比仿真动作时长多一帧。动作 `actions[i]` 把状态 `state[i*s]` 推进到 `state[(i+1)*s]`，对应时刻 `(i+1)/25` 秒。取 `state[::s]` 即可和普通环境的观测对齐。`result.json` 中的 `phases` 和 `views` 用动作步号，`phone_frames` 和 `frames.json` 用视频帧号。状态与目标向量采用相同列序。

| 切片或下标 | 内容 | 单位 |
| --- | --- | --- |
| `0:6`、`6` | 左臂关节、左夹爪开度 | 弧度、0 闭合到 1 全开 |
| `7:13`、`13` | 右臂关节、右夹爪开度 | 弧度、0 闭合到 1 全开 |
| `14:20` | 相机臂关节 | 弧度 |

[相机路径](../test/demos/paths.json)由仿真相机臂的六个关节角描述。[执行器](../test/demos/views.py)用保形分段三次插值和缓入缓出控制起停，在动作阶段触发新的观察方向。任务若定义了 `camera_offsets(seed)`，先按装置的实际偏移平移对应的镜头停留位置，通过逆解修正相机关节，并在相邻停留点间连续过渡。插 U 盘前先绕到机箱背面查看三个槽位，随后移到侧面跟看接头，给左腕留出空间。检查量具时正视刻度面以减小视差，检查图卡时移出灯具的镜面反射区域。局部遮挡可通过同步腕部和旁观画面核对。

## 用录制动作在普通环境中重放

可以单独加载 `actions.npy`，在新建的 `TaskEnv` 中尝试重复一次执行。命令按记录的布局和场景重置，只创建评测使用的三路相机。省略任务名会重放全部任务。

```bash
GPU=6 bash test/headless.sh -m test.demos.replay "$out" insert_usb build_card_house
```

重放后再执行 `test.demos.verify` 汇总各任务的结果，最后重跑 `test.demos.gallery`，即可在播放器中打开重放详情。

[重放程序](../test/demos/replay.py)依次原样提交保存的命令，执行中不使用录制时的状态、关键帧或物体位姿来修正动作。提交后才将测得的关节状态与每个动作结束时的录制轨迹比较。`replay/<任务>.json` 记录动作文件 SHA-256、重放步数、最终判据、最大关节角差和夹爪开度差。接触可能对数值误差敏感，应同时查看成功标志和各项物理指标。汇总报告中的 `identical_metrics` 比较两次仿真的全部任务指标，要求数值完全相同。重放成功和逐项相同分别统计。重放已知动作只用于复现指定回合。

## 文件和运动检查

镜头使用 USD 坐标，局部 +X 向右，+Y 向上，−Z 指向视线前方。若 R 是镜头到世界的旋转矩阵，侧倾按 `atan2(R[2,0], R[2,1])` 计算。相机向下看属于俯仰运动，侧倾检查关注画面左右是否倾斜。正上方垂直俯视时水平参考退化，录制路径保留向上的投影。

[录制检查](../test/demos/check.py)逐段核对判分、帧数、时间戳、关节状态、相机位姿与路径长度，还会用当前相机路径与录制时的动作阶段重建每一步的相机指令，防止误用其他版本的影片。所有录制路径要求侧倾不超过 8°，相邻帧旋转速率不超过 75°/s，即 50 帧/秒时每帧不超过 1.5°。相机臂和操作臂的目标跟踪误差分别检查 0.01 和 0.04 弧度。夹爪会受物体接触阻挡，开度不采用此阈值。这些是演示质量检查，独立于任务成功判据和模型可用的相机范围。

报告里每个任务的 `final_view` 描述镜头最后的停留。展开播放器下方的“相机运动”，点“末段停留”可以跳到这一段的起点。以提交帧为参照，从结尾向前找到位置相差不超过 0.1 mm、旋转相差不超过 0.05° 的连续区间。`first_frame` 是区间首帧，`duration_s` 是首帧到提交帧的仿真时间差。这个统计只说明镜头的位置和朝向。手臂仍可能短暂遮挡目标，例如夹爪伸进盒中时。

[整册检查](../test/demos/verify.py)再将每个解码的头部画面与四视角左上角对应帧比较，检查封装时间、预览图、目录和可选 WebM。拍作业另核对手机录像的时间戳、快门帧和三张原图，报告中的 `phone_psnr_db` 记录原图与相应解码帧的峰值信噪比。PSNR 仅用于发现错帧或拼接错误。是否能看清线索、观察姿态是否自然仍需结合画面判断。

### 复查刻度、通孔和背板视角

从仓库根目录执行[观察视角检查](../test/checks/check_reading_views.py)。传入整册目录会检查已录制的天平、定容量具、穿销、USB 和计时器，包括 `takes` 中的额外布局。也可以只传入其中一个回合目录。

```bash
bash scripts/usd_python.sh -m test.checks.check_reading_views "$out" > "$out/reading_views.csv"
bash scripts/usd_python.sh -m test.checks.check_reading_views "$out/episodes/set_timer_dial"
```

每行对应一次停留。到达目标关节位置的指令执行完后，从这一帧起连续检查到下一次移动前，首尾帧都计入。计时器的初读和复核分开记录。量具根据当轮指令和零位选取 40、50 或 60 mL 目标刻线。USB 取夹持前观察整块背板的停留。

检查根据装配时的固定基准和录像中逐帧实测的镜头位姿计算。目标到镜头的连线与面法线或孔轴的夹角是 `max_ray_deg` 所统计的量，能反映斜看读数点产生的视差。`max_axis_deg` 检查镜头光轴方向，`max_offset_px` 给出目标投影离画面中心的像素距离。三列分别取停留期间的最大值。天平、量具、穿销和计时器分别检查视线与光轴的偏角。

机箱底脚直接落在桌面，镜头绕到背板一侧观察。三个槽位的边框和编号须在同一帧内完整可见，每个插口到镜头的连线与开口法线的夹角都小于 45°，编号高度至少 20 像素。插口投影的两条长边都应至少长 64 像素，两边垂直间距至少 24 像素。对应的最小值记在 `min_mouth_width_px` 和 `min_mouth_height_px` 两列。几何检查不判断手指是否短暂挡住目标，也不参与回合判分。
