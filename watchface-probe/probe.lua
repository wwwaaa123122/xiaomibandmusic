-- Vela Lua probe watchface for Xiaomi Band 9 Pro (n67, 3.1.190)
-- Safe version: shell commands run in the background via `sh -c '...' &`,
-- and a timer polls for the __DONE__ marker, so the UI never blocks.
local lvgl = require("lvgl")

local function make_font(size)
  local ok, f = pcall(lvgl.Font, "MiSans-Regular", size)
  if ok and f then return f end
  return nil
end

local f_title = make_font(20)
local f_body = make_font(14)

local W = lvgl.HOR_RES()
local H = lvgl.VER_RES()

local root = lvgl.Object(nil, {
  w = W,
  h = H,
  bg_color = 0x0B0E14,
  bg_opa = 255,
  border_width = 0,
  pad_all = 0,
})
root:clear_flag(lvgl.FLAG.SCROLLABLE)
root:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local title_opts = {
  text = "Vela Lua Probe",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 12 },
}
if f_title then title_opts.text_font = f_title end
local title = lvgl.Label(root, title_opts)
title:clear_flag(lvgl.FLAG.CLICKABLE)
title:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local status_opts = {
  text = "点击「开始探测」\n命令在后台执行，不会卡住界面\n结果保存到 /data/vela_probe_result.txt",
  text_color = 0xC8D3E6,
  width = W - 24,
  height = H - 140,
  long_mode = 0,
  align = { type = lvgl.ALIGN.TOP_LEFT, x_ofs = 12, y_ofs = 48 },
}
if f_body then status_opts.text_font = f_body end
local status = lvgl.Label(root, status_opts)
status:clear_flag(lvgl.FLAG.CLICKABLE)
status:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local btn = lvgl.Object(root, {
  w = 200,
  h = 48,
  bg_color = 0x3B5BFF,
  radius = 24,
  border_width = 0,
  align = { type = lvgl.ALIGN.BOTTOM_MID, x_ofs = 0, y_ofs = -24 },
})
btn:clear_flag(lvgl.FLAG.SCROLLABLE)
btn:add_flag(lvgl.FLAG.CLICKABLE)
btn:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local btn_label_opts = {
  text = "开始探测",
  text_color = 0xFFFFFF,
  align = { type = lvgl.ALIGN.CENTER },
}
if f_body then btn_label_opts.text_font = f_body end
local btn_label = lvgl.Label(btn, btn_label_opts)
btn_label:clear_flag(lvgl.FLAG.CLICKABLE)
btn_label:add_flag(lvgl.FLAG.EVENT_BUBBLE)

local function read_file(path)
  local f = io.open(path, "rb")
  if not f then return nil end
  local s = f:read("*a")
  f:close()
  return s
end

local function now_ms()
  if lvgl.tick_get then
    local ok, v = pcall(lvgl.tick_get)
    if ok and type(v) == "number" then return v end
  end
  return math.floor(os.clock() * 1000)
end

local tests = {
  { name = "UNAME", cmd = "uname -a", timeout = 2500 },
  { name = "BTTOOL_STATE", cmd = "bttool state", timeout = 3500 },
  { name = "PM", cmd = "pm", timeout = 2500 },
  { name = "LS_DATA", cmd = "ls /data", timeout = 2500 },
  { name = "DF", cmd = "df", timeout = 2500 },
}

local running = false
local index = 1
local phase = "idle"
local started = 0
local current_test = nil
local current_path = nil
local results = {}

local function show_results()
  local shown = table.concat(results, "\n")
  if #shown > 1200 then shown = shown:sub(1, 1200) .. "\n...(truncated)" end
  status:set({ text = shown })
end

local function finish_probe()
  local header = {
    "os.execute: " .. type(os.execute),
    "io.open: " .. type(io.open),
    "loadfile: " .. type(loadfile),
    "screen: " .. tostring(W) .. "x" .. tostring(H),
  }
  local full = table.concat(header, "\n") .. "\n" .. table.concat(results, "\n")
  local f = io.open("/data/vela_probe_result.txt", "wb")
  if f then
    f:write(full)
    f:close()
  end
  running = false
  phase = "idle"
  show_results()
  if timer then pcall(function() timer:pause() end) end
end

local function probe_tick()
  if not running then return end
  local now = now_ms()
  if phase == "idle" then
    if index > #tests then
      finish_probe()
      return
    end
    current_test = tests[index]
    current_path = "/tmp/vela_probe_" .. current_test.name .. ".txt"
    local cmd = "sh -c '" .. current_test.cmd .. " > " .. current_path ..
      "; echo __DONE__ >> " .. current_path .. "' &"
    local ok, err = pcall(os.execute, cmd)
    if not ok then
      results[#results + 1] = "---" .. current_test.name .. "---\n(execute error: " .. tostring(err) .. ")"
      index = index + 1
      return
    end
    started = now
    phase = "wait"
    status:set({ text = "正在探测 " .. current_test.name .. " ...\n\n" .. table.concat(results, "\n") })
  elseif phase == "wait" then
    local content = read_file(current_path)
    local done = content ~= nil and content:find("__DONE__", 1, true) ~= nil
    local timedout = (now - started) > current_test.timeout
    if done or timedout then
      local out = content or ""
      out = out:gsub("__DONE__%s*$", "")
      if not done then
        if out == "" then out = "(timeout)" else out = out .. "\n(timeout)" end
      end
      results[#results + 1] = "---" .. current_test.name .. "---\n" .. out:gsub("\r", "")
      index = index + 1
      phase = "idle"
      show_results()
    end
  end
end

timer = lvgl.Timer {
  period = 120,
  repeat_count = -1,
  paused = true,
  cb = function(t)
    pcall(probe_tick)
  end,
}

local function start_probe()
  if running then return end
  running = true
  index = 1
  phase = "idle"
  results = {}
  status:set({ text = "探测中（后台执行，不会卡住界面）..." })
  timer:resume()
end

btn:onClicked(start_probe)

-- Optional headless test trigger: only runs if /data/vela_probe_auto exists.
local af = io.open("/data/vela_probe_auto", "rb")
if af then
  af:close()
  local auto_done = false
  local auto_timer = lvgl.Timer {
    period = 900,
    repeat_count = 3,
    cb = function()
      if auto_done then return end
      auto_done = true
      start_probe()
    end,
  }
  auto_timer:resume()
end

_G.vela_probe = { root = root, timer = timer }

function pageOnPause()
end

function pageOnResume()
end
