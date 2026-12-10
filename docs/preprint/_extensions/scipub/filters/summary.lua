-- scipub warning summary (SPEC §8). Listed last at post-render, so it runs
-- after every other scipub filter: prints the warnings they added to the
-- `scipub-warnings` metadata list as one block, then removes the list.
-- Prints nothing when there are no warnings.

local function Pandoc(doc)
  local warnings = doc.meta["scipub-warnings"]
  if not warnings then return nil end
  doc.meta["scipub-warnings"] = nil
  local n = #warnings
  local lines = { string.format("scipub: %d warning%s in %s:", n, n == 1 and "" or "s",
    pandoc.path.filename(quarto.doc.input_file)) }
  for _, w in ipairs(warnings) do lines[#lines + 1] = "  " .. pandoc.utils.stringify(w) end
  quarto.log.warning(table.concat(lines, "\n"))
  return doc
end

return { { Pandoc = Pandoc } }
