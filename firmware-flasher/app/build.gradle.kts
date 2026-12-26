import org.gradle.api.tasks.Sync

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val firmwareDir = rootProject.file("../firmware")
val generatedAssetsDir = layout.buildDirectory.dir("generated/firmwareAssets")

val syncFirmwareAssets by tasks.registering(Sync::class) {
    description = "Sync the two firmware images from ../firmware into APK assets (removes stale images)"
    from(firmwareDir) {
        include(
            "vela_ap_3.1.190_btfix_flash.bin",
            "vela_ap_3.1.190_stock.bin"
        )
    }
    into(generatedAssetsDir)
}

android {
    namespace = "com.velamusic.flasher"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.velamusic.flasher"
        minSdk = 24
        targetSdk = 34
        versionCode = 3
        versionName = "1.2.0"
    }

    sourceSets["main"].assets.srcDir(generatedAssetsDir)

    buildTypes {
        debug {
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

tasks.named("preBuild") {
    dependsOn(syncFirmwareAssets)
}
