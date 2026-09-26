# VelaMusic 手机端

小米手环 9 Pro 离线音乐播放器的**配套 Android 应用**。

负责三件手环自己做不了的事：

1. **蓝牙互联通道** —— 通过 `xms-wearable-lib` 与手环端快应用通信；
2. **音乐导入** —— 选歌 → 转码 → 分片推送到手环；
3. **格式转换** —— 把非 MP3 音频转成手环可播放的 MP3。

## 工程结构

```
phone/
├── build.gradle.kts            # 插件版本
├── settings.gradle.kts
├── gradle.properties
├── gradle/wrapper/             # 见下方「首次构建」
├── app/
│   ├── build.gradle.kts
│   ├── libs/                   # 放 xms-wearable-lib.aar
│   ├── jni/                    # MP3 编码器说明
│   └── src/main/
│       ├── AndroidManifest.xml
│       ├── res/                # 布局 / 颜色 / 图标
│       └── java/com/velamusic/band/
│           ├── MainActivity.kt          # UI + 导入调度
│           ├── VelaMusicApp.kt          # 临时目录
│           ├── BandRepository.kt        # 穿戴 SDK 封装 + 请求/响应
│           ├── TrackAdapter.kt          # 列表
│           ├── data/
│           │   ├── Protocol.kt          # 协议帧定义（与手环端一一对应）
│           │   └── Track.kt
│           ├── media/
│           │   ├── AudioEncoder.kt      # 编码器 SPI
│           │   ├── LameJniEncoder.kt    # 内置 LAME（需 .so）
│           │   ├── ShellEncoder.kt      # 调 ffmpeg/lame 可执行文件
│           │   ├── MediaCodecDecoder.kt # 任意格式 → PCM
│           │   ├── MusicConverter.kt    # MP3 直通 / 转码编排
│           │   ├── LrcExtractor.kt      # 同名 .lrc / 内嵌歌词
│           │   └── PcmSource.kt
│           └── transfer/
│               ├── BandPusher.kt        # 分片推送状态机
│               └── Chunker.kt
```

## 首次构建

### 1. 放置互联 SDK

`xms-wearable-lib.aar` 不在 Maven 上，只能从官方 demo 里取：

```sh
cd phone/app/libs
wget 'https://iot.mi.com/vela/appcenter/zh/integration/handset-app.html' \
     -O /dev/null   # 页面入口，实际下载见下方说明
```

官方入口页：<https://iot.mi.com/vela/appcenter/zh/integration/handset-app.html>
下载「三方 App 互联开发 demo」压缩包，解压后：

```sh
cp 'interconnect_dev_test_demo/libs/xms-wearable-lib.aar' \
   phone/app/libs/xms-wearable-lib.aar
```

见 [`app/libs/README.md`](app/libs/README.md)。

### 2. 生成 Gradle Wrapper

仓库里没有 `gradlew`（jar 是二进制，本环境无法生成）。在有 Gradle 的机器上跑一次：

```sh
cd phone
gradle wrapper --gradle-version 8.5
```

之后就能 `./gradlew :app:assembleDebug` 了。

### 3. 签名

**必须与手环端共用同一个签名文件**，否则 interconnect 握手失败。
见 [`../band/sign/README.md`](../band/sign/README.md)。

## MP3 编码器

Android 没有内置 MP3 编码器（MediaMuxer 只编码 AAC），所以非 MP3 文件需要外接编码器。
见 [`app/jni/README.md`](app/jni/README.md)。

> **如果你的手机音乐本来就是 MP3**（国内绝大多数情况），
> 走的是直通路径，**完全不需要编码器**，零额外依赖。

## 权限

App 声明 **0 个运行时权限**：

| 需求 | 方案 |
|---|---|
| 读音乐文件 | SAF `ACTION_OPEN_DOCUMENT`，用户逐个文件显式授权 |
| 读同目录 .lrc | SAF `ACTION_OPEN_DOCUMENT_TREE`，用户授权目录 |
| 蓝牙 | 不做 BLE 扫描/配对；复用小米穿戴 SDK 已有的系统配对关系 |
| 写曲库 | 通过 interconnect 消息通道，不走共享存储 |

## 已知限制

详见 [`../docs/HARDWARE-LIMITATIONS.md`](../docs/HARDWARE-LIMITATIONS.md)。
最影响体验的两条：

- 手环端**不支持 BLE 外设**，耳机配对必须在手环系统蓝牙设置里手动做（一次性）；
- 传输走蓝牙消息通道，约 30–80 KB/s，**一首 4MB 的歌大约需要 1–2 分钟**。
