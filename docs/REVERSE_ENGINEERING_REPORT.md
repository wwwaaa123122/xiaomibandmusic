# Azki Music 逆向分析报告

> 目标：弄清 Azki Music 如何在小米手环 9 Pro（n67，固件 3.1.187 / 3.1.190）上实现“导入本地歌曲 → 手环连接蓝牙耳机离线播放”，并据此设计一个可运行的 Vela 音乐播放器原型。
>
> 分析对象：`AzkiDeck1220-49.apk`（`versionName=26.12.20`、`versionCode=49`，从 `sixoneteam.top/dl.html` 指向的夸克分享 `3789ba3e8e2b` 获取；下载走的是夸克 H5 `rich_text/preview` 接口返回的 `dl-c-*.drive.quark.cn` 直链）。
>
> `sha256(AzkiDeck1220-49.apk) = 58761718b8696925d44fc0bab1b16b332039a964f0ede7c6af0f992d12731fa7`
>
> 声明：本文只做互操作与安全研究，不包含付费资源的破解/绕过方法。Azki Music 播放器本体（RPK/安装器表盘）不在 APK 中，而是服务端绑定设备后下发的付费资源，因此部分环节只能根据 APK、固件与公开文档做高置信度推断，文中已逐项标注。

---

## 1. 结论速览

| 问题 | 结论 | 置信度 |
|---|---|---|
| 歌曲怎么进手环？ | 手机端先用 MediaCodec/FFmpeg 解码，再用 native SBC/Opus 编码器生成 `.amz`（AMZ1 容器）；通过“临时载体表盘”里的 Lua 脚本（或较新播放器的直传 RPC）写入 `/data/azki/...` | 高（APK 代码 + Lua 模板直接可见） |
| 音频为什么是 `.amz`？ | `.amz` 里主要存的是**预先编码好的 SBC 帧**（44.1 kHz / 双声道 / 8 blocks / 8 subbands / Loudness / bitpool 20–53）；这正好是 A2DP SBC 的码流形态，手环不需要再做解码和重编码，直接把帧送进 A2DP/AVDTP 即可，极大降低手环 CPU 与耗电 | 高（格式与固件能力吻合） |
| 手环端播放器是什么？ | 独立包名 `com.azki.music`，通过 Vela `system.interconnect` 与 AzkiDeck 用 `AZMC` 协议通信；支持直传歌曲、曲库、歌单、封面/歌词编辑、状态回报 | 高（APK 协议层可见） |
| 播放器怎么装、为什么重启会消失？ | 核销后 AzkiDeck 下发“Azki Music 安装器表盘”；运行表盘后播放器出现在应用列表“更多”中，重启后消失，需再次运行安装器表盘恢复。安装器表盘是服务端签名资源，APK 里没有它的内容 | 中高（公开文档 + APK 资源流程） |
| 蓝牙耳机怎么配对、怎么出声？ | 9 Pro 的第三方快应用没有 BLE / 网络能力，公开 JS 接口无法扫描/配对经典蓝牙耳机；n67 固件内部却完整保留了耳机配对页和 BES 音频/A2DP 相关的底层组件。Azki 只能借助固件内部能力（原生页面/隐藏 feature/特权播放器）完成配对和 A2DP 输出 | 中高（固件字符串 + 官方支持表） |
| 我们能直接照搬什么？ | AMZ1 格式、导入 Lua 的数据布局、interconnect 协议思路可以完全复刻；但“蓝牙配对 + A2DP 输出”需要原生能力或继续挖掘固件内部接口 | — |

---

## 2. APK 结构

`AzkiDeck1220-49.apk` 是一个 Jetpack Compose 写的 Android 应用（`com.azuma.azkideck`，DEX 混淆到 `defpackage.*`），与音乐相关的核心资产并不多：

| 路径 | 内容 |
|---|---|
| `assets/music/n67-local.lua` | 小米手环 9 Pro（n67）表盘端数据导入 Lua 模板 |
| `assets/music/n66-local.lua`、`o66-local.lua`、`p67-local.lua`、`p67-direct.lua`、`q66-direct.lua` | 其他型号/固件的导入模板；`-direct.lua` 针对没有 `os.rename/remove` 的新沙箱，原地写零头再回写 AMZ 头提交 |
| `assets/rescue/n67_vela_ap_3.1.187.bin`、`...190.bin` | 7.7 MB 的 n67 `vela_ap` 系统急救镜像（用于把卡在恢复模式的手环救回，不是播放器） |
| `lib/*/libazvfnative.so` | 小米穿戴协议（MiWearNative/TransportNative）、XiaomiCloudNative、**SBC/Opus native 编码器** |
| `lib/*/libazaudio.so`、`libavcodec.so`、`libavformat.so`、`libavutil.so`、`libswresample.so` | FFmpeg 解码兜底与本地音频处理 |
| `classes.dex` | 设备连接、表盘/快应用安装、资源核销、音乐导入、音乐曲库管理、诊断等 |

### 2.1 音乐相关关键类（反编译名）

| 类 | 作用 |
|---|---|
| `w91` | 音乐转码与“载体表盘”打包核心：调用 `i93` 解码、`SbcNative`/`OpusNative` 编码、写 AMZ1 头、拼 AZS1 签名尾块、拼 AMF1/AMV1 封面歌词、把 Lua + AMZ 打进表盘包 |
| `w8` | AMZ 音频/签名拼接、标题歌手规范化（NFC、空白合并、≤192 字节）、Opus 帧数换算 `d(packetCount,preskip)` |
| `p93` | AMV1 封面/歌词/主题色块生成；默认主题色表 |
| `i93` | Android `MediaCodec`/`MediaExtractor` 解码，失败后回退 `FfmpegDecoder`；兼容 MP3/FLAC/WAV/OGG/M4A，拒绝加密格式（ncm/qmc/mflac/kgm 等） |
| `l22` | 导入界面状态机：选歌、队列、直传/表盘传输检测、回执校验、无人值守批量导入 |
| `ww1` | 设备会话：表盘/Wi-Fi/音乐直传通道、曲库读取/删除、歌单与封面歌词编辑、原生命令转发 |
| `u62` | 与手环播放器 `com.azki.music` 的 `AZMC` 协议实现（直传、曲库、歌单、媒体信息等） |
| `sv1`/`vw1`/`u72` | 与 `com.azki.music`、`dev.azki.native-manager` 的 interconnect 封装；`u72` 实现 `AZNF` 协议（设备管理器注册、分块资源传输、容量查询） |
| `j93` | `(型号, 固件)` → Lua 模板映射；`-direct.lua` 模板禁用 token 检查表 |
| `com.azuma.azvf.core.music.*` | `MusicImportService` 前台服务、`NativeMusicClient` 状态码/异常、`OpusNative`、`SbcNative`、`FfmpegDecoder` |

### 2.2 设备连接与安装

* `MiWearNative` + `libazvfnative.so` 实现了小米手环的 BLE/SPP 协议、AuthKey 会话、表盘安装、快应用安装、通知/天气/健康数据等；`assets/rescue` 则通过急救模式 BLE 写 `/dev/ap`。
* 资源（表盘/快应用/“Azki app”/固件）由 `https://install.azki.ai` 下发：爱发电订单号或兑换码核销 → 绑定设备序列号 → 返回 `SignedResourceMetaDto`（含 `resType`、大小、分块大小、每块 SHA-256、manifest 签名与 keyId）。`resType` 16=表盘、64=快应用，id 为 `azki` 的资源在界面上显示为“Azki app”。
* `dev.azki.native-manager`（Azki 管理器）是设备上的辅助快应用，可通过 `AZNF` 分块协议快速安装/更新资源并查询容量；它也是播放器直传/曲库管理的前置条件之一。

---

## 3. 歌曲导入链路（已还原）

### 3.1 手机端转码

1. 用户选歌后，`l22` 读取元数据与封面（`FfmpegDecoder` 读标签/时长，`MediaMetadataRetriever` 备选）。
2. 用 `i93.a()` 把源文件解码为 44.1 kHz 立体声 PCM；`FfmpegDecoder` 作为兜底。
3. 按所选音质编码：
   * 界面档位：标准=bitpool 28、较高=38、高=44，另有 Opus 模式；bitpool 20 与 53 也在合法集合中（`w8.a = [20,28,38,44,53]`）。
   * SBC：`SbcNative` 输出 `bitpool*2+12` 字节/帧的 SBC 帧（44.1 kHz、双声道、8 blocks、8 subbands、Loudness）。
   * Opus：`OpusNative` 输出固定槽位包，记录 `max_packet_bytes`、`packet_count`、`pre_skip`。
   * 限制：单曲编码后 ≤ 16 MiB、时长约 ≤ 10 分钟、帧数 ≤ 206718。
4. 写 AMZ1 512 字节头（见 [amz1-format.md](./amz1-format.md)）：标题/歌手规范化后写入 64/256 偏移处，计算头 CRC-32 和音频 SHA-256。
5. 如果服务端签名可用：请求歌曲签名，拼 `AZS1` 头 + 每 64 KiB 的 SHA-256 前缀 + 256 字节签名；不可用时按较低音质放行（界面文案“这首歌将以最低音质播放”）。
6. 如果启用了封面/歌词同步：把封面缩放为 176×176 RGB565，生成 `AMV1` 块，再包一层 `AMF1` 80 字节头追加在 AMZ 后面。

### 3.2 载体表盘（carrier）打包

APK 里自带 Lua 模板，但**载体表盘底包**来自服务端 `MusicKit` 响应里的 `carrierTemplate`（base64 的 Vela 表盘二进制）。打包逻辑（`w91` 约 1700–2000 行）：

```
偏移 40    64 字节：transaction（36 字符 UUID，补 0）
偏移 104   64 字节："Azki Music Song"
偏移 216   u32：新增文件数（3）
偏移 220   u32：资源表起始偏移 = 模板补齐 4 字节后的长度
资源表     每项 16 字节：
           u32 0x05000000 + index
           u32 0
           u32 文件数据偏移
           u32 数据块长度
数据块     u32 (文件名长度<<24 | 数据长度)
           u8[16] 0
           文件名 UTF-8
           数据
```

三个文件固定为：

| 表内路径 | 内容 |
|---|---|
| `_lua/_Lua/main.lua` | 模板替换占位符后的导入脚本 |
| `_lua/_Lua/shellpp_ii.bin` | 完整的 AMZ1 文件 |
| `_lua/_Lua/shellpp_ii_icon.bin` | 空文件 |

模板占位符：`@TRANSACTION@`、`@TITLE@`、`@RESOURCE_SHA@`（AMZ 的 SHA-256 十六进制前 30 字符）、`@RESOURCE_BYTES@`、`@HEADER@`（AMZ 头 512 字节的 Lua 字符串转义形式）。

> 校验：`j93.b` 列出了 `os.rename/os.remove/os.execute/os.exit/os.tmpname`，只对 `-direct.lua` 模板做禁用检查（因为新沙箱没有这些接口）；n67-local 模板本身使用 `os.rename`。

### 3.3 表盘端 Lua 导入器（n67-local.lua）

Lua 脚本运行在 Vela 表盘 Lua 5.4 + LVGL 环境里，只做纯文件 I/O（作者注释“无固件调用、无原生注册”）：

1. 只读 `SCRIPT_PATH..'shellpp_ii.bin'`，校验长度与 512 字节头；
2. `storage_prepare()`：检查 `azki-cleaning.bin` 锁，读取 `/data/azki/layout-v1` 是否为 `AZKI1`，决定新/旧目录布局；
3. 扫描 0–31 槽位（新布局会读 `azki-library.a/b` 高水位扩大范围），用“头 512 字节相同”识别已存在歌曲实现重复导入覆盖，否则找空槽；
4. 以 16 KiB 分块写入 `<slot>.amz.part`，再逐块读回与原数据比对（进度 0→65%→99%）；
5. `os.rename` 原子提交到 `/data/azki/music/NN.amz`（或旧布局 `/data/azki-song-NN.amz`）；
6. 写回执 `/data/azki/import/azki-import-<transaction>.txt`：
   `AZKI1 <tx> <sha> <bytes> <COMMITTED|STOPPED|QUIESCENT|COPYING> <slot>`
   并维护 `azki-managed.bin`（96 字节/条路径索引）和 `azki-import-active.bin` 事务锁；
7. 表盘上显示“添加成功/失败”，AzkiDeck 通过设备文件读取拿到回执确认后再清理临时表盘。

### 3.4 直传通道（较新的播放器）

`l22.I()` 走 `ww1.w()` → `u62` 协议，把 AMZ 分块经 interconnect 直接发给手环上的 `com.azki.music`：

* 帧格式 `AZMC`：16 字节头 = `"AZMC"` + 版本 1 + type(u8) + seq(u16 LE) + 8 字节随机 session；消息体按 type 定义；
* 分块大小 = `min(24576, ((MTU - 128) / 512) * 512)`；
* 典型状态码：`-16` 手环忙（连接着耳机/音箱时禁止导入）、`-28`/`-5`/`-12`/`-23`/`-24` 空间/写入问题、`-116` 校验失败、`-22` 数据不连续、`-2/-17/-125` 会话失效；
* 回执由播放器上报并校验（`a62`：slot、offset、stage、hash）。

这说明**新版 Azki Music 播放器自身能直接写 `/data/azki`**——要么它是原生件，要么借助了安装器/管理器授予的特权通道（普通快应用的 `system.file` 只能访问 `internal://` 沙箱）。

---

## 4. 手环端播放器与蓝牙播放分析

### 4.1 可确认的事实

1. **播放器端包名 `com.azki.music`**，使用 Vela interconnect 与手机通信；`dev.azki.native-manager` 负责资源安装/管理。
2. **歌曲是预编码 SBC 帧**（AMZ1），并非常规 MP3/AAC 文件；Opus 模式只是另一种存储编码（更省空间、手环解码更吃力）。
3. **Band 9 Pro 固件（n67 3.1.187/190）里有完整的蓝牙音频底层痕迹**（对 `n67_vela_ap_3.1.190.bin` 做字符串扫描）：
   * `bt_stack_state` 调试掩码表列出 `AVCTP / AVDTP / AVRCP / HFP`；
   * kvdb 键 `a2dp_state`；
   * `media_player_bt_event_cb`、`audio share cmd`（play/pause/volume/prev/next/sync）；
   * 原生“耳机”设置页：`headphone`、`my_headphone.settings`、`nby_headphone.settings`、`connect_nbyheadphone_bt_discovery`、`bt_device_bonded_callback`、`myheadphone_list_item_click_event`、`connect myheadphone / nbyheadphone`；
   * BES 音频通道：`BES_AUDIO API`、`nuttx_audio_*`、硬件/协处理器 OPUS 编解码；
   * 共享设备/音频输出切换：`share_device`（手机/电视/音箱/耳机）、`player_source_share_device_control`。
4. **第三方快应用在 Band 9/9 Pro 上被严格限制**（官方支持表）：
   * `system.bluetooth.ble`：不支持；
   * `system.fetch`：不支持；
   * `system.request`：不支持；
   * `system.interconnect`：支持（官方 interconnect 文档 + 社区项目 band-remote 实测）；
   * `system.audio`：固件里有实现（`nativeAudioInst`、`audio.play/pause/stop/getPlayState`、蓝牙耳机控制事件），但没有公开的耳机配对/扫描接口；
   * 微服务（`services` + `system.serviceclient`）在新版 Vela 文档存在，n67 3.1.190 固件字符串里未发现 `serviceclient`，是否支持需真机验证。
5. **固件里没有 `AMZ1`/`Azki` 明文**（按字节扫描 `n67_vela_ap_3.1.187/190.bin`），因此不能证明系统自带播放器认识 AMZ 格式。

### 4.2 最可能的实现方式

结合 `.amz` 的设计与固件能力，最合理的架构是：

```text
Android (AzkiDeck)                         Band 9 Pro (n67)
------------------                         ----------------
解码 MP3/FLAC → PCM
  ↓ SBC 编码（bitpool 28/38/44）
AMZ1 = 512B 头 + 原始 SBC 帧 + [签名/封面歌词]
  ↓ 表盘 Lua 导入 或 AZMC 直传
                                         /data/azki/music/NN.amz
                                         com.azki.music 播放器
                                            ├─ 解析 AMZ1，取 SBC 帧
                                            ├─ 按 A2DP/AVDTP 打包（SBC 已是码流，无需重编码）
                                            └─ 送 BES 蓝牙音频通路 → 已配对耳机
```

* 为什么预编码 SBC：手环 CPU 弱、蓝牙音频协处理器资源紧张；手机代做 SBC 编码后，环上只做“读帧 + RTP/AVDTP 封装”，功耗和延迟最优。Opus 模式则需要在环上解码甚至再转码成 SBC，所以官方文案明确提示“小米手环 9 解码较慢，Opus 歌曲需先在手环上预转码再播放，否则会卡顿”。
* 为什么支持固件版本卡得极死（n67 仅 3.1.187/190）：这套方案依赖固件内部 A2DP/耳机的具体实现/地址或内部服务（并且 APK 专门内置这两个版本的 `vela_ap` 急救镜像），换固件内部符号/页面一变就会失效。
* 安装器表盘为什么重启就失效：播放器大概率不是走普通“常驻安装”的第三方快应用，而是安装器表盘在运行时通过固件内部能力加载/注册的播放器（或临时包），重启后注册丢失；歌曲（`/data` 文件）和蓝牙配对信息（`/data/misc/bt`）保留。因此需要保留安装器表盘随时恢复。社区资料里也有直接线索：n67 3.1.187/190 上 Azki 的 Lua 导入脚本特意注明“no firmware calls or native registration”，反过来暗示安装器/播放器确实用了固件调用或原生注册。
* 关于蓝牙配对 UI：Azki 播放器里的“搜索耳机”很可能就是拉起固件原生的耳机配对页（或通过隐藏 feature 调用同一套 Bluetooth 服务），因为第三方快应用没有任何经典蓝牙扫描/配对 JS API。`jumpApp`（`native://`）或 `system.internal.activity` 都可能被用来跳转，但具体 target/URI 属于固件注册表，需真机抓日志确认。

> 结论：APK 本身没有携带播放器 RPK/原生模块，无法静态确认它最终用的是 `system.audio` 还是私有 A2DP 通道、以及配对页的真实入口；但从 AMZ 载荷（SBC）与固件音频栈判断，**“预编码 SBC 直通 A2DP + 固件内部耳机/音频服务”** 是与所有证据最自洽的方案。

### 4.3 固件蓝牙连接实现（n67 3.1.190 静态逆向）

本节是对 `n67_vela_ap_3.1.190_full.bin`（`0x76A438` 字节，SHA-256 `3e264bc2…abf82f`）直接反汇编得到的结论。**先纠正一个地址映射**：此前把代码基址记成 `0x0C0C0000` 是错的（差 `0x40000`），正确映射为：

```
代码地址   = 0x0C080000 + 文件偏移
缓存数据别名 = 0x2C080000 + 文件偏移
非缓存别名  = 0x28080000 + 文件偏移
```

校验方法：事件 `0x00160005` 的订阅回调字面量是 `0x0C2BF981`；只有按 `0x0C080000` 基址才会落到文件 `0x23F980`——那里确实是一个“比较参数是否等于 `0x00160005` 再调用处理函数”的合法函数；按旧基址会落进 `tbb` 跳转表中间。`inspect_ap()` 也给出 `reset_entry=0x0C080011`（文件 `0x10` 处为 `ldr r0,=…; bx r0`）、`reset_sp=0x2015FE60`、`FLASH_BASE=0x2C000000`、`OTA_CODE_OFFSET=0x80000`、`FLASH_SIZE=0x800000`。

#### 4.3.1 蓝牙协议栈分层

```text
Settings UI / 耳机设置页 (n67 原生设置 App)
        │  事件总线 0x0016xxxx + 全局耳机列表
        ▼
bts_gap  (bts_start_discovery / bts_create_bond / bts_remove_bond …)
        ▼
btm_gap  (btm_start_discovery / btm_create_bond / btm_connect_bt_link …)
        ▼
gap_interface vtable  (结构体 +8，方法偏移 +0x44 起)
        ▼
bluelet 主机栈 (bluelet_gap_start_discovery / stop_discovery /
                remove_bond / check_bonded_headset / get_bonded_device)
        ▼
BES1503 控制器/驱动 (bt_drv_*、BT_DRV 1503 patch)
```

* `btm_start_discovery` 位于 `0x0C3BD654`（文件 `0x33D654`）。它先取 `[this+8]` 的 `gap_interface`，再 `blx [iface+0x44]` 完成真正的扫描；`gap_interface` 为空时打印 `[567][btm_gap]: %s GAP interface is NULL`。同族的 `btm_create_bond`（`0x0C3BD474`）、`btm_connect_bt_link`（`0x0C3BD8A4`）、`btm_remove_bond`、`btm_get_bonded_devices`、`btm_cancel_bond`、`btm_start_service_discovery` 都走同一张 vtable，因此**直接 `BL` 扫描找不到调用者**——上层全部通过接口指针调用。
* `bluelet` 侧符号集中在文件 `0x5C98xx–0x5CA3xx`：`bluelet_gap_start_discovery`、`bluelet_gap_stop_discovery`、`bluelet_gap_remove_bond`、`bluelet_gap_check_bonded_headset`、`bluelet_get_bonded_device`、`bluelet_get_ble_bonded_device`、`send_bt_bonded_devices`、`gattc_*`。
* 协议能力表（文件 `0x67C520` 的 `bt_stack_state` 字符串表）列出：`HCI / L2CAP / SDP / RFCOMM / ATT / OBEX / AVCTP / AVDTP / AVRCP / SMP / HFP`。键值 `a2dp_state`（文件 `0x66F5E3`）说明音频状态被持久化。
* 音频底层：`BES_AUDIO`、`nuttx_audio_open/start/stop/close/encode/decode`、`nuttx_audio_opus_*`、`playback_audio_callback`、`audio_flinger`、`g_bes_audio`（文件 `0x6CE7xx` / `0x7210xx`）。

#### 4.3.2 原生“耳机”设置页与配对调用链

页面资源键（UTF-8，数据别名）：

| 字符串 | 数据地址 | 文件偏移 |
|---|---|---|
| `headphone` | `0x2C6A8DB8` | `0x628DB8` |
| `my_headphone.settings` | `0x2C76F2CC` | `0x6EF2CC` |
| `nby_headphone.settings` | `0x2C6A8E5F` | `0x628E5F` |
| `bt.settings` | `0x2C76DDED` | `0x6EDDED` |

已配对的点击回调与附近设备回调：

| 函数 | 地址（新基址） | 文件偏移 | 作用 |
|---|---|---|---|
| `myheadphone_list_item_click_event` | `0x0C2C397C` | `0x24397C` | 点已配对列表项：置忙、写待连地址、发布 `0x00160005` |
| `connect_nbyheadphone_bt_discovery` | `0x0C2C3A00` | `0x243A00` | 点附近列表项：同上 |
| 共享连接包装 | `0x0C2C3864` | `0x243864` | 置 `0x200CC058=1`，把 BD_ADDR 复制到 `0x200CC1A4`，发布 `0x00160005` |
| `bt_discovery_started_callback` | `0x0C2C3908` | `0x243908` | 扫描开始日志/刷新 |
| `bt_connection_state_change_callback` | `0x0C2C58xx` | `0x2458xx` | 连接状态变化 → 刷新 UI |
| 列表 UI 构建 | `0x0C2C04E4` | `0x2404E4` | 构建“我的耳机 / 附近耳机”列表 |

事件 `0x00160005` 的订阅者（用 `eventbus_subscribe(id, cb, …)` 的调用点确认）：

```
0x0C2BF980  (file 0x23F980)
  push {r7,lr}
  ldr r2,[r0]              ; 事件结构第一个字段 = event id
  ldr r3,=0x00160005
  cmp r2,r3 ; bne ret
  ldr r3,=0x200CC198 ; ldr r3,[r3] ; cbz ret
  ldr r3,=0x200CC12C ; ldrb r3,[r3,#4]   ; “我的耳机”列表计数
  ldr r2,=0x200CC138 ; ldrb r2,[r2,#4]   ; “附近耳机”列表计数
  orrs r3,r2 ; beq ret
  bl 0x0C4B95DC            ; 打开/刷新耳机设置页
```

`0x0C4B95DC`（文件 `0x4395DC`）会加载 `bt.settings`、`my_headphone.settings`，创建标题 id `0x172` 的页面并绑定列表/滚动控件——也就是说，**`0x00160005` 的语义是“打开/刷新系统耳机设置页”，真正的扫描/配对/连接由该原生页面持有 `gap_interface` 后执行**。

全局状态（RAM）：

| 地址 | 含义 |
|---|---|
| `0x200CC058` | 连接中/忙标志 |
| `0x200CC12C` | “我的耳机”数组基址（项步长 `0x47`，`+0x46` 为状态） |
| `0x200CC138` | “附近耳机”数组基址（同结构） |
| `0x200CC1A4` | 待连接的 6 字节 BD_ADDR |
| `0x200CC198` | 蓝牙可用/服务句柄 |
| `0x200CC224` / `0x200CC228` | 当前选中索引 / 事件订阅句柄 |

另外，`0x00160000–0x00160037` 是一整族内部事件（设置/耳机/应用框架），发布点集中在设置 App 代码区（文件 `0x23F000–0x255000`）。其中 `0x160016 / 0x160017 / 0x160023` 由文件 `0x23E6xx` 的 JS 桥接桩发布，但对应的绑定名并非公开的 `system.bluetooth` API。

#### 4.3.3 快应用能用的音频接口（从 AIOTJS 绑定字符串还原）

`@system.audio` 的实现字符串位于文件 `0x6BC824–0x6BD494`，可确认的完整对象模型如下：

* 属性：`src`、`title`、`album`、`artist`、`currentTime`、`duration`、`percent`、`play`、`autoplay`、`loop`、`volume`、`muted`、`streamType`（取值见 `MUSIC` / `VOICECALL`）。
* 事件：`onplay`、`onpause`、`onstop`、`onloadeddata`、`onended`、`ondurationchange`、`onerror`、`ontimeupdate`。
* **蓝牙耳机按键 / AVRCP 回调**：`onctrlplay`、`onctrlpause`、`onctrlstop`、`onctrlplaynext`、`onctrlplayprev`、`onwillplaynext`、`onctrlvolumeup`、`onctrlvolumedown`、`onvolumechange`。
* 方法：`play()`、`pause()`、`stop()`、`getPlayState({success,fail})`。
* 特性门禁：`$app_require$: feature key … not found or feature not declared in manifest`；模块清单里明确存在 `system.interconnect`、`system.fetch`、`system.request`、`features`、`system.audio`。

`onctrl*` 系列的存在说明：**系统音频服务会把已连接耳机/音箱的 AVRCP 按键转发给快应用**。因此普通快应用虽然不能配对，但“播放并响应耳机按键”是官方能力，音频输出会走系统当前的音频路由（即已配对的 A2DP 耳机）。

#### 4.3.4 原生页面跳转（`native://`）

AIOTJS 桥里存在 `native://` 与 `__jumpApp`（文件 `0x686C28`、`0x686C32`，日志 `[jump native] uri:%s, param:%s` / `uri format error`），绑定描述符在文件 `0x34ED88`，实现入口 `0x0C2BE63D`。同一桥还支持 `hap://app/<pkg>`、`package://`、`internal://%s/%s`。但**接受 `native://` 的具体页面名/路由表未能静态确定**——最可能的候选就是资源键本身（`my_headphone.settings`、`nby_headphone.settings`、`bt.settings`）。原型已对这几个候选做多路探测，失败时回退为手动指引。

---

## 5. 对开发 Band 9 Pro 蓝牙音乐播放器的启示

### 5.1 公开 API 能做什么

* `system.audio` + `config.background.features: ["system.audio"]`：可以播放应用资源或 `internal://` 里的音频，支持后台继续播。已从固件绑定字符串确认其对象模型：属性 `src/title/album/artist/currentTime/duration/percent/play/autoplay/loop/volume/muted/streamType`；事件 `onplay/onpause/onstop/onloadeddata/onended/ondurationchange/onerror/ontimeupdate`；**耳机按键回调 `onctrlplay/onctrlpause/onctrlstop/onctrlplaynext/onctrlplayprev/onwillplaynext/onctrlvolumeup/onctrlvolumedown/onvolumechange`**；方法 `play/pause/stop/getPlayState`。这证明它接入了系统媒体/A2DP 输出与 AVRCP 遥控路径。
* `system.interconnect`：唯一可用的手机↔手环数据通道（需要快应用包名/签名与 Android 端一致）。可用于从手机伴侣 App 把歌曲/控制指令传进快应用沙箱（`internal://mass`），或用微服务接收。
* `system.file`：只能访问 `internal://cache/files/mass/tmp` 沙箱；不能直接读 `/data/azki`。普通第三方快应用也拿不到 `/data` 任意路径。
* 不能做的事：扫描/配对经典蓝牙耳机（无 BLE/Classic 接口）、直接 `fetch/request` 下载、直接调用 A2DP/AVDTP。

### 5.2 本仓库原型的定位

`band-player/` 是一个只依赖公开 API 的 **可运行基线**：

* 把歌曲作为 RPK 资源打包（`tools/pack_songs.py`），用 `system.audio` 播放，`config.background` 保持后台播放；
* 完整曲库/播放器/音量/上一首/下一首 UI，适配 336×480；
* 已接入固件确认的 AVRCP 控制回调（耳机/音箱的播放、暂停、上一首、下一首、音量键）与 `streamType="music"`，并同时写 `title/artist/album` 标签；
* 内置“蓝牙耳机”引导页：说明配对流程，并按固件资源键探测 `native://my_headphone.settings`、`native://nby_headphone.settings`、`native://bt.settings` 等候选（失败则提示手动进入设置）；可一键播放测试音验证耳机通路；
* `tools/amz_tool.py`：独立的 AMZ1 编码/解析/解码工具（含 AMF1/AMV1 封面歌词），用于研究 Azki 兼容格式和后续原生播放器。

### 5.3 要达到 Azki Music 的完整体验还需要什么

1. 真机验证 `system.audio` 在 9 Pro + 已配对耳机时能否直接出声，以及支持哪些格式（MP3/WAV/OGG/Opus）与资源路径 `/common/...`；
2. 找到系统“耳机”配对页的打开方式（测试 `jumpApp` 候选 URI、`system.internal.activity` target，或查系统设置菜单是否已直接暴露入口，或抓 NuttX 日志/反汇编固件注册表）；
3. 若 `system.audio` 能出声：只需补上“歌曲导入”环节（手机伴侣经 interconnect 分块写入 `internal://mass`，或继续用载体表盘把文件写进快应用沙箱路径）；
4. 若 `system.audio` 不能输出到蓝牙或不支持我们的资源路径：需要走 Azki 同款原生路线——用安装器表盘/Lua 特权写文件/注册原生播放器，直接调用固件 BES 音频 + A2DP 栈，或者研究 n67 固件的 `/dev`、`media_session`、`BES_AUDIO` 接口并做 native app/模块（可参考 Band 10 Pro 的 Canopus 蓝牙音频模块，但 n67 需自行适配）。

---

## 6. 未决问题 / 真机验证清单

* [x] 固件地址映射已校正：代码基址 `0x0C080000`、缓存数据别名 `0x2C080000`、非缓存别名 `0x28080000`（旧报告里的 `0x0C0C0000` 差 `0x40000`）；
* [x] 已定位耳机配对页调用链：列表点击 → 共享包装 `0x0C2C3864` → 发布 `0x00160005` → 订阅者 `0x0C2BF980` → 打开耳机设置页 `0x0C4B95DC`；
* [x] 已确认 `system.audio` 的 AVRCP 按键回调（`onctrlplay/pause/next/prev/volume*`）与 `streamType`、`getPlayState`；
* [x] 已确认蓝牙协议栈为 `bts_gap → btm_gap → gap_interface vtable → bluelet → BES1503`，且 `AVDTP/AVRCP/AVCTP/HFP` 均在能力表中；
* [ ] 9 Pro 上 `system.audio` 播放 `/common/music/demo.mp3` 是否成功、是否从耳机出声；
* [ ] 不配对耳机时 `system.audio` 是报错还是静默（手环无扬声器）；
* [ ] `native://my_headphone.settings` / `native://bt.settings` 等候选 URI 是否能在 n67 3.1.190 上跳转；真实路由表条目是什么；
* [ ] `jumpApp` 是否需要 manifest 声明、签名或白名单；
* [ ] n67 3.1.190 是否支持微服务（`services`/`serviceclient`）；
* [ ] `system.audio` 是否接受 `file:///data/azki/...` 绝对路径（若接受，配合可写 `/data` 的载体表盘即可做普通 MP3/WAV 播放器）；
* [ ] Azki 安装器表盘内播放器载荷的具体类型（RPK / Lua / 原生二进制）与加载方式（需真实安装器表盘样本才能定论）；
* [ ] 9 Pro 固件 A2DP source 的 BES 协处理器消息细节（`a2dp_state`、`media_session`、AVDTP 流启动时序）以及是否存在可被第三方快应用触发的服务。

---

## 7. 参考资料

* 小米 Vela JS 应用官方文档（`system.audio`、`system.interconnect`、`system.file`、`system.bluetooth.ble` 支持表、后台运行等）：<https://iot.mi.com/vela/quickapp/zh/>
* 洛汐文档库（未公开 feature：`jumpApp`、`system.internal.activity`、`system.settings`、`system.bluetooth` 扩展；Lua 表盘/系统模块与 `/data`、`/dev` 结构）：<https://docs.luoxe.cn/docs/vela/>
* openvela QuickApp Feature 框架：<https://github.com/open-vela/frameworks_runtimes_feature>
* openvela Bluetooth 框架（含 `bt_a2dp_source.h` 等原生 API）：<https://github.com/open-vela/frameworks_bluetooth>
* Canopus 蓝牙音频扩展及第三方播放接口（Band 10 Pro 生态，供原生 A2DP 实现参考）：<https://github.com/Searchstars/Canopus-Module-BluetoothAudio>
* 社区项目 `band-remote`：验证 Band 9 上 `system.fetch/request/bluetooth.ble` 不可用、`system.interconnect` 是唯一手机通信通道
* BandBBS / 米坛知识库 Azki Music 教程与常见问题（安装器表盘、重启恢复、导入/耳机兼容性说明）
* `atc1441/MiBand10-BES2700iMP-BEST1503-Hacking` issue #3：Vela 固件中 `install_quickapp` 读取 `_rpk/` + `rpk_info.json` 的分析（解释“把快应用包进表盘安装器”的背景机制）
