-- Values file (SPEC §6): read, validate and stale-check `_values.yml`.
-- Shared by the `val` shortcode and filters/values.lua, which cannot share
-- Lua state, so each loads the file itself.

local units = require("../lib/units")
local yaml = require("../lib/yaml")

local M = {}

local ENTRY_FIELDS = {
  value = true, unit = true, digits = true, sig = true, sign = true,
  imp = true, source = true, note = true,
}
local SOURCE_FIELDS = { kind = true, ref = true, hash = true }
local KINDS = { run = true, registry = true, file = true, assumption = true }

local function read_file(p)
  local f = io.open(p, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

-- A file is current if source.hash matches the SHA-1 of its bytes with CRLF
-- turned into LF (the rule generators follow), or of its raw bytes.
local function is_current(bytes, hash)
  return pandoc.utils.sha1((bytes:gsub("\r\n", "\n"))) == hash
    or pandoc.utils.sha1(bytes) == hash
end

-- Scalar fields of a mapping node, in file order. A null field is absent.
local function fields(node, prefix, allowed, bad)
  local out = {}
  for _, k in ipairs(node.keys) do
    local v = node.items[k]
    if not allowed[k] then bad("unknown field " .. prefix .. k) end
    if v.kind ~= "null" then out[k] = v end
  end
  return out
end

local function check_entry(vname, key, node, root)
  local label = "values: " .. vname .. ": " .. key
  local function bad(msg) units.error(label, msg) end

  if node.kind ~= "map" then bad("must be a mapping with value, digits or sig, and source") end
  local raw = fields(node, "", ENTRY_FIELDS, bad)
  local f = {}
  for _, k in ipairs(node.keys) do
    local v = raw[k]
    if v and k ~= "source" then
      if v.kind ~= "scalar" then bad(k .. " must be a number or text, not a mapping") end
      if v.text == "" and k ~= "note" then bad(k .. " must not be empty") end
      if v.text ~= "" then f[k] = v.text end
    end
  end
  for _, k in ipairs({ "digits", "sig" }) do
    if raw[k] and raw[k].quoted then bad(k .. " must be an unquoted integer") end
  end

  if not f.value then bad("value is required") end
  if f.digits and f.sig then bad("give digits or sig, not both") end
  if not f.digits and not f.sig then bad("digits or sig is required") end
  if f.imp and not f.unit then bad("imp needs a unit") end

  local src = raw.source
  if not src then bad("source is required, with kind and ref") end
  if src.kind ~= "map" then bad("source must be a mapping with kind and ref") end
  local s, sf = {}, fields(src, "source.", SOURCE_FIELDS, bad)
  for _, k in ipairs(src.keys) do
    local v = sf[k]
    if v then
      if v.kind ~= "scalar" or v.text == "" then bad("source." .. k .. " must be non-empty text") end
      s[k] = v.text
    end
  end
  if not s.kind then bad("source.kind is required") end
  if not KINDS[s.kind] then bad("source.kind must be run, registry, file or assumption") end
  if not s.ref then bad("source.ref is required") end
  if s.hash and not s.hash:match("^" .. string.rep("%x", 40) .. "$") then
    bad("source.hash must be 40 hexadecimal digits (SHA-1)")
  end

  if s.kind == "file" then
    if not s.hash then bad("source.hash is required for a file source") end
    local rel = s.ref:match("^([^#]*)"):match("^%s*(.-)%s*$")
    if rel == "" then bad("source.ref needs a file path before any #locator") end
    if pandoc.path.is_absolute(rel) then bad("source.ref must be a relative path, not " .. rel) end
    local bytes = read_file(pandoc.path.join({ root, rel }))
    if not bytes then bad("source file " .. rel .. " not found") end
    if not is_current(bytes, s.hash:lower()) then
      bad("stale source " .. rel .. " (its SHA-1 no longer matches source.hash; regenerate the values file)")
    end
  end

  -- Formatting here validates value, unit, digits/sig, sign and imp with
  -- messages naming the key, and gives T8 the displayed value.
  local opts = { digits = f.digits, sig = f.sig, sign = f.sign, imp = f.imp }
  local display
  if f.unit then
    display = units.format_qty(label, f.value, f.unit, opts)
  else
    local n = units.format_num(label, f.value, opts)
    display = { tex = "\\num{" .. n.tex .. "}", html = n.html }
  end

  return {
    key = key, value = f.value, unit = f.unit, note = f.note,
    kind = s.kind, ref = s.ref, display = display,
  }
end

-- Path of the values file: `scipub-values` in the metadata, relative to the
-- document, or `_values.yml` beside it. Returns path and whether it was set.
local function values_path(meta)
  local dir = pandoc.path.directory(quarto.doc.input_file)
  local opt = meta and meta["scipub-values"]
  if opt then return pandoc.path.join({ dir, pandoc.utils.stringify(opt) }), true end
  return pandoc.path.join({ dir, "_values.yml" }), false
end

-- Folder that `file` refs are relative to: `scipub-values-root` in the
-- metadata, relative to the document (e.g. `..` for a repository root above
-- paper/), or the values file's folder. No search, so a checkout and a copy
-- of the paper resolve the same way.
local function source_root(meta, values_file)
  local opt = meta and meta["scipub-values-root"]
  if opt then
    return pandoc.path.join({ pandoc.path.directory(quarto.doc.input_file), pandoc.utils.stringify(opt) })
  end
  return pandoc.path.directory(values_file)
end

local cache = {}

-- Returns { name = <file name>, keys = { ...in file order },
-- entries = { [key] = entry } }, or nil when no values file exists and none
-- was asked for.
function M.load(meta)
  local p, explicit = values_path(meta)
  if cache[p] ~= nil then return cache[p] or nil end

  local raw = read_file(p)
  if not raw then
    if explicit then units.error("values", "values file " .. p .. " not found") end
    cache[p] = false
    return nil
  end

  local vname = pandoc.path.filename(p)
  local doc, err = yaml.parse(raw)
  if not doc then units.error("values: " .. vname, err) end

  local root = source_root(meta, p)
  local entries = {}
  for _, key in ipairs(doc.keys) do
    if not key:match("^[%w_%-]+[%w_%-%.]*$") or key:find("..", 1, true) or key:sub(-1) == "." then
      units.error("values: " .. vname, "invalid key " .. key .. " (use dotted names such as stage0.bof.gain)")
    end
    entries[key] = check_entry(vname, key, doc.items[key], root)
  end

  cache[p] = { name = vname, keys = doc.keys, entries = entries }
  return cache[p]
end

return M
