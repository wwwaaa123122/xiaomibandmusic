package com.velamusic.band.media

import android.content.Context
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import androidx.documentfile.provider.DocumentFile
import java.io.ByteArrayOutputStream

/**
 * 歌词提取。
 *
 * 三种来源，按可靠性排序：
 *
 *  · EMBEDDED  —— 从音频文件内嵌标签读（ID3 USLT/COMM）。
 *                 最省事，用户不需要准备额外文件。但很多音乐库
 *                 （尤其是流媒体缓存）不带歌词，命中率有限。
 *  · SAME_FILE —— 在同目录找同名 .lrc 文件。这是 LRC 的通用约定，
 *                 命中率最高，但 SAF 下必须让用户授权「整个目录」。
 *  · NONE      —— 不带歌词。
 *
 * LRC 格式不做任何改写 —— 手环端 lrc.js 自己解析时间戳与 offset，
 * 手机端只负责把原文字节送过去。这样也避免了二次编码引入的标点差异。
 */
object LrcExtractor {

    /** 遍历上限。命中即返回，正常音乐目录远用不到。 */
    private const val MAX_VISITED = 2000

    enum class Mode { SAME_FILE, EMBEDDED, NONE }

    /** 从内嵌标签读歌词。需要 API 26+，低版本直接返回 null。 */
    fun embedded(context: Context, uri: Uri): ByteArray? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return null
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                MediaMetadataRetriever(context, uri).use { r ->
                    val text = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_LYRICS)
                    if (text != null && text.trim().isNotEmpty()) text.toByteArray(Charsets.UTF_8)
                    else null
                }
            } else {
                MediaMetadataRetriever().use { r ->
                    r.setDataSource(context, uri)
                    val text = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_LYRICS)
                    if (text != null && text.trim().isNotEmpty()) text.toByteArray(Charsets.UTF_8)
                    else null
                }
            }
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
            val children = d.listFiles() ?: continue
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
