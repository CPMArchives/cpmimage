# OUTBACK — explicit traversal increment

December 14, 2026. The [historical comparison](historical.md) and
[five-target Preview checks](five-target/README.md) extend the initial macOS
development checks below. Release qualification remains separate.

The [December 16 follow-up](historical.md#comparing-side-orders) covers
file comparison in Format Investigation. It uses the Xerox reference files
to distinguish two orders that produce the same directory listing.

## Scope

The Disk Format Editor can author and recognize a uniform OUTBACK profile:
side 0 from cylinder zero upward, then side 1 from the last cylinder down to zero.
It uses the existing physical track-order representation; no new filesystem
parser or schema is introduced. Sector IDs, scan interleave and filesystem skew
remain separate. The RAW geometry dialog also offers OUTBACK as an explicit
source-order hypothesis; length and geometry must match exactly.

Uniform two-head candidate enumeration supports OUTBACK as an opt-in third
trial. Existing automatic structured-capture inference keeps its qualified
ALT/OUTOUT trial set. Selecting an explicit RAW OUTBACK source hypothesis
includes the third logical-order trial; a unique populated clean interpretation
is required. An ambiguous result remains unresolved. This increment does not
claim automatic OUTBACK identification for structured captures or qualification
of every adapter/layout combination.

## Preservation fix

Testing exposed a Save As gap: the image's mapped bytes could be correct while
an FDF alone lost the traversal. A later open could infer OUTOUT and return
incorrect contents despite a legible directory. OUTBACK structured output now
publishes a version-2 physical interpretation record through the existing
image/sidecar publication mechanism. It preserves the exact mapping and refuses
output with interpretation-sidecar publication disabled. Version-3 complemented
records retain their existing path. The reader accepts validated version-2 and
version-3 physical interpretation sidecars.

Editor OUTBACK export uses the versioned record. A plain diskdefs export is
refused for this profile because it cannot represent the physical traversal.
The source image, legacy mapping sidecar and other unrelated files are retained.
Explicit format choices still follow existing precedence; the saved matching
interpretation must be selected when reopening (the normal GUI sidecar workflow).

## Initial macOS checks

The synthetic fixture builds its expected order independently of production
enumeration. A 4 KiB file spans side 0 and descending tracks on side 1, with
track-varying bytes, eight interleaved sector IDs per track and retained comments.

Five new tests pass:

- All three order transforms are bijective, with distinguishable per-track
  markers, exact size enforcement and duplicate/incomplete-address rejection.
- IMD inverse writing changes only physical track 3/head 1/sector 9 when logical
  track 4's first sector changes; headers, scan order and other payloads survive.
- Explicit-profile extraction matches the independent 4 KiB oracle. Unchanged
  Save As is byte-identical. Edited Save/reopen and Discard match expected file
  bytes, keep the original unchanged, and retain mapping in exported records.
- A positive explicit RAW OUTBACK hypothesis admits exactly one of three trials
  and exports expected bytes without modifying its source.
- OUTOUT and OUTBACK can expose identical directory bytes while yielding
  different file contents; competing RAW hypotheses are refused as ambiguous.

Regression evidence: six RAW-layout tests, twelve format-broker tests and three
synthetic ALT/OUTOUT tests passed. Two optional historical ALT/OUTOUT tests were
skipped because their external captures were not configured. Native macOS
Preview build and two focused Qt editor checks passed (four Qt passes including
setup/cleanup, no skips). Logs are alongside this report.

No new definition or verified machine association was added; the authoritative
master and association ledger remain unchanged. No whole-corpus rerun was made.

## Historical and platform follow-up

The five-target run includes the historical Ampro and Bondwell TD0 controls
that were absent from the first run. Two Xerox 16/8 captures also provide
positive OUTBACK evidence. On temporary IMDs normalized for the recorded
head IDs, OUTBACK matches all four independent file references. OUTOUT lists
the same number of files but matches none of the four. The original TD0
captures and the master catalogue remain unchanged.

## Remaining

The macOS Preview now qualifies a read-only view of the original Xerox TD0s.
Resolve the allocation limit before admitting a writable Xerox profile. Any expansion of
structured-capture inference must retain competing interpretations and
compare file contents. Qualify each additional container and inverse mapping
separately. COLUMBIA, EVEN-ODD and mixed-prefix/SKIP remain separate work.
