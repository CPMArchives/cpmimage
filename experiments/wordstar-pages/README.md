# Read-only WordStar pages prototype

This is the read-only page-rendering integration used by the 2.3 candidate. The ordinary Workbench reading and Hex views remain available. A bundled `cpmimage-wordstar-pages` helper enables rendered pages through **WordStar ON** inside the file viewer; `CPMWB_WORDSTAR_RENDERER` selects a development helper.

## Build and source

`prepare.py /tmp/wordstar-pages` verifies and extracts the pinned upstream source archive and dependency archive in `vendor/`, copies the adapter and Workbench's classic parser, and records all upstream modifications in `workbench-modifications.patch`. Configure the resulting `wordtsar-0.5.1850` tree with CMake, Qt 6, `-DBUILD_TUI=OFF -DUPDATE_DEPENDENCIES=OFF`, then build its `WordTsar` target. Rename that executable to `cpmimage-wordstar-pages` when staging the private preview. Release preparation builds the helper with `packaging/scripts/build-wordstar.py`; all three normal platform packagers require and stage it, including shared Qt PrintSupport and retained notices.

The source archive SHA-256 is `0e7768edac31dfd9dd8467e561b4d761a090434d149b5b6d08a1148e25662a02`. Dependency source revisions and the archive hash are in `dependencies.json`; builds need no dependency downloads. Original notices remain in both archives. No historical sample documents or system fonts are added to the repository.

## Interpretation

Classic files use Workbench's existing parser for emphasis, normal/alternate pitch, `.CW`, `.UL`, binding spaces and soft hyphens. The page adapter joins soft returns for reflow, removes continuation-line padding from paragraph interiors, retains stored hard/blank lines, and preserves soft indentation as a paragraph margin. Classic column margins follow the measured pitch at the next text paragraph. Recognizable ASCII tables keep their stored rows. Actual font metrics calibrate character advances in 1/120-inch units before wrapping.

WordTsar supplies the document, layout, header/footer and painting engines. The adapter uses WordStar’s documented defaults: 0.8-inch page offset on odd and even pages, zero additional left indent, a 6.5-inch right boundary, 0.5-inch top and 1⅓-inch bottom margins, ⅓-inch header/footer gaps, and six lines per inch; explicit `.PO` settings override it, and `.LM` remains additive. GUIDE.MAN’s requested 1.4-inch binder margin therefore produces a 2.2-inch body offset. See the [WordStar 7 Reference, Page Layout](https://www.sfwriter.com/reference%20%28wordstar%207%29.pdf#page=194). Later binary-header files use its reader. Local font-descriptor extensions retain stretch and strikeout throughout measurement and painting. Paragraph-boundary handling prevents footer styles leaking into body text. Commands stay at column one so formatting metadata cannot hide them from the parser.

## Boundaries and limitations

The page UI displays images, not an editable document. Pages appear inside the original viewer. Selectable raw text remains available by switching WordStar off. Recognition chooses the initial mode but does not restrict manual rendering attempts. A worker reads a private copy, has a 60-second deadline, and writes a bounded manifest and up to 80 page images. The viewer checks the source hash, page names, dimensions and total decoded pixel budget before display. Cancelling terminates the worker. Inputs are limited to 1 MiB; longer documents are not silently treated as complete previews.

This prototype is not a complete WordStar printer emulator. Proportional-printer modes, microjustification, custom printer controls, graphics and several later structures remain incomplete. Findings are shown under **Rendering details…**. Later-format `.CW`/`.UL` interpretation is not yet merged with the classic adapter; that is an explicitly reported limitation rather than a regression in the existing classic reading view. Exact physical-printer fidelity remains limited; qualification results identify tested samples and targets. Unused editor spell-checking and process-wide crash-dump hooks are disabled in the read-only worker.

## Licence

Workbench adapter code is GPL-3.0-or-later. Upstream WordTsar and the modified renderer implementation retain AGPL-3.0-or-later; see `AGPL-3.0.md`, upstream file headers and `docs/LICENSING.md`. Linking permission comes from GPLv3/AGPLv3 section 13; using a worker does not remove those terms. Retain source archives, dependency sources, modification records, build instructions and all upstream notices with any preview distribution. Qt PrintSupport is an additional shared Qt component, covered by the retained Qt source/notices. Menlo is loaded from macOS rather than redistributed. On Windows the offscreen worker registers installed Courier New, Arial and Times New Roman faces directly; fonts are not copied into the package.

## Validation

`check.py` accepts the built renderer, a private sample directory, Teletek document and high-bit assembly sample. It checks unchanged inputs, page output, physical pitch, margins, emphasis, underline, vertical styles, headers/footers and table columns. The GUI checks `wordStarPagesPreview` and `wordStarPagesCancel` cover display, zoom, closing and cancellation. Ordinary text/WordStar/Hex regressions remain separate.

## Preview page settings

The collapsible panel provides Letter, Legal, A4, 14⅞ × 11-inch wide-carriage and custom paper, plus fallback margins. Values are validated, transferred as integer twips through a private JSON file, then applied to the worker's initial and replayed defaults. Explicit document commands take precedence. Applying replaces the bounded render worker and its temporary files; resetting restores WordStar defaults. Settings remain local to the viewer and never modify source bytes. Page image dimensions follow the effective paper dimensions, including document orientation and page length, and retain bounded dimensions and decoded-pixel budgets. Wide paper is separate from zoom. The main viewer does not acquire an editing or printing workflow.
