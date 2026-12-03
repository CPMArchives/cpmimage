# Classic WordStar reading-view validation

Reference: [WordStar International's format specification](https://www.lions-wing.net/lessons/text-proc/wordstar.html). The implementation is an independent, bounded reader for the classic headerless CP/M format. It does not execute document commands or read referenced files. Stored line breaks and spacing are retained. Bold, double strike (shown bold), underline, italics, strikeout and super/subscript are rendered through Qt character formats. Inactive/active soft hyphens, binding spaces and form feeds receive limited reading-view treatment. Unsupported controls stay visible. Recognized literal .CW lines change the active character width and are hidden. Controls 01h/0Eh select alternate/normal width without resetting emphasis. Recognized .UL ON/OFF lines are hidden and control underlining across spaces, without starting underline on their own. Other printer/page-layout commands remain visible. Later binary headers and extended character structures are excluded from automatic recognition.

## Historical fixtures

- SMCP/M.DOC: extracted unchanged from the previously qualified Teletek B00 image. It contains paired bold controls, high-bit word-end/space markers, soft returns and form feeds.
- PRINT.TST: original supplied printer-capability test in the maintainer's WordStar 4.0 for CP/M-80 file distribution, D1/PRINT.TST (also duplicated in X3). The file exercises all supported styles and combinations, plus advanced printing functions that remain outside this reading view. The print test exposed high-bit-marked closing bold controls (82h); the reader handles these as style toggles instead of rejecting the document.

The files are not redistributed in the repository. Their sizes, hashes and marker counts are in samples.json. The maintainer has unchanged copies plus RULER.DOC and TABLE.DOC in the workspace wordstar-test-samples folder, with provenance and a separate IBM3740 test disk. The earlier generic high-bit BACKUP.MAC fixture is retained in the focused viewer regression.

## Checks

macOS ARM64 passed the parser, synthetic styled-view and ordinary viewer checks, plus separate actual SMCP/M.DOC and PRINT.TST viewer checks. The macOS checks use Qt offscreen to avoid obscuring the maintainer's windows. The saved PNGs are actual application dialog renders, not mockups; offscreen font/theme choices differ from the native desktop.

Windows and Linux ARM64 and x86-64 each passed parser, actual PRINT.TST styled-view, and the ordinary text/high-bit/Hex viewer regression with BACKUP.MAC. x86-64 runs use Windows emulation and QEMU. Five results per guest log include the three methods and setup/cleanup, with no failures or skips. Source fingerprints match the tested application code.

Assertions check zoom bounds/reset and preservation of text, emphasis and relative character widths, continuous versus word-only underline and .UL command consumption, .CW command-line consumption, invalid command preservation, independent normal/alternate pitch state, Qt font-stretch values in PRINT.TST, and actual Qt bold/italic/underline/strikeout/super/subscript properties and combined styles in PRINT.TST, automatic recognition, exact original Hex values, clearing formatting when returning to Hex, plain-text fallback, unchanged source images, unsupported control visibility, rejecting binary/extended structures from recognition, and a bounded formatting-run count while retaining all readable text.

## Preview and limits

/tmp/CPMWorkbenchV23WordStarZoomPreview.app was staged, signed, verified and launched on the separate WordStar-Formatting-Tests.raw workspace disk. The WordStar toggle controls interpretation; ordinary Text and Hex remain available. The reading view is not a complete printer/page-layout emulator. Character width is a screen approximation; margins, justification, printer-dependent effects and overprinting are not fully rendered. The formatting test intentionally makes these coverage limits visible. Displayed/copied readable text can differ from stored bytes; file and archive-member exports retain their original byte streams.
