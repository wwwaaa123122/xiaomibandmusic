# 多端联动（连接设备）逆向 & 「无法打开」排查

## 1. 「多端联动 → 连接设备」到底是什么

固件里的「多端联动」对应系统原生 `interconnect` 应用（i18n key `interconnect.appname`），
其设备共享模块 tag 为 `share_dev`。关键字符串（文件偏移，代码基址 `0x0C080000`）：

| 字符串 | 文件偏移 | 含义 |
|---|---|---|
| `interconnect.appname` | `0x665538` | 多端联动 |
| `connect_device.interc` | `0x663D8A` | 连接设备 |
| `no_connect_device.interc` | `0x663D87` | 无可连接设备 |
| `mishare_phone.bin` | `0x6A59FB` | 手机图标 |
| `mishare_tv.bin` | `0x6A5A29` | 电视图标 |
| `share/sound.bin` | `0x6A5A54` | 音箱图标 |
| `mishare_headset.bin` | `0x6A5A74` | 耳机图标 |
| `device index is %d, type is %d(1:phone, 3:tv, 5/6:sound, 7:headset)...` | `0x628xxx` | 设备类型表 |

### 结论

- **是的，手环端自己搜索**：`share_device_start_searching`（`0x0C2B9C80`）会调用
  `0x0C2B6770`，向事件总线发布 **`0x00310001`**，并写状态 `0x200CBD1C`。
- 页面订阅同一事件（`0x0C2B9D68`、`0x0C2B9DE4`，回调 `0x0C2B97B4`）刷新设备列表；
  另有 `0x00310002/0x00310003` 状态事件和 `0x00310005`（`0x0C2A35B4` 一带）。
- `share_dev` 设备类型包含 **7 = headset（耳机）**、**5/6 = sound（音箱）**，
  配套函数：
  - `share_devices_update_audio_info`
  - `share_devices_update_headset_info`（日志 `voice_mode: %d -> %d`）
  - `headset_mode_eventbus_cb`、`old_system_headset_state`、`set_headset_state`
  - `reconnect headset`
- 因此如果你的手环菜单里能看到「多端联动 → 连接设备」并出现耳机/音箱，它是**系统原生页面**，
  可以手动用来搜索/连接音频设备。它最终仍走系统蓝牙栈（经典 BT 的 `bluelet/btm_*`）。

### 快应用能否调用？

不能。n67 3.1.190 固件里没有任何 `system.bluetooth.*` / `system_bluetooth` 字符串
（对比 `system.audio` 有 2 处），`feature/modules/Makefile` 中蓝牙 feature 需要
`CONFIG_BLUETOOTH_FEATURE` + `CONFIG_BLUETOOTH_A2DP_SINK` / `CONFIG_BLUETOOTH_AVRCP_CONTROL`，
该固件没有把这些 feature 暴露给快应用。
原生「耳机」页（`my_headphone.settings` / `nby_headphone.settings`，事件 `0x00160005`）
同样是系统原生页面。

**可用手段只有：**
1. 手动进系统设置/多端联动连接耳机；
2. 若做原生/特权载荷（如 Azki 的安装器表盘路线），直接调用 `bluelet/btm_*`；
3. 快应用只负责 `@system.audio` 播放 + AVRCP 按键响应。

---

## 2. 「该固件无法打开」排查

固件 AP、`messages.mo`（zh_CN/en_US/zh_TW）以及 OTA 全部 258 个资源里都搜不到
「该固件无法打开」这个字符串，因此它大概率是**安装工具/系统启动器的提示**，或对
「应用无法打开」的转述。常见原因与对应验证：

1. **安装入口不对**：AstroBox 要用「快应用 / 应用安装」入口推送 RPK；
   若误用「刷固件 / 表盘」入口，工具会报文件无法识别。
2. **RPK 需要是 debug 包**：`npx aiot build`（debug）产物可被固件放行；
   `aiot release` 自签名包会被证书校验拒绝（社区文档已确认）。
3. **feature 兼容性**：`@system.audio` 等系统模块若在当前固件不可用，
   顶层 `import` 失败会让页面求值中断、表现为启动即退回/无法打开。
   本次已把三个快应用都改为 `require()` + `try/catch` 防御式加载，
   即使音频模块不可用也能打开页面并提示错误。
4. **app 数量/存储上限**：手环最多约 20 个快应用，空间不足也会异常，
   可先在「设置 → 应用管理」清理旧应用。

### 自检包

`dist/com.velamusic.diag.debug.1.0.0.rpk`（源码 `diag/`）：
- `features` 为空，不依赖任何系统模块，只显示「Vela 自检 OK」。
- 能打开 → 打包/签名/安装链路 OK，问题在播放器的 feature 或代码。
- 打不开 → 检查安装入口、工具、固件/空间限制。

---

## 3. 手机辅助传输（小米运动健康 SDK / interconnect）

`interconnect/` 目录是旧方案恢复并加固后的版本：

- **手环端** `interconnect/band/`：`@system.interconnect` 接收 JSON 帧（分片 base64），
  写入 `internal://` 本地存储，`@system.audio` 播放 + 滚动歌词。
  已改为防御式加载 `@system.audio`/`@system.brightness`。
- **手机端** `interconnect/phone/`：Kotlin + 官方 `xms-wearable-lib.aar`（1.4），
  `NodeApi` / `AuthApi` / `MessageApi`，授权流程：`connect → auth → isWearAppInstalled → launchWearApp → addListener`。
- **握手前提（关键）**：
  - 手机 `applicationId` = 手环 `manifest.package` = `com.velamusic.band`
  - 两端使用同一张证书：`band/sign/{private,certificate}.pem` 与
    `phone/keystore/velamusic.jks`，SHA-1 = `7e1cf44e99e7ca52223a81eba07a6c97d721bde6`
  - 需在小米运动健康「设备 → 授权管理」里允许该应用
- **注意**：播放仍依赖手环固件的 `@system.audio` 是否真正可用；若固件屏蔽了本地播放，
  手机可以完成导入与曲库管理，但出声仍需固件开放或走原生 A2DP 通路。


---

## 4. 手机端「无反应 / 不拉起手环应用」修复（2026-12-24）

旧版 `interconnect/phone` 的三个问题：

1. `MainActivity` 从未调用 `BandRepository.launchBandApp()`（虽然封装了），所以不会拉起手环端页面；
   已改为在 `isWearAppInstalled == true` 后先 `launchWearApp(node.id, "/pages/index")` 再注册监听。
2. `getConnectedNodes()` 返回空时直接 `return`，界面停在「检测中…」，且 `pusher` 一直为 null，
   「开始导入」按钮被禁用/点击无提示；已改为 5 次自动重试（2 秒间隔）、显示失败原因、新增「重试连接」按钮。
3. `attach` 回调里同步调用 `handshake()`（内部 `Future.get()` 阻塞），会冻结主线程；
   已改到后台线程并重试 5 次。`startImport()` 在未连接/未握手时用 Toast + 日志明确提示，
   「开始导入」按钮只要选了歌就可点。

---

## 5. 隐藏蓝牙耳机页逆向（n67 3.1.190，2026-12-26）

用户反馈「完全拉不起来蓝牙连接界面」后，对 `n67_vela_ap_3.1.190_full.bin` 做了进一步逆向，结论如下。

### 5.1 原生蓝牙耳机页确实存在，但被隐藏

- 所属原生 app：`com.xiaomi.miwear.settings`（app id `0x0016`，settings 主页面 id `0x00160000`）。
- 蓝牙页 descriptor：文件 `0x75F610`，页面名 `bluetooth`，page id **`0x00160002`**。
- 页面回调：
  - `+0x30` `0x0C2BFAA8`：事件/刷新处理；
  - `+0x48` `0x0C2C6848`：on_create（分配我的耳机/附近耳机列表、注册 `0x00160005` 事件、建立 UI 控件）；
  - `+0x60` `0x0C2C69D4`、`+0x64` `0x0C2BF9B4`。
- 页面构建 `0x0C4B95DC` 使用 i18n key：`bt.settings`（标题）、`my_headphone.settings`（我的耳机）、`nby_headphone.settings`（附近耳机）、`searching.common`。
- 配对/连接链：列表点击 → `0x0C2C397C` / `0x0C2C3A00` → `0x0C2C3864`（写 BD_ADDR、置忙、发布 `0x00160005` 刷新）→ 蓝牙栈 `bts_gap/btm_gap`。
- **但设置主菜单（RAM `0x200A4CC8`，文件 `0x75F794`，14 项）没有蓝牙项**：dial/notify/sound/display/disturb/gesture/motion/hr_boardcast/downkey/applayout/wrist/battery/system/about。
- 全固件也没有任何 `navigate_to_page` 调用指向 `0x00160002`；唯一出现是 `0x0C2BFCC8` 里在返回设置首页后 `finish_page(0x00160002)`（关闭该页）。因此 **n67 3.1.190 的正常系统 UI 无法进入该页**（很可能是与 Watch S3 等机型共用设置 app 代码时残留的隐藏页）。

### 5.2 为什么 `native://` / `jumpApp` 也拉不起来

- 旧版快应用 JS router 和固件 `jumpApp` 原生模块最终都会走 `navigate_app`（`0x0C44A850`）。
- `jumpApp.jumpApp(uri, param)` 实现 `0x0C3CECBC`：校验 `native://` 前缀，把后缀写入 `0x200D575C`、param 写入 `0x200D585C`，触发异步回调 `0x0C2BE63C` 构造 action 并调用 `navigate_app`。
- `navigate_app` 对 URI 调用 `0x0C446AFC` → 路由解析器 `0x0C44DFB8`：
  - 按 `/` 分出 package 与 page 名，`?` 后为 query；
  - 用 package 在 app hashmap 查 app；
  - 用 page 名在 app 的 page hashmap 查 page descriptor；
  - 取 `[page_desc+0x14]` 作为 32 位 page id（高 16 位 app id，低 16 位 page 序号）。
- 关键缺陷：`navigate_app` 随后只执行 `ldrh r0,[r7,#0xa]`，取走 **高 16 位 app id**，调用 navigator 方法 `0x0C449BC4`；该方法按 app id 查页面栈，查不到就通过 method `+0x4c`（`0x0C4467FA`）取该 app 的 **默认页**，再 `goto_page_no_check_stacktop`。
- 结果：`native://com.xiaomi.miwear.settings/bluetooth` 虽然能解析到 `bluetooth` 页 descriptor，最终却只打开 `com.xiaomi.miwear.settings` 的默认页 `main`。模拟器实测同样只进入「设置」首页。
- 结论：**n67 3.1.190 上纯 RPK 无法通过 native:// / jumpApp 打开隐藏蓝牙页**。

### 5.3 顺带修复：旧 RPK 的 jumpApp 根本没被调用

旧 `watch/band-player/src/pages/bt/bt.ux` 写的是：

```js
const moduleName = "@jumpApp";
const jumpApp = require(moduleName);
```

打包器把动态 `require(moduleName)` 编译成 webpack 的本地上下文 `__webpack_require__("./src/pages/bt sync recursive")`，不会走 `$app_require$`，所以旧按钮必然失败（日志 `jumpApp unavailable`）。

已改为：

```js
const mod = $app_require$("@app-module/jumpApp");
const fn = mod && (mod.jumpApp || mod.default);
```

并在 `manifest.json` 的 `features` 中声明 `{ "name": "jumpApp" }`（n67 固件 `@aiot/feature` 表里有 `jumpApp` 模块）。同时 `bt.ux` 优先尝试 `router.push({ uri: "native://..." })`，再回退 `jumpApp`。`band9pro` RPK 与打包器模板已重新构建。

### 5.4 后续路线（已实现原生固件修补方案）

1. **原生/特权路线（已实现）**：`tools/patch_firmware.py` 从官方 AP 镜像生成修补镜像，
   修复 `navigate_app` 只取 app id 的问题，使 `native://com.xiaomi.miwear.settings/bluetooth`
   可直接打开 page id `0x00160002`；`firmware/vela_ap_3.1.190_btfix_flash.bin` 为 flash 变体，
   可通过 BLE lcproto 写入 `/dev/flash_ap`。刷写工具、恢复镜像、风险说明见
   `docs/NATIVE_FIRMWARE_PATCH.md`（高风险，仅限 n67 3.1.190）。
2. 若只使用 RPK：只能完成本地曲库/播放/AVRCP 控制，蓝牙耳机配对必须在系统侧已有入口或已完成配对。
