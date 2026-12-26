# 流萤 Firefly 表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘，主题为《崩坏：星穹铁道》流萤（Firefly）。
产物：`../dist/vela_firefly.bin`（约 477 KB，普通表盘资源，**不是固件**）。

![preview](assets/preview.png)

## 设计

- **全屏 AI 场景背景**：通过 2x.nz 的 Anima 试画接口生成 832×1216 竖图（流萤站在夜晚花海、星空/萤火/蝴蝶/青色与金色灯光），
  缩放到 336×480 作为背景。
- **无边框/无玻璃卡片**：只保留上下柔和的暗角渐变保证文字可读，不再使用方框、描边卡片。
- **小字号排版**：时间 34px、秒 16px、日期 13px、数据 17px、静态标签 14px。
- **秒对齐**：`HH:MM` 与 `:SS` 按字体基线对齐（`y_sec = y_time + (ascent34 - ascent16)`），
  并用模拟器放大截图核对过基线。
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，已重新配色为流萤青/金色。
- **亮屏动画**：亮屏/返回表盘时黑色遮罩 150ms 淡出（0.1–0.2 秒缓慢亮屏）。

## 布局

- **右上角**：日期 + 星期；时间 `HH:MM`；右侧小号金色秒 `:SS`（与时间基线对齐）
- **左上角**：运动（小号跑步图标 + “运动”）
- **左下角**：设置（小号齿轮图标 + “设置”）
- **右下角**：卡路里（火焰图标 + 数值 + 千卡）与步数（脚印图标 + 数值 + 步）

## 交互

| 点击区域 | 动作 | 实现 |
| --- | --- | --- |
| 右上日期 / 时钟区域 | 打开闹钟 | 原生 `Sec[9]` 热区，应用码 `0x1282` |
| 右上秒区域（右侧列） | 打开计时器 | 原生 `Sec[9]` 热区，应用码 `0x1262` |
| 左上运动区域 | 打开运动 | 原生 `Sec[9]` 热区，应用码 `0x10f2` |
| 左下设置区域 | 打开设置 | 原生 `Sec[9]` 热区，应用码 `0x1162` |

热区使用 n67 原生 `Sec[9]` 机制（Lua 控件全部设为 `EVENT_BUBBLE` + 清除 `CLICKABLE`，触摸事件穿透到原生层），不依赖 shell/`am start`。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里订阅、150ms 亮屏淡入、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：生成背景、图标、柔和暗角与预览图
- `assets/firefly_ai_scene.png`：2x.nz Anima 生成的 832×1216 原始场景图
- `assets/background.png`：336×480 主屏背景（AI 场景 + 小图标/静态文字/柔和暗角）
- `assets/preview.png`：带示例时间/日期/步数/卡路里的 336×480 预览图
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建表盘二进制（最小化容器，只保留主屏 Lua/AOD 所需数据）
- `verify_face.py`：结构校验脚本
- `screenshots/emulator_main.png` / `screenshots/emulator_aod.png`：模拟器实拍

AI 生图提示词（Anima，832×1216，safe）：

```text
masterpiece, best quality, amazing quality, very aesthetic, absurdres, highres,
by wlop, firefly (honkai: star rail), 1girl, solo, full body, standing, wide shot,
long silver hair, blue eyes, hair ornament, white dress, green jacket, black thighhighs,
night, starry sky, milky way, grassy field, glowing flowers, glowing fireflies,
glowing butterflies, floating particles, teal theme, gold accents, cinematic lighting,
rim light, depth of field, dark blue background, vertical composition,
looking at viewer, gentle smile, safe, no text, no watermark
```

图标（跑步/齿轮/火焰/脚印）为 `make_assets.py` 用 Pillow 自绘，青/金主题色。

## 构建

```bash
cd /root/workspace/xiaomibandmusic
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
4. 息屏显示：在手表系统设置中开启息屏显示/AOD；表盘二进制已包含正常主屏 + AOD 两个 face（header `faceCount=2`、`feature=0x06`），安装器应识别 `support_AOD=1`。
5. 首次亮屏约 150ms 淡入；点击时间/日期进闹钟、点击金色秒进计时器、左上运动、左下设置。

> 这是普通表盘文件，不修改固件、不写 `/dev/flash_ap`；不要和之前的固件修补混淆。

## 技术细节（n67）

- **主屏图片格式**：n67 固件使用 LVGL v8，Lua `lvgl.Image` 读取 `_lua/theme1/bg.bin`。
  这里使用 LVGL v8 I8 索引图（`cf=0x0a`，4 字节头 + 1024 字节 BGRA 调色板 + 8 位索引），
  与官方 n67 模板里的 `1.bin` 格式一致；336×480 256 色量化后为 162,308 字节。
- **n67 原生图片块格式**：模板预览/原生 AOD 使用 `0x00000410`（RLE 压缩 I8 索引图：
  12 字节块头 + `e0 21 a5 5a` + `u32(1 | raw_len<<4)` + LVGL RLE 数据），
  不是新版 facekit 的 `0x00000406`。本构建已按 n67 格式生成预览与透明热区图。
- **AOD**：复用官方模板原生 AOD 布局（时间/日期/星期/电量），只重新编码调色板为流萤青/金色。
  AOD 不执行 Lua，因此功耗低且不依赖主屏脚本。
- **亮屏动画**：Lua 在 UI 最上层创建黑色遮罩，`fade:Anim{start_value=255,end_value=0,duration=150}`，
  在 `pageOnResume` / `ScreenStateChangedCB` 屏幕变为 ON 时触发；完成后隐藏遮罩。
- **数据**：`dataman.subscribe` 订阅 `timeHour/timeMinute/timeSecond/dateYear/dateMonth/dateDay/dateWeek`、
  `healthStepCount`、`healthCalorie`（值 `// 256` 解码，带 `0x7FFF0000` 哨兵过滤）；同时保留 `os.date` 兜底时钟。

## 模拟器验证记录

环境：Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466；n67 设计 336×480 位于左上角，右侧/底部黑边为模拟器分辨率差异）。

- 主屏加载：日志 `run script: .../120917399902//_lua/theme1/theme1.lua`，
  `pageOnResume` 正常调用，无图片/Lua 报错；实拍见 `screenshots/emulator_main.png`。
- 秒对齐：放大截图核对 `HH:MM` 与 `:SS` 基线一致（`:SS` 比 `HH:MM` 小一号、金色）。
- AOD：日志 `Screen state: ON-->AOD`、`watchface_aod_create: set aod watchface(120917399902)`；
  实拍见 `screenshots/emulator_aod.png`（青色时间/电量 + 金色日期/星期）。
- 热区（模拟器触摸坐标映射后实际命中，均为 `start_source = 9`）：
  - 运动：`insert_app_to_list ... pkg = com.xiaomi.miwear.sports`
  - 闹钟：`insert_app_to_list ... pkg = com.xiaomi.miwear.alarm`
  - 计时器：`insert_app_to_list ... pkg = com.xiaomi.miwear.timer`
  - 设置：`insert_app_to_list ... pkg = com.xiaomi.miwear.settings`
- `verify_face.py` 校验通过：header/faceCount/预览/主屏 Lua+bg/热区/AOD 6 个图片列表全部结构正确。
- 模拟器与真机的差异：模拟器 LVGL 为 v9，因此模拟器部署目录里的 `_lua/theme1/bg.bin` 使用 v9 ARGB8888 测试版；
  最终 `dist/vela_firefly.bin` 的 Sec[5] 内嵌的是 n67 LVGL v8 I8 版本（与官方模板 `1.bin` 同格式）。
