# WordStar pages prototype validation

The final packaged macOS ARM64 renderer passed all 12 private historical samples and 18 focused formatting checks. Source samples stayed byte-for-byte unchanged. The GUI run passed 7 results (five methods plus setup/cleanup), with no failures or skips: page display/zoom/close, cancellation, classic parser, styled reading view and ordinary Text/Hex behavior.

The checks cover non-inverted bold, double strike, strikeout, continuous/word-only underline, vertical styles, measured pitch, classic margin restoration, repeating headers/footers, page content, source indentation, absence of continuation-padding gaps, later-format routing and table-column positions. The final source preparation reproduced the exact modified renderer sources; the preview was signed and its signature verified.

The exact bundle in provenance.json was launched through Launch Services and inspected with native desktop control. PRINT.TST was opened from a separate test image, then its WordStar pages view was opened. The current page view visibly retained correct emphasis, the corrected subscript baseline and variable-width examples. That window was left open for maintainer review. The earlier text-only preview was closed by the maintainer; no unsaved user image was closed by automation.

Historical documents and page captures are kept in the maintainer workspace, not redistributed here. The sample hashes and findings are retained in samples-and-checks.json. This is a macOS prototype qualification, not Windows/Linux qualification or a public release signoff. Some printer and later-format features remain incomplete and are surfaced under Rendering details. Page images are read-only; selectable text remains in the ordinary viewer.
