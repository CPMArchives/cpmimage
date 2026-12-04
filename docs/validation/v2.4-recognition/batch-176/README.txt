Recognition batch checkpoint — 2026-12-05 (Asia/Taipei)

The full detection pass covered 176 unresolved disks in 765 seconds. Those
cached results were reused; detection was not repeated across the whole corpus
for the subsequent extent-packing and HP reader fixes.

First checkpoint: 23 disks from that cohort independently qualified and moved:
- First 10: 300 files, eight new definitions and two existing definitions.
- Five Dimension 68000 disks: 121 files using compatible zorba-dsdd layout.
  The competing magic-cpm224 extent factor loses the start of some files.
- Eight HP 100-series disks: 157 files using existing HP25 layout.
  A recorded DPB bounds a complete 66-track filesystem prefix. The original
  14 trailing recorded tracks are retained. Lowercase names need the reader fix.

Total: 578 files across 23 disks, all TD0/IMD/RAW file and reserved-boot-byte
exports compared. Boot execution on hardware/emulators is not established.
Original images are unchanged. At that checkpoint, 153 of the original 195 unresolved disks remained
unresolved (152 in _UNVERIFIED and one in _BAD); 42 had been resolved overall.

Independent checks use an allocation/skew/extent/final-byte walker and stock
cpmtools. For HP only, stock cpmtools needs uppercase directory-name staging in
a temporary oracle. Original name bytes and every original file payload remain
unchanged. This limitation is explicitly recorded in each HP proof.

Completed earlier: 74 previous disks / 222 container controls and 11 regression
suites passed before the follow-up extent and lowercase-name patches. These are
not represented as rerun against the later code. Later targeted checks cover
correct/incorrect extent factors, original-byte exports for the five Dimension
disks, five DPB evidence unit tests, lowercase export and collision refusal, and
all-file/boot qualification of the eight HP disks. At that stage, 100-word failed qualification; the terminal-error follow-up below resolves it.

cached-detection-ledger.json describes the completed full pass BEFORE the last
extent/HP fixes. qualified-disks.json contains the subsequent qualification
proofs and explicitly records original test locations. $COLLECTION denotes the
local collection root. Source fingerprints identify the follow-up implementation.

Reuse policy:
1. Reuse completed inventory, conversion, detection and qualification results.
2. Invalidate a stage only when its input hashes or relevant dependencies change.
3. Test a shared fix on its affected family; qualify newly successful outputs once.
4. Preserve failed outcomes and do not rerun until the cause changes.
5. Run the full corpus at a release checkpoint, not after every change.

Reusable detection harness: prototype/tests/corpus_batch.py. Its detection output
is not qualification and does not move disks. The qualified format definitions
are tracked under docs/upstream for eventual review; none were submitted upstream.
The follow-up source is packaged as recognition-5 Preview for interactive testing; this is not a stable application release.

Qualification harness: prototype/tests/corpus_qualify.py JOB.json PROOF.json.
Set CPMIMAGE_ROOT to the checkout, CPMIMAGE_HELPER to the rebuilt native reader,
and CPMTOOLS_CPMCP to an independent stock cpmtools cpmcp. A job records name,
source TD0 path, format, definition and optional recorded_table_constraints.
normalize_stock_names must be explicitly true for HP lowercase-name staging.
The harness is read-only for originals, writes private temporary oracles, and
publishes a proof only after every check succeeds. Failed proofs are not resumed.

Terminal-error follow-up — same date
Nine additional disks (259 files) passed qualification across TD0/IMD/RAW:
100-word (HP25), 8800cpm (alpha), zobx-ssd (heassdd8), k10fload, k10u-rld,
k10urlod, k4836768, k483fdsd (kpiv), and kii-blnk (kpii).
A selected DPB-bounded filesystem region must be complete and healthy; errors
in retained records strictly beyond its extent do not invalidate unrelated data.
For catalogue-backed regions, accept at most three short erroneous terminal
observations beyond a complete nominal physical region. Normal track-sized
errors, interior errors, gaps, duplicate addresses, and healthy unexplained tail
records cannot use this rule. All original records remain available.
New targeted tests cover those refusal cases. Full-corpus detection was not
repeated. These nine use existing diskdefs; no new definitions were added.

Current totals: 32 of the 176-disk batch qualified (837 files), 51 of the original
195 unresolved cohort resolved; 144 remain (143 _UNVERIFIED, one _BAD).
Proofs for all 32 are in qualified-disks.json. Boot execution remains untested.

Further checkpoint: see README-unused-head-and-legacy.txt for 17 more qualified
disks, the old TD0 decoder and current totals (127 unresolved). The earlier
counts in this document describe the preceding checkpoints.
