# xiaomibandmusic

小米手环 9 Pro（n67，336×480，固件 3.1.190）蓝牙音乐播放器方案合集：

1. **`watch/` + `phone/`（打包器方案）**
   - 手表快应用：曲库/播放器/蓝牙引导页，`@system.audio` 后台播放，AVRCP 耳机按键支持。
   - Android 手机应用「Vela音乐打包」：选歌 → 重新打包手表 RPK（写入歌曲与歌单）→ 重新签名。
2. **`interconnect/band/` + `interconnect/phone/`（手机辅助传输方案）**
   - 手表快应用：通过 `@system.interconnect` 接收手机分片推送的音乐，写入手环本地存储并播放，带滚动歌词。
   - Android 手机应用：使用小米穿戴互联 SDK（官方 `xms-wearable-lib` 1.4）完成授权、连接、选歌、分片推送。
   - 两端包名/签名证书一致（`com.velamusic.band`，证书 SHA-1 `7e1cf44e…`），详见 `interconnect/band/sign/README.md`。
3. **`diag/` + `diag-audio/`（自检快应用）**
   - `diag`：不声明任何系统 feature 的极简快应用，用于判断「无法打开」是安装/打包问题还是 feature 兼容问题。
   - `diag-audio`：声明并探测 `system.audio / system.file / system.storage`，页面直接显示各模块是否可用。
4. **`firmware/` + `firmware-flasher/` + `tools/`（原生固件载荷修补，高风险）**
   - 修补 n67 3.1.190 的 `vela_ap.bin`，修复 `navigate_app` 丢弃低 16 位 page id 的缺陷，
     使 `native://com.xiaomi.miwear.settings/bluetooth` 能打开隐藏蓝牙页 `0x00160002`。
   - Android App「Vela 固件刷写」（`dist/VelaFirmwareFlasher.apk`）内置修补/恢复镜像，
     通过 BLE lcproto 写入 `/dev/flash_ap`，带扫描/连接/进度/日志/mock 自测。
   - 另有 Web Bluetooth 页面、Python CLI、Node 库与可复现修补脚本；详见 `docs/NATIVE_FIRMWARE_PATCH.md`。
   - **注意**：修补镜像 `btfix_flash` 真机已报告黑屏（写入中断后已用 FAC 急救恢复）；目前仅作研究，
     不再推荐刷机。
5. **`watchface-probe/`（自制 Lua 表盘探针，不改固件）**
   - 基于官方 n67 3.1.190 Lua 表盘底包，构建 `dist/vela_lua_probe.bin`。
   - 在表盘里用 `os.execute` / `io.open` 探测 `bttool`、`pm`、`/data`、`df` 等，
     用于验证“Lua 表盘 → shell → 安装/启动播放器 + 蓝牙配对”的 Azki 同款路线。
   - 详见 `watchface-probe/README.md`。
6. **`watchface-firefly/`（流萤「春日手信」Lua 表盘，含 AOD）**
   - 336×480 n67 表盘（9 Pro 官方 1.74" AMOLED 336×480 矩形方屏，宽高比 0.7）。
   - 全屏樱花大道流萤插画（2x.nz Anima 生成，柔焦底+羽化人物合成），无黑框/厚白栏；左上/左下圆形近透明按钮（白色跑步/齿轮图标，无文字），右上悬浮时间+金色基线对齐秒+日期（`27 SUN`）。
   - 7 个原生热区进一步放大且互不重叠（修正 n67 原生热区宽高字段转置问题）；右下卡路里/步数放大到 20px，并原生跳转「活力指标」应用。
   - 亮屏渐显参考 `jeremisty99/miband9pro-brightness-fade`：AOD 素材 ×0.62、遮罩起点 97/255、13 帧×15ms（约 195ms）、
     收尾 `park_veil()`，无黑闪/亮度下凹；AOD 重新设计为缩小版青色 `HH:MM` + 金色 `MM/DD` + 英文星期缩写（亮像素 13.98%）；息屏暂停 fallback 定时器；产物 `dist/vela_firefly.bin`（458,417 字节），9 位独立表盘 ID `990000001`（与白子 `990000002` 不冲突）。
   - 源码、素材、预览与说明见 `watchface-firefly/README.md`。
7. **`watchface-schale/`（白子 SCHALE 多风格 Lua 表盘，含 AOD）**
   - 336×480 n67 表盘，使用用户提供的两张白子少女插画作为背景，同一表盘内置「黑袜 / 白袜」两个可切换样式。
   - 左上/左下圆形近透明按钮（白色跑步/齿轮图标，无文字）、右上悬浮时间+金色基线对齐秒+日期（`27 SUN`）；7 个原生热区进一步放大且互不重叠（修正 n67 原生热区宽高字段转置问题）；右下卡路里/步数放大到 20px，并原生跳转「活力指标」应用。
   - 亮屏渐显参考 `jeremisty99/miband9pro-brightness-fade`：AOD 素材 ×0.62、遮罩起点 97/255、13 帧×15ms（约 195ms）、
     收尾 `park_veil()`，无黑闪/亮度下凹；AOD 重新设计为缩小版青色 `HH:MM` + 金色 `MM/DD` + 英文星期缩写（亮像素 13.98%）；息屏暂停 fallback 定时器。
   - 产物 `dist/vela_schale.bin`（704,285 字节，9 位独立表盘 ID `990000002`，标题「白子」）；源码、素材、预览与说明见 `watchface-schale/README.md`。
8. **`watchface-shirako/`（白子 NEO 现代二次元悬浮 HUD 多风格 Lua 表盘，含定制 AOD；横排/竖排两版）**
   - 336×480 n67 独立设计，沿用用户现有两张白子插画（黑袜 / 白袜）。横排版 `dist/vela_shirako_flat.bin`（ID `990000003`，标题「白子 NEO」，561,177 字节）；竖排主产物 `dist/vela_shirako.bin`（ID `990000004`，标题「白子 NEO 竖」，563,425 字节），两者 ID 不同可同时安装，共用新版极简白字 AOD。
   - 现代二次元「无框悬浮 HUD」：去掉所有矩形玻璃卡片/胶囊/Dock，文字与图标直接浮在原画上，仅用无边界羽化暗角保证可读性。
   - 左侧窄栏竖排全部图标与数据：左上纯白跑步图标（无圆框、无文字/箭头）、电量+天气、步数（带细进度条）、千卡、心率，左下纯白齿轮（无蓝点）；不遮人物脸/水手服/主体。右上无英文微字标、右侧无橙点，仅保留青色小四角星。
   - 竖排版右上时间一列三行：`HH` / `MM` / `SS`（青色），下方一行 `MM/DD WWW`；横排版为 `HH:MM` + `:SS` + 一行日期。
   - 8 个原生 `Sec[9]` 热区：运动、闹钟（时/分或时钟、日期）、计时器（秒）、设置、活力指标（步数/千卡/心率），全部互不重叠；竖排版 `SS` 热区可直接命中计时器。
   - 极简白字 AOD（两版共用）：缩小为 38×64 实心圆角七段白字 `HH:MM`，下方一行白色 `MM/DD WWW`；删除旧光环/英文/徽章/彩条，全部使用中性白 `RGB(158,158,158)`（255×0.62），最亮通道 158，亮像素 2.73%（4395 px）。
   - 产物 `dist/vela_shirako.bin` + `dist/vela_shirako_flat.bin`，预览 `dist/vela_shirako_preview.png` / `dist/vela_shirako_flat_preview.png`；上传用预览图（230×328 及 2×/3×/4× 双背景、AOD）在 `watchface-shirako/upload/`；源码、素材、预览与说明见 `watchface-shirako/README.md`。
9. **`watchface-common/` + `docs/WATCHFACE_SKILLS.md`（表盘公共模板与 Skill 对齐）**
   - 两套表盘共用 `watchface.lua.in` / `render_lua.py` 与 `verify_common.py`；CI 校验模板同步、重建并校验表盘。
   - 说明 9 Pro（336×480/n67）与手环 10（212×520/o66，Noeba 仅支持手环 10）的边界、变砖风险与真机验证清单，详见 `docs/WATCHFACE_SKILLS.md`。

> 仅用于互操作与安全研究，不包含 Azki 付费资源，也不提供绕过付费授权的方法。

## 目录

```text
watch/                     Vela 播放器快应用源码 + 已构建 RPK
phone/                     Android 打包器应用（纯 Java，无 Gradle）+ APK
interconnect/
  band/                    Vela 互联接收端快应用（@system.interconnect）
  phone/                   Android 互联发送端（Kotlin + xms-wearable-lib 1.4）
  docs/ tools/             旧版互联方案的架构/协议/工具
diag/                      最小自检快应用
firmware/                  n67 3.1.190 AP 原厂/修补镜像（源格式 + flash 格式）
firmware-flasher/          Android 固件刷写 App（Kotlin + 原生 UI + BLE lcproto）
watchface-probe/           自制 Lua 表盘探针（os.execute/bttool/pm 验证）
watchface-common/          表盘公共 Lua 模板/生成器/共享校验模块
watchface-firefly/         流萤主题 Lua 表盘（主屏 + AOD + 原生跳转热区）
watchface-schale/          白子 SCHALE 多风格 Lua 表盘（黑袜/白袜切换 + AOD + 原生跳转热区）
dist/                      所有预构建安装包（RPK + APK + Lua 表盘 .bin）
tools/                     RPK 校验/签名参考器、AMZ1 工具、固件修补与 lcproto 刷写工具
docs/                      逆向报告、真机测试计划、原生固件修补说明、表盘 Skill 对齐说明等
testdata/                  测试音频
```

## 快速使用 / 排查「该固件无法打开」

1. **先装自检包** `dist/com.velamusic.diag.debug.1.0.0.rpk`：
   - 用 AstroBox 的「快应用 / 应用安装」入口（不是刷固件/表盘入口）推送到手环。
   - 如果能打开并看到「Vela 自检 OK」→ RPK 打包/签名/安装链路正常，问题在原应用的 feature 兼容性。
   - 如果自检包也打不开 → 是安装方式/工具或固件侧限制，先解决安装链路。
2. **再装音频自检包** `dist/com.velamusic.diagaudio.debug.1.0.0.rpk`：
   - 页面会显示 `audio: OK/不可用`、`file: OK/不可用`、`storage: OK/不可用`；
   - 如果能打开但 `audio` 不可用 → 该固件未向快应用开放 `@system.audio`，纯快应用方案无法本地播放，需走原生/特权路线。
   - 如果打不开 → 声明 `system.audio` 会被启动器拒绝，需要进一步查 feature 注册。
3. **再装播放器** `dist/com.velamusic.band9pro.debug.1.0.0.rpk`：
   - 已改为 `require()` + `try/catch` 防御式加载 `@system.audio/@system.file/@system.storage`；即使音频接口缺失，应用也能打开并提示错误，而不是启动即失败。
   - 或使用手机打包应用 `dist/VelaMusicPacker.apk` 选歌生成带歌曲的 RPK。
4. **手机辅助传输方案**（`interconnect/`）：
   - 安装 `dist/com.velamusic.band.debug.1.0.1.rpk` 到手环（包名 `com.velamusic.band`）。
   - 安装 `dist/VelaMusic.apk`（Kotlin + 官方 `xms-wearable-lib` 1.4，与手环包同一证书 SHA-1 `7e1cf44e…`）。
   - 在小米运动健康「设备 → 授权管理」中允许本应用；然后在 App 里选歌并推送到手环；手环端通过 `@system.interconnect` 接收并写入本地曲库。
   - 详细协议与限制见 `interconnect/docs/`。
5. 手环系统设置里配对蓝牙耳机后，打开播放器播放；耳机按键通过 AVRCP 转发给应用。

> **注意（n67 3.1.190 实测逆向）**：固件里的原生蓝牙耳机页（settings app 隐藏页 `bluetooth`，page id `0x00160002`）没有设置菜单入口，且固件 `native://` / `jumpApp` 只打开 app 默认页，纯 RPK 无法拉起该页；详见 `docs/INTERCONNECT_AND_DIAG.md` 第 5 节。
>
> **原生固件修补方案（重要更新）**：真机反馈 `firmware/vela_ap_3.1.190_btfix_flash.bin` 刷入后手环黑屏无反应，**请勿再刷修补镜像**。若已黑屏，请安装新版 `dist/VelaFirmwareFlasher.apk`（v1.1.0+，默认原厂急救镜像 + FAC 急救模式）：充电 30 分钟以上并反复扫描 BLE，寻找名称含 `FAC` 的设备（如 `N67-FAC-BT`），连接后使用急救模式写入原厂镜像恢复。详见 `docs/NATIVE_FIRMWARE_PATCH.md` 第 6.2 节。
>
> **Android App**：`dist/VelaFirmwareFlasher.apk`（应用名「Vela 固件刷写」，包名 `com.velamusic.flasher`，v1.2.0），内置原厂急救镜像与实验性修补镜像，支持 BLE 扫描/连接、FAC 急救模式、GATT 缓存刷新重试、进度/日志和 mock 协议自测；源码见 `firmware-flasher/`。
>
> 在线 Web Bluetooth 刷写页（HTTPS，Android Chrome / 桌面 Chrome / Edge 可直接打开）：
> <https://wwwaaa123122.github.io/xiaomibandmusic/tools/flash_ap.html>

## 构建

```bash
# 手表播放器 RPK
cd watch/band-player && npm install && npx aiot build   # 产物 dist/*.rpk

# 互联接收端 RPK
cd interconnect/band && npm install && npm run build

# 自检 RPK
cd diag && npm install && npx aiot build
cd diag-audio && npm install && npx aiot build

# 打包器 APK（需 Android SDK 34）
cd phone && ANDROID_HOME=/opt/android-sdk ./build.sh

# 互联发送端 APK（需 JDK 17 + Android SDK 35 + Gradle 8.5）
cd interconnect/phone && gradle :app:assembleDebug

# 固件刷写 App（需 JDK 17 + Android SDK 35 + Gradle 8.5）
cd firmware-flasher && gradle :app:assembleDebug

# 流萤表盘（纯 Python + Pillow；生成 dist/vela_firefly.bin）
python3 watchface-common/render_lua.py --check
python3 watchface-firefly/build_face.py
python3 watchface-firefly/verify_face.py dist/vela_firefly.bin

# 白子多风格表盘（生成 dist/vela_schale.bin）
python3 watchface-schale/make_assets.py
python3 watchface-schale/build_face.py
python3 watchface-schale/verify_face.py dist/vela_schale.bin

# 白子 NEO 现代二次元 HUD 表盘（生成 dist/vela_shirako.bin）
python3 watchface-shirako/make_assets.py
python3 watchface-shirako/build_face.py
python3 watchface-shirako/verify_face.py dist/vela_shirako.bin
```

CI（`.github/workflows/build.yml`）会自动构建以上全部 RPK 与 APK 并上传 artifact；其中 `watchfaces` job
会校验共享 Lua 模板同步、重建两个表盘、运行 `verify_face.py`，并 `cmp` 确认与 `dist/` 中二进制一致。

## 模拟器验证（已执行）

- **Vela 模拟器**：使用 `@aiot-toolkit/emulator` 的 Linux 版 SDK（Vela 5.0 miwear watch 镜像，466×466，无窗口 + gRPC 截图/触摸）：
  - `diag` / `diagaudio` / `band9pro` / `band` 四个 RPK 均可安装并打开；
  - `diagaudio` 输出 `audio=true file=true storage=true`，`@system.audio` 可用；
  - `band9pro` 播放 `demo.mp3`、`track_001.mp3` 成功（`PREPARED/STARTED`，时长/进度正常）；
  - `band`（互联接收端）播放 `demo.wav` 成功；修复了首次点播放 `audio.src` 为空、SVG 图标不加载、歌单异步加载后列表不刷新等问题。
- **Android 模拟器**：`.github/workflows/build.yml` 的 `android-test` job 在 GitHub Actions（Ubuntu + KVM）上用 API 28 x86_64 模拟器安装并启动 `VelaMusic.apk`，通过 `uiautomator dump` 检查界面文本、确认无崩溃（结果见 job 的 Step Summary）。
- **流萤表盘**：Vela 模拟器加载 `990000001` 主屏与 AOD 正常；AOD 重新设计为缩小版青色 `HH:MM` + 金色 `MM/DD` + 英文星期缩写（亮像素 13.98% ≤15%，调色板 ×0.62 最亮 RGB 158），亮屏渐显实测亮度单调上升（AOD→首帧→渐亮→全亮，无黑闪）；圆形透明按钮、日期移至时钟下方（几号+英文星期，右缘与秒对齐）、删除金色装饰线；7 个原生热区应用码实测打开 `sports` / `alarm` / `timer` / `settings`，右下卡路里/步数原生跳转 `com.xiaomi.miwear.activities`（活力指标）；息屏暂停 fallback 定时器，卡路里带 `healthCalorieValue` 延迟回退（无重复注册告警）；`verify_face.py` 结构校验通过，截图与日志见 `watchface-firefly/README.md`。
- **白子多风格表盘**：Vela 模拟器加载 `990000002` 正常，原生解析出 4 个 face（`黑袜/黑袜/白袜/白袜`，类型 `0/1/0/1`）；长按 → 编辑 → 样式 可在黑袜/白袜间切换并持久化；AOD 重新设计为缩小版青色 `HH:MM` + 金色 `MM/DD` + 英文星期缩写（亮像素 13.98% ≤15%，调色板 ×0.62 最亮 RGB 158），亮屏渐显实测亮度单调上升（AOD→首帧→渐亮→全亮，无黑闪）；圆形透明按钮、日期移至时钟下方（几号+英文星期，右缘与秒对齐）、删除金色装饰线；7 个原生热区应用码实测打开 `sports` / `alarm` / `timer` / `settings`，右下卡路里/步数原生跳转 `com.xiaomi.miwear.activities`（活力指标）；息屏暂停 fallback 定时器，卡路里带 `healthCalorieValue` 延迟回退（无重复注册告警）；`verify_face.py` 结构校验通过，详见 `watchface-schale/README.md`。
- **白子 NEO 表盘**：Vela 模拟器加载竖排版 `990000004` 正常；黑袜/白袜两套 `theme1.lua`/`theme2.lua` 分别加载并截图；极简白字 AOD 正常创建（max RGB 158、亮像素 2.73%，白色 38×64 时间 + 日期/星期一行）；亮屏渐显抓帧均值 3.9 → 96.0 → 130.0 → 155.4 单调上升；竖排版运动/闹钟/计时器/设置/步数/千卡/心率原生热区实测打开 `sports`/`alarm`/`timer`/`settings`/`activities`（计时器由真实 `SS` 热区 `g=(4,2)` 直接命中）；真实数值布局测试截图见 `watchface-shirako/screenshots/`；横排第一版 `dist/vela_shirako_flat.bin`（commit `812ecdf` 主屏布局，已同步新 AOD），详见 `watchface-shirako/README.md`。
- **Skill 对齐**：Lua 生命周期/AOD 防烧屏/卡路里通道回退/共享模板与 CI 校验已按 `xiaomi-lua-watchface`、`xiaomi-band9pro-watchfaces` 落地；手环 10 专用 `watchfaces-noeba`（212×520/o66）不用于 9 Pro。真机变砖风险与验证清单见 `docs/WATCHFACE_SKILLS.md`。
- 手机 ↔ 手环的真实 interconnect 握手仍需真机 + 小米运动健康（模拟器内没有 Mi Fitness 服务与手环）。

## 关键发现（固件逆向）

- 固件里「多端联动 → 连接设备」是系统原生 `share_dev`/`interconnect` 页面：设备类型包含 phone / tv / sound（音箱）/ headset（耳机），搜索由手环自己发起（`share_device_start_searching` → 事件 `0x00310001`），说明手环端确实能自行搜索音频设备；但它是原生应用，第三方快应用没有调用入口（固件内无 `system.bluetooth.*` feature 字符串）。
- 固件蓝牙栈分层：`bts_gap → btm_gap → gap_interface vtable → bluelet → BES1503`，协议含 AVDTP/AVRCP/AVCTP/HFP。
- **隐藏蓝牙页**：settings app 的 `bluetooth` 页（page id `0x00160002`）存在完整 UI 与配对逻辑，但设置菜单 14 项里没有入口，native 代码也没有打开它的调用；`jumpApp`/`native://` 解析到子页后只把高 16 位 app id 传给 navigator，最终只打开 app 默认页（`main`）。旧 RPK 的 `require("@jumpApp")` 被 webpack 编译成本地 require，现已改为 `$app_require$("@app-module/jumpApp")` 并在 manifest 声明 `jumpApp`。
- 逆向报告见 `docs/REVERSE_ENGINEERING_REPORT.md`（4.3 节为固件蓝牙连接实现），补充逆向见 `docs/INTERCONNECT_AND_DIAG.md` 第 5 节。
