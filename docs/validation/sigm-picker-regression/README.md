# Short RAW reading candidates hidden by picker — December 8, 2026

## Cause

The v2.5 interpretation chooser replaced its ranked recognition rows with an
asynchronous catalogue/nominal-size filter. Short RAW images can already yield
accepted, populated reading candidates, but compatibility() rejected a definition
whose full nominal extent exceeded the source length. This hid all three reading
candidates for SIGMV006 (ibm-3740, ibm-3740-alias, zen9). The special Amstrad
boot-probed definition has no fixed extent and survived that filter, despite its
preview then failing because no Amstrad superblock exists. The ambiguity warning
still referred to the now-hidden reading candidates. This was a picker regression,
not a new positive Amstrad identification or a changed SIGM disk definition.

## Change

Keep a populated reading candidate in the default list when its definition digest
still matches, its layout/directory stages passed, and its findings have not been
invalidated. Preserve the nominal extent warning and explain why the row remains
available. No blanket acceptance of short images, changed candidate confidence,
byte padding, catalogue edits, filename exceptions or relaxed write checks.

## Checks

Built a separate macOS Qt test executable in /tmp/cpmwb-sigm-check. The new
formatPickerRetainsRecognizedShortRaw test waits for asynchronous compatibility
results, asserts the accepted ibm-3740 interpretation remains selected, checks
its extent explanation, and confirms a too-small unrelated definition stays
excluded. The existing formatPickerExplainsRankAndRejection test also passes.
See gui.txt (two test functions plus setup/cleanup; no skips).

Using the released v2.5 helper against original files in the local SIGM archive,
explicit IBM-3740 opening succeeds and before/after SHA-256 matches:

| Image | Source bytes | Directory files | Nominal missing bytes | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| SIGMV001.DSK | 132992 | 11 | 123264 | 5ca5e90dcace28c3a8274d3d9fe761c70dfb71c87f1698bf72822f864af54348 |
| SIGMV006.DSK | 256128 | 20 | 128 | 73cb0db67dd02f4b8fda0df91a1e4d9008cadf9d76b2cd4a024d5a78564ea829 |
| SIGMV008.DSK | 256256 | 25 | 0 | 4b0216d28485006a6086b165ebde0b46a820c10b6a6d96a546e3c71481ed38fc |

These checks establish existing interpretation/opening behavior and source
preservation, not independent complete-file extraction qualification for every
SIGM volume. Original files were never edited. Published v2.5.0 assets are
unchanged; this correction requires a subsequent build/release.
