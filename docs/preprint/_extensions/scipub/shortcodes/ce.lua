local chemistry = require("../lib/chemistry")

-- Only counts following an element or parenthesised group are subscripts.
-- A leading coefficient, charge, bond or reaction belongs to mhchem.
local elements = {}
for symbol in ([[
  H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn
  Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La
  Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po
  At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg
  Cn Nh Fl Mc Lv Ts Og
]]):gmatch("%S+") do
  elements[symbol] = true
end

local formula = re.compile([[
  formula <- group+ state? !.
  group   <- (element / '(' group+ ')') [0-9]*
  element <- { [A-Z] [a-z]? } => is_element
  state   <- '(s)' / '(l)' / '(g)' / '(aq)'
]], { is_element = function(_, _, symbol) return elements[symbol] end })

local function ce(args, kwargs)
  local value = chemistry.argument("ce", args, kwargs)
  if quarto.doc.is_format("html") and formula:match(value) then
    -- The grammar admits only ASCII letters, digits and parentheses.
    local html = value:gsub("([0-9]+)", "<sub>%1</sub>")
    return pandoc.RawInline("html", html)
  end
  return chemistry.math_inline("ce", value)
end

return { ce = ce }
