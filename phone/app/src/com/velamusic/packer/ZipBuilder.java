package com.velamusic.packer;

import java.io.ByteArrayOutputStream;
import java.util.Calendar;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.zip.CRC32;
import java.util.zip.Deflater;

/**
 * Minimal ZIP writer that mirrors JSZip's output layout used by aiot-toolkit:
 * no data descriptors, version-made-by 0x14, version-needed 10, DEFLATE level 9,
 * directory entries before their first child.
 */
public final class ZipBuilder {
    private static final class Entry {
        String name;
        byte[] data;
        boolean dir;
        int method;
        long crc;
        int csize;
        int usize;
        int dosTime;
        int dosDate;
        int localOffset;
    }

    private final Map<String, Entry> entries = new LinkedHashMap<>();
    private byte[] comment = new byte[0];

    public void setComment(String text) {
        comment = text == null ? new byte[0] : text.getBytes(java.nio.charset.StandardCharsets.UTF_8);
    }

    public void addDir(String name) {
        if (!name.endsWith("/")) name = name + "/";
        if (!entries.containsKey(name)) {
            Entry e = new Entry();
            e.name = name;
            e.dir = true;
            e.method = 0;
            entries.put(name, e);
        }
    }

    public void addFile(String name, byte[] data) {
        int slash = name.lastIndexOf('/');
        if (slash > 0) {
            String[] parts = name.substring(0, slash).split("/");
            StringBuilder cur = new StringBuilder();
            for (String p : parts) {
                if (p.isEmpty()) continue;
                cur.append(p).append('/');
                addDir(cur.toString());
            }
        }
        Entry e = new Entry();
        e.name = name;
        e.data = data;
        e.dir = false;
        e.method = 8;
        entries.put(name, e);
    }

    public byte[] build() throws Exception {
        Calendar cal = Calendar.getInstance();
        int year = cal.get(Calendar.YEAR);
        int dosTime = (cal.get(Calendar.HOUR_OF_DAY) << 11)
                | (cal.get(Calendar.MINUTE) << 5)
                | (cal.get(Calendar.SECOND) / 2);
        int dosDate = ((year - 1980) << 9)
                | ((cal.get(Calendar.MONTH) + 1) << 5)
                | cal.get(Calendar.DAY_OF_MONTH);

        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int count = 0;

        for (Entry e : entries.values()) {
            byte[] name = e.name.getBytes(java.nio.charset.StandardCharsets.UTF_8);
            e.dosTime = dosTime;
            e.dosDate = dosDate;
            byte[] payload;
            if (e.dir) {
                e.method = 0;
                e.crc = 0;
                e.csize = 0;
                e.usize = 0;
                payload = new byte[0];
            } else {
                e.usize = e.data.length;
                CRC32 crc = new CRC32();
                crc.update(e.data);
                e.crc = crc.getValue();
                Deflater def = new Deflater(9, true);
                def.setInput(e.data);
                def.finish();
                ByteArrayOutputStream comp = new ByteArrayOutputStream(Math.max(64, e.data.length / 2));
                byte[] buf = new byte[8192];
                while (!def.finished()) {
                    int n = def.deflate(buf);
                    if (n > 0) comp.write(buf, 0, n);
                }
                def.end();
                payload = comp.toByteArray();
                e.csize = payload.length;
                e.method = 8;
            }

            e.localOffset = out.size();
            writeInt(out, 0x04034b50);
            writeShort(out, 10);
            writeShort(out, 0);
            writeShort(out, e.method);
            writeShort(out, dosTime);
            writeShort(out, dosDate);
            writeInt(out, (int) e.crc);
            writeInt(out, e.csize);
            writeInt(out, e.usize);
            writeShort(out, name.length);
            writeShort(out, 0);
            out.write(name);
            out.write(payload);
            count++;
        }

        int cdOffset = out.size();
        for (Entry e : entries.values()) {
            byte[] name = e.name.getBytes(java.nio.charset.StandardCharsets.UTF_8);
            writeInt(out, 0x02014b50);
            writeShort(out, 0x14);
            writeShort(out, 10);
            writeShort(out, 0);
            writeShort(out, e.method);
            writeShort(out, e.dosTime);
            writeShort(out, e.dosDate);
            writeInt(out, (int) e.crc);
            writeInt(out, e.csize);
            writeInt(out, e.usize);
            writeShort(out, name.length);
            writeShort(out, 0);
            writeShort(out, 0);
            writeShort(out, 0);
            writeShort(out, 0);
            writeInt(out, e.dir ? 0x10 : 0);
            writeInt(out, e.localOffset);
            out.write(name);
        }
        int cdSize = out.size() - cdOffset;

        writeInt(out, 0x06054b50);
        writeShort(out, 0);
        writeShort(out, 0);
        writeShort(out, count);
        writeShort(out, count);
        writeInt(out, cdSize);
        writeInt(out, cdOffset);
        writeShort(out, comment.length);
        out.write(comment);
        return out.toByteArray();
    }

    private static void writeShort(ByteArrayOutputStream out, int v) {
        out.write(v & 0xff);
        out.write((v >>> 8) & 0xff);
    }

    private static void writeInt(ByteArrayOutputStream out, int v) {
        out.write(v & 0xff);
        out.write((v >>> 8) & 0xff);
        out.write((v >>> 16) & 0xff);
        out.write((v >>> 24) & 0xff);
    }
}