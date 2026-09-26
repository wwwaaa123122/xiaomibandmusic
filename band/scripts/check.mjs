/**
 * 协议双侧一致性检查（纯文本比对，无依赖）。
 *
 * 用法：npm run check
 *
 * 检查项：
 *  1. JSON 语法（manifest / package / eslintrc）
 *  2. JS 语法（src 下所有 .js）
 *  3. .ux 三段结构（template / style / script）
 *  4. 帧类型：手环端 send / on 的 type 是否都在手机端 Protocol.kt 中定义
 *  5. 协议字段：两端的关键字段名是否对齐
 *
 * 退出码非 0 表示有失败项，可直接接进 CI。
 */
import fs from 'fs'
import path from 'path'
import { fileURLToPath } from 'url'
import { execSync } from 'child_process'

const dir = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.join(dir, '..')              // band/
const REPO = path.join(ROOT, '..')             // 仓库根
const PHONE_PROTO = path.join(REPO, 'phone/app/src/main/java/com/velamusic/band/data/Protocol.kt')

let fail = 0
const bad = (msg) => { console.log('  \u2717  ' + msg); fail++ }
const good = (msg) => console.log('  \u2713  ' + msg)

console.log('\n[1] JSON 语法')
for (const f of ['src/manifest.json', 'package.json', '.eslintrc.json']) {
  try { JSON.parse(fs.readFileSync(path.join(ROOT, f), 'utf8')); good(f) }
  catch (e) { bad(`${f}: ${e.message}`) }
}

console.log('\n[2] JS 语法')
const jsFiles = []
const walk = (d) => {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name)
    if (e.isDirectory()) walk(p)
    else if (e.name.endsWith('.js')) jsFiles.push(p)
  }
}
walk(path.join(ROOT, 'src'))
for (const f of jsFiles) {
  try {
    execSync(`node --check "${f}"`, { stdio: 'pipe' })
    good(path.relative(ROOT, f))
  } catch (e) { bad(`${path.relative(ROOT, f)}: ${e.stderr?.toString().split('\n')[1] || e.message}`) }
}

console.log('\n[3] .ux 三段结构')
const uxFiles = []
const walkUx = (d) => {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name)
    if (e.isDirectory()) walkUx(p)
    else if (e.name.endsWith('.ux')) uxFiles.push(p)
  }
}
walkUx(path.join(ROOT, 'src'))
for (const f of uxFiles) {
  const rel = path.relative(ROOT, f)
  const s = fs.readFileSync(f, 'utf8')
  // app.ux 是应用入口，只需要 <script>；页面才需要 template/style/script 三段
  const tags = path.basename(f) === 'app.ux'
    ? ['<script>', '</script>']
    : ['<template>', '</template>', '<style>', '</style>', '<script>', '</script>']
  const missing = tags.filter(t => !s.includes(t))
  if (missing.length) bad(`${rel}: 缺少 ${missing.join(', ')}`)
  else good(rel)
}

console.log('\n[4] 帧类型双侧对齐')
const importer = fs.readFileSync(path.join(ROOT, 'src/common/utils/importer.js'), 'utf8')
const sent = new Set([...importer.matchAll(/type:\s*'([a-z_]+)'/g)].map(m => m[1]))
const recv = new Set([...importer.matchAll(/on\(\s*'([a-z_]+)'/g)].map(m => m[1]))
let ktTypes = new Set()
if (fs.existsSync(PHONE_PROTO)) {
  const kt = fs.readFileSync(PHONE_PROTO, 'utf8')
  ktTypes = new Set([...kt.matchAll(/const val [A-Z_]+\s*=\s*"([a-z_]+)"/g)].map(m => m[1]))
} else {
  bad(`未找到 ${path.relative(REPO, PHONE_PROTO)}，跳过协议对照`)
}
if (ktTypes.size) {
  console.log(`       手环发送 ${sent.size} 种 · 接收 ${recv.size} 种 · 手机端定义 ${ktTypes.size} 种`)
  const missSend = [...sent].filter(t => !ktTypes.has(t))
  const missRecv = [...recv].filter(t => !ktTypes.has(t))
  if (missSend.length) bad(`手机端缺少（手环发送）: ${missSend.join(', ')}`)
  if (missRecv.length) bad(`手机端缺少（手环接收）: ${missRecv.join(', ')}`)
  if (!missSend.length && !missRecv.length) good('帧类型完全对齐')
}

console.log('\n[5] 关键常量对齐')
const cfg = fs.readFileSync(path.join(ROOT, 'src/common/utils/config.js'), 'utf8')
if (fs.existsSync(PHONE_PROTO)) {
  const kt = fs.readFileSync(PHONE_PROTO, 'utf8')
  const pick = (re, s) => { const m = s.match(re); return m ? m[1] : null }
  const cases = [
    ['CHUNK_BYTES', /CHUNK_BYTES:\s*(\d+)/, /CHUNK_BYTES\s*=\s*(\d+)/],
    ['PROTOCOL_VERSION', /PROTOCOL_VERSION:\s*(\d+)/, /PROTOCOL_VERSION\s*=\s*(\d+)/],
    ['APP_VERSION', /APP_VERSION:\s*'([^']+)'/, /APP_VERSION\s*=\s*"([^"]+)"/],
    ['PACKAGE/applicationId', /PACKAGE:\s*'([^']+)'/, null],
  ]
  for (const [label, reBand, reKt] of cases) {
    const a = pick(reBand, cfg)
    if (!reKt) {
      if (fs.existsSync(path.join(REPO, 'phone/app/src/main/AndroidManifest.xml'))) {
        const man = fs.readFileSync(path.join(REPO, 'phone/app/src/main/AndroidManifest.xml'), 'utf8')
        const m = man.match(/package="([^"]+)"/) || man.match(/android:name="([^"]+)"[^>]*>/)
        // applicationId 在 build.gradle.kts
        const bg = fs.readFileSync(path.join(REPO, 'phone/app/build.gradle.kts'), 'utf8')
        const m2 = bg.match(/applicationId\s*=\s*"([^"]+)"/)
        if (m2 && m2[1] === a) good(`${label} = ${a}`)
        else bad(`${label}: 手环 ${a} ≠ 手机 ${m2 ? m2[1] : '?'}`)
      }
      continue
    }
    const b = pick(reKt, kt)
    if (a && b && a === b) good(`${label} = ${a}`)
    else bad(`${label}: 手环 ${a} ≠ 手机 ${b}`)
  }
}

console.log('\n[6] 相对链接')
const mdFiles = []
const walkMd = (d) => {
  if (!fs.existsSync(d)) return
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name)
    if (e.isDirectory()) { if (e.name !== 'node_modules') walkMd(p) }
    else if (e.name.endsWith('.md')) mdFiles.push(p)
  }
}
walkMd(REPO)
let brokenLinks = 0
for (const f of mdFiles) {
  const s = fs.readFileSync(f, 'utf8')
  for (const m of s.matchAll(/\]\(([^)#]+?)(?:#[^)]*)?\)/g)) {
    const t = m[1]
    if (t.startsWith('http') || t.startsWith('mailto:')) continue
    if (!fs.existsSync(path.resolve(path.dirname(f), t))) {
      bad(`${path.relative(REPO, f)} -> ${t}`)
      brokenLinks++
    }
  }
}
if (!brokenLinks) good(`全部 ${mdFiles.length} 篇文档链接有效`)

console.log('')
console.log(fail === 0 ? `  全部通过 ✓` : `  失败 ${fail} 项 ✗`)
process.exit(fail === 0 ? 0 : 1)
