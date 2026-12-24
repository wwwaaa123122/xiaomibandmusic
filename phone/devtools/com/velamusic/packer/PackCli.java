package com.velamusic.packer;

import java.io.ByteArrayInputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.ArrayList;
import java.util.List;

/** JVM harness for RpkPacker: PackCli <template.rpk> <key.der> <cert.der> <out.rpk> <song...> */
public final class PackCli {
    public static void main(String[] args) throws Exception {
        if (args.length < 4) {
            System.err.println("usage: PackCli <template.rpk> <pkcs8.der> <cert.der> <out.rpk> [songs...]");
            System.exit(2);
        }
        byte[] template = Files.readAllBytes(Paths.get(args[0]));
        PrivateKey key = KeyFactory.getInstance("RSA")
                .generatePrivate(new PKCS8EncodedKeySpec(Files.readAllBytes(Paths.get(args[1]))));
        X509Certificate cert = (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(Files.readAllBytes(Paths.get(args[2]))));

        List<Song> songs = new ArrayList<>();
        for (int i = 4; i < args.length; i++) {
            Path p = Paths.get(args[i]);
            String fn = p.getFileName().toString();
            int dot = fn.lastIndexOf('.');
            String title = dot > 0 ? fn.substring(0, dot) : fn;
            String ext = dot > 0 ? fn.substring(dot) : ".mp3";
            songs.add(new Song(title, ext, Files.readAllBytes(p)));
        }
        int versionCode = 2;
        byte[] out = RpkPacker.pack(template, songs, key, cert, versionCode, "1.0.1");
        Files.write(Paths.get(args[3]), out);
        System.out.println("packed: " + args[3] + " " + out.length + " bytes, songs=" + songs.size());
    }
}