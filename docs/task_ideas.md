# Active Bench 任务目录

当前共 **29 项任务，334 个默认布局**。13 项考查被遮挡或尚未出现的信息，共 155 个布局。12 项考查视角、尺度与对准精度，共 129 个布局。4 项考查镜面反射，共 50 个布局。时限按 25 Hz 仿真步数换算，模型推理所用墙钟时间不计入预算。[逐项评审](task_review.md)记录了这次调整的原因和归档位置。

点击任务类名可查看该任务的专家动作 `play_once(self, p)` 和判分代码。点击下划线分隔的任务编号可查看指令、物体、种子和阈值。表中列出关键判据，具体范围和失败条件以代码与配置为准。

**模型自行选择观察方式。** 默认输入包括自然语言指令、三路 RGB 与相机内参、关节角和夹爪开度。模型可从图像读标记、看运动和判断接触。下表中的布局答案、物体位姿、受力和误差由评测端掌握，不作为额外提示发给模型。详见[评测接口](evaluation.md)。

## 怎样选一组观察方式不同的任务

[核心集 `core`](../tasks/registry.py) 有 **13 项、152 个布局**。运行 `.venv/bin/python -m scripts.evaluate list core` 可查看完整指令。需要单独研究刻度、角度或标牌时，仍可按编号调用补充任务。`all` 包括全部 29 项。

| 操作中需要解决的问题 | 核心任务 |
| --- | --- |
| 视野之外的两处信息要对应起来 | 按单配早餐、拔风扇插头 |
| 视线要在高处目标和低处操作点之间切换 | 给帆船画打光 |
| 大件挡住手要到达的位置 | 显示器插电、音响下取遥控器、沥水架放盘 |
| 先打开设备，再辨认受阻方向 | 清理打印机卡纸 |
| 沿孔轴判断偏差，并在调整后复查 | 对孔穿销 |
| 将固定位置的线索对应到另一处 | 从抽屉取茶、补齐骨牌 |
| 避开高光或利用反射 | 图卡搭木屋、检查表面磨损 |
| 试着移动，再看机构的响应 | 配平天平 |

核心集保留天平，因为横梁需要在稳定支撑上工作，移动游码后还要重新判断平衡。定时器、定容量具和调音台可作为读数专项。纸箱方向章保留为对照题，研究如何将撕口位置对应到工具方向。

## 左右巡视与高低切换

前两项共用 [180° 半环桌和独立中心台](scenes.md)。工位跟随任务选择。三路相机在初始姿态都看不到点单内容和两侧食物，也看不到两台电器各自的识别特征。模型仍可自己选择用头部或腕部观察。

餐牌中心离台面 805 mm，读单时专家将镜头上仰约 15°。左右货架分处环面两端，观察两侧时镜头朝向相差约 153°。任务按实际拿取和摆放结果判分。

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 按单配早餐 [`ServeBreakfast`](../tasks/definitions/serve_breakfast.py) [`serve_breakfast`](../tasks/config/serve_breakfast.yaml) | 视野有限 | 16 / 65 s | 抬头看订单，两种酸奶和两种果汁各选一件。左右两端货架各自换位，订单与摆放独立变化。 | 两件均提起至少 30 mm，在餐盘各自的圈内直立、松手、同时承重 0.5 s。不得带走另一口味。 [建模](../code_assets_gen/objects/breakfast.py) |
| 拔风扇插头 [`UnplugFan`](../tasks/definitions/unplug_fan.py) [`unplug_fan`](../tasks/config/unplug_fan.yaml) | 视野有限 | 8 / 41 s | 两端的风扇和收音机可互换，两条线接近端或远端也会互换。沿风扇线回看电源座，选出对应插头。 | 夹住并拔离插孔 ≥9 mm，放在电源座外，由桌面承重，稳定 0.5 s。另一插头相对初位及插座的位移均不得超过 5 mm。 [建模](../code_assets_gen/objects/twin_supply.py) |
| 给帆船画打光 [`AimSpotlight`](../tasks/definitions/aim_spotlight.py) [`aim_spotlight`](../tasks/config/aim_spotlight.yaml) | 信息隐藏 | 12 / 40 s | 三幅画有六种顺序。找到帆船，低头转桌灯的黄色手柄，再看光斑位置。灯头从两种角度出发。 | 实际转动灯头，灯轴落点距画心 ≤17 mm。底座和展架留在原位，松手后稳定 0.6 s。 [建模](../code_assets_gen/objects/gallery.py) |
| 沥水架放盘 [`RackCleanPlate`](../tasks/definitions/rack_clean_plate.py) [`rack_clean_plate`](../tasks/config/rack_clean_plate.yaml) | 信息隐藏 | 9 / 36 s | 砧板挡住沥水架，向侧上方移出遮挡，从上往下判断三个槽中哪一个空着。净盘起点独立变化。 | 夹起净盘 ≥45 mm，竖直落入空位，中心偏差 ≤5 mm，释放后承重 0.6 s。砧板和原有盘子保持原位。 [建模](../code_assets_gen/objects/rack_clean_plate.py) |

## 落地工位与日常整理

调双屏、整理洗碗机和挂画共用[独立安装台](scenes.md)。机械臂前方没有桌面，设备靠自己的立架、底脚或配重落地。其余四项保留桌面，分别利用台面承重、清扫、放包和拍摄。

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 双屏对齐 [`AlignDualMonitors`](../tasks/definitions/align_dual_monitors.py) [`align_dual_monitors`](../tasks/config/align_dual_monitors.yaml) | 深度与偏航 | 8 / 50 s | 先看画面高差，再侧看边框。内侧边齐了，外侧仍可能一前一后。 | 左屏角点位移 ≤4 mm。右屏四角相对目标平面的深度、高度及横向误差分别 ≤3.5、2.5、2 mm，松手稳定 0.72 s。[建模](../code_assets_gen/objects/dual_monitor.py) |
| 排除喷淋臂干涉 [`ClearSprayArm`](../tasks/definitions/clear_spray_arm.py) [`clear_spray_arm`](../tasks/config/clear_spray_arm.yaml) | 高度与扫掠范围 | 8 / 80 s | 从碗篮开口看喷淋臂与两把刮刀的高度，侧看转动受阻的位置。外侧较高的柄可能完全避开转臂。 | 餐具仍由碗篮承托，碗篮关到 3 mm 以内，整圈余隙 ≥3 mm，松手稳定 0.55 s。开门后的干式装载，不模拟水流。[建模](../code_assets_gen/objects/dishwasher.py) |
| 挂装饰画 [`HangPicture`](../tasks/definitions/hang_picture.py) [`hang_picture`](../tasks/config/hang_picture.yaml) | 背面挂件 | 16 / 44 s | 越过上沿查看两只钢挂件相对画框的偏移，与墙钩比对。抬画时兼顾两侧的钩尖。 | 两个挂件都落在钩槽里，每侧同时测得至少 0.4 N 支撑。松手后水平偏差 ≤1.8°，稳定 0.65 s。[建模](../code_assets_gen/objects/picture.py) |
| 理顺肩带 [`UntwistBagStrap`](../tasks/definitions/untwist_bag_strap.py) [`untwist_bag_strap`](../tasks/config/untwist_bag_strap.yaml) | 两次扭转的方向 | 8 / 48 s | 沿浅色织边追踪两处半扭。同向时要翻转一整圈，反向时提起即可抵消。 | 拉片提起 ≥18 mm，大孔过钉，扣入窄槽，局部及累计扭转受限，松手稳定 0.68 s。活动织带用 32 段被动连接近似。[建模](../code_assets_gen/objects/commuter_pack.py) |
| 拍清作业 [`PhotographHomework`](../tasks/definitions/photograph_homework.py) [`photograph_homework`](../tasks/config/photograph_homework.yaml) | 取景与投影 | 16 / 59 s | 从手机旁看纸边和镜头，再看手机遮住哪束光。移动台灯后按无线快门。 | 以按下时的几何关系检查四角、光路和正文受光。纸面占画幅 ≥60%，最暗采样点能看到至少 80% 的发光面。[手机和灯](../code_assets_gen/objects/copy_desk.py) · [练习纸](../code_assets_gen/objects/worksheet.py) |
| 扫咖啡豆 [`SweepCoffeeBeans`](../tasks/definitions/sweep_coffee_beans.py) [`sweep_coffee_beans`](../tasks/config/sweep_coffee_beans.yaml) | 操作后才露出的遗漏 | 12 / 60 s | 提起簸箕后检查原位置，决定往哪里补扫。五粒可见豆的散布与被遮挡的一粒独立变化。 | 刷子接触并扫动豆子，提起簸箕至少 20 mm，六粒都在盘内并获支撑，稳定 0.45 s。刷毛使用刚性碰撞包络。[建模](../code_assets_gen/objects/coffee.py) |
| 垫稳显示器架 [`SteadyMonitorRiser`](../tasks/definitions/steady_monitor_riser.py) [`steady_monitor_riser`](../tasks/config/steady_monitor_riser.yaml) | 载荷下的支撑间隙 | 16 / 56 s | 轻压再松开，观察哪只脚抬起，沿斜面决定楔垫插入量。显示器单独放在架上。 | 四脚相对桌面或楔面可下落的间隙 ≤0.55 mm，楔垫在脚下，显示器仍受支撑，松手稳定 0.8 s。[建模](../code_assets_gen/objects/leveling_wedge.py) |

## 设备连接、检修与装配

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 给显示器插电源线 [`ConnectMonitorPower`](../tasks/definitions/connect_monitor_power.py) [`connect_monitor_power`](../tasks/config/connect_monitor_power.yaml) | 信息隐藏 | 9 / 48 s | 3 个底部电源口位置 × 3 个独立线头起点。看清黄色双针口，沿斜向上的轴线插入，避免手腕挡住插口。 | 夹起至少 40 mm，插深 14–17.2 mm，两向偏差各 ≤1.45 mm。松手后有接触支撑，连续 0.65 s 内插头移动 ≤0.35 mm。显示器和键盘保持原位。 [建模](../code_assets_gen/objects/monitor.py) |
| 清理标签打印机卡纸 [`ClearPrinterJam`](../tasks/definitions/clear_printer_jam.py) [`clear_printer_jam`](../tasks/config/clear_printer_jam.yaml) | 信息隐藏 | 8 / 68 s | 2 根可能卡纸的胶辊 × 2 个纸叠位置 × 2 个废纸盘位置。开盖后从侧面看黄色底纸伸向哪根辊。 | 开盖 ≥65°，先沿纸路退出辊下，再夹起放入废纸盘，合盖至 1.5° 内并松手。直接向上硬拉不能得分。 [建模](../code_assets_gen/objects/label_printer.py) |
| 背板插 U 盘 [`InsertUsb`](../tasks/definitions/insert_usb.py) [`insert_usb`](../tasks/config/insert_usb.yaml) | 信息隐藏 | 9 / 60 s | 3 个背板槽位 × 3 个 U 盘起点。机箱位于桌心左前方，背板朝向桌子远端。越过机箱上沿，分辨带蓝色内舌的插口和两块盲板。 | 夹起后按正确朝向插入 9.6–10.5 mm，松手后有机箱支撑且稳定。 [建模](../code_assets_gen/objects/mini_pc.py) |
| 对孔穿销 [`FitClevisPin`](../tasks/definitions/fit_clevis_pin.py) [`fit_clevis_pin`](../tasks/config/fit_clevis_pin.yaml) | 看不准 | 6 / 64 s | 3 种孔偏心 × 2 个滑块起点。滑块初始偏移 ±28 mm，内孔完全被挡住。夹具位于桌心。沿孔轴看，移动滑块会露出销尖的白光。根据亮弧的位置微调，直至看见完整的亮圆。 | 移动滑块并推动销，轴心偏差 ≤1.95 mm，销尖穿出远侧至少 4.5 mm，随后稳定释放。 [建模](../code_assets_gen/objects/clevis.py) |
| 复位指定通道 [`ResetServicePanel`](../tasks/definitions/reset_service_panel.py) [`reset_service_panel`](../tasks/config/reset_service_panel.yaml) | 信息隐藏 | 6 / 34 s | 3 种通道号 × 2 种机身偏角。面板放在 90 mm 高的增高架上。从侧面查看遮檐内的琥珀色发光数字，再找对应按键。 | 压下指定键至少 2.6 mm，保持 ≥0.5 s，释放回弹。任一错误通道达到触发行程即失败。 [建模](../code_assets_gen/objects/reset_service_panel.py) |

## 分拣、质检与包装

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 包裹分拣 [`RouteParcel`](../tasks/definitions/route_parcel.py) [`route_parcel`](../tasks/config/route_parcel.yaml) | 看不准 | 18 / 48 s | 3 种地址字母 × 6 种格口排列。包裹地址朝上，三个白色标牌直接露在格口正面。俯视时文字被压缩，降低视角后可核对字母。 | 包裹正立，完整落入正确格口并释放。跨格、悬停、侧放均无效。 [建模](../code_assets_gen/objects/parcel.py) |
| 给纸箱盖方向章 [`StampCarton`](../tasks/definitions/stamp_carton.py) [`stamp_carton`](../tasks/config/stamp_carton.yaml) | 信息隐藏 | 16 / 56 s | 4 种章顶箭头方向 × 2 个撕口端 × 2 个箱体位置。在面向机器人的长侧面找箱盖下方撕条一端的橙色拉环，用章顶方向标记对准。 | 首次有效按压须在框内，受力至少 1.3 N 持续 0.10 s，随后仍夹持并提起。重复盖、歪印、拖印失败。 [建模](../code_assets_gen/objects/stamp.py) |
| 托盘入层架 [`ShelveTray`](../tasks/definitions/shelve_tray.py) [`shelve_tray`](../tasks/config/shelve_tray.yaml) | 看不准 | 9 / 60 s | 3 个空层 × 3 个托盘起点。层架高 221 mm，开口偏转 25°。移到开口一侧，辨认空层和入口高度。 | 托盘从开口经过再完全入架，手柄朝外，底面受托。仅停在入口处不得分。 [建模](../code_assets_gen/objects/tray_rack.py) |

## 日用、备餐与计量

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 从音响下找回遥控器 [`RecoverRemote`](../tasks/definitions/recover_remote.py) [`recover_remote`](../tasks/config/recover_remote.yaml) | 信息隐藏 | 12 / 40 s | 3 个横向位置 × 2 种深度 × 2 个钩柄起点。低头找缝隙内的遥控器，判断取物钩能从哪里伸过远端。 | 持钩受力拉动 ≥52 mm，遥控器整体越过音响前沿 ≥20 mm，按键朝上。两件分开落桌，音响原位。 [建模](../code_assets_gen/objects/recover_remote.py) |
| 按标签取茶 [`ServeTeaTin`](../tasks/definitions/serve_tea_tin.py) [`serve_tea_tin`](../tasks/config/serve_tea_tin.yaml) | 看不准 | 12 / 80 s | 6 种格位名牌排列 × 2 个碟子位置。先读抽屉正面的固定名牌，再开抽屉取出 MINT 对应的无字罐。 | 抽屉开启至少 97 mm，MINT 正立在碟内受托，其他两罐随抽屉归位，合至 3 mm 内并松手。 [建模](../code_assets_gen/objects/tea_drawer.py) |
| 将可调量具设到 50 mL [`SetDosingVolume`](../tasks/definitions/set_dosing_volume.py) [`set_dosing_volume`](../tasks/config/set_dosing_volume.yaml) | 看不准 | 6 / 40 s | 3 种零位 × 2 个推杆起点。量具放在 90 mm 高的增高架上，外尺刻度随内部基准移动。正视刻度面，比较后方指针和 50 mL 刻线。 | 推动空量具的活塞。按内径和行程计算标称容量，松手后保持在 50 ± 1.5 mL。 [建模](../code_assets_gen/objects/dosing_gauge.py) |
| 定时器调到 20 分钟 [`SetTimerDial`](../tasks/definitions/set_timer_dial.py) [`set_timer_dial`](../tasks/config/set_timer_dial.yaml) | 看不准 | 6 / 40 s | 30、60、120 分钟三种量程 × 2 种起始指向。表盘面向机器人，按量程选择旋钮转角。 | 真实旋钮转到目标刻度，角误差 ≤2.8°，释放并稳定。 [建模](../code_assets_gen/objects/set_timer_dial.py) |

## 动态反馈与跨视角推理

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 游码配平 [`BalanceScale`](../tasks/definitions/balance_scale.py) [`balance_scale`](../tasks/config/balance_scale.yaml) | 信息隐藏 | 6 / 50 s | 3 个密封载荷 × 2 个游码起点。天平放在 90 mm 高的增高架上。正视刻线和红针。指针碰到限位时只能看出偏向，试移游码，等红针稳定后再修正。 | 接触并调整游码，松手后横梁偏角 ≤0.68°，低速稳定至少 0.75 s。 [建模](../code_assets_gen/objects/balance_scale.py) |
| 补齐骨牌链 [`CompleteDominoChain`](../tasks/definitions/complete_domino_chain.py) [`complete_domino_chain`](../tasks/config/complete_domino_chain.yaml) | 信息隐藏 | 32 / 40 s | 4 组可见排列 × 8 种有序答案。三张竖牌横向并排，两个窗口都朝向机器人。左窗点数对应中间牌的近端，右窗点数对应远端。单看一窗仍有两个候选。四张牌斜立在两座牌架上。 | 夹起正确骨牌，正面朝上且两端方向匹配，完整落在标框内并释放。其他牌和牌座保持原位。 [建模](../code_assets_gen/objects/domino.py) |

## 反光与表面检查

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 按提示卡调节双路音量 [`SetAudioMix`](../tasks/definitions/set_audio_mix.py) [`set_audio_mix`](../tasks/config/set_audio_mix.yaml) | 反光遮字 | 16 / 60 s | 两个推子都从 5 出发。避开亮斑，分别读出 MIC、MUSIC 各取 2、4、6、8 之一的目标。 | 两个推子都有真实接触，松手后各自读数误差 ≤0.3 格并稳定 0.5 s。[建模](../code_assets_gen/objects/set_audio_mix.py) |
| 满电电池装盒 [`PackSpareBattery`](../tasks/definitions/pack_spare_battery.py) [`pack_spare_battery`](../tasks/config/pack_spare_battery.yaml) | 反光遮图形 | 12 / 60 s | 3 个满电位置 × 2 个收纳盒位置 × 2 种盒子朝向。看清四格图标对应哪块电池，再对齐两条黄色极性标记。 | 夹起至少 14 mm，正面朝上，朝向误差 ≤7.5°，落入泡棉槽，另两块位移各 ≤5 mm。[建模](../code_assets_gen/objects/spare_battery.py) |
| 按图卡搭木屋 [`BuildCardHouse`](../tasks/definitions/build_card_house.py) [`build_card_house`](../tasks/config/build_card_house.yaml) | 反光遮图样 | 16 / 96 s | 4 种图样 × 2 种墙块初始顺序 × 2 个屋顶起点。看清带窗蓝墙、带门黄墙的顺序和烟囱朝向，在白框上搭出同样的房子。 | 三件各夹起至少 14 mm。两墙落板，屋顶同时由两墙支撑。每件水平偏差 ≤4 mm、朝向误差 ≤8°，松手稳定 0.5 s。[建模](../code_assets_gen/objects/card_house.py) |
| 标记磨损样片 [`MarkSurfaceDefect`](../tasks/definitions/mark_surface_defect.py) [`mark_surface_defect`](../tasks/config/mark_surface_defect.yaml) | 借倒影找异常 | 6 / 48 s | 3 个磨损位置 × 2 个标记块初位。让桌灯的窄条倒影依次经过三块底色相同的样片，寻找使边缘断裂的擦痕。 | 提起标记块至少 18 mm，白叉朝上，外沿完整进入对应的 46 mm 方槽，支撑力 ≥0.06 N，稳定 0.5 s。[建模](../code_assets_gen/objects/inspection.py) |

四项都使用[固定灯具](scenes.md)。调音和装电池使用 `bench_key` 或 `inspection_bars`，搭木屋使用 `card_spot`。检查磨损使用桌上可见的检验灯，配合 `rear_fill` 后方补光。回合中灯位与曝光固定。高光随观察方向变化，机位、亮斑面积和观察时长均不计分。

### 桌面拼搭怎样算放稳

木屋的两块墙和三角柱屋顶各自独立。底板上的白框是平面标记，放下后靠重力、摩擦和接触保持位置。两块墙的正反面都印有相同图案，转半圈仍可接受。屋顶的立体烟囱必须在图示一侧。判分检查两墙各自承重、屋顶同时压在两墙上，以及三件均已松开。屋顶架空、只搭住一面墙或仍靠夹爪扶住都无法通过。

## 选题与建模边界

- 反光题覆盖读数、选件、照图搭建和表面检查。调音台不产生声音，充电状态由图形表示，擦痕通过局部法线与粗糙度模拟。
- 给量筒定量倒液的例子在这里采用了空量具调容的形式。它保留平视读刻度和微调行程的需求，没有模拟液面、黏度、倾倒或溢出。定时器考查机械设定，复位面板考查选择、按住和回弹，未实现倒计时或电路响应。
- 在给显示器插电的任务中，显示器和增高架刚性连接。电源线由带质量的短段及限角球铰组成，插头靠接触和弹片保持。只判机械连接，未模拟通电。打印机中的标签按压紧的折叠纸叠建模，未模拟弯折或撕裂。保温箱检查盖子所需的净空，操作不含合盖。
- U 盘与风扇插头只评机械插拔。风扇、收音机和电源座都不通电。每根线在插头一侧有十个活动线节，沿桌面被线夹固定的长段按刚体近似。印章首次压紧且印面平贴箱盖时，箱盖按实际位置与方向显示箭头。评分另查受力、持续时间和滑移，未模拟油墨扩散。胶垫、茶叶填充、锁住的卷带和破损封环采用刚体近似。
- 所有任务物体都由[参数化代码](../code_assets_gen/objects)生成。仿真从 USD 加载几何、质量和接触参数。`properties.yaml` 记录简短描述及导出参数，USD 图层文档保留假设和来源。摩擦、阻尼、回弹等含工程估计，未经逐件实物标定。详见[材质与物体说明](materials.md)。
- 默认布局用于可重复的场景内比较，不能替代 VLA 实验、真人可完成率或跨环境测试。参见[主动感知设计与论文分析](active_perception.md)、[评测接口](evaluation.md)和[新增任务流程](task_workflow.md)。
