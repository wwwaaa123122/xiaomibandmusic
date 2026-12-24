# Vela Band 9 Pro Music

针对 **小米手环 9 Pro（n67，336×480）** 的蓝牙音乐播放器原型，以及一套对 AzkiDeck / Azki Music 的逆向分析工具。

> 仅用于互操作与安全研究。仓库不包含 Azki Music 的付费播放器/安装器表盘，也不提供绕过付费授权的方法。

## 目录

```text
docs/
  REVERSE_ENGINEERING_REPORT.md   AzkiDeck APK + n67 固件逆向总报告
  amz1-format.md                  逆向得到的 AMZ1 容器 / 封面歌词块规范
  DEVICE_TEST_PLAN.md             真机测试与后续挖掘步骤
tools/
  amz_tool.py                     AMZ1 编码 / 解析 / 解码（SBC + 封面歌词）
  pack_songs.py                   把本地歌曲打进 QuickApp RPK 并构建
band-player/                      Vela QuickApp 源码（公开 API 基线播放器）
testdata/                         生成的测试音频 / AMZ 样本
dist/                             构建好的 RPK 产物
```

## 快速使用

### 1. 直接安装已构建的 RPK

`dist/com.velamusic.band9pro.debug.1.0.0.rpk` 内置了一首 3 秒测试音（`Vela Demo`）。

1. 在安卓手机上用 **AstroBox**、**表盘自定义工具** 或 **小米运动健康 Debug 第三方应用**入口，把 RPK 安装到手环
   （任何能安装 Vela 快应用的工具均可；包名 `com.velamusic.band9pro`）。
2. 手环应用列表“更多”里打开 **Vela音乐**。
3. 先按 `docs/DEVICE_TEST_PLAN.md` 配对蓝牙耳机，然后点开歌曲/播放器页点“播放”。
4. 如果听不到声音，进入“蓝牙耳机”页点“播放测试音”，并按页面提示检查系统耳机设置。

### 2. 打包自己的歌曲

```bash
# 依赖：Node.js >= 14、ffmpeg、ffprobe、sbc-tools（仅 amz_tool 需要）
cd band-player && npm install && cd ..

python3 tools/pack_songs.py --keep-demo 周杰伦-晴天.mp3 其他歌曲.flac
# 产物：dist/com.velamusic.band9pro.debug.1.0.0.rpk
```

* 非 MP3 文件会用 ffmpeg 转成 160 kbps MP3 再打入 RPK（Band 9/9 Pro 不支持 `system.fetch`/`system.request`，把音频作为应用资源打包是最稳妥的导入方式）。
* 当前原型不解析 `internal://mass` 里的动态文件；每个歌单对应一次打包。
* 歌名/歌手优先取文件内嵌标签，取不到时用文件名。

### 3. 构建 QuickApp

```bash
cd band-player
npm install
npx aiot build
# 生成 band-player/dist/com.velamusic.band9pro.debug.1.0.0.rpk
```

构建基于官方 `aiot-toolkit@2.0.5`（AIoT-IDE 底层打包器），已在本环境验证通过。也可以直接用 AIoT-IDE 打开 `band-player/` 调试/打包。

### 4. AMZ1 工具

```bash
# MP3 → AMZ1（SBC bitpool 38，可附带 176×176 封面与歌词）
python3 tools/amz_tool.py encode testdata/demo.mp3 testdata/demo.amz \
  --bitpool 38 --title "Vela Demo" --artist "Prototype" \
  --cover testdata/cover.png --lyrics testdata/lyrics.txt

# 校验并查看头信息（SHA-256 / CRC-32 / 可选 AZS1 / AMF1）
python3 tools/amz_tool.py parse testdata/demo.amz

# AMZ1 的 SBC 载荷解码回 WAV
python3 tools/amz_tool.py decode testdata/demo.amz testdata/demo_decoded.wav
```

需要系统有 `ffmpeg` 与 `sbcenc`（Ubuntu: `apt install ffmpeg sbc-tools`）。

## 播放器实现说明

* **播放**：`@system.audio`，歌曲列表来自打包生成的 `src/common/library.js`；`src` 先后尝试 RPK 应用资源 `/common/music/*.mp3` 与 `internal://mass/music/*.mp3`。若固件拒绝资源路径触发 `onerror`，会用 `system.file.readArrayBuffer/writeArrayBuffer` 把资源复制到内部 `mass` 目录后重试一次。
* **后台播放**：`manifest.json` 的 `config.background.features = ["system.audio"]`；离开页面后由系统音频继续播放。
* **蓝牙耳机**：Band 9 Pro 的第三方快应用没有 BLE/网络能力，不能自己扫描或配对耳机。实际配对由固件原生耳机页面完成（n67 3.1.190 内部页面键为 `my_headphone.settings` / `nby_headphone.settings` / `bt.settings`）；`pages/bt` 提供引导，并尝试通过未公开的 `@jumpApp` 依次探测 `native://my_headphone.settings`、`native://nby_headphone.settings`、`native://bt.settings`（失败时请手动在系统设置中操作）。
* **耳机按键（AVRCP）**：`@system.audio` 会把已连接耳机的按键转发给 `onctrlplay/onctrlpause/onctrlstop/onctrlplaynext/onctrlplayprev/onctrlvolumeup/onctrlvolumedown` 回调，原型已接入这些回调，可直接用耳机控制播放。
* **已知限制**：
  * `system.audio` 在 9 Pro 上是否接受 `/common/...` 资源路径、是否能真正路由到蓝牙耳机，取决于固件 3.1.187/190，需真机验证（见测试计划）；
  * 没有实现 Azki 的 AMZ+SBC 直通 A2DP 原生路径（需要原生特权/固件内部接口，不是普通 RPK 可做的）；
  * 曲库为构建期打包，未实现手机端动态导入。

更完整的技术细节与逆向结论见 [docs/REVERSE_ENGINEERING_REPORT.md](docs/REVERSE_ENGINEERING_REPORT.md)。
