# lcpm22 investigation — December 4, 2026

The archive comment names a Lobo MAX-80 CP/M 2.2 system disk; embedded BIOS and utilities also name Lobo Systems/MAX-80. The supplied TD0 is byte-identical to the local 1997 Maslin archive copy (SHA-256 in observations.json).

Recorded inventory: 80 consecutive cylinders, head zero only; each track has 17×256-byte sectors, IDs 1..17. IMD records MFM/300 kbps (mode 4). All records have available payloads and no recorded capture errors. Conversion has preserved these recorded observations; a healthy archive checksum does not establish a complete original disk capture.

The bundled lobo2 is explicitly an 8-inch 77×30×256 definition and is not appropriate to this capture. Don Maslin's UniForm 5.25-inch table lists single-sided Lobo MAX-80 DD tracks 0..39 with 256-byte sectors and IDs 0..17: https://retrocmp.de/software/microsolution/donmaslin_uniform5.pdf . The capture contains no ID zero on any track. Its BIOS also contains DPB-like tables for 36 128-byte records/track, including at RAW offset 0x1ebb (block 1024, DSM165, DRM63, OFF3) and 0x1edb (block2048, DSM172, DRM127, OFF3). These are multiple supported layouts, not proof of which was used. Missing sector zero relative to documented layouts is an unresolved completeness concern; do not invent its bytes or publish a guessed definition.

The former svi707 result was a partial-view false positive: it used only the first 40 tracks and excluded the remaining 40. It yielded 13 directory entries under that interpretation, but readability alone did not establish correct file content. One purported LOAD.COM export starts with E5 fill. The general extra-track view is now bounded to at most two additional physical tracks, consistent with its small-overcapture purpose. Larger exclusions require explicit investigation and cannot identify a whole-image format.

The RAW zcnb result is an empty-directory interpretation of a short image (176,128 bytes below that definition's full extent). It is not a disk identification and does not prove an empty disk. Detection now also says explicitly when only weak empty-directory interpretations exist.

After the change, neither TD0 nor IMD promotes svi707, and RAW retains only the explicitly weak empty-directory result. No new catalogue definition or sidecar was created. Originals remain unchanged. The missing LibDsk observations are recorded here pending a qualified matching definition; assigning them to the unrelated bundled lobo2 or svi707 entry would be misleading.
