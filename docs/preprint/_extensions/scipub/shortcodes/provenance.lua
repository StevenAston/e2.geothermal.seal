local units = require("../lib/units")

local function provenance(args, kwargs, _, _, context)
  if context ~= "block" or #args ~= 0 or next(kwargs) then
    units.error("provenance", "place {{< provenance >}} on a line by itself, without arguments")
  end
  return pandoc.Div({}, { ["data-scipub-provenance"] = "true" })
end

return { provenance = provenance }
