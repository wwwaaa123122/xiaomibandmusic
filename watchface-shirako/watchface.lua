-- SHIROKO NEO watchface for Xiaomi Smart Band 9 Pro (n67, 336x480)
-- Modern anime "floating HUD" layout (v4): no rectangular cards/frames.
--   * left vertical rail: plain white SPORT runner icon (no circle, no text),
--     battery/weather, STEPS + live progress bar, KCAL, BPM, plain white gear
--   * top-right floating vertical clock stack, right-aligned:
--       HH
--       MM
--       SS (cyan)
--       MM/DD WWW (one line below)
--   * two selectable styles (黑袜 / 白袜) share this Lua
--
-- Practical shortcuts are native Sec[9] hit zones (no Lua touch handling):
--   SPORT icon -> sports, HH/MM -> alarm, SS -> timer, date -> alarm,
--   gear -> settings, rail metrics -> activities.
--
-- Wake fade follows jeremisty99/miband9pro-brightness-fade (AOD x0.62 +
-- START_OPA=97, 13 frames x 15ms ~195ms).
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
local f_time = make_font(BOLD, 46)
local f_sec = make_font(BOLD, 46)
local f_date = make_font(BOLD, 14)
local f_val = make_font(BOLD, 22)
local f_stat = make_font(BOLD, 12)

local function passthrough(obj)
  obj:clear_flag(lvgl.FLAG.CLICKABLE)
  obj:clear_flag(lvgl.FLAG.SCROLLABLE)
  obj:add_flag(lvgl.FLAG.EVENT_BUBBLE)
  return obj
end

local root = lvgl.Object(nil, {
  w = W,
  h = H,
  bg_color = 0x081226,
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

-- Live step-goal bar (track is baked into the left rail at x=8..62, y=181)
local step_bar = passthrough(lvgl.Object(root, {
  x = 8,
  y = 181,
  w = 1,
  h = 3,
  bg_color = 0x22D3EE,
  bg_opa = 0,
  radius = 1,
  border_width = 0,
  pad_all = 0,
}))

-- Top-right floating vertical clock stack (no card/box), right-aligned at x=326:
-- one line HH, one line MM, one line SS (cyan), then MM/DD WWW on one line.
local hour_opts = {
  text = "00",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 326), y_ofs = 8 },
}
if f_time then hour_opts.text_font = f_time end
local hour_lbl = make_label(hour_opts)

local min_opts = {
  text = "00",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 326), y_ofs = 56 },
}
if f_time then min_opts.text_font = f_time end
local min_lbl = make_label(min_opts)

local sec_opts = {
  text = "00",
  text_color = 0x67E8F9,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 326), y_ofs = 104 },
}
if f_sec then sec_opts.text_font = f_sec end
local sec_lbl = make_label(sec_opts)

local date_opts = {
  text = "--/-- ---",
  text_color = 0xD8ECFF,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 326), y_ofs = 158 },
}
if f_date then date_opts.text_font = f_date end
local date_lbl = make_label(date_opts)

-- Left rail: battery % and weather temperature (live labels, no pill).
local batt_opts = {
  text = "--%",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 33, y_ofs = 75 },
}
if f_stat then batt_opts.text_font = f_stat end
local batt_lbl = make_label(batt_opts)

local temp_opts = {
  text = "--°C",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 33, y_ofs = 100 },
}
if f_stat then temp_opts.text_font = f_stat end
local temp_lbl = make_label(temp_opts)

-- Left vertical rail values (22px white, live data, stacked vertically).
local steps_opts = {
  text = "--",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 8, y_ofs = 151 },
}
if f_val then steps_opts.text_font = f_val end
local steps_lbl = make_label(steps_opts)

local cal_opts = {
  text = "--",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 8, y_ofs = 213 },
}
if f_val then cal_opts.text_font = f_val end
local cal_lbl = make_label(cal_opts)

local bpm_opts = {
  text = "--",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 8, y_ofs = 275 },
}
if f_val then bpm_opts.text_font = f_val end
local bpm_lbl = make_label(bpm_opts)

-- Wake-up veil (jeremisty99/miband9pro-brightness-fade).
-- AOD assets are dimmed to 0.62 and the veil starts at START_OPA=97 instead of
-- full black, so the AOD frame and main first frame connect without a black
-- flash / brightness dip. 13 frames x 15ms (~195ms), step=8, last frame 1->0.
local START_OPA = 97
local FRAMES = 13
local PERIOD = 15
local MIN_OPA = 1
local FADE_STEP = (START_OPA + FRAMES - 1) // FRAMES -- ceil(97 / 13) = 8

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

local WEEK = { "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT" }
local STEP_GOAL_DEFAULT = 8000

local state = {
  hour = nil,
  minute = nil,
  second = nil,
  day = nil,
  month = nil,
  week = nil,
  steps = nil,
  stepPct = nil,
  cal = nil,
  bpm = nil,
  battery = nil,
  charging = nil,
  temp = nil,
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
  if not state.screenOn then return end
  if state.hour ~= nil then
    set_text("hour", hour_lbl, string.format("%02d", state.hour))
  end
  if state.minute ~= nil then
    set_text("min", min_lbl, string.format("%02d", state.minute))
  end
  if state.second ~= nil then
    set_text("sec", sec_lbl, string.format("%02d", state.second))
  end
end

local function refresh_date()
  if not state.screenOn then return end
  if not state.day then return end
  if state.month ~= nil and state.week ~= nil then
    local wname = WEEK[(state.week % 7) + 1] or ""
    set_text("date", date_lbl, string.format("%02d/%02d %s", state.month, state.day, wname))
  elseif state.month ~= nil then
    set_text("date", date_lbl, string.format("%02d/%02d", state.month, state.day))
  else
    set_text("date", date_lbl, string.format("%d", state.day))
  end
end

local function refresh_status()
  if not state.screenOn then return end
  if state.battery ~= nil then
    set_text("batt", batt_lbl, string.format("%d%%", state.battery))
    local col = (state.charging == 1) and 0x67E8F9 or 0xFFFFFF
    if cache.battColor ~= col then
      cache.battColor = col
      pcall(function() batt_lbl:set({ text_color = col }) end)
    end
  end
  if state.temp ~= nil then
    set_text("temp", temp_lbl, string.format("%d°C", state.temp))
  end
end

local function refresh_stats()
  if not state.screenOn then return end
  set_text("steps", steps_lbl, state.steps and tostring(state.steps) or "--")
  set_text("cal", cal_lbl, state.cal and tostring(state.cal) or "--")
  set_text("bpm", bpm_lbl, state.bpm and tostring(state.bpm) or "--")

  local pct = state.stepPct
  if pct == nil and state.steps ~= nil then
    pct = math.floor(state.steps * 100 / STEP_GOAL_DEFAULT + 0.5)
  end
  if pct == nil then pct = 0 end
  if pct < 0 then pct = 0 elseif pct > 100 then pct = 100 end
  local w = math.max(1, math.floor(pct * 54 / 100 + 0.5))
  local opa = (pct > 0) and 255 or 0
  if cache.barW ~= w or cache.barOpa ~= opa then
    cache.barW = w
    cache.barOpa = opa
    pcall(function() step_bar:set({ w = w, bg_opa = opa }) end)
  end
end

local function refresh_all()
  if not state.screenOn then return end
  refresh_time()
  refresh_date()
  refresh_status()
  refresh_stats()
end

local function sync_from_os()
  local ok, t = pcall(os.date, "*t")
  if not ok or type(t) ~= "table" then return end
  state.day = t.day
  state.month = t.month
  state.week = (t.wday - 1) % 7
  state.hour = t.hour
  state.minute = t.min
  state.second = t.sec
  refresh_all()
end

local function decode_int(val, minV, maxV)
  if type(val) ~= "number" then return nil end
  -- 0x7FFF0000..0x7FFFFFFF is the firmware's invalid/sentinel range.
  if val >= 0x7FFF0000 and val < 0x80000000 then return nil end
  local v
  if val >= 0x80000000 then
    v = (val - 0x100000000) // 256
  else
    v = val // 256
  end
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

local function set_cal(v)
  state.cal = v
  if state.screenOn then refresh_stats() end
end

local function bind_data()
  sub("timeHour", 0, 23, function(v) state.hour = v; refresh_time() end)
  sub("timeMinute", 0, 59, function(v) state.minute = v; refresh_time() end)
  sub("timeSecond", 0, 59, function(v) state.second = v; refresh_time() end)
  sub("dateMonth", 1, 12, function(v) state.month = v; refresh_date() end)
  sub("dateDay", 1, 31, function(v) state.day = v; refresh_date() end)
  sub("dateWeek", 0, 6, function(v) state.week = v; refresh_date() end)
  sub("healthStepCount", 0, 500000, function(v) state.steps = v; if state.screenOn then refresh_stats() end end)
  sub("healthStepProgress", 0, 100, function(v) state.stepPct = v; if state.screenOn then refresh_stats() end end)
  sub("healthHeartRate", 20, 300, function(v) state.bpm = v; if state.screenOn then refresh_stats() end end)
  sub("healthCalorie", 0, 100000, set_cal)
  sub("systemStatusBattery", 0, 100, function(v) state.battery = v; refresh_status() end)
  sub("systemStatusCharge", 0, 1, function(v) state.charging = v; refresh_status() end)
  sub("weatherCurrentTemperature", -99, 99, function(v) state.temp = v; refresh_status() end)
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
    if state.screenOn then pcall(sync_from_os) end
  end,
}

-- Some firmwares expose calories as healthCalorieValue instead of healthCalorie.
-- Register the alias only if the primary channel produced no value shortly after
-- boot, so firmwares where both names share one metric ID don't double-register.
local cal_fallback_done = false
local cal_fallback_timer = lvgl.Timer {
  period = 1500,
  repeat_count = 1,
  paused = true,
  cb = function(t)
    pcall(function() t:pause() end)
    if cal_fallback_done then return end
    cal_fallback_done = true
    if state.cal == nil then
      sub("healthCalorieValue", 0, 100000, set_cal)
    end
  end,
}

local function pause_fallback()
  pcall(function() fallback_timer:pause() end)
  pcall(function() cal_fallback_timer:pause() end)
end

local function resume_fallback()
  if not state.dmAlive then
    pcall(function() fallback_timer:resume() end)
  else
    pcall(function() fallback_timer:pause() end)
  end
  if not cal_fallback_done and state.cal == nil then
    pcall(function() cal_fallback_timer:resume() end)
  end
end

local ok, err = xpcall(function()
  sync_from_os()
  bind_data()
  refresh_all()
  resume_fallback()
end, debug.traceback)
if not ok then
  lvgl.Label(root, {
    text = "ERR: " .. tostring(err),
    text_color = 0xFF8A7A,
    align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 8, y_ofs = 8 },
  })
end

local function on_screen_on()
  state.screenOn = true
  if not state.dmAlive then pcall(sync_from_os) end
  resume_fallback()
  refresh_all()
  play_wake_anim()
end

function pageOnResume()
  on_screen_on()
end

function pageOnPause()
  state.screenOn = false
  pause_fallback()
  arm_veil()
end

function ScreenStateChangedCB(pre, now, _)
  if pre ~= "ON" and now == "ON" then
    on_screen_on()
  elseif pre == "ON" and now ~= "ON" then
    state.screenOn = false
    pause_fallback()
    arm_veil()
  end
end

_G.vela_shirako = {
  root = root,
  bg = bg,
  hour = hour_lbl,
  min = min_lbl,
  sec = sec_lbl,
  date = date_lbl,
  steps = steps_lbl,
  cal = cal_lbl,
  bpm = bpm_lbl,
  batt = batt_lbl,
  temp = temp_lbl,
  step_bar = step_bar,
  tokens = tokens,
  timer = fallback_timer,
  veil = veil,
}
