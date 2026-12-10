-- Shared number formatting, SI unit parsing, and Imperial conversion for
-- scipub shortcodes (`num`, `qty`, and T6 `val`).

local M = {}

local function scipub_error(shortcode, msg)
  local file = quarto and quarto.doc and quarto.doc.input_file
    and pandoc.path.filename(quarto.doc.input_file) or "<unknown>"
  assert(false, "scipub: " .. file .. ": " .. shortcode .. ": " .. msg)
end

M.error = scipub_error

local function trim(s)
  return tostring(s or ""):match("^%s*(.-)%s*$")
end

-- Parse a plain decimal or scientific-notation number literal.
-- Rejects grouping commas, bare dots, and non-numeric values.
function M.parse_number(shortcode, raw)
  local s = trim(raw)
  if s == "" then
    scipub_error(shortcode, "number must not be empty")
  end

  local sign = ""
  local body = s
  local first = s:sub(1, 1)
  if first == "+" or first == "-" then
    sign = first
    body = s:sub(2)
  end

  local mantissa, exp_str = body:match("^([^eE]+)[eE](.+)$")
  if not mantissa then
    mantissa = body
    exp_str = nil
  elseif not exp_str:match("^[+-]?[0-9]+$") then
    scipub_error(shortcode, "invalid number '" .. raw .. "'")
  end

  local int_part, frac_part = mantissa:match("^([0-9]+)%.([0-9]+)$")
  if not int_part then
    if mantissa:match("^[0-9]+$") then
      int_part, frac_part = mantissa, ""
    else
      scipub_error(shortcode, "invalid number '" .. raw .. "'")
    end
  end

  local value = tonumber(s)
  if not value or value ~= value or math.abs(value) == math.huge then
    scipub_error(shortcode, "invalid number '" .. raw .. "'")
  end
  if value == 0 then
    value = 0
  end

  local all_digits = int_part .. frac_part
  local stripped = all_digits:gsub("^0+", "")
  local sig_figs
  if stripped == "" then
    sig_figs = (frac_part ~= "") and (#frac_part + 1) or 1
  else
    sig_figs = #stripped
  end

  local exp_num = exp_str and tonumber(exp_str) or 0
  local place = #frac_part - exp_num

  return {
    raw = s,
    value = value,
    sign = sign,
    explicit_plus = sign == "+",
    negative = (value < 0),
    int_part = int_part,
    frac_part = frac_part,
    exp_str = exp_str,
    sig_figs = sig_figs,
    place = place,
  }
end

local function make_parts(negative, explicit_plus, value, int_str, frac_str, exp_str, opts)
  local sign_always = opts and opts.sign == "always"
  local sign_char = ""
  if negative and value ~= 0 then
    sign_char = "-"
  elseif (sign_always and value > 0) or (explicit_plus and value >= 0) then
    sign_char = "+"
  end
  return {
    sign = sign_char,
    int_str = int_str,
    frac_str = frac_str or "",
    exp_str = exp_str or "",
    value = value,
  }
end

local function round_decimals(value, d, explicit_plus, opts)
  local negative = value < 0
  local abs_val = math.abs(value)
  if abs_val == 0 then
    local frac = d > 0 and string.rep("0", d) or ""
    return make_parts(false, explicit_plus, 0, "0", frac, nil, opts)
  end

  local int_str, frac_str
  if d >= 0 then
    local factor = 10 ^ d
    local scaled_num = abs_val * factor
    if scaled_num < 1e15 then
      local scaled = math.floor(scaled_num + 0.5 + 1e-12)
      local digits = string.format("%.0f", scaled)
      if d == 0 then
        int_str, frac_str = digits, ""
      elseif #digits > d then
        int_str = digits:sub(1, #digits - d)
        frac_str = digits:sub(#digits - d + 1)
      else
        int_str = "0"
        frac_str = string.rep("0", d - #digits) .. digits
      end
    else
      local formatted = string.format("%." .. d .. "f", abs_val)
      local ip, fp = formatted:match("^([0-9]+)%.([0-9]+)$")
      if ip then
        int_str, frac_str = ip, fp
      else
        int_str, frac_str = formatted, ""
      end
    end
  else
    local step = 10 ^ (-d)
    local scaled = math.floor(abs_val / step + 0.5 + 1e-12)
    int_str = (scaled == 0) and "0" or (string.format("%.0f", scaled) .. string.rep("0", -d))
    frac_str = ""
  end

  local rounded_zero = (int_str == "0") and (frac_str == "" or frac_str:match("^0+$") ~= nil)
  local eff_val = rounded_zero and 0 or (negative and -abs_val or abs_val)
  return make_parts(negative and not rounded_zero, explicit_plus, eff_val, int_str, frac_str, nil, opts)
end

local function round_sig(value, s, explicit_plus, opts)
  local sig = math.min(math.max(1, s), 14)
  local negative = value < 0
  local abs_val = math.abs(value)
  if abs_val == 0 then
    return make_parts(false, explicit_plus, 0, "0", "", nil, opts)
  end

  local e = math.floor(math.log(abs_val, 10))
  if abs_val >= 10 ^ (e + 1) then
    e = e + 1
  elseif abs_val < 10 ^ e then
    e = e - 1
  end

  local p = sig - 1 - e
  local scaled
  if p >= 0 then
    scaled = math.floor(abs_val * (10 ^ p) + 0.5 + 1e-12)
  else
    scaled = math.floor(abs_val / (10 ^ (-p)) + 0.5 + 1e-12)
  end

  local limit = 10 ^ sig
  if scaled >= limit then
    e = e + 1
    p = p - 1
    scaled = math.floor(scaled / 10 + 0.5 + 1e-12)
  end

  local digits = string.format("%.0f", scaled)
  local int_str, frac_str, exp_str
  if e < -4 or e >= 9 then
    int_str = digits:sub(1, 1)
    frac_str = (sig > 1) and digits:sub(2) or ""
    exp_str = tostring(e)
  elseif p <= 0 then
    int_str = digits .. string.rep("0", -p)
    frac_str = ""
    exp_str = nil
  elseif sig > p then
    int_str = digits:sub(1, sig - p)
    frac_str = digits:sub(sig - p + 1)
    exp_str = nil
  else
    int_str = "0"
    frac_str = string.rep("0", p - sig) .. digits
    exp_str = nil
  end

  return make_parts(negative, explicit_plus, value, int_str, frac_str, exp_str, opts)
end

local function group_thousands(int_str)
  if #int_str < 4 then
    return int_str
  end
  local rem = #int_str % 3
  local chunks = {}
  local pos = 1
  if rem > 0 then
    chunks[1] = int_str:sub(1, rem)
    pos = rem + 1
  end
  while pos <= #int_str do
    chunks[#chunks + 1] = int_str:sub(pos, pos + 2)
    pos = pos + 3
  end
  return table.concat(chunks, ",")
end

local function parts_to_strings(parts)
  local tex_mantissa = parts.sign .. parts.int_str
    .. (parts.frac_str ~= "" and ("." .. parts.frac_str) or "")
  local tex_num = tex_mantissa
    .. (parts.exp_str ~= "" and ("e" .. parts.exp_str) or "")

  local html_sign = (parts.sign == "-") and "\u{2212}" or parts.sign
  local html_mantissa = html_sign .. group_thousands(parts.int_str)
    .. (parts.frac_str ~= "" and ("." .. parts.frac_str) or "")
  local html_num = html_mantissa
  if parts.exp_str ~= "" then
    local exp_sign, exp_digits = parts.exp_str:match("^([+-]?)([0-9]+)$")
    exp_digits = exp_digits:gsub("^0+", "")
    if exp_digits == "" then
      exp_digits = "0"
    end
    local html_exp = (exp_sign == "-" and exp_digits ~= "0")
      and ("\u{2212}" .. exp_digits) or exp_digits
    html_num = html_mantissa .. "\u{202f}\u{00d7}\u{202f}10<sup>" .. html_exp .. "</sup>"
  end

  local digits = (parts.int_str .. parts.frac_str):gsub("^0+", "")
  local eff_sig = (digits == "") and ((parts.frac_str ~= "") and (#parts.frac_str + 1) or 1) or #digits
  local exp_val = (parts.exp_str ~= "") and tonumber(parts.exp_str) or 0
  local eff_place = #parts.frac_str - exp_val

  return {
    tex = tex_num,
    html = html_num,
    value = parts.value,
    sig_figs = eff_sig,
    place = eff_place,
  }
end

local function parse_int_opt(shortcode, name, raw, min_val)
  if raw == nil then
    return nil
  end
  local n = tonumber(raw)
  if type(raw) == "string" and not trim(raw):match("^[+-]?[0-9]+$") then
    scipub_error(shortcode, name .. " must be an integer, got '" .. raw .. "'")
  end
  if not n or n ~= math.floor(n) or (min_val and n < min_val) then
    scipub_error(shortcode, name .. " must be an integer" .. (min_val and (" >= " .. min_val) or ""))
  end
  return math.floor(n)
end

-- Format a number (string or Lua number) with optional { digits, sig, sign }.
function M.format_num(shortcode, num_input, opts)
  opts = opts or {}
  if opts.sign ~= nil and opts.sign ~= "always" then
    scipub_error(shortcode, "unknown sign option '" .. tostring(opts.sign) .. "'")
  end
  if opts.digits ~= nil and opts.sig ~= nil then
    scipub_error(shortcode, "cannot specify both digits and sig")
  end

  local info
  if type(num_input) == "table" and num_input.value ~= nil then
    info = num_input
  elseif type(num_input) == "number" then
    info = M.parse_number(shortcode, string.format("%.15g", num_input))
  else
    info = M.parse_number(shortcode, num_input)
  end

  local digits = parse_int_opt(shortcode, "digits", opts.digits, nil)
  local sig = parse_int_opt(shortcode, "sig", opts.sig, 1)

  local parts
  if digits ~= nil then
    parts = round_decimals(info.value, digits, info.explicit_plus, opts)
  elseif sig ~= nil then
    parts = round_sig(info.value, sig, info.explicit_plus, opts)
  else
    parts = make_parts(info.negative, info.explicit_plus, info.value,
      info.int_part, info.frac_part, info.exp_str, opts)
  end

  local res = parts_to_strings(parts)
  res.info = info
  return res
end

-- Exact non-SI and atomic units (never accept SI prefixes).
local ATOMIC_UNITS = {
  ["%"] = { tex = "\\percent", html = "%" },
  percent = { tex = "\\percent", html = "%" },
  ["°C"] = { tex = "\\degreeCelsius", html = "°C" },
  degC = { tex = "\\degreeCelsius", html = "°C" },
  ["°F"] = { tex = "\\degreeFahrenheit", html = "°F" },
  degF = { tex = "\\degreeFahrenheit", html = "°F" },
  ["°"] = { tex = "\\degree", html = "°" },
  deg = { tex = "\\degree", html = "°" },
  min = { tex = "\\minute", html = "min" },
  h = { tex = "\\hour", html = "h" },
  hr = { tex = "\\hour", html = "h" },
  d = { tex = "\\day", html = "d" },
  day = { tex = "\\day", html = "d" },
  a = { tex = "\\annum", html = "a" },
  yr = { tex = "\\scipubyear", html = "yr" },
  t = { tex = "\\tonne", html = "t" },
  tonne = { tex = "\\tonne", html = "t" },
  atm = { tex = "\\atmosphere", html = "atm" },
  ppm = { tex = "\\ppm", html = "ppm" },
  ppb = { tex = "\\ppb", html = "ppb" },
  ["in"] = { tex = "\\inch", html = "in" },
  ft = { tex = "\\foot", html = "ft" },
  yd = { tex = "\\yard", html = "yd" },
  mi = { tex = "\\mile", html = "mi" },
  acre = { tex = "\\acre", html = "acre" },
  oz = { tex = "\\ounce", html = "oz" },
  lb = { tex = "\\pound", html = "lb" },
  ton = { tex = "\\shortton", html = "ton" },
  psi = { tex = "\\psi", html = "psi" },
  ksi = { tex = "\\ksi", html = "ksi" },
  gal = { tex = "\\gallon", html = "gal" },
  bbl = { tex = "\\barrel", html = "bbl" },
  Btu = { tex = "\\btu", html = "Btu" },
  BTU = { tex = "\\btu", html = "Btu" },
}

local SI_PREFIXES = {
  f = { tex = "\\femto", html = "f" },
  p = { tex = "\\pico", html = "p" },
  n = { tex = "\\nano", html = "n" },
  u = { tex = "\\micro", html = "µ" },
  ["µ"] = { tex = "\\micro", html = "µ" },
  m = { tex = "\\milli", html = "m" },
  c = { tex = "\\centi", html = "c" },
  d = { tex = "\\deci", html = "d" },
  h = { tex = "\\hecto", html = "h" },
  k = { tex = "\\kilo", html = "k" },
  M = { tex = "\\mega", html = "M" },
  G = { tex = "\\giga", html = "G" },
  T = { tex = "\\tera", html = "T" },
  P = { tex = "\\peta", html = "P" },
}

local SI_BASES = {
  m = { tex = "\\metre", html = "m" },
  g = { tex = "\\gram", html = "g" },
  s = { tex = "\\second", html = "s" },
  A = { tex = "\\ampere", html = "A" },
  K = { tex = "\\kelvin", html = "K" },
  mol = { tex = "\\mole", html = "mol" },
  cd = { tex = "\\candela", html = "cd" },
  Hz = { tex = "\\hertz", html = "Hz" },
  N = { tex = "\\newton", html = "N" },
  Pa = { tex = "\\pascal", html = "Pa" },
  J = { tex = "\\joule", html = "J" },
  W = { tex = "\\watt", html = "W" },
  C = { tex = "\\coulomb", html = "C" },
  V = { tex = "\\volt", html = "V" },
  F = { tex = "\\farad", html = "F" },
  ["Ω"] = { tex = "\\ohm", html = "Ω" },
  ohm = { tex = "\\ohm", html = "Ω" },
  S = { tex = "\\siemens", html = "S" },
  T = { tex = "\\tesla", html = "T" },
  H = { tex = "\\henry", html = "H" },
  L = { tex = "\\litre", html = "L" },
  l = { tex = "\\litre", html = "L" },
  eV = { tex = "\\electronvolt", html = "eV" },
  bar = { tex = "\\bar", html = "bar" },
  D = { tex = "\\darcy", html = "D" },
  Wh = { tex = "\\watt\\hour", html = "Wh", composite = true },
}

local function resolve_atom(sym)
  if ATOMIC_UNITS[sym] then
    return ATOMIC_UNITS[sym]
  end
  if SI_BASES[sym] then
    return SI_BASES[sym]
  end

  -- Prefixes are single ASCII bytes except U+00B5 (µ, 2 bytes in UTF-8).
  local prefix, base
  if sym:sub(1, 2) == "µ" then
    prefix = SI_PREFIXES["µ"]
    base = SI_BASES[sym:sub(3)]
  elseif #sym >= 2 then
    prefix = SI_PREFIXES[sym:sub(1, 1)]
    base = SI_BASES[sym:sub(2)]
  end
  if prefix and base then
    return {
      tex = prefix.tex .. base.tex,
      html = prefix.html .. base.html,
      composite = base.composite,
    }
  end
  return nil
end

local SUPERSCRIPTS = {
  { "⁰", "0" }, { "¹", "1" }, { "²", "2" }, { "³", "3" }, { "⁴", "4" },
  { "⁵", "5" }, { "⁶", "6" }, { "⁷", "7" }, { "⁸", "8" }, { "⁹", "9" },
  { "⁺", "+" }, { "⁻", "-" }, { "μ", "µ" }, { "·", "*" },
}

local function normalize_unit_chars(s)
  for _, pair in ipairs(SUPERSCRIPTS) do
    s = s:gsub(pair[1], pair[2])
  end
  return s
end

local function parse_factor_list(shortcode, raw_unit, segment, in_den, factors)
  local cleaned = segment:gsub("[%*%s%.]+", " "):match("^%s*(.-)%s*$")
  if cleaned == "" then
    scipub_error(shortcode, "invalid unit '" .. raw_unit .. "'")
  end
  for tok in cleaned:gmatch("%S+") do
    local sym, pow_str = tok:match("^(.+)%^([+-]?[0-9]+)$")
    if not sym then
      sym, pow_str = tok:match("^(.-[^0-9+-])([+-]?[0-9]+)$")
    end
    local pow
    if sym then
      pow = tonumber(pow_str)
      if not pow or pow == 0 then
        scipub_error(shortcode, "invalid unit '" .. raw_unit .. "'")
      end
    else
      sym = tok
      pow = 1
    end

    if in_den then
      if pow < 1 then
        scipub_error(shortcode, "invalid unit '" .. raw_unit .. "'")
      end
      pow = -pow
    end

    local atom = resolve_atom(sym)
    if not atom then
      scipub_error(shortcode, "unknown unit '" .. raw_unit .. "'")
    end
    factors[#factors + 1] = { atom = atom, power = pow }
  end
end

local function format_factor_tex(atom, power)
  if power == 1 then
    return atom.tex
  elseif power == 2 and not atom.composite then
    return "\\square" .. atom.tex
  elseif power == 3 and not atom.composite then
    return "\\cubic" .. atom.tex
  elseif power == -1 and not atom.composite then
    return "\\per" .. atom.tex
  elseif power == -2 and not atom.composite then
    return "\\per\\square" .. atom.tex
  elseif power == -3 and not atom.composite then
    return "\\per\\cubic" .. atom.tex
  else
    return atom.tex .. "\\tothe{" .. tostring(power) .. "}"
  end
end

local function format_factor_html(atom, power)
  if power == 1 then
    return atom.html
  elseif power > 1 then
    return atom.html .. "<sup>" .. tostring(power) .. "</sup>"
  else
    return atom.html .. "<sup>\u{2212}" .. tostring(-power) .. "</sup>"
  end
end

-- Parse a compound unit string and return { tex = ..., html = ... }.
function M.parse_unit(shortcode, raw_unit)
  local trimmed = trim(raw_unit)
  if trimmed == "" then
    scipub_error(shortcode, "unit must not be empty")
  end
  local norm = normalize_unit_chars(trimmed)
  local factors = {}

  local slash = norm:find("/", 1, true)
  if slash then
    if norm:find("/", slash + 1, true) then
      scipub_error(shortcode, "ambiguous or invalid unit '" .. raw_unit .. "'")
    end
    local num_part = trim(norm:sub(1, slash - 1))
    local den_part = trim(norm:sub(slash + 1))
    if num_part == "" or den_part == "" or num_part:find("[%(%)]") then
      scipub_error(shortcode, "ambiguous or invalid unit '" .. raw_unit .. "'")
    end
    if num_part ~= "1" then
      parse_factor_list(shortcode, raw_unit, num_part, false, factors)
    end
    local den_str
    if den_part:sub(1, 1) == "(" then
      local inner = den_part:sub(2, -2)
      if not den_part:match("^%b()$") or inner:find("[%(%)]") then
        scipub_error(shortcode, "ambiguous or invalid unit '" .. raw_unit .. "'")
      end
      den_str = inner
    else
      if den_part:find("[%s%*%(%)]") then
        scipub_error(shortcode, "ambiguous or invalid unit '" .. raw_unit .. "'")
      end
      den_str = den_part
    end
    parse_factor_list(shortcode, raw_unit, den_str, true, factors)
  else
    if norm:find("[%(%)]") then
      scipub_error(shortcode, "ambiguous or invalid unit '" .. raw_unit .. "'")
    end
    parse_factor_list(shortcode, raw_unit, norm, false, factors)
  end

  local tex_parts, html_parts = {}, {}
  for i, f in ipairs(factors) do
    tex_parts[i] = format_factor_tex(f.atom, f.power)
    html_parts[i] = format_factor_html(f.atom, f.power)
  end

  return {
    tex = table.concat(tex_parts, ""),
    html = table.concat(html_parts, "\u{202f}"),
  }
end

-- Explicit NIST SP 811 conversion constants and five unit-family table.
local INCH_M = 0.0254
local FOOT_M = 0.3048
local YARD_M = 0.9144
local MILE_M = 1609.344
local LB_KG = 0.45359237
local OZ_KG = LB_KG / 16
local SHORT_TON_KG = 907.18474
local PSI_PA = LB_KG * 9.80665 / (INCH_M * INCH_M)
local KSI_PA = 1000 * PSI_PA
local GAL_M3 = 231 * (INCH_M ^ 3)
local BBL_M3 = 42 * GAL_M3
local FT3_M3 = FOOT_M ^ 3
local IN3_M3 = INCH_M ^ 3
local MI3_M3 = MILE_M ^ 3

local IMP_CONVERSIONS = {
  -- Length
  ["mm->in"] = { kind = "scale", factor = 0.001 / INCH_M },
  ["cm->in"] = { kind = "scale", factor = 0.01 / INCH_M },
  ["m->in"]  = { kind = "scale", factor = 1 / INCH_M },
  ["m->ft"]  = { kind = "scale", factor = 1 / FOOT_M },
  ["m->yd"]  = { kind = "scale", factor = 1 / YARD_M },
  ["m->mi"]  = { kind = "scale", factor = 1 / MILE_M },
  ["km->ft"] = { kind = "scale", factor = 1000 / FOOT_M },
  ["km->mi"] = { kind = "scale", factor = 1000 / MILE_M },

  -- Mass
  ["g->oz"]   = { kind = "scale", factor = 0.001 / OZ_KG },
  ["g->lb"]   = { kind = "scale", factor = 0.001 / LB_KG },
  ["kg->oz"]  = { kind = "scale", factor = 1 / OZ_KG },
  ["kg->lb"]  = { kind = "scale", factor = 1 / LB_KG },
  ["t->lb"]   = { kind = "scale", factor = 1000 / LB_KG },
  ["t->ton"]  = { kind = "scale", factor = 1000 / SHORT_TON_KG },
  ["Mg->ton"] = { kind = "scale", factor = 1000 / SHORT_TON_KG },

  -- Pressure
  ["Pa->psi"]  = { kind = "scale", factor = 1 / PSI_PA },
  ["kPa->psi"] = { kind = "scale", factor = 1000 / PSI_PA },
  ["MPa->psi"] = { kind = "scale", factor = 1e6 / PSI_PA },
  ["MPa->ksi"] = { kind = "scale", factor = 1e6 / KSI_PA },
  ["GPa->psi"] = { kind = "scale", factor = 1e9 / PSI_PA },
  ["GPa->ksi"] = { kind = "scale", factor = 1e9 / KSI_PA },
  ["bar->psi"] = { kind = "scale", factor = 1e5 / PSI_PA },

  -- Temperature (offset + scale)
  ["°C->°F"] = { kind = "offset", fn = function(c) return c * 9 / 5 + 32 end },
  ["K->°F"]  = { kind = "offset", fn = function(k) return (k - 273.15) * 9 / 5 + 32 end },

  -- Volume
  ["mL->in3"]  = { kind = "scale", factor = 1e-6 / IN3_M3 },
  ["cm3->in3"] = { kind = "scale", factor = 1e-6 / IN3_M3 },
  ["L->gal"]   = { kind = "scale", factor = 1e-3 / GAL_M3 },
  ["L->ft3"]   = { kind = "scale", factor = 1e-3 / FT3_M3 },
  ["L->bbl"]   = { kind = "scale", factor = 1e-3 / BBL_M3 },
  ["m3->ft3"]  = { kind = "scale", factor = 1 / FT3_M3 },
  ["m3->gal"]  = { kind = "scale", factor = 1 / GAL_M3 },
  ["m3->bbl"]  = { kind = "scale", factor = 1 / BBL_M3 },
  ["km3->mi3"] = { kind = "scale", factor = 1e9 / MI3_M3 },
}

local UNIT_ALIASES = {
  degC = "°C",
  degF = "°F",
  tonne = "t",
  l = "L",
  ["m^3"] = "m3",
  ["cm^3"] = "cm3",
  ["km^3"] = "km3",
  ["ft^3"] = "ft3",
  ["in^3"] = "in3",
  ["mi^3"] = "mi3",
}

local function canonical_unit(raw)
  local s = normalize_unit_chars(trim(raw)):gsub("%^", "")
  return UNIT_ALIASES[s] or s
end

function M.convert_imperial(shortcode, formatted_si, si_unit_raw, imp_unit_raw, opts)
  local imp_parsed = M.parse_unit(shortcode, imp_unit_raw)
  local key = canonical_unit(si_unit_raw) .. "->" .. canonical_unit(imp_unit_raw)
  local rule = IMP_CONVERSIONS[key]
  if not rule then
    scipub_error(shortcode, string.format("unknown Imperial unit pair '%s -> %s'",
      trim(si_unit_raw), trim(imp_unit_raw)))
  end

  local raw_val = formatted_si.info.value
  local imp_opts = (opts and opts.sign) and { sign = opts.sign } or nil
  local parts
  if rule.kind == "offset" then
    local imp_val = rule.fn(raw_val)
    parts = round_decimals(imp_val, formatted_si.place, false, imp_opts)
  else
    local imp_val = raw_val * rule.factor
    local sig = (opts and opts.sig) and parse_int_opt(shortcode, "sig", opts.sig, 1)
      or formatted_si.sig_figs
    parts = round_sig(imp_val, sig, false, imp_opts)
  end

  local imp_num = parts_to_strings(parts)
  return {
    num = imp_num,
    unit = imp_parsed,
    tex = "\\qty{" .. imp_num.tex .. "}{" .. imp_parsed.tex .. "}",
    html = imp_num.html .. "\u{202f}" .. imp_parsed.html,
  }
end

function M.format_qty(shortcode, num_input, unit_raw, opts)
  opts = opts or {}
  local si_num = M.format_num(shortcode, num_input, opts)
  local si_unit = M.parse_unit(shortcode, unit_raw)
  local tex = "\\qty{" .. si_num.tex .. "}{" .. si_unit.tex .. "}"
  local html = si_num.html .. "\u{202f}" .. si_unit.html

  if opts.imp ~= nil then
    local imp = M.convert_imperial(shortcode, si_num, unit_raw, opts.imp, opts)
    tex = tex .. " (" .. imp.tex .. ")"
    html = html .. " (" .. imp.html .. ")"
  end

  return { tex = tex, html = html }
end

function M.parse_kwargs(shortcode, kwargs, allowed)
  local opts = {}
  for k, v in pairs(kwargs) do
    if not allowed[k] then
      scipub_error(shortcode, "unknown argument '" .. tostring(k) .. "'")
    end
    local s = trim(pandoc.utils.stringify(v))
    if s == "" then
      scipub_error(shortcode, "argument '" .. k .. "' must not be empty")
    end
    opts[k] = s
  end
  return opts
end

-- True if `sym` is a unit `qty` accepts (for the bare-number check).
function M.is_unit(sym)
  return (pcall(M.parse_unit, "check", sym))
end

function M.render_inline(formatted)
  if quarto.doc.is_format("latex") then
    return pandoc.RawInline("latex", formatted.tex)
  end
  return pandoc.RawInline("html", formatted.html)
end

return M
