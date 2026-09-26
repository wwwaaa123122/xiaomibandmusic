package com.velamusic.band.media

import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.io.File
import java.io.OutputStream
import java.util.concurrent.TimeUnit

/**
 * 调用设备上的 ffmpeg / lame 可执行文件做 MP3 编码。
 *
 * 适合两种场景：
 *  · 用户在 Termux 里装过 ffmpeg；
 *  · 用户装了带 ffmpeg 二进制的第三方套壳应用。
 *
 * 局限：
 *  · 需要可执行权限，普通 App 沙箱内拿不到；
 *  · 因此这条路只作为「兜底 + 有能力的用户」选项，
 *    默认实现仍应是 LameJniEncoder。
 *
 * 使用方式：把 ffmpeg 或 lame 放到 app 可执行目录，并保证有 x 权限。
 */
class ShellEncoder(
    private val binary: String = "ffmpeg",
    private val workDir: File? = null
) : AudioEncoder {

    override val name = "外部 $binary"

    override fun isAvailable(): Boolean {
        return try {
            val p = Runtime.getRuntime().exec(arrayOf(binary, "-version"))
            p.waitFor(5, TimeUnit.SECONDS)
            p.exitValue() == 0
        } catch (e: Exception) {
            false
        }
    }

    override fun encode(pcm: PcmSource, out: OutputStream, bitRateKbps: Int): Boolean {
        if (!isAvailable()) return false

        // 先把 PCM 落盘成裸 WAV，ffmpeg 认这个格式最稳
        val tmpDir = workDir ?: File(System.getProperty("java.io.tmpdir"), "velamusic")
        tmpDir.mkdirs()
        val wav = File(tmpDir, "input.wav")
        val mp3 = File(tmpDir, "output.mp3")

        try {
            wav.writeBytes(buildWav(pcm))
            val proc = Runtime.getRuntime().exec(
                arrayOf(
                    binary, "-y",
                    "-f", "wav", "-i", wav.absolutePath,
                    "-b:a", "${bitRateKbps}k",
                    mp3.absolutePath
                )
            )
            if (!proc.waitFor(10 * 60, TimeUnit.SECONDS)) {
                proc.destroyForcibly()
                return false
            }
            if (proc.exitValue() != 0 || !mp3.isFile) return false

            mp3.inputStream().use { it.copyTo(out) }
            return true
        } catch (e: Exception) {
            System.err.println("ShellEncoder 失败: ${e.message}")
            return false
        } finally {
            wav.delete()
            mp3.delete()
        }
    }

    /** 把 PCM 流写成带 RIFF/WAVE 头的文件，供 ffmpeg 识别。 */
    private fun buildWav(pcm: PcmSource): ByteArray {
        val channels = pcm.channels.toByte()
        val rate = pcm.sampleRate
        val bytesPerSample = (pcm.bitDepth / 8).toByte()
        val blockAlign = (channels * bytesPerSample).toByte()

        val body = ByteArrayOutputStream()
        val buf = ByteArray(32 * 1024)
        while (true) {
            val n = pcm.read(buf)
            if (n <= 0) break
            body.write(buf, 0, n)
        }
        val dataSize = body.size().toLong()

        val header = ByteArrayOutputStream()
        val o = DataOutputStream(header)   // 大端序，符合 WAV 规范
        o.writeBytes("RIFF"); o.writeInt((36 + dataSize).toInt())
        o.writeBytes("WAVE"); o.writeBytes("fmt ")
        o.writeInt(16)          // fmt chunk size
        o.writeShort(1)         // 编码格式：1 = PCM
        o.writeShort(channels)
        o.writeInt(rate)
        o.writeInt(rate * channels * bytesPerSample)   // 字节率
        o.writeShort(blockAlign)
        o.writeShort(pcm.bitDepth)
        o.writeBytes("data"); o.writeInt(dataSize.toInt())

        return header.toByteArray() + body.toByteArray()
    }
}
