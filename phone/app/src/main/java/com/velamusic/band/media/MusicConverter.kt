package com.velamusic.band.media

import android.content.Context
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import java.io.File
import java.io.FileOutputStream
import java.io.IOException

/**
 * 手机端音频格式适配。
 *
 * 两条路径：
 *
 *  1) 直通 —— 源文件本身是 MP3，直接复制。零损失、零依赖、零耗时。
 *     这是绝大多数情况：国内主流音乐库几乎都是 MP3。
 *
 *  2) 转码 —— 非 MP3（m4a/ogg/flac/wma/aac...）：
 *     MediaCodec 解码成 PCM -> AudioEncoder 编码成 MP3。
 *
 * 为什么目标是 MP3 而不是 AAC/WAV：
 *  · WAV 是无损 PCM，体积是 MP3 的 6-10 倍，手环 256MB 装不下几首歌；
 *  · AAC 需要 ADTS 头才能被裸文件解码器识别，openvela 各固件支持不一致；
 *  · MP3 在 NuttX/openvela 音频栈里是历史最久、兼容性最好的格式。
 */
object MusicConverter {

    data class Result(
        val audioFile: File,
        val title: String,
        val artist: String,
        val album: String,
        val durationMs: Long,
        val converted: Boolean
    )

    private const val DEFAULT_BITRATE = 128  // kbps。128k/44.1kHz 是手环场景的性价比甜点

    /**
     * @return 转码结果，音频文件已写到 [outDir]
     * @throws IOException 转码失败或编码器不可用
     */
    fun convert(
        context: Context,
        uri: Uri,
        outDir: File,
        id: String,
        bitRateKbps: Int = DEFAULT_BITRATE,
        encoder: AudioEncoder? = null,
        onProgress: (Float) -> Unit = { _ -> }
    ): Result {
        outDir.mkdirs()
        val dest = File(outDir, "$id.mp3")
        val meta = readMeta(context, uri)
        val mime = meta.mime

        if (isMp3(mime, meta.name)) {
            copyFile(context, uri, dest)
            return Result(dest, meta.title, meta.artist, meta.album, meta.durationMs, false)
        }

        // ---- 非 MP3：解码 + 编码 ----
        val enc = encoder
        if (enc == null || !enc.isAvailable()) {
            throw IOException(
                "该格式需要转码（$mime），但未配置可用的 MP3 编码器。\n" +
                "方案一：把歌曲在电脑上先转成 MP3 再导入；\n" +
                "方案二：为 App 提供 libmp3lame.so（见 app/jni/README.md）。"
            )
        }

        var src: PcmSource? = null
        try {
            src = MediaCodecDecoder(context, uri)
            FileOutputStream(dest).use { out ->
                if (!enc.encode(src, out, bitRateKbps)) {
                    dest.delete()
                    throw IOException("MP3 编码失败（编码器：${enc.name}）")
                }
            }
            onProgress(1f)
        } finally {
            src?.close()
        }
        return Result(dest, meta.title, meta.artist, meta.album, meta.durationMs, true)
    }

    private fun isMp3(mime: String, name: String): Boolean {
        if (mime == "audio/mpeg") return true
        val n = name.lowercase()
        return n.endsWith(".mp3")
    }

    /** 从 content URI 读元数据：文件名、mime、时长、标签。 */
    private fun readMeta(context: Context, uri: Uri): Meta {
        var mime = ""
        var name = ""
        var size = 0L

        context.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                mime = context.contentResolver.getType(uri) ?: ""
                name = idx(c, OpenableColumns.DISPLAY_NAME)?.let { c.getString(it) } ?: ""
                val sz = idx(c, OpenableColumns.SIZE)
                if (sz != null && !c.isNull(sz)) size = c.getLong(sz)
            }
        }

        var title = name.substringBeforeLast('.').ifEmpty { "未知曲目" }
        var artist = ""
        var album = ""
        var durationMs = 0L

        // MediaMetadataRetriever 能同时给 ID3 标签和时长
        try {
            {
                val r = MediaMetadataRetriever()
                try {
                    r.setDataSource(context, uri)
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_TITLE)?.let { if (it.isNotBlank()) title = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ARTIST)?.let { if (it.isNotBlank()) artist = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ALBUM)?.let { if (it.isNotBlank()) album = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLong()?.let { durationMs = it }
                    if (mime.isEmpty()) r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE)?.let { mime = it }
                } finally {
                    r.release()
                } else {
                MediaMetadataRetriever().use { r ->
                    r.setDataSource(context, uri)
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_TITLE)?.let { if (it.isNotBlank()) title = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ARTIST)?.let { if (it.isNotBlank()) artist = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ALBUM)?.let { if (it.isNotBlank()) album = it }
                    r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLong()?.let { durationMs = it }
                }
            }
        } catch (_: Exception) {
            // 取不到标签不致命，用文件名兜底
        }

        // 时长取不到就退回到 MediaExtractor
        if (durationMs <= 0) {
            durationMs = probeDuration(uri) {
                val ex = MediaExtractor()
                ex.setDataSource(context, uri, null)
                var best = 0L
                for (i in 0 until ex.trackCount) {
                    val f = ex.getTrackFormat(i)
                    if (f.getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true) {
                        f.getLong(MediaFormat.KEY_DURATION)?.let { best = maxOf(best, it / 1000) }
                        if (mime.isEmpty()) f.getString(MediaFormat.KEY_MIME)?.let { mime = it }
                    }
                }
                ex.release()
                best
            }
        }

        return Meta(mime, name, size, title, artist, album, durationMs)
    }

    private fun idx(c: android.database.Cursor, col: String): Int? =
        try { c.getColumnIndex(col) } catch (_: Exception) { -1 }.let { if (it < 0) null else it }

    private inline fun probeDuration(uri: Uri, block: () -> Long): Long =
        try { block() } catch (_: Exception) { 0L }

    private fun copyFile(context: Context, uri: Uri, dest: File) {
        context.contentResolver.openInputStream(uri).use { inp ->
            if (inp == null) throw IOException("无法打开源文件")
            FileOutputStream(dest).use { inp.copyTo(it) }
        }
    }

    private data class Meta(
        val mime: String, val name: String, val size: Long,
        val title: String, val artist: String, val album: String,
        val durationMs: Long
    )
}
