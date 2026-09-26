package com.velamusic.band

import android.content.Context
import com.xiaomi.xms.wearable.Wearable
import com.xiaomi.xms.wearable.message.MessageApi
import com.xiaomi.xms.wearable.message.OnMessageReceivedListener
import com.xiaomi.xms.wearable.node.Node
import com.xiaomi.xms.wearable.node.NodeApi
import com.xiaomi.xms.wearable.tasks.Task
import com.velamusic.band.data.Protocol
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CompletableFuture
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException

/**
 * 小米穿戴互联 SDK 的薄封装：设备发现 + 消息收发 + 请求/响应关联。
 *
 * 传输通道只有 MessageApi.sendMessage(nodeId, ByteArray) 一条，
 * 所以所有业务语义（握手、分片、确认）都编码在 JSON 帧里。
 *
 * 设计选择：导入流水线跑在后台线程，因此这里提供阻塞式调用
 * （见文件底部的 Task.awaitBlocking()），避免嵌套回调地狱。
 */
class BandRepository(context: Context) {

    private val nodeApi: NodeApi = Wearable.getNodeApi(context.applicationContext)
    private val messageApi: MessageApi = Wearable.getMessageApi(context.applicationContext)

    /** 入站消息分发器。按 type 唤醒对应等待方，多余的帧交给 onExtra。 */
    private val listener = OnMessageReceivedListener { _, bytes ->
        val msg = Protocol.decode(bytes) ?: return@OnMessageReceivedListener
        val type = typeOf(msg)
        pending.remove(type)?.complete(msg) ?: onExtra?.invoke(msg)
    }

    /** 处理非请求-响应的多余帧（日志、心跳）。 */
    var onExtra: ((Any) -> Unit)? = null

    /**
     * type -> 等待中的响应。
     * 协议约束：同一 type 同一时刻只允许一个在途请求（stop-and-wait）。
     */
    private val pending = ConcurrentHashMap<String, CompletableFuture<Any>>()

    // ---------------- 设备 ----------------

    fun discoverNodes(): Task<List<Node>> = nodeApi.connectedNodes

    /** 手环端快应用是否已安装。false 时引导用户先安装手环端。 */
    fun isBandAppInstalled(node: Node): Task<Boolean> =
        nodeApi.isWearAppInstalled(node.id)

    /** 主动拉起手环端 App，省掉用户手动翻找应用。 */
    fun launchBandApp(node: Node): Task<Void> =
        nodeApi.launchWearApp(node.id, "/pages/index")

    // ---------------- 连接 ----------------

    /** 注册消息监听，必须在收消息之前调用。 */
    fun attach(node: Node): Task<Void> = messageApi.addListener(node.id, listener)

    fun detach(node: Node): Task<Void> = messageApi.removeListener(node.id)

    // ---------------- 发送 ----------------

    /** 单向发送，不关心响应。 */
    fun fire(node: Node, msg: Any): Task<Void> =
        messageApi.sendMessage(node.id, Protocol.encode(msg))

    /**
     * 请求-响应。发出 [msg]，等待第一个 type == [expectType] 的帧。
     * 超时以异常抛出，由调用方转成用户可见的提示。
     */
    fun request(node: Node, msg: Any, expectType: String, timeoutMs: Long): Any {
        val fut = CompletableFuture<Any>()
        pending[expectType] = fut
        try {
            messageApi.sendMessage(node.id, Protocol.encode(msg)).awaitBlocking(timeoutMs)
            return fut.get(timeoutMs, TimeUnit.MILLISECONDS)
        } finally {
            pending.remove(expectType)
        }
    }
}

// ==================== Task 阻塞助手 ====================

/**
 * 把 SDK 的 Task 转成同步返回值。
 *
 * 只能用 addOnSuccessListener / addOnFailureListener 这两个方法，
 * 因为 xms-wearable-lib 未文档化 Task.wrap / result 等扩展 API。
 * 未回调的情况由超时兜底。
 */
fun <T> Task<T>.awaitBlocking(timeoutMs: Long = 15_000L): T {
    val latch = CountDownLatch(1)
    val box = arrayOfNulls<Any>(1)
    var error: Throwable? = null

    addOnSuccessListener { r ->
        box[0] = r
        latch.countDown()
    }
    addOnFailureListener { e ->
        error = e
        latch.countDown()
    }

    if (!latch.await(timeoutMs, TimeUnit.MILLISECONDS)) {
        throw TimeoutException("Task 超时（${timeoutMs}ms）")
    }
    error?.let { throw it }
    @Suppress("UNCHECKED_CAST")
    return box[0] as T
}

/** 只取帧的 type 字段，用于分发。 */
private fun BandRepository.typeOf(msg: Any): String = when (msg) {
    is Protocol.HelloAck -> Protocol.Msg.HELLO_ACK
    is Protocol.StorageInfoAck -> Protocol.Msg.STORAGE_INFO
    is Protocol.TrackMetaAck -> Protocol.Msg.TRACK_META_ACK
    is Protocol.ChunkAck -> Protocol.Msg.CHUNK_ACK
    is Protocol.TrackDoneAck -> Protocol.Msg.TRACK_DONE_ACK
    is Protocol.PlaylistPushAck -> Protocol.Msg.PLAYLIST_PUSH_ACK
    is Protocol.DeleteTrackAck -> Protocol.Msg.DELETE_TRACK_ACK
    is Protocol.DeleteAllAck -> Protocol.Msg.DELETE_ALL_ACK
    is Protocol.Pong -> Protocol.Msg.PONG
    else -> "?"
}
