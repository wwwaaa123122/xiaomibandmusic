plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.velamusic.band"
    compileSdk = 35

    defaultConfig {
        // 必须与手环端 manifest.json 的 package 完全一致，interconnect 才能握手
        applicationId = "com.velamusic.band"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }

    // ── 签名：小米互联的硬性要求 ──────────────────────────────
    //
    // 小米运动健康在 requestPermission / sendMessage 等每个互联调用前都会做
    // 「指纹校验」：取调用方 APK 的签名证书，算 SHA-1(cert DER)，
    // 与手环端已安装应用的证书指纹比对。不一致直接返回
    // Status.RESULT_SIGNATURE_VERIFY_FAILED，应用**不会**出现在
    // 「设备 → 授权管理」列表里，通道永远建立不起来。
    //
    // 所以 debug 和 release **都必须**用同一个 keystore，
    // 不能用 Android 默认的 androiddebugkey（那跟手环端证书对不上）。
    // 证书与 band/sign/certificate.pem 是同一张，指纹
    // SHA1=7e1cf44e99e7ca52223a81eba07a6c97d721bde6。
    // 见 phone/keystore/README.md。
    signingConfigs {
        create("velamusic") {
            storeFile = rootProject.file("keystore/velamusic.jks")
            storePassword = "velamusic"
            keyAlias = "velamusic"
            keyPassword = "velamusic"
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("velamusic")
        }
        release {
            signingConfig = signingConfigs.getByName("velamusic")
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { viewBinding = true }
}

dependencies {
    // 小米穿戴互联 SDK。随官方 interconnect_dev_test_demo.zip 提供，
    // 放到 app/libs/ 下即可（见 app/libs/README.md）
    implementation(files("libs/xms-wearable-lib.aar"))

    implementation("androidx.core:core-ktx:1.12.0")
    implementation("androidx.appcompat:appcompat:1.6.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.7.0")
    implementation("androidx.documentfile:documentfile:1.0.1")
    implementation("androidx.recyclerview:recyclerview:1.3.2")
    implementation("com.google.code.gson:gson:2.10.1")
}
