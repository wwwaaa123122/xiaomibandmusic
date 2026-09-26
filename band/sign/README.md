# 签名材料

手环端快应用与手机端 Android App 必须**共用同一签名**，
否则 `@system.interconnect` 通道无法建立（官方硬性要求）。

## 目录约定

```
sign/
├── debug/
│   ├── certificate.pem    # 证书
│   └── private.pem        # 私钥
└── release/
    ├── certificate.pem
    └── private.pem
```

## 生成方式

### 方式一：小米官方在线签名工具（推荐）

打开 https://cdn.hybrid.xiaomi.com/aiot-ide/signature-generate-tool/v2/index.html ，
上传你手机端 Android App 的 `.p12` 文件并输入密码，下载生成的
`certificate.pem` 和 `private.pem`。

### 方式二：从已有 JKS 转换

```sh
# 1) jks -> p12
keytool -importkeystore \
  -srckeystore keystore.jks -srcstoretype JKS \
  -destkeystore keystore.p12 -deststoretype PKCS12

# 2) p12 -> pem
openssl pkcs12 -info -in keystore.p12 -nocerts -nodes \
  -out private.pem
openssl pkcs12 -info -in keystore.p12 -clcerts -nokeys \
  -out certificate.pem
```

然后把 `certificate.pem` / `private.pem` 分别放到 `debug/` 和 `release/`。

## 手机端必须同步

手机端 App 的 `applicationId` 必须等于本应用 `manifest.json` 的 `package`：

```
com.velamusic.band
```

并且使用**同一个签名文件**打包。
