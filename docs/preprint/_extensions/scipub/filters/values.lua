-- scipub values check (SPEC §6). Runs at post-quarto, after shortcodes.
--
-- Loads and validates the values file even when the text has no `val`, so a
-- broken or stale file always fails the render. Collects the keys that `val`
-- marked, removes the marker Spans, and warns about entries never used.

local values = require("../lib/values")
local provenance = require("../lib/provenance")

local function Pandoc(doc)
  local used = {}
  local docname = pandoc.path.filename(quarto.doc.input_file)
  local file = values.load(doc.meta)
  doc = provenance.add_appendix(doc, file)
  doc = doc:walk({
    -- Quarto leaves shortcodes in maths unresolved, so the number would be
    -- missing from the output without any error.
    Math = function(m)
      local key = m.text:match("{{<%s*val%s+([^%s>]+)")
      if key then
        assert(false, "scipub: " .. docname .. ": val: cannot be used inside maths (key "
          .. key .. "); put it in running text")
      end
    end,
    Span = function(s)
      local key = s.attributes["data-scipub-val"]
      if key then
        used[key] = true
        return s.content
      end
    end,
  })

  if file then
    local unused = {}
    for key in pairs(file.entries) do
      if not used[key] then unused[#unused + 1] = key end
    end
    table.sort(unused)
    -- Listed by filters/summary.lua in one block at the end of the run.
    local warnings = doc.meta["scipub-warnings"] or pandoc.MetaList({})
    for _, key in ipairs(unused) do
      warnings:insert("scipub: " .. docname .. ": values: " .. file.name .. ": "
        .. key .. ": never used in the text")
    end
    if #warnings > 0 then doc.meta["scipub-warnings"] = warnings end
  end
  return doc
end

return { { Pandoc = Pandoc } }
