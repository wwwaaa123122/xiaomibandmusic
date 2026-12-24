# 构建与联调

## 环境要求

| 组件 | 版本 | 用途 |
|---|---|---|
| Node.js | ≥ 8.10（推荐 ≥ 18） | Vela 快应用构建 |
| aiot-toolkit | ^2.0.5 | `aiot build` / `aiot server` |
| JDK | 17 | Android 构建 |
| Android SDK | compileSdk 34 | Android 构建 |
| Android NDK | 26+（可选） | 编译 MP3 编码器 |
| Gradle | 8.5 | Android 构建 |

## CI（GitHub Actions）

`.github/workflows/ci.yml` 定义了 4 个 job：

| job | 触发 | 做什么 |
|---|---|---|
| `check` | 每次 push / PR | JSON、JS 语法、`.ux` 结构、**协议双侧一致性**、文档链接 |
| `band` | `check` 通过后 | `npm ci` → lint → E2E 测试 → `aiot build` → 上传 `dist/` |
| `band-release` | `release` 发布 或 手动勾选 | 用 secrets 写签名文件 → `aiot release` → 上传 `.rpk` |
| `phone` | 每次 push / PR | 装 JDK 17 → 取 AAR → 装 Gradle 8.5 → `assembleDebug` → 上传 APK |

`check` job 跑的是 `band/scripts/check.mjs`，本地也可以用：

```sh
cd band && npm run check
```

它会检查两端的关键常量是否对齐（`CHUNK_BYTES`、`PROTOCOL_VERSION`、
`APP_VERSION`、`package`/`applicationId`）以及帧类型是否一一对应。
**改协议时必须让它先绿**。

### 配置签名 secrets

`band-release` job 需要两个仓库 secrets：

| Secret | 内容 |
|---|---|
| `BAND_RELEASE_CERTIFICATE` | `certificate.pem` 的全文 |
| `BAND_RELEASE_PRIVATE_KEY` | `private.pem` 的全文 |

配置方式：Settings → Secrets and variables → Actions → New repository secret。
把文件**内容**粘贴进去（不是文件名）。

> ⚠️ 这两个签名必须与手机端 App 使用**同一证书**，
> 否则 `@system.interconnect` 无法握手。见 [`../band/sign/README.md`](../band/sign/README.md)。

### 互联 SDK 的四种来源

`xms-wearable-lib.aar` 不在 Maven 上，本仓库也未提交（在 `.gitignore` 里）。
`phone` job 按优先级尝试：

1. `phone/app/libs/xms-wearable-lib.aar` 已在仓库中（**私有仓库推荐**）
2. 本仓库最新 GitHub Release 中的同名资源（**公开仓库推荐**）
3. 从 [A5245/WatchSDK](https://github.com/A5245/WatchSDK) 源码构建
   （该仓库开源了 `com.xiaomi.xms.wearable` 的完整实现）
4. 仓库变量 `DEMO_ZIP_URL` 指向的官方 demo 压缩包

四者都没有时 job 会失败，并在 **Summary** 里给出具体操作指引。

### Gradle wrapper

仓库只提交了 `gradle/wrapper/gradle-wrapper.properties`，
没有 `gradle-wrapper.jar`（二进制，未纳入版本控制）。
CI 会自动下载 Gradle 8.5 并使用；本地首次构建请执行一次：

```sh
cd phone && gradle wrapper --gradle-version 8.5
```

## 手环端

```sh
cd band
npm install
npm run build          # 产物在 dist/
npm run start          # 模拟器 + 热重载
```

### 打包发布

```sh
npm run release
```

会读取 `sign/release/certificate.pem` 和 `sign/release/private.pem`。
签名文件生成见 [`../band/sign/README.md`](../band/sign/README.md)。

### 模拟器

`aiot-toolkit` 自带的 `velasim` 是功能子集模拟器，
**不模拟 interconnect 通道，也不保证 `@system.audio` 的行为与真机一致**。
本地播放和导入功能必须在真机上验证。

## 手机端

```sh
cd phone

# 1. 放入互联 SDK（必需）
cp 'interconnect_dev_test_demo/libs/xms-wearable-lib.aar' \
   app/libs/xms-wearable-lib.aar

# 2. 生成 wrapper（首次）
gradle wrapper --gradle-version 8.5

# 3. 构建
./gradlew :app:assembleDebug

# 4. 安装
adb install app/build/outputs/apk/debug/app-debug.apk
```

### MP3 编码器（可选）

非 MP3 文件需要 MP3 编码器。见 [`../phone/app/jni/README.md`](../phone/app/jni/README.md)。

## 签名（关键）

两端必须满足：

```
手机端 applicationId = 手环端 manifest.package = com.velamusic.band
两端使用同一证书
```

否则 `@system.interconnect` 永远握不上手，且**不会给出明确错误**。

```sh
# 从 JKS 生成 pem（示例）
keytool -importkeystore \
  -srckeystore keystore.jks -srcstoretype JKS \
  -destkeystore keystore.p12 -deststoretype PKCS12

openssl pkcs12 -info -in keystore.p12 -nocerts -nodes -out private.pem
openssl pkcs12 -info -in keystore.p12 -clcerts -nokeys -out certificate.pem
```

或者用小米官方在线工具：
<https://cdn.hybrid.xiaomi.com/aiot-ide/signature-generate-tool/v2/index.html>

## 联调步骤（真机）

前置：手环已通过「小米运动健康」配对成功。

### 1. 装 App

```sh
# 手机端
adb install app/build/outputs/apk/debug/app-debug.apk

# 手环端：用小米运动健康 / 应用商店安装 dist/ 里的 .rpk
```

### 2. 手环端自检

打开手环端 App，应该看到自检音（`demo.wav`）。

- **能播放** → 固件开放了本地播放，继续下一步；
- **不能播放** → 固件禁用了本地播放，见
  [`HARDWARE-LIMITATIONS.md`](HARDWARE-LIMITATIONS.md) 第 2 节。
  导入功能仍可用，但播放需要在固件开放后才能使用。

### 3. 手机端握手

打开手机端 App，界面应显示：

```
手环连接：Xiaomi Smart Band 9 Pro（已连接）
可用空间：xxMB / 总 256MB
```

如果显示"未检测到小米手环"，说明手环未配对或 SDK 未初始化。
如果显示"未装手环端"，说明手环端快应用没装。

### 4. 导入单曲

1. 点「选择音乐」，选一首 MP3；
2. 选歌词模式（推荐先用"不带歌词"排除变量）；
3. 点「开始导入」；
4. 观察日志区：
   - `握手成功 · Xiaomi Smart Band 9 Pro` 
   - `001.mp3: 3.4MB`
   - `开始导入 1 首…`
   - `完成：成功 1 / 1`
5. 回手环端刷新播放列表，应该能看到这首歌。

### 5. 验证播放

在手环端点播放。如果 `onerror` 上报错误码，
把错误码记录下来反馈 —— 这是定位固件兼容性问题的关键信息。

### 6. 验证歌词

带 `.lrc` 文件的歌导入后，播放时歌词应该随进度滚动。

### 7. 清空

手机端点「清空手环曲库」，确认手环端播放列表变空。

## 常见问题

### Q: 手机端显示"未检测到小米手环"

A: 确认手环已通过小米运动健康配对。`connectedNodes` 只返回
系统级已配对的设备，不返回未配对的。

### Q: 手机端显示"未装手环端"

A: `isWearAppInstalled` 检查手环端快应用。确认已安装
`com.velamusic.band` 的 .rpk。

### Q: 握手超时

A: 检查两端签名是否一致、包名是否一致。这是最常见的原因。

### Q: 分片一直失败

A: 距离太远或有干扰。靠近手机重试。蓝牙消息通道对距离敏感。

### Q: 空间显示为负数

A: 设备表里的保留量对该型号过大。在 `band/src/common/utils/storageInfo.js`
的 `getReservedStorage()` 里调整。

## 协议一致性检查

两端协议定义在：

- 手机端：`phone/app/src/main/java/com/velamusic/band/data/Protocol.kt`
- 手环端：`band/src/common/utils/importer.js` + `transport.js`

修改任一侧的字段名、类型或语义，**必须同步另一侧**。
完整对照表见 [`PROTOCOL.md`](PROTOCOL.md)。
