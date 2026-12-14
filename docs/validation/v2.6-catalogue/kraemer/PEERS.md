# Review of the 11 provisional duplicate groups

December 14, 2026

The [27 source records](peers.csv) now occupy 17 provisional definitions.
Ten IDs became searchable aliases on eight definitions. Nine records
remain separate. This reduces the [615-entry snapshot](ASSEMBLY.md) to
605 definitions and preserves all 240 imported source IDs.

## What justified a shared definition

Every group already agreed on the parsed 22DISK primary parameters and the
ordered cpmtools directives. For this review, Workbench also required an
explicit SEE link in the older conversion, matching older physical parameters
for both IDs, identical current LibDsk and FlashFloppy settings, and matching
review findings. The comparison ignores descriptions, section identifiers,
comments and surrounding whitespace. It preserves the different machine
names, media descriptions and source lines as searchable provenance.

The older conversion includes 25 of the 27 IDs. HOL1 and WRE1 are absent.
For SHL1 and SUP2, the older conversion records complementation in a
preprocessing warning. Both agree with Larry’s COMPLEMENT flag.

| Source IDs | Decision | Evidence still needed |
| --- | --- | --- |
| ADV4, HOL1, ZEND | ZEND follows ADV4. Keep HOL1 separate. | HOL1 says DSHD where ADV4 and ZEND say DSDD. Resolve the 609 versus 608 block counts. |
| AMA1, IMS2, PBM1, REM1 | PBM1 and REM1 follow IMS2. Keep AMA1 separate despite its older SEE link. | AMA1 alone specifies 512 bytes in FlashFloppy while its other sections specify 1,024. Check the 391 versus 390 block counts. |
| AMS0, AMS4 | Keep both. | Different media descriptions and no SEE link. Check PCW boot parameters and 176 versus 175 blocks. |
| ATT1, OLI4 | Keep both. | No SEE link. Compare the side-specific sector IDs against the combined RAW track and offset. |
| BMC1, OKI1 | OKI1 follows BMC1. | Verify the odd sector IDs and the directory extent factor. |
| DIR2, MAI1 | DIR2 follows MAI1. | Check 313 versus 314 allocation blocks. |
| ERI2, FAC2 | FAC2 follows ERI2. | Verify OUTBACK traversal against a capture. |
| FUJ1, IBM2, SEE2 | FUJ1 and SEE2 follow IBM2. | Verify OUTBACK ordering. IBM2’s historical formatting label is unavailable. |
| IBX1, XER6 | Keep both. | No SEE link. Compare OUTBACK images from both machines. |
| OLY3, OLY4 | OLY4 follows OLY3. | The older link supports a shared layout across media descriptions. Resolve 313 versus 312 blocks. |
| SHL1, SUP2, WRE1 | SHL1 follows SUP2. Keep WRE1 separate. | WRE1 says 96 tpi where the other two say 48. Check the complemented data with samples. |

Each group still has at least one finding. Shared records remain research
only. No read, write or machine verification transfers between source IDs.
The [original comparison](comparison.csv) and its 205 previously merged IDs
are unchanged. The separate queue of 69 conflicts remains open.

## Check the result

The local archive under `_SUPPORT/diskdefs-sources/` keeps both snapshots.
`2026-12-14-kraemer/originals/` contains the two original catalogues and
earlier evidence. `2026-12-14-kraemer/result/diskdefs-master` is the 615-entry
input from commit `1c0bc04`. `2026-12-14-peers/` contains the reviewed master,
metadata, report and checksums. Each report row gives the original block
hash and the current block hash. For IDs outside the groups, continue using
the original [assembly index](assembly.csv).

From the repository root, use the project Python runtime.

```sh
base="$HOME/Downloads/cpm disks/_SUPPORT/diskdefs-sources"
out="$(mktemp -d)/review"
python3 tools/reconcile_kraemer_peers.py "$base/2026-12-14-kraemer" "$out"
cmp "$out/diskdefs-master" "$base/2026-12-14-peers/diskdefs-master"
cmp "$out/peers.csv" "$base/2026-12-14-peers/peers.csv"
(cd "$base/2026-12-14-peers" && shasum -a 256 -c SHA256SUMS)
```
