package com.velamusic.packer;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.OpenableColumns;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Vela音乐打包：挑选歌曲 -> 重新打包手表快应用 RPK（写入曲目并重新签名）-> 保存到 Download。
 *
 * 注意：这里刻意不使用匿名内部类（lambda 也不用），因为 build-tools 34 的 D8 8.2.2
 * 处理 JDK 21 javac 生成的嵌套匿名类时会抛 NullPointerException。
 */
public final class MainActivity extends Activity implements View.OnClickListener {
    private static final int REQ_PICK = 1001;

    private final List<Uri> uris = new ArrayList<>();
    private final List<String> names = new ArrayList<>();

    private TextView selectedView;
    private TextView statusView;
    private Button pickBtn;
    private Button buildBtn;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(buildUi());
        refreshSelected();
        statusView.setText("就绪。请选择歌曲后生成手表安装包。");
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.rgb(245, 246, 250));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(24), dp(20), dp(24));
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText("Vela 音乐 · 手表安装包生成器");
        title.setTextSize(22f);
        title.setTextColor(Color.rgb(20, 22, 30));
        title.setGravity(Gravity.START);
        root.addView(title);

        TextView intro = new TextView(this);
        intro.setText(
                "1. 点「选择歌曲」，可选多首 MP3/WAV/OGG（推荐 MP3）。\n" +
                "2. 点「生成手表安装包」，应用会把歌曲写入 Vela音乐 RPK 并重新签名。\n" +
                "3. 生成的文件保存到手机 Download 目录，用 AstroBox / 表盘自定义工具安装到手环。\n" +
                "4. 手环上先在系统设置里配对蓝牙耳机，再打开 Vela音乐 播放。");
        intro.setTextSize(14f);
        intro.setTextColor(Color.rgb(70, 74, 86));
        intro.setLineSpacing(0f, 1.25f);
        intro.setPadding(0, dp(12), 0, dp(16));
        root.addView(intro);

        pickBtn = new Button(this);
        pickBtn.setText("选择歌曲");
        pickBtn.setOnClickListener(this);
        root.addView(pickBtn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        buildBtn = new Button(this);
        buildBtn.setText("生成手表安装包（RPK）");
        buildBtn.setOnClickListener(this);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        blp.topMargin = dp(8);
        root.addView(buildBtn, blp);

        TextView selTitle = new TextView(this);
        selTitle.setText("已选歌曲");
        selTitle.setTextSize(14f);
        selTitle.setTextColor(Color.rgb(120, 124, 136));
        selTitle.setPadding(0, dp(18), 0, dp(4));
        root.addView(selTitle);

        selectedView = new TextView(this);
        selectedView.setTextSize(14f);
        selectedView.setTextColor(Color.rgb(25, 28, 36));
        selectedView.setLineSpacing(0f, 1.2f);
        root.addView(selectedView);

        TextView statusTitle = new TextView(this);
        statusTitle.setText("状态");
        statusTitle.setTextSize(14f);
        statusTitle.setTextColor(Color.rgb(120, 124, 136));
        statusTitle.setPadding(0, dp(18), 0, dp(4));
        root.addView(statusTitle);

        statusView = new TextView(this);
        statusView.setTextSize(14f);
        statusView.setTextColor(Color.rgb(25, 28, 36));
        statusView.setLineSpacing(0f, 1.25f);
        root.addView(statusView);

        TextView note = new TextView(this);
        note.setText("\n说明：本工具只负责把歌曲打包进快应用；蓝牙耳机配对由手环系统原生耳机页完成，第三方快应用无法自行扫描/配对经典蓝牙。");
        note.setTextSize(12f);
        note.setTextColor(Color.rgb(130, 134, 146));
        root.addView(note);

        return scroll;
    }

    @Override
    public void onClick(View v) {
        if (v == pickBtn) {
            pickSongs();
        } else if (v == buildBtn) {
            buildPackage();
        }
    }

    private void pickSongs() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("audio/*");
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            startActivityForResult(intent, REQ_PICK);
        } catch (Exception e) {
            toast("无法打开文件选择器：" + e);
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_PICK || resultCode != RESULT_OK || data == null) return;
        uris.clear();
        names.clear();
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i = 0; i < clip.getItemCount(); i++) addUri(clip.getItemAt(i).getUri());
        } else if (data.getData() != null) {
            addUri(data.getData());
        }
        refreshSelected();
        statusView.setText(uris.isEmpty() ? "未选择歌曲。" : "已选择 " + uris.size() + " 首歌曲。");
    }

    private void addUri(Uri uri) {
        if (uri == null) return;
        try {
            getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (Exception ignored) {}
        uris.add(uri);
        names.add(queryDisplayName(uri));
    }

    private String queryDisplayName(Uri uri) {
        try (Cursor c = getContentResolver().query(uri,
                new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) {
                    String s = c.getString(idx);
                    if (s != null && !s.isEmpty()) return s;
                }
            }
        } catch (Exception ignored) {}
        String last = uri.getLastPathSegment();
        return last != null ? last : "song.mp3";
    }

    private void refreshSelected() {
        if (uris.isEmpty()) {
            selectedView.setText("（尚未选择）");
            return;
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < names.size(); i++) {
            sb.append(i + 1).append(". ").append(names.get(i)).append('\n');
        }
        selectedView.setText(sb.toString().trim());
    }

    private void buildPackage() {
        if (uris.isEmpty()) {
            toast("请先选择歌曲");
            return;
        }
        final List<Uri> u = new ArrayList<>(uris);
        final List<String> n = new ArrayList<>(names);
        pickBtn.setEnabled(false);
        buildBtn.setEnabled(false);
        statusView.setText("正在读取歌曲并生成安装包，请稍候…");
        new Thread(new PackTask(this, u, n), "vela-pack").start();
    }

    private void doPack(List<Uri> u, List<String> n) {
        try {
            byte[] template = readAsset("template.rpk");
            byte[] keyDer = readAsset("debug_pkcs8.der");
            byte[] certDer = readAsset("debug_cert.der");

            PrivateKey key = KeyFactory.getInstance("RSA")
                    .generatePrivate(new PKCS8EncodedKeySpec(keyDer));
            X509Certificate cert = (X509Certificate) CertificateFactory.getInstance("X.509")
                    .generateCertificate(new ByteArrayInputStream(certDer));

            List<Song> songs = new ArrayList<>();
            for (int i = 0; i < u.size(); i++) {
                byte[] data = readUri(u.get(i));
                if (data == null || data.length == 0) {
                    throw new IOException("无法读取：" + n.get(i));
                }
                String display = n.get(i);
                int dot = display.lastIndexOf('.');
                String title = dot > 0 ? display.substring(0, dot) : display;
                String ext = dot > 0 ? display.substring(dot) : ".mp3";
                songs.add(new Song(title, ext, data));
            }

            int versionCode = 1 + (int) ((System.currentTimeMillis() / 1000L) % 2000000000L);
            String versionName = "1.0." + (versionCode % 100000);

            byte[] rpk = RpkPacker.pack(template, songs, key, cert, versionCode, versionName);
            String filename = "VelaMusic_"
                    + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(new Date()) + ".rpk";
            String where = savePackage(filename, rpk);
            String msg = "生成成功！\n文件：" + filename
                    + "\n大小：" + (rpk.length / 1024) + " KB"
                    + "\n位置：" + where
                    + "\n\n用 AstroBox / 表盘自定义工具安装到手环即可。";
            runOnUiThread(new UiTask(this, msg, true, "安装包已生成"));
        } catch (Throwable t) {
            runOnUiThread(new UiTask(this, "生成失败：" + t, false, "生成失败：" + t.getMessage()));
        }
    }

    void onPackDone(String msg, boolean ok, String toastMsg) {
        pickBtn.setEnabled(true);
        buildBtn.setEnabled(true);
        statusView.setText(msg);
        toast(toastMsg);
    }

    private static final class PackTask implements Runnable {
        private final MainActivity activity;
        private final List<Uri> uris;
        private final List<String> names;

        PackTask(MainActivity activity, List<Uri> uris, List<String> names) {
            this.activity = activity;
            this.uris = uris;
            this.names = names;
        }

        @Override
        public void run() {
            activity.doPack(uris, names);
        }
    }

    private static final class UiTask implements Runnable {
        private final MainActivity activity;
        private final String msg;
        private final boolean ok;
        private final String toastMsg;

        UiTask(MainActivity activity, String msg, boolean ok, String toastMsg) {
            this.activity = activity;
            this.msg = msg;
            this.ok = ok;
            this.toastMsg = toastMsg;
        }

        @Override
        public void run() {
            activity.onPackDone(msg, ok, toastMsg);
        }
    }

    private String savePackage(String filename, byte[] data) throws IOException {
        if (Build.VERSION.SDK_INT >= 29) {
            return DownloadsQ.save(getContentResolver(), filename, data);
        } else {
            File dir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
            if (dir == null) dir = getFilesDir();
            if (!dir.exists() && !dir.mkdirs()) throw new IOException("mkdir failed: " + dir);
            File f = new File(dir, filename);
            try (FileOutputStream fos = new FileOutputStream(f)) {
                fos.write(data);
            }
            return f.getAbsolutePath();
        }
    }

    private byte[] readAsset(String name) throws IOException {
        try (InputStream in = getAssets().open(name)) {
            return readAll(in);
        }
    }

    private byte[] readUri(Uri uri) throws IOException {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) throw new IOException("openInputStream returned null");
            return readAll(in);
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        return bos.toByteArray();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }
}