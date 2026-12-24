#!/usr/bin/env node
/*
 * Standalone verifier for the RPK "Sig Block 42" format (n67 / Vela).
 * Usage: node verify_rpk.js <file.rpk>
 *
 * Checks:
 *  - main RPK signature block: RSA-SHA256 over signdata, section digest,
 *    per-file SHA-256 list
 *  - META-INF/CERT: its own signature, hash.json contents, and that its
 *    hash.json matches every file in the RPK
 */
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

function findEocd(b) {
  for (let i = b.length - 22; i >= 0; i--) if (b.readInt32LE(i) === 0x06054b50) return i;
  return -1;
}
function hashSection(b) {
  const head = Buffer.alloc(5);
  head[0] = 0xa5;
  head.writeInt32LE(b.length, 1);
  return crypto.createHash("sha256").update(head).update(b).digest();
}

function parseSignBlock(buf) {
  const eocd = findEocd(buf);
  if (eocd < 0) throw new Error("no EOCD");
  const cdOffset = buf.readInt32LE(eocd + 16);
  const cdSize = buf.readInt32LE(eocd + 12);
  const magicPos = cdOffset - 16;
  if (buf.slice(magicPos, magicPos + 16).toString() !== "RPK Sig Block 42") {
    throw new Error("missing RPK Sig Block 42 right before central directory");
  }
  let blockStart = -1;
  for (let p = magicPos - 4; p >= 0; p--) {
    if (buf.readInt32LE(p) === cdOffset - p - 8) { blockStart = p; break; }
  }
  if (blockStart < 0) throw new Error("cannot locate signature block start");

  let p = blockStart + 8;
  let main = null;
  let fileList = null;
  while (p < magicPos) {
    const size = buf.readInt32LE(p);
    const id = buf.readInt32LE(p + 8);
    const valueSize = buf.readInt32LE(p + 12);
    const v = p + 16;
    if (id === 0x01000101) {
      const signdataSize = buf.readInt32LE(v + 4);
      const signdata = buf.slice(v + 8, v + 8 + signdataSize);
      let q = v + 8 + signdataSize;
      const sigCountSize = buf.readInt32LE(q); q += 4;
      const sigSize = buf.readInt32LE(q);
      const sigId = buf.readInt32LE(q + 4);
      const sigLen = buf.readInt32LE(q + 8);
      const signature = buf.slice(q + 12, q + 12 + sigLen);
      q += 12 + sigLen;
      const pubSize = buf.readInt32LE(q);
      const pub = buf.slice(q + 4, q + 4 + pubSize);
      main = { signdata, signature, pub, signdataSize };
    } else if (id === 0x01000201) {
      const chunkSize = buf.readInt32LE(v);
      const chunk = buf.slice(v + 4, v + 4 + chunkSize);
      let q = v + 4 + chunkSize;
      const signSize = buf.readInt32LE(q);
      const signId = buf.readInt32LE(q + 4);
      const signLen = buf.readInt32LE(q + 8);
      const signature = buf.slice(q + 12, q + 12 + signLen);
      fileList = { chunk, signature };
      q += 12 + signLen;
    }
    p = v + valueSize;
  }
  return { eocd, cdOffset, cdSize, blockStart, main, fileList };
}

function verifySignedZip(buf, label) {
  const s = parseSignBlock(buf);
  const firstLocal = buf.readInt32LE(s.cdOffset + 42);
  const header = buf.slice(firstLocal, s.blockStart);
  const central = buf.slice(s.cdOffset, s.eocd);

  // original EOCD had central offset == blockStart (right after header section)
  const footerLen = buf.length - s.eocd;
  const footer = Buffer.from(buf.slice(s.eocd));
  footer.writeInt32LE(s.blockStart, 16);

  const whole = Buffer.concat([
    Buffer.from([0x5a]),
    (() => { const x = Buffer.alloc(4); x.writeInt32LE(3); return x; })(),
    hashSection(header), hashSection(central), hashSection(footer)
  ]);
  const digest = crypto.createHash("sha256").update(whole).digest();
  const did = s.main.signdata.readInt32LE(8);
  const hlen = s.main.signdata.readInt32LE(12);
  if (did !== 0x0103 || hlen !== 32 || !s.main.signdata.slice(16, 48).equals(digest)) {
    throw new Error(label + ": section digest mismatch");
  }

  const pubKey = crypto.createPublicKey({ key: s.main.pub, format: "der", type: "spki" });
  if (!crypto.verify("RSA-SHA256", s.main.signdata, pubKey, s.main.signature)) {
    throw new Error(label + ": main signature invalid");
  }
  if (!crypto.verify("RSA-SHA256", s.fileList.chunk, pubKey, s.fileList.signature)) {
    throw new Error(label + ": file-list signature invalid");
  }
  return s;
}

function parseFileList(chunk) {
  if (chunk.readInt32LE(0) !== 0x0103) throw new Error("bad file list magic");
  const out = [];
  let p = 4;
  while (p < chunk.length) {
    const nameHash = chunk.readInt32LE(p); p += 4;
    const len = chunk.readUInt16LE(p); p += 2;
    if (p + len > chunk.length) break;
    out.push({ nameHash, hash: chunk.slice(p, p + len) });
    p += len;
  }
  return out;
}

function main() {
  const file = process.argv[2];
  if (!file) { console.error("usage: node verify_rpk.js <file.rpk>"); process.exit(2); }
  const buf = fs.readFileSync(file);
  const s = verifySignedZip(buf, "RPK");
  console.log("main signature OK, sections", s.blockStart, s.cdOffset, s.eocd);

  // Read zip entries via the toolkit's jszip.
  const here = __dirname;
  const packDir = [process.env.AIOTPACK_DIR,
    path.join(here, "..", "watch", "band-player", "node_modules", "@aiot-toolkit", "aiotpack"),
    path.join(here, "..", "..", "vela-band9-music", "band-player", "node_modules", "@aiot-toolkit", "aiotpack")
  ].filter(Boolean).find((d) => fs.existsSync(path.join(d, "lib/compiler/javascript/vela/utils/signature/SignUtil.js")));
  if (!packDir) { console.error("aiotpack not found; run npm install in watch/band-player"); process.exit(2); }
  const JSZip = require(require.resolve("jszip", { paths: [path.join(packDir, "lib")] }));
  JSZip.loadAsync(buf).then(async (zip) => {
    const certBuf = await zip.file("META-INF/CERT").async("nodebuffer");
    const cs = verifySignedZip(certBuf, "CERT");
    console.log("CERT signature OK, block", cs.blockStart, "cd", cs.cdOffset);
    const czip = await JSZip.loadAsync(certBuf);
    const hashJson = JSON.parse(await czip.file("hash.json").async("string"));
    console.log("hash.json:", hashJson.algorithm, Object.keys(hashJson.digests).length, "entries");
    // verify each listed digest
    for (const [name, want] of Object.entries(hashJson.digests)) {
      const f = zip.file(name);
      if (!f) throw new Error("hash.json lists missing file " + name);
      const data = await f.async("nodebuffer");
      const got = crypto.createHash("sha256").update(data).digest("hex");
      if (got !== want) throw new Error("hash.json mismatch for " + name);
    }
    console.log("hash.json digests match all files");

    // verify main file-list hashes by CRC32(name) map
    const files = [];
    zip.forEach((rel, f) => { if (!f.dir) files.push(rel); });
    const byCrc = new Map();
    for (const name of files) {
      const c = crc32(Buffer.from(name));
      byCrc.set(c >>> 0, name);
    }
    const list = parseFileList(s.fileList.chunk);
    for (const item of list) {
      const name = byCrc.get(item.nameHash >>> 0);
      if (!name) throw new Error("file-list entry with unknown crc " + item.nameHash.toString(16));
      const data = await zip.file(name).async("nodebuffer");
      const got = crypto.createHash("sha256").update(data).digest();
      if (!got.equals(item.hash)) throw new Error("file-list hash mismatch for " + name);
    }
    console.log("main file-list hashes match", list.length, "files");
    console.log("VERIFY OK");
  }).catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
}

function crc32(buf) {
  let c = ~0;
  for (let i = 0; i < buf.length; i++) {
    c ^= buf[i];
    for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
  }
  return ~c;
}

main();