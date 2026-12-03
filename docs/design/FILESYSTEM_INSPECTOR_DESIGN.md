# Approved filesystem inspector layout

Approved by the user on December 3, 2026. The combined Structure screen supersedes the earlier three-page proposal. Implemented and locked in as the unified Structure layout.

![Approved combined Structure screen](filesystem-inspector-approved.png)

## Allocation map

Keep the allocation map above two lower panes: a compact file list on the left, and a details pane on the right. Use a horizontal draggable divider between map and lower panes, and a vertical draggable divider between file list and details. All three areas stay visible together. Clicking a filename immediately highlights every referenced allocation block across all of its extents. Selecting a file must not require changing pages or pressing a separate Show button.

Provide file filtering, user-area identity and recorded record counts in a narrow file list. Referenced blocks appear in the detail table. Preserve zoom and Fit whole disk. Selecting a block reveals inline details and the Physical sectors action where verified mapping is available. Blocks represent filesystem allocation blocks, not individual sectors. Reserved system tracks remain outside the allocation map.

Retain directory, allocated, unallocated, unknown and conflicting-reference states, including textual explanations and distinguishable selection outlines. The illustrative screenshot shows only a subset of these states; it does not authorize dropping the others. Allocation does not establish correct contents, and unallocated does not mean blank.

## Details and navigation

Use two main pages: Structure and Findings. The Structure page keeps the map, file list and details visible together. Inside the right details pane, provide one file-record table with extent metadata and referenced block numbers; the map and file list remain visible, and selecting a file immediately updates its highlights and detail records.

Preserve access to every directory slot, including unused/deleted records, through Show all directory slots or an equivalent explicit option. Retain extent records, allocation states and block references. Keep selected-block state and owners beside Inspect sectors… below the table. Show the action only for a selected block; explain when verified mapping is unavailable. Exact directory references belong under Technical evidence. Keep all existing evidence and navigation capabilities available.

Keep file/block selections linked across details subviews and main pages. Preserve each view's scroll position, map zoom, filter and pane sizes. Use Ctrl+Left/Right to switch main pages, with Ctrl+Tab and Ctrl+Shift+Tab as alternatives; bare arrows retain normal table/map navigation. Technical evidence and image details may be collapsed; reload and byte inspection remain available. Findings remains a separate main page.

## Review constraints

The mockup's filenames, geometry, block numbers and sizes are illustrative, not fixtures or evidence. Use actual inspected data in the implementation. Preserve existing source protection, working-image identity, read-only restrictions and uncertainty handling. No repair action is introduced by this design.
