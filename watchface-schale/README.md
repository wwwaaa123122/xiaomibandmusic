# 白猫 SCHALE 多风格表盘（n67 / 手环 9 Pro 3.1.190）

为小米手环 9 Pro（n67，336×480，固件 3.1.190）自制的 Lua 表盘：同一表盘内置 **黑袜 / 白袜** 两个可切换样式，
背景使用用户提供的两张 S.C.H.A.L.E. 白猫少女插画，布局与交互和「流萤」表盘保持一致。

产物：`../dist/vela_schale.bin`（731,000 字节，普通表盘资源，**不是固件**），表盘 ID `120917399903`，标题「白猫」。

![preview](assets/preview.png)

## 设计

- **两张全屏背景**：用户提供的 1050×1498 插画（宽高比 0.7009，与 336×480 的 0.7 几乎一致），
  无拉伸裁切为 336×480 全屏；两张图构图相同，仅袜子颜色不同，对应两个样式：
  - **黑袜**（默认，`theme1`）：黑色连裤袜
  - **白袜**（`theme2`）：白色连裤袜
- **统一配色**：深海军蓝文字（`#17233F` / `#34486E`）+ 暖金秒与装饰（`#B8862F`），呼应水手服、红领结与金铃铛；
  不加大色块/边框/卡片，背景图保持完整可见。
- **角落胶囊**（两样式共用同一套圆角胶囊）：
  - 左上：半透明奶油色「运动」胶囊（天蓝跑步图标 + 深海军蓝文字）
  - 左下：同款「设置」胶囊（金色齿轮图标 + 深海军蓝文字）
- **右上悬浮时钟**：
  - 日期 + 星期（12px，右对齐 x=314）
  - `HH:MM`（34px 深海军蓝）+ `:SS`（16px 暖金，按字体基线对齐，固定槽位，秒跳动不推动主时间）
  - 下方一条短金色装饰线
  - 背后加**羽化奶油色柔光**（无边界、无黑框）保证在蓝天/白发背景上可读
- **右下运动数据**：火焰 + 卡路里、脚印 + 步数（18px，图标烘焙进背景，数值左对齐 x=254），背后同样有柔光。
- **息屏显示（AOD）**：原生低功耗 AOD，大号描边时间 + 日期/星期 + 电量图标，配色为青/金色；
  每个样式各配一个 AOD face，切换样式后自动配对对应 AOD。
- **亮屏动画**：亮屏/返回表盘时黑色遮罩 150ms 淡出。

## 样式切换（同一表盘内）

表盘二进制包含 4 个原生 face：`黑袜主屏 / 黑袜 AOD / 白袜主屏 / 白袜 AOD`，
header `faceCount=4`、`feature=0x06`（多风格 + AOD），由系统原生「样式」编辑器切换：

1. 在表盘主屏**长按** → 进入表盘轮播页（标题「白猫」，下方显示「耗电等级 1」）。
2. 点底部 **编辑** → 进入「样式」页（只列出两个普通样式，AOD face 不会出现在列表里）。
3. 在「样式」页**上下滑动**选择 **黑袜 / 白袜**（预览实时切换到对应 `theme2.lua` 与背景）。
4. 点底部 **✓** 保存；选择会写入 `config.json` 的 `theme_id`（0=黑袜，2=白袜），重启后保持。
5. 息屏时自动使用当前样式配对的 AOD face。

> 模拟器实拍：轮播页 `screenshots/emulator_carousel.png`，样式编辑（黑袜）`screenshots/emulator_style_editor_black.png`，
> 样式编辑（白袜）`screenshots/emulator_style_editor_white.png`，主屏 `screenshots/emulator_main_black.png` / `emulator_main_white.png`，
> AOD `screenshots/emulator_aod.png`。

## 布局与交互

| 区域 | 显示 | 点击动作 | 实现 |
| --- | --- | --- | --- |
| 左上胶囊 `(14,18) 76×30` | 运动（跑步图标 + 文字） | 打开运动 | 原生 `Sec[9]`，应用码 `0x10f2` |
| 右上日期 `(156,10) 168×32` | 日期/星期 | 打开闹钟 | 原生 `Sec[9]`，应用码 `0x1282` |
| 右上时钟 `(156,40) 104×64` | `HH:MM` | 打开闹钟 | 原生 `Sec[9]`，应用码 `0x1282` |
| 右上秒 `(262,40) 66×64` | 金色 `:SS` | 打开计时器 | 原生 `Sec[9]`，应用码 `0x1262` |
| 左下胶囊 `(14,430) 76×30` | 设置（齿轮图标 + 文字） | 打开设置 | 原生 `Sec[9]`，应用码 `0x1162` |

热区使用 n67 原生 `Sec[9]` 机制（Lua 控件全部清除 `CLICKABLE`、设置 `EVENT_BUBBLE`，触摸穿透到原生层），
不依赖 shell/`am start`。每个热区使用独立的 `Sec[2]` 透明图 ID（不能共用，否则原生渲染器会把不同热区绑到同一控件）。
两个样式共用同一组 `Sec[2]`/`Sec[9]` 热区，因此切换样式后点击区域不变。

## 文件

- `watchface.lua`：主屏 Lua（LVGL 标签、`dataman` 时间/日期/步数/卡路里订阅、150ms 淡入、`ScreenStateChangedCB` 生命周期）
- `make_assets.py`：把两张原图合成为 336×480 背景（柔光、胶囊、图标），并生成两个单样式预览和双样式对比预览
- `assets/source_black.jpg` / `assets/source_white.jpg`：用户提供的两张 1050×1498 原图
- `assets/background_black.png` / `assets/background_white.png`：336×480 主屏背景（含胶囊、图标、柔光）
- `assets/preview_black.png` / `assets/preview_white.png`：单样式 336×480 预览（含示例时间/数据）
- `assets/preview.png`：双样式并排预览（`dist/vela_schale_preview.png` 同图）
- `base/n67_lua_face_template.bin`：官方 n67 3.1.190 Lua 表盘底包（sha256 `c4aa90c1…`）
- `build_face.py`：构建 4-face 多风格表盘二进制
- `verify_face.py`：结构校验脚本
- `screenshots/`：模拟器实拍（主屏两样式、轮播页、样式编辑页、AOD）

图标（跑步/齿轮/火焰/脚印）由 `make_assets.py` 用 Pillow 自绘。

## 构建

```bash
cd /root/workspace/xiaomibandmusic
python3 watchface-schale/make_assets.py
python3 watchface-schale/build_face.py
python3 watchface-schale/verify_face.py dist/vela_schale.bin
```

可选参数：

```bash
# 同时生成模拟器部署目录（模拟器 LVGL v9，bg.bin 用 v9 ARGB8888）
python3 watchface-schale/build_face.py --emu-dir /tmp/schale_emu
```

输出：`dist/vela_schale.bin`，表盘 ID `120917399903`，标题 `白猫`，样式 `黑袜` / `白袜`。

## 真机安装

1. 手机打开 AstroBox 或「表盘自定义工具」，连接手环（**无需刷固件**）。
2. 选择**本地安装表盘** → 选择 `dist/vela_schale.bin`。
3. 安装后在表盘列表选择「白猫」；默认样式为「黑袜」。
4. 切换样式：长按表盘 → 编辑 → 样式 → 上下滑动选「黑袜 / 白袜」→ 点 ✓ 保存。
5. 息屏显示：在手表系统设置中开启息屏显示/AOD；表盘二进制已包含两个普通样式 + 两个配对 AOD face。
6. 首次亮屏约 150ms 淡入；点击时间/日期进闹钟、点击金色秒进计时器、左上运动、左下设置。

> 这是普通表盘文件，不修改固件、不写 `/dev/flash_ap`；不要和之前的固件修补混淆。

## 技术细节（n67）

- **多风格 face 顺序**：`Face[0]` 黑袜主屏、`Face[1]` 黑袜 AOD、`Face[2]` 白袜主屏、`Face[3]` 白袜 AOD；
  header `0x1C=4`、`0x1E=0x06`（多风格 + AOD）。每个 face 记录为 `0xA0` 字节（`0x58` 头 + `0x48` 名称块）。
- **AOD 类型标记（关键）**：n67 固件 `binary_parse_get_theme_info()` 从 face 名称块偏移 **+0x44**（即 face 偏移 `+0x9c`）
  读取低 2 位作为 face 类型：`0` = 普通样式，`1` = AOD。名称文本写在名称块前 `0x40` 字节，**不能把整个 `0x48` 名称块清零**，
  否则 AOD 标记会丢失：样式编辑器会把 AOD face 当成普通样式列出，且 `theme_type_info` 全部变成 `type=0`。
  本表盘按 `黑袜/黑袜/白袜/白袜` 写入名称，并分别设置类型字节 `0/1/0/1`；模拟器重载资源后自动生成的 `watchface_list` 条目为：
  `[("黑袜",0), ("黑袜",1), ("白袜",0), ("白袜",1)]`，样式编辑器只显示两个普通样式。
- **主屏资源**：每个普通 face 的 `Sec[5]` 包含自己的 Lua + 两份背景（模仿官方模板布局）：
  `Face[0]` 引用 `_lua/theme1/theme1.lua`（EID `0x05000000`）+ 两份 `bg.bin`；
  `Face[2]` 引用 `_lua/theme2/theme2.lua`（EID `0x05000002`）+ 两份 `bg.bin`。
  Lua 中 `DIR = SCRIPT_PATH`，因此各自加载自己目录下的 `bg.bin`。
- **主屏图片格式**：n67 固件使用 LVGL v8，Lua `lvgl.Image` 读取 `_lua/themeN/bg.bin`；
  使用 LVGL v8 I8 索引图（`cf=0x0a`，4 字节头 + 1024 字节 BGRA 调色板 + 8 位索引），每张 162,308 字节。
  模拟器镜像使用 LVGL v9，因此 `--emu-dir` 额外生成 v9 ARGB8888 的 `bg.bin` 用于验证。
- **原生图片块**：预览/透明热区图/AOD 列表使用 n67 的 `0x00000410` RLE I8 块
  （12 字节块头 + `e0 21 a5 5a` + `u32(1 | raw_len<<4)` + LVGL RLE 数据）。
- **预览**：两个普通 face 各有一个 230×328 原生 RLE 预览块，`Face[0]+4` 与 `Face[2]+4` 分别指向黑袜/白袜预览；
  header `0x20` 指向黑袜预览。轮播页/样式编辑页使用对应样式的预览图。
- **AOD**：两个 AOD face 复用同一套模板原生 AOD 布局（时间/日期/星期/电量），调色板重编码为青/金色；AOD 不执行 Lua。
- **亮屏动画**：Lua 在 UI 最上层创建黑色遮罩，`fade:Anim{start_value=255,end_value=0,duration=150}`，
  在 `pageOnResume` / `ScreenStateChangedCB` 屏幕变为 ON 时触发；完成后隐藏遮罩。
- **数据**：`dataman.subscribe` 订阅 `timeHour/timeMinute/timeSecond/dateYear/dateMonth/dateDay/dateWeek`、
  `healthStepCount`、`healthCalorie`（值 `// 256` 解码，带 `0x7FFF0000` 哨兵过滤）；同时保留 `os.date` 兜底时钟。

## 模拟器验证记录

环境：Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466 **圆屏**；n67 设计 336×480 位于左上角）。

- **原生多风格解析**：首次加载时模拟器重载 `resource.bin`，自动生成的 `theme_type_info` 为
  `[("黑袜","0"), ("黑袜","1"), ("白袜","0"), ("白袜","1")]`，与二进制 4 个 face 一一对应。
- **样式切换**：长按 → 轮播页（白猫 / 耗电等级 1 / 编辑）→ 编辑 → 样式页；上下滑动只在两个普通样式间切换，
  不出现 AOD；切到白袜时日志 `miwear_lua_run: run script: .../_lua/theme2/theme2.lua`，保存后 `config.json` 的 `theme_id` 变为 `2`；
  重启后仍以 `theme2.lua` 启动，主屏显示白袜背景。
- **AOD**：设置 `persist.screen.aod_mode=2`（AUTO）后，日志出现
  `Screen state: ON-->AOD`、`watchface_config_on_watchface_visible_changed ... is_aod = 1, is_visible = 1`、
  `watchface_aod_create: set aod watchface(120917399903)`，截图见 `screenshots/emulator_aod.png`。
- **热区**：正式包右上角直接实测：点击 `HH:MM` → `com.xiaomi.miwear.alarm`，点击金色秒 → `com.xiaomi.miwear.timer`
  （日志 `insert_app_to_list ... start_source = 9`）。另用同一构建器把 5 个相同应用码热区移到模拟器圆屏内的离散触点，
  逐个独立实测结果为：`com.xiaomi.miwear.sports`、`com.xiaomi.miwear.alarm`、`com.xiaomi.miwear.timer`、
  `com.xiaomi.miwear.alarm`、`com.xiaomi.miwear.settings`（均为 `start_source = 9`）。
  正式包坐标由 `verify_face.py` 校验；左下胶囊 `y=430` 超出 466 圆屏底部圆弧，圆屏模拟器边缘会裁掉，真机 336×480 矩形屏可见可点。
- `verify_face.py` 校验通过：header/4 face/两个预览/两套主屏 Lua+bg/每热区独立 `Sec[2]` 透明图/共享 `Sec[9]` 应用码/
  两个 AOD face 的名称类型字节与 6 个 AOD 图片列表全部结构正确。

## 下载

- 表盘：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_schale.bin>
- 预览：<https://github.com/wwwaaa123122/xiaomibandmusic/raw/main/dist/vela_schale_preview.png>
- 表盘 ID：`120917399903`（与流萤表盘 `120917399902` 不冲突）
- 大小：731,000 字节
- SHA-256：`eb8215c11f62e59fbbef5f030be4ace874b9fc6167855e2d4c093f591b0d0725`
