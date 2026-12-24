# 传输协议 v1

手机端与手环端之间**唯一的通信通道**。

`xms-wearable-lib` 只提供 `MessageApi.sendMessage(nodeId, byte[])`
这条字节流 —— 没有文件传输 API、没有流式 API、没有 QoS 保证。
所以所有业务语义都被编码成 **JSON 帧**，再套进这条字节流。

```
┌─────────────┐    interconnect 字节流    ┌─────────────┐
│  手机端     │◄──────────────────────────►│  手环端     │
│  Kotlin     │   每帧一个 JSON 对象        │  Vela JS    │
│  Gson 编解码 │   UTF-8 编码               │  JSON.parse │
└─────────────┘                           └─────────────┘
```

## 帧格式

```json
{ "type": "<frame_type>", ...payload }
```

| 约定 | 值 |
|---|---|
| 编码 | UTF-8 |
| 帧大小上限 | 单帧 ≤ ~20KB（base64 后）；分片保持 8192 字节原始数据 |
| 语义 | 请求-响应，**stop-and-wait**（同一 `type` 同一时刻只允许一帧在途） |
| 重试 | 超时 8s 重发同一帧，最多 3 次 |
| 未知 type | 接收方静默忽略（便于向后兼容） |
| 双向类型 | `send()` 收 JS **对象**（非字符串），出向 `encode()` 返回 `ByteArray` |

## 公共数据结构

### Track

```json
{
  "id": "001",
  "title": "晴天",
  "artist": "周杰伦",
  "album": "十一月的萧邦",
  "duration": 269000,     // 毫秒
  "size": 3420000,        // 音频字节数
  "lrcSize": 1842,        // 歌词字节数，0 = 无歌词
  "lrcName": "001.lrc",   // null 或 "" = 无歌词
  "file": "001.mp3",      // 裸文件名，目录由手环端拼接
  "lrc": "001.lrc"
}
```

> **`file`/`lrc` 存裸文件名是刻意的**。手环端写入用
> `musicUri('001.mp3')` 拼成 `internal://files/velamusic/music/001.mp3`，
> 删除也必须走同一个函数，否则会出现「写到 A、删到 B」的静默失败。

### StorageInfo

```json
{
  "totalStorage": 268435456,     // 256MB，flash 总量
  "usedStorage": 68157440,       // 已用（含系统占用）
  "reservedStorage": 67108864,   // 系统保留，不可用于音乐
  "actualAvailable": 133169152   // = total - used - reserved，真正的可用空间
}
```

`actualAvailable` 是**唯一应该用于空间判断的字段**。
直接用 `totalStorage - usedStorage` 会把系统保留区也算进来，
导致用户以为能装 150MB、实际只能装 60MB。

## 帧清单

### 会话建立

| 方向 | type | payload | 用途 |
|---|---|---|---|
| → | `hello` | `{app, version, appVersion}` | 握手，声明协议版本 |
| ← | `hello_ack` | `{protocol, appVersion, product, storage, error?}` | 回设备型号与空间 |
| → | `storage_query` | `{}` | 单独刷新空间 |
| ← | `storage_info` | `{storage, product}` \| `{error}` | 空间信息 |

### 曲目导入

| 方向 | type | payload | 用途 |
|---|---|---|---|
| → | `track_meta` | `{track}` | 预检（大小/空间）+ 协商分片大小 |
| ← | `track_meta_ack` | `{id, ok, chunkBytes?, reason?, need?, usable?, limit?}` | 预检结果 |
| → | `audio_chunk` | `{id, seq, kind:"audio", data}` | 音频分片，base64 |
| → | `lrc_chunk` | `{id, seq, kind:"lrc", data}` | 歌词分片，base64 |
| ← | `chunk_ack` | `{id, seq, kind, ok, received, reason?}` | 分片确认，`received` 为**累计**字节 |
| → | `track_done` | `{id, track}` | 通知本曲分片发完，请校验 |
| ← | `track_done_ack` | `{id, ok, size, lrcSize, expect?, reason?}` | 校验结果 |
| → | `playlist_push` | `{tracks}` | 写曲库索引 |
| ← | `playlist_push_ack` | `{ok, count}` | 曲库写入结果 |

### 删除

| 方向 | type | payload | 用途 |
|---|---|---|---|
| → | `delete_track` | `{id}` | 删单曲（音频 + 歌词 + 曲库条目） |
| ← | `delete_track_ack` | `{id, ok, count, code?}` | 剩余曲目数 |
| → | `delete_all` | `{}` | 清空全部 |
| ← | `delete_all_ack` | `{ok, count, code?}` | 删除的曲目数 |

### 保活 / 调试

| 方向 | type | payload | 用途 |
|---|---|---|---|
| → | `ping` | `{ts}` | 探活 |
| ← | `pong` | `{ts, serverTs}` | 回显 + 手环端时间戳（可用于校时） |
| ← | `log` | `{level, msg}` | 手环端主动上报日志 |

## 错误原因（reason）

| reason | 含义 | 手机端应提示 |
|---|---|---|
| `track_too_large` | 单曲 > 10MB | 请降低码率 |
| `lrc_too_large` | 歌词 > 256KB | 歌词文件过大 |
| `not_enough_space` | 空间不足 | 显示 `need` / `usable` |
| `mkdir_fail` | 手环建目录失败 | 手环存储空间异常 |
| `precheck_fail` | 预检流程异常 | 手环端异常 |
| `unknown_track` | 分片的 `id` 与当前导入曲目不符 | 通道乱序，重试 |
| `verify_fail` | 落盘校验异常 | 手环端异常 |
| `audio_mismatch` | 音频字节数不符 | 传输损坏，重试整曲 |
| `lrc_mismatch` | 歌词字节数不符 | 传输损坏 |

## 导入时序

```
手机                                    手环
 │                                       │
 ├──── hello ────────────────────────────►│
 │◄──── hello_ack {storage} ──────────────┤
 │                                       │
 ├──── track_meta {track} ───────────────►│  预检大小/空间
 │◄──── track_meta_ack {chunkBytes:8192} ─┤
 │                                       │
 ├──── audio_chunk seq=0 ────────────────►│  writeAudioChunk (截断写)
 │◄──── chunk_ack {received:8192} ───────┤
 ├──── audio_chunk seq=1 ────────────────►│  writeAudioChunk (追加)
 │◄──── chunk_ack {received:16384} ──────┤
 ├──── ... seq=2..N-1 ───────────────────►│
 ├──── lrc_chunk  seq=0 ─────────────────►│
 │◄──── chunk_ack ────────────────────────┤
 │ ...                                    │
 ├──── track_done {id, track} ───────────►│  读文件比对字节数
 │◄──── track_done_ack {ok,size} ────────┤  不一致则删掉残骸
 │                                       │
 │  （重复上面的循环，逐首）              │
 │                                       │
 ├──── playlist_push {tracks} ───────────►│
 │◄──── playlist_push_ack {ok,count} ─────┤
```

## 版本演进

`hello.version` 是整数协议版本，当前 `1`。

演进规则：

- **新增可选字段**：不升版本。接收方忽略未知字段。
- **新增帧类型**：不升版本。接收方对未知 type 静默忽略。
- **修改现有字段语义 / 删除字段 / 改变类型**：**必须升版本**。
  旧端收到高版本 `hello` 时应回 `hello_ack.error = "unsupported_version"`。

当前 v1 是初版，尚未在实际设备上跑过双向联调。
见 [`BUILD.md`](BUILD.md) 的联调步骤。
