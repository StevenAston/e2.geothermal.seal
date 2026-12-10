-- scipub checks (SPEC §8). Runs at post-quarto after filters/values.lua:
-- shortcodes are resolved (their output is raw TeX or HTML, which the text
-- checks skip) and citeproc has not run yet.
--
-- Warnings (bare number with unit, hand-written citation) are added to the
-- `scipub-warnings` metadata list, which filters/summary.lua prints as one
-- block. Errors (Unicode for PDF, unknown citation key) fail the render.

local units = require("../lib/units")
local path = pandoc.path

-- Stands in for an element the text checks skip: maths, code, raw output
-- (shortcodes), citations, `.literal` spans and other nested inlines.
local SKIP = "\1"

local function flatten(inlines)
  local parts = {}
  for _, el in ipairs(inlines) do
    if el.t == "Str" then
      parts[#parts + 1] = el.text
    elseif el.t == "Space" or el.t == "SoftBreak" or el.t == "LineBreak" then
      parts[#parts + 1] = " "
    else
      parts[#parts + 1] = SKIP
    end
  end
  return table.concat(parts)
end

-- Bare number with unit -------------------------------------------------------

-- Symbols `qty` accepts that are also words or panel and stage labels in
-- prose ("1 in 5", "panel 2 a", "3 pm", "stage 2 A"): not reported.
local NOT_UNITS = {
  a = true, d = true, l = true, ["in"] = true, pm = true,
  A = true, C = true, D = true, F = true, H = true, S = true, T = true,
}

-- Space, no-break space, narrow no-break space, thin space.
local GAPS = { " ", "\u{A0}", "\u{202F}", "\u{2009}" }
local NUMBER = re.compile([[
  number <- { ('+' / '-' / '−')? ([0-9]+ (',' [0-9]+)* ('.' [0-9]+)? / '.' [0-9]+)
            ([eE] ('+' / '-' / '−')? [0-9]+)? } {}
]])

local function bare_numbers(text, found)
  local pos = 1
  while true do
    local s = text:find("[+%-%d.−]", pos)
    if not s then return end
    local num, next_pos = NUMBER:match(text, s)
    pos = next_pos or s + 1
    -- Skip digits inside words, formulas and versions (H2O, v1.2).
    if num and (s == 1 or not text:sub(s - 1, s - 1):match("[%w%._]")) then
      local rest = text:sub(pos)
      local gap = ""
      for _, g in ipairs(GAPS) do
        if rest:sub(1, #g) == g then gap = g; break end
      end
      local unit = rest:sub(#gap + 1):match("^[^%s,;:!?%(%)%[%]" .. SKIP .. "]+") or ""
      for _, g in ipairs(GAPS) do
        local i = unit:find(g, 1, true)
        if i then unit = unit:sub(1, i - 1) end
      end
      unit = unit:gsub("%.$", "")
      -- Without a gap only % and ° units count, so "3D" or "1990s" do not.
      if unit ~= "" and not NOT_UNITS[unit]
        and (gap ~= "" or unit:match("^%%") or unit:match("^\u{B0}"))
        and units.is_unit(unit) then
        found[#found + 1] = num .. gap .. unit
      end
    end
  end
end

-- Hand-written citation --------------------------------------------------------

-- Recognise common surname particles without treating arbitrary phrases as names.
local space = lpeg.S(" \t")^1
local particle_word = lpeg.C(lpeg.R("az", "AZ")^1) * space
local particles = {}
for word in ("van von de del der den da dos das di du la le ten ter"):gmatch("%S+") do
  particles[word] = true
end
local function is_particle(_, _, word)
  return particles[word:lower()]
end
local family_name = lpeg.R("AZ", "\195\197") * (lpeg.R("az", "AZ", "09", "\128\255") + lpeg.S("'-"))^0
local name = lpeg.C(lpeg.Cmt(particle_word, is_particle)^1 * family_name + family_name) * lpeg.Cp()
local author_connector = space * (lpeg.P("and") + lpeg.P("&")) * space

-- Capitalised words that precede a year without being an author.
local NOT_NAMES = {}
for w in ([[January February March April May June July August September
  October November December Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec
  Spring Summer Autumn Fall Winter Figure Figures Fig Table Tables Section
  Sections Equation Eq Appendix Chapter Part Phase Stage Step Run Version
  Volume Vol Model Case Scenario Sample Well Site Test Year Day Week Month
  Since Before After From In By Until Circa AD BC CE BCE]]):gmatch("%S+") do
  NOT_NAMES[w] = true
end

local function multiple_authors(text, pos)
  local et_al_end = text:match("^%s+et%s+al%.?()", pos)
  if et_al_end then return et_al_end end
  local second = author_connector:match(text, pos)
  if second then
    local _, second_end = name:match(text, second)
    return second_end
  end
end

-- "Smith et al., 2016", "Smith and Jones 2016", "Smith, 2016a, p. 4".
local function is_author_year(part)
  part = part:gsub("^%s+", ""):gsub("^see%s+", ""):gsub("^e%.g%.,?%s+", ""):gsub("^cf%.%s+", "")
  local first, pos = name:match(part)
  if not first or NOT_NAMES[first] then return false end
  local year, tail = part:match("^,?%s+(%d%d%d%d)%l?(.*)$", multiple_authors(part, pos) or pos)
  year = tonumber(year)
  return year and year >= 1600 and year <= 2099 and (tail == "" or tail:match("^[,%s]"))
end

local function citations(text, found)
  -- Pandoc's smart extension puts a no-break space after "al." and other
  -- abbreviations.
  text = text:gsub("\u{A0}", " ")
  for group in text:gmatch("%b()") do
    for part in (group:sub(2, -2) .. ";"):gmatch("([^;]*);") do
      if is_author_year(part) then
        found[#found + 1] = group
        break
      end
    end
  end
  local next_start = 1
  for start in text:gmatch("()%f[%w\128-\255]") do
    if start >= next_start then
      local first, pos = name:match(text, start)
      local authors_end = first and not NOT_NAMES[first] and multiple_authors(text, pos)
      local finish = authors_end and text:match("^%s+%(%d%d%d%d%l?%)()", authors_end)
      if finish then
        found[#found + 1] = text:sub(start, finish - 1)
        next_start = finish
      end
    end
  end
end

-- Unicode for pdfLaTeX ---------------------------------------------------------

-- Characters pdfLaTeX typesets without the preamble table, measured with
-- TinyTeX (T1 fontenc, lmodern, the kit's preamble) on text passed through
-- Pandoc's LaTeX writer, which rewrites U+200B and U+202F. Fixture
-- checks-unicode-allowed compiles every character allowed here.
local NATIVE = {
  { 0x00A0, 0x0125 }, { 0x0128, 0x0137 }, { 0x0139, 0x013E }, { 0x0141, 0x0148 },
  { 0x014A, 0x0165 }, { 0x0168, 0x017E }, { 0x0192, 0x0192 }, { 0x01C4, 0x01D4 },
  { 0x01E2, 0x01E3 }, { 0x01E6, 0x01EB }, { 0x01F0, 0x01F0 }, { 0x01F4, 0x01F5 },
  { 0x0218, 0x021B }, { 0x0232, 0x0233 }, { 0x0237, 0x0237 }, { 0x02C6, 0x02C7 },
  { 0x02D8, 0x02D9 }, { 0x02DB, 0x02DD }, { 0x0E3F, 0x0E3F }, { 0x1E02, 0x1E03 },
  { 0x1E0D, 0x1E0D }, { 0x1E1E, 0x1E21 }, { 0x1E25, 0x1E25 }, { 0x1E30, 0x1E31 },
  { 0x1E37, 0x1E37 }, { 0x1E43, 0x1E43 }, { 0x1E45, 0x1E45 }, { 0x1E47, 0x1E47 },
  { 0x1E5B, 0x1E5B }, { 0x1E63, 0x1E63 }, { 0x1E6D, 0x1E6D }, { 0x1E8E, 0x1E91 },
  { 0x1E9E, 0x1E9E }, { 0x1EF2, 0x1EF3 }, { 0x200B, 0x200C }, { 0x2010, 0x2016 },
  { 0x2018, 0x201A }, { 0x201C, 0x201E }, { 0x2020, 0x2022 }, { 0x2026, 0x2026 },
  { 0x202F, 0x2031 }, { 0x2039, 0x203B }, { 0x203D, 0x203D }, { 0x2044, 0x2044 },
  { 0x204E, 0x204E }, { 0x2052, 0x2052 }, { 0x20A1, 0x20A1 }, { 0x20A4, 0x20A4 },
  { 0x20A6, 0x20A6 }, { 0x20A9, 0x20A9 }, { 0x20AB, 0x20AC }, { 0x20B1, 0x20B1 },
  { 0x2103, 0x2103 }, { 0x2116, 0x2117 }, { 0x211E, 0x211E }, { 0x2120, 0x2120 },
  { 0x2122, 0x2122 }, { 0x2126, 0x2127 }, { 0x212E, 0x212E }, { 0x2190, 0x2193 },
  { 0x2329, 0x232A }, { 0x2422, 0x2423 }, { 0x25E6, 0x25E6 }, { 0x25EF, 0x25EF },
  { 0x266A, 0x266A }, { 0x27E8, 0x27E9 }, { 0xFB00, 0xFB06 }, { 0xFEFF, 0xFEFF },
}

-- LaTeX's \MakeUppercase turns these supported lowercase characters into
-- uppercase characters that the PDF preamble and fonts cannot typeset.
local UPPERCASE_UNSUPPORTED = {}
for _, cp in utf8.codes("µƒαβεκμνρτχḍḥḷṃṅṇṛṣṭ") do UPPERCASE_UNSUPPORTED[cp] = true end

-- The `\newunicodechar` table in latex/preamble.tex, read so the check and
-- the table cannot drift apart.
local function preamble_table()
  local p = path.join({ path.directory(PANDOC_SCRIPT_FILE), "..", "latex", "preamble.tex" })
  local f = assert(io.open(p, "rb"), "scipub: checks: cannot read " .. p)
  local tex = f:read("a")
  f:close()
  local set = {}
  for ch in tex:gmatch("\\newunicodechar{([^}]+)}") do set[utf8.codepoint(ch)] = true end
  return set
end

local function typesets(cp, table_set)
  if cp < 0x80 or table_set[cp] then return true end
  for _, r in ipairs(NATIVE) do
    if cp >= r[1] and cp <= r[2] then return true end
  end
  return false
end

-- Text, inline code and code blocks; maths is left to LaTeX.
local function unicode_errors(blocks, docname)
  local table_set, seen, errors = preamble_table(), {}, {}
  local function scan(text, in_verbatim, in_section_heading)
    for _, cp in utf8.codes(text) do
      local reason
      if not typesets(cp, table_set) then
        reason = "has no pdfLaTeX mapping"
      elseif in_verbatim and (cp == 0x200B or cp == 0x202F) then
        reason = "has no pdfLaTeX mapping inside fenced code"
      elseif in_section_heading and UPPERCASE_UNSUPPORTED[cp] then
        reason = "has no pdfLaTeX mapping after uppercasing the section heading"
      end
      if reason and not seen[cp] then
        seen[cp] = true
        errors[#errors + 1] = string.format(
          "scipub: %s: unicode: %s (U+%04X) in \"%s\" %s",
          docname, utf8.char(cp), cp, text, reason)
      end
    end
  end
  blocks:walk({
    traverse = "topdown",
    Header = function(h)
      if h.level == 1 then
        h.content:walk({
          Str = function(s) scan(s.text, false, true) end,
          Code = function(c) scan(c.text, false, true) end,
        })
        return h, false
      end
    end,
    Str = function(s) scan(s.text) end,
    Code = function(c) scan(c.text) end,
    CodeBlock = function(c) scan(c.text, true) end,
  })
  return errors
end

-- Unknown citation key -----------------------------------------------------------

local function unknown_keys(doc)
  local ids, order = {}, {}
  doc:walk({
    Cite = function(c)
      for _, ci in ipairs(c.citations) do
        if ci.id ~= "*" and not ids[ci.id] then
          ids[ci.id] = true
          order[#order + 1] = ci.id
        end
      end
    end,
  })
  if #order == 0 then return {} end
  -- A missing or unreadable bibliography is reported by citeproc itself.
  local ok, refs = pcall(pandoc.utils.references, doc)
  if not ok then return {} end
  local known = {}
  for _, r in ipairs(refs) do known[r.id] = true end
  local unknown = {}
  for _, id in ipairs(order) do
    if not known[id] then unknown[#unknown + 1] = id end
  end
  table.sort(unknown)
  return unknown
end

-- Pandoc implicit figures store the same source text as the visible caption
-- and the image's alt text. Drop the redundant copy in the warnings walk.
local function omit_repeated_alt(figure)
  local body, caption = figure.content, figure.caption.long
  if #body ~= 1 or #caption ~= 1 then return end
  local block, label = body[1], caption[1]
  if (block.t ~= "Plain" and block.t ~= "Para") or #block.content ~= 1
    or (label.t ~= "Plain" and label.t ~= "Para") then return end
  local image = block.content[1]
  if image.t == "Image" and pandoc.utils.equals(image.caption, label.content) then
    image.caption = {}
    block.content = { image }
    figure.content = { block }
    return figure
  end
end

local function Pandoc(doc)
  local docname = path.filename(quarto.doc.input_file)
  local numbers, cites = {}, {}

  -- Top-down so a `.literal` span or a citation can stop the walk from
  -- reaching its content.
  doc.blocks:walk({
    traverse = "topdown",
    Div = function(div)
      if div.classes:includes("scipub-provenance") then return div, false end
    end,
    Figure = omit_repeated_alt,
    Span = function(s)
      if s.classes:includes("literal") then return s, false end
    end,
    Cite = function(c) return c, false end,
    Inlines = function(list)
      local text = flatten(list)
      bare_numbers(text, numbers)
      citations(text, cites)
    end,
  })

  local warnings = doc.meta["scipub-warnings"] or pandoc.MetaList({})
  for _, m in ipairs(numbers) do
    warnings:insert("scipub: " .. docname .. ": bare number with unit: " .. m
      .. "; use qty or val, or mark it [" .. m .. "]{.literal}")
  end
  for _, m in ipairs(cites) do
    warnings:insert("scipub: " .. docname .. ": hand-written citation: " .. m
      .. "; cite with [@key] from the bibliography")
  end
  if #warnings > 0 then doc.meta["scipub-warnings"] = warnings end

  local errors = {}
  if quarto.doc.is_format("latex") then errors = unicode_errors(doc.blocks, docname) end
  local unknown = unknown_keys(doc)
  if #unknown > 0 then
    errors[#errors + 1] = "scipub: " .. docname .. ": citation: unknown key"
      .. (#unknown > 1 and "s " or " ") .. table.concat(unknown, ", ")
      .. "; add to the bibliography or correct the key"
  end
  if #errors > 0 then assert(false, table.concat(errors, "\n")) end
  return doc
end

return { { Pandoc = Pandoc } }
