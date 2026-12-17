# Active Bench 任务目录

当前共 **24 项任务，244 个默认布局**。13 项考查被遮挡或尚未出现的信息，共 146 个布局。7 项考查视角、尺度与对准精度，共 48 个布局。4 项考查镜面反射，共 50 个布局。时限按 25 Hz 仿真步数换算，模型推理所用墙钟时间不计入预算。

点击任务类名可查看该任务的专家动作 `play_once(self, p)` 和判分代码。点击下划线分隔的任务编号可查看指令、物体、种子和阈值。表中列出关键判据，具体范围和失败条件以代码与配置为准。

**模型自行选择观察方式。** 默认输入包括自然语言指令、三路 RGB 与相机内参、关节角和夹爪开度。模型可从图像读标记、看运动和判断接触。下表中的布局答案、物体位姿、受力和误差由评测端掌握，不作为额外提示发给模型。详见[评测接口](evaluation.md)。

## 设备连接、检修与装配

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 背板插 U 盘 [`InsertUsb`](../tasks/definitions/insert_usb.py) [`insert_usb`](../tasks/config/insert_usb.yaml) | 信息隐藏 | 9 / 60 s | 3 个背板槽位 × 3 个 U 盘起点。机箱背面只有一处真插口，另外两处是实体盲板。 | 夹起后按正确朝向插入 9.6–10.5 mm，松手后有机箱支撑且稳定。 [建模](../code_assets_gen/objects/mini_pc.py) |
| 换净化器滤芯 [`ReplaceAirFilter`](../tasks/definitions/replace_air_filter.py) [`replace_air_filter`](../tasks/config/replace_air_filter.yaml) | 信息隐藏 | 4 / 80 s | 2 种风向 × 2 种新滤芯初向。读机侧风向并决定新滤芯是否需要旋转。 | 旧件入 USED 槽，新件顺风向落到底。两件都需夹起、放稳并释放。 [建模](../code_assets_gen/objects/air_filter.py) |
| 补齐套筒盒 [`ReplenishSocketCase`](../tasks/definitions/replenish_socket_case.py) [`replenish_socket_case`](../tasks/config/replenish_socket_case.yaml) | 信息隐藏 | 18 / 80 s | 3 种缺件 × 6 种备用件排列。开盒后判断缺少 10、13 还是 17 mm 套筒。 | 盒盖打开至少 65°，对应套筒六角端朝上落座，合盖至 1° 内并松手，其他套筒留在原处。 [建模](../code_assets_gen/objects/socket_case.py) |
| 对孔穿销 [`FitClevisPin`](../tasks/definitions/fit_clevis_pin.py) [`fit_clevis_pin`](../tasks/config/fit_clevis_pin.yaml) | 看不准 | 6 / 64 s | 3 种孔偏心 × 2 个滑块起点。夹具将孔轴架高到 131 mm，孔口有固定补光。沿轴线比较孔缘，外部握柄居中不保证通孔对齐。 | 移动滑块并推动销，轴心偏差 ≤1.95 mm，销尖穿出远侧至少 4.5 mm，随后稳定释放。 [建模](../code_assets_gen/objects/clevis.py) |
| 复位指定通道 [`ResetServicePanel`](../tasks/definitions/reset_service_panel.py) [`reset_service_panel`](../tasks/config/reset_service_panel.yaml) | 信息隐藏 | 6 / 34 s | 3 种通道号 × 2 种机身偏角。从侧面查看遮檐内的琥珀色发光数字，再找对应按键。 | 压下指定键至少 2.6 mm，保持 ≥0.5 s，释放回弹。任一错误通道达到触发行程即失败。 [建模](../code_assets_gen/objects/reset_service_panel.py) |
| 调平铰接工作台 [`LevelPlatform`](../tasks/definitions/level_platform.py) [`level_platform`](../tasks/config/level_platform.yaml) | 看不准 | 9 / 80 s | 3 种座高 × 3 种垫块排列。侧视估计水平时的净空，选择 16、26 或 36 mm 垫块。 | 抬台、夹起并放入一块。上下接触均承重，松手后倾角 ≤0.75°，其余垫块不移位。 [建模](../code_assets_gen/objects/level_platform.py) |

## 分拣、质检与包装

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 包裹分拣 [`RouteParcel`](../tasks/definitions/route_parcel.py) [`route_parcel`](../tasks/config/route_parcel.yaml) | 信息隐藏 | 18 / 48 s | 3 种地址字母 × 6 种格口排列。读取包裹顶面地址，低头核对分拣架前沿下的字母。 | 包裹正立，完整落入正确格口并释放。跨格、悬停、侧放均无效。 [建模](../code_assets_gen/objects/parcel.py) |
| 隔离破封瓶 [`QuarantineBottle`](../tasks/definitions/quarantine_bottle.py) [`quarantine_bottle`](../tasks/config/quarantine_bottle.yaml) | 信息隐藏 | 9 / 48 s | 3 个破损位置 × 3 个瓶列偏移。检查瓶颈背侧的橙色防拆环，寻找缺口和下垂的断片。 | 仅目标瓶正立落入红色隔离框，另外两瓶与隔离框留在原处。 [建模](../code_assets_gen/objects/bottle.py) |
| 给纸箱盖方向章 [`StampCarton`](../tasks/definitions/stamp_carton.py) [`stamp_carton`](../tasks/config/stamp_carton.yaml) | 信息隐藏 | 16 / 56 s | 4 种章顶箭头方向 × 2 个撕口端 × 2 个箱体位置。从箱沿下找到橙色撕口，用章顶方向标记对准。 | 首次有效按压须在框内，受力至少 1.3 N 持续 0.10 s，随后仍夹持并提起。重复盖、歪印、拖印失败。 [建模](../code_assets_gen/objects/stamp.py) |
| 装上正确绕向的卷筒 [`MountSpool`](../tasks/definitions/mount_spool.py) [`mount_spool`](../tasks/config/mount_spool.yaml) | 信息隐藏 | 4 / 54 s | 2 种卷筒顺序 × 2 种放卷方向。比较卷筒远侧的切向箭头与支架上的弧形箭头。 | 白色轮毂朝上，20 mm 通孔套入 14 mm 立轴，落到底垫并松手，另一个卷筒留在原位。 [建模](../code_assets_gen/objects/ribbon.py) |
| 托盘入层架 [`ShelveTray`](../tasks/definitions/shelve_tray.py) [`shelve_tray`](../tasks/config/shelve_tray.yaml) | 看不准 | 9 / 60 s | 3 个空层 × 3 个托盘起点。低角度分辨托盘可进入的层高和入口。 | 托盘从开口经过再完全入架，手柄朝外，底面受托。仅停在入口处不得分。 [建模](../code_assets_gen/objects/tray_rack.py) |

## 日用、备餐与计量

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 按标签取茶 [`ServeTeaTin`](../tasks/definitions/serve_tea_tin.py) [`serve_tea_tin`](../tasks/config/serve_tea_tin.yaml) | 信息隐藏 | 12 / 80 s | 6 种标签排列 × 2 个碟子位置。拉出抽屉后从 MINT、CHAI、ROSE 中取薄荷茶。 | 抽屉开启至少 97 mm，MINT 正立在碟内受托，其他两罐随抽屉归位，合至 3 mm 内并松手。 [建模](../code_assets_gen/objects/tea_drawer.py) |
| 挂好咖啡杯 [`HangMug`](../tasks/definitions/hang_mug.py) [`hang_mug`](../tasks/config/hang_mug.yaml) | 信息隐藏 | 6 / 60 s | 3 个有效挂杆位置 × 2 种把手初向。挂杆朝向机器人。从上层板下辨认突出的杆端和两个封帽。 | 杆轴穿过杯把开孔且避开端钮，释放后由杆承重并停止摆动。靠在架上无效。 [建模](../code_assets_gen/objects/mug_rack.py) |
| 按线补杯垫 [`RestockCoasters`](../tasks/definitions/restock_coasters.py) [`restock_coasters`](../tasks/config/restock_coasters.yaml) | 看不准 | 6 / 90 s | 1 或 2 块原库存 × 再补 1、2 或 3 块。平视前侧绿线和现有堆高。 | 任意备用件都可选。每层厚 10 mm，需逐层承重并正放，原库存留底，余件平放在桌上。 [建模](../code_assets_gen/objects/coasters.py) |
| 将可调量具设到 50 mL [`SetDosingVolume`](../tasks/definitions/set_dosing_volume.py) [`set_dosing_volume`](../tasks/config/set_dosing_volume.yaml) | 看不准 | 6 / 40 s | 3 种零位 × 2 个推杆起点。外尺刻度随内部基准移动，需看清后方指针与 50 mL 刻线的相对位置。 | 推动空量具的活塞。按内径和行程计算标称容量，松手后保持在 50 ± 1.5 mL。 [建模](../code_assets_gen/objects/dosing_gauge.py) |
| 定时器调到 20 分钟 [`SetTimerDial`](../tasks/definitions/set_timer_dial.py) [`set_timer_dial`](../tasks/config/set_timer_dial.yaml) | 看不准 | 6 / 40 s | 30、60、120 分钟三种量程 × 2 种起始指向。读刻度后选择旋钮角度。 | 真实旋钮转到目标刻度，角误差 ≤2.8°，释放并稳定。 [建模](../code_assets_gen/objects/set_timer_dial.py) |
| 定长靠料 [`SetLengthStop`](../tasks/definitions/set_length_stop.py) [`set_length_stop`](../tasks/config/set_length_stop.yaml) | 看不准 | 6 / 60 s | 3 个刻尺基准 × 2 个挡块起点。从侧面读红色游标，判断型材端面是否贴齐。 | 调至 100 ± 1.5 mm，夹起方铝管，白线之间落座，与挡块有接触且整个端面缝隙 ≤1.2 mm。 [建模](../code_assets_gen/objects/set_length_stop.py) |

## 动态反馈与跨视角推理

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 游码配平 [`BalanceScale`](../tasks/definitions/balance_scale.py) [`balance_scale`](../tasks/config/balance_scale.yaml) | 信息隐藏 | 6 / 50 s | 3 个密封载荷 × 2 个游码起点。天平横放。指针碰到限位时只能看出偏向，试移游码，等红针稳定后再修正。 | 接触并调整游码，松手后横梁偏角 ≤0.68°，低速稳定至少 0.75 s。 [建模](../code_assets_gen/objects/balance_scale.py) |
| 滑杯接滚珠 [`CatchMarble`](../tasks/definitions/catch_marble.py) [`catch_marble`](../tasks/config/catch_marble.yaml) | 信息隐藏 | 6 / 45 s | 3 条隐藏通道 × 2 个接杯初位。先选看窗的角度，再择时放球并根据出口滑杯。 | 拉闸、球经过分流段和出口、接杯移动并接住，最后由杯底支撑。直接碰球或错过杯口失败。 [建模](../code_assets_gen/objects/marble_run.py) |
| 补齐骨牌链 [`CompleteDominoChain`](../tasks/definitions/complete_domino_chain.py) [`complete_domino_chain`](../tasks/config/complete_domino_chain.yaml) | 信息隐藏 | 32 / 40 s | 4 组可见排列 × 8 种有序答案。牌座与备选牌横向排列。开口分别朝左、朝右，单看一端仍有两个候选。 | 夹起正确骨牌，正面朝上且两端方向匹配，完整落在标框内并释放。其他牌和牌座保持原位。 [建模](../code_assets_gen/objects/domino.py) |

## 反光与表面检查

| 任务与配置 | 主要困难 | 布局数 / 时限 | 观察如何改变决策 | 关键判据与模型 |
| --- | --- | ---: | --- | --- |
| 按提示卡调节双路音量 [`SetAudioMix`](../tasks/definitions/set_audio_mix.py) [`set_audio_mix`](../tasks/config/set_audio_mix.yaml) | 反光遮字 | 16 / 60 s | 两个推子都从 5 出发。避开亮斑，分别读出 MIC、MUSIC 各取 2、4、6、8 之一的目标。 | 两个推子都有真实接触，松手后各自读数误差 ≤0.3 格并稳定 0.5 s。[建模](../code_assets_gen/objects/set_audio_mix.py) |
| 满电电池装盒 [`PackSpareBattery`](../tasks/definitions/pack_spare_battery.py) [`pack_spare_battery`](../tasks/config/pack_spare_battery.yaml) | 反光遮图形 | 12 / 60 s | 3 个满电位置 × 2 个收纳盒位置 × 2 种盒子朝向。看清四格图标对应哪块电池，再对齐两条黄色极性标记。 | 夹起至少 14 mm，正面朝上，朝向误差 ≤7.5°，落入泡棉槽，另两块位移各 ≤5 mm。[建模](../code_assets_gen/objects/spare_battery.py) |
| 按图卡搭木屋 [`BuildCardHouse`](../tasks/definitions/build_card_house.py) [`build_card_house`](../tasks/config/build_card_house.yaml) | 反光遮图样 | 16 / 96 s | 4 种图样 × 2 种墙块初始顺序 × 2 个屋顶起点。看清带窗蓝墙、带门黄墙的顺序和烟囱朝向，在白框上搭出同样的房子。 | 三件各夹起至少 14 mm。两墙落板，屋顶同时由两墙支撑。每件水平偏差 ≤4 mm、朝向误差 ≤8°，松手稳定 0.5 s。[建模](../code_assets_gen/objects/card_house.py) |
| 标记磨损样片 [`MarkSurfaceDefect`](../tasks/definitions/mark_surface_defect.py) [`mark_surface_defect`](../tasks/config/mark_surface_defect.yaml) | 借倒影找异常 | 6 / 48 s | 3 个磨损位置 × 2 个标记块初位。让灯带倒影依次经过三块底色相同的样片，寻找使边缘断裂的擦痕。 | 提起标记块至少 18 mm，白叉朝上，外沿完整进入对应的 46 mm 方槽，支撑力 ≥0.06 N，稳定 0.5 s。[建模](../code_assets_gen/objects/inspection.py) |

四项都使用[固定灯具](scenes.md)。调音、装电池和检查磨损使用 `bench_key` 或 `inspection_bars`，搭木屋使用专属灯具 `card_spot`。回合中灯位与曝光固定。高光随观察方向变化，机位、亮斑面积和观察时长均不计分。

### 桌面拼搭怎样算放稳

木屋的两块墙和三角柱屋顶各自独立。底板上的白框是平面标记，放下后靠重力、摩擦和接触保持位置。两块墙的正反面都印有相同图案，转半圈仍可接受。屋顶的立体烟囱必须在图示一侧。判分检查两墙各自承重、屋顶同时压在两墙上，以及三件均已松开。屋顶架空、只搭住一面墙或仍靠夹爪扶住都无法通过。

## 选题与建模边界

- 反光题覆盖读数、选件、照图搭建和表面检查。调音台不产生声音，充电状态由图形表示，擦痕通过局部法线与粗糙度模拟。
- 给量筒定量倒液的例子在这里采用了空量具调容的形式。它保留平视读刻度和微调行程的需求，没有模拟液面、黏度、倾倒或溢出。定时器考查机械设定，复位面板考查选择、按住和回弹，未实现倒计时或电路响应。
- USB 评机械插接，滤芯评换件和方向，不模拟电信号或空气流动。印章首次压紧且印面平贴箱盖时，箱盖按实际位置与方向显示箭头。评分另查受力、持续时间和滑移，未模拟油墨扩散。胶垫、茶叶填充、锁住的卷带和破损封环采用刚体近似。
- 所有任务物体都由[参数化代码](../code_assets_gen/objects)生成。仿真从 USD 加载几何、质量和接触参数。`properties.yaml` 记录简短描述及导出参数，USD 图层文档保留假设和来源。摩擦、阻尼、回弹等含工程估计，未经逐件实物标定。详见[材质与物体说明](materials.md)。
- 默认布局用于可重复的场景内比较，不能替代 VLA 实验、真人可完成率或跨环境测试。参见[主动感知设计与论文分析](active_perception.md)、[评测接口](evaluation.md)和[新增任务流程](task_workflow.md)。
