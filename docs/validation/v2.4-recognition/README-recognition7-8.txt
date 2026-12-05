Recognition 7/8: research-master coverage and short checksum vectors

Eleven disks (479 files) qualified under eight existing research-master layouts:
22disk-ccs5, com9, hea1, ibx2, jon1, mon1, tec1, tel5. They were moved into
_VERIFIED/<format>/<disk>. Source hashes were unchanged before/after each move.
The master and association ledger were synchronized; research entries retained.

A filtered follow-up tested only new one-field neighbours of research-master
layouts: 22 images, 318 syntactically valid distinct candidate definitions.
Invalid variants were filtered before touching images. No source images changed;
no whole-corpus scan or repeat conversion was performed. Candidate discovery
remained separate from independent file/boot-byte qualification.

Two disks provided matching recorded DPBs rejected solely because CKS=16 is
shorter than 128 directory entries / 4. Capacity, block allocation, SPT, OFF and
extent-mask checks remain exact. The accepted DPBs select 128-entry directories
and disambiguate the competing directory/extent interpretations.

avtr-tc1 -> avatar-tc1: 1 file, 15360 reserved bytes; boot banner identifies
3R Computers AVATAR TC1. cpm30-1 -> sdsystems-sbc300-cpm3: 29 files, 9216 reserved
bytes; Maslin index identifies SD Systems SBC-300 / VF-II CP/M+. Byte proofs
already completed for these effective layouts were reused, then checked against
the newly discovered DPB constraints. No repeated all-file export was needed.
Both were moved, originals checked unchanged, master synchronized to 367 entries.
Batch accounting is now 136 verified / 114 unresolved (250 total).

Dimension 1010 produced a 16-file independent byte proof but lacks enough
parameter evidence to accept its shortened directory. It remains unresolved.
GNAT-10D is an exact 430080-byte prefix of verified GNAT-10Q's 819200 bytes.
Smaller geometries produce convincing listings but allocation holes. The
experimental two-cylinder catalogue truncation was therefore removed. A general
allocation check now rejects early-zero or out-of-range pointers when declared
file lengths need more blocks. This prevents those readings from appearing clean.

Focused checks: 10 disk-parameter tests, including broker/three-container checks;
3 extent/allocation tests; bundled catalogue smoke (174 app entries). GUI tests
also cover 256-byte page fit, visible scrollbar, zoom, and linked byte highlighting.
Recognition 7 contains the GUI changes and eight promoted master entries;
Recognition 8 adds the shorter-CKS and allocation checks and two named definitions.

Recognition 8 packaged from code commit 326989c; signature verified and runtime
diagnostics complete. Packaged GUI opened the moved cpm30-1 TD0 with its new
identifier, checked the listing, and exported the proof-selected file with its
expected SHA-256 (3 GUI test stages passed). Preview was launched; collection
status points to /tmp/CPMWorkbench24Recognition8Preview.app.
