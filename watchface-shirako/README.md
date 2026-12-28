# 白子 NEO（SHIROKO NEO）现代二次元悬浮 HUD 表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）重新设计的独立 Lua 表盘：
沿用用户正在使用的两张白子插画（黑袜 / 白袜）作为全屏背景，主屏采用**无边框、无卡片**的
现代二次元悬浮 HUD：所有图标/数据沿左侧竖排，右上角仅保留悬浮时间与日期，把人物主体完整让出来。
新设计放在独立子文件夹 `watchface-shirako/`，表盘 ID `990000003`，标题「白子 NEO」。

- 产物：`../dist/vela_shirako.bin`（591,421 字节，普通表盘资源，**不是固件**）
- 预览：`../dist/vela_shirako_preview.png`
- 表盘 ID：`990000003`（9 位社区自定义 ID）
- SHA-256：`916a3ff31a605f22e6bc4aa5cb26582080f3f849191213d6e2bc94cb60ef8f38`
- 下载：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_shirako.bin>

![双样式预览](assets/preview.png)

![主屏黑袜](screenshots/emulator_main_black.png)

## v3 改版要点（在 v2 无框悬浮基础上）

1. **运动按钮去掉蓝色圆框**：左上角只剩纯白跑步图标（30px + 柔和投影），没有圆框、没有文字、没有箭头。
2. **设置图标右下角蓝点删除**：左下只剩纯白齿轮图标。
3. **右上角英文全部删除**：去掉 `SHIROKO / ABYDOS` 微字标与旁边珊瑚菱形，时钟整体上移。
4. **中部右侧橙点删除**：只保留右侧空白处的青色小四角星。
5. **保留 v2 的竖排左栏与无框设计**：电量、天气、步数（带细进度条）、千卡、心率全部竖排在左侧窄栏，不遮人物主体。

## v2 改版要点（背景）

1. **图标不挡人物主体，改为竖排**：取消横跨底部的 Dock；运动、电量、天气、步数、千卡、心率、设置
   全部收进左侧窄栏（`x=8..64`），落在 SCALE 大楼/栏杆/裙摆边缘上，不遮脸、不遮水手服、不遮主体。
2. **去掉丑框**：删除右上时钟玻璃卡片、状态胶囊、底部 Dock、矩形渐变运动按钮等所有矩形框/切角卡片；
   文字与图标直接浮在原画上，只用**无边界羽化暗角**（左缘 + 右上角 + 左下角）保证可读性。
3. **运动按钮只留图标**：左上角只保留白色跑步图标，**没有「运动」文字、没有箭头**。

## 设计概念

- **主色**：电光青 `#22D3EE` / `#67E8F9`、青蓝渐变 `#22D3EE→#3B82F6`、珊瑚 `#FF8A7A`、粉 `#FF9AC2`、
  纯白文字、深海军蓝羽化暗角。
- **无框悬浮**：没有卡片、没有描边矩形、没有 Dock；信息像手游 HUD 一样直接浮在画面上。
- **双风格背景**：用户提供的两张 1050×1498 白子插画（黑袜 / 白袜），按 0.7 宽高比无拉伸裁切为
  336×480 全屏；仅做轻微色彩/对比增强、柔光与羽化暗角。本次没有调用 2x.nz 重新生图。
- **无字体依赖**：主屏动态文字使用设备内置 `MiSans-Demibold`；AOD 全部由 Pillow 几何图元与内置
  5×7 点阵生成，`build_face.py` 可在无 `/tmp/fonts` 的 CI 环境重建。

## 主屏布局（336×480）

| 区域 | 位置 | 内容 | 是否动态 |
| --- | --- | --- | --- |
| 左上 SPORT 图标 | 圆心 `(36,36)`，30px | 纯白跑步图标 + 柔和投影，**无圆框、无文字** | 静态（原生热区） |
| 电量行 | 图标 `(11,77)`，文字 `x=33,y=75` | 电池图标 + `78%` | 电量/充电动态 |
| 天气行 | 图标 `(12,101)`，文字 `x=33,y=100` | 太阳图标 + `18°C` | 天气动态 |
| 步数块 | 图标 `(10,136)`，标签 `(28,137)`，数值 `(8,151)`，进度条 `y=181` | 脚印 + 「步数」+ 22px 数值 + 54×3 细进度条 | 数值/进度条动态 |
| 千卡块 | 图标 `(10,198)`，标签 `(28,199)`，数值 `(8,213)` | 火焰 + 「千卡」+ 22px 数值 | 数值动态 |
| 心率块 | 图标 `(10,260)`，标签 `(28,261)`，数值 `(8,275)` | 心电图标 + 「心率」+ 22px 数值 | 数值动态 |
| 左下设置 | 圆心 `(36,438)` | 纯白齿轮图标，**无蓝点、无圆框/方框** | 静态（原生热区） |
| 右上悬浮时钟 | `HH:MM` 40px 右缘 `x=294,y=20`；`:SS` 17px `x=298,y=41`；日期 13px 右缘 `x=326,y=72` | 白色 `HH:MM`、青色 `:SS`、`MM/DD WWW`（无英文微字标） | 时间/日期动态 |
| 装饰 | 右侧 `(317,208)` | 青色四角星，位于空白天空/边缘（无橙点） | 静态 |

### 动态数据（全部走顶层 `sub()` 辅助函数，仅 1 处 `dataman.subscribe`）

| 数据 | dataman 键 | 范围 / 说明 |
| --- | --- | --- |
| 时 / 分 / 秒 | `timeHour` / `timeMinute` / `timeSecond` | 0–23 / 0–59 / 0–59 |
| 月 / 日 / 星期 | `dateMonth` / `dateDay` / `dateWeek` | 日期显示 `MM/DD SUN..SAT` |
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

## 原生热区（8 个，全部 `Sec[9]` 原生跳转，互不重叠）

| 区域 | 热区 `(x,y,w,h)` | 显示 | 点击动作 | 应用编号 / 应用码 |
| --- | --- | --- | --- | --- |
| SPORT 图标 | `(4,4,70,70)` | 白色跑步图标 | 打开运动 | `0x10f2` / `0x10f3` |
| 右上时钟 `HH:MM` | `(150,6,140,66)` | 时间 | 打开闹钟 | `0x1282` / `0x1283` |
| 青色秒 `:SS` | `(290,6,40,66)` | `:SS` | 打开计时器 | `0x1262` / `0x1263` |
| 日期行 | `(150,74,180,28)` | `MM/DD WWW` | 打开闹钟 | `0x1282` / `0x1283` |
| 设置图标 | `(0,396,72,68)` | 齿轮 | 打开设置 | `0x1162` / `0x1163` |
| 步数块 | `(0,132,76,56)` | 步数 + 进度条 | 打开活力指标 | `0x1132` / `0x1133` |
| 千卡块 | `(0,194,76,44)` | 千卡 | 打开活力指标 | `0x1132` / `0x1133` |
| 心率块 | `(0,254,76,48)` | 心率 | 打开活力指标 | `0x1132` / `0x1133` |

- 继续使用 n67 原生 `Sec[9]` 的 `(h, w)` 写入顺序，校验脚本会断言实际命中区等于设计 `(w,h)`。
- 所有左栏热区都在 `x=0..76` 内，互不重叠；右上时钟/秒/日期三个热区也互不重叠。

## 息屏显示（AOD）：夜光环霓虹

AOD 保持不变（v2 主屏改版不影响 AOD），为白子专门设计的 **「Night Halo」** 画面：

![AOD 预览](assets/preview_aod.png)

- **横向霓虹管 7 段 `HH:MM`**：60×104 数字，四列居中（`x=32/182` 两组两位数字，步进 62px），
  空心双线霓虹管；数字 `1` 带旗标和底座并居中，避免七段管 `1` 偏右产生大空隙。
- **白子破碎光环**：以 `(168,194)` 为圆心的同心断弧 + 左右十字刻度 + 菱形节点 + 上下短刻度，压在时间后方。
- **顶部字标**：`SHIROKO` 点阵字 + `ABYDOS // 02` 微字 + 两侧刻度线与珊瑚菱形。
- **日期徽章**：切角描边胶囊 `x=68..268, y=332..372`，左侧珊瑚强调条，内部 `MM/DD` 珊瑚色点阵字 + 青色 `SUN..SAT`。
- **底部微装饰**：青/珊瑚/粉/暗青四段短条 + `AOD` 微字。
- **防烧屏与压暗**：全部颜色 ×0.62 并 clamp 到最大通道 **158**；代表性画面（`23:50 / 12/28 SUN`）
  实际亮像素 **11,164 px = 6.92%**（336×480 全屏统计，远低于 15% 阈值）。
- **原生 AOD 结构**：`Sec[0]` 7 个元素（全屏静态装饰图 + 时/分/月/斜杠/日/星期），
  `Sec[2]` 2 张 0x410 图片（336×480 全屏叠加图 + 10×24 斜杠），`Sec[3]` 4 个图片列表
  （时 10×60×104、分 10×60×104、日期 10×22×30、星期 7×42×16），`Sec[7]` 5 个原生 widget；
  全部宽高为偶数。两个 AOD face 共享同一套表。
- 模拟器实测（`screenshots/emulator_aod.png`）：`watchface_aod_create` 正常，字标、光环、霓虹数字、日期徽章均正常渲染。

## 多风格（黑袜 / 白袜）

- 二进制包含 4 个原生 face：`黑袜主屏 / 黑袜 AOD / 白袜主屏 / 白袜 AOD`，
  header `faceCount=4`、`feature=0x06`；`Sec[5]` 分别携带 `_lua/theme1/theme1.lua` + `bg_black.bin`
  与 `_lua/theme2/theme2.lua` + `bg_white.bin`。
- 模拟器实测：`config.json` 的 `theme_id=0` 加载 `theme1.lua` 显示黑袜（`screenshots/emulator_main_black.png`）；
  `theme_id=2` 加载 `theme2.lua` 显示白袜（`screenshots/emulator_main_white.png`）。
- 说明：本次模拟器运行中进入「编辑 → 样式」页时固件在 `wf_edit on_create` 后触发 data abort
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

模拟器抓帧亮度均值（336×466 设计区 RGB，`screenshots/wake_fade_sequence.png`）：

- AOD 息屏：**5.3**
- 亮屏首帧：**96.7**（约为全亮 156.6 的 62%，与 97/255 遮罩一致，非黑屏）
- 渐亮中：**130.9**
- 全亮：**156.6**

亮度单调上升，无黑闪/下凹；日志 `Screen state: AOD-->ON, source: BUTTON` → `pageOnResume`，无 Lua 错误。

![亮屏渐显](screenshots/wake_fade_sequence.png)

## 模拟器验证记录（Vela 5.0 miwear watch 镜像，466×466 圆屏；n67 设计区 336×480 位于左上）

- **加载**：`refresh_cur_watchface: create watchface(990000003)`，`theme1.lua` / `theme2.lua` 均成功运行，无 `ERR:`。
- **轮播页**：`screenshots/emulator_carousel.png` 显示标题「白子 NEO」、耗电等级 1 与 v2 预览。
- **真实数值布局测试**：临时测试 Lua 注入样例值（非最终包）：电量 `78%`、天气 `18°C`、
  步数 `8654`、千卡 `328`、心率 `72`、步数进度 100%；截图 `screenshots/emulator_main_black_values.png`
  确认左栏竖排数值不溢出、青色进度条完整填充、无任何矩形框遮挡人物。最终包使用 live dataman 数据
  （模拟器无健康/天气数据时显示 `0 / 0 / -- / --°C`，电量为 `100%`）。
- **AOD**：`is_aod = 1`、`watchface_aod_create` 正常；`verify_face.py` 统计 max RGB 158、亮像素 6.92%。
- **亮屏渐显**：抓帧 13 帧，均值 5.3 → 96.7 → 130.9 → 156.6，单调上升，无黑闪。
- **原生热区（模拟器 7×7 网格整数触点实测，日志 `insert_app_to_list ... start_source = 9`）**：
  - 运动 `g=(1,1)` → `com.xiaomi.miwear.sports`（左上跑步圆钮）
  - 时钟 `g=(3,1)` → `com.xiaomi.miwear.alarm`
  - 步数 `g=(1,2)` / 千卡 `g=(1,3)` / 心率 `g=(1,4)` → `com.xiaomi.miwear.activities`（活力指标）
  - 设置 `g=(1,6)` → `com.xiaomi.miwear.settings`
  - 计时器：模拟器网格步长约 71.7px，无法用整数网格点命中真实的 `:SS` 窄热区；使用临时测试变体把计时器热区
    扩到网格可命中后，`g=(4,1)` → `com.xiaomi.miwear.timer`（应用码 `0x1263` 实测有效）。
    最终包保留真实像素级热区 `(290,8,40,70)`，真机点击青色秒即可打开计时器。
  - 日期行与时钟共用闹钟应用码 `0x1283`；日期热区由 `verify_face.py` 校验不重叠。
- **结构校验**：`verify_face.py` 通过：4 face、两个 230×328 预览、两套 Lua+bg、8 个原生热区、
  `Sec[9]` 应用码与 `(h,w)` 顺序、Lua 生命周期/无嵌套订阅/新增传感器键、AOD 7 元素/2 图/4 列表/5 widget、
  AOD max RGB 158、亮像素 6.92%。

## 文件

- `watchface.lua`：主屏 Lua（无框悬浮 HUD 标签、电量/天气/心率/步数/卡路里/进度条、唤醒渐显、生命周期）
- `make_assets.py`：生成 336×480 背景（羽化暗角、竖排图标、纯图标运动圆钮）、单样式预览、双样式对比图、AOD 预览
- `aod_design.py`：AOD 霓虹管 7 段数字、点阵字、光环/日期徽章静态叠加图、AOD 表生成与预览/统计
- `build_face.py`：构建 4-face 多风格表盘二进制（ID `990000003`、标题「白子 NEO」、8 个原生热区）
- `verify_face.py`：结构与静态校验
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包
- `assets/source_black.jpg` / `source_white.jpg`：用户提供的两张白子原图（与旧白子表盘相同文件）
- `assets/background_black.png` / `background_white.png`：336×480 主屏背景（无动态数字）
- `assets/preview_black.png` / `preview_white.png` / `preview.png`：v2 样例预览
- `assets/preview_aod.png`：AOD 代表性预览
- `screenshots/`：主屏黑/白、真实数值测试、轮播页、AOD、亮屏渐显序列

## 构建

```bash
cd /root/workspace/xiaomibandmusic
python3 watchface-shirako/make_assets.py        # 需要 /tmp/fonts/MiSans-Demibold.ttf
python3 watchface-shirako/build_face.py         # 不依赖字体，CI 可直接重建
python3 watchface-shirako/verify_face.py dist/vela_shirako.bin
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
2. 选择「本地安装表盘」→ 选择 `dist/vela_shirako.bin`。
3. 安装后在表盘列表选择「白子 NEO」；默认样式为「黑袜」。
4. 切换样式：长按表盘 → 编辑 → 样式 → 上下滑动选「黑袜 / 白袜」→ 点 ✓ 保存。
5. 开启系统息屏显示/AOD 后，会使用配对的自定义「夜光环霓虹」AOD。
6. 点击左上跑步圆钮 → 运动；点击时钟或日期 → 闹钟；点击青色秒 → 计时器；点击左下齿轮 → 设置；
   点击左栏步数/千卡/心率 → 活力指标。
7. 若同时保留旧白子（`990000002`），两者标题/ID 不同，可共存。
