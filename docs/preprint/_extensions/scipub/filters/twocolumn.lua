-- scipub two-column support (T3b). Runs at post-render for LaTeX output.
--
-- 1. `two-column: false` in the front matter sets `scipub-onecolumn` for the
--    before-body partial; two columns is the default. (Not `columns`: that
--    name is Pandoc's line-wrapping option.)
-- 2. In two-column mode, LaTeX's longtable cannot be used, so every table is
--    re-emitted as a tabular: a `table` float when it has a caption, a centred
--    block when it does not. A table anywhere inside a `.wide` div becomes
--    `table*` (full width) and the div itself is dropped.
-- 3. A `.wide` div around other content (equations, paragraphs) becomes a
--    full-width `strip` (cuted package) in two-column mode, and is unwrapped
--    in one-column mode.

local onecolumn = false

local function is_latex()
  return FORMAT:match("latex") ~= nil
end

-- Return the balanced {...} group that starts at position i of s, and the
-- position after it.
local function brace_group(s, i)
  local depth, j = 0, i
  while j <= #s do
    local c = s:sub(j, j)
    if c == "{" then depth = depth + 1
    elseif c == "}" then
      depth = depth - 1
      if depth == 0 then return s:sub(i + 1, j - 1), j + 1 end
    end
    j = j + 1
  end
  error("scipub: unbalanced braces in table column specification")
end

local function plain_find(s, pat, init) return s:find(pat, init or 1, true) end

-- Convert Pandoc's longtable LaTeX for one table into a tabular.
local function table_to_tabular(tbl, wide)
  local tex = pandoc.write(pandoc.Pandoc({ tbl }), "latex")
  local b = plain_find(tex, "\\begin{longtable}")
  if not b then return nil end
  local after = b + #"\\begin{longtable}"
  if tex:sub(after, after + 1) == "[]" then after = after + 2 end
  local spec, pos = brace_group(tex, after)

  local top = plain_find(tex, "\\toprule", pos)
  local caption = nil
  local cap_s = plain_find(tex, "\\caption", pos)
  if cap_s and top and cap_s < top then
    local cap_e = plain_find(tex, "\\tabularnewline", cap_s)
    caption = tex:sub(cap_s, cap_e - 1)
  end

  local head_end = plain_find(tex, caption and "\\endfirsthead" or "\\endhead", top)
  local header = tex:sub(top, head_end - 1)
  local lastfoot = plain_find(tex, "\\endlastfoot", head_end)
  local body_s = lastfoot + #"\\endlastfoot"
  local body_e = plain_find(tex, "\\end{longtable}", body_s)
  local body = tex:sub(body_s, body_e - 1)

  local tabular = "\\begin{tabular}{" .. spec .. "}\n" .. header .. body
    .. "\\bottomrule\\noalign{}\n\\end{tabular}\n"
  local out
  if caption then
    local env = wide and "table*" or "table"
    out = "\\begin{" .. env .. "}[tbp]\n\\centering\\small\n" .. caption .. "\n"
      .. tabular .. "\\end{" .. env .. "}"
  elseif wide then
    out = "\\begin{strip}\n\\centering\\small\n" .. tabular .. "\\end{strip}"
  else
    out = "\\begin{center}\n\\small\n" .. tabular .. "\\end{center}"
  end
  return pandoc.RawBlock("latex", out)
end

return {
  {
    Meta = function(meta)
      local tc = meta["two-column"]
      if tc ~= nil then
        if type(tc) ~= "boolean" then
          error("scipub: two-column must be true or false")
        end
        onecolumn = not tc
        meta["scipub-onecolumn"] = onecolumn
      end
      return meta
    end,
  },
  {
    -- Runs before the Table pass, so tables inside .wide are still tables.
    Div = function(div)
      if not is_latex() or not div.classes:includes("wide") then return nil end
      if onecolumn then return div.content end
      local found = false
      local walked = div:walk({
        Table = function(t)
          found = true
          return table_to_tabular(t, true)
        end,
      })
      if found then return walked.content end
      local blocks = { pandoc.RawBlock("latex", "\\begin{strip}") }
      for _, b in ipairs(div.content) do blocks[#blocks + 1] = b end
      blocks[#blocks + 1] = pandoc.RawBlock("latex", "\\end{strip}")
      return blocks
    end,
  },
  {
    Table = function(tbl)
      if not is_latex() or onecolumn then return nil end
      return table_to_tabular(tbl, false)
    end,
  },
}
