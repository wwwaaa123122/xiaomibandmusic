# VelaMusic — 小米手环 9 Pro 离线音乐播放器

一个**手环端 + 手机端**的离线音乐播放方案。

手环端 Vela 快应用负责播放与滚动歌词；
手机端 Android App 负责蓝牙互联、音乐导入与格式转换。
音乐文件存进手环 flash，**脱离手机也能听**。

```
┌──────────────┐     ┌──────────────┐     ┌──────────┐
│  手机端 App   │────►│  小米手环 9P  │────►│ 蓝牙耳机  │
│  Kotlin       │ BT  │  Vela 快应用  │ A2DP│          │
│  选歌/转码/导入│◄───►│  播放/歌词    │◄───►│          │
└──────────────┘     └──────────────┘     └──────────┘
```

## 目录

```
├── band/              手环端 Vela 快应用
│   ├── src/           .ux 页面 + utils + 图标 + 自检音
│   ├── test/          E2E 协议测试（npm test）
│   ├── scripts/       协议一致性检查（npm run check）
│   ├── sign/          签名文件说明
│   └── package.json
├── phone/             手机端 Android App
│   └── app/src/main/java/com/velamusic/band/
├── docs/
│   ├── ARCHITECTURE.md           架构与关键设计决定
│   ├── PROTOCOL.md               传输协议 v1 完整帧表
│   ├── HARDWARE-LIMITATIONS.md   硬件限制与诚实声明
│   └── BUILD.md                  构建、CI 与真机联调步骤
└── .github/workflows/ci.yml      GitHub Actions：静态校验 + 双端构建
```

## 硬约束（先读这个）

三个约束决定了整个方案，也决定了做不到什么：

### 1. 耳机配对不能自动化

手环 9 Pro **不支持 BLE 外设**（`@system.bluetooth.ble` 不可用）。
耳机必须在**手环系统蓝牙设置里手动配对一次**，之后自动复用。
两个 App 都无法代替这一步 —— 没有对应 API。

### 2. 本地播放受固件限制

小米官方 FAQ 说手环 9 Pro **不能本地播放音乐**，
但 `@system.audio` API 在框架里存在、openvela 音频引擎也有能力。
本项目严格按官方 API 实现，并在手环端提供 `demo.wav` 自检音，
装完就能确认固件是否开放了本地播放。

> **本项目不保证在实际固件上能播放本地音乐。**
> 如果固件禁用了，本项目退化为"音乐导入工具"，
> 播放需要固件开放后才能用。详见
> [`docs/HARDWARE-LIMITATIONS.md`](docs/HARDWARE-LIMITATIONS.md)。

### 3. 传输慢（物理限制）

`xms-wearable-lib` 只有一条字节消息通道，没有文件传输 API。
音乐被切成 8192 字节 base64 分片逐帧推送。

| 单曲 | 体积 | 耗时 |
|---|---|---|
| MP3 128k / 4分钟 | ~3MB | 约 1–2 分钟 |
| MP3 128k / 5分钟 | ~4MB | 约 1–2 分钟 |
| 10 首 | ~35MB | 约 10–20 分钟 |

MP3 是 MP3 的最优形态，这条通道的极限就在这里。

## 功能

### 手环端

- 本地 MP3 播放（`@system.audio`）
- 上一首 / 播放暂停 / 下一首
- **滚动歌词**（LRC 解析 + `<scroll>` 平滑滚动 + 行高亮）
- 播放列表（增删、增量 upsert，导入中断也能保留已完成的曲目）
- 循环模式、音量调节
- 存储信息展示（含系统保留量扣减）
- 自检音，装完即可验证播放能力

### 手机端

- 蓝牙互联通道建立（`xms-wearable-lib`）
- SAF 选歌（无需任何运行时权限）
- **格式转换**：MP3 直通，其它格式 MediaCodec 解码 + LAME 编码
- 歌词提取：同目录 `.lrc` / 内嵌标签 / 不带
- 分片推送（stop-and-wait + 超时重试 + 逐曲校验）
- 导入进度与逐首状态
- 清空手环曲库

## 快速开始

```sh
# 手环端
cd band && npm install && npm run start

# 手机端
cd phone
cp 'interconnect_dev_test_demo/libs/xms-wearable-lib.aar' app/libs/
gradle wrapper --gradle-version 8.5
./gradlew :app:assembleDebug
```

### CI

推到 GitHub 后 `.github/workflows/ci.yml` 会自动跑 4 个 job：

- **静态校验** — JSON/JS 语法、`.ux` 结构、**协议双侧一致性**、文档链接
- **手环端** — lint → E2E 测试 → `aiot build` → 产物 `band/dist/`
- **手机端** — 装 JDK/Gradle → 取互联 SDK → `assembleDebug` → 产物 APK
- **签名发布** — 需先配 `BAND_RELEASE_*` secrets，`release` 事件或手动触发

CI 里跑的手环端检查脚本也能本地用：

```sh
cd band && npm run check   # 协议一致性
cd band && npm test        # E2E（37 项）
```

详细配置见 [`docs/BUILD.md`](docs/BUILD.md) 的「CI」一节。

## 签名要求（关键，最容易踩的坑）

两端**必须共用同一签名**，且：

```
手机端 applicationId = 手环端 manifest.package = com.velamusic.band
```

**为什么是硬要求：** 小米运动健康在互联服务的每一个调用前做指纹校验 ——
取调用方 APK 签名证书算 `SHA-1(cert DER)`，跟手环端已安装应用的证书指纹比对。
不一致直接返回 `RESULT_SIGNATURE_VERIFY_FAILED`，
应用**根本不会出现在「设备 → 授权管理」列表里**，而且没有明确报错。

Android 默认的 `androiddebugkey` 跟手环端证书对不上，所以手机端必须显式
指定 keystore（`phone/app/build.gradle.kts` 里 debug/release 都绑定了 `velamusic`）。

**签名材料已随仓库提交，开箱即用：**

| 文件 | 用途 |
|---|---|
| `band/sign/{private,certificate}.pem` | aiot-toolkit 打包手环端 |
| `phone/keystore/velamusic.jks` | CI 打包手机端 APK |

两端指纹一致：`SHA1=7e1cf44e99e7ca52223a81eba07a6c97d721bde6`。

⚠️ 换钥匙后必须**把手环端应用重新安装到手环**（指纹是随安装写入小米
运动健康的 `watch_app_item` 表的，旧指纹不会自动失效）。
重新生成用 `./tools/gen-signing-keys.sh`，详见
[`band/sign/README.md`](band/sign/README.md) 和
[`phone/keystore/README.md`](phone/keystore/README.md)。

## 验证状态

| 项 | 状态 |
|---|---|
| 手环端导入协议 | ✅ 37 项 E2E 模拟测试全部通过（mock 环境） |
| LRC 解析器 | ✅ 独立测试通过（offset / 多时间戳 / 边界） |
| 协议双侧一致性 | ✅ 帧表逐字段对照 [`docs/PROTOCOL.md`](docs/PROTOCOL.md) |
| 手机端 Kotlin 代码 | ✅ 编译通过（kotlinc 对 android-35 + 官方 AAR，0 error / 0 warning） |
| 手机端 APK 打包 | ✅ CI 构建通过，签名指纹与手环端一致 |
| 小米运动健康授权列表 | ✅ 已满足指纹校验前提（见上一节） |
| 真机双向联调 | ⚠️ 未执行（无手环硬件） |
| MP3 编码器 native 库 | ⚠️ 未编译（无 Android NDK） |

## 技术栈

| 端 | 技术 |
|---|---|
| 手环 | Vela JS 快应用 · `designWidth: 336` · `minPlatformVersion: 1200` |
| 手机 | Kotlin · AppCompat · RecyclerView · Gson · SAF · MediaCodec |
| 传输 | `xms-wearable-lib` 1.4 · JSON over BLE · 8KB base64 分片 |
| 转码 | MediaCodec 解码 → LAME 编码 MP3 128kbps |
| 构建 | aiot-toolkit ^2.0.5 · Gradle 8.5 · AGP 8.2.2 |

## 许可

内部项目，未声明开源许可。
引用的第三方组件（xms-wearable-lib、LAME、aiot-toolkit）按其原始许可使用。
