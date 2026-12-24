# AMZ1 容器格式（逆向自 AzkiDeck 26.12.20）

AMZ1 是 AzkiDeck 在导入歌曲时生成的音频容器：手机端把 MP3/FLAC/WAV 等解码为 PCM，再用
SBC（或 Opus）重新编码后写入 `.amz`。手环端只负责播放这些已经编码好的帧。以下字段均从
`com.azuma.azkideck` 反编译代码 `defpackage/w91.java`、`w8.java`、`p93.java` 中还原，并用
`tools/amz_tool.py` 实际写出的文件验证过。

> 本文件只描述互操作所需的容器格式；未包含任何 Azki Music 的播放器代码或付费资源。

## 1. 总体布局

```text
+----------------------+ 0x000
| AMZ1 header (512 B)  |
+----------------------+ 0x200
| audio payload        |  SBC raw frames 或 Opus 槽位
+----------------------+
| [AZS1 trailer+sig]   |  可选，仅签名歌曲
+----------------------+
| [AMF1 + AMV1 blob]   |  可选，封面 / 歌词 / 主题色
+----------------------+
```

### 1.1 512 字节头（little-endian）

| 偏移 | 类型 | 说明 |
|---:|---|---|
| 0x000 | char[4] | `"AMZ1"` |
| 0x004 | u16 | 版本 = 1 |
| 0x006 | u16 | 头长度 = 512 |
| 0x008 | u32 | audio payload 字节数 |
| 0x00c | u32 | 帧数（SBC 为帧数；Opus 为换算后的 SBC 帧数，用于进度/时长） |
| 0x010 | u32 | 采样率 = 44100 |
| 0x014 | u16 | SBC 单帧字节数 = `bitpool*2 + 12`（Opus 时为最大包长） |
| 0x016 | u8 | bitpool（20/28/38/44/53） |
| 0x017 | u8 | 声道数 = 2 |
| 0x018 | u8[32] | audio payload 的 SHA-256 |
| 0x038 | u16 | 标题 UTF-8 字节数（≤192） |
| 0x03a | u16 | 歌手 UTF-8 字节数（≤192） |
| 0x03c | u32 | CRC-32（计算时先把 0x03c..0x040 置 0） |
| 0x040 | char[192] | 标题（UTF-8，尾部补 0） |
| 0x100 | char[192] | 歌手（UTF-8，尾部补 0） |
| 0x1c0..0x1f0 | — | SBC 模式必须全 0 |
| 0x1f0 | u8 | Opus 模式 = 1；SBC 模式 = 0 |
| 0x1f2 | u16 | Opus：每包槽位大小（最大包字节数） |
| 0x1f4 | u32 | Opus：包数量 |
| 0x1f8 | u16 | Opus：pre-skip 采样数 |
| 0x1fa | u16 | Opus：960（每包 20 ms @ 48 kHz 的采样数） |
| 0x1fc | u32 | Opus：保留 0 |

校验规则（播放器/导入器会检查）：

1. `magic == "AMZ1"`、`version == 1`、`header_size == 512`；
2. 头 CRC-32 与 0x03c 处一致；
3. `SHA-256(audio payload) == header[0x18:0x38]`；
4. SBC：`audio_len % (bitpool*2+12) == 0`，`frame_count == audio_len / frame_len`，
   0x1c0..0x200 置零区域有效；
5. Opus：`audio_len == max_packet_bytes * packet_count`，0x1f0==1 等字段一致。

### 1.2 音频载荷

**SBC 模式（常规导入）**

* 44.1 kHz、双声道（dual channel）；
* 8 blocks、8 subbands、Loudness 分配；
* bitpool ∈ {20, 28, 38, 44, 53}（App 界面主要使用 28/38/44，53 为更高档位）；
* 每帧长度恰好是 `bitpool*2 + 12` 字节（例如 bitpool=38 → 88 字节），脉冲编码为
  原始 SBC 帧，没有额外封装。

`tools/amz_tool.py` 通过 `ffmpeg` 解码为 44.1 kHz 立体声，再调用 `sbcenc -B 8 -s 8 -d -b N`
生成完全一致的帧（`-d` dual channel，帧长满足 `2*bitpool+12`）。

**Opus 模式**

手机端用 libopus 编码（原始包按固定槽位大小存放），头里记录 pre-skip、包数等；手环端解码
/转码。AzkiDeck 的文案明确说明小米手环 9 上 Opus 直接播放会卡顿，需要先在环上“预转码”。

### 1.3 AZS1 签名尾块（可选）

```text
0x00  char[4]  "AZS1"
0x04  u16      1
0x06  u16      64
0x08  u32      块大小 = 65536
0x0c  u32      块数量 = ceil(audio_len / 65536)
0x10  u8       keyId
0x11  u8[3]    0
0x14  u8[6]    由 12 位十六进制激活/同步码得到的 6 字节
0x1a  u8[2]    0
0x1c  u32      签发时间（Unix 秒）
0x20  u8[32]   0
0x40  u8[16*N] 每个 64 KiB 块 SHA-256 的前 16 字节
       u8[256] 服务端下发的 256 字节签名
```

### 1.4 AMF1 + AMV1（可选，封面 / 歌词 / 主题色）

紧跟在音频（以及可选 AZS1）之后：

```text
AMF1 header (80 B):
0x00 char[4] "AMF1"
0x04 u16 1, u16 80
0x08 u32 AMV1 blob 长度
0x0c u32 0
0x10 u8[32] AMZ 512 字节头的 SHA-256
0x30 u8[32] AMV1 blob 的 SHA-256
0x50 AMV1 blob ...
```

AMV1 blob（32 字节头）：

| 偏移 | 类型 | 说明 |
|---:|---|---|
| 0 | char[4] | `"AMV1"` |
| 4 | u16 | 1 |
| 6 | u16 | flags：有封面时含 0x3，有歌词时含 0x4 |
| 8 | u32 | 封面 RGB565 数据长度（176×176×2 = 61952） |
| 12 | u16 | 封面宽（176） |
| 14 | u16 | 封面高（176） |
| 16 | u16 | 歌词行数 |
| 18 | u16 | 每行字节数 = 200 |
| 20 | u8[9] | 主题色（无封面时使用默认三色） |
| 29..32 | — | 0 |
| 32 | u8[coverLen] | RGB565 像素（小端） |
| ... | u8[lines*200] | 每行 UTF-8，尾部补 0 到 200 字节 |

## 2. 存储约定（手环侧）

Azki Music 的 Lua 数据导入器使用了以下路径（节选自 APK 内 `assets/music/n67-local.lua`）：

* 新版布局：`/data/azki/layout-v1` 内容为 `AZKI1`；歌曲位于
  `/data/azki/music/NN.amz`，导入记录位于 `/data/azki/import/`，曲库高水位文件为
  `/data/azki/library/azki-library.a|b`；
* 旧版布局：歌曲位于 `/data/azki-song-NN.amz`；
* 导入回执：`/data/azki/import/azki-import-<transaction>.txt`（`AZKI1 <tx> <sha> <bytes> <STATUS> <slot>`）。

这些路径和回执格式是 Azki 自身导入协议的一部分；我们的原型播放器不依赖它们，而是把歌曲作为
QuickApp 应用资源打包，使用公开的 `system.audio` 播放。
