# RAW and IMD qualification on additional layouts and damaged copies

December 17, 2026 · Better Workbench 2.6 Preview · macOS ARM64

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

All 200 checks passed on macOS ARM64 with no skips. All 56 SIG/M exports
matched the references for volumes 001, 006 and 008. Volume 006 offered
only `ibm-3740`. Windows and Linux ARM64 and x64 qualification of this
expansion remains pending.
