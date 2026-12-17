# Review of the 69 Kraemer conflicts

December 14, 2026

The [decision table](conflicts.csv) covers every source ID marked as a
conflict in the [original comparison](comparison.csv). It distinguishes the
entry that triggered the flag from any entry supported by the evidence.
Five IDs gained exact links, bringing the original 205 matched IDs to 210.
The ten aliases within the [provisional import](PEERS.md) are a separate group.

| Decision | IDs | Workbench treatment |
| --- | ---: | --- |
| Exact link | 5 | Add searchable aliases to existing definitions. |
| Retain master projection | 44 | Keep the master's interpretation of the primary 22DISK record. Document the discrepancy with the generated cpmtools text. |
| Retain image correction | 1 | Preserve the Z-100 correction supported by the saved image. |
| Identifier collision | 13 | Keep the TRS-80 identifiers distinct. Eleven have an alternative RAW match that still needs physical evidence. |
| Separate layout | 6 | Keep ALS1, ATR3, MUL1, NCR1, OTR1 and SPE2 separate from the flagged counterparts. |

Only alias and source notes changed, across 71 entries. The 605 master
definitions, 370 executable definitions, image associations and verification
statuses remain unchanged. A catalogue match confers no write qualification.

## What the five links mean

Each target agrees on the primary physical and disk parameter block (DPB)
fields and the native helper's RAW interpretation. The original source check
must also be clear. LibDsk and FlashFloppy export warnings remain separate.

| Search | Workbench definition | Reason |
| --- | --- | --- |
| `22disk-DIC1` | `22disk-dic1` | Dictaphone 6000 with 128 directory entries and three reserved tracks. |
| `22disk-DIC2` | `22disk-dic2` | Same description, 320 entries and six reserved tracks. |
| `22disk-TRS5` | `22disk-com8` | The older SEE reference identifies COM8. HAZ2 shares the parameters. Bare `trs5` retains the mixed 11,520-byte prefix. |
| `22disk-TRSI` | `22disk-trs9` | Single-sided Montezuma 170K. Bare `trsi` describes a double-sided system disk. |
| `22disk-TRSO` | `22disk-trsd` | Montezuma 800K data disk. Bare `trso` describes a 190K system disk. |

For 43 of the 44 retained projections the older 1.44 conversion also
contains matching primary fields under the same ID. ZENI matches the
parameters of `22disk-zen3`. Disagreements include extent packing, directory
allocation, skew and reserved space. CLX2 and OSB7 illustrate why matching
directory offsets alone cannot establish equivalence. Combining the sides
changes the sector order and extends each exported layout beyond its
nominal capacity.

## Image evidence

The [image ledger](conflict-images.csv) records hashes for 25 TD0 images
and their RAW conversions. Twenty local verification records and three
[saved qualification results](../../v2.4-candidates/qualification.json)
cover 687 previously checked files. The review reused those results.
`kii-6085` and `monte-22` have inventory evidence only.

The targeted probes search for complete 15-byte DPBs. Offsets are decimal,
zero-based positions in the associated RAW file and point to the start of
the block. A matching sequence can be part of a table of supported disks.

- ZEN8 has an EXM of 1 in Larry's source. The DPBs at 13 and 104017 in
  `z100cpm` contain EXM 0. Keep the existing `logicalextents 1` correction.
- KAY1 reserves four directory blocks with mask F000. The generated export
  reserves two. The DPBs in `kii-ssdd` at 90439 and `kpii-old` at 189767
  support four.
- `monte-22` under `trsg` contains TRSI parameters, first at 5825.
  Keep the association unchanged pending independent file evidence.

Prioritize samples that distinguish the 13 reused identifiers and six
separate layouts. The two SPE2 records in the earlier conversion describe
Spectravideo at index 378 and Sperry at 379. The latter matches SPE3 in
Larry's source. Check the initial SKIP track for CRO4 and SAN5. Keep the
IBX2, OLI6, TEL4 and ZOR1 capture adjustments local to their tested views.

## Reproduce the review

Run from the repository root with the saved collection and native helper.
The [review tool](../../../../tools/review_kraemer_conflicts.py) checks the
original Kraemer file, older conversion, comparison and post-peer master
against their recorded hashes. It writes a new directory. The catalogue
builder applies the [review notes](../../../../fixtures/diskdefs-kraemer-review.json)
only to matching definition revisions. The historical alias ledger remains intact.

```sh
out="$(mktemp -d)/review"
python3 tools/review_kraemer_conflicts.py --collection "$HOME/Downloads/cpm disks" \
  --helper "$CPMIMAGE_HELPER" --output "$out"
reports=docs/validation/v2.6-catalogue/kraemer
cmp "$out/conflicts.csv" "$reports/conflicts.csv"
cmp "$out/conflict-images.csv" "$reports/conflict-images.csv"
cmp "$out/diskdefs-kraemer-review.json" fixtures/diskdefs-kraemer-review.json
python3 prototype/tests/kraemer_check.py
python3 prototype/tests/expanded_catalogue_check.py
```

The picker check `expandedCatalogueExplainsStatusAndWithholdsResearchTrials`
exercises the TRSI lookup and its explanation. It passed on all five targets
in the [expanded catalogue qualification](../five-target.md).
