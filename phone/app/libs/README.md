# 小米穿戴互联 SDK（xms-wearable-lib）

本目录需要放入 `xms-wearable-lib.aar`，否则项目无法编译。

## 获取方式

1. 官方 demo 包：
   https://iot.mi.com/vela/appcenter/zh/integration/handset-app.html
   → 下载「三方 App 互联开发 demo」压缩包
2. 解压后路径：
   `interconnect_dev_test_demo/libs/xms-wearable-lib.aar`
3. 复制到本目录：
   ```sh
   cp interconnect_dev_test_demo/libs/xms-wearable-lib.aar \
      phone/app/libs/xms-wearable-lib.aar
   ```

## 备选：从源码构建

若拿不到 AAR，可以从开源仓库 [A5245/WatchSDK](https://github.com/A5245/WatchSDK)
获取 `com.xiaomi.xms.wearable` 的完整源码并自行构建：

```sh
git clone https://github.com/A5245/WatchSDK.git
cd WatchSDK/WatchDemo
./gradlew :SDK:assembleRelease
cp SDK/build/outputs/aar/SDK-release.aar    phone/app/libs/xms-wearable-lib.aar
```

> ⚠️ 该仓库是社区逆向提取，非小米官方发布。
> API 与官方 SDK 一致，但版本可能滞后。CI 已自动尝试此路径。

## 包名与权限

SDK 由 `com.xiaomi.xms.wearable.Wearable` 单例提供三个门面：

| 门面 | 用途 |
|---|---|
| `Wearable.getNodeApi(ctx)` | 查询已连接手环、判断手环端 App 是否安装、拉起手环端 App |
| `Wearable.getMessageApi(ctx)` | 收发字节消息（本项目唯一的传输通道） |
| `Wearable.getAuthApi(ctx)` | 申请/检查互联权限 |

`Application` 需要继承 `XmsWearableApplication`（或按 demo 的 `AndroidManifest`
写法注册），并在 `<meta-data>` 中声明互联 App 标识。见 `app/src/main/AndroidManifest.xml`。
