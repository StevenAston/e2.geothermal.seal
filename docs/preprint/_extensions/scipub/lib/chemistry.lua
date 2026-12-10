-- Both mhchem shortcodes take a single positional argument in the author's TeX syntax.
local function argument(name, args, kwargs)
  local value = args[1] and pandoc.utils.stringify(args[1]):match("^%s*(.-)%s*$")
  local location = "scipub: " .. pandoc.path.filename(quarto.doc.input_file) .. ": " .. name
  assert(#args == 1 and not next(kwargs) and value and value ~= "",
    location .. " expects one non-empty argument; quote expressions containing spaces")
  -- An unmatched brace can swallow the rest of a paragraph in the kept TeX.
  -- Omit control symbols such as \{ and \} from the balance check.
  local braces = value:gsub("\\.", ""):gsub("[^{}]", "")
  assert(("{" .. braces .. "}"):match("^%b{}$"), location .. " has unbalanced braces")
  return value
end

local function math_inline(name, value)
  -- A bare percent starts a TeX comment even inside a macro argument.
  value = value:gsub("\\?%%", "\\%%")
  return pandoc.Math("InlineMath", "\\" .. name .. "{" .. value .. "}")
end

return { argument = argument, math_inline = math_inline }
