# Approved filesystem inspector layout

Approved by the user on December 3, 2026. This records the design baseline; filesystem-inspector implementation has not yet changed.

![Approved allocation page](filesystem-inspector-approved.png)

## Allocation map

Keep the allocation map and a compact file list visible together, with the map above the list and a resizable divider between them. Clicking a filename immediately highlights every referenced allocation block across all of its extents. Selecting a file must not require changing pages or pressing a separate Show button.

Provide file filtering, user-area identity, size and referenced blocks in the file list. Preserve zoom and Fit whole disk. Selecting a block reveals inline details and the Physical sectors action where verified mapping is available. Blocks represent filesystem allocation blocks, not individual sectors. Reserved system tracks remain outside the allocation map.

Retain directory, allocated, unallocated, unknown and conflicting-reference states, including textual explanations and distinguishable selection outlines. The illustrative screenshot shows only a subset of these states; it does not authorize dropping the others. Allocation does not establish correct contents, and unallocated does not mean blank.

## Other pages and navigation

Use three named pages: Allocation map, Directory and extents, and Findings. Keep full directory records, extent evidence, conflicts and unknown regions accessible. Use the navigation strip, footer arrows and Ctrl+Left/Right, with Ctrl+Tab and Ctrl+Shift+Tab as alternatives. Bare arrows retain their normal table/map behavior.

Keep file/block selections linked between pages and preserve each page's zoom, scroll position and settings. Directory and extents supports deeper inspection without becoming a prerequisite for immediate file-to-map highlighting. Technical evidence and image details may be collapsed; existing reload, byte inspection and verified physical-sector navigation remain available.

## Review constraints

The mockup's filenames, geometry, block numbers and sizes are illustrative, not fixtures or evidence. Use actual inspected data in the implementation. Preserve existing source protection, working-image identity, read-only restrictions and uncertainty handling. No repair action is introduced by this design.
