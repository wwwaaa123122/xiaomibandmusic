package com.velamusic.band

import android.app.Application
import java.io.File

/**
 * 全局初始化。
 *
 * 小米穿戴 SDK 不需要自定义 Application（官方 demo 就是空 Application），
 * 这里只为转码过程准备一个可清理的临时目录。
 */
class VelaMusicApp : Application() {
    override fun onCreate() {
        super.onCreate()
        tempDir = File(cacheDir, "velamusic/tmp").apply {
            if (!exists()) mkdirs()
        }
    }

    companion object {
        lateinit var tempDir: File
            private set
    }
}
