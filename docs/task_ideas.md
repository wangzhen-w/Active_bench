# Active Bench 任务目录

当前有 **18 项主动感知评测任务**。5 项以遮挡为主，4 项需要换角度判断位置，5 项借助试探或工具获得证据，4 项利用或避开反光。每个实验种子每项 50 轮，核心集 650 回合，全套 900 回合。

中文名称链接到专家动作 `play_once` 和判分代码，英文编号链接到指令、物体及阈值。时间预算按 25 Hz 换算。策略可以自选视点和操作方式。物体坐标、接触力、布局和判分留在评测端。详见[评测接口](evaluation.md)和[逐项评审](task_review.md)。

## 怎样选择任务

[核心集 `core`](../tasks/registry.py)包含 13 项，覆盖背面插接、侧看对齐、反射、试载、借光和浸水查漏。选 `all` 可以运行全部 18 项。两条命令均可离线运行。

```bash
.venv/bin/python -m scripts.evaluate list core
.venv/bin/python -m scripts.evaluate plan all --seed 0 --rounds 50
```

默认主相机和两只腕相机同时提供图像。检验主相机运动的作用时，固定相机组仍能移动双手、使用腕相机。逐轮配对方法见[实验设计](active_perception.md)。

## 换角度看位置和方向

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [调齐双屏](../tasks/definitions/align_dual_monitors.py) [`align_dual_monitors`](../tasks/config/align_dual_monitors.yaml) | 视角 / 50 s | 支架初始深度、高差和偏转角，右屏的前后及上下起点。 | 从正面比较上下边，再从侧边看前后错位。调右屏使两屏等高、共面，左屏保持原位。 |
| [对孔穿销](../tasks/definitions/fit_clevis_pin.py) [`fit_clevis_pin`](../tasks/config/fit_clevis_pin.yaml) | 视角 / 64 s | 装置位置、孔的偏心量、初始挡板的移动方向与距离。 | 沿销轴看被遮住的孔。滑动橙柄，让亮弧变成完整亮圆，再用蓝柄推销。检查实际对准和伸出量。 |
| [拍清作业](../tasks/definitions/photograph_homework.py) [`photograph_homework`](../tasks/config/photograph_homework.yaml) | 视角 / 59 s | 手机支架的位置及朝向，纸板的偏移和偏转（主偏移 48 或 69 mm，侧移 ±20 mm，转角约 ±10°），遥控器与灯臂的初位。 | 夹住纸夹，俯看手机取景框调平、居中。快门按下时检查构图、遮挡和照度，随后按钮须回弹。 |
| [抓出围巾棕熊](../tasks/definitions/play_claw_machine.py) [`play_claw_machine`](../tasks/config/play_claw_machine.yaml) | 视角 / 50 s | 机舱内的 29 只玩偶中，只有一只棕熊系蓝绿色围巾。它有四个起始位置，玩偶的位置和朝向还有小幅变化。 | 一次机会。用摇杆从正面校准左右位置，侧看进深，按键落爪。熊要穿过落物通道，在取物仓里脱爪、受支撑并稳定。 |

## 看清被遮挡的部件

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [取出卡纸](../tasks/definitions/clear_printer_jam.py) [`clear_printer_jam`](../tasks/config/clear_printer_jam.yaml) | 遮挡 / 68 s | 打印机与蓝色废纸盘的位置、黄色纸条的位置和朝向、卡纸所在的胶辊。 | 掀盖后侧看纸尾，沿正确方向脱离胶辊再提起。纸要完整落到托盘内，设备盖回原位。 |
| [给显示器插电](../tasks/definitions/connect_monitor_power.py) [`connect_monitor_power`](../tasks/config/connect_monitor_power.yaml) | 遮挡 / 48 s | 石墨灰、象牙白、青绿三种机身。每款都有三种电源口位置、三种线头起点和两种指代表达。屏幕、线缆和键盘各有小幅位移。 | 从下方找到黄色电源口，再从侧面看进给。检查插入深度、角度及松手后的稳定性，保持显示器和键盘原位。 |
| [挂画](../tasks/definitions/hang_picture.py) [`hang_picture`](../tasks/config/hang_picture.yaml) | 遮挡 / 44 s | 两只墙钩的高度和横向位置、背挂偏移、画框在托板上的起始位置及四种凸起把手。 | 越过画框看背挂，双爪夹住两侧把手。松手后两边挂件都要落钩，画框由墙钩承重并保持水平。 |
| [插 U 盘](../tasks/definitions/insert_usb.py) [`insert_usb`](../tasks/config/insert_usb.yaml) | 遮挡 / 60 s | 机箱直接放在桌面。机箱和 U 盘在各自可达区的位置、背板编号排列和指令中的端口编号会变化。 | 绕看背面的三个插口和编号。放手后，金属舌必须在指定插口内并符合深度、横向、竖向和角度公差。 |
| [钩出遥控器](../tasks/definitions/recover_remote.py) [`recover_remote`](../tasks/config/recover_remote.yaml) | 遮挡 / 40 s | 音响位置、遥控器在音响下的深浅与横向偏置、长钩的初始位置。 | 低头看音响脚间隙，从旁边送入钩头，再绕到遥控器后面。要求工具实际拉动，遥控器完全离开音响，工具单独落桌。 |

## 主动试探与借物观察

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [配平天平](../tasks/definitions/balance_scale.py) [`balance_scale`](../tasks/config/balance_scale.yaml) | 试探 / 60 s | 不透明的护手膏罐外观相同，余量有四档。游码有四个独立起点。 | 试移游码，松手后看针向哪边偏。指针抵住限位时先缩小搜索区间。膏罐须留在秤盘上承重，红针在绿带内稳定。 |
| [垫平台球桌](../tasks/definitions/level_pool_table.py) [`level_pool_table`](../tasks/config/level_pool_table.yaml) | 试探 / 72 s | 迷你台球桌四只脚中有一只短 5 或 8 mm。球、桌和楔垫的初位也会改变。 | 轻压桌角，结合脚底间隙和红球滚动的方向定位短脚。推入楔垫，松手后桌面要水平，四脚受支撑，球留在台面。 |
| [找回小螺钉](../tasks/definitions/recover_screw.py) [`recover_screw`](../tasks/config/recover_screw.yaml) | 试探 / 50 s | 不锈钢垫、M3 螺钉、手电和橙色零件碟分别改变位置。 | 手电贴近金属面扫过时，低角度光束投出长影。找到螺钉后夹起，整颗放进碟中，撤手后由碟子支撑。 |
| [拔下有线鼠标](../tasks/definitions/unplug_mouse.py) [`unplug_mouse`](../tasks/config/unplug_mouse.yaml) | 试探 / 36 s | 鼠标、键盘、摄像头的黑色 USB 线绕到机箱背后。三种设备和三个插口有六种对应关系。 | 轻拖鼠标，从侧后方看哪一段线随之收紧。抓住插头外壳拔出鼠标线，键盘和摄像头始终保持连接。 |
| [标出内胎漏点](../tasks/definitions/mark_tube_leak.py) [`mark_tube_leak`](../tasks/config/mark_tube_leak.yaml) | 试探 / 82 s | 橡胶上侧的针孔位置、气门朝向、盆和蜡笔的位置独立变化。 | 沿圈逐段轻压，侧看连续冒泡的源头。松手后跟随那一小片橡胶，用黄色蜡笔落笔并移开。记号和漏点的距离、涂抹范围都须在 20 mm 内。 |

## 避开或利用反光

| 任务与配置 | 主要困难 / 时限 | 每轮可变条件 | 观察和操作判据 |
| --- | --- | --- | --- |
| [按图搭两层木屋](../tasks/definitions/build_card_house.py) [`build_card_house`](../tasks/config/build_card_house.yaml) | 反光 / 120 s | 八种图卡与散件八种左右组合交叉，五块积木各自小范围移动。 | 偏头避开图卡反光，读两层左右顺序和烟囱朝向。两块底墙承托二楼，屋顶同时压住两块上墙。五件都要松开、独立稳定。 |
| [标出划痕](../tasks/definitions/mark_surface_defect.py) [`mark_surface_defect`](../tasks/config/mark_surface_defect.yaml) | 反光 / 48 s | 检验灯与托盘位置、三件样片中划伤的位置、红色标记的左右和起点。 | 视点横移，让桌灯的窄倒影依次扫过亮面，找出打断反光的擦痕。红块须白十字朝上，落在对应凹槽内。 |
| [装备用电池](../tasks/definitions/pack_spare_battery.py) [`pack_spare_battery`](../tasks/config/pack_spare_battery.yaml) | 反光 / 60 s | 满电电池所在槽、充电器和收纳盒位置、盒子所在侧及触点方向。 | 绕开反光读电量，辨认唯一四格电池。按黄色极性条方向放进泡棉槽，相机符号朝上，其他电池留在原处。 |
| [圈出车门凹坑](../tasks/definitions/mark_door_dent.py) [`mark_door_dent`](../tasks/config/mark_door_dent.yaml) | 反光 / 44 s | 蓝色车门固定在落地检修架上。凹坑的位置、宽度、长度、深度变化，标记圈可在任一侧。 | 横移视点，让检验灯的平行倒影扫过车漆。把红圈放在倒影弯折处并撤手，圆心离凹坑中心小于 15 mm，圈贴在门板上。 |

光源也是任务条件。装电池使用 `bench_key` 或 `inspection_bars`，搭木屋使用 `card_spot`。检查划痕和车门凹坑有专用检验灯。找螺钉时，手电光源跟随机身移动。这三项使用 `rear_fill` 补光。详见[场景说明](scenes.md)。

### 桌面拼搭怎样算放稳

底板上的白框是平面标记。每一件放下后靠重力、摩擦和接触保持位置。四块墙按图示分两层，各层左右都要正确。屋顶的立体烟囱必须在图示一侧。检查五件的抬起、支撑、释放和稳定历史，屋顶只搭住一边、浮在半空或靠夹爪扶着都不能通过。[独立载荷试验](../test/physics/check_card_house_physics.py)还会逐层核对承重。

## 建模边界

- 娃娃机直接落地，机器人有独立安装台。摇杆和按键驱动机内控制器，单次游戏已付费。吊头由限长绳约束，三爪独立接触玩偶。毛绒用带绒面和分件碰撞体的刚体近似，未模拟填充物变形。落物通道和取物仓有真实隔板与斜面。取物仓内可取到棕熊即完成，无需机械臂再伸进仓门。
- 内胎由带扭转和弯曲弹性的短弧段闭合而成。按浸没体积计算浮力、阻力和水位变化，水盆承受反作用力。气泡从水下漏点脱离，上浮至水面时产生短暂的局部波纹。波纹只影响水面的反射与折射。检查期间忽略缓慢漏气导致的体积变化及大幅晃荡。蜡笔接触产生的记号随橡胶移动。
- 天平按刚体、支点、真实载荷与游码求解。台球桌通过红球滚动、桌脚间隙和受力提供线索。电源线和鼠标线使用带质量的活动线段与关节，插拔只检查机械连接。打印机卡纸按有折边的刚性纸叠近似。
- 手机预览和快门缩略图来自后摄画面。拍照判分用四角投影、方向、中心、遮挡和照度近似。划痕改变表面法线及粗糙度，车门凹坑同时改变表面几何、光学法线和接触面。
- [物体生成代码](../code_assets_gen/objects)导出几何、质量与碰撞体。仿真读取 USD。专家演示可以访问真值，模型表现需要按相同协议实测。
