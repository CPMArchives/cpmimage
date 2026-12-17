# What Workbench tells the user when an image cannot be edited

Review of 2.6 Preview at `0841022` on December 17, 2026. The examples use
the [synthetic controls](CONTAINER-DAMAGE.md). The review compares replies
from the macOS broker with the text selected by the desktop interface.
The original review follows the implementation notes.

## 2.6 preview follow-up

The [opening workflow](../../HELP.md#why-an-image-did-not-open-or-opened-read-only)
now shows the selected definition’s finding before catalogue notes. The
desktop keeps the explanation and applicable actions above the file list.
**Image details…** lists withheld files and known unavailable sector
addresses. When an alternate view succeeds after a mapping or directory
check fails, the original finding is also available here.
**Opening details…** retains the diagnostic code after a rejected open.

| Control | Visible explanation |
| --- | --- |
| Short Kaypro II RAW | A file extends beyond the end. The image is 1,024 bytes short for this format. Check the definition or try a complete copy. |
| RAW ending before the directory | Reading the directory would require sectors beyond the end of the image. There is no evidence yet about individual files. |
| Missing Kaypro II directory sector | The unavailable directory sector prevents reliable matching of names to file data. |
| P112 read error in unused space | The side order could not be verified. No claim of file loss. |
| Missing or error-marked data in LAST.BIN | Identifies LAST.BIN, its user number and the affected sector. Distinguishes missing data from a recorded read error. |
| Deleted data mark | Identifies the marked sector and explains the limit on rewriting it. The flag alone does not imply file deletion. |
| Double-sided Tandy without its mapping | More than one side order fits. A verified mapping is needed before saving. |

On macOS ARM64, 225 targeted backend tests and 15 desktop scenarios
passed, counting side browsing with synthetic and historical media separately
and excluding Qt setup and cleanup. The 26 complete-image and 88 damaged-copy
controls still check export bytes, denied operations and source preservation. SIG/M 001, 006 and 008 retained their expected
recognition and exports. The desktop tests exercise the picker, persistent
notice, details, physical inspection, conversion availability and clearing
a previous failure on a successful open. The historical Osborne INTGR.IMD
side-browsing and conversion checks passed. The Bondwell and Ampro TD0
checks also matched their saved file references.

A blank 100 KiB disk side produced 345 weak matches. Returning catalogue
descriptions for every match exceeded the 256 KiB desktop limit. Workbench
now reuses the loaded catalogue when needed and groups repeated rejection
messages beyond the first 64. Very large replies may still omit individual
findings. Opening a definition runs the full checks.

### Five-target qualification

The [December 17 test record](open-explanations.json) covers merge
`bdade37`. The macOS run on `17898e1` used the identical source tree.
Each guest build passed diagnostics and reported the expected architecture,
version and commit. Counts include 225 backend checks and 15 desktop
scenarios per target, with the synthetic and historical side tests counted
separately. The three skips on each Windows target exercise POSIX process
handling. Each retry replaces its original result in the totals.

| Target | Passed | Skipped | Failed | Synthetic blank IMD side |
| --- | ---: | ---: | ---: | --- |
| macOS ARM64 | 240 | 0 | 0 | Passed |
| Windows 11 ARM64 | 237 | 3 | 0 | Passed on isolated retry |
| Windows 11 x64 under emulation | 237 | 3 | 0 | Passed on isolated retry |
| Debian 13 ARM64 | 240 | 0 | 0 | Passed |
| Debian 13 x64 under QEMU | 239 | 0 | 1 | Failed twice |

All five targets passed the picker, persistent notice and recovery checks.
All passed the 26 complete-image and 88 damaged-copy controls, matched the
56 SIG/M file references and offered only `ibm-3740` for volume 006.
The historical Osborne side opened on all five. The Bondwell and Ampro
TD0 comparisons also passed.

### Blank-side timeout before batching

In `imageDiskSideBrowsesWithoutSaving`, the file list stayed disabled on
both Windows targets and emulated Linux x64. With the same binaries and
deadlines, the Windows scenarios passed in isolation in 27.03 and 30.92
seconds respectively. These times cover the entire scenario. The 30-second
application deadline applies to each request.

On emulated Linux x64 the isolated retry also failed. A separate diagnostic
copy logged the request sequence. Workbench prepared the IMD view, then
cancelled inspection of `side.raw` after 30.38 seconds. Given the same
100 KiB of blank bytes in isolation, the broker took 63.53 seconds to return
345 weak matches in 131,116 bytes, within the 256 KiB reply limit.
The separate empty IBM 3740 control returned 44 weak matches in 138.54
seconds under load and 21.97 seconds in isolation. On the same target
SIG/M 008 took 41.97 seconds under load and 16.71 seconds in isolation.
Both runs returned the same candidate list and 25 files.

### RAW recognition performance

The [follow-up checks on `c879d30`](recognition-performance.json) passed
the synthetic blank-side scenario on all five targets. On Linux x64 under
QEMU the isolated 100 KiB search dropped from 63.53 to 9.49 seconds. The
30-second desktop deadline is unchanged. Native Linux x64 timing remains
a release check.

| Target | Blank 100 KiB side | Empty IBM 3740 | SIG/M 006 | SIG/M 008 |
| --- | ---: | ---: | ---: | ---: |
| macOS ARM64 | 0.67 s | 0.54 s | 0.11 s | 0.13 s |
| Windows 11 ARM64 | 2.78 s | 2.08 s | 0.37 s | 0.43 s |
| Windows 11 x64 under emulation | 2.94 s | 2.19 s | 0.44 s | 0.53 s |
| Debian 13 ARM64 | 0.90 s | 0.90 s | 0.18 s | 0.21 s |
| Debian 13 x64 under QEMU | 14.88 s | 12.30 s | 2.76 s | 3.30 s |

Each cell measures one broker request during qualification. The separate
isolated run above used the same test after shutting down Windows.

Profiling on macOS showed that starting and waiting for helper processes
dominated the search. The broker now groups up to 32 eligible definitions
per helper on a private RAW copy. Each trial mounts the image read-only
with its own geometry and allocation checks. Only failed mounts and
entirely erased directories can skip an individual listing. Populated
directories and special records still get a full listing. Failed batches
fall back to individual checks. Opening and editing recheck the chosen
definition independently.

The blank-side search fell from 379 helper calls to 44, including follow-up
checks. All 345 weak matches remained available without identifying a
format. Six macOS inspection replies matched byte for byte before and
after batching and with the earlier helper. They covered the blank side,
empty and populated IBM 3740 controls and SIG/M volumes 001, 006 and 008.

The follow-up covered 247 checks on macOS and eight targeted checks on
each guest architecture. All five matched all 56 SIG/M file references.
The Windows ARM64 historical Osborne test missed the conversion warning
once after a verified file export. It passed three isolated retries with
unchanged binaries. The cause remains undetermined. Retain that check
alongside blank-side browsing at the release checkpoint.

## Original review

### What worked

The persistent read-only banner identifies the mode and points to **Image
information** and **Convert to Editable Image**. With intact-file recovery,
the format picker identifies withheld files. The open view reports how many
files are available and whether reserved boot bytes can be exported.
Physical Disk Inspector retains the original IMD sector status.

### Where the explanation broke down

| Control | What the application reports | What the user still needs |
| --- | --- | --- |
| Kaypro II RAW shortened by 1,024 bytes | Direct open reports `image_truncated` and “Missing allocated sectors”. | The selected definition refers to file bytes beyond the end. The copy may be short or the definition may be wrong. |
| Kaypro II IMD missing its first directory sector | No qualified intact-file recovery. Original sectors remain available. | Without this part of the directory, Workbench cannot reliably associate data with filenames. |
| P112 IMD with a read error in unused space | Same rejection as the missing directory sector. | Workbench could not establish a unique order for reading the two sides. A recorded error alone does not prove a file was lost. |
| Kaypro II IMD with a sector missing from LAST.BIN | The picker lists the blocked file. After opening, the notice gives counts and says “Unavailable sectors remain unavailable.” | Keep the affected filename and the reason accessible after the picker closes. |
| Kaypro II or P112 IMD with one deleted data mark | Both files were read and the original is unchanged. | The data was present. A sector flag blocks normal editing. It does not mean a CP/M file was deleted. |
| Complete double-sided Tandy IMD without a mapping profile | One file was read and the original is unchanged. | A verified mapping is needed for saving. This control passes with explicit alternating sides. That order is specific to the control. |

On the two rejected IMDs above, the [recovery planner](../../../prototype/capture_recovery.py)
reported unavailable directory bytes and an unresolved side order respectively.
The broker reduced those different findings to the same message.

The [picker diagnostics](../../../prototype/src/format_diagnostics.h) can
explain observed and expected sizes. The [main window](../../../prototype/src/window.cpp)
also has a generic operation-failure path, and the picker can omit individual
rejections when many definitions fail. The [broker](../../../prototype/broker.py)
sometimes returns a successful read count after a fallback without retaining
the reason normal editing failed. These are separate points at which an
explanation can be lost.

### Recommended acceptance checks

Start with the reason, say what remains safe, then offer an action that is
available for this image. Keep the original technical details accessible.
For example, a direct RAW rejection could say “With Kaypro II selected, a
file needs bytes beyond the end of this image. Check the disk format or try
a complete copy.” A flagged IMD could say “One sector has a deleted data
mark. Both files can be exported. Open Physical Disk Inspector to see the
marked sector.”

* Retain the failed check and observed evidence separately from the successful
  fallback. Distinguish a missing sector, a read error, ambiguous side order,
  and a missing write mapping. Avoid declaring damage from a format mismatch.
* Carry the same explanation through the picker, the open view and Image
  information. Show affected filenames and sector locations when known.
* Test the wording and enabled actions against the controls above. Keep the
  existing export, blocked-write and unchanged-source assertions.
