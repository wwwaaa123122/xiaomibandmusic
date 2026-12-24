package com.velamusic.packer;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;

import java.io.IOException;
import java.io.OutputStream;

/** API 29+ MediaStore.Downloads writer, isolated so older devices never load it. */
final class DownloadsQ {
    private DownloadsQ() {}

    static String save(ContentResolver resolver, String filename, byte[] data) throws IOException {
        ContentValues cv = new ContentValues();
        cv.put(MediaStore.Downloads.DISPLAY_NAME, filename);
        cv.put(MediaStore.Downloads.MIME_TYPE, "application/octet-stream");
        cv.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
        Uri out = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
        if (out == null) throw new IOException("MediaStore insert failed");
        try (OutputStream os = resolver.openOutputStream(out)) {
            if (os == null) throw new IOException("openOutputStream failed");
            os.write(data);
            os.flush();
        }
        return "Download/" + filename;
    }
}