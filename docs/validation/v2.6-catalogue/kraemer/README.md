# Workbench and Larry Kraemer’s 22DISK 1.45B catalogue

December 14, 2026 · macOS Preview

The [review of the remaining 68 IDs](MATCHES.md) adds three exact links,
bringing the total to 213 matched source IDs. The [image requests](image-requests.csv)
identify specific samples that could settle open questions.

The [peer review](PEERS.md) maps the 27 possible duplicates to 17 research
definitions and records the reasons for keeping six comparisons open.
The master now contains 605 definitions. The [conflict review](CONFLICTS.md)
accounts for all 69 flags and adds five exact links to the original 205
matched source IDs. The [decisions](conflicts.csv) preserve the original comparison.

[How the master was assembled](ASSEMBLY.md) traces the initial 615 entries to the
saved inputs. The figures below describe the **pre-import comparison**.

[Comparison by source ID](comparison.csv) covers all 582 named records.
[Workbench index](master.csv) covers the original 375 definitions, including the five research-only entries.
[Investigation queue](investigate.csv) shows the fields and both values, with Workbench on the left.

| Decision | Source records | Treatment |
| --- | ---: | --- |
| Merged | 205 | Searchable source aliases on existing definitions |
| Conflict | 69 | At least one measured difference for a likely counterpart |
| Review | 20 | Related entries lacking sufficient evidence for a merge |
| RAW only | 48 | Same filesystem parameters without a confirmed physical match |
| Unmatched | 240 | Appended as provisional research after comparison |

The 205 matches add 209 source links to 155 existing entries. Four records
each match two existing entries. The picker searches these as 22disk- plus
the source ID. Searching for `22disk-A1` finds `ibm-3740`. No identifier
was removed. No active directive, machine association or verification status
changed. The catalogue builder joins the [alias ledger](../../../../fixtures/diskdefs-kraemer.json)
by definition hash. A changed definition loses its aliases and review notes
until compared again. The pre-import master is preserved in the local source archive.

## What the comparison checks

The supplied file is dated December 13. Its 580 BEGIN and two SYSTEM headings
contain 583 cpmtools blocks. HEA4 also contains an annotated H8D draft.
The draft asks about a directory size of 32 versus 64 and lacks the sector
base specified by HEA4. It remains separate from the comparison of the 582
named records. Eight headings lack complete primary parameters.

The comparison expands scalar skew into the actual cpmtools slot sequence,
including the collision rule. It compares that sequence with explicit tables,
along with track units, size, offset, reservation, directory allocation,
extent packing, OS flags and LibDsk presets reported by the native helper.
Unsupported directives are review findings. The comparator separates the
source's physical extensions before comparing RAW parameters. A sector
base must agree with each recorded side to qualify.

Each primary match also requires matching cylinder and side counts, sector
IDs in order, head labels, encoding, rate class, traversal, formatting
interleave and DPB fields. Single-sided SIDES and unspecified traversal
are equivalent. SKIP, complement, uncertain capacity or unresolved ordering
prevent automatic merging. Source ID, normalized description and selected
machine/media descriptions locate possible conflicts. Model similarity alone
cannot establish equivalence. Unmatched entries may include further aliases.

LibDsk and FlashFloppy projections have separate warnings. In 394 records
at least one generated cylinder count differs from the primary count.
These fields never override the primary geometry. The merge covers the
primary parameters and cpmtools interpretation only. It does not install
the secondary exports.

## Priorities for investigation

The original queue contained 69 conflicts and 20 review records, plus two additional
comparisons for TEL1 and XER3. Both match an existing 22DISK definition and
differ from a related mixed-prefix capture. Keep those capture-specific
offsets local to the images.

- ADV1 has an extent factor of one in the master and two in the generated
  cpmtools definition. Check a multi-extent file against a known original.
- SPE2 illustrates an ID collision. The older Sperry record matches SPE3
  in the new file. The new SPE2 describes Spectravideo.
- For [XER7](../../v2.6-outback/historical.md), resolve the 163 versus 175
  allocation blocks before enabling writes. The primary 40 cylinders and
  two sides correspond to 80 tracks. Both secondary projections say 80 cylinders.
- Ask for original images with independent file references for COLA and COLB
  (COLUMBIA) and ARC2 (EVEN-ODD). These are useful tests of recorded addresses.

## Reproduction

Use the supplied local source and the same native helper used by the bundle.
The [comparison tool](../../../../tools/compare_kraemer_catalogue.py) reads
the frozen 375-entry master. The ledger records both input hashes. The source file is
not bundled. The CSV files contain the comparison results.

```sh
inputs="$HOME/Downloads/cpm disks/_SUPPORT/diskdefs-sources/2026-12-14-kraemer/originals"
python3 tools/compare_kraemer_catalogue.py "$inputs/LKREGCPM2017145-exp-comp.txt" \
  --master "$inputs/diskdefs-master" \
  --helper "$CPMIMAGE_HELPER" --output docs/validation/v2.6-catalogue/kraemer \
  --ledger fixtures/diskdefs-kraemer.json
python3 tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER"
python3 prototype/tests/kraemer_check.py
python3 prototype/tests/expanded_catalogue_check.py
```

The macOS picker test covers the A1 alias and refusal of unsupported research
entries. The catalogue tests check regeneration, revision binding, native
acceptance, coverage of both inputs and the separation of review findings.
Read/write qualification is tracked independently for each container.
