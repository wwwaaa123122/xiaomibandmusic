/**
 * 手环端协议 E2E 测试入口。
 *
 * 用法（在 band/ 目录下）：
 *   node test/run.mjs
 * 或
 *   npm test
 *
 * 为什么需要这个脚本而不是直接跑 e2e.mjs：
 *   Vela 的 @system.* 是运行时注入的模块，Node 里没有。
 *   这里先把 src/common/utils 复制到 mock 目录并改写为 @sys/* 的
 *   内存实现，然后动态 import 测试主体。
 *
 * 覆盖：LRC 解析 / 存储计算 / 完整导入 / 幂等重传 / 删除 /
 *      心跳 / 保护性拒绝（大小上限、未知曲目）。
 */
import fs from 'fs'
import path from 'path'
import { fileURLToPath } from 'url'

const dir = path.dirname(fileURLToPath(import.meta.url))
const SRC = path.join(dir, '..', 'src', 'common')
const MOCK = path.join(dir, 'mock')
const DST = path.join(MOCK, 'band', 'common')

// 1. 同步 utils（保证测试跑的是最新代码）
fs.mkdirSync(path.join(DST, 'utils'), { recursive: true })
for (const f of fs.readdirSync(path.join(SRC, 'utils'))) {
  if (!f.endsWith('.js')) continue
  let s = fs.readFileSync(path.join(SRC, 'utils', f), 'utf8')
  // @system.file -> #sys/file，通过 package.json imports 映射到 mock/shims/
  s = s.replace(/'@system\.([a-z]+)'/g, "'#sys/$1'")
  fs.writeFileSync(path.join(DST, 'utils', f), s)
}

// 2. 同步内置资源（自检音 + 歌词），file mock 会预置进内存存储
fs.mkdirSync(path.join(DST, 'music'), { recursive: true })
for (const f of fs.readdirSync(path.join(SRC, 'music'))) {
  fs.copyFileSync(path.join(SRC, 'music', f), path.join(DST, 'music', f))
}

// 3. 动态 import：此时 mock 目录下的文件已全部就位
await import('./mock/e2e.mjs')
