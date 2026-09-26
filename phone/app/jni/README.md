# MP3 编码器（可选，但强烈建议）

Android 系统**不带 MP3 编码器**：

- `MediaMuxer` 只编码 AAC / AMR / FLAC（部分版本）；
- `MediaCodec` 有 MP3 解码器但没有 MP3 编码器。

所以要把 m4a / ogg / flac / wma 转成 MP3，必须外接编码器。

> **源码本身是 MP3 时不需要本目录的任何东西** —— `MusicConverter`
> 走直通路径直接复制，零依赖。

## 方案 A：内置 libmp3lame.so（推荐）

### 1. 获取源码

[LAME](https://lame.sourceforge.io/) + [lame_jni](https://github.com/clkouzos/MP3-LAME-Android)：

```sh
git clone https://github.com/clkouzos/MP3-LAME-Android.git
cd MP3-LAME-Android
```

### 2. 用 NDK 交叉编译

```sh
# 需要 Android NDK
export NDK=$HOME/Android/Sdk/ndk/26.1.10909125

$NDK/build-tools/cmake/android-configure \
  -DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-23 \
  -DLAME_BUILD_SHARED_LIBS=ON -DLAME_BUILD_ENCODER=OFF \
  -DLAME_ENABLE_SHARED=OFF ..

cmake --build . -j$(nproc)
```

产物：`libmp3lame.so`

### 3. 放入项目

```sh
for abi in arm64-v8a armeabi-v7a x86_64; do
  mkdir -p app/src/main/jniLibs/$abi
  cp build/$abi/libmp3lame.so app/src/main/jniLibs/$abi/
done
```

### 4. 验证

`LameJniEncoder().isAvailable()` 返回 `true` 即可。

---

## 方案 B：调用系统 ffmpeg / lame 可执行文件

如果你已经在 Termux 里装了 ffmpeg：

```sh
pkg install ffmpeg
```

然后把 `ShellEncoder` 加进 `MainActivity` 的编码器列表：

```kotlin
encoders = listOf(LameJniEncoder(), ShellEncoder(binary = "ffmpeg"))
```

**局限**：普通 App 沙箱拿不到可执行权限，这条路只在 Termux 前后台或
已 root 的设备上有效。所以 `LameJniEncoder` 才是默认实现。

---

## 为什么不做纯 Java MP3 编码器

纯 Java 实现（如 JLayer 的对称物）要么需要 JNI 的 lame core，
要么编码质量显著差于 LAME，要么许可证不允许分发。
**打包 libmp3lame.so 是工业界的标准做法**，也是成本最低的路径。
