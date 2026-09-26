/**
 * 全局配置 —— 手环端与手机端 App 的“单一事实来源”。
 *
 * 注意：PACKAGE 必须与手机端 Android App 的 applicationId 完全一致，
 *      且两端必须使用同一签名，否则 @system.interconnect 无法建立连接。
 */
export default {
  // ===== 包名 / 版本 =====
  PACKAGE: 'com.velamusic.band',
  APP_VERSION: '1.0.0',

  // 传输协议版本（整数）。见 docs/PROTOCOL.md 的「版本演进」一节：
  //  新增可选字段 / 新增帧类型 -> 不升版本
  //  改字段语义 / 删字段 / 改类型 -> 必须升版本
  PROTOCOL_VERSION: 1,

  // ===== 文件分区 =====
  BASE_URI: 'internal://files/velamusic/',
  MUSIC_DIR: 'internal://files/velamusic/music/',
  LRC_DIR: 'internal://files/velamusic/lrc/',
  PLAYLIST_URI: 'internal://files/velamusic/playlist.json',
  COVER_DIR: 'internal://files/velamusic/cover/',

  // ===== 存储策略 =====
  // 小米手环 9 / 9 Pro 的系统预留空间（字节）。
  // 来源：米坛 com.bandbbs.ebook 项目 storageUtils.js 实测表。
  RESERVED_STORAGE: 64 * 1024 * 1024,
  // 低于该值视为空间不足，拒绝继续导入
  LOW_STORAGE_BYTES: 2 * 1024 * 1024,

  // ===== 导入限制（保护设备，超限直接拒绝） =====
  MAX_TRACK_SIZE: 10 * 1024 * 1024,   // 单曲音频 ≤ 10MB
  MAX_LYRIC_SIZE: 256 * 1024,          // 单首歌词 ≤ 256KB
  MAX_TRACKS: 40,                      // 曲库上限
  MAX_LYRIC_LINES: 300,                // 单首歌词渲染行数上限（防内存溢出）

  // ===== 分片传输 =====
  // 每条 interconnect 消息携带的原始字节数（base64 后约 11KB）。
  // 米坛电子书项目实测 4~16KB 均可；若 send 报参数错误可下调到 4096。
  CHUNK_BYTES: 8192,

  // ===== 歌词滚动 =====
  // 单位是 design-px（manifest 的 designWidth=336），与 CSS 中的 px 一致
  LYRIC_LINE_HEIGHT: 34,        // 每行高度
  LYRIC_VIEWPORT_HEIGHT: 156,   // 歌词视口高度
  LYRIC_LINES_VISIBLE: 4,

  // ===== 播放 =====
  TICK_MS: 200,            // 进度/歌词同步轮询间隔
  // 应用内置自检音：首次安装曲库为空时用它验证音频链路是否正常。
  // 用 WAV（PCM）而不是 MP3，因为它无需第三方编码器即可生成，
  // 且 openvela 音频驱动明确支持 PCM/WAV。
  DEMO_TRACK: {
    title: '自检音',
    artist: 'VelaMusic',
    file: '/common/music/demo.wav',
    lrc: '/common/music/demo.lrc'
  }
}
