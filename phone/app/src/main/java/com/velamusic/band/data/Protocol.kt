package com.velamusic.band.data

import com.google.gson.Gson
import com.google.gson.JsonSyntaxException

/**
 * 手机 <-> 手环 传输协议 v1。
 *
 * 每一帧都是一条 JSON 对象，UTF-8 编码后经
 * xms-wearable-lib 的 MessageApi.sendMessage(nodeId, ByteArray) 发送。
 *
 * 与手环端 band/src/common/utils/importer.js 的消息处理器一一对应，
 * 字段名、大小写、可选性都必须严格一致 —— 两侧任何一处改名都会静默失败。
 */
object Protocol {
    const val APP_NAME = "velamusic"
    const val PROTOCOL_VERSION = 1
    const val APP_VERSION = "1.0.0"

    // 与手环端 Config.CHUNK_BYTES 保持一致
    const val CHUNK_BYTES = 8192
    // 单分片确认超时 / 重试次数。蓝牙互联链路延迟较大，给足余量。
    const val CHUNK_TIMEOUT_MS = 8_000L
    const val CHUNK_MAX_RETRY = 3
    const val HANDSHAKE_TIMEOUT_MS = 15_000L

    // 与手环端 Config 中的上限一致，手机端先拦一道，避免白跑传输
    const val MAX_TRACK_SIZE = 10L * 1024 * 1024
    const val MAX_LYRIC_SIZE = 256L * 1024
    const val MAX_TRACKS = 40
    const val LOW_STORAGE_BYTES = 2L * 1024 * 1024

    private val gson = Gson()

    // ---------------- 帧类型 ----------------
    object Msg {
        const val HELLO = "hello"
        const val HELLO_ACK = "hello_ack"
        const val STORAGE_QUERY = "storage_query"
        const val STORAGE_INFO = "storage_info"
        const val TRACK_META = "track_meta"
        const val TRACK_META_ACK = "track_meta_ack"
        const val AUDIO_CHUNK = "audio_chunk"
        const val LRC_CHUNK = "lrc_chunk"
        const val CHUNK_ACK = "chunk_ack"
        const val TRACK_DONE = "track_done"
        const val TRACK_DONE_ACK = "track_done_ack"
        const val PLAYLIST_PUSH = "playlist_push"
        const val PLAYLIST_PUSH_ACK = "playlist_push_ack"
        const val DELETE_TRACK = "delete_track"
        const val DELETE_TRACK_ACK = "delete_track_ack"
        const val DELETE_ALL = "delete_all"
        const val DELETE_ALL_ACK = "delete_all_ack"
        const val PING = "ping"
        const val PONG = "pong"
        const val LOG = "log"
    }

    // ---------------- 出向帧（手机 -> 手环）----------------

    /** 握手。手环回 hello_ack，带上设备型号与可用空间。 */
    data class Hello(
        val type: String = Msg.HELLO,
        val app: String = APP_NAME,
        val version: Int = PROTOCOL_VERSION,
        val appVersion: String = APP_VERSION
    )

    data class StorageQuery(val type: String = Msg.STORAGE_QUERY)

    data class TrackMeta(
        val type: String = Msg.TRACK_META,
        val track: Track
    )

    /** kind = "audio" | "lrc"；data 为 base64 字符串。 */
    data class Chunk(
        val type: String,
        val id: String,
        val seq: Int,
        val kind: String,
        val data: String
    )

    data class TrackDone(
        val type: String = Msg.TRACK_DONE,
        val id: String,
        val track: Track
    )

    data class PlaylistPush(
        val type: String = Msg.PLAYLIST_PUSH,
        val tracks: List<Track>
    )

    data class DeleteTrack(val type: String = Msg.DELETE_TRACK, val id: String)

    data class DeleteAll(val type: String = Msg.DELETE_ALL)

    data class Ping(val type: String = Msg.PING, val ts: Long)

    // ---------------- 入向帧（手环 -> 手机）----------------

    data class StorageInfo(
        val totalStorage: Long = 0,
        val actualAvailable: Long = 0,
        val usedStorage: Long = 0,
        val reservedStorage: Long = 0
    )

    data class HelloAck(
        val type: String = "",
        val protocol: Int = 0,
        val appVersion: String = "",
        val product: String = "",
        val storage: StorageInfo? = null,
        val error: String? = null
    )

    data class StorageInfoAck(
        val type: String = "",
        val storage: StorageInfo? = null,
        val product: String? = null,
        val error: String? = null
    )

    data class TrackMetaAck(
        val type: String = "",
        val id: String = "",
        val ok: Boolean = false,
        val chunkBytes: Int = 0,
        val reason: String? = null,
        val need: Long = 0,
        val usable: Long = 0,
        val limit: Long = 0,
        val storage: StorageInfo? = null
    )

    data class ChunkAck(
        val type: String = "",
        val id: String = "",
        val seq: Int = 0,
        val kind: String = "",
        val ok: Boolean = false,
        val received: Long = 0,
        val reason: String? = null
    )

    data class TrackDoneAck(
        val type: String = "",
        val id: String = "",
        val ok: Boolean = false,
        val size: Long = 0,
        val lrcSize: Long = 0,
        val expect: Long = 0,
        val reason: String? = null
    )

    data class PlaylistPushAck(
        val type: String = "",
        val ok: Boolean = false,
        val count: Int = 0
    )

    data class DeleteTrackAck(
        val type: String = "",
        val id: String = "",
        val ok: Boolean = false,
        val count: Int = 0,
        val code: Int = 0
    )

    data class DeleteAllAck(
        val type: String = "",
        val ok: Boolean = false,
        val count: Int = 0,
        val code: Int = 0
    )

    data class Pong(val type: String = "", val ts: Long = 0, val serverTs: Long = 0)

    // ---------------- 编解码 ----------------

    fun encode(msg: Any): ByteArray = gson.toJson(msg).toByteArray(Charsets.UTF_8)

    /** 按 type 字段分发解码。未知类型返回 null，调用方忽略即可。 */
    fun decode(bytes: ByteArray): Any? {
        val json = String(bytes, Charsets.UTF_8)
        return try {
            when (gson.fromJson(json, MsgInfo::class.java).type) {
                Msg.HELLO_ACK -> gson.fromJson(json, HelloAck::class.java)
                Msg.STORAGE_INFO -> gson.fromJson(json, StorageInfoAck::class.java)
                Msg.TRACK_META_ACK -> gson.fromJson(json, TrackMetaAck::class.java)
                Msg.CHUNK_ACK -> gson.fromJson(json, ChunkAck::class.java)
                Msg.TRACK_DONE_ACK -> gson.fromJson(json, TrackDoneAck::class.java)
                Msg.PLAYLIST_PUSH_ACK -> gson.fromJson(json, PlaylistPushAck::class.java)
                Msg.DELETE_TRACK_ACK -> gson.fromJson(json, DeleteTrackAck::class.java)
                Msg.DELETE_ALL_ACK -> gson.fromJson(json, DeleteAllAck::class.java)
                Msg.PONG -> gson.fromJson(json, Pong::class.java)
                else -> null
            }
        } catch (e: JsonSyntaxException) {
            null
        }
    }

    /** 只取 type 字段，避免为每个分支完整反序列化。 */
    private data class MsgInfo(val type: String = "")
}
