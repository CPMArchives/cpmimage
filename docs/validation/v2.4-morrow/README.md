# Morrow momd3r23 qualification — December 4, 2026

The existing mordsdd definition correctly reads all 36 files from the supplied TD0, IMD and RAW. All file hashes agree across containers and with standalone cpmtools extraction from RAW using mordsdd. Source hashes and per-file hashes are in qualification.json; originals remain unchanged. No new diskdefs entry was needed.

Observed structured capture: 40 cylinders, two heads, five 1024-byte sectors per track, IDs 1..5, MFM/250 kbps. Alternating logical heads are supported. Filesystem parameters: 80 logical tracks, 2 KiB blocks, 128 directory entries, two reserved logical tracks, skew 3. Qualification notes are retained in mordsdd's comments. No LibDsk named preset was assigned; Ampro presets with the same capacity differ in physical head/cylinder or sector-ID properties.

RAW detection lists 14 directory-readable interpretations, sorted by rank then ID. The first amp2 entry was not a unique identification. Both amp2 and mordsdd expose 36 directory names and pass structural checks, but their file content interpretations differ. Under amp2, LOAD.COM starts with DUMP assembly source text, and DUMP.COM contains another program's bytes. Under mordsdd, LOAD.COM SHA-256 is c885d061a5dcb3830ab1c29a13e34d3c0560cc3faf569bc55b195c0330a9cbd6 and DUMP.COM is 9a99911c0fe0aaec22fdec61b1b2b03dd012ea12d20cc17f21c6f6d9c5399fe3, matching known independently checked standard utilities.

Detection now explicitly warns when multiple populated, structurally clean RAW interpretations remain. It states that the first row is not an identification and that directory/allocation checks do not verify file contents. It does not guess historical identity from filenames or auto-prefer a machine label. Equivalent definitions can also produce this warning; grouping exact semantic aliases remains separate work.

The complete normalized sector payload also agrees byte-for-byte across all three containers, including all 10,240 reserved boot-area bytes (physical tracks 0/0 and 0/1). Boot-area SHA-256 is recorded in qualification.json. Boot execution has not been tested.
