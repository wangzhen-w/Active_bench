# Active Bench 任务目录

当前有 **24 项任务**，每项登记 64 个开发布局。按主要成像困难分，10 项涉及遮挡，10 项涉及视角与对准，4 项涉及反光。每项任务在同一实验种子下默认运行 50 轮，固定车间里也会换摆位。按实验种子 0、1、2 各测一遍，核心集共 1,950 回合，全套 3,600 回合。开发布局在不同种子间有复用，[正式评测布局](evaluation.md)将在基准定稿后按种子独立生成。

任务编号指向指令、物体、种子和阈值，任务名称指向专家动作 `play_once` 和判分实现。时间预算按 25 Hz 换算。下面列出解决问题的观察方法，策略可以自己选视点和动作。评测端独有的物体坐标、接触力与结果不会随观测发给策略。见[评测接口](evaluation.md)和[逐项评审](task_review.md)。

## 怎样选一组观察方式不同的任务

[核心集 `core`](../tasks/registry.py) 选 13 项，覆盖从背面或下方找接口、先开盖再观察、侧看对齐、看光学反射和根据机械响应调整等操作。用 `all` 可包含补充任务。下面两条命令均可离线运行。

```bash
.venv/bin/python -m scripts.evaluate list core
.venv/bin/python -m scripts.evaluate plan all --seed 0 --rounds 50
```

默认主相机和两只腕相机同时提供图像。测试主动观察的效果时，让固定相机组也能移动双手、使用腕相机。逐轮配对方法见[设计分析](active_perception.md)。

## 高低切换与空间对准

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [照亮帆船画](../tasks/definitions/aim_spotlight.py) [`aim_spotlight`](../tasks/config/aim_spotlight.yaml) | 遮挡 / 40 s | 三幅画的六种次序、三座独立画架的方位与距离、射灯底座和初始转角。 | 抬头找帆船，低头转黄柄，再看光斑。松手后光斑中心须落在目标附近，三座画架和灯座都须留在原处。 |
| [调齐双屏](../tasks/definitions/align_dual_monitors.py) [`align_dual_monitors`](../tasks/config/align_dual_monitors.yaml) | 视角 / 50 s | 支架初始深度、高差和偏转角，右屏的前后及上下起点。 | 从正面比较上下边，再从侧边看前后错位。调右屏使两屏等高、共面，左屏保持原位。 |
| [挂画](../tasks/definitions/hang_picture.py) [`hang_picture`](../tasks/config/hang_picture.yaml) | 遮挡 / 44 s | 两只墙钩的高度和横向位置、背挂偏移、画框在托板上的起始位置及四种凸起把手。 | 越过画框看背挂，双爪夹住两侧把手。松手后两边挂件都要落钩，画框由墙钩承重并保持水平。 |
| [托盘入柜](../tasks/definitions/shelve_tray.py) [`shelve_tray`](../tasks/config/shelve_tray.yaml) | 视角 / 60 s | 三层中空出的层位、柜体和橙柄托盘的初位。 | 从柜口看进斜放的高柜。把托盘推入空层，开口向上，手柄朝外，松手后由隔板承重。 |
| [拍清作业](../tasks/definitions/photograph_homework.py) [`photograph_homework`](../tasks/config/photograph_homework.yaml) | 视角 / 59 s | 手机支架的位置及朝向，纸板的横向、纵向偏移和偏转，遥控器与灯臂的初位。 | 俯看手机取景框，夹住纸夹调平、居中。快门按下时检查构图、遮挡和照度，随后按钮须回弹。 |

## 设备背面、底部与装配

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [从沙发后拔风扇插头](../tasks/definitions/unplug_fan.py) [`unplug_fan`](../tasks/config/unplug_fan.yaml) | 视角 / 54 s | 16 个边柜位置。每个位置都覆盖风扇在左或在右、接近端或远端的四种组合。沙发位置和柜后间隙也会变化。 | 越过柜沿看向沙发背后，沿风扇线辨认两个相同插头。只拔风扇插头，放到走线搁板，收音机保持插接。 |
| [给显示器插电](../tasks/definitions/connect_monitor_power.py) [`connect_monitor_power`](../tasks/config/connect_monitor_power.yaml) | 遮挡 / 48 s | 三个底面插座位置、显示器底座、电源线及键盘的初位。 | 从下方找黄色电源口，再从侧面监看进给。要求插入深度、角度和松手后保持，不能移动显示器或键盘。 |
| [插 U 盘](../tasks/definitions/insert_usb.py) [`insert_usb`](../tasks/config/insert_usb.yaml) | 遮挡 / 60 s | 机箱和 U 盘在各自可达区的位置、背板布线和指令中的端口编号。 | 越过机箱看背面三个真插口及编号。放手后，金属舌必须在指定插口内并符合深度、横向、竖向和角度公差。 |
| [对孔穿销](../tasks/definitions/fit_clevis_pin.py) [`fit_clevis_pin`](../tasks/config/fit_clevis_pin.yaml) | 视角 / 64 s | 装置位置、孔的偏心量、初始挡板的移动方向与距离。 | 沿销轴看被遮住的孔。滑动橙柄，让亮弧变成完整亮圆，再用蓝柄推销。检查实际对准和伸出量。 |
| [取出卡纸](../tasks/definitions/clear_printer_jam.py) [`clear_printer_jam`](../tasks/config/clear_printer_jam.yaml) | 遮挡 / 68 s | 打印机与蓝色废纸盘的位置、黄色纸条的位置和朝向、卡纸所在的胶辊。 | 掀盖后侧看纸尾，沿正确方向脱离胶辊再提起。纸要完整落到托盘内，设备盖回原位。 |
| [清理洗碗机喷淋臂](../tasks/definitions/clear_spray_arm.py) [`clear_spray_arm`](../tasks/config/clear_spray_arm.yaml) | 遮挡 / 80 s | 洗碗机固定。改变餐具排序、可用槽、餐具在槽内的姿态、喷淋臂初角和下篮初始开度。 | 从侧面看碰撞位置，竖向握住把手拉篮，调整餐具后推回。复查喷淋臂的转动净空。 |
| [钩出遥控器](../tasks/definitions/recover_remote.py) [`recover_remote`](../tasks/config/recover_remote.yaml) | 遮挡 / 40 s | 音响位置、遥控器在音响下的深浅与横向偏置、长钩的初始位置。 | 低头看音响脚间隙，从旁边送入钩头，再绕到遥控器后面。要求工具实际拉动，遥控器完全离开音响，工具单独落桌。 |

## 顺序、方向与跨视角对应

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [补齐骨牌链](../tasks/definitions/complete_domino_chain.py) [`complete_domino_chain`](../tasks/config/complete_domino_chain.yaml) | 遮挡 / 40 s | 两端点数、六张候选牌的次序与朝向、牌座和两个牌架的位置，以及每张牌的槽内偏移。 | 正对横排读数窗，看清左近、右远两个点数。只看一端还有三张可选。正确骨牌须按方向落入中框并受支撑。 |
| [取薄荷茶](../tasks/definitions/serve_tea_tin.py) [`serve_tea_tin`](../tasks/config/serve_tea_tin.yaml) | 视角 / 80 s | 茶柜、杯碟的初位和柜面三块名牌的六种次序。 | 先读抽屉面板，再从上方跟踪无字茶罐。薄荷茶罐须正立在碟上，其他罐归位，抽屉合上。 |
| [盖方向章](../tasks/definitions/stamp_carton.py) [`stamp_carton`](../tasks/config/stamp_carton.yaml) | 遮挡 / 56 s | 纸箱、印台、印章的位置，箱上印有 OPEN 的面，以及箭头的四种初始朝向。 | 查看箱壁，找到 OPEN 后转印章。箭头须在盖顶框内并指向该侧，检查压印持续时间、姿态和滑移。 |
| [理顺肩带](../tasks/definitions/untwist_bag_strap.py) [`untwist_bag_strap`](../tasks/config/untwist_bag_strap.yaml) | 视角 / 48 s | 背包纵深和转角、两处扭转方向的组合及金属拉片所在侧。 | 沿织边辨认两处半扭。理顺后把末端扣到固定柱上，带子不能继续扭转，背包保持原位。 |

## 读数和机械反馈

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [配平天平](../tasks/definitions/balance_scale.py) [`balance_scale`](../tasks/config/balance_scale.yaml) | 遮挡 / 50 s | 天平在桌面上的位置，七种密封载荷和游码四个起点。 | 在增高架前正视指针和带数字的游码尺。沿横梁移动游码，松开后看偏角再微调。靠真实重力矩配平，指针须稳定在绿区。 |
| [垫稳显示器架](../tasks/definitions/steady_monitor_riser.py) [`steady_monitor_riser`](../tasks/config/steady_monitor_riser.yaml) | 视角 / 72 s | 四脚中一只较短，短 5 或 8 mm。改变载荷位置、架子位置、楔垫位置和角度。 | 结合脚下空隙和滚珠水平仪判断该垫哪边。楔垫要承重，架面稳定且水平，红球回到绿环内。仅消除晃动仍可能失败。 |
| [调整量具体积](../tasks/definitions/set_dosing_volume.py) [`set_dosing_volume`](../tasks/config/set_dosing_volume.yaml) | 视角 / 40 s | 量具位置、零点、柱塞起点和 40、50、60 mL 三种指令目标。 | 正视刻度及指示边，推拉柱塞。按真实孔径与行程换算容量，松手后读数须稳定。 |
| [设置机械定时器](../tasks/definitions/set_timer_dial.py) [`set_timer_dial`](../tasks/config/set_timer_dial.yaml) | 视角 / 40 s | 底座位置、30、60、120 分钟量程、初始角和量程内目标分钟数。 | 对照指令读表盘，再转红针。按该盘的实际量程换算指向，松手后不能靠推走底座达标。 |

## 反射与材质

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [按图搭两层木屋](../tasks/definitions/build_card_house.py) [`build_card_house`](../tasks/config/build_card_house.yaml) | 反光 / 120 s | 八种图卡与散件八种左右组合交叉，五块积木各自小范围移动。 | 偏头避开图卡反光，读两层左右顺序和烟囱朝向。两块底墙承托二楼，屋顶同时压住两块上墙。五件都要松开、独立稳定。 |
| [标出划痕](../tasks/definitions/mark_surface_defect.py) [`mark_surface_defect`](../tasks/config/mark_surface_defect.yaml) | 反光 / 48 s | 检验灯与托盘位置、三件样片中划伤的位置、红色标记的左右和起点。 | 视点横移，让桌灯的窄倒影依次扫过亮面，找出打断反光的擦痕。红块须白十字朝上，落在对应凹槽内。 |
| [装备用电池](../tasks/definitions/pack_spare_battery.py) [`pack_spare_battery`](../tasks/config/pack_spare_battery.yaml) | 反光 / 60 s | 满电电池所在槽、充电器和收纳盒位置、盒子所在侧及触点方向。 | 绕开反光读电量，辨认唯一四格电池。按黄色极性条方向放进泡棉槽，相机符号朝上，其他电池留在原处。 |
| [调整混音](../tasks/definitions/set_audio_mix.py) [`set_audio_mix`](../tasks/config/set_audio_mix.yaml) | 反光 / 60 s | 调音台桌面位置和实体提示卡上 MIC、MUSIC 两路的 16 种组合。 | 换角度看清提示卡和推子标线。两个通道都调到对应刻度，松手且设备稳定。 |

四项反光任务都使用指定[灯具](scenes.md)。调音和装电池使用 `bench_key` 或 `inspection_bars`，搭木屋使用 `card_spot`。检查划痕使用桌上可见的检验灯，配合 `rear_fill` 后方补光。相机移动可以改变高光的位置，评分检查最终操作结果。

### 桌面拼搭怎样算放稳

底板上的白框是平面标记。每一件放下后靠重力、摩擦和接触保持位置。四块墙按图示分两层，各层左右都要正确。屋顶的立体烟囱必须在图示一侧。检查五件的抬起、支撑、释放和稳定历史，屋顶只搭住一边、浮在半空或靠夹爪扶着都不能通过。[独立载荷试验](../test/check_card_house_physics.py)还会逐层核对承重。

## 选题与建模边界

- 机械臂可在独立安装台上操作，双屏、挂画、洗碗机和沙发都用到前方留空的空间。现役任务不使用半环桌。需要多方向观察时，先检查物体间的真实遮挡能否成立。
- 天平按刚体、支点、载荷与游码求解。显示器架采用重力驱动的实体滚珠水平仪，保留日常载荷，省去流体模拟。调容任务操作空量具，定时器只考查机械设定。
- 手机预览和快门缩略图来自后摄画面，策略只能通过自己的相机看见屏幕。拍照判分用四角投影、纸张方向与中心、遮挡和照度近似，不检查文字识别效果。
- 显示器电源线和沙发后插头包含带质量的活动线段与关节。插拔只检查机械连接，未模拟供电。调音台不输出声音，电量用图形表示。打印机卡纸按有折边的刚性纸叠近似。
- 纸箱压印按首次有效接触的实际位置与朝向显示箭头，未模拟油墨扩散。表面擦痕仅改变局部法线和粗糙度，具体材料和参数见[材料说明](materials.md)。
- [物体生成代码](../code_assets_gen/objects)导出几何、质量与碰撞体。仿真读取 USD。布局验证和专家轨迹只说明相应设置下的可行性，模型表现需要按相同协议实测。
