package com.velamusic.band.media

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.net.Uri
import java.io.ByteArrayOutputStream
import java.io.DataInputStream

/**
 * 用系统 MediaCodec 把任意音频容器解码成 16bit PCM。
 *
 * 输入容器格式不限（m4a/aac/ogg/flac/wma/mp3...），只要 MediaExtractor
 * 能识别，MediaCodec 就有对应解码器。这样手机端的「格式适配」问题
 * 收敛为系统解码器的覆盖面，而不是我们自己写解码器。
 *
 * 产出的 PCM 再交给 AudioEncoder 编成 MP3 ——
 * 因为手环端 openvela 的音频驱动只保证 MP3/WAV，AAC 支持因设备而异。
 */
class MediaCodecDecoder(context: Context, uri: Uri) : PcmSource {

    private val extractor = MediaExtractor()
    private var codec: MediaCodec? = null
    private var mime = ""
    private var inputExhausted = false
    private var closed = false

    // 预解码缓冲：MediaCodec 输出是离散的，聚合成连续可读的字节流
    private val staging = ByteArrayOutputStream()
    private val reader = DataInputStream(staging)

    override var sampleRate: Int = 0
        private set
    override var channels: Int = 0
        private set
    override var bitDepth: Int = 16
        private set

    init {
        extractor.setDataSource(context, uri, null)
        for (i in 0 until extractor.trackCount) {
            val f = extractor.getTrackFormat(i)
            val m = f.getString(MediaFormat.KEY_MIME)
            if (m != null && m.startsWith("audio/")) {
                extractor.selectTrack(i)
                mime = m
                val fmt = MediaFormat.obtain()
                fmt.setFromFormat(f)
                codec = MediaCodec.createDecoderByType(m).also { it.configure(fmt, null, null, 0) }
                fmt.release()
                codec?.start()
                return
            }
        }
        throw IllegalArgumentException("该文件没有音频轨道")
    }

    override fun read(buffer: ByteArray): Int {
        if (closed) return -1
        while (staging.size() < buffer.size) {
            if (!pumpOne()) break
        }
        if (staging.size() == 0) return -1
        val n = minOf(staging.size(), buffer.size)
        reader.readFully(buffer, 0, n)
        return n
    }

    /**
     * 从解码器泵一帧输出进 staging。
     * @return true = 取到数据；false = 输入已耗尽且无更多输出
     */
    private fun pumpOne(): Boolean {
        val c = codec ?: return false
        // 有限重试，防止解码器异常时死循环
        for (spin in 0 until 4096) {
            // ---- 1. 喂输入 ----
            if (!inputExhausted) {
                val size = extractor.readSampleData()
                if (size >= 0) {
                    val idx = c.dequeueInputBuffer(10_000)
                    if (idx >= 0) {
                        val buf = c.getInputBuffer(idx)
                        if (buf == null || size > buf.remaining()) return false
                        buf.put(extractor.sampleData, 0, size)
                        c.queueInputBuffer(idx, 0, size, extractor.sampleTime)
                        continue
                    }
                } else {
                    // 输入读完：补一个空 buffer 作为 end-of-stream
                    inputExhausted = true
                    val idx = c.dequeueInputBuffer(10_000)
                    if (idx >= 0) {
                        c.queueInputBuffer(idx, 0, 0, 0)
                        continue
                    }
                }
            }

            // ---- 2. 取输出 ----
            val info = MediaCodec.BufferInfo()
            when (val idx = c.dequeueOutputBuffer(info, 10_000)) {
                MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                    val f = c.getOutputFormat(0)
                    sampleRate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                    channels = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    // getIntegerOrNull 需要 API 28，minSdk 23 下用 containsKey 兜底
                    if (f.containsKey(MediaFormat.KEY_BITS_PER_SAMPLE)) {
                        bitDepth = f.getInteger(MediaFormat.KEY_BITS_PER_SAMPLE)
                    }
                    if (sampleRate == 0 || channels == 0) return false
                    continue
                }
                MediaCodec.INFO_TRY_AGAIN_LATER -> {
                    if (inputExhausted) return false   // EOS 之后没输出 = 结束
                    continue
                }
            }
            if (idx < 0) continue

            val buf = c.getOutputBuffer(idx)
                ?: run { c.releaseOutputBuffer(idx, false); continue }
            if (info.size > 0 && info.offset + info.size <= buf.limit()) {
                val b = ByteArray(info.size)
                buf.position(info.offset)
                buf.get(b)
                buf.position(info.offset + info.size)
                staging.write(b, 0, info.size)
                c.releaseOutputBuffer(idx, false)
                return true
            }
            c.releaseOutputBuffer(idx, false)
        }
        return false
    }

    override fun close() {
        if (closed) return
        closed = true
        try { codec?.stop() } catch (_: Exception) {}
        try { codec?.release() } catch (_: Exception) {}
        codec = null
        try { extractor.release() } catch (_: Exception) {}
        staging.reset()
    }

    /** 输入容器的 mime，供 UI 展示。 */
    fun inputMime(): String = mime
}
