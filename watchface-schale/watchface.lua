-- 白猫 SCHALE watchface for Xiaomi Smart Band 9 Pro (n67, 336x480)
-- Two selectable styles (黑袜 / 白袜) share this same Lua layout.
-- Wake fade follows jeremisty99/miband9pro-brightness-fade (AOD x0.62 + START_OPA=97,
-- 13 frames x 15ms ~195ms). Bottom-right calories/steps use native Sec[9] jumps.
local lvgl = require("lvgl")
local ok_dm, dataman = pcall(require, "dataman")

local W = lvgl.HOR_RES()
local H = lvgl.VER_RES()
local DIR = SCRIPT_PATH or ""

local function make_font(names, size)
  for _, name in ipairs(names) do
    local ok, f = pcall(lvgl.Font, name, size)
    if ok and f then return f end
  end
  return nil
end

local BOLD = { "MiSans-Demibold", "MiSans-Semibold", "MiSans-Medium", "MiSans-Regular" }
local f_time = make_font(BOLD, 34)
local f_sec = make_font(BOLD, 16)
local f_date = make_font(BOLD, 12)
local f_val = make_font(BOLD, 20)

local function passthrough(obj)
  obj:clear_flag(lvgl.FLAG.CLICKABLE)
  obj:clear_flag(lvgl.FLAG.SCROLLABLE)
  obj:add_flag(lvgl.FLAG.EVENT_BUBBLE)
  return obj
end

local root = lvgl.Object(nil, {
  w = W,
  h = H,
  bg_color = 0xEAF2FB,
  bg_opa = 255,
  border_width = 0,
  pad_all = 0,
})
root:clear_flag(lvgl.FLAG.SCROLLABLE)
root:clear_flag(lvgl.FLAG.CLICKABLE)
root:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local bg = passthrough(lvgl.Image(root, {
  x = 0,
  y = 0,
  src = DIR .. "bg.bin",
  zoom = lvgl.IMG_ZOOM_NONE,
}))

local function make_label(opts)
  return passthrough(lvgl.Label(root, opts))
end

-- Top-right date/week, right-aligned to x=314
local date_opts = {
  text = "----.--.-- ---",
  text_color = 0x34486E,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 314), y_ofs = 18 },
}
if f_date then date_opts.text_font = f_date end
local date_lbl = make_label(date_opts)

-- Clock cluster: HH:MM right-aligned x=260, seconds fixed slot left x=263
local time_opts = {
  text = "00:00",
  text_color = 0x17233F,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 260), y_ofs = 42 },
}
if f_time then time_opts.text_font = f_time end
local time_lbl = make_label(time_opts)

local sec_opts = {
  text = ":00",
  text_color = 0xB8862F,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 263, y_ofs = 61 },
}
if f_sec then sec_opts.text_font = f_sec end
local sec_lbl = make_label(sec_opts)

-- Bottom-right values (baked 20px icons at x=230, labels start at x=254, 20px font)
local cal_opts = {
  text = "--",
  text_color = 0x17233F,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 254, y_ofs = 397 },
}
if f_val then cal_opts.text_font = f_val end
local cal_lbl = make_label(cal_opts)

local steps_opts = {
  text = "--",
  text_color = 0x17233F,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 254, y_ofs = 429 },
}
if f_val then steps_opts.text_font = f_val end
local steps_lbl = make_label(steps_opts)

-- Wake-up veil (jeremisty99/miband9pro-brightness-fade).
-- AOD assets are dimmed to 0.62 and the veil starts at START_OPA=97 instead of
-- full black, so the AOD frame and main first frame connect without a black
-- flash / brightness dip. 13 frames x 15ms (~195ms, shorter than the reference
-- 320ms), step=8, last frame 1->0; parked off-screen when done.
local START_OPA = 97
local FRAMES = 13
local PERIOD = 15
local MIN_OPA = 1
local FADE_STEP = 8 -- ceil(97 / 13)

local veil = lvgl.Object(root, {
  x = 0, y = 0, w = W, h = H,
  bg_color = 0x000000, bg_opa = START_OPA,
  border_width = 0, pad_all = 0,
})
veil:clear_flag(lvgl.FLAG.CLICKABLE)
veil:clear_flag(lvgl.FLAG.SCROLLABLE)
veil:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local veil_index = START_OPA

local function park_veil()
  pcall(function()
    veil:set({ bg_opa = 0, x = -10, y = -10, w = 1, h = 1 })
    veil:add_flag(lvgl.FLAG.HIDDEN)
  end)
end

local veil_timer = lvgl.Timer {
  period = PERIOD,
  repeat_count = -1,
  paused = true,
  cb = function(t)
    if veil_index < MIN_OPA then
      pcall(function() t:pause() end)
      park_veil()
      return
    end
    pcall(function() veil:set({ bg_opa = veil_index }) end)
    veil_index = veil_index - FADE_STEP
  end,
}

local function arm_veil()
  pcall(function()
    veil:set({ x = 0, y = 0, w = W, h = H, bg_opa = START_OPA })
    veil:clear_flag(lvgl.FLAG.HIDDEN)
  end)
  pcall(function() veil_timer:pause() end)
  veil_index = START_OPA
end

local function play_wake_anim()
  pcall(function()
    veil_index = START_OPA
    veil:set({ x = 0, y = 0, w = W, h = H, bg_opa = START_OPA })
    veil:clear_flag(lvgl.FLAG.HIDDEN)
    veil_timer:pause()
    veil_timer:resume()
  end)
end

local WEEK = { "周日", "周一", "周二", "周三", "周四", "周五", "周六" }

local state = {
  hour = nil,
  minute = nil,
  second = nil,
  year = nil,
  month = nil,
  day = nil,
  week = nil,
  steps = nil,
  cal = nil,
  screenOn = true,
  dmAlive = false,
}

local cache = {}
local function set_text(key, obj, txt)
  if cache[key] ~= txt then
    cache[key] = txt
    obj:set({ text = txt })
  end
end

local function refresh_time()
  if state.hour ~= nil and state.minute ~= nil then
    set_text("time", time_lbl, string.format("%02d:%02d", state.hour, state.minute))
  end
  if state.second ~= nil then
    set_text("sec", sec_lbl, string.format(":%02d", state.second))
  end
end

local function refresh_date()
  if state.year and state.month and state.day then
    local wname = ""
    if state.week ~= nil then wname = WEEK[(state.week % 7) + 1] or "" end
    set_text("date", date_lbl, string.format("%04d.%02d.%02d %s", state.year, state.month, state.day, wname))
  end
end

local function refresh_stats()
  set_text("cal", cal_lbl, state.cal and tostring(state.cal) or "--")
  set_text("steps", steps_lbl, state.steps and tostring(state.steps) or "--")
end

local function refresh_all()
  if not state.screenOn then return end
  refresh_time()
  refresh_date()
  refresh_stats()
end

local function sync_from_os()
  local ok, t = pcall(os.date, "*t")
  if not ok or type(t) ~= "table" then return end
  state.year = t.year
  state.month = t.month
  state.day = t.day
  state.week = (t.wday - 1) % 7
  state.hour = t.hour
  state.minute = t.min
  state.second = t.sec
  refresh_all()
end

local function decode_int(val, minV, maxV)
  if type(val) ~= "number" then return nil end
  if val < 0 or val >= 0x7FFF0000 then return nil end
  local v = val // 256
  if v < minV or v > maxV then return nil end
  return v
end

local tokens = {}
local function sub(key, minV, maxV, fn)
  if not ok_dm or not dataman then return end
  local ok, tok = pcall(dataman.subscribe, key, root, function(_, val)
    local v = decode_int(val, minV, maxV)
    if v ~= nil then
      state.dmAlive = true
      fn(v)
    end
  end)
  if ok and tok then tokens[#tokens + 1] = tok end
  if type(dataman.get) == "function" then
    local okg, val = pcall(dataman.get, key)
    if okg and val ~= nil then
      local v = decode_int(val, minV, maxV)
      if v ~= nil then
        state.dmAlive = true
        fn(v)
      end
    end
  end
end

local function bind_data()
  sub("timeHour", 0, 23, function(v) state.hour = v; refresh_time() end)
  sub("timeMinute", 0, 59, function(v) state.minute = v; refresh_time() end)
  sub("timeSecond", 0, 59, function(v) state.second = v; refresh_time() end)
  sub("dateYear", 1970, 2100, function(v)
    if v < 100 then v = v + 2000 end
    state.year = v
    refresh_date()
  end)
  sub("dateMonth", 1, 12, function(v) state.month = v; refresh_date() end)
  sub("dateDay", 1, 31, function(v) state.day = v; refresh_date() end)
  sub("dateWeek", 0, 6, function(v) state.week = v; refresh_date() end)
  sub("healthStepCount", 0, 500000, function(v) state.steps = v; if state.screenOn then refresh_stats() end end)
  sub("healthCalorie", 0, 100000, function(v) state.cal = v; if state.screenOn then refresh_stats() end end)
end

local fallback_timer = lvgl.Timer {
  period = 250,
  repeat_count = -1,
  paused = true,
  cb = function(t)
    if state.dmAlive then
      pcall(function() t:pause() end)
      return
    end
    pcall(sync_from_os)
  end,
}

local ok, err = xpcall(function()
  sync_from_os()
  bind_data()
  refresh_all()
  fallback_timer:resume()
end, debug.traceback)
if not ok then
  lvgl.Label(root, {
    text = "ERR: " .. tostring(err),
    text_color = 0x17233F,
    align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 8, y_ofs = 8 },
  })
end

local function on_screen_on()
  state.screenOn = true
  if not state.dmAlive then pcall(sync_from_os) end
  refresh_all()
  play_wake_anim()
end

function pageOnResume()
  on_screen_on()
end

function pageOnPause()
  state.screenOn = false
  arm_veil()
end

function ScreenStateChangedCB(pre, now, _)
  if pre ~= "ON" and now == "ON" then
    on_screen_on()
  elseif pre == "ON" and now ~= "ON" then
    state.screenOn = false
    arm_veil()
  end
end

_G.vela_schale = {
  root = root,
  bg = bg,
  time = time_lbl,
  sec = sec_lbl,
  date = date_lbl,
  cal = cal_lbl,
  steps = steps_lbl,
  tokens = tokens,
  timer = fallback_timer,
  veil = veil,
}
