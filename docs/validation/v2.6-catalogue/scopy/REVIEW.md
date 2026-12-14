# Reviewing the 80 unmatched SCopy exceptions

14 December 2026 · [Record-by-record findings](review.csv) · [Eight requests for Larry](larry-shortlist.csv) · [All evidence requests](image-requests.csv)

The 80 rows are the unmatched records with findings in the [original comparison](comparison.csv).
The [56 earlier additions](ASSEMBLY.md) account for the other unmatched rows.
All 80 stay outside the master. The review preserves each worksheet row number, fingerprint,
original findings and declared allocation limit. No disk image was qualified or linked.

## Counting layouts

The original assembly had **661 named definitions**. The [later duplicate audit](../DUPLICATES.md) removed one test entry and retained all 500 parameter sets. Of these, 22 have recorded image verification,
487 are provisional and 152 lack recorded verification. Executability is a separate
property. Workbench can run 370 of the definitions.

The [RAW groups](raw-groups.csv) compare 623 definitions on the complete normalized
output of the existing comparison helper. There are **500 parameter sets**. Of these,
423 occur once and 77 occur under two or more names. For example, `ibm-3740`,
`zen9` and `ibm-3740-alias` agree. Within the 370 executable entries, 368 compare
successfully and produce 292 parameter sets. The 38 exclusions in the full master
include 36 definitions with unrecognized directives and two exceeding the comparison
limit of 256 sectors per track. A blank hash leaves the entry unclassified.

Each hash covers track count, sector count and size, expanded skew table, offset, boot
reservation, allocation and directory parameters, OS flags and LibDsk preset. Grouping
preserves the preset and does not infer missing physical details. For example, the same
logical bytes can come from different head labels or side traversals. Different parameter
sets can also reflect competing guesses about one disk. Neither the group count nor the
entry count establishes how many distinct formats existed. RAW, IMD and TD0 describe
ways of storing disk data and do not add a format for each representation.

## What the worksheet settles

The DISKDEF row 4 comments explain the following conventions. These checks overlap.

- EAGLE means OUTOUT for 24 records. CYLINDERS means OUTBACK for four. Both start
  with side zero. On side one, OUTOUT runs upwards and OUTBACK runs downwards.
  ELTRON2, MAYON-RS, P2-RS and P2-RS2 reserve an entire first side plus two tracks.
  Their directory would start at cylinder 2 on the second side under OUTOUT.
- INV means byte complementation in five records. Check it against original bytes
  because some conversions may have applied it already.
- AL0 and AL1 can reserve blocks beyond the minimum directory. All six flagged masks
  are contiguous, cover the directory and agree with the worksheet's reserved and net
  sizes. Preserve COSTEC, DOLCH, RC-750, SYSTEK4, SYSTEK5 and TAYLOR-2 as written.
  These calculated columns check internal consistency only.
- CANON and PROF80-6 put odd IDs first on side zero and even IDs first on side one.
  Applying those lists per side and using identity filesystem skew gives a complete
  map. The Canon test definitions disagree on other parameters. Kraemer ECH1 agrees
  with PROF80-6 except for the second side list.
- Each of the eight WRAP pairs covers exactly IDs 1 through twice the sectors per
  side, without collisions. The worksheet omits the WRAP traversal rule. Keep the
  lists intact pending a BIOS translation table or a capture with known file bytes.
  The offset of 1 for Philips P2500/1 also needs recorded cylinder IDs.

### Allocation limits

Available whole blocks are the floor of the bytes remaining after OFFS divided by
the block size. A T suffix counts side tracks. Bare values count physical sectors.
The declared block count is DSM plus one, including reserved directory blocks.

| Finding | Rows | Decision |
| --- | ---: | --- |
| Whole blocks agree | 36 | Retain the limit and examine physical and OS conventions separately |
| One fewer block than fits | 28 | Preserve DSM pending evidence of last-block use |
| Stops at 256 blocks | 9 | Compatible with byte-sized block numbers and the given EXM. Check the actual BIOS limit |
| Other unused space | 4 | COSTEC, RC-750, SYSTEK4 and TAYLOR-2 also have extra reservations. Keep both values pending evidence |
| Exceeds available space | 2 | TEXASS and TRS-M3 need corrected capacity, geometry or reservation evidence |
| Extent packing conflict | 1 | SANCO2 needs a consistent block size, extent mask and DSM |

The structural test checked 28 maps against a temporary CP/M 2.2 projection with the
native helper. It checked 44 additional maps for sector order and byte polarity alone.
The remaining eight received the WRAP coverage check. A successful projection tests
representability only. Recorded IDs, media mode, system tracks, OS version and actual
file contents require independent evidence. In particular DOLCH names MP/M II,
COSTEC, ELAB-2 and KOCH name CP/M 3, EUROCOM4 names TurboDOS and TYCOM names CP/M-86.

## First samples to request

One original system disk for any of the [eight specific variants](larry-shortlist.csv)
would help. Prefer IMD or TD0 with both sides and original IDs intact. A complete RAW
image with its conversion order documented can help with filesystem questions.
Include a BIOS listing or disk parameter block (DPB) and a known file or checksum
if available. A directory listing alone cannot establish the highest usable block.

| SCopy ID | Evidence and test |
| --- | --- |
| PC8000 | Oettle&Reichler.txt lines 3–14 and 180–195 give DSM 194 for OR01 and drive 1. This fits 195 blocks. SCopy gives 193 and OR1 gives 189. Seek the Robert_99 Format 1 disk before treating the records as equivalent. |
| JK82 | DISK-MANAGER 026 gives DSM 394, filling 395 blocks. Its translation table matches the combined side sequences. SCopy gives 393. Check the drive size and DPB. |
| SANCO2 | A 257th 1 KiB block conflicts with byte pointers and the stated extent packing. DSM 255 is a possible limit. Check the BIOS before selecting it. |
| TEXASS | Claims 156 KiB with 152 KiB available. One reserved track would fit 156. With two tracks, DSM 151 matches DS2069 parameters. P2 and DISK-MANAGER 005 have only 64 directory entries versus 256 here. |
| TRS-M3 | Three reserved tracks leave 166.5 KiB. DSM 165 would allow 166 whole blocks. Check for a different system area before changing DSM. |
| SHARP2 | DISK-MANAGER 066 has a similar odd/even sequence with changing density and DSM 194 versus 193. Check for recorded heads 16 and 17. |
| CANON | DISK-MANAGER 013 lists nine sectors with a 16-value combined table. CAN1's four tracks imply 16384 bytes versus the supplied offset of 18432. Locate the actual directory and check both side sequences. |
| PROF80-6 | A second-side file or translation table distinguishes the SCopy order from ECH1. |

The remaining queue includes 48 follow-up image leads and 24 cases where a BIOS DPB
or format listing is the best first request. A known file reaching a disputed block
can rule out a smaller limit. An unused final block cannot establish that limit.

## Reproduce the review

Use the archived SCopy comparison, German originals and 661-entry assembly snapshot.
The [review tool](../../../../tools/review_scopy_exceptions.py) checks their hashes and
uses the same native geometry comparison as the earlier work. The evidence notes are
manual readings of the pinned sources. The output directory must be new.

```sh
python3 tools/review_scopy_exceptions.py \
  --archives "$HOME/Downloads/cpm disks/_SUPPORT/diskdefs-sources" \
  --helper "$CPMIMAGE_HELPER" --output /tmp/scopy-exceptions
python3 prototype/tests/scopy_review_check.py
```
