# Mixed-track opening correction — December 6, 2026

The scoped mapping rejected a definition containing both an explicit physical prefix offset and reserved logical boot sectors. These describe successive regions: the offset locates the uniform volume, and boot sectors are relative to that volume. Preserve both. The strict editable uniform TD0 path remains unchanged; this interpretation remains read-only and requires complete byte mapping, directory checks and complete file extraction.

Synthetic TD0 and IMD regressions cover two prefix layouts and one/two reserved logical tracks. All four new subcases failed before the correction and pass afterward. Existing missing-sector, wrong-offset and uncertain-payload rejection checks pass. Mixed suite: 9 pass, 1 skipped (stock-cpmtools environment not configured for that suite); scoped suite: 7 pass.

Both external Teletek TD0 captures open directly and all 36 files per capture match independent stock cpmtools 2.23 extraction of the IMDU-converted, separately padded oracle. Source hashes remain unchanged. The external check was updated to request inspection-only explicitly and supply stock cpmtools its conventional working-directory diskdefs. No captured images are redistributed.

Automatic TD0 recognition: 3.12 seconds, one accepted candidate, teletek-systemaster. A single-source content-keyed cache avoids decoding the same TD0 repeatedly for catalogue candidates; it stores only successfully validated inventories and is replaced for a different source. It is not a recognition rule.

Mac preview rebuilt and staged with portable runtime; strict bundle signature check passed. Affected physical-only opening GUI regression passed. Native UI confirmed tsysmstr.td0 (read-only), 36 files, and physical sector views of tracks 0 and 1. Physical-only windows now identify the source filename. Windows/Linux final qualification has not been repeated for this correction.

No filenames, hashes or machine-specific exceptions were added to recognition, and no catalogue definitions changed.

## Bounded release-impact check — December 7

v2.4.1 rejects direct opening with physical_mapping and finds no automatic candidate (34 seconds per catalogue pass). Current source and a rebuilt package find one candidate in approximately 5 seconds, with and without a prior catalogue request and with the user's definition store. The prior full-file oracle remains applicable.

The new physical-plausibility filter omitted an explicit prefix offset from its capacity comparison. This excluded a valid mixed-prefix candidate. Corrected the general capacity arithmetic, added exact/one-byte-short prefix regressions, and initially select the recognized candidate in the chooser rather than the first alphabetical definition. Other plausible definitions remain available, and Apply remains explicit. The GUI check confirms the recognized choice is selected and opens 36 files; the format-preview suite passes all seven tests. No filename or hash exceptions are present in application code.

The tutorial itself and further recognition research are deferred from release readiness. Directory-only native previews for some scoped mixed-track layouts can still fail while checked Apply succeeds; this is a documented limitation, not a promise that every physical interpretation has a preview.
