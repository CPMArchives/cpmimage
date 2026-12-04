Recognition batch checkpoint — 2026-12-05 (Asia/Taipei)

The full detection pass covered 176 unresolved disks in 765 seconds. Those
cached results were reused; detection was not repeated across the whole corpus
for the subsequent extent-packing and HP reader fixes.

23 disks from that cohort are now independently qualified and moved:
- First 10: 300 files, eight new definitions and two existing definitions.
- Five Dimension 68000 disks: 121 files using compatible zorba-dsdd layout.
  The competing magic-cpm224 extent factor loses the start of some files.
- Eight HP 100-series disks: 157 files using existing HP25 layout.
  A recorded DPB bounds a complete 66-track filesystem prefix. The original
  14 trailing recorded tracks are retained. Lowercase names need the reader fix.

Total: 578 files across 23 disks, all TD0/IMD/RAW file and reserved-boot-byte
exports compared. Boot execution on hardware/emulators is not established.
Original images are unchanged. 153 of the original 195 unresolved disks remain
unresolved (152 in _UNVERIFIED and one in _BAD); 42 have been resolved overall.

Independent checks use an allocation/skew/extent/final-byte walker and stock
cpmtools. For HP only, stock cpmtools needs uppercase directory-name staging in
a temporary oracle. Original name bytes and every original file payload remain
unchanged. This limitation is explicitly recorded in each HP proof.

Completed earlier: 74 previous disks / 222 container controls and 11 regression
suites passed before the follow-up extent and lowercase-name patches. These are
not represented as rerun against the later code. Later targeted checks cover
correct/incorrect extent factors, original-byte exports for the five Dimension
disks, five DPB evidence unit tests, lowercase export and collision refusal, and
all-file/boot qualification of the eight HP disks. 100-word fails qualification
and remains unresolved.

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
The rebuilt lowercase-name helper and this source checkpoint are not yet a new
packaged application release.

Qualification harness: prototype/tests/corpus_qualify.py JOB.json PROOF.json.
Set CPMIMAGE_ROOT to the checkout, CPMIMAGE_HELPER to the rebuilt native reader,
and CPMTOOLS_CPMCP to an independent stock cpmtools cpmcp. A job records name,
source TD0 path, format, definition and optional recorded_table_constraints.
normalize_stock_names must be explicitly true for HP lowercase-name staging.
The harness is read-only for originals, writes private temporary oracles, and
publishes a proof only after every check succeeds. Failed proofs are not resumed.
