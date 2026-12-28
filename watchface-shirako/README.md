# 白子 NEO（SHIROKO NEO）现代二次元悬浮 HUD 表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）重新设计的独立 Lua 表盘：
沿用用户正在使用的两张白子插画（黑袜 / 白袜）作为全屏背景，主屏采用**无边框、无卡片**的
现代二次元悬浮 HUD：图标与数据沿左侧竖排，右上角只保留悬浮时间/日期，把人物主体完整让出来。

本目录目前保留**两版可下载表盘**（不同表盘 ID，可同时安装对比）：

| 版本 | 文件 | 表盘 ID / 标题 | 大小 | SHA-256 |
| --- | --- | --- | --- | --- |
| **竖排时间版（v4 + 极简白字 AOD）** | `../dist/vela_shirako.bin` | `990000004` / **白子 NEO 竖** | 563,425 字节 | `8860e7158cb3774d30da1412a63015f8ccfe9e6554aa0de3b639b2ed2a692b1f` |
| **横排时间版（v3 + 极简白字 AOD）** | `../dist/vela_shirako_flat.bin` | `990000003` / **白子 NEO** | 561,177 字节 | `6b77da26f5ef1f21ccfd45b9e55954f8ae3ab72501fb8a5a9845643e18b46de4` |

- 竖排版下载：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_shirako.bin>
- 横排版下载：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_shirako_flat.bin>
- 预览：`../dist/vela_shirako_preview.png`（竖排版）、`../dist/vela_shirako_flat_preview.png`（横排版）
- 横排版提交：`812ecdf`（主屏布局）；极简白字 AOD 为两版共用，随本次提交更新。

![双样式预览（竖排时间版）](assets/preview.png)

![主屏黑袜（竖排时间版）](screenshots/emulator_main_black.png)

## AOD 极简白字改版（两版共用）

- **数字缩小**：`HH:MM` 从 60×104 空心霓虹管改为 **38×64 实心圆角七段白字**，居中排在 `y=176..240`。
- **纯白高对比**：时间、冒号、日期、斜杠、星期全部使用中性白 `RGB(158,158,158)`（即 255×0.62），
  不再用青色/珊瑚色，室外强光下比旧版更清楚。
- **只加日期和星期**：`HH:MM` 下方一行 `MM/DD WWW`（20×28 点阵日期 + 10×24 斜杠 + 40×16 星期），
  删除了旧 AOD 的光环、`SHIROKO / ABYDOS` 字标、日期徽章、底部彩条等全部装饰，黑底上只留时间 + 日期 + 星期。
- **更省电**：代表性画面（`23:50 / 12/28 SUN`）亮像素 **4,395 px = 2.73%**（旧版 6.92%），最亮通道 **158**。

## v4 改版要点（竖排时间版）

- **时间竖着排**：右上角一列三行，一行 `HH`、一行 `MM`、一行 `SS`（青色），全部右对齐到 `x=326`；
  `HH`/`MM` 白色 46px，`SS` 青色 46px，不加冒号、不加框。
- **月份/日期/星期放一行**：`SS` 下方一行 `MM/DD WWW`（14px 浅蓝，如 `12/28 MON`），右对齐；
  背后加一小块无边界羽化暗角，保证压在浅色头发上仍然清晰。
- 保留 v3 的全部清理：纯白跑步图标（无圆框/无文字）、齿轮无蓝点、右上无英文、右侧无橙点。
- 表盘 ID 改为 `990000004`、标题「白子 NEO 竖」，与横排版 `990000003` 互不覆盖，可同时安装。
- 右上时间/秒/日期热区随之改为竖排布局：`HH+MM` → 闹钟、`SS` → 计时器、日期行 → 闹钟；
  模拟器网格点 `g=(4,2)` 可直接命中真实计时器热区并实测打开 `timer`。

## v3 改版要点（横排时间版，已保存在 `dist/vela_shirako_flat.bin`）

1. **运动按钮去掉蓝色圆框**：左上角只剩纯白跑步图标（30px + 柔和投影），没有圆框、没有文字、没有箭头。
2. **设置图标右下角蓝点删除**：左下只剩纯白齿轮图标。
3. **右上角英文全部删除**：去掉 `SHIROKO / ABYDOS` 微字标与旁边珊瑚菱形，时钟整体上移。
4. **中部右侧橙点删除**：只保留右侧空白处的青色小四角星。
5. 时间保持横排：`HH:MM`（40px 白）+ `:SS`（17px 青）+ 下方 `MM/DD WWW`（13px）。

## v2 改版要点（背景）

1. **图标不挡人物主体，改为竖排**：取消横跨底部的 Dock；运动、电量、天气、步数、千卡、心率、设置
   全部收进左侧窄栏（`x=8..64`），落在 SCALE 大楼/栏杆/裙摆边缘上，不遮脸、不遮水手服、不遮主体。
2. **去掉丑框**：删除所有矩形玻璃卡片、状态胶囊、底部 Dock、矩形渐变按钮等；文字与图标直接浮在原画上，
   只用**无边界羽化暗角**（左缘 + 右上角 + 日期区 + 左下角）保证可读性。

## 设计概念

- **主色**：电光青 `#22D3EE` / `#67E8F9`、珊瑚 `#FF8A7A`、粉 `#FF9AC2`、纯白文字、深海军蓝羽化暗角。
- **无框悬浮**：没有卡片、没有描边矩形、没有 Dock；信息像手游 HUD 一样直接浮在画面上。
- **双风格背景**：用户提供的两张 1050×1498 白子插画（黑袜 / 白袜），按 0.7 宽高比无拉伸裁切为
  336×480 全屏；仅做轻微色彩/对比增强、柔光与羽化暗角。本次没有调用 2x.nz 重新生图。
- **无字体依赖**：主屏动态文字使用设备内置 `MiSans-Demibold`；AOD 全部由 Pillow 几何图元与内置
  5×7 点阵生成，`build_face.py` 可在无 `/tmp/fonts` 的 CI 环境重建。

## 主屏布局（竖排时间版，336×480）

| 区域 | 位置 | 内容 | 是否动态 |
| --- | --- | --- | --- |
| 左上 SPORT 图标 | 圆心 `(36,36)`，30px | 纯白跑步图标 + 柔和投影，**无圆框、无文字** | 静态（原生热区） |
| 电量行 | 图标 `(11,77)`，文字 `x=33,y=75` | 电池图标 + `78%` | 电量/充电动态 |
| 天气行 | 图标 `(12,101)`，文字 `x=33,y=100` | 太阳图标 + `18°C` | 天气动态 |
| 步数块 | 图标 `(10,136)`，标签 `(28,137)`，数值 `(8,151)`，进度条 `y=181` | 脚印 + 「步数」+ 22px 数值 + 54×3 细进度条 | 数值/进度条动态 |
| 千卡块 | 图标 `(10,198)`，标签 `(28,199)`，数值 `(8,213)` | 火焰 + 「千卡」+ 22px 数值 | 数值动态 |
| 心率块 | 图标 `(10,260)`，标签 `(28,261)`，数值 `(8,275)` | 心电图标 + 「心率」+ 22px 数值 | 数值动态 |
| 左下设置 | 圆心 `(36,438)` | 纯白齿轮图标，**无蓝点、无圆框/方框** | 静态（原生热区） |
| 右上竖排时间 | 右缘 `x=326`；`HH` 46px `y=8`；`MM` 46px `y=56`；`SS` 46px 青色 `y=104`；日期 14px `y=158` | 一行 `HH`、一行 `MM`、一行 `SS`；下方一行 `MM/DD WWW`；无英文微字标 | 时间/日期动态 |
| 装饰 | 右侧 `(317,208)` | 青色四角星（无橙点） | 静态 |

### 动态数据（全部走顶层 `sub()` 辅助函数，仅 1 处 `dataman.subscribe`）

| 数据 | dataman 键 | 范围 / 说明 |
| --- | --- | --- |
| 时 / 分 / 秒 | `timeHour` / `timeMinute` / `timeSecond` | 三行分别 `%02d` 显示 |
| 月 / 日 / 星期 | `dateMonth` / `dateDay` / `dateWeek` | 日期行 `MM/DD SUN..SAT` |
| 步数 | `healthStepCount` | 0–500000 |
| 步数目标进度 | `healthStepProgress` | 0–100；无值时按 `步数 / 8000` 回退 |
| 卡路里 | `healthCalorie`，1.5s 无值回退 `healthCalorieValue` | 0–100000 |
| 心率 | `healthHeartRate` | 20–300，未测量时显示 `--` |
| 电量 / 充电 | `systemStatusBattery` / `systemStatusCharge` | 0–100 / 0–1；充电时电量文字变青色 |
| 天气温度 | `weatherCurrentTemperature` | -99–99°C，支持负温度补码；无数据时 `--°C` |

- 步数进度条是 Lua `lvgl.Object` 动态细条（轨道烘焙在 `x=8..62, y=181..184`），
  宽度按进度 1–54px 更新，0% 时隐藏；实测 100% 时完整填充青色。
- 息屏时 `refresh_time / refresh_date / refresh_status / refresh_stats` 全部直接返回，
  `pageOnPause` / `ScreenStateChangedCB` 暂停 fallback 定时器，亮屏恢复。

## 原生热区（竖排时间版，8 个，全部 `Sec[9]` 原生跳转，互不重叠）

| 区域 | 热区 `(x,y,w,h)` | 显示 | 点击动作 | 应用编号 / 应用码 |
| --- | --- | --- | --- | --- |
| SPORT 图标 | `(4,4,70,70)` | 白色跑步图标 | 打开运动 | `0x10f2` / `0x10f3` |
| 竖排 `HH`+`MM` | `(240,4,90,100)` | 小时 + 分钟两行 | 打开闹钟 | `0x1282` / `0x1283` |
| 竖排 `SS` | `(240,104,90,50)` | 青色秒 | 打开计时器 | `0x1262` / `0x1263` |
| 日期行 | `(240,154,90,30)` | `MM/DD WWW` | 打开闹钟 | `0x1282` / `0x1283` |
| 设置图标 | `(0,396,72,68)` | 齿轮 | 打开设置 | `0x1162` / `0x1163` |
| 步数块 | `(0,132,76,56)` | 步数 + 进度条 | 打开活力指标 | `0x1132` / `0x1133` |
| 千卡块 | `(0,194,76,44)` | 千卡 | 打开活力指标 | `0x1132` / `0x1133` |
| 心率块 | `(0,254,76,48)` | 心率 | 打开活力指标 | `0x1132` / `0x1133` |

- 继续使用 n67 原生 `Sec[9]` 的 `(h, w)` 写入顺序，校验脚本会断言实际命中区等于设计 `(w,h)`。
- 左栏热区都在 `x=0..76` 内；右上竖排热区在 `x=240..330` 内，均互不重叠。
- 横排版（`vela_shirako_flat.bin`）热区为：SPORT `(4,4,70,70)`、时钟 `(150,6,140,66)`、秒 `(290,6,40,66)`、
  日期 `(150,74,180,28)`、设置 `(0,396,72,68)`、步数 `(0,132,76,56)`、千卡 `(0,194,76,44)`、心率 `(0,254,76,48)`。

## 息屏显示（AOD）：极简白字

AOD 两版共用，黑底上只保留时间、日期和星期：

![AOD 预览](assets/preview_aod.png)

- **实心白字 `HH:MM`**：38×64 圆角七段数字，小时 widget 在 `x=82`、分钟 widget 在 `x=176`（两位步进 40px），
  居中于 `y=176..240`；数字 `1` 带旗标和底座并居中，避免七段管 `1` 偏右。
- **日期 + 星期一行**：`MM/DD WWW` 居中于 `y=278..306`，20×28 点阵日期 + 10×24 斜杠 + 40×16 点阵星期，全部白色。
- **无装饰**：没有光环、字标、徽章、彩条；静态叠加图只包含时间冒号两个白色圆角方块。
- **防烧屏与压暗**：全部颜色为 `RGB(158,158,158)`（255×0.62）并 clamp 到最大通道 **158**；
  代表性画面实际亮像素 **4,395 px = 2.73%**（336×480 全屏统计，远低于 15% 阈值）。
- **原生 AOD 结构**：`Sec[0]` 7 个元素（冒号叠加图 + 时/分/月/斜杠/日/星期），
  `Sec[2]` 2 张 0x410 图片（336×480 冒号叠加图 + 10×24 斜杠），`Sec[3]` 4 个图片列表
  （时 10×38×64、分 10×38×64、日期 10×20×28、星期 7×40×16），`Sec[7]` 5 个原生 widget；
  全部宽高为偶数。两个 AOD face 共享同一套表。
- 模拟器实测（`screenshots/emulator_aod.png`）：`watchface_aod_create` 正常，`22:39` 与 `12/28 MON` 均按白色渲染。

## 上传预览图（平台要求 230×328；同时展示黑袜 / 白袜两种背景）

`upload/` 目录已生成一整套可直接上传的预览图（均由 `make_upload_previews.py` 从当前竖排版预览与白字 AOD 渲染）：

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| `upload/preview_230x328_black.png` | 230×328（1×） | 单张·黑袜，平台标准尺寸 |
| `upload/preview_230x328_white.png` | 230×328（1×） | 单张·白袜，平台标准尺寸 |
| `upload/preview_230x328_both.png` | 230×328（1×） | **双背景拼版**：标题 + 黑袜/白袜两个完整画面，平台只收 230×328 时用 |
| `upload/preview_460x328_both.png` | 460×328（2× 宽） | **双背景并排纯预览**（推荐先试这个，两个 230×328 完整并排） |
| `upload/preview_460x656_both.png` | 460×656（2×） | 双背景海报（标题 + 两个 230×328 面板 + 标签） |
| `upload/preview_690x984_both.png` | 690×984（3×） | 双背景高清海报 |
| `upload/preview_460x656_black.png` / `_white.png` | 460×656（2×） | 单背景 2 倍预览 |
| `upload/preview_690x984_black.png` / `_white.png` | 690×984（3×） | 单背景 3 倍预览 |
| `upload/preview_920x656_both.png` | 920×656（每个 460×656） | 双背景并排大图（纯预览） |
| `upload/aod_230x328.png` | 230×328（1×） | 息屏预览，标准尺寸 |
| `upload/aod_460x656.png` / `aod_690x984.png` | 460×656 / 690×984 | 息屏预览 2× / 3× |
| `upload/vela_shirako.bin` | — | 竖排版表盘二进制副本（563,425 字节，与 `dist/vela_shirako.bin` 相同） |
| `upload/简介.txt` | — | 上传页「简介」可直接复制的文案（推荐版 + 精简版） |

上传建议：

1. **预览图**先试 `preview_460x328_both.png`（2 倍宽，完整同时展示黑袜/白袜两套背景）；
   若平台拒绝非 230×328，再改传 `preview_230x328_both.png`（双背景拼版）或单张 `preview_230x328_black.png`。
2. **息屏预览图**传 `aod_230x328.png`；若支持倍数可试 `aod_460x656.png`。
3. **表盘文件**选 `vela_shirako.bin`（竖排版，ID `990000004`，标题「白子 NEO 竖」）。

![上传用双背景 2× 海报](upload/preview_460x656_both.png)

## 多风格（黑袜 / 白袜）

- 二进制包含 4 个原生 face：`黑袜主屏 / 黑袜 AOD / 白袜主屏 / 白袜 AOD`，
  header `faceCount=4`、`feature=0x06`；`Sec[5]` 分别携带 `_lua/theme1/theme1.lua` + `bg_black.bin`
  与 `_lua/theme2/theme2.lua` + `bg_white.bin`。
- 模拟器实测（竖排版 `990000004`）：`config.json` 的 `theme_id=0` 加载 `theme1.lua` 显示黑袜
  （`screenshots/emulator_main_black.png`）；`theme_id=2` 加载 `theme2.lua` 显示白袜
  （`screenshots/emulator_main_white.png`）。
- 说明：模拟器运行中进入「编辑 → 样式」页时固件在 `wf_edit on_create` 后触发 data abort
  （旧 `watchface-schale` 同样可复现，属于模拟器/固件编辑页问题，不是本表盘独有），
  因此未取得样式编辑器截图；4-face 类型字节、名称、双 Lua、双背景与配对 AOD 已由 `verify_face.py` 完整校验。

## 亮屏渐显（沿用 brightness-fade 方案）

| 参数 | 值 |
| --- | --- |
| AOD 压暗 | ×0.62（最亮通道 158） |
| `START_OPA` | 97 = `255 × (1−0.62)` |
| `FRAMES` / `PERIOD` | 13 帧 × 15ms（约 195ms），`step=8`，末帧 `1→0` |
| 结束后 | `park_veil()`：`bg_opa=0`、1×1、移到 `(-10,-10)`、隐藏 |
| 熄屏预置 | `arm_veil()`：预置 97 遮罩，下次点亮首帧无缝衔接 |

模拟器抓帧亮度均值（竖排版，336×466 设计区 RGB，`screenshots/wake_fade_sequence.png`）：

- AOD 息屏：**3.9**
- 亮屏首帧：**96.0**（约为全亮 155.4 的 62%，与 97/255 遮罩一致，非黑屏）
- 渐亮中：**130.0**
- 全亮：**155.4**

亮度单调上升，无黑闪/下凹；日志 `Screen state: AOD-->ON, source: BUTTON` → `pageOnResume`，无 Lua 错误。

![亮屏渐显](screenshots/wake_fade_sequence.png)

## 模拟器验证记录（Vela 5.0 miwear watch 镜像，466×466 圆屏；n67 设计区 336×480 位于左上）

- **加载**：`refresh_cur_watchface: create watchface(990000004)`，`theme1.lua` / `theme2.lua` 均成功运行，无 `ERR:`。
- **轮播页**：`screenshots/emulator_carousel.png` 显示标题「白子 NEO 竖」、耗电等级 1 与竖排版预览。
- **真实数值布局测试**：临时测试 Lua 注入样例值（非最终包）：电量 `78%`、天气 `18°C`、
  步数 `8654`、千卡 `328`、心率 `72`、步数进度 100%；截图 `screenshots/emulator_main_black_values.png`
  确认 `HH/MM/SS` 三行 + 日期行、左栏竖排数值、进度条均正常且无任何框遮挡人物。
- **AOD**：`is_aod = 1`、`watchface_aod_create` 正常；`verify_face.py` 统计 max RGB 158、亮像素 2.73%（4395 px）。
- **亮屏渐显**：抓帧 13 帧，均值 3.9 → 96.0 → 130.0 → 155.4，单调上升，无黑闪。
- **原生热区（竖排版，模拟器 7×7 网格整数触点实测，日志 `insert_app_to_list ... start_source = 9`）**：
  - 运动 `g=(1,1)` → `com.xiaomi.miwear.sports`
  - 闹钟 `g=(4,1)` → `com.xiaomi.miwear.alarm`（命中 `HH+MM` 热区）
  - 计时器 `g=(4,2)` → `com.xiaomi.miwear.timer`（**直接命中真实 `SS` 热区，无需测试变体**）
  - 步数 `g=(1,2)` / 千卡 `g=(1,3)` / 心率 `g=(1,4)` → `com.xiaomi.miwear.activities`（活力指标）
  - 设置 `g=(1,6)` → `com.xiaomi.miwear.settings`
  - 日期行与 `HH+MM` 共用闹钟应用码 `0x1283`；日期热区由 `verify_face.py` 校验不重叠。
- **结构校验**：`verify_face.py` 通过：4 face、两个 230×328 预览、两套 Lua+bg、8 个原生热区、
  `Sec[9]` 应用码与 `(h,w)` 顺序、Lua 生命周期/无嵌套订阅/新增传感器键、AOD 7 元素/2 图/4 列表/5 widget、
  AOD max RGB 158、亮像素 2.73%。
- **横排第一版**：`vela_shirako_flat.bin`（ID `990000003`）在 commit `812ecdf` 中完成构建、校验与模拟器热区实测
  （运动/闹钟/设置/步数/千卡/心率；计时器用临时网格变体实测 `timer`），预览见 `dist/vela_shirako_flat_preview.png`。

## 文件

- `watchface.lua`：竖排版主屏 Lua（`HH/MM/SS` 三行标签、日期行、电量/天气/心率/步数/卡路里/进度条、唤醒渐显、生命周期）
- `make_assets.py`：生成 336×480 背景（羽化暗角、左栏竖排图标、纯白运动图标、竖排时间预览）、单/双样式预览、AOD 预览
- `aod_design.py`：极简白字 AOD（38×64 实心圆角七段白字、白色日期/星期点阵字、白色冒号叠加图、AOD 表生成与预览/统计）
- `build_face.py`：构建 4-face 多风格表盘二进制（默认 ID `990000004`、标题「白子 NEO 竖」、竖排 8 热区；可用 `--face-id 990000003 --title 白子 NEO` 重建横排版）
- `verify_face.py`：结构与静态校验（当前默认校验竖排版）
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包
- `assets/source_black.jpg` / `source_white.jpg`：用户提供的两张白子原图（与旧白子表盘相同文件）
- `assets/background_black.png` / `background_white.png`：竖排版 336×480 主屏背景（无动态数字）
- `assets/preview_black.png` / `preview_white.png` / `preview.png`：竖排版样例预览
- `assets/preview_aod.png`：AOD 代表性预览
- `screenshots/`：竖排版主屏黑/白、真实数值测试、轮播页、AOD、亮屏渐显序列
- `make_upload_previews.py`：生成 `upload/` 下 230×328 及 2×/3×/4× 双背景与 AOD 上传预览图，并复制竖排版 `.bin`
- `upload/`：可直接上传的预览图（230×328 / 460×328 / 460×656 / 690×984 / 920×656）、AOD 预览、`vela_shirako.bin`、`README.txt`
- `../dist/vela_shirako_flat.bin` / `vela_shirako_flat_preview.png`：横排第一版产物与预览

## 构建

```bash
cd /root/workspace/xiaomibandmusic
python3 watchface-shirako/make_assets.py        # 需要 /tmp/fonts/MiSans-Demibold.ttf
python3 watchface-shirako/build_face.py         # 不依赖字体，CI 可直接重建竖排版
python3 watchface-shirako/verify_face.py dist/vela_shirako.bin
python3 watchface-shirako/make_upload_previews.py  # 生成 upload/ 下 230×328 及倍数预览图
```

模拟器部署目录：

```bash
python3 watchface-shirako/build_face.py --emu-dir /tmp/shirako_emu
```

## 真机安装与安全提醒

> ⚠️ **变砖风险**：`xiaomi-lua-watchface` skill 明确警告，Mi Band 9 Pro 上错误的 Lua/`manifest.xml` 表盘
> **可能永久变砖**。本表盘目前仅在 Vela 模拟器验证，未在真机验证；请先备份原厂表盘/固件，
> 不要同时刷写固件，只通过 AstroBox / 表盘自定义工具安装普通表盘 `.bin`。

1. 手机打开 AstroBox 或「表盘自定义工具」，连接手环（无需刷固件）。
2. 选择「本地安装表盘」→ 选择 `dist/vela_shirako.bin`（竖排时间版）或 `dist/vela_shirako_flat.bin`（横排时间版）。
3. 安装后在表盘列表选择「白子 NEO 竖」或「白子 NEO」；两者 ID 不同，可同时安装对比。默认样式均为「黑袜」。
4. 切换样式：长按表盘 → 编辑 → 样式 → 上下滑动选「黑袜 / 白袜」→ 点 ✓ 保存。
5. 开启系统息屏显示/AOD 后，会使用配对的自定义「极简白字」AOD（白色小号时间 + 日期 + 星期）。
6. 竖排版点击：左上跑步图标 → 运动；点击 `HH`/`MM` 或日期行 → 闹钟；点击青色 `SS` → 计时器；左下齿轮 → 设置；左栏步数/千卡/心率 → 活力指标。
7. 若同时保留旧白子（`990000002`），标题/ID 均不同，可共存。
