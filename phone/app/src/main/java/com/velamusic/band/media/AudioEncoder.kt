package com.velamusic.band.media

import java.io.OutputStream

/**
 * MP3 编码器 SPI。
 *
 * Android 没有内置的 MP3 编码器（MediaMuxer 只编码 AAC），
 * 所以 MP3 编码必须外接。提供两种实现：
 *
 *  · [LameJniEncoder]  —— 内置 native 库，推荐。
 *  · [ShellEncoder]    —— 调用设备上的 ffmpeg / lame 可执行文件，
 *                        适合已安装 Termux 或 ffmpeg 套壳的用户。
 *
 * 如果源码本身就是 MP3，走 MusicConverter 的直通路径，完全不需要编码器。
 */
interface AudioEncoder {
    val name: String

    fun isAvailable(): Boolean

    /**
     * 把 [pcm] 编码为 MP3 写入 [out]。
     * @return 是否成功
     */
    fun encode(pcm: PcmSource, out: OutputStream, bitRateKbps: Int = 128): Boolean
}
