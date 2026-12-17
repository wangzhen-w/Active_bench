# 录制和检查任务演示

每个任务选取一个已注册的布局，在固定场景下从重置后的第一帧录到提交。24 段演示用于审查线索、相机运动、抓取接触与完成状态。演示脚本知晓布局，可以查询仿真物体位姿。它们与[正式评测](evaluation.md)中的模型分开运行。演示通过，只能说明这些具体布局上出现过满足判据的执行轨迹，不能据此估算 VLA 成功率、主动相机收益或其余布局的可解率。

## 怎样看视频

在输出目录本地打开 `index.html`。选择任务后可切换单路和四视角，在初始状态、线索、操作和最终状态之间跳转。四视角与单路共享时间轴。选择“对照原帧”可以并排检查初始画面和线索画面，或切换至操作和完成画面。点图可查看原分辨率的 PNG。连播按当前筛选顺序前进。浏览器不支持 H.264 时可制作 VP9 副本，也可以直接用本地播放器看 MP4。

| 文件 | 内容和用途 |
| --- | --- |
| `<任务>.mp4` | 640 × 480 的头部相机连续原速画面，25 帧/秒，H.264 |
| `multiview/<任务>.mp4` | 1280 × 960。左上为同一头部帧，右上为固定旁观相机，左下和右下为左右腕部相机 |
| `episodes/<任务>/result.json` | 实际指令、布局、场景、动作阶段、帧数和环境返回的完整判分结果 |
| `episodes/<任务>/actions.npy` | 逐步发送的三臂目标，N × 20 |
| `episodes/<任务>/trace.npz` | `state` 保存 N+1 帧的实测关节状态，`world_from_lens_usd` 保存镜头到世界的 4 × 4 齐次变换，平移单位为米 |
| `episodes/<任务>/*.png`、`frames.json` | 从单路 MP4 解码得到四个时刻。记录源文件 SHA-256 和起算于 0 的帧号 |
| `highlights.mp4`、`highlights.json` | 每项 4.4 秒的原速片段和两张静帧。JSON 标出片段对应的源文件及首尾帧号，包含这两帧 |
| `collections/head.mp4`、`four.mp4` | 逐段原样串接，章节名是任务名，可选加载同目录的 `tasks.srt` 中文提示字幕 |
| `objects/index.html`、`objects/catalog.json` | 可选的物体检视页，按影片顺序列出物体描述、刚体质量、材质、接触参数和贴图 |
| `materials/index.html`、`materials/samples.json` | 可选的共享材质样片，比较同一照明下的表面反射、纹理、透光与估计接触参数 |
| `index.md` | 由检查脚本写出的 Markdown 目录。包含影片链接、线索原帧、种子、镜头停留时长和重放结果 |
| `results.json`、`verification.json` | 全部条目的目录信息与逐段文件、姿态检查报告 |

右上旁观相机仅由[录制器](../test/demos/record.py)创建，不接入模型观测。两个 MP4 直接从同一组 RGB 数组编码，采用 `libx264`、CRF 15 和 `yuv420p`，没有剪切、旋转、补帧或事后调整曝光。压缩会造成细小像素差异。网页中的关键帧来自解码后的单路视频。速览和打印图册用于导航，逐帧审查请打开完整影片。

### 逐帧观察头部相机

展开“相机运动”可查看镜头到初始光心的直线距离以及画面侧倾。拖动曲线上的时间线，或选中它后按方向键，可在对应帧暂停。直线距离变小表示镜头更接近初始位置，不能据此判断观察方向。结合画面和侧倾曲线才能看出镜头是否仍对着目标。两条曲线都来自实际位姿，图中精度为 0.1 mm 和 0.01°。任务详情中的相机行程另按相邻帧之间的距离累加。

## 复现一条或全部轨迹

按[评测环境说明](evaluation.md)配置依赖，安装带 `libx264` 的 FFmpeg 和 `ffprobe`。以下命令从仓库根目录执行。`GPU` 填写本机已分配的物理卡号。`test/headless.sh` 配置适合无显示器容器的 Vulkan 和 CUDA 环境。示例先录制一个任务，再补齐其余任务。

```bash
out="$PWD/test/results/demos"
GPU=6 bash test/headless.sh -m test.demos.runner "$out" insert_usb
GPU=6 bash test/headless.sh -m test.demos.runner "$out" all --resume
.venv/bin/python -B -m test.demos.gallery "$out"
.venv/bin/python -B -m test.demos.verify "$out"
```

在显存有限的机器上，可分多批运行，命令行列出本批的任务名。进程中的每项任务都会重新创建场景。录制失败的临时目录保留在输出位置，便于排查。已经发布的条目默认不会被覆盖。`--resume` 检查文件、种子和相机轨迹后跳过完整条目。修改场景、动作或材质后要换一个空输出目录，避免复用旧视频。

[演示清单](../test/demos/catalog.yaml)为每个任务指定布局种子、场景和两个中间时刻。`scene: null` 使用 `clean`，整数选择 `random` 模式对应的场景种子。清单的中间时刻写作“动作阶段、相对帧偏移、说明”，以本次执行的阶段记录定位。开发动作时可使用 `--mode probe` 跳过初始化之后的渲染，或使用 `--mode sample` 仅在阶段端点采样图片。两者只保存调试资料。`--log-phases` 会输出含物体真值的诊断，请将日志与模型隔离。

如需兼容不带 H.264 解码器的浏览器，安装带 `libvpx-vp9` 的 FFmpeg。下列命令会补充 WebM 副本，并可选生成带章节的 1600 × 900 速览。`font` 指向支持简体中文的本地字体。只录制一部分任务时运行 `gallery` 加 `--partial`，可省略全册速览和全量检查。

```bash
.venv/bin/python -B -m test.demos.compat "$out"
.venv/bin/python -B -m test.demos.gallery "$out"
.venv/bin/python -B -m test.demos.compilation "$out"
.venv/bin/python -B -m test.demos.highlights "$out" --font "$font" --webm
.venv/bin/python -B -m test.demos.gallery "$out"
.venv/bin/python -B -m test.demos.verify "$out"
```

如果还要给每部影片添加“本题物体与贴图”入口，可以在全册影片的四帧预览都生成后执行以下两条命令。物体页使用视频里的线索帧，点击图片即可回到相应任务。这里的贴图和物体属性是离线审查材料，换了资产需要重新导出。

```bash
bash scripts/usd_python.sh -m test.object_gallery "$out/objects" --videos
.venv/bin/python -B -m test.demos.gallery "$out"
```

要对照桌面、地板、室内涂层等 51 种共享材质，可在装配车间的固定光照下单独渲染样片。样片使用固定的自由机位。球面用来检查反射，平板用来查看纹理。下方组合值按两种材质都采用平均模式估算。它们的适用范围见[材质说明](materials.md)。

```bash
GPU=6 bash test/headless.sh -m test.render_material_samples "$out/materials"
.venv/bin/python -B -m test.demos.gallery "$out"
```

[完整合辑](../test/demos/compilation.py)使用 FFmpeg 直接复制视频流，检查每段的起止帧与章节，并逐帧对比合辑和原视频的解码像素哈希。`collections/chapters.json` 给出以毫秒为单位的时间表，结束时刻不含在该章节内。检查完成后重跑 `gallery` 可以在页脚加入检查报告的入口。在浏览器中打印页面可另存四帧图册，文件名用 `overview.pdf`。

## 动作和时间对齐

[操作脚本](../test/demos/driver.py)通过与模型相同的 `TaskEnv.step` 发送三臂绝对目标。根据[装配后的 cuRobo 运动链](../test/demos/kinematics.py)，用 NumPy 与 SciPy 计算正运动学、雅可比和局部逆解，沿关节或末端路径插值。这里没有调用 MotionGen。示范中的拾取、插入、滑动、旋转与释放通过关节驱动和仿真接触完成。脚本不能直接搬动物体。动作结束后由环境判分，沿用任务自己的几何、接触、次序和稳定时间要求。

每步包含 10 个 4 ms 物理步。第 0 帧是初始化落稳后的观测。动作 `actions[i]` 把状态 `state[i]` 推进到 `state[i+1]`，对应视频时刻 `(i+1) / 25` 秒。N 步共 N+1 帧，文件播放时长比仿真动作时长多 40 ms。状态与目标向量采用相同列序。

| 切片或下标 | 内容 | 单位 |
| --- | --- | --- |
| `0:6`、`6` | 左臂关节、左夹爪开度 | 弧度、0 闭合到 1 全开 |
| `7:13`、`13` | 右臂关节、右夹爪开度 | 弧度、0 闭合到 1 全开 |
| `14:20` | 相机臂关节 | 弧度 |

[相机路径](../test/demos/paths.json)由仿真相机臂的六个关节角描述。[执行器](../test/demos/views.py)用保形分段三次插值和缓入缓出控制起停，在动作阶段触发新的观察方向。接近机箱时沿侧面移动，接口清楚后一直保持到撤手。检查量具时降低镜头以控制视差，检查图卡时移出灯具的镜面反射区域。局部遮挡可通过同步腕部和旁观画面核对。

## 用录制动作在普通环境中重放

可以单独加载 `actions.npy`，在新建的 `TaskEnv` 中尝试重复一次执行。命令按记录的布局和场景重置，只创建评测使用的三路相机。省略任务名会重放全部任务。

```bash
GPU=6 bash test/headless.sh -m test.demos.replay "$out" insert_usb build_card_house
```

重放后再执行 `test.demos.verify` 汇总各任务的结果，最后重跑 `test.demos.gallery`，即可在播放器中打开重放详情。

[重放程序](../test/demos/replay.py)依次原样提交保存的命令，执行中不使用录制时的状态、关键帧或物体位姿来修正动作。提交后才将测得的关节状态和录制轨迹逐帧比较。`replay/<任务>.json` 记录动作文件 SHA-256、重放步数、最终判据、最大关节角差和夹爪开度差。接触可能对数值误差敏感，应同时查看成功标志和各项物理指标。汇总报告中的 `identical_metrics` 比较两次仿真的全部任务指标，要求数值完全相同。重放成功和逐项相同分别统计。重放已知动作只用于复现指定回合。

## 文件和运动检查

镜头使用 USD 坐标，局部 +X 向右，+Y 向上，−Z 指向视线前方。若 R 是镜头到世界的旋转矩阵，侧倾按 `atan2(R[2,0], R[2,1])` 计算。相机向下看属于俯仰运动，侧倾检查关注画面左右是否倾斜。正上方垂直俯视时水平参考退化，录制路径保留向上的投影。

[录制检查](../test/demos/check.py)逐段核对判分、帧数、时间戳、关节状态、相机位姿与路径长度，还会用当前相机路径与录制时的动作阶段重建每一步的相机指令，防止误用其他版本的影片。所有录制路径要求侧倾不超过 8°，相邻帧旋转不超过 3°。相机臂和操作臂的目标跟踪误差分别检查 0.01 和 0.04 弧度。夹爪会受物体接触阻挡，开度不采用此阈值。这些是演示质量检查，独立于任务成功判据和模型可用的相机范围。

报告里每个任务的 `final_view` 描述镜头最后的停留。展开播放器下方的“相机运动”，点“末段停留”可以跳到这一段的起点。以提交帧为参照，从结尾向前找到位置相差不超过 0.1 mm、旋转相差不超过 0.05° 的连续区间。`first_frame` 是区间首帧，`duration_s` 是首帧到提交帧的仿真时间差。这个统计只说明镜头的位置和朝向。手臂仍可能短暂遮挡目标，例如夹爪伸进盒中时。

[整册检查](../test/demos/verify.py)再将每个解码的头部画面与四视角左上角对应帧比较，检查封装时间、预览图、目录和可选 WebM。PSNR 仅用于发现错帧或拼接错误。是否能看清线索、观察姿态是否自然仍需结合画面判断。
