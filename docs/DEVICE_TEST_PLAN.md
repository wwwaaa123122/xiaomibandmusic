# 小米手环 9 Pro 真机测试计划

本计划用于验证本仓库原型，并继续定位 Azki Music 同款蓝牙播放链路。测试前请确认手环固件为 **3.1.187 或 3.1.190**（与 Azki 支持列表一致），并保留好重要数据；不要写入未知 `/dev` 节点或刷入来历不明的固件。

## 1. 安装原型 RPK

1. 手机安装 AstroBox / 表盘自定义工具 / 带 Debug 入口的小米运动健康。
2. 连接手环（AuthKey 模式）后安装 `dist/com.velamusic.band9pro.debug.1.0.0.rpk`。
   * 若工具要求签名，可在 `band-player/sign/debug`、`sign/release` 放入自己的 `private.pem` / `certificate.pem` 后重新 `npx aiot build`。
3. 在手环应用列表“更多”里确认出现 **Vela音乐**。
4. 打开后先不连接耳机，点“播放器”→“播放”，观察界面状态与手环日志：
   * 记录 `audio.onerror`、`onplay`、`onloadeddata`、`ondurationchange` 是否触发；
   * 记录是否完全无声（预期，手环无扬声器）还是报错。

## 2. 验证 system.audio 输出到蓝牙耳机

1. 让蓝牙耳机进入可配对模式（断开与手机连接）。
2. 在手环设置中寻找“蓝牙耳机 / 耳机 / 头戴式耳机”类入口（n67 固件里有 `headphone`、`my_headphone`、`nby_headphone` 原生页面）；进入后搜索、配对并连接。
3. 回到 Vela音乐 → “蓝牙耳机”页，点“播放测试音”：
   * 成功：耳机应能听到 440/523/659/784 Hz 的测试旋律（`demo.mp3`）。
   * 失败：记录 `audio.onerror`/界面状态；继续第 3 节。
4. 再测试“打开耳机设置（尝试）/打开蓝牙设置（尝试）”按钮：
   * 原型会依次探测 `native://my_headphone.settings`、`native://nby_headphone.settings`、`native://settings/headphone`、`native://headphone`（蓝牙页为 `native://bt.settings` 等）；
   * 若成功跳到原生页面，记录实际生效的 URI 与日志 `[jump native] uri:...`；
   * 若失败，记录日志（`[VelaMusic] jumpApp unavailable` 等），说明该固件未注册此 URI 或无 `@jumpApp` feature。
5. 测试耳机按键：播放时按耳机的播放/暂停、上一首/下一首、音量键，确认 `onctrlplay/onctrlpause/onctrlplaynext/onctrlplayprev/onctrlvolumeup/onctrlvolumedown` 是否触发并正确控制播放。

> 若手环设置里找不到耳机入口：尝试在系统设置/连接相关页面寻找，或用 NuttX shell（若设备已开启）执行 `strings`/查看日志定位 `headphone` 页面入口。

## 3. 如果 system.audio 无法路由到耳机 / 无法播放资源路径

按以下顺序排查：

### 3.1 资源路径问题

* 原型已内置降级：`onerror` 时会用 `system.file.readArrayBuffer/writeArrayBuffer` 把 `/common/music/demo.mp3` 复制到 `internal://mass/music/demo.mp3` 再重试播放。请结合日志确认是哪种路径生效（若都失败会显示“播放失败”）。
* 检查 `system.audio` 是否能播放 WAV（用 ffmpeg 生成 44.1 kHz 16-bit stereo WAV，放进 `src/common/music/`），排除 MP3 解码问题。

### 3.2 耳机的实际连接归属

* 确认耳机确实连在**手环**而不是手机上（断开手机蓝牙/手机蓝牙关闭后测试）。
* 确认固件版本匹配（3.1.187/3.190），并检查 `/data/misc/bt/` 配对记录是否生成。

### 3.3 寻找隐藏的原生入口

在具备日志能力的环境（NuttX shell、模拟器、串口日志）中：

* 打开系统耳机页面时抓 `[jump native] uri:...`、`activity start`、`miwear settings` 相关日志，确定真实 `native://` URI 或 activity target；
* 在 `vela_ap` 固件中定位 `headphone` 页面注册表、`__jumpApp` 的注册回调与 `system.internal.activity` 的 target 表；
* 验证 `@jumpApp` 的 feature 声明名与权限/签名要求（是否必须系统签名/白名单）。

## 4. 验证 Azki 兼容 AMZ1 导入（有 AzkiDeck 时）

1. 在 AzkiDeck 中选歌导入后，从手环读取 `/data/azki/` 下文件（需能访问设备文件系统）：
   * 记录 `/data/azki/music/NN.amz` 的 512 字节头与 `azki-import-*.txt` 回执；
   * 用 `tools/amz_tool.py parse` 对比头字段、SHA/CRC、帧长（`bitpool*2+12`）是否与本文档一致；
   * 检查是否存在 `AMF1`、`AZS1` 尾部。
2. 若可拿到安装器表盘资源（自行合法购买后），检查其容器：
   * 是否含 `_rpk/`（可用固件 `install_quickapp` 安装普通 RPK）；
   * 是否含 `_lua/_Lua/*` 与额外二进制；
   * 这是确认“播放器是快应用还是原生 payload”的最直接证据。

## 5. 后续开发路线

* **路线 A（公开 API 优先）**：`system.audio` 能出声 → 完善动态导入（伴侣 App 经 `system.interconnect` 分块写 `internal://mass`，或从自带资源扩展到多歌单打包），支持后台播放、随机/循环、AVRCP 事件。
* **路线 B（AMZ 直通）**：仿照 Azki 的载体表盘，用 Lua 把 AMZ/MP3 写入 `internal://mass` 或 `/data`，并确认 `system.audio` 是否能读取绝对路径；若不能，需原生能力。
* **路线 C（原生播放器）**：研究 n67 固件中 BES 音频 / A2DP source / `a2dp_state` / `media_session` 的调用链，参考 openvela `frameworks_bluetooth` 的 `bt_a2dp_source` API 或 Canopus 蓝牙音频模块思路，实现 A2DP SBC 打包与耳机配对；风险高，需急救镜像与恢复预案。
