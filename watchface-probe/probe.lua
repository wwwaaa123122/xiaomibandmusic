-- Vela Lua probe watchface for Xiaomi Band 9 Pro (n67, 3.1.190)
-- Tap the button (or wait for auto-run) to test os.execute / io.open / shell commands.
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
  text = "点击按钮开始探测\n\n将测试 os.execute / io.open / shell 命令\n结果会保存到 /data/vela_probe_result.txt",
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

local function run_cmd(name, cmd)
  local path = "/tmp/vela_probe_" .. name .. ".txt"
  local ok, err = pcall(os.execute, cmd .. " > " .. path)
  local out = read_file(path)
  if out == nil or out == "" then
    if not ok then
      return "(execute error: " .. tostring(err) .. ")"
    end
    return "(no output)"
  end
  return out
end

local function run_probe()
  local lines = {}
  local function add(k, v)
    lines[#lines + 1] = tostring(k) .. ": " .. tostring(v)
  end
  add("os.execute", type(os.execute))
  add("io.open", type(io.open))
  add("loadfile", type(loadfile))
  add("screen", tostring(W) .. "x" .. tostring(H))

  local sections = {
    { "UNAME", "uname -a" },
    { "BTTOOL_STATE", "bttool state" },
    { "PM", "pm" },
    { "LS_DATA", "ls /data" },
    { "DF", "df" },
  }
  for _, s in ipairs(sections) do
    local out = run_cmd(s[1], s[2])
    lines[#lines + 1] = "---" .. s[1] .. "---"
    lines[#lines + 1] = out:gsub("\r", "")
  end

  local full = table.concat(lines, "\n")
  local f = io.open("/data/vela_probe_result.txt", "wb")
  if f then
    f:write(full)
    f:close()
  end

  local shown = full
  if #shown > 1200 then shown = shown:sub(1, 1200) .. "\n...(truncated)" end
  status:set({ text = shown })
end

btn:onClicked(run_probe)

-- Auto-run once shortly after startup so the probe can be verified headlessly.
local auto_done = false
local auto_timer = lvgl.Timer {
  period = 600,
  repeat_count = 3,
  cb = function(t)
    if auto_done then return end
    auto_done = true
    pcall(run_probe)
  end,
}
auto_timer:resume()
_G.vela_probe = { root = root, timer = auto_timer }

function pageOnPause()
end

function pageOnResume()
end
