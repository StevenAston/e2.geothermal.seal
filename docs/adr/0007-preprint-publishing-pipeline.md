# ADR 0007 — Preprint publishing pipeline (sci.pub.kit)

- **Status:** Accepted (approved by Steven Aston, 2026-12-09)
- **Date:** 2026-12-09
- **Task:** T0.11a
- **Owner:** Steven Aston

ADR 0006 is reserved for the Stage 1 checkpoint and restart decision (T1.4), so this ADR is numbered 0007.

## Context

The Stage 0 preprint (`docs/preprint/stage0-preprint.md`, T0.11) is plain Markdown. Every number in it is typed by hand, and its appendix ("source of the headline numbers") is a table also kept by hand. Nothing checks that the text matches `reports/stage0.md`, the registry or the run outputs. Mandatory rules 1 and 2 (`AGENTS.md`) apply to code, so in the preprint they depend on review alone. SPEC §1 and §3 commit to a Zenodo preprint of Stage 0. A Markdown file does not produce the PDF that Zenodo and readers expect.

Steve has built `sci.pub.kit` (<https://github.com/StevenAston/sci.pub.kit>, MIT, release `v0.1.0`), a Quarto extension (`scipub`) that renders one `.qmd` to a pdfLaTeX PDF and an HTML page and provides:

- `ce`, `pu`, `qty` and `num` shortcodes for chemistry, SI units and optional Imperial conversions;
- `val` shortcodes that read numbers from a `_values.yml` file, where each entry carries a source of kind `run`, `registry`, `file` or `assumption`; a stale `file` hash or a missing key fails the render;
- a generated provenance appendix that lists each value and the run keys behind each figure (attribute or JSON manifest);
- checks on every render that warn about bare numbers with units and citations typed by hand;
- a Zenodo deposit script.

## Candidates evaluated

| Candidate                         | Channel                                                                                         | Licence                     | Platforms            | Fit                                                                                                                                         | Verdict      |
| --------------------------------- | ----------------------------------------------------------------------------------------------- | --------------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------ |
| **sci.pub.kit (Quarto `scipub`)** | Extension vendored into the repo with `quarto add`; Quarto 1.11 and Node.js 26 from conda-forge | MIT (kit); MIT (Quarto)     | `win-64`, `linux-64` | Value sources map directly onto the registry's `kind` field and onto SPEC §5.5 run keys; the bare-number check carries rule 1 into the text | **Selected** |
| Plain Markdown plus Pandoc        | conda-forge                                                                                     | GPL-2.0 (Pandoc, as a tool) | both                 | Produces a PDF, but has no value tracing or checks; numbers stay hand-copied                                                                | Rejected     |
| Hand-written LaTeX                | TeX Live                                                                                        | various free                | both                 | Full control, but no value tracing, and the HTML output is poor                                                                             | Rejected     |

## Decision

Adopt sci.pub.kit, pinned to a release tag (initially `v0.1.0`), for the Stage 0 preprint and later papers.

1. **Build tooling only, kept out of the runtime.** Quarto and Node.js go in a separate pixi feature and environment (e.g. `paper`), not in the default environment. `e2seal` gains no runtime dependency, and the default `pixi run test` environment is unchanged.
2. **Vendored extension.** `_extensions/scipub/` is committed at the pinned tag. `node_modules/` is ignored. The update path is a new tag plus `quarto add`.
3. **Paper location.** The preprint becomes `docs/preprint/paper.qmd` (renders and the Zenodo deposit read from it). Built PDF and HTML outputs follow rule 8: they are not committed except as release assets.
4. **Values come from the project, not from hand.** An `e2seal` CLI command (e.g. `e2seal report preprint-values`) writes `docs/preprint/_values.yml` from the registry (`kind: registry`), from run outputs keyed by SPEC §5.5 run keys (`kind: run`), and from committed report files (`kind: file`, hashed). Unsourced values use `kind: assumption` and must also appear in SPEC §11 (rule 2).
5. **Figure provenance** comes from a generated `figure-provenance.json` manifest that maps each figure to its run keys.
6. **TeX.** TinyTeX is installed once per machine with `quarto install tinytex` plus the kit's `tex-deps` task. CI renders both the PDF and the HTML on Windows and Ubuntu, installing a pinned TinyTeX release and the kit's `tex-packages.txt` as the kit's own CI does (kit ADR 0001), with `latex-auto-install:false` so a missing package fails the build instead of being fetched.
7. **Zenodo.** The deposit uses the kit's reusable `zenodo-deposit.yml` workflow, which creates a draft only; Steve publishes it. *Deferred (Steve, 2026-12-10, during T0.11a):* the v0.1.0 workflow runs `pixi run quarto` in the default environment and archives only files inside the paper folder, which conflicts with decision 1 and with the bibliography and figures living outside `docs/preprint/`. Wiring waits for a kit release that fixes both.

## Consequences

- **Positive:** Every number in the preprint traces to the registry, a run key or a hashed file, and a stale value fails the render. The hand-kept appendix is replaced by a generated one.
- **Positive:** One source yields the PDF for Zenodo and an HTML page, with consistent chemistry and unit typesetting (SI first, Imperial in parentheses, per the conventions in `AGENTS.md`).
- **Trade-off:** Adds Quarto, Node.js and TinyTeX to the build toolchain (not the runtime). TinyTeX sits outside pixi, so a PDF build needs a one-off install per machine, and CI time grows by the TinyTeX install on each run.
- **Trade-off:** Converting the T0.11 draft to `.qmd` and adding the values script is a new task. T0.11's text, under review, should not change as part of the conversion except for wording that the checks flag.
- **Revisit if:** the kit stops being maintained, Quarto 1.11 drops off conda-forge, or a target journal requires a template the kit cannot produce.
