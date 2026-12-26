# 流萤「春日手信」表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘，主题为流萤官方时装「春日手信」。
产物：`../dist/vela_firefly.bin`（495,443 字节，普通表盘资源，**不是固件**），表盘 ID `120917399902`，标题「流萤」。

![preview](assets/preview.png)

## 屏幕尺寸说明

小米手环 9 Pro 官方规格为 1.74 英寸 AMOLED **336×480** 矩形方屏（宽高比 0.7，不是 1:1 正方形）；
本表盘、背景图和预览图均严格为 **336×480**。仓库里 466×466 的画面只来自 Vela 手表模拟器（Watch S4 镜像），
模拟器截图仅用于检查 Lua 渲染与交互，真机按 336×480 全屏显示。

## 设计

- **全屏柔光插画**：2x.nz Anima 生成的樱花大道流萤竖图（`assets/firefly_spring_ai.jpg`），
  以「柔焦虚化背景 + 羽化边缘人物层」合成 336×480 全屏背景，无硬边拼接、无暗色卡片、无厚重白栏。
- **角落胶囊**：
  - 左上：半透明奶油色「运动」胶囊（青绿跑步图标 + 深松绿文字）
  - 左下：同款「设置」胶囊（金色齿轮图标 + 深松绿文字）
- **右上悬浮时钟**：日期 + 星期（12px，右对齐 x=314）、`HH:MM`（34px 深松绿）、`:SS`（16px 暖金，基线对齐、固定槽位）、
  短金色装饰线，背后加羽化奶油色柔光（无边界、无黑框）。
- **右下运动数据（已放大）**：火焰 + 卡路里、脚印 + 步数，数值字号 **18px → 20px**、图标 **18px → 20px**；
  两行分别是独立的点击区域，可打开表盘内「卡路里」/「步数」详情界面。
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，青/金色；按参考方案整体压暗到 **0.62**。
- **亮屏渐显**：参考 [jeremisty99/miband9pro-brightness-fade](https://github.com/jeremisty99/miband9pro-brightness-fade)，
  不再是「全黑再淡入」，而是从 97/255 黑度平滑升到全亮（详见下文）。

## 亮屏渐显（参考 brightness-fade）

旧实现：`255 → 0` 全黑遮罩 150ms 淡出，抬腕先闪黑、再变亮，观感差。
现按参考仓库的「AOD 素材亮度 × 系数 ↔ 遮罩起点」配对方案改造：

| 参数 | 本表盘 | 说明 |
| --- | --- | --- |
| AOD 亮度系数 | **0.62** | 原生 AOD 调色板 RGB 整体 ×0.62，最亮数字 255→158 |
| `START_OPA` | **97** | `255 × (1−0.62)=97`，主屏首帧不再全黑 |
| `FRAMES` / `PERIOD` | **13 / 15ms** | `step=8`，13 帧（97,89,…,1），约 **195ms**；比参考仓库的 320ms 更短 |
| `MIN_OPA` | **1** | 末帧 `1→0`，收尾不突变 |
| 点击处理 | `CLICKABLE` 关闭 + `EVENT_BUBBLE` + `park_veil()` | 遮罩不拦截触摸；结束后移出屏幕并隐藏 |
| 熄屏预置 | `arm_veil()` | 熄屏/AOD 时预置 `bg_opa=97` 的全屏遮罩，下次点亮首帧即衔接 |

实测点亮序列（见 `screenshots/wake_fade_sequence.png`，亮度为 336×466 设计区 RGB 均值）：

- AOD 息屏：均值 `2.5 / 5.2 / 5.0`（已压暗）
- 亮屏首帧（273ms 截图，受模拟器截图延迟影响）：`121.9 / 114.4 / 110.8`（约为全亮的 62% 起点，非黑屏）
- 渐亮中：`134.3 / 126.0 / 122.0`
- 全亮：`152.8 / 143.3 / 138.8`

亮度单调上升，没有「黑闪」或「先亮后暗」的下凹。日志：`Screen state: AOD-->ON` → `pageOnResume` → 无 Lua 错误。

## 布局与交互

### 原生 `Sec[9]` 热区（已放大，互不重叠）

| 区域 | 热区 `(x,y,w,h)` | 显示 | 点击动作 | 应用码 |
| --- | --- | --- | --- | --- |
| 左上胶囊 | `(4,6,102,56)` | 运动（跑步图标 + 文字） | 打开运动 | `0x10f2` |
| 右上日期 | `(150,6,178,34)` | 日期/星期 | 打开闹钟 | `0x1282` |
| 右上时钟 | `(144,40,116,70)` | `HH:MM` | 打开闹钟 | `0x1282` |
| 右上秒 | `(262,40,72,70)` | 金色 `:SS` | 打开计时器 | `0x1262` |
| 左下胶囊 | `(4,420,102,54)` | 设置（齿轮图标 + 文字） | 打开设置 | `0x1162` |

热区比上一版整体放大约一圈（例如运动 88×44→102×56、设置 88×44→102×54、时钟 104×64→116×70、秒 66×64→72×70），
但仍紧贴对应视觉元素，不覆盖相邻区域；`verify_face.py` 会检查热区在 336×480 内且两两不重叠。
每个热区仍使用独立的 `Sec[2]` 透明图 ID（不能共用，否则原生渲染器会把不同热区绑到同一个对象）。

### 右下角卡路里 / 步数（Lua 点击区 + 表盘内独立详情页）

| 区域 | Lua 热区 `(x,y,w,h)` | 显示 | 点击动作 |
| --- | --- | --- | --- |
| 右下第一行 | `(216,388,114,42)` | 火焰 + 卡路里数值（20px） | 打开「卡路里」详情界面 |
| 右下第二行 | `(216,431,114,42)` | 脚印 + 步数数值（20px） | 打开「步数」详情界面 |

说明：手环 9 Pro 的表盘原生跳转记录只支持 16 位系统应用编号，步数/活力指标共用 `0x113`（只能打开「活力指标」首页，
没有直达卡路里/步数子页的参数；已通过固件/模拟器实测确认）。因此这两个入口做成**表盘内独立详情界面**，满足
「点步数进步数界面、点卡路里进卡路里界面」：

- 深松绿全屏详情页：标题「步数 / 卡路里」、副标题「今日步数 / 今日消耗」、大号当前值 + 单位（步 / 千卡）、
  目标（`healthStepTarget` / `healthCalorieTarget`）、进度条与完成百分比（由当前值/目标计算，缺目标时用
  `healthStepProgress` / `healthCalorieProgress`）。
- 底部奶油色「返回」胶囊，点击返回主屏；点击详情页空白处也返回。
- 数据全部来自 `dataman` 实时订阅（`healthStepCount` / `healthCalorie` / `healthStepTarget` / `healthCalorieTarget` /
  `healthStepProgress` / `healthCalorieProgress`）。
- 详情页内容位于 y≥112，避开顶部/左下的原生 `Sec[9]` 热区；返回请点底部「返回」或空白处。

模拟器实拍：`screenshots/emulator_detail_calories.png`、`screenshots/emulator_detail_steps.png`。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里/目标订阅、参考方案的 13×15ms 渐显、步骤/卡路里详情页、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：生成全屏背景（柔焦底+羽化人物）、柔光、胶囊、20px 图标与预览图
- `assets/firefly_spring_ai.jpg`：2x.nz Anima 生成的 832×1216 樱花大道流萤原图
- `assets/background.png`：336×480 主屏背景（含胶囊、图标、柔光）
- `assets/preview.png`：带示例时间/日期/步数/卡路里的 336×480 预览图
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建表盘二进制（AOD 调色板 ×0.62、放大热区）
- `verify_face.py`：结构校验脚本（热区不重叠、Lua 参数/详情页、AOD 压暗等）
- `screenshots/`：主屏、卡路里/步数详情、压暗 AOD、亮屏渐显序列

图标（跑步/齿轮/火焰/脚印）由 `make_assets.py` 用 Pillow 自绘。

## 构建

```bash
cd /root/workspace/xiaomibandmusic
python3 watchface-firefly/make_assets.py
python3 watchface-firefly/build_face.py
python3 watchface-firefly/verify_face.py dist/vela_firefly.bin
```

可选参数：

```bash
# 同时生成模拟器部署目录（模拟器 LVGL v9，bg.bin 用 v9 ARGB8888）
python3 watchface-firefly/build_face.py --emu-dir /tmp/firefly_emu
```

输出：`dist/vela_firefly.bin`，表盘 ID `120917399902`，标题 `流萤`。

## 真机安装

1. 手机打开 AstroBox 或「表盘自定义工具」，连接手环（无需刷固件）。
2. 选择**本地安装表盘** → 选择 `dist/vela_firefly.bin`。
3. 安装后在表盘列表选择「流萤」。
4. 息屏显示：在手表系统设置中开启息屏显示/AOD；表盘二进制已包含主屏 + AOD 两个 face（`faceCount=2`、`feature=0x06`）。
5. 点击时间/日期→闹钟，点击金色秒→计时器，左上→运动，左下→设置；右下卡路里/步数→对应详情界面。

> 这是普通表盘文件，不修改固件、不写 `/dev/flash_ap`；不要和之前的固件修补混淆。

## 技术细节（n67）

- **主屏图片格式**：n67 固件使用 LVGL v8，Lua `lvgl.Image` 读取 `_lua/theme1/bg.bin`。
  这里使用 LVGL v8 I8 索引图（`cf=0x0a`，4 字节头 + 1024 字节 BGRA 调色板 + 8 位索引），336×480 量化后 162,308 字节。
- **原生图片块格式**：预览/原生 AOD/热区透明图使用 `0x00000410`（RLE 压缩 I8 索引图：
  12 字节块头 + `e0 21 a5 5a` + `u32(1 | raw_len<<4)` + LVGL RLE 数据）。
- **AOD 压暗**：`build_face.py` 的 `recolor_aod_lists()` / `recolor_aod_list_payload()` 在青/金重着色后调用
  `dim_palette_bgra(pal, 0.62)`，只缩放 RGB、保持 alpha；AOD 数字最亮通道 255→158。
- **渐显**：`veil` 为全屏黑对象，`bg_opa` 初始 `START_OPA=97`；`veil_timer` 每 15ms 把 `bg_opa` 设为
  `97,89,81,73,65,57,49,41,33,25,17,9,1`（13 帧），下一拍暂停并 `park_veil()`（`bg_opa=0`、`1×1`、移到 `-10,-10`、`HIDDEN`）。
  熄屏/AOD 时 `arm_veil()` 预置 97 并暂停，保证下次点亮首帧即被 97/255 遮罩盖住。
- **点击**：`veil` 关闭 `CLICKABLE`、开启 `EVENT_BUBBLE`，并停在屏幕外；Lua 卡路里/步数点击区与详情页返回按钮独立可点，
  与原生 `Sec[9]` 热区不重叠。
- **数据**：`dataman.subscribe` 订阅 `timeHour/timeMinute/timeSecond/dateYear/dateMonth/dateDay/dateWeek`、
  `healthStepCount`、`healthCalorie`、`healthStepTarget`、`healthCalorieTarget`、`healthStepProgress`、`healthCalorieProgress`
  （值 `// 256` 解码，带 `0x7FFF0000` 哨兵过滤）。

## 模拟器验证记录

环境：Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466 圆屏；n67 设计 336×480 位于左上角）。

- **亮屏渐显**：`persist.screen.aod_mode=2` 进入 AOD（截图 `screenshots/emulator_aod.png`，调色板已压暗）；
  发送电源键 `AOD-->ON` 后抓帧，亮度均值 `AOD 2.5 → 首帧 121.9 → 渐亮 134.3 → 全亮 152.8`（见 `screenshots/wake_fade_sequence.png`），
  无黑闪、无下凹，`pageOnResume` 正常，无 Lua 报错。
- **卡路里/步数界面**：直接点右下卡路里热区（模拟器离散触点 `g=(4,6)`）打开卡路里详情，显示目标 `400 千卡`、`完成 0%`；
  步数详情用临时上移的同尺寸热区实测，显示目标 `6000 步`、`完成 0%`；点「返回」(`g=(3,6)`) 回到主屏。
- **原生热区**：放大后的正式包直接实测 `HH:MM` → `com.xiaomi.miwear.alarm`、金色秒 → `com.xiaomi.miwear.timer`
  （`start_source=9`）；另用同一构建器把 5 个相同应用码热区移到模拟器圆屏内的离散触点逐个实测，依次打开
  `com.xiaomi.miwear.sports` / `alarm` / `timer` / `alarm` / `settings`（均 `start_source=9`）。
- **结构校验**：`verify_face.py` 通过：主屏 + AOD、预览、Lua+bg、每热区独立 `Sec[2]`、`Sec[9]` 应用码、
  热区放大后不重叠、Lua 含 `START_OPA=97/FRAMES=13/PERIOD=15/MIN_OPA=1/park_veil` 与详情页、AOD 调色板最亮 158。

## 下载

- 表盘：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_firefly.bin>
- 预览：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_firefly_preview.png>
- 表盘 ID：`120917399902`
- 大小：495,443 字节
- SHA-256：`3cef7ccf7b88e618de8bea59e2da92073e78f145baae32cf07e6bd579390a51b`
