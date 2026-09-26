package com.velamusic.band

import android.content.Context
import com.xiaomi.xms.wearable.Wearable
import com.xiaomi.xms.wearable.auth.AuthApi
import com.xiaomi.xms.wearable.auth.Permission
import com.xiaomi.xms.wearable.message.MessageApi
import com.xiaomi.xms.wearable.message.OnMessageReceivedListener
import com.xiaomi.xms.wearable.node.Node
import com.xiaomi.xms.wearable.node.NodeApi
import com.velamusic.band.data.Protocol
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

/**
 * 小米穿戴互联 SDK 的薄封装：设备发现 + 授权 + 消息收发 + 请求/响应关联。
 *
 * 基于官方 xms-wearable-lib **1.4**（`xms-wearable-lib_1.4_release.aar`）的
 * Task 式 API，内部转为 CompletableFuture 供上层使用。
 *
 * 注意：不要用 A5245/WatchSDK 那个社区版。它是更早的回调式 API，
 * 而且签名与官方版不一致 —— 最典型的是 `requestPermission(String, Permission...)`
 * 是 varargs，社区版写成了 `Permission[]`。用错 SDK 会导致
 * **应用在小米运动健康「设备 → 授权管理」里根本不出现**。
 *
 * 传输通道只有 MessageApi.sendMessage(nodeId, ByteArray) 一条，
 * 所以所有业务语义（握手、分片、确认）都编码在 JSON 帧里。
 *
 * 设计选择：导入流水线跑在后台线程，因此 request() 提供阻塞式调用，
 * 避免嵌套回调地狱。
 */
class BandRepository(context: Context) {

    /**
     * 取 applicationContext 必须放在构造期之后才安全。
     *
     * 直接写成 `Wearable.getNodeApi(context.applicationContext)` 作为属性初始化器，
     * 一旦调用方在 Activity 构造期（attachBaseContext 之前）就 new 出来，
     * context.applicationContext 会抛 NPE，整个进程启动即崩：
     *
     *   Unable to instantiate activity MainActivity: NullPointerException:
     *   Context.getApplicationContext() on a null object reference
     *
     * lazy 把构造推迟到首次访问，此时 Context 已就绪。
     */
    private val appContext: Context by lazy { context.applicationContext }

    private val nodeApi: NodeApi by lazy { Wearable.getNodeApi(appContext) }
    private val messageApi: MessageApi by lazy { Wearable.getMessageApi(appContext) }
    private val authApi: AuthApi by lazy { Wearable.getAuthApi(appContext) }

    /** 入站消息分发器。按 type 唤醒对应等待方，多余的帧交给 onExtra。 */
    private val listener = OnMessageReceivedListener { _, bytes ->
        val msg = Protocol.decode(bytes) ?: return@OnMessageReceivedListener
        val type = typeOf(msg)
        pending.remove(type)?.complete(msg) ?: onExtra?.invoke(msg)
    }

    /** 处理非请求-响应的多余帧（日志、心跳）。 */
    var onExtra: ((Any) -> Unit)? = null

    /**
     * 授权申请的异步结果。
     *
     * authorize() 本身会立刻返回（授权页由小米运动健康弹出，用户手动点），
     * 用户点完之后的真实结果通过这个回调送到 UI。
     * true = 已通过；false = 被拒绝或超时。
     */
    var onAuthResult: ((Boolean) -> Unit)? = null

    /**
     * type -> 等待中的响应。
     * 协议约束：同一 type 同一时刻只允许一个在途请求（stop-and-wait）。
     */
    private val pending = ConcurrentHashMap<String, CompletableFuture<Any>>()

    // ---------------- 设备 ----------------

    fun discoverNodes(): CompletableFuture<List<Node>> =
        nodeApi.getConnectedNodes().toFuture()

    /** 手环端快应用是否已安装。false 时引导用户先安装手环端。 */
    fun isBandAppInstalled(node: Node): CompletableFuture<Boolean> =
        nodeApi.isWearAppInstalled(node.id).toFuture()

    /** 主动拉起手环端 App，省掉用户手动翻找应用。 */
    fun launchBandApp(node: Node): CompletableFuture<Void> =
        nodeApi.launchWearApp(node.id, "/pages/index").toFuture()

    // ---------------- 授权（关键）----------------

    /**
     * 向小米运动健康申请设备授权。
     *
     * **这一步不能省。** 不调用它，本应用不会出现在
     * 小米运动健康 → 设备 → 授权管理 的列表里，互联通道也就永远建立不起来。
     *
     * 顺序必须与官方一致（参考 com.bandbbs.ebook-android 的 ConnectionHandler）：
     *
     *   connect() → auth() → isWearAppInstalled() → launchWearApp() → addListener()
     *
     * auth() 内部 = checkPermissions() 查当前授权状态 → 未授权的再 requestPermission()。
     * 跳过 check 直接 request，授权页不会弹出来。
     *
     * @return true  = 已经有授权，无需弹授权页
     *         false = 已发起申请，请用户去授权页确认（结果随后走 [onAuthResult]）
     */
    fun authorize(node: Node): CompletableFuture<Boolean> {
        val fut = CompletableFuture<Boolean>()
        // checkPermissions 是普通数组参数，不是 varargs —— 必须显式传 arrayOf
        authApi.checkPermissions(node.id, arrayOf(Permission.DEVICE_MANAGER)).callback(
            onSuccess = { granted ->
                val needRequest = (0 until granted.size).any { !granted[it] }
                if (needRequest) {
                    // requestPermission 是 varargs，单个直接传即可。
                    // 这一条调用就是让系统把应用登记进「授权管理」列表的动作。
                    authApi.requestPermission(node.id, Permission.DEVICE_MANAGER).callback(
                        onSuccess = { onAuthResult?.invoke(true) },
                        onFailure = { onAuthResult?.invoke(false) }
                    )
                    fut.complete(false)
                } else {
                    onAuthResult?.invoke(true)
                    fut.complete(true)
                }
            },
            onFailure = { fut.completeExceptionally(it) }
        )
        return fut
    }

    // ---------------- 连接 ----------------

    /** 注册消息监听，必须在收消息之前调用。 */
    fun attach(node: Node): CompletableFuture<Void> =
        messageApi.addListener(node.id, listener).toFuture()

    fun detach(node: Node): CompletableFuture<Void> =
        messageApi.removeListener(node.id).toFuture()

    // ---------------- 发送 ----------------

    /** 单向发送，不关心响应。 */
    fun fire(node: Node, msg: Any): CompletableFuture<Void> =
        messageApi.sendMessage(node.id, Protocol.encode(msg)).toFuture()

    /**
     * 请求-响应。发出 [msg]，等待第一个 type == [expectType] 的帧。
     * 超时以异常抛出，由调用方转成用户可见的提示。
     *
     * 注意：发送结果与响应必须用**两个不同的** future。
     * 早期版本共用一个，sendMessage 成功会立刻兑现响应 future，
     * 于是 request() 还没等到 ack 就返回。
     */
    fun request(node: Node, msg: Any, expectType: String, timeoutMs: Long): Any {
        val resp = CompletableFuture<Any>()
        pending[expectType] = resp
        try {
            val sent = messageApi.sendMessage(node.id, Protocol.encode(msg)).toFuture()
            sent.whenComplete { _, err ->
                if (err != null) resp.completeExceptionally(err)
            }
            return resp.get(timeoutMs, TimeUnit.MILLISECONDS)
        } finally {
            pending.remove(expectType)
        }
    }
}

// ==================== 工具函数 ====================

/** 只取帧的 type 字段，用于分发。 */
private fun typeOf(msg: Any): String = when (msg) {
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
