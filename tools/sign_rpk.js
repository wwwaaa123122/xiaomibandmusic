#!/usr/bin/env node
/*
 * Reference RPK signer.
 *
 * This wraps the exact SignUtil used by aiot-toolkit so we can (a) sign a
 * repacked RPK on a PC and (b) compare its output byte-for-byte with the Java
 * implementation used by the Android app.
 *
 * Usage:
 *   node sign_rpk.js <in.zip> <files.txt> <out.rpk>
 *
 * files.txt: one line per file, "<sha256-hex> <path>", in any order.
 */
const fs = require("fs");
const path = require("path");

const here = __dirname;
const candidates = [
  process.env.AIOTPACK_DIR,
  path.join(here, "..", "watch", "band-player", "node_modules", "@aiot-toolkit", "aiotpack"),
  path.join(here, "..", "..", "vela-band9-music", "band-player", "node_modules", "@aiot-toolkit", "aiotpack")
].filter(Boolean);

let packDir = null;
for (const c of candidates) {
  if (fs.existsSync(path.join(c, "lib/compiler/javascript/vela/utils/signature/SignUtil.js"))) {
    packDir = c;
    break;
  }
}
if (!packDir) {
  console.error("aiotpack not found; run npm install in watch/band-player or set AIOTPACK_DIR");
  process.exit(2);
}

const sigDir = path.join(packDir, "lib/compiler/javascript/vela/utils/signature");
const SignUtil = require(path.join(sigDir, "SignUtil.js")).default;

const [, , inZip, filesTxt, outRpk] = process.argv;
if (!inZip || !filesTxt || !outRpk) {
  console.error("usage: node sign_rpk.js <in.zip> <files.txt> <out.rpk>");
  process.exit(2);
}

const key = fs.readFileSync(path.join(sigDir, "pem", "private.pem"));
const cert = fs.readFileSync(path.join(sigDir, "pem", "certificate.pem"));
const zip = fs.readFileSync(inZip);
const files = fs.readFileSync(filesTxt, "utf8").split(/\r?\n/).filter(Boolean).map((line) => {
  const i = line.indexOf(" ");
  return { name: line.slice(i + 1), hash: Buffer.from(line.slice(0, i), "hex") };
});

const out = SignUtil.doSign(zip, files, key, cert);
if (!out) {
  console.error("sign failed");
  process.exit(1);
}
fs.writeFileSync(outRpk, out);
console.log("signed:", outRpk, out.length, "bytes");