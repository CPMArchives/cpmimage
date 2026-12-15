# Catalogue duplicate audit

14 December 2026 · [Source ledger for every repeated group](duplicate-audit.csv)

Removed one synthetic entry, `ibm-3740-alias`. The original prototype in
commit `754aa92` contains the exact cpmtools 2.23 catalogue followed by
this extra copy of `ibm-3740`. Neither the 2.23 nor the 2.24 source
catalogue contains the alias. It has no source or machine evidence.
The preview test in `08816c1` uses the pair to check changing interpretations.
It now loads a [private fixture](../../../prototype/tests/preview-alias.diskdefs).
The original reason for adding it was never documented.

## Audit snapshot before the four layout aliases

For the subsequent consolidation see the [layout review](LAYOUT-REVIEW.md).
The counts and hashes below describe the original audit snapshot.

The master and its tracked mirror contain 660 definitions. All 660 surviving
definition blocks are byte-identical to their pre-cleanup versions. The
runtime contains 369 executable entries. The other 291 comprise 286 research
holds and five unsupported entries. Verification counts are 22 image-verified,
487 provisional and 151 without recorded verification. No other entry showed
evidence of being a test artifact.

The [frozen RAW comparison](scopy/raw-groups.csv) still represents the
original 661-entry assembly. Excluding the retired ID leaves 622 comparable
entries in 500 groups. Of these, 423 occur once and 77 have multiple names.
Each RAW group in the ledger uses the original normalized parameter hash.
The 199 members of repeated groups break down as follows.

| Origin | IDs | Evidence checked |
| --- | ---: | --- |
| cpmtools | 43 | 41 identical identifiers and directive sequences from 2.23, plus korvet and korvet3 from 2.24 |
| 22DISK 1.44 | 68 | Source indices and matching directives in the archived consolidated catalogue |
| Kraemer 22DISK 1.45B | 65 | IDs and line references in the saved export |
| SCopy340 | 14 | DISKDEF row IDs and original cell fingerprints |
| BetterCP/M 1.2 | 5 | Identical identifiers and directives in the CPMSIM system distribution |
| Workbench collection | 4 | Three image-verified entries and one with related disk evidence |

The BetterCP/M distribution supplies both `bettercpm-default` and
`bettercpm-ccs-40ds`. The two names share parameters. Its six-entry
`images/diskdefs` has SHA-256
`5b196f680b37ee165fded17de6e5f931b398708da4e3015a81725d744ad0d235`.
The three SOL-20 observations for `compupro-ssdd-256` use a disk-specific
view. They support retaining the record without changing its verification status.

For the 38 exclusions, all seven upstream IDs matched cpmtools and all 31
Kraemer records had source IDs and lines. Comparing their directive tokens
against the full catalogue revealed two further pairs. The ledger hashes
the sorted directive rows as JSON, excluding comments, identifier and end
marker, retaining unsupported fields. ACN1 and ACN2 differ in recorded head
IDs (0/128 versus 128/129). ACN3 and ACN4 reverse those conventions.
Keep all four on research hold. This secondary check can find identical
directives but cannot establish every possible equivalence.

## Reproduction and checks

The [SCopy assembly](scopy/ASSEMBLY.md) and its archived source files remain
unchanged. To reproduce the cleanup from that snapshot, remove the alias
block and its following blank line, then update the two assembly comments
to describe their historical input counts. The [snapshot test helper](../../../prototype/tests/catalogue_snapshot.py)
reverses these edits in memory for the original hash and line checks.
The cleaned master has SHA-256
`41fbfc43c321151109109f26d1a58544a8c0e0466935189cffefb634f056b337`.

Regenerate the runtime and provenance with
`python3 tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER"`.
Run `python3 prototype/tests/scopy_review_check.py` to check group membership,
per-definition hashes and ledger coverage.

A private copy of the [SIGMV006 sample](../sigm-picker-regression/README.md)
returned only `ibm-3740` and `zen9` as reading candidates. Explicit IBM 3740
opening listed 20 files. The copy and original retained the recorded SHA-256.
