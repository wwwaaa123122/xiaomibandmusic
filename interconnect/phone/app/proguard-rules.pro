# Gson 反射保留：协议消息类全部带字段，不要被混淆掉
-keep class com.velamusic.band.data.** { *; }
-keepclassmembers class com.velamusic.band.data.** { *; }

# 小米穿戴 SDK 通过系统服务反射调用，整包保留
-keep class com.xiaomi.xms.wearable.** { *; }
-dontwarn com.xiaomi.xms.wearable.**

-keep class com.xiaomi.wearable.** { *; }
-dontwarn com.xiaomi.wearable.**

# LAME JNI（若使用内置 native MP3 编码器）
-keepclasseswithmembernames class * { native <methods>; }
