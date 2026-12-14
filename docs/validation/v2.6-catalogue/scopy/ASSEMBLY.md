# SCopy research additions to the 661-entry master

14 December 2026

[Assembly index](assembly.csv) · [Input and result hashes](assembly.json) · [Original decisions](comparison.csv) · [Conversion tool](../../../../tools/assemble_scopy_master.py)

The appendix contains the 56 SCopy records classified as `unmatched` with
an empty `issues` field. These are provisional definitions. The prior 605
definitions and comments remain an exact byte prefix. The 80 other
unmatched rows retain their findings in the comparison. The 26 existing
aliases and all earlier verification and research decisions remain intact.

Workbench has 661 master definitions, including 487 provisional records,
22 image-verified records and 152 without recorded verification. It
continues to use the same 370 executable definitions. The 286 entries
held for research include 230 from the Kraemer import and 56 from SCopy.
Five other entries have unsupported directives. The picker also has a
boot-derived Amstrad option, giving 662 rows.

## Source and assumptions

Larry Kraemer supplied the German archive. The workbook identifies
`fritz` in its metadata. A surname and authorship remain unconfirmed.
The [comparison notes](README.md) document the workbook defaults.
For each entry the index identifies the worksheet row, original ID and
description, row fingerprint, master line, definition fingerprint and
possible peers. The `scopy-` prefix and lower-case ID distinguish the
Workbench identifier from the original spelling.

The importer reads the archived ODS and cross-checks the selected cells,
normalized primary fields and projected parameters against the saved
comparison. Workbench generated the cpmtools directives under a CP/M 2.2
compatibility assumption. The source descriptions and the recorded
geometry, density, head labels, per-side sector IDs and disk parameter
block remain in the comments. These fields describe the source's
proposed layout. They are not observations from an image.

- All 56 reservations use the worksheet's T suffix for side tracks.
  Eighteen records are single-sided and 38 alternate sides.
- The conversion uses a sequential step for 33 layouts and explicit
  zero-based software skew tables for 23. Hardware interleave remains
  separate. The native helper reproduced all 56 conditional RAW
  projections, including the directory allocation and extent factor.
- Six layouts start sector numbering at zero. VIDEO5 and VIDEO5A label
  both sides with head 0 and continue numbering at sector 18 on the
  second side. SIEMENS6 uses head 2 on its second side. The picker
  flags these address conventions for review.
- The research hold keeps each entry visible in All definitions while
  excluding it from automatic detection, directory trials, opening and
  writing. Loading the entire master as an executable catalogue is also
  rejected. No machine associations or image qualifications were added.

## Possible peers

Keep the source IDs separate pending evidence of equivalence. The
following groups share primary parameters and projected layouts.

| Source IDs | Count |
| --- | ---: |
| CONITEC, PROF80-4 | 2 |
| CONITEC2, PROF80-3, SCP-2 | 3 |
| PMS, SIEMENS2 | 2 |
| ROBOT-1, SCP-6 | 2 |
| VIDEO5, VIDEO5A | 2 |

## Reproduction

The local archive root is `_SUPPORT/diskdefs-sources` in the collection.
The importer reads the previous master from `2026-12-14-peers`, the
original ZIP under `2026-12-14-german/originals` and the comparison and
private research record from `2026-12-14-scopy`. The input hashes in
the manifest also identify the earlier 22DISK export and metadata used
by the comparison. The pre-import metadata including SCopy aliases is
preserved in `2026-12-14-scopy/diskdefs-provenance.json`.

Use a Python installation with ZIP deflate support and set
`CPMIMAGE_HELPER` to the native helper. The output directory must be new.

```sh
archives="$HOME/Downloads/cpm disks/_SUPPORT/diskdefs-sources"
snapshot="$archives/2026-12-14-scopy-import"
out="$(mktemp -d)/rebuild"
python3 tools/assemble_scopy_master.py --archives "$archives" --helper "$CPMIMAGE_HELPER" --output "$out"
cmp "$out/diskdefs-master" "$snapshot/result/diskdefs-master"
cmp "$out/assembly.csv" "$snapshot/assembly.csv"
cmp "$out/assembly.json" "$snapshot/assembly.json"
(cd "$snapshot" && shasum -a 256 -c SHA256SUMS)
python3 prototype/tests/scopy_check.py
python3 prototype/tests/kraemer_check.py
python3 prototype/tests/expanded_catalogue_check.py
```

The local snapshot preserves the pre-import master, the generated
master and provenance, the executable catalogue, the tool and the
assembly reports. Subsequent changes belong in the working master.
