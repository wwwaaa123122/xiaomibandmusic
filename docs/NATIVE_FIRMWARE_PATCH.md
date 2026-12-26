# 原生固件载荷修补：让 n67 3.1.190 的隐藏蓝牙页可达

本文记录对小米手环 9 Pro（n67，固件 3.1.190）AP 镜像 `vela_ap.bin` 的最小修补：
修复 `navigate_app` 只取高 16 位 app id 的缺陷，使
`native://com.xiaomi.miwear.settings/bluetooth` 能真正打开隐藏页
`0x00160002`（settings app 的 `bluetooth` 页）。

> ⚠️ **高风险**：这是修改后的未签名固件镜像，仅适用于 n67 3.1.190。
> 刷写前请备份数据、确认电量充足，并接受变砖风险。详见文末「风险与恢复」。
>
> **2026-12-26 真机反馈：`vela_ap_3.1.190_btfix_flash.bin` 刷入后手环黑屏、触摸/充电无反应。请勿再刷该修补镜像！**
> 请使用 Android App 的 **FAC 急救模式 + 原厂 `vela_ap_3.1.190_stock.bin`** 尝试恢复（见 6.2 节）。
> 事故原因仍在排查：可能是修补镜像本身在启动早期崩溃，或正常模式下 lcproto 直接写
> `/dev/flash_ap` 与官方 `update_app` 写入语义不同；在真机验证前修补镜像仅作研究用途。

---

## 1. 目标与原理

逆向结论（详见 `docs/INTERCONNECT_AND_DIAG.md` 第 5 节）：

- 设置 app `com.xiaomi.miwear.settings`（app id `0x0016`）内存在完整蓝牙页：
  - 页面名 `bluetooth`，page id `0x00160002`
  - 页面 descriptor 文件偏移 `0x75F610`
  - on_create `0x0C2C6848`，UI builder `0x0C4B95DC`
- 但设置主菜单 14 项里没有蓝牙入口，固件也没有其他 `goto_page(0x00160002)` 调用。
- `native://com.xiaomi.miwear.settings/bluetooth` 经 `navigate_app`（`0x0C44A850`）
  解析后得到完整 32 位 page id 并存入 `[r7+8]`，但 `0x0C44A896` 处只执行：

  ```asm
  ldrh r0, [r7, #0xa]   ; 只取高 16 位 = app id 0x0016
  ```

  随后 `0x0C44A8B4` 调用 navigator（`0x0C449BC4`），按 app id 只能打开 app 默认页
  `main`，低 16 位 page 序号被丢弃。

修补后：`navigate_app` 读取完整 page id；如果高 16 位非 0，则直接调用
`goto_page_no_check_stacktop`（`0x0C49E274`）打开指定 page；否则回退到原 app-id
navigator。

---

## 2. 镜像文件

所有镜像均基于官方 n67 3.1.190 OTA 包中提取的 `vela_ap.bin`：

| 文件 | 大小 | SHA-256 | 0x800 magic | 0x804 CRC32 | 0x000 magic | 用途 |
|---|---:|---|---|---|---|---|
| `firmware/vela_ap_3.1.190_stock.bin` | 7775288 (`0x76A438`) | `3e264bc267431ec71843cc7c2e4acd928b9280ea39ee1cd888636adcebabf82f` | `deaddead` | `0xe650964a` | `ffffffff` | 官方原厂 AP（源格式，备份/参考） |
| `firmware/vela_ap_3.1.190_stock_flash.bin` | 7775288 | `9029e47f06648a549107ad057c86e83e6a6dc3b4c5df4b403fad6aa00a1341bd` | `deaddead` | `0xe650964a` | `1cec57be` | 原厂 flash 变体，用于通过 lcproto 恢复 |
| `firmware/vela_ap_3.1.190_btfix_src.bin` | 7775288 | `d0477c0e6f37081e460b127544e504667602b910a5c01ddc9c501be15def4a53` | `deaddead` | `0x223405f3` | `ffffffff` | 修补后的源格式（供 OTA/`update_app` 流程参考，**不可直接写 `/dev/flash_ap`**） |
| `firmware/vela_ap_3.1.190_btfix_flash.bin` | 7775288 | `ac498e1b01d8c5e3d05a29041a11b0ebd9ca99d3539d88f697d23513542e8944` | `deaddead` | `0x223405f3` | `1cec57be` | **修补后的 flash 变体，本方案实际刷写文件** |

### 2.1 为什么需要 flash 变体（0x000 = `1c ec 57 be`）

AP 内 `update_app`（`0x0C15117C`）调用 `0x0C150F48` 把
`/system/app/vela_ap.bin` 拷贝到 `/dev/flash_ap`。该函数在写入第一块数据时
（`0x0C15103A` 起）会把缓冲区前 4 字节改写为 `1c ec 57 be` 再写入；也就是说
`/dev/flash_ap` 中的 AP 镜像首 4 字节为 `1c ec 57 be`（LE 值 `0xBE57EC1C`），
其余字节与源镜像一致。

lcproto 直接写 `/dev/flash_ap` 不经过 `update_app`，所以必须自己把首 4 字节改成
`1c ec 57 be`。`stock_flash` 同样按此规则由原厂镜像生成。

> 自检 CRC 计算时前 4 字节固定按 `ff ff ff ff` 处理，因此改首 4 字节不会改变 CRC。

---

## 3. 精确修补内容

基址：`0x0C080000`（文件偏移 = 虚拟地址 − `0x0C080000`）。

### 3.1 补丁 1：读取完整 page id

文件偏移 `0x3CA896`（虚拟地址 `0x0C44A896`）：

```text
原: 78 89          ldrh r0, [r7, #0xa]   ; 只取 app id
新: b8 68          ldr r0, [r7, #8]      ; 取完整 32 位 page id
```

后续 `cmp r0,#0; beq` 保持不变。

### 3.2 补丁 2：跳转到 trampoline

文件偏移 `0x3CA8B4`（虚拟地址 `0x0C44A8B4`）：

```text
原: d3 f8 18 80    ldr.w r8, [r3, #0x18]
新: 35 f4 24 bc    b.w 0x0C080100
```

### 3.3 Trampoline（代码洞 `0x0C080100`，文件偏移 `0x100`）

原镜像该区域为 0（`0x100..0x11F` 全 0），可安全放置 28 字节代码。

```text
0c080100: 030c          lsrs r3, r0, #0x10
0c080102: 05d1          bne  0x0c080110
0c080104: 04f12003      add.w r3, r4, #0x20
0c080108: c9f35cfd      bl   0x0c449bc4    ; 原 navigator（app id 路径）
0c08010c: caf3d7bb      b.w  0x0c44a8be
0c080110: 04f12003      add.w r3, r4, #0x20
0c080114: 1ef0aef0      bl   0x0c49e274    ; goto_page_no_check_stacktop(page_id, r1, r2, r3)
0c080118: caf3d1bb      b.w  0x0c44a8be
```

原始字节（28 字节）：

```text
030c05d104f12003c9f35cfdcaf3d7bb04f120031ef0aef0caf3d1bb
```

说明：

- 进入 trampoline 时，`r0` = 完整 page id，`r1` = `[r4+0xc]`，`r2` = `r4+0x14`（均由
  `0x0C44A8AC` / `0x0C44A8B0` 设置好）。
- 高 16 位非 0（如 `0x00160002`）→ 走 `0x0C49E274` 直接打开指定页。
- 高 16 位为 0 → 按原逻辑设置 `r3 = r4+0x20` 并调用 `0x0C449BC4`。
- 两条路径最后都回到 `0x0C44A8BE` 继续 `navigate_app` 收尾。

### 3.4 自检头与 CRC

引导程序（`vela_bl2.bin` 中 `0x0C03DC24` 起的校验函数）检查 AP 镜像：

- `+0x800`：magic `0xDEADDEAD`
- `+0x804`：CRC32（小端）
- `+0x808`：镜像大小（必须等于文件长度，本镜像 `0x76A438`）

CRC32 计算方式（标准 zlib CRC-32，多项式 `0xEDB88320`）：

1. 复制整个镜像；
2. 把 `0x000..0x003` 固定改为 `ff ff ff ff`（不参与实际 magic0 值）；
3. 把 `0x800..0x80B`（magic + CRC + size，共 12 字节）清零；
4. 对修改后的整个镜像计算 CRC32，结果小端写入 `+0x804`。

修补后 CRC 为 `0x223405F3`（stock 为 `0xE650964A`）。

可复现构建：

```bash
python3 tools/patch_firmware.py
# 输出 4 个文件的 sha256/crc/magic0，与上表一致
```

脚本还会校验 stock 镜像尺寸、`0x800` magic、两个补丁点原始字节以及
trampoline 区域是否为空，避免在错误镜像上误打补丁。

---

## 4. lcproto BLE 传输协议

来源：AzkiDeck 急救流程逆向（`defpackage/ep0.java`、`qf3.java`）与 n67 AP 固件中
lcproto 实现（`0xC122076` 附近）。

### 4.1 GATT

| 项 | UUID |
|---|---|
| Service | `1B7E8251-2877-41C3-B46E-CF057C562023` |
| Characteristic（读写/通知） | `8AC32D3F-5CB9-4D44-BEC2-EE689169F626` |

### 4.2 命令与状态

| 方向 | 数据 | 含义 |
|---|---|---|
| 写入 | `00AT^START` | AT 通道握手（设备可能回 `START=OK` 文本） |
| 写入 | `061<path>` | 只读打开/探测文件 |
| 通知 | `0x40` + 4 字节大端 size | 探测成功，返回文件大小（如 `/dev/flash_ap` 返回 `0x770000`） |
| 写入 | `33<token>,<path>,<size>` | 以写方式打开文件；`token` 固定为 `"4484"`（对应块长 4480+4） |
| 通知 | `330` | 文件已打开，可开始发送数据块 |
| 通知 | `331` | 打开失败 |
| 写入 | 数据块：`data`（最多 4480 字节）+ 4 字节小端 CRC32(data) | 逐块发送 |
| 通知 | `310` | 本块接收成功 |
| 通知 | `311` | 本块 CRC 错误，需重发同一块 |
| 通知 | `320` | 全部数据接收完成 |
| 通知 | `321` | 大小错误 |
| 通知 | `340` | 错误/结束（部分急救固件以 `340` 表示完成；本工具仅在最后一块接受其为完成，其余情况报错） |
| 写入 | `00AT^REBOOT` | 重启手环 |

实现细节：

- 设备 AP 端 lcproto 文件接收缓冲区约 `0xa028` 字节；单块数据 4480 字节 + 4 字节 CRC
  与 AzkiDeck 常量 `"4484"` 一致。
- BLE 单次 GATT 写入建议 180 字节（可自动降级到 20 字节）；协议层再按 4484 字节组块。
- 探测路径候选（AzkiDeck `qf3.java`）：`/dev/flash_ap`、`/dev/flashap`、`/dev/ap`。
  本工具默认 `/dev/flash_ap`。
- 探测失败（无 `0x40` 响应 / 返回 `331`/`340`）时工具会直接中止，不发送 `33` 写入命令。

---

## 5. 刷写工具

仓库提供四套等价实现（协议相同）：

### 5.1 Android App `firmware-flasher/`（推荐真机使用）

独立 APK：`dist/VelaFirmwareFlasher.apk`（v1.1.0+，包名 `com.velamusic.flasher`，应用名
「Vela 固件刷写」，minSdk 24 / targetSdk 34，约 16 MB）。

- 内置原厂急救镜像 `vela_ap_3.1.190_stock.bin`（与 AzkiDeck 急救镜像相同，默认）与
  实验性修补镜像 `vela_ap_3.1.190_btfix_flash.bin`（已报告黑屏，勿用）。
- **FAC 急救模式**：设备名含 `FAC`（如 `N67-FAC-BT`）时自动启用；跳过 `00AT^START`，
  依次探测 `/dev/flash_ap`、`/dev/flashap`、`/dev/ap`，按 AzkiDeck 急救流程写入原厂
  `stock.bin`（magic0 `ffffffff`）。
- 自带 BLE 扫描/连接/GATT 通知/写队列；连接后 `requestMtu(517)`，写分片取
  `clamp(mtu-3, 20, 490)`，被拒绝自动降到 20。
- UI 提供镜像选择、设备列表、急救模式勾选、风险确认、进度条、协议日志与 mock 自测。
- 首次扫描会按系统版本申请权限：Android 12+ 为「附近设备/蓝牙」权限，
  Android 11 及以下为定位权限。

使用步骤（黑屏恢复请先看 6.2 节）：

1. 安装 `dist/VelaFirmwareFlasher.apk`；
2. 默认加载原厂急救镜像，等待自检通过（修补镜像已标记为实验性，勿用）；
3. 可先点「协议自测（mock 设备，不连手环）」验证 App 逻辑；
4. 点「扫描手环」，在列表中选择手环并等待 `lcproto 服务就绪`；名称含 `FAC` 会自动
   勾选「急救模式」；
5. 勾选风险确认 →「开始刷入 /dev/flash_ap」，等待日志出现
   `发送结束 ... completed=true` 与手环重启。

构建：

```bash
cd firmware-flasher
ANDROID_HOME=/opt/android-sdk gradle :app:assembleDebug
cp app/build/outputs/apk/debug/app-debug.apk ../dist/VelaFirmwareFlasher.apk
```

### 5.2 Web Bluetooth 页面 `tools/flash_ap.html`（手机/桌面 Chrome/Edge）

1. 必须通过 **HTTPS** 或 **http://localhost** 打开（Web Bluetooth 安全上下文要求）。
   仓库已启用 GitHub Pages，可直接用手机/电脑 Chrome 或 Edge 打开：

   <https://wwwaaa123122.github.io/xiaomibandmusic/tools/flash_ap.html>

   本地运行也可在仓库根目录执行 `python3 -m http.server 8080`，在电脑 Chrome 打开
   `http://localhost:8080/tools/flash_ap.html`（Android 手机访问电脑的局域网 HTTP
   地址不是安全上下文，需用 HTTPS / GitHub Pages，或改用下方 Python 工具）。
2. 页面顶部选择「加载修补镜像（btfix_flash）」或手动选择
   `firmware/vela_ap_3.1.190_btfix_flash.bin`，确认自检通过。
3. 点「连接手环（BLE）」，选择手环（默认按 lcproto Service UUID 过滤；找不到时勾选
   「扫描全部设备」）。
4. 勾选风险确认 →「开始刷入 /dev/flash_ap」。
5. 观察日志中的 `探测 /dev/flash_ap`、`状态 330`、每块 `310` 与最终 `320`。
   完成后手环自动重启。

恢复原厂：在页面点「加载原厂镜像（用于恢复）」加载
`vela_ap_3.1.190_stock_flash.bin`，再按同样流程刷入。

> 页面需要能读取 `firmware/*.bin`（同源 HTTP 服务）；也可以直接用文件选择器选择本地
> 镜像文件，此时无需 HTTP 提供 bin 文件（但页面本身仍需 HTTPS/localhost）。

### 5.3 Python + bleak CLI `tools/flash_ap.py`

```bash
pip install bleak

# 0) 只验证协议与镜像（不连蓝牙）
python3 tools/flash_ap.py --self-test \
  --image firmware/vela_ap_3.1.190_btfix_flash.bin

# 1) 先只探测路径，不写入任何字节
python3 tools/flash_ap.py --dry-run \
  --image firmware/vela_ap_3.1.190_btfix_flash.bin

# 2) 正式刷写（需要手动输入 YES 或 --yes）
python3 tools/flash_ap.py \
  --image firmware/vela_ap_3.1.190_btfix_flash.bin

# 3) 指定蓝牙地址 / 设备名关键字 / 写分片
python3 tools/flash_ap.py --address AA:BB:CC:DD:EE:FF \
  --image firmware/vela_ap_3.1.190_btfix_flash.bin
python3 tools/flash_ap.py --name FAC \
  --image firmware/vela_ap_3.1.190_stock_flash.bin --yes
```

`--write-chunk` 默认 180，写失败会自动降到 20。工具会拒绝 0x000 不是
`1cec57be` 的镜像（除非显式加 `--allow-non-flash-magic`，不建议）。

### 5.4 Node 库 `tools/lcproto.js` + `tools/flasher.js`

供 Web 页面和自动化测试使用；`tools/test_flasher.js` 用 mock 设备模拟 BLE 分片、
`311` CRC 重发、`320` 完成与重启命令。

### 5.5 自测（不需要手环）

```bash
node tools/test_flasher.js
python3 tools/flash_ap.py --self-test
python3 tools/patch_firmware.py --stock firmware/vela_ap_3.1.190_stock.bin \
  --out-flash /tmp/repro_flash.bin --out-src /tmp/repro_src.bin \
  --out-stock-flash /tmp/repro_stock_flash.bin
# Android App 自测：启动时加 --ez self_test true，或点 App 内“协议自测”按钮
adb shell am start -n com.velamusic.flasher/.MainActivity --ez self_test true
```

已验证：

- 四个镜像的 sha256、自检 CRC、magic 均符合预期；
- Node/Python/Android App（JVM mock 与 CI 模拟器）均完整接收 7775288 字节（1736 块），
  逐字节与输入镜像一致；
- 注入单块 CRC 错误时触发 `311` 重发并最终成功；
- 镜像损坏 / 路径探测失败时不会写入任何数据。

**尚未在真机上验证的部分**（关键未知项）：

1. 正常开机模式下手环是否向第三方 BLE 连接开放 lcproto 服务
   （`1B7E8251-...`）以及写 `/dev/flash_ap` 的权限；
2. 若正常模式不开放，是否必须进入急救/工厂模式（设备名含 `FAC`）才能刷写；
3. lcproto 写入 `/dev/flash_ap` 后重启，引导程序是否直接加载该分区的新镜像。

请先用 `--dry-run` / 页面探测路径确认设备可写，再决定是否正式刷入。

---

## 6. 刷写步骤与恢复

### 6.1 刷入修补镜像

1. 备份手环数据，电量 > 50%，手机/电脑靠近手环，关闭小米运动健康对 BLE 的占用
   （或断开其连接）。
2. 加载 `firmware/vela_ap_3.1.190_btfix_flash.bin`，确认自检通过。
3. 连接手环，先探测 `/dev/flash_ap`；探测失败则停止，不要继续。
4. 开始刷写，保持屏幕常亮/应用前台，直到日志出现 `发送结束 ... completed=true` 且
   发送重启命令。
5. 等待手环重启（约 10–20 秒），打开播放器快应用的蓝牙引导页点击跳转，或在系统里
   通过 `native://com.xiaomi.miwear.settings/bluetooth` 进入蓝牙页配对耳机。

### 6.2 恢复原厂（黑屏变砖急救）

bootloader 行为（`vela_bl2.bin` 逆向）：AP 镜像加载后校验 `0x800` 自检头/CRC；AP 连续
异常重启超过 5 次时，bootloader 会把 boot_mode 置为 2 并加载 factory 镜像，factory 镜像
会以 `N67-FAC-BT`（名称含 `FAC`）广播 BLE 并提供 lcproto 急救通道。AzkiDeck 的「系统急救」
正是扫描 `FAC` 设备后把原厂 `vela_ap.bin` 写入 `/dev/flash_ap`（或 `/dev/flashap`、`/dev/ap`）。

黑屏恢复步骤：

1. **充电**：接原装充电线充电至少 30–60 分钟。黑屏时可能不显示充电图标，但硬件可能仍在充电。
2. **尝试重启**：若手环侧面有实体按键，长按 15–30 秒；没有实体键可长按屏幕并反复插拔
   充电线尝试触发重启。保持充电并等待，让 bootloader 的异常重启计数触发 factory 模式。
3. **扫描 FAC 设备**：手机蓝牙保持开启，安装新版 `dist/VelaFirmwareFlasher.apk`（v1.1.0+），
   打开 App 点「扫描手环」；重点找名称含 `FAC` 的设备（常见 `N67-FAC-BT`）。也可同时用
   nRF Connect / 系统蓝牙扫描确认。若暂时没出现，保持充电隔几分钟重复扫描。
4. **急救刷写**：点击 `N67-FAC-BT` 连接；App 会自动勾选「急救模式」并切换到原厂急救镜像
   `vela_ap_3.1.190_stock.bin`。等待 `lcproto 服务就绪`，勾选风险确认，点「开始刷入」。
   日志应显示 `急救模式：跳过 00AT^START 握手` → `探测 /dev/flash_ap ...` →
   `路径可用` → `状态 330` → `发送结束 ... completed=true`，随后手环自动重启。
   - **若提示 `启用 lcproto 通知失败（status=1）`**：正常 AP 模式与 factory 模式的 GATT
     句柄不同（AP 中 lcproto 服务/特征/CCCD 句柄为 `0x1a/0x1b/0x1c`，factory 中为
     `0x01/0x02/0x03` 附近）；Android 若缓存了旧 GATT 表，写 CCCD 会返回 Invalid Handle
     (status=1)。App v1.2.0 会自动调用 `BluetoothGatt.refresh()` 并重试
     notification/indication；如仍失败，请关闭再打开手机蓝牙、重启手机，或换一台
     没连过该手环的 Android 手机安装 APK 重试。
   - 屏幕显示「系统异常 / 请尝试恢复出厂 / Reset」说明当前运行的是 factory 安全模式镜像，
     正是急救模式；点 Reset 只会重启回该界面，应通过 BLE 急救刷入原厂 AP。
5. **其他途径**：
   - 能正常开机：用 Mi Fitness 检查/重装官方固件（官方 OTA 有 RSA 签名）。
   - 能进 lcproto 但名称不是 FAC：也可手动勾选「急救模式」用原厂镜像刷写。
   - 始终无法开机且扫描不到任何 BLE：可能已硬件级变砖，需要售后/工厂工具（EDL/测试点）
     恢复；不要盲目尝试其他分区/路径写入。

### 6.3 风险说明

- 修改 AP 镜像属于未签名固件修改；虽然引导程序只校验 `0x800` 自检头/CRC，但任何
  错误镜像、写入中断、断电、刷错分区都可能导致无法启动。
- 不能通过官方 OTA 升级包分发修补镜像：OTA 校验 RSA 签名，没有私钥无法伪造；
  本方案依赖 lcproto 直接写 `/dev/flash_ap`。
- 刷写前请确认固件版本为 n67 **3.1.190**；其他版本偏移不同，刷入会变砖。
- 刷写中断时不要反复重启；先尝试重新连接并探测 `/dev/flash_ap`，用原厂 flash 镜像
  恢复。

---

## 7. 相关文件

- 修补脚本：`tools/patch_firmware.py`
- 协议/刷写库：`tools/lcproto.js`、`tools/flasher.js`
- Web 刷写页：`tools/flash_ap.html`
- Python 刷写 CLI：`tools/flash_ap.py`
- 测试：`tools/test_flasher.js`
- 逆向背景：`docs/INTERCONNECT_AND_DIAG.md` 第 5 节
