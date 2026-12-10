local chemistry = require("../lib/chemistry")

local function pu(args, kwargs)
  local value = chemistry.argument("pu", args, kwargs)
  if quarto.doc.is_format("latex") then
    -- The JavaScript edition of mhchem supplies \pu; the LaTeX edition does not.
    quarto.doc.include_file("in-header", "../latex/pu.tex")
  end
  return chemistry.math_inline("pu", value)
end

return { pu = pu }
