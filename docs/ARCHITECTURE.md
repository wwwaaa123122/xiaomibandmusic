# 架构

## 目标与约束

在**小米手环 9 Pro**上做一个离线音乐播放器：蓝牙耳机听歌、滚动歌词、
脱离手机独立播放。手环端尽量薄，重活放手机端。

手环 9 Pro 的硬件现实决定了一切设计：

| 约束 | 后果 |
|---|---|
| 不支持 BLE 外设（`@system.bluetooth.ble` 不支持） | 手环无法配耳机，耳机配对是**一次性系统级操作** |
| 32MB RAM / 256MB flash | 单曲 ≤ 10MB，曲库 ≤ 40 首，歌词渲染 ≤ 300 行 |
| 无二进制传输 API | 音乐必须走**分片 base64 over JSON** |
| 蓝牙消息通道约 30–80 KB/s | 一首 4MB 的歌约 1–2 分钟 |

## 整体拓扑

```
                    蓝牙耳机（用户在手环系统设置里手动配对，一次性）
                        ▲
                        │ A2DP
                        │
┌─────────────┐   openvela 音频子系统
│  小米手环 9P │◄─────────────────────────┐
│             │                          │
│  Vela 快应用 │   internal://files/...   │  local music
│  com.vela-  │                          │
│  music.band │   playlist.json          │
│             │◄──── 滚动歌词渲染         │
└──────┬──────┘                          │
       │                                 │
       │  interconnect（JSON over BLE）   │
       │  com.velamusic.band             │
       ▼                                 │
┌─────────────┐                          │
│  手机端 App  │                          │
│  Kotlin     │   SAF 读音乐 → 转码 MP3   │
│             │   → 分片 base64 推送       │
└─────────────┘
```

三个边界：

1. **手机 ↔ 手环**：唯一的数据路径，`xms-wearable-lib` 的字节消息。
   没有文件传输 API，所以音乐被切成 8192 字节 base64 分片逐帧推送。
2. **手环快应用 ↔ openvela 音频子系统**：`@system.audio`。
   手环端唯一的播放能力来源。
3. **手环 ↔ 耳机**：**不在任何 App 的控制范围内**。
   见 [`HARDWARE-LIMITATIONS.md`](HARDWARE-LIMITATIONS.md)。

## 手环端（`band/`）

Vela JS 快应用，`designWidth: 336`，`minPlatformVersion: 1200`。

```
band/src/
├── manifest.json          # package com.velamusic.band（必须与手机端一致）
├── app.ux
├── pages/index/index.ux   # 单页播放器（约 530 行，全 inline，无自定义组件）
└── common/
    ├── utils/
    │   ├── config.js        # 唯一常量来源：路径/上限/分片大小
    │   ├── fileApi.js       # Promise 化的 @system.file 封装
    │   ├── storageInfo.js   # 设备表 + 空间计算
    │   ├── lrc.js           # LRC 解析（offset/多时间戳/二分查找）
    │   ├── tracks.js        # 曲库读写 + URI 拼接
    │   ├── transport.js     # interconnect 收发 + 消息分发
    │   └── importer.js      # 导入状态机（协议服务端）
    ├── icon/                # SVG/PNG 图标
    └── music/               # demo.wav + demo.lrc（自检用）
```

### 关键设计决定

**1. 用 `<scroll>` 而不是 `overflow`。**
Vela 文档里**没有** `overflow` 这个样式属性。滚动歌词用
`<scroll id="lyricScroll">` + `$element('lyricScroll').scrollTo({top, behavior:'smooth'})`。

**2. 歌词直接 inline 在页面里，不用自定义组件。**
Vela 的 `:prop` 自定义属性绑定语法存在版本差异，
inline 用 `for="{{(idx, ln) in lines}}"`（注意是 **`$idx`**，不是 `$index`）
绕开这个坑。

**3. 进度条用内联 style 而不是 `:percent` 绑定。**
`<progress type="arc">` 的 `:percent` 动态绑定在部分固件上不稳定，
改用 `style="width: {{progressPct}}%"` 挂在普通 `<div>` 上。

**4. 播放/暂停按钮用 `if/else` 两个 `<image>`，不用动态 `:src`。**
避免单属性动态绑定的不确定性。

**5. 防御性双重 JSON.parse。**
`transport.parsePayload()` 对收到的数据串**解析两次**，
兼容固件把字符串再包一层引号的情况。

**6. 所有 `@system.*` 调用走 Promise 化封装。**
`fileApi.call()` 必须**展开参数对象**再挂 success/fail ——
这里踩过一个真实 bug：早期版本只构造了 `{success, fail, complete}`，
把 `uri`/`buffer`/`append` 全丢了，写文件静默指向 `undefined`，
E2E mock 才抓出来。

## 手机端（`phone/`）

Android App，`applicationId = com.velamusic.band`。

```
Kotlin 源码（8 个文件，约 1900 行）
├── data/Protocol.kt        协议帧定义 + Gson 编解码（与手环端一一对应）
├── BandRepository.kt       穿戴 SDK 封装：发现设备 / 注册监听 / 请求响应关联
├── transfer/BandPusher.kt  导入状态机：握手→预检→分片→校验→写曲库
├── transfer/Chunker.kt     字节切片 + base64
├── media/                  格式转换
└── MainActivity.kt         UI + 调度
```

### 为什么手机端要做转码

手环端 `@system.audio` 在 openvela 上主要保证 MP3 / WAV。
AAC 需要 ADTS 头才能被裸文件解码器识别，各固件支持不一致；
WAV 是 MP3 体积的 6–10 倍，256MB 装不下几首歌。

所以：**输入格式不限（MediaExtractor 认的都能解），输出统一 MP3 128kbps**。

- MP3 输入 → 直通复制（零依赖，国内音乐库绝大多数是 MP3）
- 其它格式 → `MediaCodec` 解码成 PCM → `LAME` 编码成 MP3

### 为什么用 stop-and-wait

蓝牙消息通道**没有有序保证、没有流控**。如果并发发多个分片：

- 后到的分片可能先到达 → 追加写入错乱；
- 手机不知道手环哪片写成功了 → 无法判断何时该发 `track_done`；
- 单帧 20KB 容易丢 → 重传会淹没通道。

所以：**每发一片就等它的 `chunk_ack`**。代价是吞吐量低，
但这是唯一在不可靠通道上能保证字节完整的策略。

### 歌词来源优先级

`SAME_FILE` 模式下：先找同目录同名 `.lrc`，取不到再退回内嵌标签。
SAF 只能逐文件授权，所以读同目录 `.lrc` 需要用户额外授权一个目录
（`ACTION_OPEN_DOCUMENT_TREE`），App 会在用户第一次选择该模式时提示。

## 数据流（完整一次导入）

```
用户点「选择音乐」
  └─ SAF picker → content URI
       │
用户点「开始导入」
  └─ 后台线程：
       │
       ├─ 1. 取歌词
       │     LrcExtractor.extract(mode, uri, treeUri, name)
       │     ├─ SAME_FILE → 同目录 .lrc → 退回内嵌
       │     ├─ EMBEDDED  → MediaMetadataRetriever METADATA_KEY_LYRICS
       │     └─ NONE      → null
       │
       ├─ 2. 转码
       │     MusicConverter.convert(uri, outDir, id, encoder)
       │     ├─ MP3 → 复制 →  id.mp3
       │     └─ 其它 → MediaCodecDecoder(uri)  ──PCM──►  LameJniEncoder
       │
       └─ 3. 推送（BandPusher）
             ├─ hello / hello_ack      拿设备型号 + 空间
             ├─ track_meta / ack       预检 + 协商分片大小
             ├─ audio_chunk × N        8192B base64，逐片确认
             ├─ lrc_chunk × M
             ├─ track_done / ack       手环读文件比对字节数
             └─ playlist_push / ack    写曲库索引
```

## 错误处理策略

| 层次 | 策略 |
|---|---|
| 单分片 | 超时 8s / 失败 → 重发同一分片，最多 3 次 |
| 单曲目 | 任一片 3 次失败 → 整曲失败，**不中断批量**，继续下一首 |
| 整曲校验 | 手环读文件比对字节数，不符 → 删掉残骸并回 `reason` |
| 空间 | 每首前检查 `actualAvailable`，不足 → 跳过并提示 |
| 整体 | 用户可点「取消」，当前曲目的分片会被丢弃（手环端下次覆盖写入） |

## 签名约束

`@system.interconnect` 要求**手机端 `applicationId` = 手环端 `manifest.package`**，
且**两边使用同一签名证书**，否则通道永远握不上手。

```
手机端 applicationId : com.velamusic.band
手环端 package        : com.velamusic.band      ← 必须相同
签名文件              : band/sign/release/      ← 必须相同
```

生成方式见 [`../band/sign/README.md`](../band/sign/README.md)。
