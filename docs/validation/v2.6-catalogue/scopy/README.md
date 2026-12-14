# SCopy340 and the Workbench master

14 December 2026

[All 313 decisions](comparison.csv) · [94 conflicts and open comparisons](investigate.csv) · [Master candidates](candidates.csv) · [Kraemer cross-check](kraemer.csv)

The [review of 80 remaining unmatched records](REVIEW.md) includes a RAW layout count
and a [shortlist of eight sample requests](larry-shortlist.csv).

The [subsequent assembly](ASSEMBLY.md) added 56 provisional research
definitions and brought the master to 661. The comparison below records
the decisions against the original 605-entry snapshot.

| Decision | SCopy IDs | Treatment |
| --- | ---: | --- |
| Merged | 26 | Searchable layout aliases on 20 existing definitions |
| Conflict | 72 | A likely counterpart disagrees on at least one field |
| Review | 22 | A lead remains incomplete or requires interpretation |
| RAW only | 57 | The projected filesystem parameters match, with insufficient physical evidence |
| Unmatched | 136 | No established counterpart under these tests |

The 605 definitions and 370 executable layouts remain byte-identical.
The [alias and review ledger](../../../../fixtures/diskdefs-scopy.json)
adds metadata to 88 entries. Searching for `scopy-IBM3740` or `scopy-SYSTEK1`
finds `ibm-3740`. Both cite their own worksheet rows. An alias identifies
a layout. It grants no machine association, verification or write access.
The builder ignores links and review notes after a target revision changes.

Of the 136 unmatched records, 56 passed the source consistency checks and
80 have findings. All are provisional research. SCopy supplies spreadsheet
fields without native cpmtools blocks. The local research file preserves
those fields and conditional projections separately from the executable
catalogue. Counts refer to source IDs. Different names can share parameters.

## What the disagreements mean

- **Xerox 16/8, row 314.** SCopy and XER7 agree on OUTBACK, heads 240 and
  242 and sector IDs 1–9. The allocation limits are 175 and 163 blocks
  respectively. The hardware interleaves are 1:1 and 2:1. Look for a BIOS
  disk parameter block and a capture preserving the recorded sector order.
- **Bondwell 14, row 28.** The 128 entries in SCopy and BON2 differ from
  the 64 in `bw14`. SCopy and BON2 disagree on hardware interleave.
  The matching RAW projection on single-sided BON3 cannot resolve this.
- **NDR, row 140.** MC-FLO2 agrees with MC1 and NDR1 on 389 blocks.
  Uniform geometry permits 390. The partial `nkcmini` match requires
  dropping its LibDsk preset. Keep the allocation limit open.
- **Robotron, rows 241, 242, 249 and 252.** Compare the directory location
  on system disks. SCopy reserves 20 versus 10 sectors for the 780K
  candidates and 64 versus 32 for the 624K candidates.
- **EXIDY2, row 84.** The first side repeats sector 2. Its sequence
  cannot yield a permutation. The original value is preserved.

A conflict is a lead for investigation. Both sources can describe real
variants. The picker flags 67 source IDs against 69 master entries. Five
more IDs (DEC, NEC8000, NEC8800, PEOPLE and SHARP) have differences only
against Kraemer records outside their established physical links. Those
differences stay in the report. They do not mark unrelated definitions
as conflicting.

## Sources and comparison

Larry Kraemer supplied `german_formatdefinitionen.zip`. He tentatively
credited Fritz. Workbook metadata says `fritz`. Attribution to Fritz
Chwolka remains unconfirmed. The archived ODS and XLS copies agree in
columns A–AB after normalization in the intake. The PDF was counted
by label only. The three representations count once. The separate
DISK-MANAGER list and loose files are outside this comparison.

The [comparator](../../../../tools/reconcile_scopy.py) checks the original
ZIP and ODS hashes before reading DISKDEF rows 6–318, each tagged SCopy340.
The comparison records a SHA-256 per row over the UTF-8 JSON list of
trimmed display strings in columns A–AH. The ledger pins the archive,
workbook, [prior master](../kraemer/PEERS.md), Kraemer export and
[prior provenance](../kraemer/MATCHES.md). The original bytes remain in
the local source archives.

- Row 4 annotations define default heads 0 and 1, implicit ascending
  IDs starting at 1, and separate software sector sequences. Blank
  hardware skew means 1:1. The local 22DISK manual, version 1.40,
  page 15, lines 1114–1115 in `22DSK144/22DISK.DOC`, gives the same
  default. Its SHA-256 is
  `25f3d2ba34069f956ad6dd68fc8ae19f1680f7417920c472bdd500e4b1186a42`.
- A T suffix counts side tracks. Bare offsets count sectors, including
  ICL-1 (36), MEMOTECH (26) and TYCOM (42). Both compare in sectors
  against 22DISK OFS or SOFS. Byte offsets remain separate.
- Physical equality requires cylinder and head counts, encoding, rate,
  traversal, interleave, ordered IDs and head labels, transforms, reservation
  and disk parameter block fields. Explicit media diameter differences
  withhold that target. Single-sided traversal has only one order.
  WRAP, special system tracks, track ID offsets, inversion, nonstandard
  traversal and ambiguous OS variants require review. SCopy peers are
  numeric leads only. Each retains its own origin and decision.
- A conditional CP/M 2.2 projection compares block size, directory
  allocation, extent packing, offset, reservation, OS flags, LibDsk
  preset and both sides' normalized sector permutations with native
  helper output. It assumes a uniform track stream in logical order.
  It cannot establish physical order or actual on-disk OS version.
  300 rows allowed this projection. 151 had at least one RAW match and
  47 had at least one primary match. These sets overlap.
- Of 605 master entries, 431 had a linked primary record and 567 produced
  a native geometry. For 35 of the other 38 the tool also reports a partial
  comparison omitting unsupported directives. The report lists what was
  omitted. Partial results cannot qualify for aliases.
- Manually selected machine and media leads can veto a link. They cannot
  establish it. Similar identifiers can refer to different machines, such
  as SCopy NCR2 and 22DISK NCR2. A one-field lead counts a side record as
  one field. The candidate report breaks out its head and sector sequence.
  Blank difference cells mean equality for that comparison. An unavailable
  comparison is marked explicitly. Values run from the reference to SCopy.

## Reproduction

Use a standard Python with ZIP deflate support, the Workbench helper and
the existing dated archives under the collection's `_SUPPORT/diskdefs-sources`.
Use a fresh output directory. The optional `--local-research` flag also
writes private `research.json` containing normalized cells and projections
for all 313 rows. Keep it alongside the originals.

```sh
out=$(mktemp -d)
python3 tools/reconcile_scopy.py --archives "$archives" --helper "$CPMIMAGE_HELPER" --output "$out"
for f in comparison candidates kraemer investigate; do
  cmp "$out/$f.csv" "docs/validation/v2.6-catalogue/scopy/$f.csv"
done
cmp "$out/diskdefs-scopy.json" fixtures/diskdefs-scopy.json
python3 prototype/tests/scopy_check.py
python3 prototype/tests/kraemer_check.py
python3 prototype/tests/expanded_catalogue_check.py
```

The picker check is `expandedCatalogueExplainsStatusAndWithholdsResearchTrials`.
It covers the IBM alias and continued restrictions on held research entries.
