#!/bin/sh
# 同时生成「手环端 + 手机端」共用的签名材料。
#
# 小米运动健康用 SHA-1(cert DER) 校验互联调用方：手机端 APK 的签名证书
# 必须与手环端快应用的签名证书完全相同，否则 requestPermission 返回
# RESULT_SIGNATURE_VERIFY_FAILED，应用不会出现在「设备 → 授权管理」列表。
# 所以两边的证书必须一起生成、一起换。
#
# 用法： ./tools/gen-signing-keys.sh
# 依赖： openssl, keytool (JDK)
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

CN="${1:-com.velamusic.band}"
ALIAS="velamusic"
PASS="velamusic"

echo "→ 生成 RSA 2048 密钥"
openssl genrsa -out "$WORK/key.pem" 2048 2>/dev/null

echo "→ 生成自签证书 (CN=$CN, 10 年)"
openssl req -new -x509 -key "$WORK/key.pem" -out "$WORK/certificate.pem" \
  -days 3650 -sha256 \
  -subj "/CN=$CN/OU=VelaMusic/O=Xiaomi Interconnect/C=CN" 2>/dev/null

# aiot-toolkit 期望 PKCS#1 的 "BEGIN RSA PRIVATE KEY"
cp "$WORK/key.pem" "$ROOT/band/sign/private.pem"
cp "$WORK/certificate.pem" "$ROOT/band/sign/certificate.pem"

echo "→ 生成手机端 JKS keystore"
openssl pkcs8 -topk8 -nocrypt -in "$WORK/key.pem" -out "$WORK/key_pkcs8.pem" 2>/dev/null
openssl pkcs12 -export -in "$WORK/certificate.pem" -inkey "$WORK/key_pkcs8.pem" \
  -out "$WORK/key.p12" -name "$ALIAS" -passout pass:"$PASS"
keytool -importkeystore -noprompt \
  -srckeystore "$WORK/key.p12" -srcstoretype PKCS12 -srcstorepass "$PASS" -srcalias "$ALIAS" \
  -destkeystore "$ROOT/phone/keystore/velamusic.jks" -deststoretype JKS \
  -deststorepass "$PASS" -destkeypass "$PASS" 2>/dev/null

echo ""
echo "════════════════════════════════════════════════════"
echo " 新指纹（两端应完全一致）"
echo ""
echo "   SHA1(cert DER) = $(openssl x509 -in "$WORK/certificate.pem" -outform DER | openssl dgst -sha1 -hex | awk '{print $NF}')"
echo ""
echo " 已写入"
echo "   band/sign/private.pem"
echo "   band/sign/certificate.pem"
echo "   phone/keystore/velamusic.jks"
echo ""
echo " 密码: store=$PASS  key=$PASS  alias=$ALIAS"
echo ""
echo " ⚠️  换完钥匙必须把手环端应用重新安装到手环上，"
echo "     指纹是随安装写进小米运动健康的 watch_app_item 表的。"
echo "════════════════════════════════════════════════════"
