import defaultSongs from "./library.js";

// 防御式加载系统模块：如果固件缺少某个 feature，顶层 import 会让页面求值失败，
// 启动器会直接拒绝打开应用。这里用 require + try/catch，保证应用至少能打开并给出提示。
let realAudio = null;
try {
  realAudio = require("@system.audio");
} catch (e) {
  realAudio = null;
}
const audio = realAudio || {
  play() {
    failPlay("当前固件未提供 @system.audio 音频接口");
  },
  pause() {},
  stop() {},
  getPlayState(o) {
    if (o && o.fail) o.fail();
  }
};
let realStorage = null;
try {
  realStorage = require("@system.storage");
} catch (e) {
  realStorage = null;
}
const storage = realStorage || {
  get(o) {
    if (o && o.fail) o.fail();
  },
  set(o) {
    if (o && o.complete) o.complete();
  }
};
let realFile = null;
try {
  realFile = require("@system.file");
} catch (e) {
  realFile = null;
}
const file = realFile || {
  readText(o) {
    if (o && o.fail) o.fail();
  },
  readArrayBuffer(o) {
    if (o && o.fail) o.fail();
  },
  writeArrayBuffer(o) {
    if (o && o.fail) o.fail();
  },
  mkdir(o) {
    if (o && o.complete) o.complete();
  }
};

// Keep a stable array reference: pages subscribe to `songs` and the player
// replaces its contents in place when "/common/playlist.json" is loaded.
const songs = defaultSongs.slice();

const state = {
  index: 0,
  playing: false,
  progress: 0,
  duration: 0,
  volume: 0.7,
  error: ""
};
const listeners = [];
let initialized = false;
let fallbackTried = false;

function emit() {
  const snapshot = Object.assign({ song: songs[state.index], songs }, state);
  listeners.slice().forEach((fn) => {
    try {
      fn(snapshot);
    } catch (e) {
      console.log("[VelaMusic] listener error: " + e);
    }
  });
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function loadVolume() {
  storage.get({
    key: "volume",
    success: (data) => {
      const v = parseFloat(data);
      if (!isNaN(v)) {
        state.volume = clamp(v, 0, 1);
        try {
          audio.volume = state.volume;
        } catch (e) {}
        emit();
      }
    },
    fail: () => {}
  });
}

// The packer writes "/common/playlist.json" into the RPK.  Loading it at
// runtime lets the phone app replace the song list by repacking the package
// instead of rebuilding the JavaScript.
function loadPlaylist() {
  try {
    file.readText({
      uri: "/common/playlist.json",
      success: (data) => {
        try {
          const text = data && data.text;
          if (!text) return;
          const list = JSON.parse(text);
          if (!Array.isArray(list) || !list.length) return;
          songs.length = 0;
          for (let i = 0; i < list.length; i++) songs.push(list[i]);
          if (state.index >= songs.length) state.index = 0;
          emit();
        } catch (e) {
          console.log("[VelaMusic] bad playlist: " + e);
        }
      },
      fail: () => {
        // No external playlist; keep the bundled default list.
      }
    });
  } catch (e) {
    console.log("[VelaMusic] playlist unavailable: " + e);
  }
}

function init() {
  if (initialized) return;
  initialized = true;
  audio.onplay = () => {
    state.playing = true;
    state.error = "";
    emit();
  };
  audio.onpause = () => {
    state.playing = false;
    emit();
  };
  audio.onstop = () => {
    state.playing = false;
    state.progress = 0;
    emit();
  };
  audio.onended = () => {
    next(true);
  };
  audio.onerror = () => {
    // Some Vela builds reject application-resource paths in system.audio.
    // Retry once after copying the resource into internal://mass via
    // system.file.readArrayBuffer/writeArrayBuffer.
    const song = songs[state.index];
    if (!fallbackTried && song) {
      fallbackTried = true;
      materializeAndPlay(song);
      return;
    }
    state.playing = false;
    state.error = "播放失败：请确认已连接蓝牙耳机（手环无扬声器）";
    emit();
  };
  audio.ontimeupdate = () => {
    state.progress = audio.percent || 0;
    if (audio.duration) state.duration = audio.duration;
    emit();
  };
  // Headset / AVRCP remote-control callbacks.  The Vela audio service forwards
  // AVRCP commands from the connected Bluetooth headset to these handlers.
  const ctrl = {
    onctrlplay: () => {
      if (!state.playing) toggle();
    },
    onctrlpause: () => {
      if (state.playing) toggle();
    },
    onctrlstop: () => {
      try {
        audio.stop();
      } catch (e) {}
      state.playing = false;
      state.progress = 0;
      emit();
    },
    onctrlplaynext: () => next(false),
    onctrlplayprev: () => prev(),
    onwillplaynext: () => next(false),
    onctrlvolumeup: () => changeVolume(0.1),
    onctrlvolumedown: () => changeVolume(-0.1),
    onvolumechange: () => {
      const v = parseFloat(audio.volume);
      if (!isNaN(v)) {
        state.volume = clamp(v, 0, 1);
        emit();
      }
    }
  };
  Object.keys(ctrl).forEach((name) => {
    try {
      audio[name] = ctrl[name];
    } catch (e) {
      console.log("[VelaMusic] optional audio hook failed: " + name);
    }
  });
  audio.ondurationchange = () => {
    if (audio.duration) state.duration = audio.duration;
    emit();
  };
  loadVolume();
  loadPlaylist();
  emit();
}

function failPlay(msg) {
  state.playing = false;
  state.error = msg;
  emit();
}

function materializeAndPlay(song) {
  const name = String(song.url || "track.mp3").split("/").pop() || "track.mp3";
  const dir = "internal://mass/music/";
  const dst = dir + name;
  try {
    file.mkdir({
      uri: dir,
      recursive: true,
      complete: () => {
        try {
          file.readArrayBuffer({
            uri: song.url,
            success: (data) => {
              const buf = data && (data.buffer || data);
              if (!buf) {
                failPlay("播放失败：无法读取歌曲资源");
                return;
              }
              try {
                file.writeArrayBuffer({
                  uri: dst,
                  buffer: buf,
                  success: () => {
                    try {
                      audio.src = dst;
                      audio.play();
                    } catch (e) {
                      failPlay("播放失败：" + e);
                    }
                  },
                  fail: (d, code) => failPlay("播放失败：写入内部存储出错 " + code)
                });
              } catch (e) {
                failPlay("播放失败：" + e);
              }
            },
            fail: (d, code) => failPlay("播放失败：读取歌曲资源出错 " + code)
          });
        } catch (e) {
          failPlay("播放失败：" + e);
        }
      }
    });
  } catch (e) {
    failPlay("播放失败：" + e);
  }
}

function playIndex(i) {
  init();
  if (!songs.length) return;
  const idx = ((i % songs.length) + songs.length) % songs.length;
  state.index = idx;
  state.progress = 0;
  state.error = "";
  fallbackTried = false;
  const song = songs[idx];
  try {
    audio.stop();
    audio.src = song.url;
  } catch (e) {
    state.error = "无法启动音频：" + e;
    emit();
    return;
  }
  try {
    audio.autoplay = false;
    audio.loop = false;
    audio.volume = state.volume;
  } catch (e) {
    console.log("[VelaMusic] optional audio attr failed: " + e);
  }
  try {
    audio.streamType = "music";
  } catch (e) {
    console.log("[VelaMusic] streamType unsupported: " + e);
  }
  try {
    audio.title = song.title || "Unknown";
    audio.artist = song.artist || "Unknown";
    audio.album = song.album || "Vela Music";
  } catch (e) {
    console.log("[VelaMusic] audio tags failed: " + e);
  }
  try {
    audio.meta = {
      title: song.title || "Unknown",
      artist: song.artist || "Unknown",
      album: song.album || "Vela Music"
    };
  } catch (e) {
    console.log("[VelaMusic] meta attr failed: " + e);
  }
  try {
    audio.play();
    emit();
  } catch (e) {
    state.error = "无法开始播放：" + e;
    emit();
  }
}

function toggle() {
  init();
  if (!songs.length) return;
  if (state.playing) {
    try {
      audio.pause();
    } catch (e) {}
  } else {
    try {
      if (!audio.src) {
        playIndex(state.index);
      } else {
        audio.play();
      }
    } catch (e) {
      state.error = "无法继续播放：" + e;
      emit();
    }
  }
}

function next(auto) {
  init();
  if (!songs.length) return;
  if (auto && songs.length === 1) {
    playIndex(state.index);
    return;
  }
  playIndex(state.index + 1);
}

function prev() {
  init();
  if (!songs.length) return;
  playIndex(state.index - 1);
}

function changeVolume(delta) {
  state.volume = clamp(state.volume + delta, 0, 1);
  try {
    audio.volume = state.volume;
  } catch (e) {}
  storage.set({ key: "volume", value: String(state.volume) });
  emit();
}

function subscribe(fn) {
  init();
  listeners.push(fn);
  fn(Object.assign({ song: songs[state.index], songs }, state));
  return () => {
    const i = listeners.indexOf(fn);
    if (i >= 0) listeners.splice(i, 1);
  };
}

export default {
  songs,
  init,
  playIndex,
  toggle,
  next,
  prev,
  changeVolume,
  subscribe
};
