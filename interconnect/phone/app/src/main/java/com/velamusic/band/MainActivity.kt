package com.velamusic.band

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import android.view.View
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.LinearLayoutManager
import com.xiaomi.xms.wearable.node.Node
import com.velamusic.band.R
import com.velamusic.band.data.Track
import com.velamusic.band.databinding.ActivityMainBinding
import com.velamusic.band.media.AudioEncoder
import com.velamusic.band.media.LameJniEncoder
import com.velamusic.band.media.LrcExtractor
import com.velamusic.band.media.MusicConverter
import com.velamusic.band.transfer.BandPusher
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 主界面：设备连接状态 + 选歌 + 转码 + 分片导入 + 清空曲库。
 */
class MainActivity : AppCompatActivity() {

    private lateinit var b: ActivityMainBinding

    /**
     * 注意：必须用 by lazy，不能在属性初始化器里直接 new。
     *
     * 属性初始化器在 Activity 构造期执行，那时 attachBaseContext() 还没调用，
     * this 的 mBase 仍是 null —— BandRepository 里访问 context.applicationContext
     * 会直接抛 NullPointerException，表现为「点开就闪退」：
     *
     *   Unable to instantiate activity MainActivity: NullPointerException:
     *   Context.getApplicationContext() on a null object reference
     *
     * lazy 把构造推迟到首次访问（onCreate 里的 connect()），此时 Context 已就绪。
     */
    private val repo by lazy { BandRepository(this) }
    private var node: Node? = null
    private var pusher: BandPusher? = null
    private var treeUri: Uri? = null
    private val pending = mutableListOf<PendingTrack>()
    private lateinit var adapter: TrackAdapter
    private val importing = AtomicBoolean(false)
    private lateinit var encoders: List<AudioEncoder>
    private val cancelling = AtomicBoolean(false)
    private val mainHandler = Handler(Looper.getMainLooper())
    private var autoRetry = 0
    private var attachStarted = false
    private var connectSeq = 0

    // ---------------- 启动 ----------------

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        b = ActivityMainBinding.inflate(layoutInflater)
        setContentView(b.root)

        adapter = TrackAdapter(pending)
        b.rvTracks.layoutManager = LinearLayoutManager(this)
        b.rvTracks.adapter = adapter
        encoders = listOf(LameJniEncoder())
        b.rgLyric.check(R.id.rb_same)
        b.rgLyric.setOnCheckedChangeListener { _, _ -> maybePromptTreeGrant() }

        b.btnPick.setOnClickListener { pickMusic() }
        b.btnPush.setOnClickListener { startImport() }
        b.btnCancel.setOnClickListener { cancelling.set(true) }
        b.btnClear.setOnClickListener { confirmClear() }
        b.btnRetry.setOnClickListener { autoRetry = 0; connect() }

        connect()
    }

    private val pickLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode != RESULT_OK) return@registerForActivityResult
        val intent = result.data ?: return@registerForActivityResult
            intent.data?.let { addPicked(listOf(it)); return@registerForActivityResult }
            val cd = intent.getClipData() ?: return@registerForActivityResult
            val uris = ArrayList<Uri>()
            for (i in 0 until cd.itemCount) {
                // ClipData 的取值方法是 getItemAt(i)，不是 getItem(i)。
                val u = cd.getItemAt(i).uri
                if (u != null) uris.add(u)
            }
            addPicked(uris)
    }

    private val treeLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) {
            val uri = result.data?.data ?: return@registerForActivityResult
            contentResolver.takePersistableUriPermission(
                uri, Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
            treeUri = uri
            Toast.makeText(this, "已授权目录，将读取同名 .lrc", Toast.LENGTH_SHORT).show()
        }
    }

    // ---------------- 设备连接 ----------------

    private fun connect() {
        mainHandler.removeCallbacksAndMessages(null)
        val seq = ++connectSeq
        attachStarted = false
        pusher = null
        node = null
        b.btnRetry.isEnabled = false
        b.tvDevice.text = "检测中…"
        b.tvDevice.setTextColor(ContextCompat.getColor(this, R.color.text_primary))
        b.tvStorage.text = "正在查找已连接的手环…"
        // 某些机型/未安装小米运动健康时 SDK 的 Task 可能永不回调，超时后给出提示并允许重试
        mainHandler.postDelayed({
            if (seq == connectSeq && node == null) {
                onNoNode("查询手环超时（请确认小米运动健康已连接手环）")
            }
        }, 6000)
        try {
            repo.discoverNodes().callback(
                onSuccess = { nodes ->
                    if (seq != connectSeq) return@callback
                    val n = nodes.firstOrNull()
                    if (n == null) {
                        onNoNode("未发现已连接的手环")
                        return@callback
                    }
                    mainHandler.removeCallbacksAndMessages(null)
                    autoRetry = 0
                    node = n
                    setDevice(n.name.ifEmpty { n.id }, R.color.ok)
                    b.btnRetry.isEnabled = true
                    log("发现设备：${n.name}（${n.id}）")
                    authorize(n)
                },
                onFailure = { e ->
                    if (seq != connectSeq) return@callback
                    onNoNode("发现设备失败：${e.message}")
                }
            )
        } catch (e: Exception) {
            onNoNode("发现设备异常：${e.message}")
        }
    }

    private fun onNoNode(reason: String) {
        node = null
        pusher = null
        attachStarted = false
        autoRetry++
        setDevice("未检测到已连接的手环", R.color.danger)
        b.tvStorage.text = "请确认「小米运动健康」已连接手环，再点「重试连接」（$reason）"
        b.btnRetry.isEnabled = true
        updateCount()
        log(reason)
        if (autoRetry < 5) {
            mainHandler.postDelayed({
                if (!isFinishing && !isDestroyed) connect()
            }, 2000)
        }
    }

    /**
     * 向小米运动健康申请设备授权。
     *
     * 这一步是应用出现在「小米运动健康 → 设备 → 授权管理」列表的前提。
     * authorize() 本身立刻返回；授权页由小米运动健康弹出，用户点完
     * 之后的真实结果通过 repo.onAuthResult 异步回来。
     */
    private fun authorize(n: Node) {
        b.tvStorage.text = "正在申请设备授权…"
        log("正在向小米运动健康申请授权…")
        repo.onAuthResult = { ok ->
            ui {
                b.tvStorage.text = if (ok) "设备授权已通过" else
                    "授权被拒绝，请到 小米运动健康→设备→授权管理 手动开启"
            }
            log(if (ok) "设备授权已通过" else "设备授权未通过")
            // 首次授权需要用户在小米运动健康里点同意；通过后重新走检查/拉起/握手。
            if (ok) checkBandApp(n)
        }
        try {
            repo.authorize(n).callback(
                onSuccess = { alreadyGranted ->
                    if (alreadyGranted) {
                        log("设备已授权，无需弹窗")
                    } else {
                        log("已发起授权申请 —— 请在弹出的授权页点「同意」")
                    }
                    checkBandApp(n)
                },
                onFailure = { e ->
                    log("查询授权状态失败：${e.message}")
                    checkBandApp(n)
                }
            )
        } catch (e: Exception) {
            log("授权调用异常：${e.message}")
            checkBandApp(n)
        }
    }

    /** 手环端快应用必须先装好，否则 interconnect 没有对端。 */
    private fun checkBandApp(n: Node) {
        try {
            repo.isBandAppInstalled(n).callback(
                onSuccess = { installed ->
                    if (!installed) {
                        setDevice("${n.name}（未装手环端）", R.color.danger)
                        b.tvStorage.text = "请先安装 Vela音乐 手环端（com.velamusic.band）"
                        log("手环端 App 未安装")
                        return@callback
                    }
                    log("手环端 App 已安装")
                    launchAndAttach(n)
                },
                onFailure = { e ->
                    log("检查手环端失败：${e.message}（仍尝试拉起/连接）")
                    launchAndAttach(n)
                }
            )
        } catch (e: Exception) {
            log("检查手环端异常：${e.message}")
            launchAndAttach(n)
        }
    }

    /** 拉起手环端页面，再注册消息监听并握手。 */
    private fun launchAndAttach(n: Node) {
        if (attachStarted) return
        attachStarted = true
        log("正在拉起手环端 Vela音乐…")
        try {
            repo.launchBandApp(n).callback(
                onSuccess = {
                    log("已请求拉起手环端 App")
                    attachAndHandshake(n)
                },
                onFailure = { e ->
                    log("拉起手环端失败：${e.message}（仍尝试建立通道）")
                    attachAndHandshake(n)
                }
            )
        } catch (e: Exception) {
            log("拉起手环端异常：${e.message}")
            attachAndHandshake(n)
        }
    }

    private fun attachAndHandshake(n: Node) {
        try {
            repo.attach(n).callback(
                onSuccess = {
                    log("消息通道已建立，开始握手…")
                    // 握手是阻塞调用，不能跑在主线程（否则界面冻结、按钮无响应）。
                    Thread {
                        val p = BandPusher(repo, n)
                        var info: BandPusher.BandInfo? = null
                        var lastErr: String? = null
                        for (attempt in 1..8) {
                            try {
                                val r = p.handshake()
                                if (r.error == null) { info = r; break }
                                lastErr = r.error
                            } catch (e: Exception) {
                                lastErr = e.message ?: e::class.java.simpleName
                            }
                            try { Thread.sleep(1000) } catch (_: InterruptedException) {}
                        }
                        val okInfo = info
                        if (okInfo != null) {
                            ui {
                                pusher = p
                                okInfo.storage?.let { st ->
                                    b.tvStorage.text = "可用 ${fmt(st.actualAvailable)} / 总 ${fmt(st.totalStorage)}"
                                }
                                updateCount()
                            }
                            log("握手成功 · ${okInfo.product.ifEmpty { "未知型号" }} · App ${okInfo.appVersion}")
                        } else {
                            ui {
                                b.tvStorage.text = "握手失败：$lastErr（请确认手环端 Vela音乐 已打开且未退出）"
                                updateCount()
                            }
                            log("握手失败：$lastErr")
                        }
                    }.start()
                },
                onFailure = { e ->
                    log("注册消息监听失败：${e.message}")
                }
            )
        } catch (e: Exception) {
            log("注册消息监听异常：${e.message}")
        }
    }

    // ---------------- 选歌 ----------------

    private fun pickMusic() {
        pickLauncher.launch(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "audio/*"
            putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        })
    }

    private fun addPicked(uris: List<Uri>) {
        uris.forEach { uri ->
            val (name, size, mime) = queryFile(uri)
            pending.add(PendingTrack(
                uri = uri, name = name, mime = mime, size = size,
                title = name.substringBeforeLast('.')
            ))
        }
        adapter.notifyDataSetChanged()
        b.tvEmpty.visibility = View.GONE
        updateCount()
    }

    private fun queryFile(uri: Uri): Triple<String, Long, String> {
        var name = ""
        var size = 0L
        var mime = ""
        contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                idx(c, OpenableColumns.DISPLAY_NAME)?.let { name = c.getString(it) ?: "" }
                idx(c, OpenableColumns.SIZE)?.let { if (!c.isNull(it)) size = c.getLong(it) }
                mime = contentResolver.getType(uri) ?: ""
            }
        }
        if (name.isEmpty()) name = uri.lastPathSegment ?: "未知文件"
        if (mime.isEmpty()) mime = contentResolver.getType(uri) ?: ""
        return Triple(name, size, mime)
    }

    private fun idx(c: android.database.Cursor, col: String): Int? =
        try { c.getColumnIndex(col) } catch (_: Exception) { -1 }.let { if (it < 0) null else it }

    private fun updateCount() {
        b.tvCount.text = "已选择 ${pending.size} 首"
        // 只要选了歌就允许点，未连接时由 startImport 给出明确提示。
        b.btnPush.isEnabled = pending.isNotEmpty() && !importing.get()
    }

    // ---------------- 导入流水线 ----------------

    private fun startImport() {
        if (importing.get()) {
            toast("正在导入中，请稍候")
            return
        }
        if (pending.isEmpty()) {
            toast("请先选择音乐")
            return
        }
        if (node == null) {
            toast("未发现手环：请确认小米运动健康已连接，再点「重试连接」")
            log("导入中止：未发现手环")
            return
        }
        val p = pusher
        if (p == null) {
            toast("手环端尚未握手：请确认手环上的 Vela音乐 已打开，稍等片刻再试")
            log("导入中止：尚未与手环端握手（pusher 为空）")
            return
        }
        if (!importing.compareAndSet(false, true)) return
        cancelling.set(false)
        b.cardProgress.visibility = View.VISIBLE
        b.btnPush.isEnabled = false
        b.btnCancel.isEnabled = true
        b.tvLog.text = ""

        Thread {
            val audioDir = File(VelaMusicApp.tempDir, "audio").apply { mkdirs() }
            val bundles = ArrayList<BandPusher.TrackBundle>()

            for ((i, pt) in pending.withIndex()) {
                if (cancelling.get()) break
                pt.state = PendingTrack.State.CONVERTING
                ui { adapter.notifyItemChanged(i) }
                try {
                    val id = "%03d".format(i + 1)

                    // 1) 先在转码前取歌词 —— 源文件的标签更完整
                    val lrc = LrcExtractor.extract(this, currentLyricMode(), pt.uri, treeUri, pt.name)
                    pt.lrcBytes = lrc
                    pt.hasLyrics = lrc != null
                    if (lrc == null && currentLyricMode() == LrcExtractor.Mode.SAME_FILE && treeUri == null) {
                        log("  ${pt.title}：未授权目录，未能读取同名 .lrc")
                    }

                    // 2) 转码或直通
                    val conv = MusicConverter.convert(
                        context = this, uri = pt.uri, outDir = audioDir, id = id,
                        encoder = makeEncoder()
                    )
                    pt.audioFile = conv.audioFile
                    pt.converted = conv.converted

                    // 3) 组装推送包
                    val track = Track(
                        id = id,
                        title = conv.title.ifEmpty { pt.title },
                        artist = conv.artist,
                        album = conv.album,
                        duration = conv.durationMs,
                        size = conv.audioFile.length(),
                        lrcSize = lrc?.size?.toLong() ?: 0,
                        lrcName = if (lrc != null) "$id.lrc" else null,
                        file = "$id.mp3",
                        lrc = if (lrc != null) "$id.lrc" else ""
                    )
                    pt.track = track
                    pt.state = PendingTrack.State.READY
                    bundles.add(BandPusher.TrackBundle(track, conv.audioFile, lrc))

                    log("  ${track.title}：${fmt(track.size)}" +
                        (if (conv.converted) "（已转码）" else "") +
                        (if (lrc != null) " · 歌词 ${lrc.size}B" else ""))
                } catch (e: Exception) {
                    pt.state = PendingTrack.State.FAILED
                    pt.message = e.message ?: e::class.java.simpleName
                    log("  ${pt.title} 失败：${pt.message}")
                }
                ui { adapter.notifyItemChanged(i) }
            }

            if (bundles.isEmpty() || cancelling.get()) {
                ui { b.btnCancel.isEnabled = false }
                finishImport()
                if (bundles.isEmpty()) log("没有可导入的曲目")
                return@Thread
            }

            // 4) 分片推送
            log("开始导入 ${bundles.size} 首…")
            try {
                val results = p.pushAll(
                    bundles = bundles,
                    onProgress = { pr ->
                        // 曲目级进度优先（有 total 时）；分片阶段用字节比例
                        val pct = when {
                            pr.total > 0 && pr.trackBytes <= 0 -> pr.done * 100 / pr.total
                            pr.trackBytes > 0 -> pr.bytes * 100 / pr.trackBytes
                            else -> 0
                        }
                        ui {
                            b.tvProgressTitle.text =
                                if (pr.trackBytes > 0) "导入 ${pr.detail}" else "${pr.detail}"
                            b.pbProgress.progress = pct.toInt()
                            b.tvProgressDetail.text =
                                if (pr.trackBytes > 0) fmt(pr.bytes) + " / " + fmt(pr.trackBytes)
                                else "曲目 ${pr.done}/${pr.total}"
                        }
                    },
                    isCancelled = { cancelling.get() }
                )
                var okN = 0
                results.forEach { r ->
                    val i = pending.indexOfFirst { it.track == r.track }
                    if (i >= 0) {
                        pending[i].state = if (r.ok) PendingTrack.State.DONE else PendingTrack.State.FAILED
                        pending[i].message = r.reason
                        ui { adapter.notifyItemChanged(i) }
                        if (r.ok) okN++
                    }
                }
                log("完成：成功 $okN / ${results.size}")

                // 刷新空间显示
                try {
                    p.queryStorage()?.let { s ->
                        ui { b.tvStorage.text = "可用 ${fmt(s.actualAvailable)} / 总 ${fmt(s.totalStorage)}" }
                    }
                } catch (_: Exception) {}
            } catch (e: Exception) {
                log("导入中断：${e.message}")
            }

            ui { b.btnCancel.isEnabled = false }
            finishImport()
        }.start()
    }

    private fun finishImport() {
        importing.set(false)
        ui { updateCount() }
    }

    /**
     * 选一个真正可用的编码器。
     * 没有可用编码器时返回 null —— MusicConverter 会抛出带解决建议的异常，
     * 而不是静默失败。
     */
    private fun makeEncoder(): AudioEncoder? {
        encoders.firstOrNull { it.isAvailable() }?.let { return it }
        log("提示：未找到可用的 MP3 编码器，非 MP3 文件将无法导入")
        return null
    }

    private fun confirmClear() {
        if (node == null || pusher == null) return
        AlertDialog.Builder(this)
            .setTitle("清空手环曲库")
            .setMessage("将删除手环上的全部音乐与歌词文件，此操作不可撤销。")
            .setPositiveButton("删除") { _, _ ->
                Thread {
                    try {
                        val n = pusher!!.deleteAll()
                        log("已清空手环曲库（原 $n 首）")
                        try {
                            pusher!!.queryStorage()?.let { s ->
                                ui { b.tvStorage.text = "可用 ${fmt(s.actualAvailable)} / 总 ${fmt(s.totalStorage)}" }
                            }
                        } catch (_: Exception) {}
                    } catch (e: Exception) {
                        log("清空失败：${e.message}")
                    }
                }.start()
            }
            .setNegativeButton("取消", null)
            .show()
    }

    // ---------------- UI 辅助 ----------------

    private fun setDevice(text: String, colorRes: Int) {
        b.tvDevice.text = text
        b.tvDevice.setTextColor(ContextCompat.getColor(this, colorRes))
    }

    private fun currentLyricMode(): LrcExtractor.Mode = when (b.rgLyric.checkedRadioButtonId) {
        R.id.rb_embedded -> LrcExtractor.Mode.EMBEDDED
        R.id.rb_none -> LrcExtractor.Mode.NONE
        else -> LrcExtractor.Mode.SAME_FILE
    }

    /** SAME_FILE 模式下需要用户额外授权一个目录，第一次用到时提示。 */
    private fun maybePromptTreeGrant() {
        if (currentLyricMode() != LrcExtractor.Mode.SAME_FILE) return
        if (treeUri != null) return
        AlertDialog.Builder(this)
            .setTitle("读取同名 .lrc")
            .setMessage("SAF 只能逐个文件授权。要读取和音频同目录的 .lrc 文件，需要授权整个音乐目录。")
            .setPositiveButton("授权目录") { _, _ ->
                treeLauncher.launch(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE))
            }
            .setNegativeButton("跳过", null)
            .show()
    }

    private fun ui(block: () -> Unit) = runOnUiThread { block() }

    private fun toast(msg: String) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
    }

    private fun fmt(b: Long): String = when {
        b <= 0 -> "--"
        b < 1024 -> "${b}B"
        b < 1024 * 1024 -> "${(b / 1024)}KB"
        else -> "${(b / 1024 / 1024)}MB"
    }

    private val tsFormat = SimpleDateFormat("HH:mm:ss", Locale.getDefault())

    private fun log(msg: String) {
        val line = "${tsFormat.format(Date())}  $msg\n"
        runOnUiThread { b.tvLog.append(line) }
    }
}
