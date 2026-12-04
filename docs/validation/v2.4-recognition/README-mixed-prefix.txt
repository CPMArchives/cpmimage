Mixed boot/data recognition — December 4, 2026

Starting cohort: 183 unresolved images after the two previous recognition rounds.
No more archives were collected.

General fixes:
1. A bounded, completely observed nonuniform boot prefix can supply geometry
   constraints for existing one-parameter catalogue-neighbour searches.
   Require complete physical track coverage, healthy payloads, matching recorded
   addresses and a uniform body. Reject gaps, duplicate tracks/IDs, internal
   layout changes and recorded errors. Test actual bytes, not image filenames.
2. Preserve the effective byte offset/extent when testing consistency, exporting
   files and presenting a proposed definition. Using the nominal definition
   against the adjusted image had discarded otherwise valid hypotheses.
3. Apply mixed-prefix evidence to a fully byte-matched RAW sibling. The offset
   must land on an observed whole-track boundary, including unaligned byte
   offsets relative to the data sector size. Preserve all original boot bytes.
4. Generate boottrk 0 rather than bare bootsec 0 for zero-boot definitions.
   Stock cpmtools 2.23 asserts on the latter without an explicit boottrk.
   This applies to scoped views, near matches and investigation proposals.

New entries (locally qualified, not submitted):
- alspa-acidos: 61kcpm3b, 50 files. ALSPA attribution comes from its archive index.
  One 26 x 128-byte boot track, then 8 x 1024-byte tracks. Filesystem starts at
  byte 11520, with 75 data tracks. Original full boot-prefix bytes retained.
- xerox820ii-ssdd: 5sys-ii, 24 files. Xerox 820-II attribution comes from its index.
  One 18 x 128-byte boot track, then 17 x 256-byte tracks. Filesystem starts at
  byte 11008, with 37 data tracks. Original full boot-prefix bytes retained.

Both entries include observed physical layout, encoding and rate comments.
No single fixed-geometry LibDsk preset has been verified for these mixed layouts.
The entries are qualified capture layouts, not universal machine-format claims.
Their exact definitions are in fixtures/diskdefs and docs/upstream/*.diskdefs.

Verification uses a separate original TD0 inventory to reconstruct every track,
with no padding and no excluded records. The reconstructed full RAW equals the
existing RAW conversion byte-for-byte. All files are compared in TD0, IMD and
RAW with stock unmodified cpmtools 2.23, using its ordinary diskdefs in its working
directory, and a separate directory/allocation/skew walker with final-byte counts.
Reserved-prefix hashes are recorded. Actual execution/bootability is untested.

The targeted mixed-geometry cohort also contains incomplete internal tracks,
nonuniform trailing regions and other unsupported layouts; this fix does not
turn those into complete filesystems or guess their missing bytes.

Third qualified disk: icm-sdd uses the existing heassdd8 allocation layout
with a fully recorded mixed-prefix interpretation. All 60 files compare in
TD0, IMD and RAW. The RAW view now retains the physical boot prefix instead of
representing its different sector size as unavailable nominal boot sectors.
This adds no third format definition. Archive attribution remains in its index.

Results: three newly qualified disks, 134 files / 402 compared exports, two new
local definitions. All nine boot-prefix exports (three disks, three containers)
match independent original-payload hashes; none is padded. Export and hex
inspection now support an offset-only reserved prefix. Replacing that prefix
is not enabled by this read/export capability. Boot execution remains untested.

Controls: all 67 prior qualified disks pass opens and largest-file hash exports
in all three containers (201 cases), with source hashes unchanged. Reader,
recovery, mapping, scoped-view, near-match, investigation and catalogue tests
pass. The catalogue count assertion was updated from 152 to 154 for the two
entries. The mixed-prefix suite includes actual stock cpmtools interoperability
and rejects incomplete/nonuniform bodies, duplicate tracks and recorded errors.

The remaining unresolved count becomes 180 after these folders are moved.
Proof: mixed-requalified.json; controls: mixed-controls.json.
