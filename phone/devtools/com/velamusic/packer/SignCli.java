package com.velamusic.packer;

import java.io.ByteArrayInputStream;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.ArrayList;
import java.util.List;

/** JVM harness: node sign_rpk.js <-> java SignCli parity test. */
public final class SignCli {
    public static void main(String[] args) throws Exception {
        if (args.length < 5) {
            System.err.println("usage: SignCli <in.zip> <files.txt> <pkcs8.der> <cert.der> <out.rpk>");
            System.exit(2);
        }
        byte[] zip = Files.readAllBytes(Paths.get(args[0]));
        List<RpkSigner.FileHash> files = new ArrayList<>();
        for (String line : Files.readAllLines(Paths.get(args[1]))) {
            if (line.isEmpty()) continue;
            int i = line.indexOf(' ');
            files.add(new RpkSigner.FileHash(line.substring(i + 1), hex(line.substring(0, i))));
        }
        PrivateKey key = KeyFactory.getInstance("RSA")
                .generatePrivate(new PKCS8EncodedKeySpec(Files.readAllBytes(Paths.get(args[2]))));
        X509Certificate cert = (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(Files.readAllBytes(Paths.get(args[3]))));
        byte[] out = RpkSigner.sign(zip, files, key, cert);
        Files.write(Paths.get(args[4]), out);
        System.out.println("signed: " + args[4] + " " + out.length + " bytes");
    }

    static byte[] hex(String s) {
        byte[] b = new byte[s.length() / 2];
        for (int i = 0; i < b.length; i++) {
            b[i] = (byte) Integer.parseInt(s.substring(i * 2, i * 2 + 2), 16);
        }
        return b;
    }
}