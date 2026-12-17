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

The five-target results for the earlier controls predate these UI and
diagnostic changes. Four-target follow-up remains open.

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
