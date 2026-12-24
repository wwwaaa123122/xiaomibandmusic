# 手机端签名 keystore

`velamusic.jks` —— 手机端 APK 的签名文件。

## 为什么必须用这个，不能用默认 debug key

小米运动健康在**每一个**互联调用前都做一次指纹校验。反编译
`com.mi.health` 里的互联服务（`WearableXmsService`）可以看到：

```java
// 取调用方 APK 的签名证书，算 SHA-1
Signature[] s = pm.getPackageInfo(callingPackage, 64).signatures;
byte[] cur = MessageDigest.getInstance("SHA1").digest(s[0].toByteArray());

// 与手环端已安装应用的证书指纹比对
WatchAppItemEntity db = repo.getWatchApp(callingPackage, deviceId);
if (db == null)                 return -2;   // → RESULT_PACKAGE_NOT_INSTALLED
if (Arrays.equals(db.fingerprint, cur)) return 1;   // ✅ 通过
return -1;                        // → RESULT_SIGNATURE_VERIFY_FAILED
```

结论：**手机端 APK 的签名证书必须和手环端快应用的签名证书是同一张**。
对不上，`requestPermission` 直接被拒，应用根本不会出现在
小米运动健康 → 设备 → 授权管理 的列表里 —— 不是没注册事件，
是注册请求被指纹校验挡在了门外。

Android 默认的 `androiddebugkey` 跟手环端证书无关，所以**必须**显式指定 keystore。
这也是为什么 `buildTypes.debug` 也绑定了 `velamusic` 而不是用默认值。

## 当前指纹

```
SHA1(cert DER) = 7e1cf44e99e7ca52223a81eba07a6c97d721bde6
```

对应 `band/sign/certificate.pem`，两端共用。

## keystore 参数

| 项 | 值 |
|---|---|
| 文件 | `phone/keystore/velamusic.jks` |
| 格式 | JKS |
| 别名 | `velamusic` |
| store 密码 | `velamusic` |
| key 密码 | `velamusic` |

## 这是不是安全问题

**不算。** 这个 key 不是 Play 商店发布密钥，也不含任何能访问小米服务的凭据。
小米那边校验的是「手机端证书 == 手环端证书」这个**配对关系**，
并不是拿你的证书去查什么白名单。

拿到这个 key 的人能做的最多是构建一个能冒充你手环端应用的 APK ——
但那还要求他能把对应的快应用装到你的手环上，实际不可利用。

如果想彻底避免私钥进公开仓库，可以改用 GitHub Secrets：

1. 删掉 `phone/keystore/velamusic.jks` 和 `.gitignore` 里的三行 `!` 例外
2. 在 Settings → Secrets 配置 keystore（base64）
3. CI 里解包后再跑 gradle

代价是构建不再开箱即用。当前选择是「能跑」优先。

## 换密钥

换钥匙必须**两端一起换**，而且换完要把手环端应用**重新安装到手环上**
（`watch_app_item` 表里的指纹是随安装写入的）。

```sh
./tools/gen-signing-keys.sh
```

脚本会同时重建 `band/sign/*.pem` 和 `phone/keystore/velamusic.jks`，
并打印新的 SHA-1 供核对。
