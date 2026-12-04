Recognition follow-up — December 4, 2026

The first ten qualified disks were moved into _VERIFIED under their existing
format names. The move report records paths and file counts; all pre-existing
folder bytes were checked before and after moving. This adds zero new formats.

General reader changes:
- Recognize complete uniform two-sided captures with distinct recorded head
  labels that remain consistent across every cylinder and every sector.
- Retain physical addresses and recorded labels; use a read-only interpretation.
  Reject isolated mismatches, missing tracks, shared labels, duplicate IDs,
  mismatched cylinders and unhealthy payloads.
- Apply proven head conventions to RAW only through complete payload matching
  with a sibling capture. A changed anchor blocks subsequent exports.
- Use this same evidence for the existing bounded one-parameter definition
  search, including track-order evidence and head-label comments in proposals.

New reader result: copwrcpm uses existing kpiv. Previously TD0 and IMD read it,
but RAW did not use the same proven head convention. All 30 files now compare
in all three containers against independent cpmtools and allocation/skew checks.

Separate verification-procedure correction: psy48k14 already read correctly.
Its old independent walker compared padded final records; the current walker
honours the recorded final-byte count. All 22 files pass in all three containers.
This is not credited as a recognition fix or a new format.

vsx-cpm now yields two explicitly ambiguous proposals, each reading 47 files.
They differ in track order and produce different file manifests. Neither is
promoted to a verified format. zrbacpm2 remains unresolved. These results show
why a readable directory or clean consistency check alone is insufficient.

Of the twelve earlier directory/independent-verification failures, the current
scan finds three common clean catalogue candidates. psy48k14 qualifies fully;
zmag8990 still fails direct allocation coverage, and ddd-disk has recorded
findings which prevent qualification under the full healthy-capture criteria.
The other nine remain unresolved. No source image bytes were altered.

Proofs: common-requalified.json. Original-group and initial-fix evidence remains
in README.txt and classification.json.gz. File extraction verification does
not establish execution or bootability. No new diskdefs entries are added.

Validation: all 65 prior verified disks pass opens and largest-file hash
comparisons in TD0, IMD and RAW (195 cases). Source hashes remain unchanged.
The eight reader regression suites pass; the dedicated near-match suite
also passes. Synthetic head-label tests cover all three containers, bounded
near-match proposals, read-only saving, source inspection with original head
labels, changed-anchor export rejection, and inconsistent/missing/error inputs.
