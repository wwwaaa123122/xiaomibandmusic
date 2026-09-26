package com.velamusic.band

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import com.velamusic.band.R
import com.velamusic.band.data.Track

/**
 * 待导入曲目列表。
 *
 * 状态机：PICKED -> CONVERTING -> READY -> PUSHING -> DONE
 *                                     \-> FAILED
 */
class TrackAdapter(
    private val items: MutableList<PendingTrack>
) : RecyclerView.Adapter<TrackAdapter.VH>() {

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context)
            .inflate(R.layout.track_item, parent, false)
        return VH(v)
    }

    override fun getItemCount() = items.size

    override fun onBindViewHolder(h: VH, pos: Int) {
        val p = items[pos]
        h.index.text = "${pos + 1}"
        h.title.text = p.title
        h.meta.text = buildMeta(p)
        h.state.text = p.state.label
        h.state.setTextColor(
            h.itemView.context.getColor(
                when (p.state) {
                    PendingTrack.State.DONE -> R.color.ok
                    PendingTrack.State.FAILED -> R.color.danger
                    else -> R.color.text_secondary
                }
            )
        )
    }

    private fun buildMeta(p: PendingTrack): String {
        val sb = StringBuilder()
        if (p.mime.isNotBlank()) sb.append(p.mime.substringAfterLast('/').uppercase())
        if (p.size > 0) {
            if (sb.isNotEmpty()) sb.append(" · ")
            sb.append(formatSize(p.size))
        }
        if (p.converted) {
            if (sb.isNotEmpty()) sb.append(" · ")
            sb.append("已转码")
        }
        if (p.hasLyrics) {
            if (sb.isNotEmpty()) sb.append(" · ")
            sb.append("有歌词")
        }
        return sb.toString().ifEmpty { p.name }
    }

    private fun formatSize(b: Long): String = when {
        b < 1024 -> "${b}B"
        b < 1024 * 1024 -> "${(b / 1024)}KB"
        else -> "${(b / 1024 / 1024)}MB"
    }

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val index: TextView = v.findViewById(R.id.tv_index)
        val title: TextView = v.findViewById(R.id.tv_title)
        val meta: TextView = v.findViewById(R.id.tv_meta)
        val state: TextView = v.findViewById(R.id.tv_state)
    }
}

/** 一个待导入曲目的完整状态。 */
data class PendingTrack(
    val uri: android.net.Uri,
    val name: String,
    val mime: String,
    var size: Long = 0,
    val title: String,
    var state: State = State.PICKED,
    var message: String = "",
    var converted: Boolean = false,
    var hasLyrics: Boolean = false,
    var audioFile: java.io.File? = null,
    var lrcBytes: ByteArray? = null,
    var track: Track? = null
) {
    enum class State(val label: String) {
        PICKED("待处理"),
        CONVERTING("转码中"),
        READY("已就绪"),
        PUSHING("导入中"),
        DONE("已导入"),
        FAILED("失败")
    }
}
