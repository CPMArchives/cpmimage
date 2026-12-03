# WordStar defaults and preview page settings

macOS ARM64 local preview: `2.3.0-wordstar-page-settings`.

Initial and replayed defaults now agree: Letter paper, 0.8-inch odd/even page offset, zero additional left indent, 6.5-inch right boundary, 0.5-inch top margin, 1⅓-inch bottom margin, ⅓-inch header/footer gaps and six lines per inch. Opening document commands override the defaults before the first text line; stale first-page geometry no longer hides those commands. Explicit page length and landscape orientation determine rendered image dimensions.

The collapsed Page settings panel supplies Letter, Legal, A4, 14⅞ × 11-inch wide-carriage and custom paper, plus fallback margins. The wide preset uses a 13.2-inch right boundary. Apply rerenders; Restore resets and rerenders. Document commands take precedence. Settings are per viewer and never saved to source documents. Zoom does not change the layout. Invalid settings retain the previous rendering and explain the problem. Replacing a running render cancels and cleans up its worker.

Validation: all twelve historical samples remained unchanged; thirty-one formatting/settings checks passed. Eight GUI results passed with no failures or skips, covering integrated display, settings expansion, wide image dimensions, zoom independence, custom top margin, invalid geometry, restore and rapid rerender/reset, cancellation, parser and ordinary Text/Hex regression. The prepared modified sources matched those used for the renderer build. Windows/Linux renderer qualification remains outstanding. Historical document bodies and screenshots are not committed.

Primary references: WordStar 7 Reference, Page Layout and ruler defaults; WordStar International file format specification. Links appear in the prototype README. This is not a claim of complete printer fidelity; unsupported features remain reported.
