# Active Bench 任务清单

Active Bench 评测机器人能否通过观察、试探和借助工具获得信息，完成日常操作。全套评测（`all`）共 **18 项**，其中标有 ★ 的 13 项组成核心集（`core`）。

下表按主要观察难点分组。点击中文任务名可查看操作示范和判分代码，点击英文 ID 可查看指令和配置。

## 换角度看位置和方向（4 项）

| 序号 | 任务 | 观察重点 | 要完成的操作 |
| ---: | --- | --- | --- |
| 1 | ★ [调齐双屏](../tasks/definitions/align_dual_monitors.py)<br>[`align_dual_monitors`](../tasks/config/align_dual_monitors.yaml) | 从正面比较两屏高度和接缝，从侧面判断前后错位和偏转。 | 只调整右屏，使两屏等高、屏面齐平、边缘对齐。 |
| 2 | ★ [对孔穿销](../tasks/definitions/fit_clevis_pin.py)<br>[`fit_clevis_pin`](../tasks/config/fit_clevis_pin.yaml) | 沿销轴方向看孔内的亮弧，判断滑块孔与两侧固定孔是否对齐。 | 移动橙色手柄，直到孔内露出完整亮圆，再用蓝色手柄将销钉推穿并松手。 |
| 3 | [拍清作业](../tasks/definitions/photograph_homework.py)<br>[`photograph_homework`](../tasks/config/photograph_homework.yaml) | 查看支架上手机的取景画面，检查纸张四角、朝向、留白和光照。 | 调整夹着作业纸的写字板，按下无线快门后松开。拍摄瞬间整页要摆正、居中、完整入镜，字迹区域光照充足且无遮挡。 |
| 4 | ★ [抓出围巾棕熊](../tasks/definitions/play_claw_machine.py)<br>[`play_claw_machine`](../tasks/config/play_claw_machine.yaml) | 透过侧窗判断吊爪在围巾棕熊前面还是后面。 | 操作摇杆和按键，让目标落入取物仓。 |

## 看清被遮挡的部件（5 项）

| 序号 | 任务 | 观察重点 | 要完成的操作 |
| ---: | --- | --- | --- |
| 5 | ★ [取出卡纸](../tasks/definitions/clear_printer_jam.py)<br>[`clear_printer_jam`](../tasks/config/clear_printer_jam.yaml) | 打开机盖，从侧面看清哪根胶辊压住了折叠的黄色纸条。 | 先将纸尾从胶辊下平拉出来，再提起纸条，完整放入蓝色托盘，最后合上机盖。 |
| 6 | ★ [给显示器插电](../tasks/definitions/connect_monitor_power.py)<br>[`connect_monitor_power`](../tasks/config/connect_monitor_power.yaml) | 从下方找出带黄色圈的电源口，从侧面确认插头的角度和深度。 | 将电源插头插到底，松手后保持稳固，显示器和键盘留在原位。 |
| 7 | ★ [挂画](../tasks/definitions/hang_picture.py)<br>[`hang_picture`](../tasks/config/hang_picture.yaml) | 越过画框上沿，比较背面两个挂件与墙钩的位置。 | 抬起画框，把两个挂件分别挂上墙钩。松手后两钩都要承重，画框保持水平。 |
| 8 | [插 U 盘](../tasks/definitions/insert_usb.py)<br>[`insert_usb`](../tasks/config/insert_usb.yaml) | 绕到机箱背面，读清三个 USB-A 接口的编号。 | 将橙色 U 盘对准指定编号的接口，插到底并松手，确保连接稳固。 |
| 9 | ★ [钩出遥控器](../tasks/definitions/recover_remote.py)<br>[`recover_remote`](../tasks/config/recover_remote.yaml) | 从低处看清遥控器在音响下的位置，找出能让钩头从旁边绕到后方的空隙。 | 用长钩把遥控器完全拉到音响前方，按键朝上。把钩子放在一旁，音响保持原位。 |

## 主动试探与借物观察（5 项）

| 序号 | 任务 | 观察重点 | 要完成的操作 |
| ---: | --- | --- | --- |
| 10 | ★ [配平天平](../tasks/definitions/balance_scale.py)<br>[`balance_scale`](../tasks/config/balance_scale.yaml) | 看松手游码后的红针偏角。 | 保留未知质量的护手膏罐，移动游码把横梁调平。 |
| 11 | ★ [垫平台球桌](../tasks/definitions/level_pool_table.py)<br>[`level_pool_table`](../tasks/config/level_pool_table.yaml) | 观察轻压后的脚底间隙与红球滚动。 | 把楔垫送入短脚下，撤手后桌面稳定且水平。 |
| 12 | ★ [找回小螺钉](../tasks/definitions/recover_screw.py)<br>[`recover_screw`](../tasks/config/recover_screw.yaml) | 沿钢面扫过一束低角度光，找出螺钉的长影。 | 把螺钉放进橙色零件碟。 |
| 13 | [拔下有线鼠标](../tasks/definitions/unplug_mouse.py)<br>[`unplug_mouse`](../tasks/config/unplug_mouse.yaml) | 轻移鼠标，观察机箱后哪段线跟着动。 | 拔掉鼠标插头，保留另两处连接。 |
| 14 | ★ [标出内胎漏点](../tasks/definitions/mark_tube_leak.py)<br>[`mark_tube_leak`](../tasks/config/mark_tube_leak.yaml) | 内胎局部浸没时，观察气泡从哪里冒出。 | 在对应橡胶表面做一处黄色记号，移开蜡笔。 |

## 避开或利用反光（4 项）

| 序号 | 任务 | 观察重点 | 要完成的操作 |
| ---: | --- | --- | --- |
| 15 | ★ [按图搭两层木屋](../tasks/definitions/build_card_house.py)<br>[`build_card_house`](../tasks/config/build_card_house.yaml) | 避开图卡上的反光，读清两层墙块各自的左右顺序和烟囱朝向。 | 沿白框搭好两层墙，门窗朝前，屋顶同时压住两块上层墙。松手后，五块积木搭成的整座小屋要能自行站稳。 |
| 16 | ★ [标出划痕](../tasks/definitions/mark_surface_defect.py)<br>[`mark_surface_defect`](../tasks/config/mark_surface_defect.yaml) | 横向移动视点，让台灯倒影扫过三块黑色样片，找出反光被细密划痕打断的那块。 | 将红色标记块放进该样片前方的凹槽，白色十字朝上。灯和托盘保持原位。 |
| 17 | [装备用电池](../tasks/definitions/pack_spare_battery.py)<br>[`pack_spare_battery`](../tasks/config/pack_spare_battery.yaml) | 避开电量显示窗的反光，从三块电池中找出唯一显示四格电量的那块。 | 将满电电池放入收纳盒的泡棉槽，对齐黄色极性标记，相机图标朝上。其余电池留在原位。 |
| 18 | [圈出车门凹坑](../tasks/definitions/mark_door_dent.py)<br>[`mark_door_dent`](../tasks/config/mark_door_dent.yaml) | 看平行灯纹在车漆上的弯折。 | 放下红圈，把凹坑圈在里面。 |

任务范围以[注册表](../tasks/registry.py)为准。各任务的场景变化和时限见[详细任务目录](task_ideas.md)。
