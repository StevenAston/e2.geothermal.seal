-- scipub offline HTML maths (ADR 0003). Runs at post-render for HTML output.
--
-- Collects every Math element, converts them all in one Node call
-- (node/tex2svg.mjs, MathJax 4), and replaces each with inline SVG. With no
-- Math left, Pandoc adds no MathJax script to the page. The SVG stylesheet is
-- added to the page head once.
--
-- Opt out with `scipub-html-math: cdn` (MathJax from the CDN, as before).

local path = pandoc.path

local function is_html()
  return FORMAT:match("html") ~= nil
end

-- SCIPUB_NODE_DIR (if set) points at a node/ folder with node_modules
-- installed; the kit's test runner uses it so fixtures share one install.
local NODE_DIR = os.getenv("SCIPUB_NODE_DIR")
  or path.normalize(path.join({ path.directory(PANDOC_SCRIPT_FILE), "..", "node" }))
local SCRIPT = path.join({ NODE_DIR, "tex2svg.mjs" })
local MARKER = path.join({ NODE_DIR, "node_modules", "mathjax", "package.json" })

local function exists(p)
  local f = io.open(p, "rb")
  if f then f:close() return true end
  return false
end

local SETUP = "npm ci --prefix _extensions/scipub/node   (in this kit: pixi run scipub-math-setup)"

return {
  {
    Pandoc = function(doc)
      if not is_html() then return nil end
      local mode = doc.meta["scipub-html-math"]
      if mode and pandoc.utils.stringify(mode) == "cdn" then return nil end

      local items = {}
      doc:walk({
        Math = function(m)
          items[#items + 1] = { tex = m.text, display = m.mathtype == "DisplayMath" }
        end,
      })
      if #items == 0 then return nil end

      if not exists(MARKER) then
        error("scipub: MathJax for offline HTML maths is not installed. Run once: " .. SETUP)
      end

      local ok, out = pcall(pandoc.pipe, "node", { SCRIPT },
        pandoc.json.encode({ items = items }))
      if not ok then
        error("scipub: converting maths to SVG failed (is Node installed? " .. SETUP .. "):\n"
          .. tostring(out))
      end
      local result = pandoc.json.decode(out, false)

      local i = 0
      doc = doc:walk({
        Math = function(m)
          i = i + 1
          return pandoc.RawInline("html", result.svgs[i])
        end,
      })

      local style = pandoc.RawBlock("html", "<style id=\"scipub-mathjax-svg\">\n" .. result.css .. "\n</style>")
      local hi = doc.meta["header-includes"]
      if hi == nil then
        doc.meta["header-includes"] = pandoc.MetaList({ pandoc.MetaBlocks({ style }) })
      elseif pandoc.utils.type(hi) == "List" then
        hi:insert(pandoc.MetaBlocks({ style }))
        doc.meta["header-includes"] = hi
      else
        doc.meta["header-includes"] = pandoc.MetaList({ hi, pandoc.MetaBlocks({ style }) })
      end
      return doc
    end,
  },
}
