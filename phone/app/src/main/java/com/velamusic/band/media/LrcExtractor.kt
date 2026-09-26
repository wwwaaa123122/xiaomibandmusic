package com.velamusic.band.media

import android.content.Context
import android.net.Uri
import androidx.documentfile.provider.DocumentFile
import java.io.ByteArrayOutputStream

/**
 * 歌词提取。
 *
 * 三种来源，按可靠性排序：
 *
 *  · SAME_FILE —— 在同目录找同名 .lrc 文件。这是 LRC 的通用约定，
 *                 命中率最高，但 SAF 下必须让用户授权「整个目录」。
 *  · EMBEDDED  —— 从音频文件内嵌标签读（ID3v2 USLT）。
 *                 最省事，用户不需要准备额外文件。但很多音乐库
 *                 （尤其是流媒体缓存）不带歌词，命中率有限。
 *  · NONE      —— 不带歌词。
 *
 * LRC 格式不做任何改写 —— 手环端 lrc.js 自己解析时间戳与 offset，
 * 手机端只负责把原文字节送过去。这样也避免了二次编码引入的标点差异。
 */
object LrcExtractor {

    /** 遍历上限。命中即返回，正常音乐目录远用不到。 */
    private const val MAX_VISITED = 2000

    /** ID3v2 标签只可能出现在文件头部，读前 1MB 足够。 */
    private const val MAX_TAG_BYTES = 1024 * 1024

    enum class Mode { SAME_FILE, EMBEDDED, NONE }

    /**
     * 从内嵌标签读歌词。
     *
     * Android 平台**没有**读内嵌歌词的 API：
     * MediaMetadataRetriever.extractMetadata() 只接受一组固定的 int 键
     * （METADATA_KEY_TITLE / ARTIST / ALBUM ... ），其中并不存在 lyrics 键，
     * MediaStore 也不暴露 USLT 帧。所以这里自己解析 ID3v2。
     *
     * 覆盖 ID3v2.2 (ULT) / v2.3 / v2.4 (USLT)，也就是 MP3。
     * 其它容器（m4a / flac / ogg）返回 null，由调用方退回 SAME_FILE。
     *
     * @return 歌词的 UTF-8 字节；没有则 null
     */
    fun embedded(context: Context, uri: Uri): ByteArray? {
        return try {
            val head = readHead(context, uri) ?: return null
            val lyrics = readId3Lyrics(head) ?: return null
            if (lyrics.isBlank()) null else lyrics.toByteArray(Charsets.UTF_8)
        } catch (e: Exception) {
            null
        }
    }

    /**
     * 在同目录查找同名 .lrc。
     *
     * @param treeUri 用户授权过的文档目录（ACTION_OPEN_DOCUMENT_TREE 结果）
     * @param displayName 音频文件名，如 "晴天.mp3"
     * @return 歌词内容；找不到返回 null
     */
    fun sibling(
        context: Context,
        treeUri: Uri?,
        displayName: String
    ): ByteArray? {
        val tree = treeUri ?: return null
        val root = DocumentFile.fromTreeUri(context, tree) ?: return null
        val wanted = (displayName.substringBeforeLast('.') + ".lrc").lowercase()

        // SAF 下无法由文件 URI 直接推导父目录的 DocumentFile，
        // 所以从授权根开始做有界广度遍历。
        // 深度与文件数都有限制 —— 音乐目录通常很浅，命中就立刻返回。
        val queue = ArrayDeque<DocumentFile>()
        queue.add(root)
        var visited = 0
        while (queue.isNotEmpty() && visited < MAX_VISITED) {
            val d = queue.removeFirst()
            visited++
            val children = d.listFiles()
            for (c in children) {
                if (c.isFile && c.name?.lowercase() == wanted) {
                    return readUtf8(context, c.uri)
                }
                if (c.isDirectory && visited < MAX_VISITED) queue.add(c)
            }
        }
        return null
    }

    /** 按模式取歌词。SAME_FILE 优先，取不到再退回 EMBEDDED。 */
    fun extract(
        context: Context,
        mode: Mode,
        uri: Uri,
        treeUri: Uri?,
        displayName: String
    ): ByteArray? {
        return when (mode) {
            Mode.NONE -> null
            Mode.EMBEDDED -> embedded(context, uri)
            Mode.SAME_FILE ->
                sibling(context, treeUri, displayName)
                    ?: embedded(context, uri)
        }
    }

    // ---------------- 内部实现 ----------------

    /** 读文件头部若干字节，供 ID3v2 解析。 */
    private fun readHead(context: Context, uri: Uri): ByteArray? {
        context.contentResolver.openInputStream(uri).use { ins ->
            if (ins == null) return null
            val bo = ByteArrayOutputStream()
            val buf = ByteArray(16 * 1024)
            while (bo.size() < MAX_TAG_BYTES) {
                val n = ins.read(buf)
                if (n <= 0) break
                bo.write(buf, 0, n)
            }
            return bo.toByteArray()
        }
    }

    /**
     * 从 ID3v2 标签里取 USLT/ULT 帧正文。
     * 只认第一个非空的歌词帧 —— 多语言歌词时取文件里的第一个。
     */
    private fun readId3Lyrics(d: ByteArray): String? {
        if (d.size < 10) return null
        if ((d[0].toInt() and 0xFF) != 0x49 || (d[1].toInt() and 0xFF) != 0x44 ||
            (d[2].toInt() and 0xFF) != 0x33
        ) {
            return null
        }
        val major = d[3].toInt() and 0xFF
        if (major < 2 || major > 4) return null
        val flags = d[5].toInt() and 0xFF

        var p = 10
        // 扩展头（v2.3/v2.4 才有）
        if (flags and 0x40 != 0 && major >= 3) {
            if (p + 4 > d.size) return null
            val ext = if (major == 3) beInt(d, p) else syncSafe(d, p)
            p += if (major == 3) 4 + ext else ext
        }

        val idLen = if (major == 2) 3 else 4
        val hdr = idLen + if (major == 2) 3 else 6
        while (p + hdr <= d.size) {
            val id = String(d, p, idLen, Charsets.ISO_8859_1)
            if (id[0] == '\u0000') break

            val size: Int
            if (major == 2) {
                size = ((d[p + 3].toInt() and 0xFF) shl 16) or
                    ((d[p + 4].toInt() and 0xFF) shl 8) or
                    (d[p + 5].toInt() and 0xFF)
            } else if (major == 3) {
                size = beInt(d, p + 4)
            } else {
                size = syncSafe(d, p + 4)
            }

            val body = p + hdr
            if (size <= 0 || body + size > d.size) break

            if (id == "USLT" || id == "ULT") {
                val s = decodeLyricsFrame(d, body, size)
                if (s != null && s.isNotBlank()) return s
            }
            p = body + size
        }
        return null
    }

    /**
     * USLT 帧正文：1 字节文本编码 + 3 字节语言 + 内容描述符(0 结尾) + 歌词。
     * 描述符的长度取决于编码 —— UTF-16 用双字节 0 结尾。
     */
    private fun decodeLyricsFrame(d: ByteArray, off: Int, len: Int): String? {
        if (len < 4) return null
        val enc = d[off].toInt() and 0xFF
        val end = off + len
        var i = off + 4

        if (enc == 1 || enc == 2) {
            while (i + 1 < end && !(d[i].toInt() == 0 && d[i + 1].toInt() == 0)) i += 2
            i += 2
        } else {
            while (i < end && d[i].toInt() != 0) i++
            i++
        }
        if (i >= end) return null

        val bytes = d.copyOfRange(i, end)
        val text = when (enc) {
            0 -> String(bytes, Charsets.ISO_8859_1)
            1 -> String(bytes, Charsets.UTF_16)
            2 -> String(bytes, Charsets.UTF_16BE)
            3 -> String(bytes, Charsets.UTF_8)
            else -> return null
        }
        return text.trimEnd('\u0000')
    }

    private fun beInt(d: ByteArray, o: Int): Int =
        ((d[o].toInt() and 0xFF) shl 24) or
            ((d[o + 1].toInt() and 0xFF) shl 16) or
            ((d[o + 2].toInt() and 0xFF) shl 8) or
            (d[o + 3].toInt() and 0xFF)

    /** ID3v2.4 的 synchsafe 整数：每字节只用低 7 位。 */
    private fun syncSafe(d: ByteArray, o: Int): Int =
        ((d[o].toInt() and 0x7F) shl 21) or
            ((d[o + 1].toInt() and 0x7F) shl 14) or
            ((d[o + 2].toInt() and 0x7F) shl 7) or
            (d[o + 3].toInt() and 0x7F)

    /** 读 SAF 文档内容为 UTF-8 字节。带 256KB 上限，和手环端一致。 */
    private fun readUtf8(context: Context, uri: Uri): ByteArray? {
        return try {
            val bo = ByteArrayOutputStream()
            context.contentResolver.openInputStream(uri).use { ins ->
                if (ins == null) return null
                ins.copyTo(bo)
            }
            val bytes = bo.toByteArray()
            if (bytes.size > 256 * 1024) null else bytes
        } catch (e: Exception) {
            null
        }
    }
}
