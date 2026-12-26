-- 流萤「春日手信」watchface for Xiaomi Smart Band 9 Pro (n67, 336x480)
-- Wake fade follows jeremisty99/miband9pro-brightness-fade; bottom-right rows open detail pages.
-- Positions must match make_assets.py / build_face.py Sec[9] tap zones.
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
local f_d_title = make_font(BOLD, 22)
local f_d_sub = make_font(BOLD, 12)
local f_d_big = make_font(BOLD, 56)
local f_d_unit = make_font(BOLD, 15)
local f_d_goal = make_font(BOLD, 14)
local f_d_pct = make_font(BOLD, 14)
local f_d_btn = make_font(BOLD, 15)

local function passthrough(obj)
  obj:clear_flag(lvgl.FLAG.CLICKABLE)
  obj:clear_flag(lvgl.FLAG.SCROLLABLE)
  obj:add_flag(lvgl.FLAG.EVENT_BUBBLE)
  return obj
end

local root = lvgl.Object(nil, {
  w = W,
  h = H,
  bg_color = 0xF6EEE8,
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
  text_color = 0x3E5C54,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 314), y_ofs = 18 },
}
if f_date then date_opts.text_font = f_date end
local date_lbl = make_label(date_opts)

-- Clock cluster centered at x=252; seconds in separate fixed-position labels so
-- the HH:MM never shifts when seconds tick.
local time_opts = {
  text = "00:00",
  text_color = 0x1B2E2A,
  align = { type = lvgl.ALIGN.TOP_RIGHT, x_ofs = -(W - 260), y_ofs = 42 },
}
if f_time then time_opts.text_font = f_time end
local time_lbl = make_label(time_opts)

local sec_opts = {
  text = ":00",
  text_color = 0xBE8A34,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 263, y_ofs = 61 },
}
if f_sec then sec_opts.text_font = f_sec end
local sec_lbl = make_label(sec_opts)

-- Bottom-right values (baked 20px icons at x=230, labels start at x=254, 20px font)
local cal_opts = {
  text = "--",
  text_color = 0x1B2E2A,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 254, y_ofs = 397 },
}
if f_val then cal_opts.text_font = f_val end
local cal_lbl = make_label(cal_opts)

local steps_opts = {
  text = "--",
  text_color = 0x1B2E2A,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 254, y_ofs = 429 },
}
if f_val then steps_opts.text_font = f_val end
local steps_lbl = make_label(steps_opts)

-- In-watchface detail pages for calories / steps (separate screens, real data).
local detailMode = nil
local open_detail, close_detail

local function make_tap_area(x, y, w, h, fn)
  local o = lvgl.Object(root, {
    x = x, y = y, w = w, h = h,
    bg_color = 0x000000, bg_opa = 0,
    border_width = 0, pad_all = 0,
  })
  o:clear_flag(lvgl.FLAG.SCROLLABLE)
  o:add_flag(lvgl.FLAG.CLICKABLE)
  o:clear_flag(lvgl.FLAG.EVENT_BUBBLE)
  o:onClicked(fn)
  return o
end

-- Generous but compact tap areas over the two bottom-right rows (Lua clickable).
local cal_btn = make_tap_area(216, 388, 114, 42, function() open_detail("calories") end)
local steps_btn = make_tap_area(216, 431, 114, 42, function() open_detail("steps") end)

-- Detail overlay: dark navy sheet, big value, goal + progress bar, back pill.
local detail = lvgl.Object(root, {
  x = 0, y = 0, w = W, h = H,
  bg_color = 0x0F211D, bg_opa = 255,
  border_width = 0, pad_all = 0,
  hidden = true,
})
detail:clear_flag(lvgl.FLAG.SCROLLABLE)
detail:add_flag(lvgl.FLAG.CLICKABLE)
detail:clear_flag(lvgl.FLAG.EVENT_BUBBLE)

local function detail_obj(opts)
  return lvgl.Object(detail, opts)
end

local function detail_label(opts)
  local o = lvgl.Label(detail, opts)
  o:clear_flag(lvgl.FLAG.CLICKABLE)
  o:clear_flag(lvgl.FLAG.SCROLLABLE)
  o:clear_flag(lvgl.FLAG.EVENT_BUBBLE)
  return o
end

detail_obj({
  x = (W - 36) // 2, y = 114, w = 36, h = 4,
  bg_color = 0xBE8A34, bg_opa = 255, radius = 2,
  border_width = 0, pad_all = 0,
})

local d_date_opts = {
  text = "",
  text_color = 0x9DB8AE,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 128 },
}
if f_date then d_date_opts.text_font = f_date end
local d_date = detail_label(d_date_opts)

local d_title_opts = {
  text = "步数",
  text_color = 0xFDFCF6,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 150 },
}
if f_d_title then d_title_opts.text_font = f_d_title end
local d_title = detail_label(d_title_opts)

local d_sub_opts = {
  text = "今日步数",
  text_color = 0x9DB8AE,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 180 },
}
if f_d_sub then d_sub_opts.text_font = f_d_sub end
local d_sub = detail_label(d_sub_opts)

local d_big_opts = {
  text = "--",
  text_color = 0xFDFCF6,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 206 },
}
if f_d_big then d_big_opts.text_font = f_d_big end
local d_big = detail_label(d_big_opts)

local d_unit_opts = {
  text = "步",
  text_color = 0xBE8A34,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 278 },
}
if f_d_unit then d_unit_opts.text_font = f_d_unit end
local d_unit = detail_label(d_unit_opts)

local d_goal_opts = {
  text = "目标 -- 步",
  text_color = 0xC9DDD4,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 312 },
}
if f_d_goal then d_goal_opts.text_font = f_d_goal end
local d_goal = detail_label(d_goal_opts)

local d_track = detail_obj({
  x = (W - 240) // 2, y = 344, w = 240, h = 10,
  bg_color = 0x2A463E, bg_opa = 255, radius = 5,
  border_width = 0, pad_all = 0,
})
d_track:clear_flag(lvgl.FLAG.SCROLLABLE)
d_track:clear_flag(lvgl.FLAG.CLICKABLE)
local d_fill = lvgl.Object(d_track, {
  x = 0, y = 0, w = 1, h = 10,
  bg_color = 0xBE8A34, bg_opa = 255, radius = 5,
  border_width = 0, pad_all = 0,
})
d_fill:clear_flag(lvgl.FLAG.SCROLLABLE)
d_fill:clear_flag(lvgl.FLAG.CLICKABLE)

local d_pct_opts = {
  text = "完成 --",
  text_color = 0xBE8A34,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 362 },
}
if f_d_pct then d_pct_opts.text_font = f_d_pct end
local d_pct = detail_label(d_pct_opts)

local back_pill = lvgl.Object(detail, {
  x = (W - 104) // 2, y = 408, w = 104, h = 40,
  bg_color = 0xFDFCF6, bg_opa = 235, radius = 20,
  border_width = 0, pad_all = 0,
})
back_pill:clear_flag(lvgl.FLAG.SCROLLABLE)
back_pill:add_flag(lvgl.FLAG.CLICKABLE)
back_pill:clear_flag(lvgl.FLAG.EVENT_BUBBLE)
back_pill:onClicked(function() close_detail() end)

local back_opts = {
  text = "返回",
  text_color = 0x1B2E2A,
  align = { type = lvgl.ALIGN.CENTER, x_ofs = 0, y_ofs = 0 },
}
if f_d_btn then back_opts.text_font = f_d_btn end
local back_lbl = lvgl.Label(back_pill, back_opts)
back_lbl:clear_flag(lvgl.FLAG.CLICKABLE)
back_lbl:clear_flag(lvgl.FLAG.SCROLLABLE)
back_lbl:clear_flag(lvgl.FLAG.EVENT_BUBBLE)
detail:add_flag(lvgl.FLAG.HIDDEN)

-- Wake-up veil (reference: jeremisty99/miband9pro-brightness-fade).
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
  stepsTarget = nil,
  calTarget = nil,
  stepsProgress = nil,
  calProgress = nil,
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

local function date_text()
  if not (state.year and state.month and state.day) then return nil end
  local wname = ""
  if state.week ~= nil then wname = WEEK[(state.week % 7) + 1] or "" end
  return string.format("%04d.%02d.%02d %s", state.year, state.month, state.day, wname)
end

local function refresh_date()
  local txt = date_text()
  if not txt then return end
  set_text("date", date_lbl, txt)
  set_text("d_date", d_date, txt)
end

local function refresh_stats()
  set_text("cal", cal_lbl, state.cal and tostring(state.cal) or "--")
  set_text("steps", steps_lbl, state.steps and tostring(state.steps) or "--")
end

local function refresh_detail()
  if detailMode ~= "steps" and detailMode ~= "calories" then return end
  local isSteps = detailMode == "steps"
  local val = isSteps and state.steps or state.cal
  local target = isSteps and state.stepsTarget or state.calTarget
  local fallback = isSteps and state.stepsProgress or state.calProgress
  local unit = isSteps and "步" or "千卡"

  set_text("d_title", d_title, isSteps and "步数" or "卡路里")
  set_text("d_sub", d_sub, isSteps and "今日步数" or "今日消耗")
  set_text("d_big", d_big, val and tostring(val) or "--")
  set_text("d_unit", d_unit, unit)
  if target and target > 0 then
    set_text("d_goal", d_goal, string.format("目标 %d %s", target, unit))
  else
    set_text("d_goal", d_goal, "暂无目标数据")
  end

  local pct = nil
  if val and target and target > 0 then
    pct = math.floor(val * 100 / target + 0.5)
  elseif fallback then
    pct = fallback
  end
  if pct then
    if pct < 0 then pct = 0 end
    set_text("d_pct", d_pct, string.format("完成 %d%%", pct))
    local fw = math.floor(240 * math.min(pct, 100) / 100 + 0.5)
    if fw < 1 then fw = 1 end
    if cache.d_fill ~= fw then
      cache.d_fill = fw
      d_fill:set({ w = fw })
    end
  else
    set_text("d_pct", d_pct, "完成 --")
    if cache.d_fill ~= 1 then
      cache.d_fill = 1
      d_fill:set({ w = 1 })
    end
  end
end

open_detail = function(mode)
  detailMode = mode
  refresh_detail()
  pcall(function() detail:clear_flag(lvgl.FLAG.HIDDEN) end)
end

close_detail = function()
  detailMode = nil
  pcall(function() detail:add_flag(lvgl.FLAG.HIDDEN) end)
end

-- Tapping the dark detail sheet (outside the back pill) also returns.
detail:onClicked(function() close_detail() end)

local function refresh_all()
  if not state.screenOn then return end
  refresh_time()
  refresh_date()
  refresh_stats()
  if detailMode then refresh_detail() end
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

local function on_stat_update()
  if state.screenOn then
    refresh_stats()
    if detailMode then refresh_detail() end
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
  sub("healthStepCount", 0, 500000, function(v) state.steps = v; on_stat_update() end)
  sub("healthCalorie", 0, 100000, function(v) state.cal = v; on_stat_update() end)
  sub("healthStepTarget", 0, 500000, function(v) state.stepsTarget = v; if detailMode == "steps" then refresh_detail() end end)
  sub("healthCalorieTarget", 0, 100000, function(v) state.calTarget = v; if detailMode == "calories" then refresh_detail() end end)
  sub("healthStepProgress", 0, 100, function(v) state.stepsProgress = v; if detailMode == "steps" then refresh_detail() end end)
  sub("healthCalorieProgress", 0, 100, function(v) state.calProgress = v; if detailMode == "calories" then refresh_detail() end end)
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
    text_color = 0x1B2E2A,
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
  close_detail()
  arm_veil()
end

function ScreenStateChangedCB(pre, now, _)
  if pre ~= "ON" and now == "ON" then
    on_screen_on()
  elseif pre == "ON" and now ~= "ON" then
    state.screenOn = false
    close_detail()
    arm_veil()
  end
end

_G.vela_firefly = {
  root = root,
  bg = bg,
  time = time_lbl,
  sec = sec_lbl,
  date = date_lbl,
  cal = cal_lbl,
  steps = steps_lbl,
  detail = detail,
  tokens = tokens,
  timer = fallback_timer,
  veil = veil,
}
