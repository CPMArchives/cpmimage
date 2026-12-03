# Teletek historical mixed boot-track qualification

Sources: [Larry Kraemer’s HOWTO, pages 72–76](https://retrocmp.de/emulator/z80pack/howto_libdsk-cpmtools.pdf), [original Teletek capture index](http://www.retroarchive.org/maslin/disks/teletek/index.html).

Downloaded originals, not redistributed with Workbench:

| Capture | Bytes | SHA-256 |
| --- | ---: | --- |
| tsysmstr.td0 | 129320 | 6cad3963cea060cf22dc2009afd6596f998d7fba6c218b35810462a463622c5e |
| tsysmtrc.td0 | 136030 | aef8c90f2332990678c81d2a104e6aa97eb0c196501eeb8bf98100afb7d4f2fe |

Both contain 77 single-sided physical tracks: first 26 × 128 bytes, then 76 tracks of 26 × 256 bytes. Workbench’s strict TD02IMD converter produced the IMDs used here; the conversion verifies sector payloads and representable recorded states. No extracted programs were executed.

The new view concatenates every observed payload in verified sector-ID order. Its bytes must equal independent `imdu INPUT.IMD OUTPUT.RAW -B -Q` output. Workbench’s definition describes 76 logical tracks after offset 3328, 2048-byte allocation blocks, 128 directory entries, skew 6 and one reserved logical track.

For the independent filesystem oracle only, prepend 3328 zero bytes to IMDU’s RAW output. Use Larry’s original geometry: sector length 256, 77 tracks, 26 sectors per track, 2048-byte blocks, 128 entries, skew 6, two boot tracks and CP/M 2.2. Workbench does not create this padded representation in its browsing workflow.

`teletek_check.py` checks both source TD0 hashes, invokes independent IMDU, detects the bundled read-only IMD view, opens the prepared bytes and exports every file. It compares the complete listing and every exported byte with standalone `cpmls` and `cpmcp` using the oracle geometry. It includes zero-length files and the filename containing a slash. Indexed host filenames prevent path interpretation. It verifies both capture originals remain unchanged.

To repeat, download the two TD0s from the index, convert each with `cpmwb /td02imd`, and place `tsysmstr.td0`, `tsysmstr.IMD`, `tsysmtrc.td0`, `tsysmtrc.IMD` in a private fixture directory. Set `CPMWB_TELETEK_DIR`, `CPMWB_IMDU`, `CPMWB_CPMLS`, `CPMWB_CPMCP`, `CPMIMAGE_ROOT` and `CPMIMAGE_HELPER`, then run `prototype/tests/teletek_check.py`. `CPMWB_TELETEK_REPORT` optionally saves per-file hashes. Raw results and manifests for each tested platform are in `final/`.

This qualifies these captures and this mapping. Matching extraction does not establish historical file integrity, repair errors or authorize a reverse mapping into the capture.
