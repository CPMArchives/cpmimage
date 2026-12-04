> Updated investigation: the initial missing-sector-zero suspicion based on a 40-track DD table was not sufficient. See the independent-decoder and reference checks below. The capture explicitly describes SSQD IDs 1..17, but the filesystem evidence supports an 18-slot address space with absent slot zero.

# lcpm22 investigation — December 4, 2026

The archive comment names a Lobo MAX-80 CP/M 2.2 system disk; embedded BIOS and utilities also name Lobo Systems/MAX-80. The supplied TD0 is byte-identical to the local 1997 Maslin archive copy (SHA-256 in observations.json).

Recorded inventory: 80 consecutive cylinders, head zero only; each track has 17×256-byte sectors, IDs 1..17. IMD records MFM/300 kbps (mode 4). All records have available payloads and no recorded capture errors. Conversion has preserved these recorded observations; a healthy archive checksum does not establish a complete original disk capture.

The bundled lobo2 is explicitly an 8-inch 77×30×256 definition and is not appropriate to this capture. Don Maslin's UniForm 5.25-inch table lists single-sided Lobo MAX-80 DD tracks 0..39 with 256-byte sectors and IDs 0..17: https://retrocmp.de/software/microsolution/donmaslin_uniform5.pdf . The capture contains no ID zero on any track. Its BIOS also contains DPB-like tables for 36 128-byte records/track, including at RAW offset 0x1ebb (block 1024, DSM165, DRM63, OFF3) and 0x1edb (block2048, DSM172, DRM127, OFF3). These are multiple supported layouts, not proof of which was used. Missing sector zero relative to documented layouts is an unresolved completeness concern; do not invent its bytes or publish a guessed definition.

The former svi707 result was a partial-view false positive: it used only the first 40 tracks and excluded the remaining 40. It yielded 13 directory entries under that interpretation, but readability alone did not establish correct file content. One purported LOAD.COM export starts with E5 fill. The general extra-track view is now bounded to at most two additional physical tracks, consistent with its small-overcapture purpose. Larger exclusions require explicit investigation and cannot identify a whole-image format.

The RAW zcnb result is an empty-directory interpretation of a short image (176,128 bytes below that definition's full extent). It is not a disk identification and does not prove an empty disk. Detection now also says explicitly when only weak empty-directory interpretations exist.

After the change, neither TD0 nor IMD promotes svi707, and RAW retains only the explicitly weak empty-directory result. No new catalogue definition or sidecar was created. Originals remain unchanged. The missing LibDsk observations are recorded here pending a qualified matching definition; assigning them to the unrelated bundled lobo2 or svi707 entry would be misleading.

## Independent decoder and reference qualification

Dave Dunfield's TD02IMD.COM, already supplied locally, was run under the local DOSBox-X against a private source copy. Its output comment includes the previously lost second line: `SSQD 256 byte sector, 1-17, 2:1`. All 80 tracks, 1,360 sector addresses and available payload bytes match Workbench. Its IMD rate is MFM/250 kbps (mode 5); the earlier Workbench conversion guessed 300 kbps through LDBS's merged 250/300 representation. Workbench now preserves the explicit TD0 rate using the original header and each track's FM/MFM mode.

LibDsk's TD0 comment conversion handled double NUL separators but truncated at a single NUL. The bridge now preserves both separator forms and ordinary CR/LF; the public conversion report includes the complete converted comment. Conversion validates the explicit header rate before publishing. Existing user TD0/IMD/RAW/TXT files were not overwritten.

The Maslin index labels lcpm22 SSQD. A candidate BIOS DPB at RAW offset 0x1edb specifies 36 128-byte records per track, 2 KiB blocks, DSM172, DRM127 and three reserved tracks. This is consistent with 80×18×256 slots and 128 directory entries. Under that map, directory sector zero is absent (slots 0..7 unknown), 13 later file entries survive, and nine of those files reference additional absent zero sectors. The four complete files are LOAD.COM (1,792 bytes), SUBMIT.COM (1,280), DUMP.COM (512) and XTIME.COM (1,792).

Independent reference: Tim Mann's MAX-80 materials, https://www.tim-mann.org/trs80resources.html and https://www.tim-mann.org/max80/loboboot.zip , member CPM22.IMD (8-inch media). All four complete recovered files match the reference exactly. Other surviving chunks often match too, but MOVCPM/CPM60 differ and reference files were never substituted for missing source bytes. See verified-gap-report.json for per-file unavailable addresses and comparison results.

The recovered files were assembled only from actually recorded TD0 sector payloads, under the explicitly stated hypothesis. An additional standalone cpmtools oracle used a disposable test-only 18-slot image with E5 placeholders solely to permit mounting; eligible files were first proven to avoid all placeholder slots and matched the direct recorded-byte extraction. This temporary test image was not delivered as a recovered disk. The original and the user’s existing converted images remain unchanged. A complete filesystem view is still not implemented in Workbench for this incomplete capture.
