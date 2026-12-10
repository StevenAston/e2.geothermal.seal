-- Reader for the YAML subset that values-file generators write (PyYAML,
-- ruamel, js-yaml, R yaml): block mappings; plain, single-quoted and
-- double-quoted scalars, including ones wrapped over several lines; `|` and
-- `>` block scalars; comments; an optional `---` start and `...` end.
--
-- Pandoc's metadata reader parses strings as Markdown and drops or rewrites
-- text (a quoted "- 12.3" lost its sign), so the values file is read here.
-- Anything outside the subset (flow style, sequences, anchors, aliases,
-- tags, a second document, duplicate keys) is an error naming the line.
--
-- parse(text) -> map | nil, "line N: message"
--   map    = { kind = "map", line = n, keys = { ...in file order }, items = { [key] = node } }
--   node   = map | { kind = "scalar", line = n, text = s, quoted = bool }
--          | { kind = "null", line = n }
-- Pure Lua: no Pandoc or Quarto calls, so tests/yaml_subset.lua can load it.

local M = {}

local function fail(n, msg) error({ msg = "line " .. n .. ": " .. msg }, 0) end

local function indent_of(s) return #s:match("^ *") end
local function blank(s) return s:match("^%s*$") ~= nil end
local function comment_only(s) return s:match("^%s*#") ~= nil end
local function trim(s) return s:match("^%s*(.-)%s*$") end

-- Line folding shared by plain, quoted and `>` scalars: a break between two
-- lines is a space, each empty line is a newline. `join` parts follow an
-- escaped line break and attach directly.
local function fold(parts)
  local out, prev_empty = parts[1].text, false
  for i = 2, #parts do
    local p = parts[i]
    if p.join then
      out = out .. p.text
    elseif p.text == "" then
      out = out .. "\n"
      prev_empty = true
    else
      out = out .. (prev_empty and "" or " ") .. p.text
      prev_empty = false
    end
    if p.join or p.text ~= "" then prev_empty = false end
  end
  return out
end

local ESCAPES = {
  ["0"] = "\0", a = "\a", b = "\b", t = "\t", ["\t"] = "\t", n = "\n", v = "\v",
  f = "\f", r = "\r", e = "\27", [" "] = " ", ['"'] = '"', ["/"] = "/",
  ["\\"] = "\\", N = "\u{85}", _ = "\u{A0}", L = "\u{2028}", P = "\u{2029}",
}
local HEX_LEN = { x = 2, u = 4, U = 8 }

-- A quoted scalar starting at lines[i] at byte `col` (the opening quote).
-- Returns node, next line index.
local function quoted(lines, i, col, parent_indent)
  local q = lines[i]:sub(col, col)
  local start = i
  local parts = {}
  local s, pos, join = lines[i], col + 1, false
  while true do
    local buf, keep = {}, 0
    local closed_at, escaped_break
    while pos <= #s do
      local c = s:sub(pos, pos)
      if q == "'" and c == "'" then
        if s:sub(pos + 1, pos + 1) == "'" then
          buf[#buf + 1] = "'"; keep = #buf; pos = pos + 2
        else
          closed_at = pos; break
        end
      elseif q == '"' and c == '"' then
        closed_at = pos; break
      elseif q == '"' and c == "\\" then
        local e = s:sub(pos + 1, pos + 1)
        if e == "" then
          escaped_break = true; pos = pos + 1; break
        elseif HEX_LEN[e] then
          local hex = s:sub(pos + 2, pos + 1 + HEX_LEN[e])
          if not hex:match("^%x+$") or #hex ~= HEX_LEN[e] then fail(i, "bad \\" .. e .. " escape") end
          buf[#buf + 1] = utf8.char(tonumber(hex, 16))
          pos = pos + 2 + HEX_LEN[e]
        elseif ESCAPES[e] then
          buf[#buf + 1] = ESCAPES[e]; pos = pos + 2
        else
          fail(i, "unknown escape \\" .. e)
        end
        keep = #buf
      else
        buf[#buf + 1] = c; pos = pos + 1
      end
    end
    local text = table.concat(buf)
    if closed_at then
      local rest = s:sub(closed_at + 1)
      if not rest:match("^%s*$") and not rest:match("^%s+#") then
        fail(i, "text after the closing quote")
      end
      parts[#parts + 1] = { text = (#parts > 0 and not join) and text:match("^[ \t]*(.*)$") or text, join = join }
      return { kind = "scalar", line = start, text = fold(parts), quoted = true }, i + 1
    end
    -- Line ended inside the string: drop trailing unescaped whitespace.
    local kept = table.concat(buf, "", 1, keep)
    local tail = table.concat(buf, "", keep + 1)
    if not escaped_break then tail = tail:gsub("[ \t]+$", "") end
    text = kept .. tail
    if #parts > 0 and not join then text = text:match("^[ \t]*(.*)$") end
    parts[#parts + 1] = { text = text, join = join }
    join = escaped_break
    i = i + 1
    if i > #lines or (not blank(lines[i]) and indent_of(lines[i]) <= parent_indent) then
      fail(start, "unclosed quote")
    end
    s, pos = lines[i], 1
    if join then pos = #s:match("^[ \t]*") + 1 end
  end
end

-- A `|` or `>` block scalar whose header is on lines[i].
local function block_scalar(lines, i, style, chomp, parent_indent)
  local start, body = i, {}
  i = i + 1
  local content_indent
  while i <= #lines do
    local s = lines[i]
    if blank(s) then
      body[#body + 1] = ""
    else
      local ind = indent_of(s)
      if ind <= parent_indent then break end
      content_indent = content_indent or ind
      if ind < content_indent then fail(i, "block scalar line is less indented than the first") end
      body[#body + 1] = s:sub(content_indent + 1)
    end
    i = i + 1
  end
  local trailing = 0
  while #body > 0 and body[#body] == "" do
    body[#body] = nil
    trailing = trailing + 1
  end
  local text = ""
  if #body > 0 then
    if style == "|" then
      text = table.concat(body, "\n")
    else
      local parts = {}
      for k, l in ipairs(body) do parts[k] = { text = l } end
      text = fold(parts)
    end
    if chomp == "" then text = text .. "\n"
    elseif chomp == "+" then text = text .. "\n" .. string.rep("\n", trailing) end
  end
  return { kind = "scalar", line = start, text = text, quoted = true }, i
end

-- A plain scalar starting with `first` on lines[i], possibly wrapped.
local function plain(lines, i, first, parent_indent)
  local start = i
  local function check(n, s)
    if s:find(":%s") or s:sub(-1) == ":" then fail(n, "unquoted ': ' in a value; quote it") end
  end
  local text, cut = first:match("^(.-)%s+#"), true
  if not text then text, cut = first, false end
  text = trim(text)
  check(i, text)
  local parts = { { text = text } }
  i = i + 1
  while not cut and i <= #lines do
    local j, empties = i, 0
    while j <= #lines and blank(lines[j]) do j = j + 1; empties = empties + 1 end
    if j > #lines or indent_of(lines[j]) <= parent_indent or comment_only(lines[j]) then break end
    for _ = 1, empties do parts[#parts + 1] = { text = "" } end
    local l = lines[j]
    local t = l:match("^(.-)%s+#")
    if t then cut = true else t = l end
    t = trim(t)
    check(j, t)
    parts[#parts + 1] = { text = t }
    i = j + 1
  end
  local s = fold(parts)
  if s == "" or s == "~" or s == "null" or s == "Null" or s == "NULL" then
    return { kind = "null", line = start }, i
  end
  return { kind = "scalar", line = start, text = s, quoted = false }, i
end

local function next_content(lines, i)
  while i <= #lines and (blank(lines[i]) or comment_only(lines[i])) do i = i + 1 end
  return i
end

local parse_map

-- The value after `key:` on lines[i], starting at byte `col` of that line.
local function value(lines, i, col, indent)
  local rest = lines[i]:sub(col)
  local r = rest:match("^%s*(.-)$")
  if r == "" or r:sub(1, 1) == "#" then
    local j = next_content(lines, i + 1)
    if j <= #lines and indent_of(lines[j]) > indent then
      if lines[j]:match("^%s*%- ") or lines[j]:match("^%s*%-$") then
        fail(j, "sequences are not supported")
      end
      local map, nxt = parse_map(lines, j, indent_of(lines[j]))
      map.line = i
      return map, nxt
    end
    return { kind = "null", line = i }, i + 1
  end
  local c = r:sub(1, 1)
  if c == "'" or c == '"' then
    return quoted(lines, i, col + #rest - #r, indent)
  end
  if c == "|" or c == ">" then
    local style, chomp = r:match("^([|>])([+-]?)%s*$")
    if not style then style, chomp = r:match("^([|>])([+-]?)%s+#") end
    if not style then fail(i, "unsupported block scalar header " .. r) end
    return block_scalar(lines, i, style, chomp, indent)
  end
  if c == "&" or c == "*" or c == "!" then fail(i, "anchors, aliases and tags are not supported") end
  if c == "{" or c == "[" then fail(i, "flow style ({ } or [ ]) is not supported; write block style") end
  if r:match("^%-%s") or r == "-" then fail(i, "sequences are not supported") end
  if c == "?" or c == "%" or c == "@" or c == "`" then fail(i, "a plain value cannot start with " .. c) end
  return plain(lines, i, r, indent)
end

-- Parse a block mapping whose keys sit at `indent`, starting at lines[i].
parse_map = function(lines, i, indent)
  local map = { kind = "map", line = i, keys = {}, items = {} }
  i = next_content(lines, i)
  while i <= #lines do
    local s = lines[i]
    local ind = indent_of(s)
    if ind < indent then break end
    if ind > indent then fail(i, "unexpected indentation") end
    local body = s:sub(ind + 1)
    if body:match("^['\"]") then fail(i, "quoted keys are not supported") end
    if body:match("^%- ") or body == "-" then fail(i, "sequences are not supported") end
    if body:match("^[%[{&*!|>?%%@`]") then
      -- `{}` alone is an empty file.
      if indent == 0 and i == next_content(lines, 1) and trim((body:gsub("%s+#.*$", ""))) == "{}"
        and next_content(lines, i + 1) > #lines then
        return map, i + 1
      end
      fail(i, "expected a key")
    end
    local p = body:find(":%s") or (body:sub(-1) == ":" and #body)
    if not p then fail(i, "expected 'key: value'") end
    local key = trim(body:sub(1, p - 1))
    if key == "" then fail(i, "empty key") end
    local after = ind + p + 1
    if map.items[key] then fail(i, "duplicate key " .. key) end
    local node
    node, i = value(lines, i, after, indent)
    map.keys[#map.keys + 1] = key
    map.items[key] = node
    i = next_content(lines, i)
  end
  return map, i
end

function M.parse(text)
  text = text:gsub("^\239\187\191", "")
  local lines = {}
  for l in (text .. "\n"):gmatch("(.-)\r?\n") do lines[#lines + 1] = l end

  local ok, res = pcall(function()
    for n, l in ipairs(lines) do
      if l:match("^ *\t") then fail(n, "tabs are not allowed in indentation") end
    end
    -- Document markers sit at column 0, which no value line can use.
    local first = next_content(lines, 1)
    local stop = #lines
    for n = first, #lines do
      local l = lines[n]
      if l:match("^%-%-%-%s*$") or l:match("^%-%-%-%s+#") then
        if n ~= first then fail(n, "a second YAML document (---) is not supported") end
        lines[n] = ""
      elseif l:match("^%.%.%.%s*$") or l:match("^%.%.%.%s+#") then
        local after = next_content(lines, n + 1)
        if after <= #lines then fail(after, "text after the end of the document (...)") end
        stop = n - 1
        break
      end
    end
    for n = #lines, stop + 1, -1 do lines[n] = nil end

    local start = next_content(lines, 1)
    if start > #lines then return { kind = "map", line = 1, keys = {}, items = {} } end
    local map, i = parse_map(lines, start, indent_of(lines[start]))
    i = next_content(lines, i)
    if i <= #lines then fail(i, "unexpected text") end
    return map
  end)
  if ok then return res end
  if type(res) == "table" then return nil, res.msg end
  return nil, tostring(res)
end

return M
