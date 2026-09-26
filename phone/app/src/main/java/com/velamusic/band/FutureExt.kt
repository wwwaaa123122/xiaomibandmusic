package com.velamusic.band

import java.util.concurrent.CompletableFuture

/**
 * 把 CompletableFuture 的 whenComplete 包装成更易读的成功/失败回调。
 * 对标旧 Task 的 addOnSuccessListener / addOnFailureListener。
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
