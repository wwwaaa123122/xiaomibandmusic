# Vela 固件刷写（Android App）

独立 Android 应用：把 `firmware/vela_ap_3.1.190_btfix_flash.bin`（以及恢复用的
`vela_ap_3.1.190_stock_flash.bin`）通过 BLE lcproto 写入手环 `/dev/flash_ap`。

- 包名：`com.velamusic.flasher`
- 应用名：`Vela 固件刷写`
- minSdk 24 / targetSdk 34 / compileSdk 35
- 预构建 APK：`../dist/VelaFirmwareFlasher.apk`
- 风险说明与协议细节：`../docs/NATIVE_FIRMWARE_PATCH.md`

> ⚠️ **重要更新（2026-12-26）**：真机反馈 `btfix_flash` 刷入后黑屏无反应。
> 当前 App 默认加载**原厂急救镜像 `stock.bin`**，并新增 **FAC 急救模式**：
> 自动识别名称含 `FAC` 的设备（如 `N67-FAC-BT`），跳过 AT 握手，依次探测
> `/dev/flash_ap`、`/dev/flashap`、`/dev/ap`，写入与 AzkiDeck 急救相同的原厂镜像。
> `btfix_flash` 已标记为实验性（勿用）。

> 高风险操作，仅适用于小米手环 9 Pro（n67）固件 3.1.190。
> 刷错固件/刷写中断可能导致设备无法启动；请先阅读 `docs/NATIVE_FIRMWARE_PATCH.md`。

## 功能

1. **内置镜像**：构建时从 `../firmware/` 同步两个镜像到 APK assets，运行时校验自检头
   （0x800 magic / CRC / size）与 SHA-256；校验失败禁止刷写。
   - `vela_ap_3.1.190_stock.bin`：原厂急救镜像（默认，magic0 `ffffffff`，与 AzkiDeck
     `assets/rescue/n67_vela_ap_3.1.190.bin` 相同，用于 FAC 急救/恢复）
   - `vela_ap_3.1.190_btfix_flash.bin`：实验性修补镜像（真机已报告黑屏，勿用）
2. **FAC 急救模式**：
   - 设备名含 `FAC`（不区分大小写）时自动勾选「急救模式」并切换原厂镜像；
   - 跳过 `00AT^START` 握手，依次探测 `/dev/flash_ap`、`/dev/flashap`、`/dev/ap`；
   - 使用 4480+4 CRC 分块写入原厂镜像并重启，流程与 AzkiDeck 急救一致。
3. **BLE 扫描/连接**：
   - 默认扫描全部 BLE 设备（避免手环正常模式不广播服务 UUID 时扫不到）；
   - 列表按 `[lcproto]` 标记、RSSI 排序；
   - 连接后 `requestMtu(517)`（失败或 1.5s 无回调自动回退）→ `discoverServices` →
     找 `8ac32d3f-5cb9-4d44-bec2-ee689169f626` 特征 → 写 CCCD 开启通知；
   - 写分片自动取 `clamp(mtu - 3, 20, 490)`，若 GATT 拒绝则自动降到 20 字节。
4. **lcproto 刷写流程**（与 `tools/flasher.js`、`tools/flash_ap.py` 一致）：
   - 正常模式：`00AT^START` 握手 → `061/dev/flash_ap` 探测 → 写入 → 重启
   - 急救模式：跳过握手 → 依次探测三个候选路径 → 写入 → 重启
   - `334484,<path>,<size>` 打开文件；`311` CRC 错自动重发（最多 3 次）；
     等待 `320` 完成 → `00AT^REBOOT` 重启
5. **协议自测（mock 设备）**：
   - 不连手环、不需要蓝牙权限，用内置 mock 设备完整跑一遍 7,775,288 字节（1736 块）
     的刷写流程，注入一次 `311` 验证重发，并逐字节比对接收结果；
   - 自测通过会在状态栏与日志显示“自测通过”。
6. **日志与进度**：显示进度条、当前发送字节数、每步协议日志；刷写期间保持亮屏。

## 黑屏变砖恢复步骤（真机反馈后新增）

1. 手环接原装充电线充电至少 30–60 分钟；黑屏时充电图标可能不显示，但仍在充电。
2. 如果手环侧面有实体按键，长按 15–30 秒尝试强制重启；没有实体键可长按屏幕并反复
   插拔充电线尝试重启。
3. 手机蓝牙保持开启，安装新版 `dist/VelaFirmwareFlasher.apk`（v1.1.0+），打开 App
   点「扫描手环」，重点找名称含 `FAC` 的设备（常见为 `N67-FAC-BT`）。
   - 手环连续异常重启几次后，bootloader 会自动切到工厂/急救模式并广播该名称。
   - 也可以同时用 nRF Connect / 系统蓝牙扫描确认。
4. 看到 `N67-FAC-BT` 后点击连接；App 会自动勾选「急救模式」并加载原厂镜像。
   等待 `lcproto 服务就绪`，勾选风险确认，点「开始刷入」。
5. 日志应出现：
   `急救模式：跳过 00AT^START 握手` → `探测 /dev/flash_ap ...` → `路径可用` →
   `状态 330` → `发送结束 ... completed=true`，随后手环自动重启。
6. 若扫描不到 `FAC` 设备，保持充电并隔几分钟重复扫描；仍无反应则可能已硬件级变砖，
   需要售后/工厂工具恢复。
7. **若连接后提示 `启用 lcproto 通知失败（status=1）`**：
   - 常见原因是 Android 缓存了正常模式下的 GATT 服务/句柄，切到 FAC 模式后 CCCD 句柄变化，
     写 CCCD 被设备拒绝（Invalid Handle）。
   - v1.2.0 会自动尝试 `BluetoothGatt.refresh()` 清缓存并重试 notification/indication。
   - 如果仍失败：关闭再打开手机蓝牙，或重启手机（必要时在系统蓝牙里“忘记”手环）；
     最稳妥的是换一台**没连过该手环**的 Android 手机安装 APK 重试。
   - 日志里会打印 service UUID、characteristic properties、CCCD permissions/尝试次数，便于排查。

## 使用步骤（正常可开机设备）

1. 安装 `dist/VelaFirmwareFlasher.apk`（v1.1.0+）到 Android 手机（Android 7.0+，支持 BLE）。
2. 打开应用，等待原厂急救镜像“镜像自检通过”（默认已选中；修补镜像已标记为实验性，勿用）。
3. 可先点“协议自测（mock 设备，不连手环）”确认 App 逻辑正常（约 3 秒）。
4. 点“扫描手环”，授予蓝牙/附近设备权限（Android 11 及以下为定位权限），
   在列表中选择手环（设备名含 `FAC` 或 `Band`/`Xiaomi` 等）。
5. 连接成功后确认“lcproto 服务就绪”，勾选风险确认，点“开始刷入 /dev/flash_ap”。
6. 观察日志出现 `探测 /dev/flash_ap ...`、`路径可用`、`状态 330`、最终 `发送结束 ... completed=true`；
   手环自动重启。

## 构建

需要 JDK 17、Android SDK 35、Gradle 8.5（或使用已有 wrapper 配置）：

```bash
cd firmware-flasher
ANDROID_HOME=/opt/android-sdk gradle :app:assembleDebug
# 产物：app/build/outputs/apk/debug/app-debug.apk
cp app/build/outputs/apk/debug/app-debug.apk ../dist/VelaFirmwareFlasher.apk
```

Gradle 的 `syncFirmwareAssets` 任务会把 `../firmware/` 下的 `vela_ap_3.1.190_stock.bin`
与 `vela_ap_3.1.190_btfix_flash.bin` 同步到 `app/build/generated/firmwareAssets/` 并打入 APK
（使用 `Sync` 会自动清除旧构建残留的镜像）；仓库中不重复存放第二份 7.5MB 镜像。

## 代码结构

| 文件 | 说明 |
|---|---|
| `app/src/main/java/com/velamusic/flasher/LcProto.kt` | 协议常量、CRC32、镜像校验、通知解析 |
| `app/src/main/java/com/velamusic/flasher/Flasher.kt` | 刷写状态机（探测/打开/分块/重发/重启） |
| `app/src/main/java/com/velamusic/flasher/BleManager.kt` | Android BLE 扫描/GATT/通知/写队列 |
| `app/src/main/java/com/velamusic/flasher/MockTransport.kt` | 无蓝牙 mock 设备（用于自测） |
| `app/src/main/java/com/velamusic/flasher/MainActivity.kt` | 原生 Android UI（无 AndroidX 依赖） |

## 无蓝牙 JVM 自测

`LcProto`、`Flasher`、`MockTransport` 不依赖 Android API，可在 JVM 上直接验证：
构建后把 `app/build/tmp/kotlin-classes/debug` + Kotlin stdlib 加入 classpath，
调用 `Flasher.flash(MockTransport(7), image, ...)` 并比对 `mock.received` 即可。
CI 的 Android 模拟器 job 还会用 `am start --ez self_test true` 启动 App 并检查
UI 中出现“自测通过”。
