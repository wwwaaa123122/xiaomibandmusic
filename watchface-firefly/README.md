# 流萤「春日手信」表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘，主题为流萤官方时装「春日手信」。
产物：`../dist/vela_firefly.bin`（488,661 字节，普通表盘资源，**不是固件**），表盘 ID `990000001`，标题「流萤」。

![preview](assets/preview.png)

## 屏幕尺寸说明

小米手环 9 Pro 官方规格为 1.74 英寸 AMOLED **336×480** 矩形方屏（宽高比 0.7，不是 1:1 正方形）；
本表盘、背景图和预览图均严格为 **336×480**。仓库里 466×466 的画面只来自 Vela 手表模拟器（Watch S4 镜像），
模拟器截图仅用于检查 Lua 渲染与交互，真机按 336×480 全屏显示。

## 设计

- **全屏柔光插画**：2x.nz Anima 生成的樱花大道流萤竖图（`assets/firefly_spring_ai.jpg`），
  以「柔焦虚化背景 + 羽化边缘人物层」合成 336×480 全屏背景，无硬边拼接、无暗色卡片、无厚重白栏。
- **圆形透明按钮**：
  - 左上：圆形「运动」按钮（近透明圆底 + 全白跑步图标，无文字）
  - 左下：同款圆形「设置」按钮（近透明圆底 + 全白齿轮图标，无文字）
- **右上悬浮时钟**：`HH:MM`（34px 深松绿）、`:SS`（16px 暖金，基线对齐、固定槽位）；下方是「几号 + 英文星期缩写」
  （13px，如 `27 SUN`），右边缘与秒的右边缘对齐（x=289）；无金色装饰线，背后加羽化奶油色柔光（无边界、无黑框）。
- **右下运动数据（已放大）**：火焰 + 卡路里、脚印 + 步数，数值字号 **18px → 20px**、图标 **18px → 20px**；
  两行都是原生 `Sec[9]` 点击区，点击后**原生跳转**到系统「活力指标」应用。
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，青/金色；按参考方案整体压暗到 **0.62**。
- **亮屏渐显**：参考 [jeremisty99/miband9pro-brightness-fade](https://github.com/jeremisty99/miband9pro-brightness-fade)，
  不再是「全黑再淡入」，而是从 97/255 黑度平滑升到全亮。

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
- 亮屏首帧：`121.9 / 114.4 / 110.8`（约全亮的 62% 起点，非黑屏）
- 渐亮中：`134.3 / 126.0 / 122.0`
- 全亮：`152.8 / 143.3 / 138.8`

亮度单调上升，没有「黑闪」或「先亮后暗」的下凹。日志：`Screen state: AOD-->ON` → `pageOnResume` → 无 Lua 错误。

## 布局与交互

### 原生 `Sec[9]` 热区（进一步放大，互不重叠）

| 区域 | 热区 `(x,y,w,h)` | 显示 | 点击动作 | 系统应用编号 / 应用码 |
| --- | --- | --- | --- | --- |
| 左上圆形按钮 | `(2,2,118,70)` | 白色跑步图标（无文字） | 打开运动 | `0x10f2` / `0x10f3` |
| 右上时钟 | `(132,2,128,82)` | `HH:MM` | 打开闹钟 | `0x1282` / `0x1283` |
| 右上秒 | `(260,2,76,82)` | 金色 `:SS` | 打开计时器 | `0x1262` / `0x1263` |
| 时钟下方日期 | `(200,84,136,40)` | `27 SUN`（几号 + 英文星期） | 打开闹钟 | `0x1282` / `0x1283` |
| 左下圆形按钮 | `(2,412,112,66)` | 白色齿轮图标（无文字） | 打开设置 | `0x1162` / `0x1163` |
| 右下第一行 | `(200,376,134,52)` | 火焰 + 卡路里数值（20px） | 打开活力指标 | `0x1132` / `0x1133` |
| 右下第二行 | `(200,428,134,52)` | 脚印 + 步数数值（20px） | 打开活力指标 | `0x1132` / `0x1133` |

热区继续保持宽松（运动 118×70、时钟 128×82、秒 76×82、日期 136×40、设置 112×66、卡路里/步数 134×52），
互不重叠，`verify_face.py` 会校验。

### 重要修复：n67 原生热区宽高字段是反的

实测发现 n67 原生 action widget 把 `Sec[9]` 记录末尾两个 u16 字段按 **(height, width)** 解释为点击区尺寸：
之前按文档写 `(w, h)`，实际命中区被转置成 `h 宽 × w 高`——例如日期热区变成 `42×198`（横向只覆盖 x=136..178，
根本盖不到右侧日期文字），卡路里热区变成 `52×134`（只覆盖左侧一小条），所以点击区域一直偏小/错位。
现在 `build_face.py` 写入 `(h, w)`，原生命中区正好等于设计的 `(w, h)`；`verify_face.py` 会断言该字段顺序与透明图尺寸。

### 步数 / 卡路里：原生跳转说明

- 两个入口都是**原生 `Sec[9]` 跳转**（应用码 `0x1133`，对应系统应用编号 `0x113` = `com.xiaomi.miwear.activities` 活力指标），
  点击直接进入系统应用，不再使用表盘内 Lua 详情页。
- 9 Pro 固件的跳转表里步数和卡路里共用同一个系统应用编号 `0x113`，没有直达子页的参数或独立编号；
  实测 `0x1133/0x1137/0x113b/0x113c/0x113f` 等变体都只打开活力指标首页 `{19,0}`。
  进入后**上滑一次是「卡路里」页，再上滑一次是「步数」页**（活力指标页内纵向翻页）。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里订阅、参考方案的 13×15ms 渐显、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：生成全屏背景（柔焦底+羽化人物）、柔光、圆形透明按钮 + 白色图标、20px 数据图标与预览图
- `assets/firefly_spring_ai.jpg`：2x.nz Anima 生成的 832×1216 樱花大道流萤原图
- `assets/background.png`：336×480 主屏背景（含胶囊、图标、柔光）
- `assets/preview.png`：带示例时间/日期/步数/卡路里的 336×480 预览图
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建表盘二进制（9 位表盘 ID、7 个原生热区、AOD 调色板 ×0.62）
- `verify_face.py`：结构校验脚本（热区不重叠、Sec[9] 宽高字段顺序、Lua 参数、AOD 压暗等）
- `screenshots/`：主屏、压暗 AOD、亮屏渐显序列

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

输出：`dist/vela_firefly.bin`，表盘 ID `990000001`（9 位，社区自定义表盘 ID，与白子 `990000002` 不冲突），标题 `流萤`。

## 真机安装

1. 手机打开 AstroBox 或「表盘自定义工具」，连接手环（无需刷固件）。
2. 选择**本地安装表盘** → 选择 `dist/vela_firefly.bin`。
3. 安装后在表盘列表选择「流萤」。
4. 息屏显示：在手表系统设置中开启息屏显示/AOD；表盘二进制已包含主屏 + AOD 两个 face（`faceCount=2`、`feature=0x06`）。
5. 点击时间或下方日期→闹钟，点击金色秒→计时器，左上圆形按钮→运动，左下圆形按钮→设置；右下卡路里/步数→原生打开「活力指标」应用。
6. 若之前装过旧 ID（`120917399902`）的版本，可在表盘列表删除旧条目；新版本使用独立 ID，不再与白子互相覆盖。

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
- **点击**：`veil` 关闭 `CLICKABLE`、开启 `EVENT_BUBBLE`，并停在屏幕外；7 个热区全部是原生 `Sec[9]`，
  每个热区有独立 `Sec[2]` 透明图 ID，`Sec[9]` 末尾尺寸字段按 `(h, w)` 写入以抵消固件的宽高转置。
- **数据**：`dataman.subscribe` 订阅 `timeHour/timeMinute/timeSecond/dateYear/dateMonth/dateDay/dateWeek`、
  `healthStepCount`、`healthCalorie`（值 `// 256` 解码，带 `0x7FFF0000` 哨兵过滤）。

## 模拟器验证记录

环境：Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466 圆屏；n67 设计 336×480 位于左上角）。

- **独立 ID 共存**：流萤 `990000001` 与白子 `990000002` 同时放在模拟器 `market/` 与 `watchface_list` 中，分别设为当前表盘均可正常加载
  （日志 `create watchface(990000001)` / `create watchface(990000002)`），目录互不覆盖。
- **亮屏渐显**：`persist.screen.aod_mode=2` 进入 AOD（截图 `screenshots/emulator_aod.png`，调色板已压暗）；
  发送电源键 `AOD-->ON` 后抓帧，亮度均值 `AOD 2.5 → 首帧 121.9 → 渐亮 134.3 → 全亮 152.8`（见 `screenshots/wake_fade_sequence.png`），
  无黑闪、无下凹，`pageOnResume` 正常，无 Lua 报错。
- **原生热区（正式包直接实测）**：
  - 右下卡路里/步数行 `g=(4,6)` → `com.xiaomi.miwear.activities`（`start_source=9`）
  - 左下设置 `g=(1,6)` → `com.xiaomi.miwear.settings`
  - 左上运动 `g=(1,1)` → `com.xiaomi.miwear.sports`
  - 时钟 `g=(3,1)` → `com.xiaomi.miwear.alarm`
  - 秒 `g=(4,1)` → `com.xiaomi.miwear.timer`
  - 日期（与时钟共用闹钟码）与步数（与卡路里共用活力指标码）已通过同构建器移到圆屏离散触点实测；7 个应用码全部 `start_source=9`。
- **结构校验**：`verify_face.py` 通过：主屏 + AOD、预览、Lua+bg、7 个热区独立 `Sec[2]`、`Sec[9]` 应用码与 `(h,w)` 字段顺序、
  热区放大后不重叠、Lua 含 `START_OPA=97/FRAMES=13/PERIOD=15/MIN_OPA=1/park_veil`、AOD 调色板最亮 158。

## 下载

- 表盘：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_firefly.bin>
- 预览：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_firefly_preview.png>
- 表盘 ID：`990000001`（9 位独立 ID，避免与白子互相覆盖）
- 大小：488,661 字节
- SHA-256：`bc66b7d438f62bc2e3ec906a662da09f5a275e844a4378fb7fdf9cb2470fcb12`
