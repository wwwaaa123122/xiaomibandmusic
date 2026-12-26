# Vela Lua Probe Watchface（n67 / 手环 9 Pro 3.1.190）

自制的最小 Lua 表盘探针，用来在**不改固件**的前提下验证小米手环 9 Pro（n67，固件 3.1.190）上
Lua 表盘的实际能力，为后续“Lua 表盘安装/启动播放器 + 调用 bttool 蓝牙配对”路线做验证。

产物：`../dist/vela_lua_probe.bin`（3.6 MB，表盘二进制 `5A A5 34 12` 格式）。

> 这是普通表盘资源，通过「表盘自定义工具」/ AstroBox 的本地表盘安装入口推送即可；
> 不写 `/dev/flash_ap`，不修改固件。安装前建议备份数据，保持电量充足。

## 它做什么

1. 表盘启动后只显示初始界面，**不会自动执行任何命令**；点击底部「开始探测」按钮后开始探测。
   - 所有 shell 命令都直接按 nsh 后台语法 `命令 > /tmp/xxx &` 执行，
     由 120ms 周期的 LVGL Timer 轮询输出文件（每项超时 1.5 秒）；
     即使某条命令卡住或没有 stdout，Lua 主线程也不会阻塞，界面仍可操作/重启。
   - **注意**：n67 固件只有 `/bin/nsh`，没有 `/bin/sh`，所以不能使用 `sh -c '...'`；
     v2 因为用了 `sh -c` 导致真机全部 timeout，v3 已改为直接 nsh 命令。
2. 共 6 个探测项（另加 4 行环境信息）：
   - `type(os.execute)` / `type(io.open)` / `type(loadfile)`
   - 屏幕分辨率 `lvgl.HOR_RES()` × `lvgl.VER_RES()`
   - `UNAME`: `uname -a`
   - `LS_DATA`: `ls /data`
   - `DF`: `df`
   - `LS_BIN`: `ls /bin`（确认真机是否有 `/bin/sh` 及可用命令）
   - `BTTOOL_STATE`: `bttool state`（输出可能走 stderr，nsh 不支持 `2>&1`；
     若文件为空会显示 `(no stdout...)` 而不是 timeout）
   - `PM`: `pm`（同上）
3. 结果写入 `/data/vela_probe_result.txt`，并在表盘上显示前约 1200 字符（完整内容在文件里）。
4. 探测结果用于确认：
   - Lua 表盘是否真的能 `os.execute` 调 NuttX shell；
   - `bttool` 在 n67 3.1.190 上是否能正常初始化（而不是模拟器里的 create instance error）；
   - `pm` 用法/输出，为 `pm install` 安装播放器 RPK 做准备；
   - `/data` 目录与存储空间情况。

> 如果之前版本（同步执行命令）点按钮后卡住：那只是表盘进程阻塞，固件没有被修改。
> 强制重启手环后，用「表盘自定义工具」/AstroBox 删除或覆盖 `Vela Lua Probe` 表盘为新版即可；
> 新版在真机上不会自动探测，不会再卡住。

> 无头测试：若 `/data/vela_probe_auto` 文件存在，启动约 0.9 秒后会自动开始一次探测
> （仅用于模拟器自动化验证；真机不会创建该文件）。

## 实现方式

底包来自官方 n67 3.1.190 全量固件中的 Lua 表盘 `120917345196` 的 `resource.bin`
（`watchface-probe/base/n67_lua_face_template.bin`，sha256
`c4aa90c1979f4099d6874995ab1422f7c5cbf1678896dd25b39895af53c91407`）。

`build_face.py` 做了三件事：

1. 解析表盘头部 `0xD8/0xDC` 的 Sec[5] 目录，找到 `_lua/theme1/theme1.lua` 项；
2. 把 `probe.lua` 按表盘资源条目格式
   `u32 (nameLen<<24 | dataLen) + 16B 0 + name + data` 追加到文件末尾，
   更新该目录项的 offset/size；
3. 修改 12 位表盘 ID 为 `120917399901`，并把 Sec[0] 只保留 Lua 容器项、把 Sec[2]/[3]/[7]
   的 count 清零，避免底包自带原生指针/时间控件覆盖 Lua UI。

## 构建

```bash
python3 watchface-probe/build_face.py
# 输出 dist/vela_lua_probe.bin
```

脚本会打印模板 hash、旧/新 Lua 条目偏移、脚本长度和产物 sha256。

## 安装（真机）

1. 在 Android 手机安装「表盘自定义工具」或 AstroBox。
2. 连接手环（表盘自定义工具可能需要 authkey；AstroBox 可直接登录小米账号或使用已连接设备）。
3. 选择本地安装表盘 → 选 `dist/vela_lua_probe.bin`。
   - 若工具提示“自定义表盘 ID”，选择自定义 ID（本文件头部 ID 已是 `120917399901`，不会覆盖原表盘）。
   - 若提示文件名/格式无效，确认选择的是 `.bin` 文件且不是整个文件夹。
4. 安装完成后在手环表盘列表选择新安装的 `Vela Lua Probe v3` 表盘，点击「开始探测」。
5. 把屏幕显示的结果（或截图）发出来；完整结果在 `/data/vela_probe_result.txt`。

## 模拟器验证

已在 Vela 模拟器（Vela 5.0 watch 镜像）上以 market 表盘方式验证：

- Lua 脚本成功加载并显示探针 UI；
- `os.execute` / `io.open` / `loadfile` 均为 `function`；
- 直接 nsh 后台命令 + Timer 轮询成功执行 6 项测试：
  `uname -a`、`ls /data`、`df`、`ls /bin` 输出正常写入结果文件；
  `bttool state` / `pm` 在模拟器上 stdout 为空（输出走 stderr，nsh 不支持 `2>&1`），
  显示 `(no stdout...)`，UI 全程保持响应；
- 清空底包原生 section 后 UI 不再被原生表盘元素遮挡。

## 下一步

- 若真机 `bttool state` 可用：继续验证 `bttool inquiry start` / `pair` / `connect` / `a2dpsrc`；
- 若 `pm` 可用：做第二个 Lua 探针，把内置的 RPK 写到 `/data` 并尝试 `pm install` / `am start`；
- 最终形态：Lua 表盘作为“安装器/启动器/蓝牙配对器”，普通 RPK 或原生播放器负责播放。
