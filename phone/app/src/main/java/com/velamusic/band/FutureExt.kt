package com.velamusic.band

import com.xiaomi.xms.wearable.tasks.Task
import java.util.concurrent.CompletableFuture

/**
 * 把 CompletableFuture 的 whenComplete 包装成更易读的成功/失败回调。
 * 对标官方 Task 的 addOnSuccessListener / addOnFailureListener。
 */
fun <T> CompletableFuture<T>.callback(
    onSuccess: (T) -> Unit,
    onFailure: (Exception) -> Unit
) {
    whenComplete { result, err ->
        if (err != null) onFailure(err as Exception)
        else onSuccess(result)
    }
}

/**
 * 把官方 xms-wearable-lib 1.4 的 [Task] 包装成同样的成功/失败回调。
 *
 * 官方 SDK 所有 API 都返回 Task<T>：
 *
 *   Task<List<Node>>   getConnectedNodes()
 *   Task<BooleanArray> checkPermissions(...)
 *   Task<Void>         sendMessage(...) / addListener(...)
 *
 * 统一成 (onSuccess, onFailure) 形式，调用侧就不会满屏 addOnSuccessListener。
 *
 * 两个坑，都在这里处理掉：
 *
 *  1. `Task.getResult()` 和 `getException()` 都被标注 `@Nullable`
 *     （`androidx.annotation.Nullable`），Kotlin 里是 `T?` / `Exception?`，
 *     不能直接喂给非空参数。
 *  2. `Task<Void>` 在 Kotlin 里是 `Task<Unit>`，成功时 getResult() 可能真的
 *     返回 null —— 必须能正确处理，否则 sendMessage 这种无返回值的调用
 *     会被误判成失败。
 *
 * 另外处理「注册监听时 Task 已经完成」的情况：官方 Task 理论上会重放结果，
 * 但不同版本行为可能不同。这里自己兜底一遍 —— 对互联这种异步链路，
 * 静默不回调比失败难排查得多。
 */
fun <T> Task<T>.callback(
    onSuccess: (T) -> Unit,
    onFailure: (Exception) -> Unit
) {
    if (!isComplete()) {
        // 正常路径。监听器参数是**非空**的 T / Exception（无 @Nullable 标注），
        // 所以这里不需要判空。
        addOnSuccessListener { onSuccess(it) }
        addOnFailureListener { onFailure(it) }
        return
    }

    // Task 已经完成的兜底路径。
    try {
        if (isSuccessful()) {
            val r = getResult()
            if (r != null) {
                onSuccess(r)
            } else {
                // Task<Void>：成功但没有返回值
                @Suppress("UNCHECKED_CAST")
                onSuccess(Unit as T)
            }
            return
        }
        onFailure(getException() ?: Exception("互联调用失败"))
    } catch (t: Throwable) {
        onFailure(t as? Exception ?: RuntimeException("互联调用异常", t))
    }
}

/** 转成 CompletableFuture，供阻塞式 request() 等场景使用。 */
fun <T> Task<T>.toFuture(): CompletableFuture<T> = CompletableFuture<T>().also { fut ->
    callback(
        onSuccess = { fut.complete(it) },
        onFailure = { fut.completeExceptionally(it) }
    )
}
