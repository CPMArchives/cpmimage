# CP/M Image Workbench 2.5.1

This patch fixes a format-selection regression affecting shortened RAW disk images, including SIGM volumes.

The interpretation picker could hide accepted IBM-3740 reading layouts because the image was shorter than the definition’s full nominal capacity. An unchecked Amstrad option could then be the only visible row, even though its preview failed. Accepted populated reading layouts now remain visible and selected, with the nominal size discrepancy explained.

The fix preserves existing source checks, write safeguards and ambiguity reporting. It does not pad missing bytes, change disk definitions or claim that a readable directory verifies every file.

The underlying filesystem engine, container readers, runtimes and bundled utilities are unchanged from 2.5.0. Broader layout support and expanded-catalogue integration remain 2.6 work.

macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64 packages are supplied with corresponding source and SHA-256 checksums. Windows x86-64 and Linux x86-64 qualification uses emulation on ARM hosts. The macOS app is ad-hoc signed, not notarized.

See [patch qualification](validation/v2.5.1-release/README.md) for the exact build revision and checks. The feature set and other documented limitations of [2.5.0](RELEASE_NOTES_v2.5.md) remain applicable.
