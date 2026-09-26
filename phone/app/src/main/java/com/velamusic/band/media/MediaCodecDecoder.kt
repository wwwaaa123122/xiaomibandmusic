package com.velamusic.band.media

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.net.Uri
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer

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
    private var readPos = 0

    override var sampleRate: Int = 0
        private set
    override var channels: Int = 0
        private set
    override var bitDepth: Int = 16
        private set

    init {
        extractor.setDataSource(context, uri, null)
        var found = false
        for (i in 0 until extractor.trackCount) {
            val f = extractor.getTrackFormat(i)
            val m = f.getString(MediaFormat.KEY_MIME)
            if (m != null && m.startsWith("audio/")) {
                extractor.selectTrack(i)
                mime = m
                codec = MediaCodec.createDecoderByType(m).also { c ->
                    c.configure(f, null, null, 0)
                    c.start()
                }
                found = true
                break
            }
        }
        if (!found) throw IllegalArgumentException("该文件没有音频轨道")
    }

    override fun read(buffer: ByteArray): Int {
        if (closed) return -1
        while (staging.size() - readPos < buffer.size) {
            if (!pumpOne()) break
        }
        val available = staging.size() - readPos
        if (available == 0) return -1
        val n = minOf(available, buffer.size)
        val data = staging.toByteArray()
        System.arraycopy(data, readPos, buffer, 0, n)
        readPos += n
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
                val idx = c.dequeueInputBuffer(10_000)
                if (idx >= 0) {
                    val buf = c.getInputBuffer(idx)
                    if (buf != null) {
                        val sz = readSampleToBuffer(buf)
                        // queueInputBuffer 的签名是 (index, offset, size, presentationTimeUs, flags)
                        // —— 第五个参数 flags 不能省，漏掉会被 Kotlin 报 "No value passed for parameter 'p4'"。
                        if (sz >= 0) {
                            val pts: Long = extractor.sampleTime
                            c.queueInputBuffer(idx, 0, sz, pts, 0)
                            // 关键：readSampleData 之后必须 advance，否则下一轮读到同一个 sample，
                            // 输入永不耗尽 —— 解码循环会一直重喂同一帧。
                            extractor.advance()
                            continue
                        } else {
                            inputExhausted = true
                            c.queueInputBuffer(
                                idx, 0, 0, 0L,
                                MediaCodec.BUFFER_FLAG_END_OF_STREAM
                            )
                            continue
                        }
                    }
                }
            }

            // ---- 2. 取输出 ----
            val info = MediaCodec.BufferInfo()
            val outIdx = c.dequeueOutputBuffer(info, 10_000)
            when (outIdx) {
                MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                    // 无参 getOutputFormat() 是「当前输出格式」，带 index 的重载已废弃。
                    val f = c.outputFormat
                    sampleRate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                    channels = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    // 位深由 PcmSource 固定为 16 —— MediaFormat 的 KEY_BIT_DEPTH 只在
                    // API 28+ 且仅对部分解码器有效，不依赖它。
                    if (sampleRate == 0 || channels == 0) return false
                    continue
                }
                MediaCodec.INFO_TRY_AGAIN_LATER -> {
                    if (inputExhausted) return false
                    continue
                }
            }
            if (outIdx < 0) continue

            val outBuf = c.getOutputBuffer(outIdx)
            if (outBuf != null && info.size > 0) {
                val b = ByteArray(info.size)
                outBuf.position(info.offset)
                outBuf.get(b)
                staging.write(b, 0, info.size)
            }
            val eos = (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0
            c.releaseOutputBuffer(outIdx, false)
            if (eos) return false
            return true
        }
        return false
    }

    /** 从 extractor 读一个 sample 到 buf，返回字节数。-1 = 读完。 */
    private fun readSampleToBuffer(buf: ByteBuffer): Int {
        val size = extractor.readSampleData(buf, 0)
        if (size < 0) {
            // 输入耗尽，通知解码器
            inputExhausted = true
            return -1
        }
        return size
    }

    override fun close() {
        if (closed) return
        closed = true
        try { codec?.stop() } catch (_: Exception) {}
        try { codec?.release() } catch (_: Exception) {}
        codec = null
        try { extractor.release() } catch (_: Exception) {}
        staging.reset()
        readPos = 0
    }

    /** 输入容器的 mime，供 UI 展示。 */
    fun inputMime(): String = mime
}
