local units = require("../lib/units")

local ALLOWED_KWARGS = { imp = true, digits = true, sig = true, sign = true }

local function qty(args, kwargs)
  local num_raw = args[1] and pandoc.utils.stringify(args[1]):match("^%s*(.-)%s*$")
  local unit_raw = args[2] and pandoc.utils.stringify(args[2]):match("^%s*(.-)%s*$")
  if #args ~= 2 or not num_raw or num_raw == "" or not unit_raw or unit_raw == "" then
    units.error("qty", "expects two arguments: a number and a unit (quote units containing spaces)")
  end
  local opts = units.parse_kwargs("qty", kwargs, ALLOWED_KWARGS)
  local formatted = units.format_qty("qty", num_raw, unit_raw, opts)
  return units.render_inline(formatted)
end

return { qty = qty }
