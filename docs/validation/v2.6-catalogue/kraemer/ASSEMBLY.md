# How Workbench assembled the 615-entry master

December 14, 2026

[Assembly index](assembly.csv) has one row per master definition. Look up
the Workbench identifier to find the original filename, one-based line,
source IDs, earlier matches, review findings and a SHA-256 fingerprint of
the resulting definition. For example, `22disk-xer7` comes from Larry
Kraemer’s XER7 heading on line 25188. For aliases such as A1, look up the
source ID in [the original comparison](comparison.csv) to find the existing
Workbench definition. [The investigation queue](investigate.csv) records
the disagreements and [the original index](master.csv) maps the other way.

## Saved inputs

The local archive is `_SUPPORT/diskdefs-sources/2026-12-14-kraemer/`.
Its `originals/` directory preserves all seven files below byte for byte.
[The assembly manifest](assembly.json) identifies each by SHA-256. The
`result/` directory holds the assembled snapshot and the corresponding
Workbench metadata. The working master remains `_SUPPORT/diskdefs-master`.
The archive also contains `SHA256SUMS` for checking all saved files.
The original attachment stays local with its notices intact.

| File in originals | Role |
| --- | --- |
| diskdefs-master | Workbench’s 375-entry master immediately before this import, also tracked at commit `7686e41` |
| LKREGCPM2017145-exp-comp.txt | Larry Kraemer’s 22DISK 1.45B export, revised December 13, 2026 |
| diskdefs-consolidated | Earlier 341-entry consolidation |
| diskdefs-2.24 | The local cpmtools 2.24 file whose identifiers match 147 consolidated entries |
| diskdefs.cpmtools | Earlier cpmtools file containing the restored vt180 entry |
| diskdefs.22disk | Earlier 22DISK conversion, including its source fingerprint and disabled candidates |
| diskdefs-merge-report.txt | Historical consolidation counts, aliases, unresolved matches and corrections |

## How the original 375 were traced

The earlier consolidation retained 147 upstream entries, restored `vt180`
and added 193 entries from the older 22DISK conversion. Its 254 active
source IDs include 61 aliases. The conversion also preserved 229 disabled
candidates. The historical merge report records how the missing `end`
after `trsi` was handled. All 341 consolidated identifiers survived.
The active directives for `td143ssdd8` and `zen8` differ from that snapshot.

The other 34 are later Workbench additions. Their original blocks, comments
and recorded associations remain intact. Where those records give no earlier
source, the index stops at the Workbench master. Earlier matches compare
identifier and ordered directive tokens, ignoring comments and spacing.
They describe the available evidence and cannot establish authorship.
The runtime cpmtools 2.23 index independently checks which identifiers
also occur in that pinned distribution.

## How 375 became 615

Workbench compared Larry’s 582 named records to the **pre-import** master.
The original 375 blocks and their surrounding comments remain an exact byte
prefix of the result. Workbench retained the 205 equivalent records as
searchable aliases. The 69 conflicts, 20 review records and 48 RAW-only
matches remain in the comparison without changing existing definitions.

The importer appended only the 240 unmatched records, in attachment order.
Each uses the prefix `22disk-` and the lower-case source ID. The original
cpmtools body follows new comments identifying the source, description,
physical parameters, disk parameter block and findings. Line endings in
the imported text use LF. Primary numbers are recorded in decimal. The
source line refers to the BEGIN or SYSTEM heading. HEA4’s extra H8D draft
remains in the attachment. Seven of the additions lack complete primary
parameters. The importer never substitutes values from the secondary exports.

| Overlapping findings among the 240 additions | Records |
| --- | ---: |
| Primary comparison or layout review | 227 |
| Unsupported editor directives (secbase, sides or datarate) | 31 |
| Secondary LibDsk or FlashFloppy cylinder warnings | 188 |
| Possible peers in 11 groups | 27 |

Peers share complete parsed primary parameters and the same ordered
cpmtools directives. Single-sided SIDES and unspecified traversal compare
equally. Keep these source IDs separate pending review. A blank findings
column means that particular check raised no issue.

All 240 entries carry a provisional research marker. Workbench displays
their sources and findings while withholding them from automatic detection
and directory trials. The executable catalogue retains its previous 370
definitions. No verification, machine association or write qualification
was added. The research master is for review. Use the generated catalogue
in Workbench.

## Reproduce this snapshot

From the repository root, use the project Python runtime and a new output
directory. The importer checks the seven original hashes and the historical
comparison hash before generating the master and both assembly reports.

```sh
archive="$HOME/Downloads/cpm disks/_SUPPORT/diskdefs-sources/2026-12-14-kraemer"
(cd "$archive" && shasum -a 256 -c SHA256SUMS)
out="$(mktemp -d)/rebuild"
python3 tools/assemble_kraemer_master.py "$archive/originals" "$out"
cmp "$out/diskdefs-master" "$archive/result/diskdefs-master"
cmp "$out/assembly.csv" "$archive/assembly.csv"
cmp "$out/assembly.json" "$archive/assembly.json"
```

Use the archived inputs for this historical reconstruction. Future discoveries
belong in the working master and the association ledger. Keep the saved
snapshot and its comparison unchanged.
