-- Generate the appendix from the document Quarto will actually render (SPEC §9).
local units = require("../lib/units")
local path = pandoc.path
local walk = quarto._quarto.ast.walk
local MARKER = "data-scipub-provenance"
local VAL_MARKER = "data-scipub-val"

local function trim(value)
  return value:match("^%s*(.-)%s*$")
end

local function figure_key(id)
  return (id:gsub("^fig%-", ""))
end

local function read_manifest(option)
  if option == nil then return {} end
  local file = trim(pandoc.utils.stringify(option))
  if file == "" or path.is_absolute(file) then
    units.error("provenance", "scipub-figure-manifest must be a path relative to the paper")
  end
  local handle = io.open(path.join({ path.directory(quarto.doc.input_file), file }), "rb")
  if not handle then units.error("provenance", "cannot read figure manifest " .. file) end
  local raw = handle:read("a")
  handle:close()
  local ok, data = pcall(pandoc.json.decode, raw, false)
  if not ok or type(data) ~= "table" or type(data.figures) ~= "table"
    or #data.figures == 0 and next(data.figures) ~= nil then
    units.error("provenance", file .. " must be JSON with a figures array")
  end
  local manifest = {}
  for index, entry in ipairs(data.figures) do
    if type(entry) ~= "table" or type(entry.figure_id) ~= "string" or trim(entry.figure_id) == "" then
      units.error("provenance", file .. " entry " .. index .. " needs a figure_id")
    end
    local id = figure_key(trim(entry.figure_id))
    if manifest[id] then units.error("provenance", file .. " repeats figure_id " .. id) end
    local files, keys = {}, entry.run_keys
    if keys ~= nil and type(keys) ~= "table" then
      units.error("provenance", file .. " figure " .. id .. " needs a run_keys array")
    end
    keys = keys or {}
    for key, value in pairs(keys) do
      if type(key) ~= "number" or type(value) ~= "string" or trim(value) == "" then
        units.error("provenance", file .. " figure " .. id .. " needs non-empty run key strings")
      end
    end
    for field, value in pairs(entry) do
      if field:match("_path$") and type(value) == "string" and trim(value) ~= "" then
        files[#files + 1] = trim(value)
      end
    end
    table.sort(files)
    manifest[id] = { files = files, keys = keys }
  end
  return manifest
end

local function add_unique(list, value)
  if value ~= "" and not list:includes(value) then list:insert(value) end
end

local function figure_entries(blocks, manifest)
  local entries = {}
  local function collect(content, id, caption, attributes)
    local files, keys = pandoc.List(), pandoc.List()
    local function add_attributes(attr)
      for key in (attr.provenance or ""):gmatch("[^,]+") do add_unique(keys, trim(key)) end
    end
    local function add_manifest(figure_id)
      local source = manifest[figure_key(figure_id)]
      if source then
        for _, file in ipairs(source.files) do add_unique(files, file) end
        for _, key in ipairs(source.keys) do add_unique(keys, trim(key)) end
      end
    end
    add_attributes(attributes)
    walk(content, {
      traverse = "topdown",
      Image = function(image)
        add_unique(files, image.src)
        add_attributes(image.attributes)
      end,
      FloatRefTarget = function(float)
        if float.type == "Figure" then
          add_attributes(float.attributes)
          add_manifest(float.identifier)
        end
      end,
    })
    add_manifest(id)
    table.sort(files)
    local label = trim(pandoc.utils.stringify(caption or ""))
    if label == "" then label = "Figure " .. (#entries + 1) end
    entries[#entries + 1] = { id = id, label = label, files = files, keys = keys }
  end
  walk(blocks, {
    traverse = "topdown",
    Figure = function(figure)
      collect(figure.content, figure.identifier, figure.caption.long, figure.attributes)
      return figure, false
    end,
    FloatRefTarget = function(float, node)
      if float.type == "Figure" then
        collect(float.content, float.identifier, float.caption_long, float.attributes)
        return node, false
      end
    end,
  })
  return entries
end

local function value_entries(doc, file)
  if not file then return {} end
  local entries, by_key = {}, {}
  local section = { label = "Front matter" }
  local function record(span)
    local key = span.attributes[VAL_MARKER]
    local value = file.entries[key]
    if not value then return end
    if not by_key[key] then
      by_key[key] = { value = value, sections = pandoc.List() }
      entries[#entries + 1] = by_key[key]
    end
    local locations = by_key[key].sections
    if not locations:includes(section) then locations:insert(section) end
  end
  pandoc.Pandoc({}, doc.meta):walk({ Span = record })
  section = { label = "Before the first section" }
  doc.blocks:walk({
    traverse = "topdown",
    Header = function(heading)
      local title = heading.content:walk({
        Span = function(span)
          local value = file.entries[span.attributes[VAL_MARKER]]
          if value then return pandoc.Str((value.display.html:gsub("<[^>]+>", ""))) end
        end,
      })
      local label = trim(pandoc.utils.stringify(title))
      section = {
        label = label ~= "" and label or heading.identifier,
        id = heading.identifier,
      }
    end,
    Span = record,
  })
  return entries
end

local function text(value)
  local inlines = pandoc.Inlines({})
  for word in value:gmatch("%S+") do
    if #inlines > 0 then inlines:insert(pandoc.Space()) end
    inlines:insert(pandoc.Str(word))
  end
  return inlines
end

local function field(label, content)
  local inlines = pandoc.Inlines({ pandoc.Strong(label .. ":"), pandoc.Space() })
  inlines:extend(content)
  return inlines
end

local function definition(fields)
  local inlines = pandoc.Inlines({})
  for _, line in ipairs(fields) do
    if #inlines > 0 then inlines:insert(pandoc.LineBreak()) end
    inlines:extend(line)
  end
  return { { pandoc.Plain(inlines) } }
end

local function sections(items)
  local inlines = pandoc.Inlines({})
  for _, item in ipairs(items) do
    if #inlines > 0 then inlines:extend({ pandoc.Str(";"), pandoc.Space() }) end
    local label = text(item.label)
    if item.id and item.id ~= "" then
      inlines:insert(pandoc.Link(label, "#" .. item.id))
    else
      inlines:extend(label)
    end
  end
  return inlines
end

-- Long run keys need line-break opportunities in the narrow PDF columns.
local function identifiers(items)
  local inlines = pandoc.Inlines({})
  for _, item in ipairs(items) do
    if #inlines > 0 then inlines:extend({ pandoc.Str(","), pandoc.Space() }) end
    if quarto.doc.is_format("latex") and #item > 32 and not item:find("[^!-~]") then
      for start = 1, #item, 16 do
        if start > 1 then inlines:insert(pandoc.RawInline("latex", "\\allowbreak{}")) end
        inlines:insert(pandoc.Code(item:sub(start, start + 15)))
      end
    else
      inlines:insert(pandoc.Code(item))
    end
  end
  return inlines
end

local function appendix(values, figures, level)
  local blocks = pandoc.Blocks({
    pandoc.Header(level, "Provenance", { "scipub-provenance", { "unnumbered" } }),
  })
  local sublevel = math.min(6, level + 1)
  if #values > 0 then
    blocks:insert(pandoc.Header(sublevel, "Values", { "scipub-provenance-values", { "unnumbered" } }))
    local rows = {}
    for _, row in ipairs(values) do
      local entry = row.value
      local details = {
        field("Value", { units.render_inline(entry.display) }),
        field("Source", text(entry.kind)),
        field("Reference", identifiers({ entry.ref })),
        field("Used in", sections(row.sections)),
      }
      if entry.note then details[#details + 1] = field("Note", text(entry.note)) end
      rows[#rows + 1] = { { pandoc.Code(entry.key) }, definition(details) }
    end
    blocks:insert(pandoc.DefinitionList(rows))
  end
  if #figures > 0 then
    blocks:insert(pandoc.Header(sublevel, "Figures", { "scipub-provenance-figures", { "unnumbered" } }))
    local rows = {}
    for _, row in ipairs(figures) do
      local label = row.id == "" and text(row.label) or { pandoc.Code(row.id) }
      local details = {}
      if #row.files > 0 then details[#details + 1] = field("Files", identifiers(row.files)) end
      if #row.keys > 0 then details[#details + 1] = field("Run keys", identifiers(row.keys)) end
      if #details == 0 then details[1] = text("No files or run keys recorded.") end
      rows[#rows + 1] = { label, definition(details) }
    end
    blocks:insert(pandoc.DefinitionList(rows))
  end
  if #blocks == 1 then blocks:insert(pandoc.Para("No values or figures recorded.")) end
  return pandoc.Div(blocks, { "", { "scipub-provenance" } })
end

local function add_appendix(doc, file)
  local flag = doc.meta["scipub-provenance"]
  if flag ~= nil and type(flag) ~= "boolean" then
    units.error("provenance", "scipub-provenance must be true or false")
  end
  local count, level = 0, nil
  doc.blocks:walk({
    Header = function(header)
      level = math.min(level or header.level, header.level)
    end,
    Div = function(div)
      if div.attributes[MARKER] then count = count + 1 end
    end,
  })
  if count > 1 then units.error("provenance", "use at most one {{< provenance >}} shortcode") end
  if count == 0 and not flag then return doc end

  local manifest = read_manifest(doc.meta["scipub-figure-manifest"])
  local result = appendix(value_entries(doc, file), figure_entries(doc.blocks, manifest), level or 1)
  if count == 0 then
    doc.blocks:insert(result)
    return doc
  end
  return doc:walk({
    Div = function(div)
      if div.attributes[MARKER] then return result end
    end,
  })
end

return { add_appendix = add_appendix }
