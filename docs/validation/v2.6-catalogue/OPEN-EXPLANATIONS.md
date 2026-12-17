# What Workbench tells the user when an image cannot be edited

Review of 2.6 Preview at `0841022` on December 17, 2026. The examples use
the [synthetic controls](CONTAINER-DAMAGE.md). The review compares replies
from the macOS broker with the text selected by the desktop interface.
Suggested wording below is a proposal.

## What works

The persistent read-only banner identifies the mode and points to **Image
information** and **Convert to Editable Image**. With intact-file recovery,
the format picker identifies withheld files. The open view reports how many
files are available and whether reserved boot bytes can be exported.
Physical Disk Inspector retains the original IMD sector status.

## Where the explanation breaks down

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

## Recommended acceptance checks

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
