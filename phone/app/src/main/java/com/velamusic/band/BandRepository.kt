package com.velamusic.band

import android.content.Context
import com.xiaomi.xms.wearable.BaseApi
import com.xiaomi.xms.wearable.Status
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
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException

/**
 * 小米穿戴互联 SDK 的薄封装：设备发现 + 消息收发 + 请求/响应关联。
 *
 * 基于 xms-wearable-lib（WatchSDK 社区版）的回调式 API，
 * 内部转为 CompletableFuture 供上层使用。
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
     * context.applicationContext 会抛 NPE，整个进程启动即崩。
     * 这里改成 lazy：真正用到时才取，且只取一次。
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
     * type -> 等待中的响应。
     * 协议约束：同一 type 同一时刻只允许一个在途请求（stop-and-wait）。
     */
    private val pending = ConcurrentHashMap<String, CompletableFuture<Any>>()

    // ---------------- 设备 ----------------

    fun discoverNodes(): CompletableFuture<List<Node>> {
        val fut = CompletableFuture<List<Node>>()
        nodeApi.getConnectedNodes(object : BaseApi.Callback<List<Node>> {
            override fun onSuccess(nodes: List<Node>) { fut.complete(nodes) }
            override fun onFailure(status: Status) { fut.completeExceptionally(Exception(status.toString())) }
        })
        return fut
    }

    /** 手环端快应用是否已安装。false 时引导用户先安装手环端。 */
    fun isBandAppInstalled(node: Node): CompletableFuture<Boolean> {
        val fut = CompletableFuture<Boolean>()
        nodeApi.isWearAppInstalled(node.id, object : BaseApi.Callback<Boolean> {
            override fun onSuccess(result: Boolean) { fut.complete(result) }
            override fun onFailure(status: Status) { fut.completeExceptionally(Exception(status.toString())) }
        })
        return fut
    }

    /** 主动拉起手环端 App，省掉用户手动翻找应用。 */
    fun launchBandApp(node: Node): CompletableFuture<Void> {
        val fut = CompletableFuture<Void>()
        nodeApi.launchWearApp(node.id, "/pages/index", BaseApi.Result { status ->
            completeVoid(fut, status)
        })
        return fut
    }

    // ---------------- 授权（关键）----------------

    /**
     * 向小米运动健康申请设备授权。
     *
     * **这一步不能省。** 不调用它，本应用不会出现在
     * 小米运动健康 → 设备 → 授权管理 的列表里，互联通道也就永远建立不起来。
     * 官方 demo 与社区实现（如 com.bandbbs.ebook）都在连上设备后立刻做这一步。
     *
     * 顺序必须与官方一致：
     *   checkPermissions() 先查当前授权状态 → 未授权的再逐个 requestPermission()。
     * 跳过 check 直接 request，授权页不会弹出。
     *
     * @return 授权后仍缺失的权限名；全部拿到则为空列表
     */
    fun authorize(node: Node): CompletableFuture<List<String>> {
        val fut = CompletableFuture<List<String>>()
        val wanted = arrayOf(Permission.DEVICE_MANAGER)
        authApi.checkPermissions(node.id, wanted, object : BaseApi.Callback<Array<Boolean>> {
            override fun onSuccess(granted: Array<Boolean>) {
                val missing = ArrayList<Int>()
                for (i in wanted.indices) {
                    if (i >= granted.size || granted[i] != true) missing.add(i)
                }
                if (missing.isEmpty()) {
                    fut.complete(emptyList())
                    return
                }
                // 逐个申请；单项失败不阻断其余项
                val stillMissing =
                    java.util.Collections.synchronizedList(ArrayList<String>())
                val latch = CountDownLatch(missing.size)
                for (i in missing) {
                    authApi.requestPermission(
                        node.id, arrayOf(wanted[i]),
                        object : BaseApi.Callback<Array<Permission>> {
                            override fun onSuccess(result: Array<Permission>) {
                                latch.countDown()
                            }

                            override fun onFailure(status: Status) {
                                stillMissing.add(wanted[i].name)
                                latch.countDown()
                            }
                        }
                    )
                }
                // 授权页由小米运动健康弹出，给用户留足操作时间
                if (!latch.await(AUTH_TIMEOUT_MS, TimeUnit.MILLISECONDS)) {
                    for (i in missing) {
                        if (!stillMissing.contains(wanted[i].name)) {
                            stillMissing.add(wanted[i].name)
                        }
                    }
                }
                fut.complete(stillMissing.toList())
            }

            override fun onFailure(status: Status) {
                fut.completeExceptionally(Exception("查询授权失败：code=${status.code}"))
            }
        })
        return fut
    }

    // ---------------- 连接 ----------------

    /** 注册消息监听，必须在收消息之前调用。 */
    fun attach(node: Node): CompletableFuture<Void> {
        val fut = CompletableFuture<Void>()
        messageApi.addListener(node.id, listener, BaseApi.Result { status ->
            completeVoid(fut, status)
        })
        return fut
    }

    fun detach(node: Node): CompletableFuture<Void> {
        val fut = CompletableFuture<Void>()
        messageApi.removeListener(node.id, BaseApi.Result { status ->
            completeVoid(fut, status)
        })
        return fut
    }

    // ---------------- 发送 ----------------

    /** 单向发送，不关心响应。 */
    fun fire(node: Node, msg: Any): CompletableFuture<Void> {
        val fut = CompletableFuture<Void>()
        messageApi.sendMessage(node.id, Protocol.encode(msg), BaseApi.Result { status ->
            completeVoid(fut, status)
        })
        return fut
    }

    /**
     * 请求-响应。发出 [msg]，等待第一个 type == [expectType] 的帧。
     * 超时以异常抛出，由调用方转成用户可见的提示。
     *
     * 注意：发送结果与响应必须用**两个不同的** future。
     * 早期版本共用一个，sendMessage 成功回调里 complete(null) 会立刻
     * 兑现响应 future，于是 request() 还没等到 ack 就返回 null。
     */
    fun request(node: Node, msg: Any, expectType: String, timeoutMs: Long): Any {
        val resp = CompletableFuture<Any>()
        pending[expectType] = resp
        try {
            val sent = CompletableFuture<Void>()
            messageApi.sendMessage(node.id, Protocol.encode(msg), BaseApi.Result { status ->
                completeVoid(sent, status)
            })
            // 发送失败就没必要再等响应了；成功则什么都不做，交给监听器兑现 resp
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

/**
 * 把 SDK 的 Result<Status> 回调转成 CompletableFuture。
 *
 * 注意：onResult() 传来的 Status **永远非 null** —— 成功时是
 * Status.RESULT_SUCCESS（code=0），失败时是负值。
 * 所以不能写成 `if (status != null) 失败`，那会把每一次成功都当失败。
 * 判断成败必须用 SDK 自带的 isSuccess()。
 */
private fun completeVoid(fut: CompletableFuture<Void>, status: Status?) {
    if (status != null && !status.isSuccess()) {
        fut.completeExceptionally(Exception("互联调用失败：code=${status.code}"))
    } else {
        fut.complete(null)
    }
}

/** 授权页是用户在手表/手机上手动点的，超时给足。 */
private const val AUTH_TIMEOUT_MS = 60_000L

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
