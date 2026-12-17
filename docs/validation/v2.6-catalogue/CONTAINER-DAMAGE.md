# RAW and IMD qualification on additional layouts and damaged copies

December 17, 2026 · Better Workbench 2.6 Preview · Five targets

## Qualification results

The [test record](container-damage.json) covers merge `0841022`. Its tree
matches the macOS checks on `184724c`. All five targets passed all 26
complete-image tests and all 88 damage cases. Each matched all 56 SIG/M
file references on volumes 001, 006 and 008. Volume 006 offered only
`ibm-3740`.

| Target | Passed | Skipped | Empty-image search |
| --- | ---: | ---: | ---: |
| macOS ARM64 | 200 | 0 | 2.12 s |
| Windows 11 ARM64 | 197 | 3 | 19.59 s |
| Windows 11 x64 under emulation | 197 | 3 | 22.39 s |
| Debian 13 ARM64 | 200 | 0 | 8.17 s |
| Debian 13 x64 under QEMU | 200 | 0 | 29.71 s |

All 994 applicable checks passed. The three skipped cases on each Windows
target use POSIX process handling. The four guest builds passed application
diagnostics and reported the expected revision, version and architecture.
The emulated Linux x64 search approached the 30-second interface deadline.
These are individual request timings under concurrent load. Native Linux
x64 timing remains open.

## Complete images

The [first five layouts](README.md#initial-controls) and these eight passed
read, edit, discard, save and reopen for both containers. Each new control
used the default mapping. Both files and the complete saved image matched
the predicted bytes.

| Definition | Distinguishing feature of this control |
| --- | --- |
| `osb1sssd` | FM, ten 256-byte sectors, skew 2 |
| `kpii` | Zero-based IMD sector IDs and four reserved directory blocks |
| `morsddd` | Five 1,024-byte sectors per track and an import spanning two tracks |
| `22disk-hea1` | 96 directory slots and three reserved tracks |
| `22disk-mon1` | Explicit 16-sector translation table |
| `amp3` | 80 tracks with 1,024-byte sectors. The result belongs only to AMP3 |
| `sanyo-mbc1200` | Alternating sides, skew 3 and 4 KiB allocation blocks |
| `p112` | CP/M 3, alternating sides and a final block requiring a two-byte pointer |

The [control parameters](../../../fixtures/container-controls.json) specify
physical slots independently of the catalogue. The [test](../../../prototype/tests/container_evidence_check.py)
builds each `generated/` fixture in memory. The [digest register](../../../fixtures/diskdefs-container-checks.json)
binds complete-image results to the exact definition and test bytes. These
results leave historical verification and existing editing permissions unchanged.

## Damaged and shortened copies

The [damage tests](../../../prototype/tests/container_damage_check.py)
apply each change separately to the eight new layouts. Each RAW source
stays unchanged until an explicit save. Every IMD source stays unchanged.
The two double-sided cases are Sanyo and P112.

| Change | Observed result |
| --- | --- |
| RAW ends before the final allocated block | Reject this definition |
| RAW lacks the final physical sector of that block | Reject this definition |
| RAW ends partway through a sector | Reject this definition |
| RAW lacks one unused final sector | Fill the private copy with E5, discard and repeat the edit, save and reopen successfully |
| IMD file sector unavailable or marked with a read error (two tests) | Single-sided copies export the intact file and block preview and export of the affected one. Double-sided copies remain inspection-only |
| IMD file sector has a deleted data mark | Both files export correctly, read-only |
| IMD boot sector unavailable | Single-sided copies export both files and block boot export. Double-sided copies remain inspection-only |
| IMD directory sector unavailable | Physical inspection only |
| IMD compressed sector in free space has a read error | Single-sided copies export both files read-only. Double-sided copies remain inspection-only |
| IMD stream ends inside the last record | Reject the truncated stream |

For each decodable IMD, the inspector must report the original sector ID
and record code at the injected fault. Each recovery session must reject
editing, Save and Save As. The tests check file hashes and reserved bytes
where available. A deleted data mark here refers to an IMD record flag,
independent of the CP/M directory entry.

## Incorrect RAW exports prevented

With `kpii`, `p112`, `amp3` and `22disk-hea1`, the directory identified
a missing final allocation. The fallback shortened the assumed boot area
by the same amount. E5 filler before the real directory looked like unused
directory slots, so both filenames survived while both file offsets shifted.
Both exports returned filler, including the intact file.

Workbench now stops that guess when the native reader reports missing
allocated sectors. Independent recorded layouts and recovery checks remain
available. The tests check both the catalogue search and opening the
affected definition directly.

## Reproduction

Use the [target setup](README.md#raw-and-imd-save-checks) and set
`CPMWB_SIGM_DIR` to the folder containing the three SIG/M source images.
Run the following scripts in `prototype/tests` with the target Python runtime.

| Suite | Checks |
| --- | ---: |
| `container_evidence_check.py` | 26 |
| `container_damage_check.py` | 88 |
| `scoped_view_check.py`, `capture_recovery_check.py`, `broker_check.py` | 7 + 21 + 15 |
| `expanded_catalogue_check.py`, `catalogue_check.py`, `disk_format_broker_check.py` | 10 + 8 + 20 |
| `catalogue_workload_check.py` and unittest discovery for `sigm_exports_check.py` | 2 + 1 |
| [Qt interface checks](README.md#raw-and-imd-save-checks), excluding setup and cleanup | 2 |

The Ampro reference manifest was supplied from the merge and checked
separately in both guests. Debian's system Python compressed the finished
reports because the packaged runtime lacks gzip. The tests ran with the
target runtimes. The [message review](OPEN-EXPLANATIONS.md) covers how the
application explains the outcomes to users.
