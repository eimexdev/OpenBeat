-- Exercise the same launcher and sandboxed table reader used by Resolve.
-- The caller supplies an isolated copy of the menu modules and local config.
local helper = dofile(arg[1])
local function member(fn, name)
  for i = 1, 200 do
    local key, value = debug.getupvalue(fn, i)
    if key == name then return value end
    if not key then break end
  end
  error("Missing helper function " .. name)
end

local analyze = member(member(helper.run, "create_timeline_markers"), "analyze_source")
local render = member(member(helper.run, "create_click_audio"), "render_click_track")
local a = analyze(arg[2])
assert(a.audio_path == arg[2])
assert(#a.raw_beats == 92 and #a.quantized_beats == 92)
assert(math.abs(a.tempo_bpm - 120) < 0.01)
local wav = assert(io.open(render(arg[2], "raw"), "rb"))
assert(wav:read(4) == "RIFF")
wav:close()
