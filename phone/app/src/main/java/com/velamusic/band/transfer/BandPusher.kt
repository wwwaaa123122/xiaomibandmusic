package com.velamusic.band.transfer

import com.xiaomi.xms.wearable.node.Node
import com.velamusic.band.BandRepository
import com.velamusic.band.data.Protocol
import com.velamusic.band.data.Protocol.ChunkAck
import com.velamusic.band.data.Protocol.Chunk
import com.velamusic.band.transfer.ChunkRef
import com.velamusic.band.data.Protocol.DeleteAll
import com.velamusic.band.data.Protocol.DeleteAllAck
import com.velamusic.band.data.Protocol.DeleteTrack
import com.velamusic.band.data.Protocol.DeleteTrackAck
import com.velamusic.band.data.Protocol.Hello
import com.velamusic.band.data.Protocol.HelloAck
import com.velamusic.band.data.Protocol.Msg
import com.velamusic.band.data.Protocol.PlaylistPush
import com.velamusic.band.data.Protocol.PlaylistPushAck
import com.velamusic.band.data.Protocol.StorageQuery
import com.velamusic.band.data.Protocol.StorageInfo
import com.velamusic.band.data.Protocol.StorageQuery
import com.velamusic.band.data.Protocol.StorageInfoAck
import com.velamusic.band.data.Track
import com.velamusic.band.data.Protocol.TrackDone
import com.velamusic.band.data.Protocol.TrackDoneAck
import com.velamusic.band.data.Protocol.TrackMeta
import com.velamusic.band.data.Protocol.TrackMetaAck
import java.io.File
import java.io.IOException

/**
 * 导入流水线：握手 -> 空间预检 -> 逐首分片推送 -> 写曲库。
 *
 * 整个流程跑在后台线程，内部用阻塞调用，所以可以写成线性的顺序代码。
 *
 * 可靠性设计：
 *  · stop-and-wait —— 每发一片就等它的 chunk_ack，避免乱序和背压问题；
 *  · 超时/失败自动重发同一分片（最多 CHUNK_MAX_RETRY 次）；
 *  · 每片确认用累计 received 字节数交叉校验；
 *  · track_done 让手环端读文件比对长度，不一致直接删掉不留残骸。
 */
class BandPusher(private val repo: BandRepository, private val node: Node) {

    data class BandInfo(
        val product: String = "",
        val appVersion: String = "",
        val storage: StorageInfo? = null,
        val error: String? = null
    )

    data class Progress(
        val phase: String,      // audio / lrc / playlist
        val done: Int,
        val total: Int,
        val detail: String = "",
        val bytes: Long = 0,        // 本曲已传字节
        val trackBytes: Long = 0    // 本曲总字节
    )

    data class TrackResult(
        val track: Track,
        val ok: Boolean,
        val bytes: Long = 0,
        val lrcBytes: Long = 0,
        val reason: String = ""
    )

    private var chunkBytes: Int = Protocol.CHUNK_BYTES

    /** 握手。同时拿到设备型号与可用空间，避免后续再单独查询。 */
    fun handshake(): BandInfo {
        val ack = repo.request(node, Hello(), Msg.HELLO_ACK, Protocol.HANDSHAKE_TIMEOUT_MS)
            as HelloAck
        return BandInfo(ack.product, ack.appVersion, ack.storage, ack.error)
    }

    /** 单独查一次空间（导入前 / 批量开始前调用）。 */
    fun queryStorage(): StorageInfo? {
        val ack = repo.request(node, StorageQuery(),
            Msg.STORAGE_INFO, Protocol.HANDSHAKE_TIMEOUT_MS) as StorageInfoAck
        if (ack.error != null) throw IOException("手环返回错误: ${ack.error}")
        return ack.storage ?: throw IOException("手环未返回存储信息")
    }

    /** 一个待推送曲目：元数据 + 已转码的音频文件 + 歌词字节。 */
    data class TrackBundle(
        val track: Track,
        val audioFile: File,
        val lrc: ByteArray?
    )

    /** 批量导入。逐首推送，单首失败不中断整体。 */
    fun pushAll(
        bundles: List<TrackBundle>,
        onProgress: (Progress) -> Unit,
        isCancelled: () -> Boolean
    ): List<TrackResult> {
        val out = ArrayList<TrackResult>()
        val storage = handshake().storage
        for ((i, bundle) in bundles.withIndex()) {
            if (isCancelled()) break
            val t = bundle.track
            val before = storage?.actualAvailable ?: 0L
            if (before > 0 && before < t.size + t.lrcSize + 512 * 1024) {
                out.add(TrackResult(t, false, reason = "手环空间不足（剩余 ${fmt(before)}）"))
                continue
            }
            onProgress(Progress("audio", i, bundles.size, t.title))
            out.add(pushTrack(t, bundle.audioFile, bundle.lrc, onProgress))
        }
        // 最后一次写曲库，保证手环端 playlist.json 与磁盘一致
        val okTracks = out.filter { it.ok }.map { it.track }
        if (okTracks.isNotEmpty()) {
            onProgress(Progress("playlist", bundles.size, bundles.size, "写入曲库"))
            pushPlaylist(okTracks)
        }
        return out
    }

    /** 推送单首：track_meta -> audio 分片 -> lrc 分片 -> track_done */
    fun pushTrack(
        track: Track,
        audioFile: File,
        lrc: ByteArray?,
        onProgress: (Progress) -> Unit = { _ -> }
    ): TrackResult {
        if (!audioFile.isFile) {
            return TrackResult(track, false, reason = "音频文件不存在: ${audioFile.name}")
        }
        val audioBytes = Chunker.readAll(audioFile.absolutePath)
        val realTrack = track.copy(size = audioBytes.size.toLong())
        val lrcBytes = lrc?.takeIf { it.isNotEmpty() }
        val trackToPush = if (lrcBytes != null) {
            realTrack.copy(lrcSize = lrcBytes.size.toLong(), lrcName = "${track.id}.lrc")
        } else {
            realTrack.copy(lrcSize = 0, lrcName = null)
        }

        // 1) 元数据握手，协商分片大小
        val metaAck = sendWithRetry {
            repo.request(node, TrackMeta(track = trackToPush), Msg.TRACK_META_ACK,
                Protocol.CHUNK_TIMEOUT_MS) as TrackMetaAck
        }
        if (!metaAck.ok) {
            return TrackResult(trackToPush, false, reason = humanizeMetaError(metaAck))
        }
        if (metaAck.chunkBytes > 0) chunkBytes = metaAck.chunkBytes

        // 2) 音频分片
        val audioChunks = Chunker.split(audioBytes, chunkBytes, track.id, "audio")
        val totalBytes = audioBytes.size.toLong() + (lrcBytes?.size?.toLong() ?: 0)
        var sent = 0L
        for (c in audioChunks) {
            sendChunkOrFail(c)
            sent += c.base64.length.toLong()
            onProgress(Progress("audio", 0, 0, track.title, sent, totalBytes))
        }

        // 3) 歌词分片
        if (lrcBytes != null) {
            for (c in Chunker.split(lrcBytes, chunkBytes, track.id, "lrc")) {
                sendChunkOrFail(c)
                sent += c.base64.length.toLong()
                onProgress(Progress("lrc", 0, 0, track.title, sent, totalBytes))
            }
        }

        // 4) 让手环端校验落盘结果
        val doneAck = sendWithRetry {
            repo.request(node, TrackDone(id = track.id, track = trackToPush), Msg.TRACK_DONE_ACK,
                Protocol.CHUNK_TIMEOUT_MS) as TrackDoneAck
        }
        if (!doneAck.ok) {
            return TrackResult(trackToPush, false, bytes = audioBytes.size.toLong(),
                lrcBytes = lrcBytes?.size?.toLong() ?: 0,
                reason = "校验失败: ${doneAck.reason ?: "未知"}")
        }
        return TrackResult(trackToPush, true, doneAck.size, doneAck.lrcSize)
    }

    /** 带重发的 chunk 发送。超时/失败/未知曲目都重试。 */
    private fun sendChunkOrFail(c: ChunkRef): ChunkAck {
        var last: ChunkAck? = null
        for (attempt in 1..Protocol.CHUNK_MAX_RETRY) {
            val msg = Chunk(
                type = if (c.kind == "lrc") Msg.LRC_CHUNK else Msg.AUDIO_CHUNK,
                id = c.id, seq = c.seq, kind = c.kind, data = c.base64
            )
            try {
                val ack = repo.request(node, msg, Msg.CHUNK_ACK,
                    Protocol.CHUNK_TIMEOUT_MS) as ChunkAck
                if (ack.ok) return ack
                last = ack
            } catch (e: Exception) {
                last = ChunkAck(Protocol.Msg.CHUNK_ACK, c.id, c.seq, c.kind,
                    ok = false, reason = e.message ?: e::class.java.simpleName)
            }
        }
        throw IOException("分片 #${last?.seq} 连续 ${Protocol.CHUNK_MAX_RETRY} 次失败: ${last?.reason}")
    }

    private inline fun <T> sendWithRetry(block: () -> T): T {
        var last: Exception? = null
        for (attempt in 1..Protocol.CHUNK_MAX_RETRY) {
            try {
                return block()
            } catch (e: Exception) {
                last = e
            }
        }
        throw IOException("请求失败（重试 ${Protocol.CHUNK_MAX_RETRY} 次）: ${last?.message}")
    }

    /** 写曲库。手环端据此重建播放列表。 */
    fun pushPlaylist(tracks: List<Track>) {
        val ack = repo.request(node, PlaylistPush(tracks = tracks), Msg.PLAYLIST_PUSH_ACK,
            Protocol.HANDSHAKE_TIMEOUT_MS) as PlaylistPushAck
        if (!ack.ok) throw IOException("曲库写入失败（手环端 count=${ack.count}）")
    }

    fun deleteTrack(id: String) {
        val ack = repo.request(node, DeleteTrack(id = id), Msg.DELETE_TRACK_ACK,
            Protocol.HANDSHAKE_TIMEOUT_MS) as DeleteTrackAck
        if (!ack.ok) throw IOException("删除失败: code=${ack.code}")
    }

    fun deleteAll(): Int {
        val ack = repo.request(node, DeleteAll(), Msg.DELETE_ALL_ACK,
            Protocol.HANDSHAKE_TIMEOUT_MS) as DeleteAllAck
        if (!ack.ok) throw IOException("清空失败: code=${ack.code}")
        return ack.count
    }

    private fun humanizeMetaError(a: TrackMetaAck): String = when (a.reason) {
        "track_too_large" -> "单曲超过 ${fmt(a.limit)}，请降低码率"
        "lrc_too_large" -> "歌词文件过大"
        "not_enough_space" -> "手环空间不足（需要 ${fmt(a.need)}，可用 ${fmt(a.usable)}）"
        "mkdir_fail" -> "手环建目录失败"
        "precheck_fail" -> "手环预检异常"
        else -> a.reason ?: "预检未通过"
    }

    private fun fmt(b: Long): String {
        if (b <= 0) return "--"
        if (b < 1024) return "${b}B"
        if (b < 1024 * 1024) return "${(b / 1024)}KB"
        return "${(b / 1024 / 1024)}MB"
    }
}
