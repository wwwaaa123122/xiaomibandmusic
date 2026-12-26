# 流萤「春日手信」表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘，主题为流萤官方时装「春日手信」。
产物：`../dist/vela_firefly.bin`（约 471 KB，普通表盘资源，**不是固件**）。

![preview](assets/preview.png)

## 屏幕尺寸说明

小米手环 9 Pro 官方规格为 1.74 英寸 AMOLED **336×480** 矩形方屏（宽高比 0.7，不是 1:1 正方形）；
本表盘、背景图和预览图均严格为 **336×480**。仓库里 466×466 的画面只来自 Vela 手表模拟器（Watch S4 镜像），
模拟器截图裁剪到 336×480 后仅用于检查 Lua 渲染与交互，真机按 336×480 全屏显示。

## 设计（参考「恒」表盘预览风格）

- **全屏插画**：通过 2x.nz 的 Anima 模型，使用用户提供的流萤「春日手信」人物提示词 + 手环构图补充词生成
  832×1216 竖图（`assets/firefly_spring_ai.jpg`），按 336×480 比例无拉伸裁切，保留明亮柔和的春日窗边/花丛氛围，
  并加轻微柔光与细颗粒。
- **无暗色卡片/无边框**：
  - 左上角：小号白色圆角「运动」胶囊按钮（跑步图标 + 文字）
  - 底部：白色圆角信息栏，内含时间/日期/设置/卡路里/步数
- **小字号**：时间 32px、秒 15px、日期 11px、数据 16px。
- **秒基线对齐**：`:SS` 与 `HH:MM` 按字体基线对齐（`y_sec = y_time + (ascent32 - ascent15)`），金色小号显示。
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，已配色为流萤青/金色。
- **亮屏动画**：亮屏/返回表盘时黑色遮罩 150ms 淡出（0.1–0.2 秒缓慢亮屏）。

## 布局与交互

| 区域 | 显示 | 点击动作 | 实现 |
| --- | --- | --- | --- |
| 左上角 | 白色「运动」胶囊（跑步图标 + 运动） | 打开运动 | 原生 `Sec[9]`，应用码 `0x10f2` |
| 底部栏左侧 | 设置（齿轮 + 设置） | 打开设置 | 原生 `Sec[9]`，应用码 `0x1162` |
| 底部栏中左 | 时间 `HH:MM` + 金色秒 `:SS` + 日期/星期 | 点时间→闹钟；点秒→计时器 | 原生 `Sec[9]`，应用码 `0x1282` / `0x1262` |
| 底部栏右侧 | 卡路里（火焰 + 数值 + 千卡）、步数（脚印 + 数值 + 步） | — | `dataman` 实时数据 |

热区使用 n67 原生 `Sec[9]` 机制（Lua 控件全部设为 `EVENT_BUBBLE` + 清除 `CLICKABLE`，触摸事件穿透到原生层），不依赖 shell/`am start`。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里订阅、150ms 亮屏淡入、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：生成背景、底部白栏、左上运动胶囊、图标与预览图
- `assets/firefly_spring_ai.jpg`：2x.nz Anima 生成的 832×1216 原图（流萤「春日手信」）
- `assets/background.png`：336×480 主屏背景（插画 + 白色底栏 + 静态图标/文字）
- `assets/preview.png`：带示例时间/日期/步数/卡路里的 336×480 预览图
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建表盘二进制（最小化容器，只保留主屏 Lua/AOD 所需数据）
- `verify_face.py`：结构校验脚本
- `screenshots/emulator_main.png` / `screenshots/emulator_aod.png`：模拟器实拍

图标（跑步/齿轮/火焰/脚印）为 `make_assets.py` 用 Pillow 自绘，并染成适合浅色栏的深青/金/橙色。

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
5. 首次亮屏约 150ms 淡入；点击时间进闹钟、点击金色秒进计时器、左上运动、左下设置。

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
- 底部栏核对：时间/金色秒基线对齐；日期/星期、设置、卡路里、步数均在白色底栏内，无重叠。
- AOD：日志 `Screen state: ON-->AOD`、`watchface_aod_create: set aod watchface(120917399902)`；
  实拍见 `screenshots/emulator_aod.png`（青色时间/电量 + 金色日期/星期）。
- 热区：原生 `Sec[9]` 四个应用码在模拟器上已分别验证可打开
  `com.xiaomi.miwear.sports` / `alarm` / `timer` / `settings`；
  最终版热区坐标由 `verify_face.py` 校验（时间→闹钟、秒→计时器、左上运动、左下设置）。
- `verify_face.py` 校验通过：header/faceCount/预览/主屏 Lua+bg/热区/AOD 6 个图片列表全部结构正确。
- 模拟器与真机的差异：模拟器 LVGL 为 v9，因此模拟器部署目录里的 `_lua/theme1/bg.bin` 使用 v9 ARGB8888 测试版；
  最终 `dist/vela_firefly.bin` 的 Sec[5] 内嵌的是 n67 LVGL v8 I8 版本（与官方模板 `1.bin` 同格式）。
