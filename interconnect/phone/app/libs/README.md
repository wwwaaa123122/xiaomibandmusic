# 小米穿戴互联 SDK（xms-wearable-lib）

本目录放入官方 **1.4** 版 `xms-wearable-lib.aar`。**已随仓库提交**，无需再下载。

## 版本要求：必须是官方 1.4

⚠️ 不要换回 [A5245/WatchSDK](https://github.com/A5245/WatchSDK) 社区版。

两者 API 差异很大，用错会导致**应用根本不出现在小米运动健康的
「设备 → 授权管理」列表里**，互联通道永远建立不起来：

| | 官方 1.4（当前使用） | A5245/WatchSDK 社区版 |
|---|---|---|
| 返回类型 | `Task<T>` + `addOnSuccessListener` | `Callback` / `Result` 回调对象 |
| 基类 | `com.xiaomi.xms.wearable.c` | `BaseApi` |
| `requestPermission` | `(String, Permission...)` **varargs** | `(String, Permission[], Callback)` |
| 失败可观测 | `getException()` 有真实异常 | `onResult(null)` 静默失败 |

官方 1.4 的 AAR 入口：

1. 官方 demo 包
   <https://iot.mi.com/vela/appcenter/zh/integration/handset-app.html>
   → 下载「三方 App 互联开发 demo」压缩包
   → `interconnect_dev_test_demo/libs/xms-wearable-lib_1.4_release.aar`
2. 或从已提交进开源仓库的副本获取：
   <https://github.com/youshen2/com.bandbbs.ebook-android/blob/HEAD/app/libs/xms-wearable-lib_1.4_release.aar>

> 该 AAR 是小米官方发布物，只是被第三方仓库托管，不属于那仓库的 AGPL 代码。

## 门面对象

`Wearable` 提供五个门面，本项目用到前四个：

| 门面 | 用途 |
|---|---|
| `getNodeApi(ctx)` | 查已连手环 / 判断手环端 App 是否安装 / 拉起手环端 App |
| `getAuthApi(ctx)` | **申请设备授权 —— 这一步决定了应用能否出现在授权列表** |
| `getMessageApi(ctx)` | 收发字节消息（本项目唯一的传输通道） |
| `getServiceApi(ctx)` | 底层服务状态，本项目未用 |

`AuthApi` 的关键方法：

```java
Task<Boolean>          checkPermission(String id, Permission p)
Task<BooleanArray>     checkPermissions(String id, Permission[] ps)
Task<Permission[]>     requestPermission(String id, Permission... ps)  // varargs
```

## 正确的授权顺序

参考实现 `com.bandbbs.ebook-android` 的 `ConnectionHandler`：

```
connect() → auth() → isWearAppInstalled() → launchWearApp() → addListener()
```

其中 `auth()` = `checkPermissions()` 查当前状态 → 未授权的再 `requestPermission()`。
**跳过 `checkPermissions` 直接 `requestPermission` 不会弹出授权页。**

见 `phone/app/src/main/java/com/velamusic/band/BandRepository.kt` 的 `authorize()`。

## 权限声明

官方 AAR 的 `AndroidManifest.xml` 自带定向 `<queries>`：

```xml
<queries>
    <package android:name="com.xiaomi.wearable" />
    <package android:name="com.mi.health" />
</queries>
```

不需要 `QUERY_ALL_PACKAGES`，Gradle 会自动合并。
