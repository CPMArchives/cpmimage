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

## Recorded-label follow-up

The [version-5 import checks](../v2.6-historical-import.md#recorded-head-evidence)
also retain F0/F2 in private IMD projections of both disks. All four
reference files match with the imported 163-block limit. The original
archive observations and their exclusions remain unchanged.

## XER7 allocation limit

December 15, 2026. The 22DISK XER7 record uses DSM 162, giving **163 blocks**
including the directory. The [SCopy XEROX record](../v2.6-catalogue/scopy/investigate.csv)
uses DSM 174, giving 175. The 80 tracks contain 368,640 bytes. After the
9,216-byte boot area, 175 complete 2 KiB blocks and 1,024 bytes fit.
The highest live block is 110 on the system disk and 141 on the development
disk. Neither disk distinguishes the two limits by its live allocations.
Keep the sources separate. An original system parameter table or a known
file occupying blocks 163–174 would help resolve the disagreement.

The generated TD0 view screened directory pointers against 162 but omitted
the limit from the private helper definition. It therefore reported 358,400
allocation bytes and overstated free space by 24,576 bytes on both disks.
The generated XER7 view now requires the same 333,824-byte allocation area
as the imported definition. The complete core and all four trailing
observations remain inspectable. TD0 stays read-only.

| Capture | Files | File bytes | File blocks | Free bytes before | Free bytes with XER7 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16-8cpm5 | 30 | 194,944 | 110 | 131,072 | 106,496 |
| 16-8dev5 | 25 | 243,840 | 131 | 88,064 | 63,488 |

The [boundary test](../../../prototype/tests/capture_extent_check.py)
reproduced the wrong total before the correction. It reads the last allowed
block at physical cylinder 5, head 1, sectors 1–4, checks the block inspector
ends at 162 and retains the rejection case for pointer 163.

All five [Preview targets](xer7-allocation.json) passed both boundary cases
and all three historical tests without skips. These checks used the source
and platform helpers on macOS ARM64, Windows 11 ARM64 and Debian 13 ARM64,
with additional x64 runs under Windows emulation and Linux QEMU. Packaging
remains a separate checkpoint.

An independent reader assembled all 55 files directly from sector IDs,
OUTBACK order and directory pointers. This checks the implementation under
that interpretation. The separate 8-inch reference above establishes the
order for four files. The macOS offscreen Qt test also opened the original
development disk through the read-only picker.

For each disk, the test builds private RAW and IMD copies of the 720 core
sectors. It fills the remaining blocks, discards, repeats the edit, checks
that a further 128-byte import fails and saves a copy with its interpretation.
On reopen the four copies have zero free bytes. All original files and the
added file export byte for byte. The boot area, active directory entries,
previously allocated file blocks and all 25,600 bytes beyond the limit
survive unchanged. The IMD check also compares scan order, mode, sector sizes
and recorded cylinder and head maps. These write checks apply to the derived
copies only. The catalogue and associations are unchanged.

## Comparing side orders

On December 16 all five Preview targets compared ALT, OUTOUT and OUTBACK
in Format Investigation. The test used the same two temporary IMDs described
above, before attaching any mapping. OUTOUT and OUTBACK both read all 25
development files and all 30 system files. Each of the four independent
8-inch references appeared in the differences list. All four SHA-256 values
matched OUTBACK and differed under OUTOUT. The other 51 files have no
independent reference in this comparison.

The comparison is a separate request bound to the investigation token,
definition digest and original source hash. It uses ascending sector IDs
within each physical track and applies the definition's skew in cpmtools.
This run covered complete, uniform two-sided captures with ordinary
side-order trials. The [recorded numbering follow-up](../v2.6-recorded-numbering.md#comparing-files-by-physical-position)
extends comparison to consistent COLUMBIA and EVEN-ODD headers.
The original Xerox TD0s retain their special XER7 path. No order or
editor setting changes on comparison.

The report stores each ordinary result under `side_order_comparisons`, keyed by
`comparison_id` on the associated candidate or rejection. Only complete
file sets contribute to byte and presence comparisons. The limits are 128
files and 32 MiB per order, and 16 comparisons per investigation. The
[COLUMBIA option](../v2.6-recorded-numbering.md#trying-complemented-bytes)
counts each byte setting separately.

The macOS ARM64 run passed 28 backend cases without skips across
`outback_check`, `outback_xerox_check`, `investigation_check`,
`near_match_check` and `side_order_check`. These include synthetic IMD
and TD0 data, ambiguous and incomplete cases, report export, source changes,
and the existing Bondwell and Ampro TD0 controls. The three offscreen Qt
cases were `investigationComparesFilesAcrossSideOrders`,
`guidedInvestigationKeepsCandidatesAsHypotheses` and
`mixedDensityPreservesFirstTrackInBothInspectors`.

The [five-target results](side-order-comparison.json) include 18 shared
backend cases and three Qt cases per target, all passing after the follow-up
below. The macOS ARM64 run described above supplied those cases plus ten
additional backend checks. Windows 11 and Debian 13 each ran ARM64 and
emulated x64 builds from `c4c1931`. The guests used their staged Python and
Qt dependencies. Windows used the existing helpers and Linux rebuilt both
helpers. These checks cover the Preview source and interface. Installer
qualification remains separate.

Both Windows GUI runs returned success with empty redirected logs. Qt's
file logger confirmed every case on rerun with the same binaries. On Linux
x64 under QEMU, the comparison passed on the first run. The guided
investigation test timed out waiting for the Format Editor catalogue.
Qt reported that it needed 10.9 seconds, then 10.45 seconds in isolation.
The isolated check passed after increasing its five-second wait to match the
15-second wait for investigation results. Only the test changed. The results
retain both failures and the rebuilt test's hashes.

## Checking a known copy

December 16, 2026. In **Compare side orders…**, select a file and choose
**Check against known copy…**. For example, on the temporary development
IMD described above, select user 0's `XERBAK.BOS` and supply the 19,712
bytes from the 8-inch system disk. OUTOUT returns the right length, but
only OUTBACK matches the reference hash. The same check succeeded for
the other three files in the table. The 51 files without independent
references remain untested against known copies.

The broker checks a named CP/M user and file or the measured SKIP boot
region against an existing comparison. A reference applies only to the
selected investigation, definition and byte setting. An unavailable file
set cannot establish absence. The SKIP boot hash covers the bytes before
the directory even if file checks fail. No result selects a layout.

Each comparison retains up to 16 distinct `reference_checks`. Each record
contains the target, reference length and SHA-256, and one outcome per
order. Repeating a check moves it to the end. The window shows the latest
check per row. A changed source invalidates the request. The report omits
reference paths and bytes.

### Known-copy qualification

The [case list, hashes and run results](reference-qualification.json)
cover 2.6 Preview at `e24d7b9`. The existing macOS ARM64 run used the
identical source tree at `c9bc37c`. Each target passed 34 backend and
five Qt cases with no skips, counting each case once across attempts.
The guest runs used ARM64 Windows and Debian, with Windows x64 emulation
and QEMU user emulation for Linux x64. These checks cover the comparison
feature and its regression controls. They do not qualify installers or writes.

| Target | Backend cases repeated | Interface results |
| --- | ---: | --- |
| macOS ARM64 | 0 | Five passed offscreen |
| Windows ARM64 | 3 | Five passed after the test change below |
| Windows x64 | 0 | Five passed after the same test change |
| Linux ARM64 | 2 | Five passed on the first run |
| Linux x64 | 10 | Three passed initially, two passed on later runs |

The first concurrent runs included timeouts and missing or incomplete
comparison results. Failed backend cases passed serially on the original
binaries. Both Windows test programs crashed twice while driving the native
file picker. In `70dce65` the automated comparison test uses the Qt chooser
on Windows while it supplies and dismisses a selection. The application
continues to use its usual chooser. This run did not exercise manual use
of the native picker.

Linux x64 missed the 15-second button readiness limit in the ordinary and
SKIP cases, including on their first isolated retry. SKIP passed after the
Windows VM stopped. Ordinary took 18.4 seconds on that attempt and passed
separately with a private temporary directory in `/dev/shm`. The binary
and deadline stayed the same. Timing under emulation remains sensitive to
load and temporary storage.

The Linux ARM64 ambiguity failure prompted a separate check. On the merged
broker, a simulated timeout in either the directory read or the consistency
check allowed an ambiguous IMD to open. With `dd56caf`, investigation keeps
the definition rejected and opening fails with an incomplete-check message.
The image remains byte-identical. Seven focused checks passed on each
guest target. The macOS follow-up passed 46 backend and five Qt checks.

Run the `outback_check`, filtered `outback_xerox_check` and
`investigation_check` commands below plus `source_inspector_check` and
`mixed_boot_history_check` with the [historical controls](../v2.6-skip.md#reproducing-the-side-comparison-checks).
The four `investigationComparesFilesAcrossSideOrders` cases and
`guidedInvestigationKeepsCandidatesAsHypotheses` cover the interface.
For the timeout regression, include `side_order_check` with
`-k interrupted_order` and `outback_check` with `-k interrupted_competing`.

### Combining reference checks

December 16, 2026. After the first successful reference check, the
comparison includes a `reference_summary` in the window and JSON report.
The summary covers one investigation, definition and byte setting.
Repeating the same check updates the row without increasing `check_count`.
Different copies of a single file count separately toward the 16 checks
but count once in `target_count`.

| Status | Evidence |
| --- | --- |
| `matches` | Each order in `matching_orders` reproduces every checked byte. Multiple orders can remain. |
| `incomplete` | No full match yet. At least one order has unavailable evidence and no contradiction. |
| `conflicting_orders` | Every reference has a match somewhere, but no order can satisfy them together. |
| `conflicting_copies` | The same target has different reference lengths or hashes. See `conflicting_targets`. |
| `no_match` | Every order has a known discrepancy and at least one reference has no match. |

`unresolved_orders` lists orders with unavailable evidence and no known
discrepancy, even when another order matches. A missing file in a fully
read directory rules out that order for the supplied copy. An unreadable
directory leaves the file untested. No order can satisfy two incompatible
copies of one target.

At `1db8087`, [all five Preview targets](reference-conflicts.json) passed
the same 36 backend and six interface cases without skips or retries.
The backend suites included `investigation_check`, `outback_check`,
`source_inspector_check`, `mixed_boot_history_check` and
`outback_xerox_check` filtered with `-k eight_inch_capture`. The seven
historical images retained their original SHA-256 hashes.

On the Xerox 16/8 comparisons, only OUTBACK
matched all three development files together and the system file in its
separate comparison. Synthetic SKIP captures in IMD and TD0 paired an ALT
boot match with an OUTOUT file match. Both reports recorded
`conflicting_orders` and kept the definition rejected.

The six interface cases cover five `investigationComparesFilesAcrossSideOrders`
rows and `guidedInvestigationKeepsCandidatesAsHypotheses`. They exercise
compatible and conflicting SKIP references, conflicting copies of a file
and reopening the comparison.

The macOS ARM64 run used the offscreen Qt plugin. Windows and Debian
ran in ARM64 guests. Windows emulated x64, and Debian used QEMU user
emulation for x64. The guest suites ran sequentially with the original
time limits. Linux used private temporary directories in `/dev/shm`.
Windows automation used the Qt file chooser. The native Windows picker
was outside the scope of these tests. The Windows guest paused and
resumed during the x64 run, so avoid using its timings as a benchmark.

## Reproduction

Set `CPMIMAGE_ROOT` to the checkout, `CPMIMAGE_HELPER` to the target helper and
`CPMWB_XEROX_DIR` to the directory containing the four original TD0 files.
Use the target Python runtime with the Workbench dependencies and a writable
temporary home for the test locks.

For the side-order comparison, set `CPMIMAGE_PYTHON` to that runtime and
`GUI_CHECK` to the matching Qt test executable. Run from the checkout with
the target Qt libraries and platform plugin available. Use `xvfb-run -a`
for the GUI command on headless Linux.

```sh
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p outback_check.py
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p outback_xerox_check.py -k eight_inch_capture
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p investigation_check.py
"$GUI_CHECK" -o side-order-qt.txt,txt investigationComparesFilesAcrossSideOrders \
    guidedInvestigationKeepsCandidatesAsHypotheses \
    mixedDensityPreservesFirstTrackInBothInspectors
```

For the separate XER7 allocation and write checks, set `CPMWB_KRAEMER_FILE`
to the December 13 export and run the full historical test and boundary cases.

```sh
python3 -I -B -m unittest discover -v -s prototype/tests -p outback_xerox_check.py
python3 -I -B -m unittest discover -v -s prototype/tests -p capture_extent_check.py -k xer7
```

[The test](../../../prototype/tests/outback_xerox_check.py) skips when the
external collection is unconfigured. The [Ampro stress test](../../../prototype/tests/outback_ampro_check.py)
instead accepts `CPMWB_AMPRO_RAW` pointing to the known `lb-cpm-g.raw`.
It deliberately repacks historical data into a synthetic OUTBACK IMD with
interleaved scan order. It compares all 63 file hashes and the entire
409,600-byte logical view. The historical Ampro disk itself uses ALT.
