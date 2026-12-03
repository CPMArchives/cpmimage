# Alpha logical track units — December 4, 2026

The historical Alpha capture records 40 cylinders × two heads × 16 sectors × 256 bytes. Its cpmtools alpha definition groups the same bytes as 40 logical tracks × 32 sectors. Workbench previously required physical and logical track counts to be identical. General IMD/TD0 verification now also permits exactly two complete physical head tracks per logical track, with half the sectors per physical track. Sizes, complete consecutive two-head addresses, per-track uniformity, sector IDs, payload availability and total capacity remain checked. Both side-order hypotheses still require unique positive filesystem evidence; no Alpha-name branch is used.

Physical mapping offsets and allocation-block links now use cumulative recorded sector slots rather than multiplying a physical-track index by a logical-track width. Structured saves retain recorded physical track structure, comments and scan order. Explicit physical profiles round-trip through the same validation.

The external source hashes and all 19 file hashes are recorded in qualification.json; IMD, TD0 and RAW agree. Unchanged IMD Save As is identical and reopens. The saved-edit test covers import/Discard, import/Save/reopen, physical head-1 bytes, directory block links and unchanged original inputs. All 20 saved-file exports match IMDU-to-RAW plus standalone cpmtools. The IMD decoded in recorded cylinder/head order also matches the supplied RAW byte-for-byte. Tests use private copies; no historical images are redistributed.

Synthetic unknown-format cases cover both logical side orders with combined head tracks, cumulative offsets and Save As/reopen, plus incomplete coverage, wrong sector widths and profile round-trip negatives. macOS regressions include mapping, historical TD0 side order, RAW layout, Ampro, Bondwell, container saves and mixed boot. This follow-up is not yet qualified on Linux/Windows.

The signed macOS 2.4.0-alpha-fix preview pins 77473effdb0a and includes the prior RAW-layout/weak-match changes. Package integration checks pass, and IMD/TD0/RAW recognition, all 19 hashes, unchanged IMD Save As/reopen and source immutability repeat successfully against its packaged backend. Separate copies of Alpha IMD and TD0 were opened for user review.

User testing reports: all six Bondwell IMD/RAW/TD0 cases now work after the explicit bw14 RAW hypothesis; altdsdd and amp2 images also reported no problems. The latter are user-reported results, not newly automated fixture qualifications.
