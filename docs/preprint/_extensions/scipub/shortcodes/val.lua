local units = require("../lib/units")
local values = require("../lib/values")

-- {{< val stage0.bof.gain >}}: a value from the values file, formatted as
-- `qty` (with a unit) or `num` (without). The Span marks the key for
-- filters/values.lua, which records it and removes the Span.
local function val(args, kwargs, meta, _, context)
  local key = args[1] and pandoc.utils.stringify(args[1]):match("^%s*(.-)%s*$")
  -- In maths, code and attributes Quarto wants plain text, and the number
  -- would vanish without an error.
  if context == "text" then
    units.error("val", "cannot be used inside maths, code or attributes (key " .. tostring(key)
      .. "); put it in running text")
  end
  if #args ~= 1 or not key or key == "" then
    units.error("val", "expects one argument: a key from the values file")
  end
  if next(kwargs) then
    units.error("val", "takes no options; set digits, sig, sign and imp in the values file")
  end
  local file = values.load(meta)
  if not file then
    units.error("val", "unknown key " .. key .. " (no _values.yml beside the document, and scipub-values is not set)")
  end
  local entry = file.entries[key]
  if not entry then
    units.error("val", "unknown key " .. key .. " (not in " .. file.name .. ")")
  end
  return pandoc.Span({ units.render_inline(entry.display) }, { ["data-scipub-val"] = key })
end

return { val = val }
