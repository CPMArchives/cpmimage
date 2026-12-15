# The 20 uncertain matches and 48 RAW-only matches

December 14, 2026

The [decision ledger](matches.csv) follows the two remaining queues from
the [original comparison](comparison.csv). Three new aliases bring the
number of matched source IDs from 210 to 213. All 605 master definitions,
370 executable definitions and previous verification statuses remain
unchanged. Only source notes and aliases changed on 64 picker entries.

## Image requests

December 16 update. In correspondence shared by the maintainer, Larry
Kraemer identified himself as the author of the Allen-Bradley Advisor
definition contributed to 22DISK. He is looking for an original image.
ALL1 stays under review. The source's `SOFS 1` places the directory at byte
512 and the master’s `boottrk 1` places it at byte 4,096. Check both
locations and verify a file against known bytes when a sample arrives.

December 15 update. The [public P112 kit images](../../v2.6-historical-import.md#p112)
settled the directory question in the original request list below. The
2005 disks use four blocks. A physical capture would still help establish
head labels and interleave.

The [request list](image-requests.csv) groups the flags in the decision
ledger into six first choices and eight follow-ups. One example per row
is enough to begin. A shared layout can guide a test of another machine,
but verification stays with the tested definition and disk.

| First choice | What the sample could establish |
| --- | --- |
| ALL1, Allen-Bradley Advisor+ | A directory at 512 or 4096 bytes would distinguish a one-sector reservation from a full track. |
| P112, 1.44 MB SBC | A BIOS parameter block or a populated directory beyond entry 128 could distinguish the two-block mask from the four blocks needed for 256 entries. |
| AVA1, Avatar TC1 | Distinct data on side 1 and a known file can distinguish ascending from descending traversal. The existing image has identical tracks on side 1. |
| COLA, Columbia Commander 964 | Original sector addresses could establish continuous numbering across the heads. Check byte complementation and capacity separately. |
| HCL1, JCI1, MC1 or NDR1 | A system disk could settle the 389 versus 390 block limit for an example of this shared layout. |
| COI1, DOM1 or ESP1 | Inspect the repeated head label, EAGLE traversal and 393 versus 392 block counts. |

Prefer original IMD or TD0 captures with system tracks and any address maps
intact. RAW can help locate a directory or a disk parameter block (DPB).
It cannot by itself establish original head labels, rate or physical
interleave. A file known to cross the head boundary is particularly useful
when choosing traversal order. A partly filled disk may leave the final
allocation limit uncertain.

## The 20 uncertain matches

| IDs | Decision |
| --- | --- |
| JET1, JET2 | Link to `22disk-cal1` and `22disk-jet2` respectively. The explicit `sides = alt` agrees with ORDER SIDES and both named primary records and RAW layouts match. The secondary cylinder counts still need care. |
| TRSE | Link to `22disk-haz2`, which preserves the historical TRSE record and SEE COM8 reference. The uniform layout reserves 16384 bytes. Keep the separate 11520-byte prefix of bare `trse`. |
| CDC1, EAG2 | Matching captured parameters support these particular readings. Keep the evidence scoped to the images. |
| CRO1, CRO2, CRO3, CRO6, CRO7, NEC9, OLI1 | Both catalogues agree on the fields. Confirm how SKIP interacts with the initial track and CP/M reservation. |
| BIG3, BIG4 | Both exports say ED and list 500 kbps in FlashFloppy. Keep the recorded head labels 0 and 18 distinct. |
| ALL1, TRSF | Resolve the initial reservation. TRSF also has a one-block capacity discrepancy. |
| TRSQ, TRSU | The matching bare codes refer to single-sided layouts. Investigate `trsp` and `trst` for the two-sided variants. |
| P110, P112 | P110 matches the RAW layout of `p112-old` without a complete physical comparison. P112 has a directory allocation discrepancy. |

## The 48 RAW-only matches

The [84 candidate pairs](raw-pairs.csv) compare each candidate with the
available 22DISK records in the frozen master. None establishes a new
physical alias. The first unresolved issue for 36 records is the allocation
limit. Eight have physical layout or transform questions, two lack complete
evidence and two differ only in whether formatting interleave is specified.
The latter pair is NEC6 versus INS1 and SOR2 versus NEC3. Matching filesystem
skew does not determine formatting interleave.

Six older SEE references also agree on the primary, cpmtools, LibDsk and
FlashFloppy fields within Larry's file. The ledger groups DOM1 and ESP1
with COI1, FG1 with MIC7, and JCI1, MC1 and NDR1 with HCL1 for research.
These groups have no confirmed master counterpart. DEC2 has a 256-byte
FlashFloppy setting against 512-byte sectors in the other sections.
ACT3 has a mismatched secondary heading and AMI2 has a malformed one.
IMSB lacks the primary layout. Keep those source discrepancies visible.

## Evidence and limits

The [image ledger](match-images.csv) covers 41 relevant disk sets. It
records hashes for TD0, IMD and RAW, refers to 36 saved verification
records and one Eagle recovery report, and marks four inventory-only
sets. A candidate's associated image can help exclude a layout without
establishing a machine association. No new extractions or writes were
needed. Probe offsets are decimal, zero-based positions in the stored RAW.
A DPB occurrence alone does not identify the active disk format.

- CDC1's DSM 607 occurs in both CDC captures. The older conversion gives
  608. The diagnostic disk matches the saved ALT boot. The system disk
  lacks sector 11 on cylinder 30, head 1.
- The [Eagle recovery](../../v2.4-recognition/eagle-reading-layouts-2026-12-05.json)
  supports the side-major reading of 62 ordinary files. The boot alone
  fits both directions on head 1. The DPB starts at 13483 in stored RAW
  and 8363 in side-major order. Directory slot 2 remains unresolved.
- The Avatar boot hash excludes alternating sides for this capture.
  OUTOUT and OUTBACK produce identical bytes on its uniform second side.
  Keep the result scoped to this disk.
- Thirteen DEC candidates contain a DSM 194 DPB. DEC2 specifies 195.
  The RML image contains DSM 73 versus 74 in RML1 and has repeated IDs.
- The [Bondwell reading](../../v2.4-bondwell/README.md) uses a 64-entry
  directory. BON2 specifies 128. The existing Cromemco CDOS conversions
  have 16-sector data tracks, unlike the 10-sector CRO7 sought here.

## Reproduction

The [review tool](../../../../tools/review_kraemer_matches.py) reads the
archived 1.44 conversion, 1.45B source, post-peer master and comparison
by SHA-256. The [picker metadata](../../../../fixtures/diskdefs-kraemer-matches.json)
is bound to individual definition revisions. Original inputs and earlier
reports stay intact. Run from the repository root with the saved collection.

```sh
out="$(mktemp -d)/review"
python3 tools/review_kraemer_matches.py --collection "$HOME/Downloads/cpm disks" \
  --helper "$CPMIMAGE_HELPER" --output "$out"
for report in matches.csv raw-pairs.csv match-images.csv image-requests.csv
do
  cmp "$out/$report" "docs/validation/v2.6-catalogue/kraemer/$report"
done
cmp "$out/diskdefs-kraemer-matches.json" fixtures/diskdefs-kraemer-matches.json
python3 prototype/tests/kraemer_check.py
python3 prototype/tests/expanded_catalogue_check.py
```

The focused macOS picker check covers JET1 search and the side-order
explanation. Five-platform qualification of the expanded metadata remains open.
