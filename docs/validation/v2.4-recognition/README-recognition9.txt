Recognition 9 — composable read-only recovery and sector addressing units

Five additional verified disk sets; 118 files and all reserved bytes qualified:
GNAT-10D: 49 files; same hashes and boot hash as verified GNAT-10Q.
CDC 110 cd110sys: 38 files.
Molecular Series 9 molec-s9: 14 files; eight trusted utility-file hash matches.
Dimension 1010: 16 files; eleven trusted utility-file hash matches.
Lobo Max-80 lcpm30c: complete MAKESYS.MAC (one file) and reserved bytes.

GNAT, CDC and Molecular use read-only sparse recovery. Unrecorded sectors are
never export evidence. Original captures and existing IMD/RAW bytes are retained.
Two-sided recovery establishes a contiguous sector-ID range independently for
each physical side, preserves original head labels (including shared zero labels
with disjoint sector ranges), tries logical side orders, and requires a unique
interpretable directory. Unknown file bytes withhold that file; unknown boot
bytes block boot export. Bounded terminal observations must actually be flagged
as unaddressed and have healthy payloads pointing to the nominal terminal track.

Converted IMD loses TD0's missing-ID bit. The common linkage helper reuses that
bit only if every track, recorded address, payload byte and payload-health state
matches the original TD0. The dependency hash is rechecked on later exports.

Filesystem sector units may differ from recorded physical sector sizes if each
track has exactly the same byte coverage. This is a private read-only byte view;
it does not rewrite sectors. Exact native directory/all-file checks still apply.
Dimension uses existing heassdd8. Lobo C uses newly qualified master entry
22disk-oli6. Molecular uses newly qualified master entry 22disk-sie2. These are
compatible layouts, not claims that the machine was an Olivetti or Siemens.

The independent qualifier now has an explicit sparse-recovery opt-in. Its
independent coverage map must cover EVERY requested byte, not merely intersect
it. It reconstructs files only from healthy original records and compares all
files/boot bytes with stock cpmtools and all three Workbench container exports.
Missing free space cannot turn into file data via staging zeroes.

Additional toolkit improvements: follow actual DPH/DPB/XLT pointer relationships
for arbitrary sector permutations, not just scalar skew patterns. CP/M Plus
recovery recognizes label/date/password metadata instead of treating it as file
allocation. Focused synthetic checks cover these distinctions. New trials on
22 images with 318 valid master-neighbour definitions, 12 two-sided sparse cases,
23 label/tail cases, 10 CP/M Plus cases, and 28 sector-unit cases reused saved
inventory and skipped already-tested equivalent byte mappings. Sources unchanged.

pro884mx was already verified under kpiv but had an accidental backslash-only
subfolder name. Renamed to kpiv/pro884mx, all file hashes unchanged. No other
backslash/space-only directory names remain. Master and active status updated.

Batch total: 141 verified, 109 unresolved. Master: 367 entries. Curated catalogue:
175 standalone definitions plus one built-in. Source proof JSONs accompany this
note; the older provisional/upstream comments remain preserved.
