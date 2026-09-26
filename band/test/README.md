# 手环端协议测试

在无真机的环境下验证导入协议的正确性。

## 运行

```sh
cd band
npm test
```

或

```sh
node test/run.mjs
```

## 测试了什么

37 项断言，覆盖：

| 组 | 内容 |
|---|---|
| LRC | offset / 多时间戳 / 二分查找 / `formatTime` |
| 存储 | 设备表 + 保留量扣减 → `actualAvailable` |
| 导入 | hello 握手 → track_meta 预检 → 分片写入 → track_done 校验 |
| 幂等 | 同曲目重复导入是覆盖而不是重复 |
| 删除 | 删单曲同时清音频/歌词/曲库条目 |
| 心跳 | ping / pong |
| 保护 | 拒绝 >10MB 音频 / >256KB 歌词 / 未知曲目分片 |

## 原理

Vela 的 `@system.*` 模块只在快应用运行时存在，Node 里没有。
`test/mock/node_modules/@sys/` 提供了内存版实现：

- `@sys/file` —— 用 `Map` 模拟 `internal://` 文件存储
- `@sys/interconnect` —— 用 `bus` 对象模拟双工消息通道
- `@sys/device` / `@sys/storage` / `@sys/audio` 等 —— 按手环 9 Pro 的规格返回数据

`run.mjs` 会把 `src/common/utils/*.js` 复制进来并把
`'@system.x'` 改写成 `'@sys/x'`，然后动态 import 测试主体。

## 局限

- **不验证真机行为**。`@system.audio` 的实际播放、`interconnect`
  的真实蓝牙握手、`file` 的真实落盘都不在覆盖范围内。
- 协议字段的一致性靠人工对照 [`docs/PROTOCOL.md`](../../docs/PROTOCOL.md)，
  本测试只验证手环端逻辑自洽。
