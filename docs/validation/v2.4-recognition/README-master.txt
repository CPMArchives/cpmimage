User-designated diskdefs master — synchronized 2026-12-05 (Asia/Taipei)

Live file: /Users/nathanael/Downloads/cpm disks/_SUPPORT/diskdefs-master
Tracked mirror: fixtures/diskdefs-master
Structured associations: fixtures/diskdefs-associations.json
Updater: tools/sync_diskdefs_master.py

The original consolidated catalogue had 341 active entries. Synchronization adds
26 entries present in Workbench and corrects the active td143ssdd8 and zen8
fields. Previous values remain as comments. All 341 original entries and every
original full comment line were checked to remain present. Research-only fields
are unchanged. Result: 367 active standalone definitions. The live file and
tracked mirror are byte-identical. An original-byte backup is saved beside the
live file; its name and hashes are in master-sync.json.

The curated Workbench file fixtures/diskdefs remains a smaller catalogue: 173
standalone definitions plus the application's amstrad built-in give 174 app
entries. Eight formerly research-only definitions have now qualified historical disks.
The remaining additional master entries retain their research status. A merge is not an image-verification test. Consult the master
before inventing more format definitions and extract relevant candidates for
qualification; do not discard or replace the master's additional source records.

168 collection disk associations across 57 format folders are recorded with
archive headings, descriptions, ROM/board variants, original TD0 hashes, and
stored verification references when available. This includes 32 older collection
disks outside the 250-disk batch; it does not change that batch's 136 verified /
114 unresolved accounting. A missing per-folder proof is explicitly recorded.
kpiv has 12 associated disk sets, including Kaypro model/ROM and expansion-board
descriptions. These are not claimed to be 12 distinct hardware models.

Existing 22Disk aliases, model names, geometry observations, physical variants,
uncertain-equivalence warnings and historical comments are preserved. Qualified
Workbench observations (including LibDsk layout observations) are appended in a
managed comment section. Per-image offsets remain scoped to the associated disk
and do not replace a generic format's active geometry. Detailed effective views
and tested definitions are retained in the structured association ledger.

Workflow: after a verified format correction/addition, a new machine/model
association, or a newly verified disk move, run the synchronizer with --write.
It re-reads the current master, rejects an intervening source-file change, backs
up original bytes before replacing it, then updates the mirror and ledger. It
preserves unknown research entries. Repeating an unchanged merge produces the
same master bytes and no additional backup. Project AGENTS.md records this
maintenance requirement for later work.

Meaningful focused checks: synthetic merge tests cover comment/old-value
preservation, research retention, machine/ROM update replacement without duplicate
annotations, and idempotence. The actual master merge checks identifiers, active
field equality, comment preservation and byte-identical publication. No image
conversion or previously completed corpus tests were rerun for this data update.
