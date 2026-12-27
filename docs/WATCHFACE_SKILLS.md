# 表盘开发与 OpenCode Skill 对齐说明

本文记录本仓库两套 Xiaomi Smart Band 9 Pro Lua 表盘（`watchface-firefly` 流萤、
`watchface-schale` 白子）与已安装 OpenCode Skill 的对应关系、安全约束和验证方法。

## 适用设备与 Skill 路由

| Skill ID | 用途 | 对本仓库的适用性 |
| --- | --- | --- |
| `xiaomi-band9pro-watchfaces` | Band 9 Pro（336×480，`n67`）路由/兼容性 Hub | 主入口；提供 `inspect_wfdef.py` / `verify_assets.py` / `render_mock_preview.py` / `mi8wf.sh` |
| `xiaomi-lua-watchface` | NuttX + LVGL Lua/`.mwz`、`dataman`、AOD、触摸、传感器、`manifest.xml` | **本仓库 Lua 表盘的直接规范来源** |
| `xiaomi-watchface` | 解包/修改/重打包现有 `.bin`（Mi8WfBinTool，`n67`） | 仅适用于 `wfDef.json` 结构的原生 `.bin`；本仓库是 Lua 模板表盘，用自带 `verify_face.py` 校验 |
| `watchfaces-noeba` | **仅 Xiaomi Smart Band 10（`o66`，212×520）** 浏览器设计器/编译器 | **不适用于 Band 9 Pro**，不要混用其 JSON/`.bin`/尺寸/DeviceType 466 |

设备关键参数：

- Xiaomi Smart Band 9 Pro：`n67` / `miwear.watch.n67`，**336×480** AMOLED，内部格式族 `mi8pro`，本仓库基于官方 n67 3.1.190 Lua 模板。
- 手环 10：`o66`，**212×520**，DeviceType 466；`watchfaces-noeba` 和 `WatchfaceCompiler band10` 均只适用于手环 10。
- 其他分辨率（如 Redmi Watch 6 432×514）不要套用到 9 Pro。

## Skill 对齐的安全修复（2026-12-27）

1. **息屏停止全部定时器**
   - `watchface-common/watchface.lua.in`（生成两份 `watchface.lua`）中，`pageOnPause()` 与
     `ScreenStateChangedCB` 息屏分支调用 `pause_fallback()`，同时暂停 `fallback_timer`（250ms）与
     `cal_fallback_timer`（1.5s 一次性回退）。
   - `refresh_time/refresh_date/refresh_stats` 在 `state.screenOn == false` 时直接返回，避免 AOD/息屏时刷新主屏 label。
   - 亮屏时仅在 `dataman` 不可用时恢复 250ms fallback；`dataman` 可用时保持暂停。
2. **AOD 重新设计与防烧屏**
   - `watchface-common/aod_design.py` 的 `design_aod_sections()` 解码原厂 AOD 列表并重新编码：
     时/分列表缩小到 54×314 / 54×270（保持描边风格），日期数字 20×32 用于 `MM/DD`，
     内置 5×7 点阵字生成 `SUN`..`SAT` 英文星期列表（40×16），`/` 为 10×24 静态图片；
     AOD 为 6 个元素、5 个 widget、4 个图片列表（去掉上午下午与电量），所有 AOD 图片宽高均为偶数。
   - AOD 调色板仍按 ×0.62 压暗（最亮 RGB 158）；亮像素占比 **13.98%**（重新设计前 16.21%，低于 skill 建议的 ~15–20% 警戒区间）。
   - 时间仍占 AOD 主体（缩小后两列 54×314 / 54×270），底部一行显示 `MM/DD SUN`。
3. **卡路里数据通道兼容**
   - 主通道 `healthCalorie`；若 1.5s 内没有值，再延迟订阅 `healthCalorieValue`。
   - 避免在 `healthCalorie` 与 `healthCalorieValue` 指向同一指标 ID 的固件上重复注册（模拟器日志不再出现
     `duplicated register to same ID`）。
4. **Lua 去重与静态校验**
   - 两份 `watchface.lua` 由 `watchface-common/watchface.lua.in` + `render_lua.py` 生成；CI 执行 `--check`。
   - `watchface-common/verify_common.py` 统一 RLE/410 解码、Lua 静态检查、AOD 亮像素统计与偶数尺寸检查；
     `watchface-common/aod_design.py` 统一两套表盘的 AOD 布局/重编码（缩小 `HH:MM` + `MM/DD` + 英文星期）。
   - `verify_face.py` 现在会检查：无嵌套 `dataman.subscribe`（全文只允许辅助函数内 1 处）、
     `screenOn` 刷新保护 ≥3 处、`pause_fallback()`/`resume_fallback()` 存在、`healthCalorieValue` 回退、
     已移除死状态 `state.year/state.month`、自定义背景/热区/预览/AOD 图片宽高均为偶数、
     AOD 为 6 个元素/5 个 widget/4 个图片列表（时间/日期/星期）且亮像素 ≤15%。
5. **CI 覆盖**
   - `.github/workflows/build.yml` 新增 `watchfaces` job：安装固定版本 `pillow==10.2.0`，检查共享 Lua 模板同步，
     重建两个表盘并运行 `verify_face.py`，最后 `cmp` 确认与 `dist/` 中二进制一致（构建确定性）。

## 真机验证清单（尚未在真机执行）

> ⚠️ **变砖风险**：`xiaomi-lua-watchface` 明确警告，Mi Band 9 Pro 上错误的 Lua/`manifest.xml` 表盘可能**永久变砖**
> （不同于 SB 9/10 的安全模式/恢复模式）。本仓库目前仅完成 Vela 模拟器验证。真机安装前请：
> - 备份原厂表盘与固件；不要刷写非原厂/未经验证的固件（参见根 README 中固件修补黑屏警告）。
> - 只通过 AstroBox / 表盘自定义工具安装普通表盘 `.bin`，不要写入 `/dev/flash_ap`。
> - 首次安装后确认能正常亮屏、长按切换表盘、AOD 进入/退出，再长期使用。

真机检查项：

- [ ] 主屏 336×480 全屏显示，时间/日期（`27 SUN`）/步数/卡路里正常更新。
- [ ] 7 个原生热区分别打开：运动、闹钟（时钟/日期）、计时器（秒）、设置、活力指标（卡路里/步数）。
- [ ] 长按切换表盘正常；白子「黑袜/白袜」样式切换并重启后保持。
- [ ] AOD 显示缩小版青色 `HH:MM` + 金色 `MM/DD` + 英文星期缩写（`SUN`..`SAT`），无电量/上午下午；亮度不刺眼、无烧屏/闪烁。
- [ ] 亮屏渐显无黑闪/下凹；息屏后无异常耗电或卡顿（验证 fallback 定时器已暂停）。
- [ ] 息屏/亮屏多次循环后无 Lua 报错（可从官方 App 隐藏日志菜单获取 `devicelog`）。
- [ ] 若旧版 12 位 ID 表盘仍在列表中，删除旧条目；新 ID 为 `990000001` / `990000002`。

## 模拟器验证环境

- Vela 模拟器（Vela 5.0 miwear watch 镜像，466×466，无窗口 + gRPC 截图/触摸）。
- 模拟器只用于检查 Lua 渲染与交互；截图左上角 336×480 为 n67 设计区，真机按 336×480 全屏显示。
- 2026-12-27 重新部署后验证：
  - `create watchface(990000001)` / `create watchface(990000002)`、`pageOnResume` 正常，无 Lua 报错。
  - AOD 截图 `screenshots/emulator_aod.png` 显示缩小版 `HH:MM` + `MM/DD` + 英文星期；亮屏渐显序列截图已用当前 UI 重新抓帧。
  - 日志无 `duplicated register` 告警；主屏卡路里/步数显示 `0`。
