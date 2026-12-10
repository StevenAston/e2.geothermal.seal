// scipub: convert TeX to self-contained inline SVG with MathJax 4 (ADR 0003).
//
// Called by filters/htmlmath.lua through pandoc.pipe. Reads one JSON object
// {"items": [{"tex": "...", "display": true|false}, ...]} on stdin and writes
// {"svgs": ["<mjx-container ...>", ...], "css": "..."} on stdout.
// Packages are pinned in package-lock.json; install with
// `npm ci --prefix _extensions/scipub/node` (pixi run scipub-math-setup).

const input = JSON.parse(await new Promise((resolve) => {
  let s = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (d) => { s += d; });
  process.stdin.on('end', () => resolve(s));
}));

global.MathJax = {
  loader: {
    paths: {mathjax: 'mathjax'},
    load: ['input/tex', 'output/svg', 'adaptors/liteDOM', '[tex]/mhchem'],
    require: (file) => import(file),
    failed: (e) => { process.stderr.write(`scipub: MathJax failed to load: ${e.message}\n`); process.exit(2); },
  },
  tex: {packages: {'[+]': ['mhchem']}},
  output: {font: 'mathjax-newcm'},
  svg: {fontCache: 'local'},
  startup: {typeset: false},
};

await import('mathjax/startup.js');
await MathJax.startup.promise;
const adaptor = MathJax.startup.adaptor;

const svgs = [];
for (const item of input.items) {
  const node = await MathJax.tex2svgPromise(item.tex, {
    display: item.display, em: 16, ex: 8, containerWidth: 80 * 16,
  });
  const err = adaptor.tags(node, 'mjx-merror')[0] || null;
  if (err) {
    process.stderr.write(`scipub: TeX error in ${JSON.stringify(item.tex)}: ${adaptor.getAttribute(err, 'data-mjx-error') || adaptor.textContent(err)}\n`);
    process.exit(3);
  }
  adaptor.setAttribute(node, 'role', 'img');
  adaptor.setAttribute(node, 'aria-label', item.tex);
  svgs.push(adaptor.outerHTML(node));
}

const css = adaptor.textContent(MathJax.svgStylesheet());
process.stdout.write(JSON.stringify({svgs, css}));
