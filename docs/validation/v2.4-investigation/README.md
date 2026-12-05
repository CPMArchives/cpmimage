# 2.4 investigation preview qualification — macOS arm64, December 4, 2026

The earlier TD0 short-terminator fix repaired conversion, not filesystem mapping. This increment qualifies read-only filesystem regions without altering the full original capture.

- Epson epsnqx10: four initial 16×256-byte physical tracks (16,384 bytes), then 76 data tracks of 10×512 bytes. A private filesystem view retains the prefix and uses its observed byte offset. All 49 files exported identically from original TD0, converted IMD and RAW.
- Kaypro kii-6085: 40 standard 10×512-byte tracks plus an extra 128-byte track. The filesystem view uses the complete catalogue region; the extra record remains in the original capture and physical inventory. All 17 files exported identically from TD0, IMD and RAW.
- Independent oracle: standalone cpmtools extracts from private exact filesystem-data views (Epson RAW after byte 16,384 with offset zero; Kaypro first 204,800 bytes). All file bytes agree. This does not claim that unmodified cpmtools directly mounts the mixed full capture.
- Original source hashes, per-file hashes and preservation results are in readonly-images.json. Edits and Save are blocked. Filesystem-to-physical links remain unavailable until a reverse mapping is qualified.

Near-match investigation changes one catalogue parameter per trial, retains native cpmtools semantics, and bounds search/extraction work. It requires a populated structurally clean directory and complete extraction, reports ambiguity and limits, and opens proposals for editor review. It never publishes a definition, sidecar or image automatically. RAW physical facts are never inferred from byte count alone.

LibDsk evidence comments survive definition import/render/review. Existing qualified Alpha, Bondwell and Eagle catalogue entries include capture-specific notes; these are not general historical claims.

Qualification covers macOS arm64 only. Linux and Windows qualification remains a release gate. Test logs accompany this record after final checks.
