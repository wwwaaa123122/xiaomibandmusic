package com.velamusic.band.data

/**
 * 曲库条目。同时作为：
 *  · track_meta / track_done 的 payload
 *  · playlist_push 的数组元素
 *
 * 字段名与手环端 tracks.js 的 playlist.json 结构严格对应。
 * 注意 file/lrc 存的是**裸文件名**（如 "001.mp3"），
 * 目录前缀由手环端 musicUri()/lrcUri() 统一拼接。
 */
data class Track(
    val id: String,
    val title: String,
    val artist: String = "",
    val album: String = "",
    val duration: Long = 0,      // 毫秒
    val size: Long = 0,          // 音频字节数
    val lrcSize: Long = 0,       // 歌词字节数，0 表示无歌词
    val lrcName: String? = null, // 歌词文件名，如 "001.lrc"
    val file: String = "",       // 裸文件名，如 "001.mp3"
    val lrc: String = ""         // 裸文件名，如 "001.lrc"
) {
    /** 从导入结果回填落盘后的文件信息。 */
    fun withFiles(file: String, lrc: String?): Track =
        copy(file = file, lrc = lrc ?: "", size = size, lrcSize = lrcSize)
}
