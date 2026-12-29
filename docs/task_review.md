# 主动感知任务评审

[正式任务](task_ideas.md)共 18 项，[开发样例](../test/layouts/seeds.yaml)共 114 个。样例用于复查操作分支。模型评测使用独立的[轮次计划](evaluation.md)，每项每个实验种子 50 轮。

## 逐项复查专家动作

先看初始视角缺了什么，再看专家停在哪里、哪一步需要持续跟踪，最后看松手后的结果。能偏头看清的地方无需贴近。小字、狭缝和同轴对准可以靠近，但应能指出退远后会丢失的细节。手腕短暂挡住目标时，还要核对腕相机、遮挡前的对准和撤手后的实物。专家使用仿真真值，成功只能说明这条动作可行。比较视角带来的收益需要做[主动和固定视角配对评测](active_perception.md)。

下表采用[演示目录](../test/demos/catalog.yaml)中的代表布局。镜头路程保留此前按 25 Hz 控制步累加光心位移的历史记录，仅适用于相应版本。新增或已更换操作的任务以观察决策和实物结果为准。

| 任务 | 布局 | 镜头路程（米）<br>原版 → 本轮 | 专家视角与动作 | 复查重点 |
| --- | ---: | ---: | --- | --- |
| [按图搭木屋](../tasks/definitions/build_card_house.py) | 2 | 2.211 → 0.390 | 轻微侧移避开图面高光，回到能同时看见散件与底板的角度搭建。 | 上下层左右顺序、烟囱方向和屋顶双侧承重。 |
| [标出划痕](../tasks/definitions/mark_surface_defect.py) | 2 | 1.017 | 横移让台灯的窄倒影扫过三块样片。 | 擦痕打断高光的位置与标记槽对应，不能靠固定颜色找答案。 |
| [装备用电池](../tasks/definitions/pack_spare_battery.py) | 13 | 0.134 | 短距离换角度避开电量窗反光，回看收纳槽极性条。 | 四格电池放入泡棉槽，触点方向正确。 |
| [抓娃娃](../tasks/definitions/play_claw_machine.py) | 0 | — | 正面判断左右，侧窗看进深，摇杆归中后压键。 | 换成同列另一排，抓到别的玩偶也算失败。 |
| [给显示器插电](../tasks/definitions/connect_monitor_power.py) | 1 | 0.572 → 0.528 | 从下方辨认黄色电源口，侧看带线接头的进给。 | 插口、插头在对准时能对应，线缆没有把接头拖出。 |
| [插 U 盘](../tasks/definitions/insert_usb.py) | 1 | 1.457 → 0.925 | 绕到背板，留出能同时读三个编号的距离。侧上方看进给，撤手后复查。 | 指定编号、插头方向与插入深度均正确。 |
| [拔下鼠标](../tasks/definitions/unplug_mouse.py) | 0 | — | 移到机背，轻拉鼠标查看哪个线弯发生变化。 | 键盘和摄像头插头若被拔下，插回也不能恢复成绩。 |
| [钩出遥控器](../tasks/definitions/recover_remote.py) | 1 | 0.882 → 0.847 | 看着手拿好钩子，再降到音响脚间观察缝隙，拉出时抬头。 | 让过遥控器侧边再钩住后缘，工具和遥控器分开放稳。 |
| [取出卡纸](../tasks/definitions/clear_printer_jam.py) | 0 | 0.998 | 开盖后侧看纸尾和胶辊，跟随纸折转到废纸盘。 | 选对脱离方向，整张落盘并合盖。 |
| [对孔穿销](../tasks/definitions/fit_clevis_pin.py) | 0 | 0.541 | 在滑块移动期间沿孔轴观察露出的亮弧。 | 看到整圆后还需同心，推销达到伸出量。 |
| [垫平台球桌](../tasks/definitions/level_pool_table.py) | 3 | — | 看红球滚动和受力后的脚隙，垫入楔块。 | 错垫对角脚有时看似稳定，台面仍会倾斜。 |
| [挂画](../tasks/definitions/hang_picture.py) | 0 | 1.169 → 0.684 | 起点看墙钩，越过画框看两处背挂。双手提起时跟随挂点。 | 双钩实际承重且画框水平。 |
| [调齐双屏](../tasks/definitions/align_dual_monitors.py) | 6 | 0.911 | 正面比高低，从侧边看前后错位和偏转。 | 两屏共面，调节时左屏不动。 |
| [拍清作业](../tasks/definitions/photograph_homework.py) | 0 | — | 先看纸夹和手，再从手机上方看实时取景。按快门后回看缩略图。 | 以曝光时的取景、纸面朝向和遮挡为准，按钮回弹。 |
| [标出内胎漏点](../tasks/definitions/mark_tube_leak.py) | 0 | — | 从气泡源跟踪橡胶回浮，用蜡笔点出漏点。 | 记号必须跟随内胎运动，不能靠涂满一圈得分。 |
| [找回小螺钉](../tasks/definitions/recover_screw.py) | 0 | — | 把手电放低，扫过工作垫，夹起小螺钉。 | 螺钉需要在碟内受到真实支撑，不能搭在碟沿。 |
| [圈出车门凹坑](../tasks/definitions/mark_door_dent.py) | 3 | — | 扫过灯纹，用红圈标记弯折中心。 | 松手后圈落在漆面上，凹坑应在圈内。 |
| [配平天平](../tasks/definitions/balance_scale.py) | 13 | — | 通过试移游码判断未知载荷。 | 护手膏罐在原位承重，红针在绿带内稳定。 |

可在同一布局上[固定相机臂初始姿态](demonstrations.md#对照固定和主动视角)并保留腕相机，与移动主相机的录像配对。两组是否存在成像差异、策略能否利用该差异，需要分开测量。

## 换视角后，哪一步会改变

| 现场问题 | 观察与判断 | 可以复查的物理结果 |
| --- | --- | --- |
| 怎样知道还差多少 | [天平](../tasks/definitions/balance_scale.py)的红针抵住限位时，试移游码并松手，按下一次偏角缩小搜索范围。 |
| 哪只脚需要加垫 | [台球桌](../tasks/definitions/level_pool_table.py)四脚中有一只短 5 或 8 mm。结合桌角受力时的间隙和红球滚动判断。 |
| 能否直接推入 | [穿销](../tasks/definitions/fit_clevis_pin.py)开始时滑块完全遮住通道。沿孔轴观察导光销，露出完整亮圆后还要检查滑块的孔与亮圆是否同心。 | 先使内孔对准，再推销。销需要实际穿过孔并达到伸出量。 |
| 插头接到哪里 | [显示器](../tasks/definitions/connect_monitor_power.py)有三款机身，每一款底边的黄色电源口都可能位于三个槽中的任何一个。[小机箱](../tasks/definitions/insert_usb.py)直接放在桌面，背面的三个 USB-A 插口各有编号。 | 前者要插稳带线接头，后者要检查指定口内的插入深度、偏移和角度。插入另一个可用口也会失败。 |
| 取景和成片是否一致 | [拍作业](../tasks/definitions/photograph_homework.py)从手机上方观察实时取景。抓住夹子转正纸板、居中，再按下遥控快门，回看缩略图。 | 取景和缩略图都来自手机镜头。快门按下时检查纸面的构图、遮挡和照明，手离开后按钮须回弹。灯留在原处。 |
| 抬起来能否挂牢 | [挂画](../tasks/definitions/hang_picture.py)要俯看背挂和墙钩的位置。画框两侧有实体凸把，双臂各夹住一侧。 | 放手后两个挂件都要落钩并承重，画框保持水平。 |
| 搭起来能否自己站住 | [按图搭木屋](../tasks/definitions/build_card_house.py)偏头看清反光图卡，决定两层墙块的顺序和烟囱方向。 | 松手后五件积木靠重力、接触和摩擦承托。另有[逐层载荷检查](../test/physics/check_card_house_physics.py)。 |
| 从哪一侧看 | [娃娃机](../tasks/definitions/play_claw_machine.py)从正面难以分辨吊爪与棕熊的进深，沿侧窗能看到两者的偏差。 |

## 给手和相机留出真实空间

双屏、挂画、车门检验和抓娃娃使用[独立安装台](scenes.md)，为落地设备保留空间。其余任务使用矩形桌。半环桌保留为可选资产。

- [抓娃娃](../tasks/definitions/play_claw_machine.py)的工作臂在机柜外接触摇杆和按钮。透过玻璃取景时，相机、腕部与窗框必须留出间隙。
- [检查划痕](../tasks/definitions/mark_surface_defect.py)的桌面检验灯在初始画面中可见。移动镜头让窄条高光依次扫过三块样片。擦痕只改变局部法线和粗糙度。

### 怎样区分静置和失去支承

物体静置后，物理引擎可能停止上报接触力。[挂画测试](../test/unit/test_hang_picture.py)区分两个挂钩同时休眠和只有一边仍在承重。后者会清除双钩承重记录，重新挂稳后要再等满 0.65 秒。

[抓娃娃物理测试](../test/physics/check_crane_physics.py)检查一次付费后的吊头行程、落物通道和取物仓。用相同横向位置、不同进深重复，复核抓错玩偶不能通过。

熊要经过落物通道，在取物仓内脱离爪子、获得支撑并连续稳定 0.5 秒。每个物理步都检查位置和释放状态。毛绒碰撞体与仓底的接触点会微调，所以用过去 80 毫秒内的平均速率判断是否停稳。每步取平移和转动相对限值的较大值再求平均，限值分别是每秒 9 毫米和每秒 0.16 弧度。反向摆动不会互相抵消。

### 怎样检验垫错对角脚

[台球桌物理测试](../test/physics/check_level_physics.py)在同一布局下分别把楔垫推到短脚和对角脚下，检验受力、水平与稳定。

楔垫放稳后连续复查 0.8 秒。倾斜、仍有悬空脚、楔垫未承重或球掉出台面，都会影响判定。

运行 `bash test/headless.sh -m test.physics.check_level_physics` 可覆盖四个角和两种短缺量。加上 `--all-layouts` 会对每个登记布局做这两次物理测试。完整机械臂的抓取、搬运和松手另用[专家演示](demonstrations.md)检查。

## 同一实验内的变化和复现

使用 `python -m test.layouts all --seed 0 --all-layouts` 列出当前保留的开发样例，省略 `--all-layouts` 时每项预览 2 个。用 `python -m scripts.evaluate plan all --seed 0` 可单独查看模型评测计划。显式回放用[评测说明](evaluation.md)中的 `--seeds`。

[场景装配检查](../test/checks/check_scene_catalog.py)比较物体、机构和外观。随后用[固定场景复位检查](../test/checks/check_clean_rounds.py)在仿真落稳后比较刚体实测位置与旋转。两次摆位若所有物体都相差不到 0.1 mm 且不到 0.1°，就按重复处理。它还通过布局编号和实验轮次两种方式重放第一轮。只换指令、贴图或背景都无法通过这项摆位检查。

物体的随机位移围绕各自的名义摆位设置。每个布局需要保留操作空间，并将移动的支撑或夹具与上面的零件一起变换。笼统的工作半径不能说明能否插入、避让和松手，要结合动作、接触和提交后的结果复核。线材采用分段刚体与关节，插座内的弹片用顺应接触近似。其压缩量和刚性壳体的穿入需要分别检查。

[物件测试](../test/unit/test_objects.py)逐一切换刚体的 USD 变体，把各材料的实体网格变换到同一坐标系，检查相交体积。对装配槽、嵌件与焊接部位，几何生成器切除已被另一种材料占据的空间，避免重复计算质量和惯量。单精度导出允许每对材料有小于 0.1 mm³ 的余量。不同刚体之间的接触另在仿真过程中检查。

## 专家读数时从哪里看

用[实测轨迹复查](demonstrations.md#复查刻度通孔和背板视角)检查读数位从到达至下次换视角的每一帧。视线偏角是目标到镜头的连线与刻度面法线或孔轴的夹角，光轴偏角单独衡量镜头朝向。几何投影不能保证目标始终无遮挡，需结合原始画面核对。

- [天平](../test/unit/test_instrument_views.py)检查游码窗和指针在可用视野内。试移后要等夹爪离开，再读指针偏角。
- [显示器](../test/unit/test_connect_monitor_power.py)有三款机身、每款两种指代表达、三个电源口位置和三种线头起点。每条指令都可能对应左、中、右三个位置。机箱则需同时看清三个 USB 插口及其编号。[背板检查](../test/checks/check_reading_views.py)核对每个插口的可见范围、编号投影和视线方向。
- 手机屏幕按 900 × 1200 写入[实时预览](../env/camera/viewfinder.py)。[构图机位检查](../test/unit/test_home_workspace.py)投影取景窗四角，复查照片时还要容纳缩略图。策略仍然只接收机器人相机的画面。

## 归档选择

[给罗勒浇水](../tasks/deprecated/water_basil/)和[装入 CD](../tasks/deprecated/find_album/)主要通过手部操作获取证据，现已从演示目录移入归档。原有布局、判据和实测结果见[浇水记录](../test/deprecated/water_basil/docs/task_review.md)与[装盘记录](../test/deprecated/find_album/docs/task_review.md)。

按实际操作需求，移出 `unplug_fan`、`aim_spotlight`、`set_dosing_volume`、`shelve_tray`、`set_timer_dial`、`set_audio_mix`、`complete_domino_chain`、`serve_tea_tin` 和 `stamp_carton`。原先的 `steady_monitor_riser` 随旧资产归档，垫平任务改用小台球桌和可以自由滚动的红球。

更早归档的五项保留各自的定义、模型生成代码和开发资料。

| 任务 | 原因 |
| --- | --- |
| [clear_spray_arm](../tasks/deprecated/clear_spray_arm/) | 依赖特定篮架、刀具和喷臂的干涉，缺少常见装载场景的依据。 |
| [inspect_casters](../tasks/deprecated/inspect_casters/) | 逐轮试转和贴标的使用目的不清，决定主要来自手部试探。 |
| [load_device_stands](../tasks/deprecated/load_device_stands/) | 依靠试放后铰链能否承重来分配设备，换视角收益不明确。 |
| [select_acrylic_sheet](../tasks/deprecated/select_acrylic_sheet/) | 推料辨层后只做分拣，缺少明确的后续用途。 |
| [separate_hangers](../tasks/deprecated/separate_hangers/) | 脱钩主要靠手部相对运动，缺少稳定的视角决策。 |

上一轮归档的六项如下。

| 任务 | 原因 |
| --- | --- |
| [rack_clean_plate](../tasks/deprecated/rack_clean_plate/) | 找到空槽之后的放盘步骤简单，观察收益有限。 |
| [reset_service_panel](../tasks/deprecated/reset_service_panel/) | 读编号后单次按键，操作难度低。 |
| [route_parcel](../tasks/deprecated/route_parcel/) | 单个字母即可决定格口，主要考查搬运。 |
| [serve_breakfast](../tasks/deprecated/serve_breakfast/) | 早餐配单缺少把货位分散在半环桌两侧的实际需要。 |
| [sweep_coffee_beans](../tasks/deprecated/sweep_coffee_beans/) | 宽刷的一次扫动能覆盖多个位置，漏豆带来的观察需求不稳定。 |
| [untwist_bag_strap](../tasks/deprecated/untwist_bag_strap/) | 理顺肩带的操作本身可消除部分扭转，缺少稳定、可验证的换视角决策。 |

此前已归档 11 项。接弹珠主要考查时机，挂杯在缩短上板后可以直接看到支架。垫平台、套线轴、挑瓶子、补套筒和叠杯垫都能通过拿起小件自然检查。装冷藏箱及换滤芯缺少明确的换视角决策。长度挡块与调容量的读数操作重复，转架取调料的设备也缺少日常使用依据。完整条目存放在[归档根目录](../tasks/deprecated/)。

## 归档与复现

代码仓库保留建模源码、配置和测试。配套资产数据集按仓库相对路径存放现役的 `assets/` 和各归档的 `tasks/deprecated/<任务名>/assets/`。复现时按数据集提交说明核对代码版本，将这两组目录放回仓库根目录下的对应位置。归档物件留在各自任务目录中，不要混入现役的 `assets/object/`。

[任务归档](../tasks/deprecated/)中每项一个目录，保留任务定义与配置、专属建模代码和资产。[开发归档](../test/deprecated/)按相同任务名保存回归种子、测试、取景与演示条目。公共基类、共享材质和工具保留在原处。任务注册、批量建模和演示选择跳过归档目录。

恢复单题时，将定义、配置、生成器和资产按仓库相对路径放回。将开发归档里的 `layouts/seeds.yaml` 条目合并到 [开发种子表](../test/layouts/seeds.yaml)，按用途恢复单元测试、物理检查和图册配置，逐条合并描述、标签和演示索引。避免整份覆盖现役索引。按照[任务编写流程](task_workflow.md)检查布局统计、共享测试依赖和物理演示。

演示使用仿真状态生成专家动作。对照布局和重放可以验证场景机制、轨迹和判分，策略是否能从图像读懂线索还需要另做[主动与固定视角配对评测](evaluation.md)。
