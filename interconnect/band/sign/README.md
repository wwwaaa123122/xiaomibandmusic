# 手环端签名材料

**`private.pem` + `certificate.pem` 已在仓库里，直接可用。**
用 aiot-toolkit 打包时会自动找到它们，不需要额外操作。

## 为什么两端必须共用同一签名

小米运动健康在**每一个**互联调用前做指纹校验（反编译
`com.mi.health` 的 `WearableXmsService` 可见）：

```java
Signature[] s = pm.getPackageInfo(callingPackage, 64).signatures;
byte[] cur = MessageDigest.getInstance("SHA1").digest(s[0].toByteArray());

WatchAppItemEntity db = repo.getWatchApp(callingPackage, deviceId);
if (db == null)                  return -2;   // RESULT_PACKAGE_NOT_INSTALLED
if (Arrays.equals(db.fingerprint, cur)) return 1;   // ✅
return -1;                          // RESULT_SIGNATURE_VERIFY_FAILED
```

- `db.fingerprint` 是**手环端已安装应用**的证书 SHA-1（安装时写入）
- `cur` 是**手机端调用方 APK** 的证书 SHA-1

两边必须相等，否则 `requestPermission` 直接返回失败 —— 应用根本不会
出现在「设备 → 授权管理」列表里。这不是「没注册事件」，是注册请求被
指纹校验拦在了门外。

## 当前指纹（两端一致）

```
SHA1(cert DER) = 7e1cf44e99e7ca52223a81eba07a6c97d721bde6
```

## 目录约定

aiot-toolkit 的 `SignUtil.getProjectSignConfig()` 按这个顺序找证书：

| 模式 | 查找顺序 |
|---|---|
| `aiot build` (dev) | `sign/debug/` → `sign/` → 工具链内置默认证书 |
| `aiot release` | `sign/release/` → `sign/` |

我们把文件直接放在 `sign/` 根下，所以 **dev 和 release 都会用到**。

- `private.pem` 需要是 PKCS#1 格式（`-----BEGIN RSA PRIVATE KEY-----`）
- 不要放 `sign/debug/` 或 `sign/release/`，否则 dev/release 行为不一致

## 手机端

手机端必须满足：

1. `applicationId` == 本应用 `manifest.json` 的 `package` == `com.velamusic.band`
2. 用同一张证书签名 → 见 `phone/keystore/velamusic.jks`

## 换密钥

```sh
./tools/gen-signing-keys.sh
```

两端一起重建。**换完必须把手环端应用重新安装到手环上** ——
指纹是随安装写进小米运动健康的 `watch_app_item` 表的，
旧的指纹不会自动失效。
