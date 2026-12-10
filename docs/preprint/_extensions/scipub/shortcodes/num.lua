local units = require("../lib/units")

local ALLOWED_KWARGS = { digits = true, sig = true, sign = true }

local function num(args, kwargs)
  local raw = args[1] and pandoc.utils.stringify(args[1]):match("^%s*(.-)%s*$")
  if #args ~= 1 or not raw or raw == "" then
    units.error("num", "expects one non-empty numeric argument")
  end
  local opts = units.parse_kwargs("num", kwargs, ALLOWED_KWARGS)
  local formatted = units.format_num("num", raw, opts)
  return units.render_inline({
    tex = "\\num{" .. formatted.tex .. "}",
    html = formatted.html,
  })
end

return { num = num }
