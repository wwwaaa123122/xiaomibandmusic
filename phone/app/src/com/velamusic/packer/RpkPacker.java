package com.velamusic.packer;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.zip.Inflater;

/**
 * Repacks the bundled watch RPK with a new song list and re-signs it using the
 * aiot-toolkit debug key, producing an installable package on the phone.
 *
 * Layout follows aiot-toolkit's ZipUtil/SignUtil:
 *   - hash.json (inside META-INF/CERT) lists SHA-256 of every file except CERT
 *   - META-INF/CERT is itself a zip { hash.json } plus an RPK signature block
 *   - the main RPK zip contains signed CERT + all files, with its own signature
 */
public final class RpkPacker {
    private RpkPacker() {}

    public static byte[] pack(byte[] template, List<Song> songs, PrivateKey key,
                              X509Certificate cert, int versionCode, String versionName)
            throws Exception {
        LinkedHashMap<String, byte[]> src = readZipFiles(template);

        // Remove old songs and playlist; CERT is excluded by readZipFiles and rebuilt.
        List<String> remove = new ArrayList<>();
        for (String name : src.keySet()) {
            if (name.startsWith("common/music/") || name.equals("common/playlist.json")) {
                remove.add(name);
            }
        }
        for (String name : remove) src.remove(name);

        if (src.containsKey("manifest.json")) {
            src.put("manifest.json", bumpManifest(src.get("manifest.json"), versionCode, versionName));
        }
        if (src.containsKey("manifest-watch.json")) {
            src.put("manifest-watch.json", bumpManifest(src.get("manifest-watch.json"), versionCode, versionName));
        }

        // Build playlist + song entries.
        StringBuilder json = new StringBuilder();
        json.append("[");
        LinkedHashMap<String, byte[]> newMusic = new LinkedHashMap<>();
        for (int i = 0; i < songs.size(); i++) {
            Song s = songs.get(i);
            String ext = normalizeExt(s.ext);
            String name = String.format(Locale.US, "track_%03d%s", i + 1, ext);
            String path = "common/music/" + name;
            newMusic.put(path, s.data);
            if (i > 0) json.append(",");
            json.append("\n  {")
                    .append("\"id\":").append(i).append(",")
                    .append("\"title\":\"").append(esc(s.title)).append("\",")
                    .append("\"artist\":\"").append(esc(s.artist)).append("\",")
                    .append("\"album\":\"").append(esc(s.album)).append("\",")
                    .append("\"url\":\"/").append(path).append("\",")
                    .append("\"duration\":0")
                    .append("}");
        }
        json.append("\n]");
        byte[] playlist = json.toString().getBytes(StandardCharsets.UTF_8);

        // Insert new music + playlist where the old common/music/* used to be (after the
        // last existing "common/" file) so the entry order stays close to aiot's.
        LinkedHashMap<String, byte[]> ordered = new LinkedHashMap<>();
        int insertAfter = -1;
        int idx = 0;
        for (String name : src.keySet()) {
            if (name.startsWith("common/")) insertAfter = idx;
            idx++;
        }
        idx = 0;
        boolean inserted = false;
        for (Map.Entry<String, byte[]> e : src.entrySet()) {
            ordered.put(e.getKey(), e.getValue());
            if (!inserted && idx == insertAfter) {
                ordered.putAll(newMusic);
                ordered.put("common/playlist.json", playlist);
                inserted = true;
            }
            idx++;
        }
        if (!inserted) {
            ordered.putAll(newMusic);
            ordered.put("common/playlist.json", playlist);
        }

        // hash.json for META-INF/CERT (all files except CERT)
        LinkedHashMap<String, String> digests = new LinkedHashMap<>();
        for (Map.Entry<String, byte[]> e : ordered.entrySet()) {
            digests.put(e.getKey(), hex(sha256(e.getValue())));
        }
        byte[] hashJson = buildHashJson(digests).getBytes(StandardCharsets.UTF_8);

        ZipBuilder certBuilder = new ZipBuilder();
        certBuilder.addFile("hash.json", hashJson);
        byte[] certUnsigned = certBuilder.build();

        List<RpkSigner.FileHash> certFiles = new ArrayList<>();
        certFiles.add(new RpkSigner.FileHash("hash.json", sha256(certUnsigned)));
        byte[] certSigned = RpkSigner.sign(certUnsigned, certFiles, key, cert);

        ZipBuilder mainBuilder = new ZipBuilder();
        mainBuilder.setComment(buildComment());
        mainBuilder.addFile("META-INF/CERT", certSigned);
        for (Map.Entry<String, byte[]> e : ordered.entrySet()) {
            mainBuilder.addFile(e.getKey(), e.getValue());
        }
        byte[] mainUnsigned = mainBuilder.build();

        List<RpkSigner.FileHash> mainFiles = new ArrayList<>();
        mainFiles.add(new RpkSigner.FileHash("META-INF/CERT", sha256(certSigned)));
        for (Map.Entry<String, byte[]> e : ordered.entrySet()) {
            mainFiles.add(new RpkSigner.FileHash(e.getKey(), sha256(e.getValue())));
        }
        return RpkSigner.sign(mainUnsigned, mainFiles, key, cert);
    }

    private static byte[] bumpManifest(byte[] data, int versionCode, String versionName) {
        String s = new String(data, StandardCharsets.UTF_8);
        s = s.replaceAll("\"versionCode\"\\s*:\\s*\\d+", "\"versionCode\": " + versionCode);
        s = s.replaceAll("\"versionName\"\\s*:\\s*\"[^\"]*\"",
                "\"versionName\": \"" + versionName.replace("\"", "") + "\"");
        return s.getBytes(StandardCharsets.UTF_8);
    }

    private static String normalizeExt(String ext) {
        if (ext == null) return ".mp3";
        ext = ext.toLowerCase(Locale.US);
        if (!ext.startsWith(".")) ext = "." + ext;
        return ext.matches("\\.[a-z0-9]{1,5}") ? ext : ".mp3";
    }

    private static String esc(String s) {
        if (s == null) return "";
        StringBuilder b = new StringBuilder(s.length() + 8);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '\\': b.append("\\\\"); break;
                case '"': b.append("\\\""); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format(Locale.US, "\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.toString();
    }

    private static String buildHashJson(LinkedHashMap<String, String> digests) {
        StringBuilder sb = new StringBuilder();
        sb.append("{\"algorithm\":\"SHA-256\",\"digests\":{");
        boolean first = true;
        for (Map.Entry<String, String> e : digests.entrySet()) {
            if (!first) sb.append(",");
            first = false;
            sb.append("\"").append(esc(e.getKey())).append("\":\"").append(e.getValue()).append("\"");
        }
        sb.append("}}");
        return sb.toString();
    }

    private static String buildComment() {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return "{\"toolkit\":\"2.0.5\",\"timeStamp\":\"" + f.format(new Date())
                + "\",\"node\":\"android\",\"platform\":\"android\",\"arch\":\"arm64\",\"component\":true}";
    }

    private static LinkedHashMap<String, byte[]> readZipFiles(byte[] zip) throws Exception {
        int eocd = findEocd(zip);
        if (eocd < 0) throw new IllegalArgumentException("template is not a zip");
        int cdOffset = RpkSigner.le32(zip, eocd + 16);
        int count = u16(zip, eocd + 10);
        LinkedHashMap<String, byte[]> out = new LinkedHashMap<>();
        int p = cdOffset;
        for (int i = 0; i < count; i++) {
            if (RpkSigner.le32(zip, p) != 0x02014b50) throw new IllegalArgumentException("bad central entry");
            int method = u16(zip, p + 10);
            int csize = RpkSigner.le32(zip, p + 20);
            int usize = RpkSigner.le32(zip, p + 24);
            int nlen = u16(zip, p + 28);
            int elen = u16(zip, p + 30);
            int clen = u16(zip, p + 32);
            int local = RpkSigner.le32(zip, p + 42);
            String name = new String(zip, p + 46, nlen, StandardCharsets.UTF_8);
            p += 46 + nlen + elen + clen;
            if (name.endsWith("/")) continue;
            if (name.equals("META-INF/CERT")) continue;
            int lnlen = u16(zip, local + 26);
            int lelen = u16(zip, local + 28);
            int dataOff = local + 30 + lnlen + lelen;
            byte[] content;
            if (method == 0) {
                content = Arrays.copyOfRange(zip, dataOff, dataOff + usize);
            } else if (method == 8) {
                content = inflate(zip, dataOff, csize, usize);
            } else {
                throw new IllegalArgumentException("unsupported zip method " + method + " for " + name);
            }
            out.put(name, content);
        }
        return out;
    }

    private static byte[] inflate(byte[] src, int off, int len, int usize) throws Exception {
        if (usize == 0) return new byte[0];
        Inflater inf = new Inflater(true);
        inf.setInput(src, off, len);
        byte[] out = new byte[usize];
        int pos = 0;
        while (pos < usize) {
            int n = inf.inflate(out, pos, usize - pos);
            if (n == 0) {
                if (inf.finished() || inf.needsInput()) break;
            }
            pos += n;
        }
        inf.end();
        if (pos != usize) throw new IllegalArgumentException("inflate size mismatch");
        return out;
    }

    private static int findEocd(byte[] b) {
        for (int i = b.length - 22; i >= 0; i--) {
            if (RpkSigner.le32(b, i) == 0x06054b50) return i;
        }
        return -1;
    }

    private static int u16(byte[] b, int off) {
        return (b[off] & 0xff) | ((b[off + 1] & 0xff) << 8);
    }

    private static byte[] sha256(byte[] data) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(data);
    }

    private static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.length * 2);
        for (byte x : b) sb.append(String.format(Locale.US, "%02x", x & 0xff));
        return sb.toString();
    }
}