# xiaomibandmusic

小米手环 9 Pro（n67，336×480，固件 3.1.190）蓝牙音乐播放器：

- **手表快应用（Vela QuickApp）**：曲库/播放器/蓝牙引导页，`system.audio` 后台播放，支持蓝牙耳机 AVRCP 按键（播放/暂停/切歌/音量）。
- **Android 手机应用（Vela音乐打包）**：在手机上选择歌曲，重新打包手表 RPK（写入歌曲与歌单）并重新签名，生成可直接安装的手表安装包。

> 仅用于互操作与安全研究，不包含 Azki 付费资源，也不提供绕过付费授权的方法。

## 目录

```text
watch/
  band-player/            Vela 快应用源码（aiot-toolkit 2.0.5）
  dist/                   已构建的手表安装包（内置测试音）
phone/
  app/                    Android 应用源码（纯 Java，无第三方依赖）
    assets/template.rpk   打包用的手表 RPK 模板
  devtools/               JVM 测试用 CLI（PackCli / SignCli）
  build.sh                无需 Gradle 的 APK 构建脚本（aapt2 + d8 + apksigner）
  dist/VelaMusicPacker.apk 已构建的手机应用
tools/
  sign_rpk.js             aiot-toolkit SignUtil 的参考签名器（Node）
  verify_rpk.js           独立校验 RPK 签名/hash.json 的脚本
  amz_tool.py / pack_songs.py  AMZ1 研究工具 / 电脑端打包脚本
docs/                     逆向分析报告、AMZ1 格式、真机测试计划
testdata/                 测试音频
```

## 快速使用

1. 把 `phone/dist/VelaMusicPacker.apk` 安装到 Android 手机（Android 7.0+）。
2. 打开 **Vela音乐打包** → **选择歌曲**（可多选 MP3/WAV/OGG，推荐 MP3）→ **生成手表安装包**。
3. 生成的文件保存在手机 `Download/VelaMusic_*.rpk`。
4. 用 **AstroBox / 表盘自定义工具（带 Debug 入口）** 把该 RPK 安装到手环（包名 `com.velamusic.band9pro`）。
5. 在手环系统设置里配对蓝牙耳机（原生“耳机”页），然后打开手环上的 **Vela音乐** 播放。
   - 也可以用 `watch/dist/com.velamusic.band9pro.debug.1.0.0.rpk`（内置 3 秒测试音）先验证通路。

> 第三方快应用没有经典蓝牙扫描/配对 API，配对必须由手环系统原生耳机页完成；音频通过 `system.audio` 输出到已连接耳机，耳机按键会通过 AVRCP 转发给快应用。

## 工作原理

### 手表端

- `band-player/src/common/player.js`
  - 启动时用 `system.file.readText({uri: "/common/playlist.json"})` 读取歌单（来自 RPK 资源），失败则使用 `library.js` 内置列表。
  - `@system.audio` 播放；`config.background.features` 保持后台播放。
  - 接入 `onctrlplay/onctrlpause/onctrlstop/onctrlplaynext/onctrlplayprev/onctrlvolumeup/onctrlvolumedown` 等 AVRCP 回调，`streamType = "music"`。
- 歌曲 URL 形如 `/common/music/track_001.mp3`。

### 手机端

`RpkPacker` 复刻 aiot-toolkit 的打包/签名格式：

1. 从 `template.rpk` 解出除 `META-INF/CERT` 与 `common/music/*` 外的所有文件；
2. 写入 `common/music/track_NNN.<ext>` 和 `common/playlist.json`，并更新两个 manifest 的 `versionCode/versionName`；
3. 计算所有文件（不含 CERT）的 SHA-256 生成 `hash.json`，打成 `META-INF/CERT` zip，签名（RPK Sig Block 42）；
4. 重新打包主 zip 并签名（文件哈希列表 + 证书 + RSA-SHA256）；
5. 保存到 `Download/`。

- 签名使用 aiot-toolkit 自带调试证书（与 `npx aiot build` 相同）。
- `RpkSigner` 与 aiot-toolkit `SignUtil.js` 的输出**逐字节一致**（已用测试向量验证）；`tools/verify_rpk.js` 可独立校验生成包。

## 从源码构建

### 手表 RPK

```bash
cd watch/band-player
npm install
npx aiot build
# 产物：dist/com.velamusic.band9pro.debug.1.0.0.rpk
cp dist/*.rpk ../dist/
```

### 手机 APK（无需 Gradle）

需要 Android SDK（`platforms/android-34` 与 `build-tools/34.0.0`）：

```bash
cd phone
ANDROID_HOME=/opt/android-sdk ./build.sh
# 产物：dist/VelaMusicPacker.apk
```

### 校验 RPK / 重新打包（电脑端）

```bash
cd watch/band-player && npm install && cd ../..
node tools/verify_rpk.js watch/dist/com.velamusic.band9pro.debug.1.0.0.rpk

# 用 JVM CLI 测试同样流程（需要 JDK 17）
javac -d /tmp/classes \
  phone/app/src/com/velamusic/packer/{RpkSigner,RpkPacker,Song,ZipBuilder}.java \
  phone/devtools/com/velamusic/packer/*.java
java -cp /tmp/classes com.velamusic.packer.PackCli \
  phone/app/assets/template.rpk \
  phone/app/assets/debug_pkcs8.der \
  phone/app/assets/debug_cert.der \
  /tmp/custom.rpk testdata/demo.mp3 testdata/test_tone.mp3
node tools/verify_rpk.js /tmp/custom.rpk
```

## 已知限制

- 不能从快应用扫描/配对蓝牙耳机；需要手环系统原生耳机页配对，或在有权限的原生/特权环境下复用固件蓝牙栈。
- 手机应用只负责打包，不直接通过 MiWear 安装 RPK；安装仍需 AstroBox / 表盘自定义工具等。
- 重新打包使用的仍是 aiot 调试证书；若手环/安装工具校验签名，请保持使用该证书（或自行替换 `phone/app/assets/debug_pkcs8.der`、`debug_cert.der` 并同步更新模板与签名逻辑）。
- 详细逆向结论见 `docs/REVERSE_ENGINEERING_REPORT.md`（尤其 4.3 节固件蓝牙连接实现）。
