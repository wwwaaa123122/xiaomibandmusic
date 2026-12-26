# 流萤「春日手信」表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘，主题为流萤「春日手信」。
产物：`../dist/vela_firefly.bin`（约 476 KB，普通表盘资源，**不是固件**）。

![preview](assets/preview.png)

## 屏幕尺寸说明

小米手环 9 Pro 官方规格为 1.74 英寸 AMOLED **336×480** 矩形方屏（宽高比 0.7，不是 1:1 正方形）；
本表盘、背景图和预览图均严格为 **336×480**。仓库里 466×466 的画面只来自 Vela 手表模拟器（Watch S4 圆屏镜像），
模拟器截图裁剪到 336×480 后仅用于检查 Lua 渲染与交互，真机按 336×480 全屏显示。

## 设计

- **全屏柔光插画**：通过 2x.nz 的 Anima 模型，使用流萤「春日手信」人物提示词 + 手环构图补充词生成
  832×1216 竖图（樱花大道、春日晨光、柔和景深，人物站姿自然），以「柔焦虚化背景 + 羽化边缘人物层」合成
  336×480 全屏背景，无硬边拼接，无暗色卡片、无厚重白栏。
- **角落胶囊元素**（同一套圆角胶囊语言，尺寸一致）：
  - 左上：半透明奶油色「运动」胶囊（青绿跑步图标 + 深松绿文字）
  - 左下：同款「设置」胶囊（金色齿轮图标 + 深松绿文字）
- **右上悬浮时钟**（不要时间位置黑框）：
  - 日期 + 星期（12px，右对齐 x=314）
  - `HH:MM`（34px 深松绿）+ `:SS`（16px 暖金，按字体基线对齐）
  - 下方一条短金色装饰线
  - 背后加**羽化奶油色柔光**（无边界渐变）保证在浅色樱花背景上可读
- **右下运动数据**：火焰 + 卡路里、脚印 + 步数（18px，图标与数字左对齐排列，背后同样有柔光）
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，已配色为流萤青/金色。
- **亮屏动画**：亮屏/返回表盘时黑色遮罩 150ms 淡出（0.1–0.2 秒缓慢亮屏）。

## 布局与交互

| 区域 | 显示 | 点击动作 | 实现 |
| --- | --- | --- | --- |
| 左上胶囊 `(14,18) 76×30` | 运动（跑步图标 + 文字） | 打开运动 | 原生 `Sec[9]`，应用码 `0x10f2` |
| 右上日期 `(x<324)` | 日期/星期 | 打开闹钟 | 原生 `Sec[9]`，应用码 `0x1282` |
| 右上时钟 `HH:MM` | 时间（主区域） | 打开闹钟 | 原生 `Sec[9]`，应用码 `0x1282` |
| 右上秒 `:SS` 右侧列 `(x>=262)` | 金色秒 | 打开计时器 | 原生 `Sec[9]`，应用码 `0x1262` |
| 左下胶囊 `(14,430) 76×30` | 设置（齿轮图标 + 文字） | 打开设置 | 原生 `Sec[9]`，应用码 `0x1162` |

热区使用 n67 原生 `Sec[9]` 机制（Lua 控件全部设为 `EVENT_BUBBLE` + 清除 `CLICKABLE`，触摸事件穿透到原生层），不依赖 shell/`am start`。
**每个热区使用独立的 `Sec[2]` 透明图 ID**（不能共用同一个图片 ID，否则原生渲染器会把不同热区绑到同一个对象上）。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里订阅、150ms 亮屏淡入、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：生成全屏背景（柔焦底+羽化人物）、柔光、胶囊、图标与预览图
- `assets/firefly_spring_ai.jpg`：2x.nz Anima 生成的 832×1216 樱花大道流萤原图
- `assets/background.png`：336×480 主屏背景（含胶囊、图标、柔光）
- `assets/preview.png`：带示例时间/日期/步数/卡路里的 336×480 预览图
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建表盘二进制（最小化容器）
- `verify_face.py`：结构校验脚本
- `screenshots/emulator_main.png` / `screenshots/emulator_aod.png`：模拟器实拍

图标（跑步/齿轮/火焰/脚印）为 `make_assets.py` 用 Pillow 自绘。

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
- **n67 原生图片块格式**：模板预览/原生 AOD/热区透明图使用 `0x00000410`（RLE 压缩 I8 索引图：
  12 字节块头 + `e0 21 a5 5a` + `u32(1 | raw_len<<4)` + LVGL RLE 数据），
  不是新版 facekit 的 `0x00000406`。
- **AOD**：复用官方模板原生 AOD 布局（时间/日期/星期/电量），重新编码调色板为流萤青/金色；AOD 不执行 Lua。
- **亮屏动画**：Lua 在 UI 最上层创建黑色遮罩，`fade:Anim{start_value=255,end_value=0,duration=150}`，
  在 `pageOnResume` / `ScreenStateChangedCB` 屏幕变为 ON 时触发；完成后隐藏遮罩。
- **数据**：`dataman.subscribe` 订阅 `timeHour/timeMinute/timeSecond/dateYear/dateMonth/dateDay/dateWeek`、
  `healthStepCount`、`healthCalorie`（值 `// 256` 解码，带 `0x7FFF0000` 哨兵过滤）；同时保留 `os.date` 兜底时钟。

## 模拟器验证记录

环境：Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466 **圆屏**；n67 设计 336×480 位于左上角）。

- 主屏加载：`pageOnResume` 正常调用，无图片/Lua 报错；实拍见 `screenshots/emulator_main.png`。
- 秒对齐：放大截图核对 `HH:MM` 与 `:SS` 基线一致；时间右对齐 x=260、秒左对齐 x=263 为固定槽位，秒跳动不影响主时间位置。
- AOD：日志 `Screen state: ON-->AOD`、`watchface_aod_create: set aod watchface(120917399902)`；实拍见 `screenshots/emulator_aod.png`。
- 热区应用码映射：把同样 5 个应用码热区排到模拟器圆屏内离散触点处逐个独立启动实测，结果依次为：
  `com.xiaomi.miwear.sports`、`com.xiaomi.miwear.alarm`、`com.xiaomi.miwear.timer`、`com.xiaomi.miwear.settings`
  （日志均为 `insert_app_to_list ... start_source = 9`）。
  正式包坐标由 `verify_face.py` 校验；左下胶囊 `y=430` 超出 466 圆屏底部圆弧，所以真机 336×480 矩形屏可见可点，圆屏模拟器边缘会裁掉。
- `verify_face.py` 校验通过：header/faceCount/预览/主屏 Lua+bg/每个独立 `Sec[2]` 热区图/AOD 6 个图片列表全部结构正确。
