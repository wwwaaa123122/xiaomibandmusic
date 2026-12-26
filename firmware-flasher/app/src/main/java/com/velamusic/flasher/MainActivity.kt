package com.velamusic.flasher

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.format.DateFormat
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.ProgressBar
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.security.MessageDigest
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : Activity() {
    companion object {
        private const val REQ_PERMISSIONS = 1001
        private const val PATCH_ASSET = "vela_ap_3.1.190_btfix_flash.bin"
        private const val STOCK_ASSET = "vela_ap_3.1.190_stock.bin"
        private const val PATCH_SHA = "ac498e1b01d8c5e3d05a29041a11b0ebd9ca99d3539d88f697d23513542e8944"
        private const val STOCK_SHA = "3e264bc267431ec71843cc7c2e4acd928b9280ea39ee1cd888636adcebabf82f"
        private val RESCUE_PATHS = listOf("/dev/flash_ap", "/dev/flashap", "/dev/ap")

        private val COLOR_BG = Color.parseColor("#0F1115")
        private val COLOR_CARD = Color.parseColor("#171A21")
        private val COLOR_BORDER = Color.parseColor("#262B36")
        private val COLOR_LOG_BG = Color.parseColor("#0B0D12")
        private val COLOR_TEXT = Color.parseColor("#E6E8EE")
        private val COLOR_MUTED = Color.parseColor("#9AA3B2")
        private val COLOR_ACCENT = Color.parseColor("#6EA8FF")
        private val COLOR_PRIMARY = Color.parseColor("#3B5BFF")
        private val COLOR_SECONDARY = Color.parseColor("#2A3142")
        private val COLOR_DANGER = Color.parseColor("#B83232")
        private val COLOR_WARN_BG = Color.parseColor("#20140E")
        private val COLOR_WARN_BORDER = Color.parseColor("#7A3B1E")
        private val COLOR_WARN_TEXT = Color.parseColor("#FFD8C2")
        private val COLOR_OK_BG = Color.parseColor("#0F1C14")
        private val COLOR_OK_BORDER = Color.parseColor("#245B3A")
        private val COLOR_OK_TEXT = Color.parseColor("#B9F5CF")
        private val COLOR_ERR_BG = Color.parseColor("#1F1010")
        private val COLOR_ERR_BORDER = Color.parseColor("#7A2424")
        private val COLOR_ERR_TEXT = Color.parseColor("#FFC4C4")
    }

    private lateinit var executor: ExecutorService
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var ble: BleManager

    private var bleConnected = false
    private var imageBytes: ByteArray? = null
    private var imageName: String = ""
    private var imageInfo: LcProto.ImageInfo? = null
    private var imageShaOk = false
    private var imageLoading = false
    private var selectedStock = true
    private var loadGeneration = 0
    private var pendingSelfTest = false
    private var flashing = false
    private var selfTesting = false
    private var scanGeneration = 0

    private val scanDevices = LinkedHashMap<String, ScanDevice>()
    private val displayedDevices = ArrayList<ScanDevice>()
    private val deviceLabels = ArrayList<String>()

    private lateinit var radioGroup: RadioGroup
    private lateinit var radioPatch: RadioButton
    private lateinit var radioStock: RadioButton
    private lateinit var imageInfoView: TextView
    private lateinit var scanButton: Button
    private lateinit var disconnectButton: Button
    private lateinit var scanAllCheck: CheckBox
    private lateinit var rescueCheck: CheckBox
    private lateinit var connInfoView: TextView
    private lateinit var deviceList: ListView
    private lateinit var deviceAdapter: ArrayAdapter<String>
    private lateinit var confirmCheck: CheckBox
    private lateinit var flashButton: Button
    private lateinit var selfTestButton: Button
    private lateinit var progressBar: ProgressBar
    private lateinit var statusView: TextView
    private lateinit var logScroll: ScrollView
    private lateinit var logView: TextView

    private val isBusy: Boolean
        get() = flashing || selfTesting

    private val bleListener = object : BleManager.Listener {
        override fun onBleLog(msg: String) {
            ui.post { appendLog(msg) }
        }

        override fun onReady(mtu: Int) {
            ui.post {
                bleConnected = true
                val mode = if (rescueCheck.isChecked) "FAC 急救模式" else "正常模式"
                connInfoView.text = "已连接（$mode）：lcproto 服务就绪（MTU=$mtu，写分片=${ble.currentChunkSize()} 字节）"
                appendLog("lcproto 服务已就绪（$mode，MTU=$mtu，写分片=${ble.currentChunkSize()} 字节）")
                updateButtons()
            }
        }

        override fun onDisconnected(reason: String) {
            ui.post {
                bleConnected = false
                connInfoView.text = "未连接。"
                appendLog("连接状态：$reason")
                updateButtons()
            }
        }

        override fun onChunkSizeChanged(size: Int) {
            ui.post { appendLog("BLE 写分片调整为 $size 字节") }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        executor = Executors.newSingleThreadExecutor()
        ble = BleManager(this, bleListener)
        buildUi()
        if (intent?.getBooleanExtra("self_test", false) == true) {
            pendingSelfTest = true
        }
        loadImage(stock = true)
    }

    override fun onDestroy() {
        super.onDestroy()
        try {
            ble.stopScan()
            ble.disconnect()
        } catch (_: Exception) {
        }
        executor.shutdownNow()
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (isBusy) {
            Toast.makeText(this, "正在刷写/自测，请等待完成", Toast.LENGTH_SHORT).show()
            return
        }
        super.onBackPressed()
    }

    // ────────────────────────── UI ──────────────────────────

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density + 0.5f).toInt()

    private fun rounded(fill: Int, stroke: Int, radiusDp: Int = 10): GradientDrawable =
        GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            setColor(fill)
            cornerRadius = dp(radiusDp).toFloat()
            setStroke(dp(1), stroke)
        }

    private fun textView(text: String, sizeSp: Float, color: Int, bold: Boolean = false): TextView =
        TextView(this).apply {
            this.text = text
            setTextColor(color)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeSp)
            if (bold) setTypeface(typeface, Typeface.BOLD)
            setLineSpacing(0f, 1.25f)
        }

    private fun actionButton(text: String, bg: Int, textColor: Int = Color.WHITE): Button =
        Button(this).apply {
            this.text = text
            isAllCaps = false
            setTextColor(textColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            backgroundTintList = ColorStateList.valueOf(bg)
            minHeight = dp(44)
        }

    private fun newCard(title: String? = null): LinearLayout {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(12))
            background = rounded(COLOR_CARD, COLOR_BORDER)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = dp(12) }
        }
        if (title != null) {
            card.addView(
                textView(title, 15f, COLOR_ACCENT, true).apply {
                    setPadding(0, 0, 0, dp(8))
                }
            )
        }
        return card
    }

    private fun addFull(parent: LinearLayout, child: View, topMarginDp: Int = 0) {
        parent.addView(
            child,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = dp(topMarginDp) }
        )
    }

    private fun addRow(parent: LinearLayout, children: List<View>, topMarginDp: Int = 8) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        children.forEachIndexed { index, child ->
            val lp = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            if (index > 0) lp.marginStart = dp(8)
            row.addView(child, lp)
        }
        parent.addView(
            row,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = dp(topMarginDp) }
        )
    }

    private fun buildUi() {
        val root = ScrollView(this).apply {
            setBackgroundColor(COLOR_BG)
            isFillViewport = true
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(16), dp(16), dp(32))
        }
        root.addView(
            content,
            android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.WRAP_CONTENT
            )
        )

        // 标题
        content.addView(textView("Vela 固件刷写", 22f, COLOR_TEXT, true))
        content.addView(
            textView("小米手环 9 Pro（n67）· 固件 3.1.190 · lcproto BLE", 12f, COLOR_MUTED).apply {
                setPadding(0, dp(4), 0, dp(12))
            }
        )

        // 风险提示
        val warn = textView(
            "⚠ 高风险操作 / 变砖恢复：\n" +
                "· 仅适用于小米手环 9 Pro（n67）3.1.190。\n" +
                "· 修补镜像 btfix_flash 真机已报告黑屏变砖，已标记为实验性，请勿使用！\n" +
                "· 若手环已黑屏：充电 30 分钟以上，反复扫描 BLE，寻找名称含 FAC 的设备（如 N67-FAC-BT）；\n" +
                "  连上后勾选「急救模式」，用原厂镜像恢复。\n" +
                "· 若提示“启用 lcproto 通知失败”：关闭再打开手机蓝牙 / 重启手机，或换一台没连过手环的手机。\n" +
                "· 急救模式跳过 AT 握手，依次探测 /dev/flash_ap、/dev/flashap、/dev/ap。\n" +
                "· 因刷机造成的数据丢失/设备损坏由操作者自行承担。",
            12.5f,
            COLOR_WARN_TEXT
        ).apply {
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = rounded(COLOR_WARN_BG, COLOR_WARN_BORDER)
        }
        content.addView(
            warn,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = dp(12) }
        )

        // 1. 选择镜像
        val cardImage = newCard("1. 选择镜像")
        radioGroup = RadioGroup(this).apply { orientation = RadioGroup.VERTICAL }
        radioStock = RadioButton(this).apply {
            id = View.generateViewId()
            text = "原厂急救镜像 stock（FAC 恢复 / 恢复原厂，推荐）"
            setTextColor(COLOR_TEXT)
            textSize = 14f
        }
        radioPatch = RadioButton(this).apply {
            id = View.generateViewId()
            text = "修补镜像 btfix_flash（实验性：真机已报告黑屏，勿用）"
            setTextColor(COLOR_WARN_TEXT)
            textSize = 14f
        }
        radioGroup.addView(radioStock)
        radioGroup.addView(radioPatch)
        radioGroup.check(radioStock.id)
        radioGroup.setOnCheckedChangeListener { _, checkedId ->
            if (isBusy) return@setOnCheckedChangeListener
            val stock = checkedId == radioStock.id
            if (stock != selectedStock || imageBytes == null) loadImage(stock)
        }
        addFull(cardImage, radioGroup, 0)
        imageInfoView = textView("正在加载内置原厂急救镜像...", 12.5f, COLOR_MUTED).apply {
            setPadding(dp(10), dp(10), dp(10), dp(10))
            background = rounded(COLOR_CARD, COLOR_BORDER)
        }
        addFull(cardImage, imageInfoView, 8)
        content.addView(cardImage)

        // 2. 连接手环
        val cardConn = newCard("2. 连接手环")
        scanButton = actionButton("扫描手环", COLOR_PRIMARY)
        disconnectButton = actionButton("断开", COLOR_SECONDARY).apply { isEnabled = false }
        addRow(cardConn, listOf(scanButton, disconnectButton), 0)
        scanAllCheck = CheckBox(this).apply {
            text = "扫描全部 BLE 设备（默认；找不到服务过滤时保持勾选）"
            setTextColor(COLOR_TEXT)
            textSize = 13f
            isChecked = true
        }
        addFull(cardConn, scanAllCheck, 8)
        rescueCheck = CheckBox(this).apply {
            text = "急救模式（FAC）：跳过 AT 握手，依次探测 /dev/flash_ap、/dev/flashap、/dev/ap"
            setTextColor(COLOR_WARN_TEXT)
            textSize = 13f
            isChecked = false
        }
        addFull(cardConn, rescueCheck, 6)
        connInfoView = textView("未连接。", 13f, COLOR_MUTED).apply {
            setPadding(0, dp(8), 0, 0)
        }
        addFull(cardConn, connInfoView, 0)
        deviceList = ListView(this).apply {
            divider = ColorDrawable(COLOR_BORDER)
            dividerHeight = dp(1)
            setBackgroundColor(Color.TRANSPARENT)
            isNestedScrollingEnabled = true
        }
        deviceAdapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, deviceLabels)
        deviceList.adapter = deviceAdapter
        addFull(
            cardConn,
            deviceList,
            8
        ).also {
            (deviceList.layoutParams as LinearLayout.LayoutParams).height = dp(170)
        }
        content.addView(cardConn)

        // 3. 刷写
        val cardFlash = newCard("3. 刷写")
        confirmCheck = CheckBox(this).apply {
            text = "我确认已备份数据、了解风险，并选择的是 n67 3.1.190 的镜像。"
            setTextColor(COLOR_TEXT)
            textSize = 13f
        }
        addFull(cardFlash, confirmCheck, 0)
        flashButton = actionButton("开始刷入 /dev/flash_ap", COLOR_DANGER).apply { isEnabled = false }
        addFull(cardFlash, flashButton, 10)
        selfTestButton = actionButton("协议自测（mock 设备，不连手环）", COLOR_SECONDARY).apply {
            isEnabled = false
        }
        addFull(cardFlash, selfTestButton, 8)
        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 0
            progressTintList = ColorStateList.valueOf(COLOR_ACCENT)
            progressBackgroundTintList = ColorStateList.valueOf(COLOR_BORDER)
        }
        addFull(cardFlash, progressBar, 12).also {
            (progressBar.layoutParams as LinearLayout.LayoutParams).height = dp(12)
        }
        statusView = textView("等待开始。", 13f, COLOR_MUTED).apply {
            setPadding(0, dp(6), 0, 0)
        }
        addFull(cardFlash, statusView, 0)
        content.addView(cardFlash)

        // 4. 日志
        val cardLog = newCard("日志")
        logView = textView("", 11f, Color.parseColor("#B8C2D6")).apply {
            typeface = Typeface.MONOSPACE
            setLineSpacing(0f, 1.2f)
            setPadding(dp(8), dp(8), dp(8), dp(8))
            setTextIsSelectable(true)
        }
        logScroll = ScrollView(this).apply {
            background = rounded(COLOR_LOG_BG, COLOR_BORDER)
            isFillViewport = false
            addView(
                logView,
                android.widget.FrameLayout.LayoutParams(
                    android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                    android.widget.FrameLayout.LayoutParams.WRAP_CONTENT
                )
            )
        }
        addFull(cardLog, logScroll, 0).also {
            (logScroll.layoutParams as LinearLayout.LayoutParams).height = dp(220)
        }
        content.addView(cardLog)

        val footer = textView(
            "协议：lcproto 1B7E8251… / 8AC32D3F… · 仅用于互操作与安全研究",
            11f,
            COLOR_MUTED
        ).apply {
            gravity = Gravity.CENTER_HORIZONTAL
        }
        content.addView(footer)

        setContentView(root)

        // 事件绑定
        scanButton.setOnClickListener {
            if (isBusy) return@setOnClickListener
            startScanFlow()
        }
        disconnectButton.setOnClickListener {
            if (isBusy) return@setOnClickListener
            scanGeneration++
            ble.stopScan()
            ble.disconnect()
        }
        rescueCheck.setOnCheckedChangeListener { _, checked ->
            if (checked) {
                if (!selectedStock) {
                    appendLog("已启用急救模式，自动切换到原厂急救镜像")
                    radioStock.isChecked = true
                } else {
                    appendLog("已启用 FAC 急救模式：跳过 AT 握手，依次探测 /dev/flash_ap、/dev/flashap、/dev/ap")
                }
            }
            updateButtons()
        }
        deviceList.setOnItemClickListener { _, _, position, _ ->
            if (isBusy) return@setOnItemClickListener
            val d = displayedDevices.getOrNull(position) ?: return@setOnItemClickListener
            scanGeneration++
            ble.stopScan()
            val isFac = d.name.contains("FAC", ignoreCase = true)
            if (isFac) {
                appendLog("检测到 FAC 急救设备：${d.name.ifBlank { "(未命名)" }}（${d.address}）")
                if (!rescueCheck.isChecked) {
                    rescueCheck.isChecked = true
                } else if (!selectedStock) {
                    radioStock.isChecked = true
                }
            }
            bleConnected = false
            val prefix = if (isFac) "正在连接 FAC 急救设备" else "正在连接"
            connInfoView.text = "$prefix ${d.name.ifBlank { d.address }} ..."
            appendLog("选择设备：${d.name.ifBlank { "(未命名)" }}（${d.address}）")
            ble.connect(d.device)
            updateButtons()
        }
        confirmCheck.setOnCheckedChangeListener { _, _ -> updateButtons() }
        flashButton.setOnClickListener { if (!isBusy) startFlash() }
        selfTestButton.setOnClickListener { if (!isBusy) runSelfTest() }
    }

    private class ColorDrawable(color: Int) : android.graphics.drawable.ColorDrawable(color)

    // ────────────────────────── 日志/状态 ──────────────────────────

    private fun appendLog(msg: String) {
        if (!::logView.isInitialized) return
        val time = DateFormat.format("HH:mm:ss", System.currentTimeMillis())
        logView.append("[$time] $msg\n")
        if (logView.length() > 40000) {
            logView.text = logView.text.subSequence(logView.length() - 20000, logView.length())
        }
        logScroll.post { logScroll.fullScroll(View.FOCUS_DOWN) }
    }

    private fun showDialog(title: String, message: String) {
        if (isFinishing) return
        AlertDialog.Builder(this)
            .setTitle(title)
            .setMessage(message)
            .setPositiveButton("知道了", null)
            .show()
    }

    private fun updateButtons() {
        if (!::flashButton.isInitialized) return
        val busy = isBusy
        val rescue = rescueCheck.isChecked
        val canFlash = bleConnected && imageBytes != null && imageShaOk &&
            imageInfo?.ok == true && confirmCheck.isChecked && !busy && !imageLoading &&
            (!rescue || selectedStock)
        flashButton.isEnabled = canFlash
        scanButton.isEnabled = !busy
        disconnectButton.isEnabled = bleConnected && !busy
        scanAllCheck.isEnabled = !busy
        rescueCheck.isEnabled = !busy && !imageLoading
        radioPatch.isEnabled = !busy && !imageLoading
        radioStock.isEnabled = !busy && !imageLoading
        confirmCheck.isEnabled = !busy && !imageLoading
        selfTestButton.isEnabled = !busy && !imageLoading && imageBytes != null && imageShaOk
    }

    // ────────────────────────── 镜像加载/校验 ──────────────────────────

    private fun loadImage(stock: Boolean) {
        selectedStock = stock
        val gen = ++loadGeneration
        imageLoading = true
        imageBytes = null
        imageInfo = null
        imageShaOk = false
        val assetName = if (stock) STOCK_ASSET else PATCH_ASSET
        val expectedSha = if (stock) STOCK_SHA else PATCH_SHA
        imageInfoView.text = "正在加载并校验 $assetName ..."
        imageInfoView.setTextColor(COLOR_MUTED)
        imageInfoView.background = rounded(COLOR_CARD, COLOR_BORDER)
        updateButtons()

        executor.execute {
            var bytes: ByteArray? = null
            var info: LcProto.ImageInfo? = null
            var shaOk = false
            var error: String? = null
            try {
                val b = assets.open(assetName).use { it.readBytes() }
                val sha = sha256Hex(b)
                shaOk = sha.equals(expectedSha, ignoreCase = true)
                info = LcProto.validateImage(b)
                bytes = b
                if (!shaOk) {
                    error = "SHA-256 不匹配（$sha）"
                } else if (!info.ok) {
                    error = "镜像自检失败：${info.reason}"
                }
            } catch (e: Exception) {
                error = "读取内置镜像失败：${e.message}"
            }
            ui.post {
                if (gen != loadGeneration) return@post
                imageLoading = false
                if (error == null && bytes != null && info != null) {
                    imageBytes = bytes
                    imageInfo = info
                    imageName = assetName
                    imageShaOk = shaOk
                    imageInfoView.setTextColor(COLOR_OK_TEXT)
                    imageInfoView.background = rounded(COLOR_OK_BG, COLOR_OK_BORDER)
                    val magic0Label = when {
                        info.isFlashMagic -> "flash 变体 1cec57be"
                        info.isSourceMagic -> "源格式 ffffffff（急救/OTA 用）"
                        else -> "未知"
                    }
                    imageInfoView.text =
                        "✔ $assetName\n" +
                            "大小：${bytes.size} 字节（头内 size=${info.size}）\n" +
                            "0x800 magic：0x${info.magic.toString(16)}（deaddead）\n" +
                            "0x804 CRC：0x${info.storedCrc.toString(16)}，计算值 0x${info.calcCrc.toString(16)}\n" +
                            "0x000 magic：0x${info.magic0.toString(16).padStart(8, '0')}（$magic0Label）\n" +
                            "SHA-256：通过\n" +
                            "镜像自检通过。"
                    appendLog("已加载 $assetName：size=${bytes.size} crc=0x${info.storedCrc.toString(16)}，自检通过")
                    if (pendingSelfTest) {
                        pendingSelfTest = false
                        runSelfTest()
                    }
                } else {
                    imageBytes = null
                    imageInfo = info
                    imageName = assetName
                    imageShaOk = false
                    imageInfoView.setTextColor(COLOR_ERR_TEXT)
                    imageInfoView.background = rounded(COLOR_ERR_BG, COLOR_ERR_BORDER)
                    imageInfoView.text = "✘ $assetName\n$error\n请勿刷入！"
                    appendLog("镜像校验失败：$error")
                    if (pendingSelfTest) {
                        pendingSelfTest = false
                        appendLog("自测跳过：镜像校验失败")
                    }
                }
                updateButtons()
            }
        }
    }

    private fun sha256Hex(data: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(data)
        val sb = StringBuilder(digest.size * 2)
        for (b in digest) {
            val v = b.toInt() and 0xFF
            sb.append(v.toString(16).padStart(2, '0'))
        }
        return sb.toString()
    }

    // ────────────────────────── 扫描/连接 ──────────────────────────

    private fun requiredPermissions(): Array<String> {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            arrayOf(
                Manifest.permission.BLUETOOTH_SCAN,
                Manifest.permission.BLUETOOTH_CONNECT
            )
        } else {
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
        }
    }

    private fun hasPermissions(): Boolean =
        requiredPermissions().all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun startScanFlow() {
        if (!hasPermissions()) {
            requestPermissions(requiredPermissions(), REQ_PERMISSIONS)
            return
        }
        doStartScan()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_PERMISSIONS) {
            if (hasPermissions()) {
                doStartScan()
            } else {
                appendLog("缺少蓝牙权限，无法扫描手环")
                Toast.makeText(this, "需要蓝牙权限才能扫描手环", Toast.LENGTH_SHORT).show()
            }
        }
    }

    private fun doStartScan() {
        scanDevices.clear()
        displayedDevices.clear()
        deviceLabels.clear()
        deviceAdapter.notifyDataSetChanged()
        connInfoView.text = "正在扫描 BLE 设备（约 12 秒）..."
        val all = scanAllCheck.isChecked
        appendLog("开始扫描（${if (all) "全部 BLE 设备" else "仅 lcproto 服务"}）...")
        scanGeneration++
        val gen = scanGeneration
        ui.postDelayed({
            if (gen == scanGeneration && !bleConnected && !isBusy) {
                connInfoView.text = "扫描结束。点击列表中的手环进行连接。"
                appendLog("扫描结束。")
            }
        }, 12200)
        ble.startScan(
            all,
            { dev -> ui.post { onScanDevice(dev) } },
            { err ->
                ui.post {
                    appendLog("扫描失败：$err")
                    connInfoView.text = "扫描失败：$err"
                }
            }
        )
    }

    private fun onScanDevice(dev: ScanDevice) {
        val old = scanDevices[dev.address]
        if (old == null || dev.rssi > old.rssi || old.name.isBlank()) {
            scanDevices[dev.address] = dev
            rebuildDeviceList()
        }
    }

    private fun rebuildDeviceList() {
        val sorted = scanDevices.values.sortedWith(
            compareByDescending<ScanDevice> { it.hasService }.thenByDescending { it.rssi }
        )
        displayedDevices.clear()
        displayedDevices.addAll(sorted)
        deviceLabels.clear()
        for (d in sorted) {
            val label = buildString {
                append(d.name.ifBlank { "(未命名)" })
                append("  ")
                append(d.address)
                append("  RSSI ")
                append(d.rssi)
                if (d.hasService) append("  [lcproto]")
            }
            deviceLabels.add(label)
        }
        deviceAdapter.notifyDataSetChanged()
    }

    // ────────────────────────── 刷写/自测 ──────────────────────────

    private fun startFlash() {
        val bytes = imageBytes ?: return
        val info = imageInfo ?: return
        if (!info.ok || !imageShaOk) {
            appendLog("镜像校验未通过，禁止刷写")
            return
        }
        if (!bleConnected) {
            appendLog("手环未连接，无法刷写")
            return
        }
        if (!confirmCheck.isChecked) {
            appendLog("请先勾选风险确认")
            return
        }
        if (rescueCheck.isChecked && !selectedStock) {
            appendLog("急救模式必须使用原厂急救镜像")
            return
        }
        if (!selectedStock) {
            AlertDialog.Builder(this)
                .setTitle("警告：实验性修补镜像")
                .setMessage("btfix_flash 在真机已报告刷后黑屏变砖。\n确认仍要刷入 $imageName 吗？")
                .setNegativeButton("取消", null)
                .setPositiveButton("仍要继续") { _, _ -> confirmAndFlash(bytes) }
                .show()
        } else {
            confirmAndFlash(bytes)
        }
    }

    private fun confirmAndFlash(bytes: ByteArray) {
        val rescue = rescueCheck.isChecked
        val modeLine = if (rescue) {
            "模式：FAC 急救恢复（跳过 AT 握手，依次探测 /dev/flash_ap、/dev/flashap、/dev/ap）"
        } else {
            "模式：正常模式（AT 握手 + 探测 /dev/flash_ap）"
        }
        AlertDialog.Builder(this)
            .setTitle(if (rescue) "确认急救恢复" else "确认刷写 /dev/flash_ap")
            .setMessage(
                "$modeLine\n将把 $imageName（${bytes.size} 字节）写入手环并重启。\n\n" +
                    "刷写期间请保持手环靠近、不要锁屏/切后台。\n确认继续？"
            )
            .setNegativeButton("取消", null)
            .setPositiveButton("继续刷写") { _, _ -> doFlash(bytes, rescue) }
            .show()
    }

    private fun doFlash(bytes: ByteArray, rescue: Boolean) {
        flashing = true
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        progressBar.progress = 0
        statusView.text = if (rescue) "准备急救恢复..." else "准备刷写..."
        ble.clearEvents()
        updateButtons()
        appendLog(
            if (rescue) "开始急救恢复：${bytes.size} 字节，候选路径 $RESCUE_PATHS"
            else "开始刷写：${bytes.size} 字节 -> /dev/flash_ap"
        )

        executor.execute {
            try {
                val res = Flasher.flash(
                    transport = ble.transport,
                    image = bytes,
                    path = "/dev/flash_ap",
                    timeoutMs = 20000,
                    onProgress = { off, total ->
                        val pct = if (total > 0) (off * 100L / total).toInt() else 0
                        ui.post {
                            progressBar.progress = pct
                            statusView.text = "已发送 $off / $total 字节（$pct%）"
                        }
                    },
                    log = { msg -> ui.post { appendLog(msg) } },
                    sendAtHandshake = !rescue,
                    candidatePaths = if (rescue) RESCUE_PATHS else null
                )
                ui.post {
                    progressBar.progress = 100
                    statusView.text = "刷写完成，手环正在重启。请等待约 10–20 秒后重新开机。"
                    appendLog("刷写流程结束：$res")
                    showDialog(
                        "刷写完成",
                        "镜像已发送完成，手环正在重启。\n请等待 10–20 秒后检查手环是否能正常开机。"
                    )
                }
            } catch (e: Exception) {
                ui.post {
                    statusView.text = "刷写失败：${e.message}"
                    appendLog("刷写失败：${e.message}")
                    showDialog(
                        "刷写失败",
                        "${e.message}\n\n如果设备仍可启动，可尝试用原厂镜像重新刷写恢复；" +
                            "如果无法启动，请使用急救/恢复模式。"
                    )
                }
            } finally {
                ui.post {
                    flashing = false
                    window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    updateButtons()
                }
            }
        }
    }

    private fun runSelfTest() {
        if (isBusy) return
        val bytes = imageBytes
        if (bytes == null || !imageShaOk) {
            appendLog("自测需要先加载通过校验的镜像")
            return
        }
        val rescue = rescueCheck.isChecked
        val expectedCommands = if (rescue) {
            listOf("PROBE", "OPEN", "REBOOT")
        } else {
            listOf("START", "PROBE", "OPEN", "REBOOT")
        }
        selfTesting = true
        updateButtons()
        statusView.text = if (rescue) "协议自测中（FAC 急救模式，mock 设备）..." else "协议自测中（mock 设备）..."
        progressBar.progress = 0
        appendLog("开始协议自测（${if (rescue) "FAC 急救模式" else "正常模式"}，mock 设备，镜像 $imageName，${bytes.size} 字节）...")

        executor.execute {
            try {
                val mock = MockTransport(corruptOnceAt = 7)
                val res = Flasher.flash(
                    transport = mock,
                    image = bytes,
                    path = "/dev/flash_ap",
                    timeoutMs = 5000,
                    log = { msg -> ui.post { appendLog("[自测] $msg") } },
                    sendAtHandshake = !rescue,
                    candidatePaths = if (rescue) RESCUE_PATHS else null
                )
                val received = mock.received
                val ok = res.ok && res.completed && res.bytesSent == bytes.size &&
                    received != null && received.contentEquals(bytes) && mock.rebooted &&
                    mock.commands == expectedCommands &&
                    mock.probedPath == "/dev/flash_ap" && mock.openedPath == "/dev/flash_ap"
                ui.post {
                    progressBar.progress = 100
                    if (ok) {
                        statusView.text =
                            "自测通过：${res.bytesSent} 字节 / ${res.chunks} 块，mock 设备逐字节一致，已发送重启命令。"
                        appendLog(
                            "自测通过：${res.bytesSent} 字节 / ${res.chunks} 块，逐字节一致，reboot=${mock.rebooted}，commands=${mock.commands}"
                        )
                    } else {
                        statusView.text = "自测失败：结果不一致"
                        appendLog("自测失败：$res rebooted=${mock.rebooted} commands=${mock.commands} receivedLen=${received?.size}")
                    }
                }
            } catch (e: Exception) {
                ui.post {
                    statusView.text = "自测失败：${e.message}"
                    appendLog("自测失败：${e.message}")
                }
            } finally {
                ui.post {
                    selfTesting = false
                    updateButtons()
                }
            }
        }
    }
}
