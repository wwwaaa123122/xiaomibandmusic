package com.velamusic.packer;

import java.io.ByteArrayOutputStream;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.X509Certificate;
import java.util.List;
import java.util.zip.CRC32;

/**
 * Byte-compatible port of aiot-toolkit's
 * lib/compiler/javascript/vela/utils/signature/SignUtil.js (RPK "Sig Block 42").
 *
 * It is deliberately dependency-free so the same code runs on Android and in
 * the JVM test harness.
 */
public final class RpkSigner {
    private static final int EOCD_MAGIC = 0x06054b50;
    private static final int CD_MAGIC = 0x02014b50;
    private static final int FH_MAGIC = 0x04034b50;
    private static final byte[] SIG_MAGIC = "RPK Sig Block 42".getBytes();

    private RpkSigner() {}

    public static final class FileHash {
        public final String name;
        public final byte[] sha256;

        public FileHash(String name, byte[] sha256) {
            this.name = name;
            this.sha256 = sha256;
        }
    }

    /** Signs {@code zip} and appends the RPK signature block. */
    public static byte[] sign(byte[] zip, List<FileHash> files, PrivateKey key,
                              X509Certificate cert) throws Exception {
        int eocd = findEocd(zip);
        if (eocd < 0) throw new IllegalArgumentException("not a zip: EOCD missing");
        int cdOffset = le32(zip, eocd + 16);
        int cdSize = le32(zip, eocd + 12);
        if (cdOffset < 0 || cdOffset + cdSize > eocd) throw new IllegalArgumentException("bad central dir");
        if (le32(zip, cdOffset) != CD_MAGIC) throw new IllegalArgumentException("bad central dir magic");
        int firstLocal = le32(zip, cdOffset + 42);
        if (le32(zip, firstLocal) != FH_MAGIC) throw new IllegalArgumentException("bad first local header");

        byte[] headerSign = hashSection(zip, firstLocal, cdOffset - firstLocal);
        byte[] centralSign = hashSection(zip, cdOffset, eocd - cdOffset);
        byte[] footerSign = hashSection(zip, eocd, zip.length - eocd);

        ByteArrayOutputStream whole = new ByteArrayOutputStream();
        whole.write(0x5a);
        writeLe32(whole, 3);
        whole.write(headerSign, 0, headerSign.length);
        whole.write(centralSign, 0, centralSign.length);
        whole.write(footerSign, 0, footerSign.length);
        byte[] sign = sha256(whole.toByteArray());

        byte[] signChunk = makeSignChunk(files, sign, key, cert);

        ByteArrayOutputStream out = new ByteArrayOutputStream(zip.length + signChunk.length);
        out.write(zip, 0, cdOffset);
        out.write(signChunk, 0, signChunk.length);
        out.write(zip, cdOffset, zip.length - cdOffset);
        byte[] result = out.toByteArray();
        // EOCD was moved by the inserted block; patch its central-dir offset.
        writeLe32(result, eocd + signChunk.length + 16, cdOffset + signChunk.length);
        return result;
    }

    private static byte[] makeSignChunk(List<FileHash> files, byte[] sign,
                                        PrivateKey key, X509Certificate cert) throws Exception {
        byte[] certDer = cert.getEncoded();
        byte[] pubDer = cert.getPublicKey().getEncoded();

        // digest block: len(sign+8), id=0x0103, len(sign), sign
        ByteArrayOutputStream digestBlock = new ByteArrayOutputStream();
        writeLe32(digestBlock, sign.length + 8);
        writeLe32(digestBlock, 0x0103);
        writeLe32(digestBlock, sign.length);
        digestBlock.write(sign, 0, sign.length);
        byte[] digestBytes = digestBlock.toByteArray();

        // cert block: len(certDer), certDer
        ByteArrayOutputStream certBlock = new ByteArrayOutputStream();
        writeLe32(certBlock, certDer.length);
        certBlock.write(certDer, 0, certDer.length);
        byte[] certBytes = certBlock.toByteArray();

        // signdata = len(digests) + digests + len(certs) + certs + 0
        ByteArrayOutputStream signdata = new ByteArrayOutputStream();
        writeLe32(signdata, digestBytes.length);
        signdata.write(digestBytes, 0, digestBytes.length);
        writeLe32(signdata, certBytes.length);
        signdata.write(certBytes, 0, certBytes.length);
        writeLe32(signdata, 0);
        byte[] signdataBytes = signdata.toByteArray();

        Signature rsa = Signature.getInstance("SHA256withRSA");
        rsa.initSign(key);
        rsa.update(signdataBytes);
        byte[] sig = rsa.sign();

        // main sign block
        ByteArrayOutputStream signBlock = new ByteArrayOutputStream();
        writeLe32(signBlock, 12 + pubDer.length + signdataBytes.length + sig.length + 12);
        writeLe32(signBlock, signdataBytes.length);
        signBlock.write(signdataBytes, 0, signdataBytes.length);
        writeLe32(signBlock, sig.length + 12); // signatures.size
        writeLe32(signBlock, sig.length + 8);  // signature.size
        writeLe32(signBlock, 0x0103);
        writeLe32(signBlock, sig.length);
        signBlock.write(sig, 0, sig.length);
        writeLe32(signBlock, pubDer.length);
        signBlock.write(pubDer, 0, pubDer.length);
        byte[] signBlockBytes = signBlock.toByteArray();

        // kv 0x01000101
        int kvMainSize = 8 + signBlockBytes.length;
        int kvMainLen = 16 + signBlockBytes.length;

        // file hash block (kv 0x01000201)
        byte[] fileBlock = makeFileBlock(files, key, cert);
        int chunkLen = fileBlock.length;
        int kvFilesSize = 8 + chunkLen;
        int kvFilesLen = 16 + chunkLen;

        int signChunkSize = 24 + kvMainLen + kvFilesLen;
        int signChunkLen = 32 + kvMainLen + kvFilesLen;

        ByteArrayOutputStream chunk = new ByteArrayOutputStream(signChunkLen);
        writeLe32(chunk, signChunkSize);
        writeLe32(chunk, 0);

        writeLe32(chunk, kvMainSize);
        writeLe32(chunk, 0);
        writeLe32(chunk, 0x01000101);
        writeLe32(chunk, signBlockBytes.length); // value.size
        chunk.write(signBlockBytes, 0, signBlockBytes.length);

        writeLe32(chunk, kvFilesSize);
        writeLe32(chunk, 0);
        writeLe32(chunk, 0x01000201);
        writeLe32(chunk, chunkLen); // value.size
        chunk.write(fileBlock, 0, fileBlock.length);

        writeLe32(chunk, signChunkSize);
        writeLe32(chunk, 0);
        chunk.write(SIG_MAGIC, 0, SIG_MAGIC.length);
        return chunk.toByteArray();
    }

    private static byte[] makeFileBlock(List<FileHash> files, PrivateKey key,
                                        X509Certificate cert) throws Exception {
        int digestsSize = 4 + files.size() * (4 + 2 + 32);
        byte[] digests = new byte[digestsSize];
        writeLe32(digests, 0, 0x0103);
        int p = 4;
        for (FileHash f : files) {
            CRC32 crc = new CRC32();
            crc.update(f.name.getBytes("UTF-8"));
            writeLe32(digests, p, (int) crc.getValue());
            p += 4;
            digests[p++] = (byte) (f.sha256.length & 0xff);
            digests[p++] = (byte) ((f.sha256.length >> 8) & 0xff);
            System.arraycopy(f.sha256, 0, digests, p, f.sha256.length);
            p += f.sha256.length;
        }

        Signature rsa = Signature.getInstance("SHA256withRSA");
        rsa.initSign(key);
        rsa.update(digests);
        byte[] sig = rsa.sign();

        // chunk = size, digests, sign.size, sign.id, sig.len, sig
        ByteArrayOutputStream block = new ByteArrayOutputStream(digestsSize + 12 + sig.length);
        writeLe32(block, digestsSize); // chunk.size
        block.write(digests, 0, digests.length);
        writeLe32(block, sig.length + 8); // sign.size
        writeLe32(block, 0x0103);
        writeLe32(block, sig.length);
        block.write(sig, 0, sig.length);
        return block.toByteArray();
    }

    private static byte[] hashSection(byte[] buf, int off, int len) throws Exception {
        ByteArrayOutputStream h = new ByteArrayOutputStream(5 + len);
        h.write(0xa5);
        writeLe32(h, len);
        h.write(buf, off, len);
        return sha256(h.toByteArray());
    }

    static byte[] sha256(byte[] data) throws Exception {
        return java.security.MessageDigest.getInstance("SHA-256").digest(data);
    }

    private static int findEocd(byte[] b) {
        for (int i = b.length - 22; i >= 0; i--) {
            if (le32(b, i) == EOCD_MAGIC) return i;
        }
        return -1;
    }

    static int le32(byte[] b, int off) {
        return (b[off] & 0xff) | ((b[off + 1] & 0xff) << 8)
                | ((b[off + 2] & 0xff) << 16) | ((b[off + 3] & 0xff) << 24);
    }

    static void writeLe32(ByteArrayOutputStream out, int v) {
        out.write(v & 0xff);
        out.write((v >>> 8) & 0xff);
        out.write((v >>> 16) & 0xff);
        out.write((v >>> 24) & 0xff);
    }

    static void writeLe32(byte[] b, int off, int v) {
        b[off] = (byte) v;
        b[off + 1] = (byte) (v >>> 8);
        b[off + 2] = (byte) (v >>> 16);
        b[off + 3] = (byte) (v >>> 24);
    }
}