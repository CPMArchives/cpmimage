# Historical OUTBACK evidence

Two Xerox 16/8 CP/M disks in the Maslin collection support descending traversal
on side 1. Both orders list 25 files on the development disk and 30 on the
system disk. **Only OUTBACK reproduces the four complete files checked against
the independent 8-inch system disk.** Directory counts alone would have missed
all four errors.

## How the samples were selected

The search used existing conversion logs, RAW sizes, archive indexes and
22DISK layout notes to narrow the collection before inspecting individual
captures. The local `_SUPPORT/diskdefs.22disk` lists 45 `ORDER CYLINDERS`
references. XER7 (index 446, source offset `0x13F5D`) specifies the Xerox
16/8, 40 cylinders, two sides, nine 512-byte sectors, and unusual recorded
head IDs `F0` and `F2`. Both 5.25-inch captures match these observations.
The archive folder is `maslin_archives/1997/sydex/xerox`. The system capture
is named `16-8cpm5.td0` on disk, while the index calls the system disk
`16-8SYS5`. The test pins SHA-256 digests for all four inputs.

A separate Xerox 820-II candidate, `5dsys-ii`, illustrates why a family name
is insufficient. In a private comparison, `D.COM` matched the single-sided
`5sys-ii` reference with OUTOUT and differed with OUTBACK. The other 15
matching files did not discriminate between orders. That disk stays outside
the OUTBACK sample set. Single-sided captures and already established
alternating layouts also provided no affirmative evidence.

## What the comparison proves

The test checks all 720 core sectors per 5.25-inch disk for the expected
addresses, lengths, flags and archive checksums. It constructs temporary IMDs
with the original physical cylinder, side, sector IDs, scan order and payloads.
Only these private copies map the recorded head IDs to 0 and 1 and set aside
four no-ID observations per disk at cylinders 40 and 41. The two explicit
profiles differ only in the direction of side 1. Both reserve two logical
tracks, use 2 KiB blocks and allow 64 directory entries.

The reference reader independently checks live user-zero entries, names,
record counts and allocation lists on `16-8sys8.td0`. It reads consecutive
blocks directly from clean, ID-sorted sectors on that single-sided disk.
No Workbench traversal or filesystem export generates the expected bytes.
For the first three files it also checks the corresponding byte runs on
`16-8dev8.td0`, where some directory entries are marked deleted. Other
tracks on the 8-inch disks contain capture defects. The check uses only
complete, unambiguous tracks.

| Source | File | Bytes | System disk blocks | Development disk cylinder + byte |
| --- | --- | ---: | --- | --- |
| `16-8dev5` | TERMINAL.BAX | 1,024 | 95 | 9 + 2,560 |
| `16-8dev5` | XERBAK.BOS | 19,712 | 127–136 | 9 + 4,608 |
| `16-8dev5` | XERMAIN.BOS | 12,800 | 106–112 | 17 + 512 |
| `16-8cpm5` | SUBMIT.CMD | 3,968 | 53–54 | — |

All 37,504 bytes match with OUTBACK. OUTOUT produces the expected lengths
but fails every content comparison. The macOS Preview also passes all four comparisons
directly from private byte-identical TD0 copies with unrelated names.

## Original TD0 reading layout

A provisional XER7 choice uses the documented OUTBACK traversal with the
independently measured physical sides. A candidate requires 40 complete
two-sided cylinders, nine healthy 512-byte sectors with IDs 1–9 per track,
stable F0/F2 labels and matching recorded cylinders. Zero to two additional
cylinder pairs may contain one healthy no-ID sample per track referring to
the last cylinder. Both originals contain four such samples. The read-only
view contains 368,640 bytes. All 724 records remain available for inspection.
The opener rechecks the source and layout, and refuses edits and Save As.

The previous Siemens PG-675 hypothesis passed directory and allocation
checks under ALT with four boot tracks. The directory begins at the same
physical track as XER7 with two boot tracks. All four exported reference
files differed despite correct lengths. Generic terminal-sample and recovery
trials now withhold that inference for distinct nonstandard head labels and
no-ID tails. The generic geometry search also stops when neighbouring
layouts show competing clean traversals without a supported choice.

The local GUI test opens a temporary copy of the development capture through
the read-only picker and checks the 25-file list and OUTBACK notice.
The earlier five-target results cover normalized copies only.


XER7 reports 163 blocks (`DSM=162`), while the projected geometry yields 175
complete blocks. Resolving that discrepancy is necessary before treating
this as a general writable definition. No collection entry, classification,
master definition or machine association changed.

## Recorded-label follow-up

The [version-5 import checks](../v2.6-historical-import.md#recorded-head-evidence)
also retain F0/F2 in private IMD projections of both disks. All four
reference files match with the imported 163-block limit. The original
archive views and their exclusions remain unchanged.

## Reproduction

Set `CPMIMAGE_ROOT` to the checkout, `CPMIMAGE_HELPER` to the target helper and
`CPMWB_XEROX_DIR` to the directory containing the four original TD0 files.
Use the target Python runtime with the Workbench dependencies.

```sh
python3 -I -B -m unittest discover -v -s prototype/tests -p outback_xerox_check.py
```

[The test](../../../prototype/tests/outback_xerox_check.py) skips when the
external collection is unconfigured. The [Ampro stress test](../../../prototype/tests/outback_ampro_check.py)
instead accepts `CPMWB_AMPRO_RAW` pointing to the known `lb-cpm-g.raw`.
It deliberately repacks historical data into a synthetic OUTBACK IMD with
interleaved scan order. It compares all 63 file hashes and the entire
409,600-byte logical view. The historical Ampro disk itself uses ALT.
