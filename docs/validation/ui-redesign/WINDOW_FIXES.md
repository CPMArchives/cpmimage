# Inspector labels and native window close controls

December 3, 2026: selected-track labels now reserve their text rectangle before regular axis labels are placed. Regular labels that would intersect it are omitted. Labels stay inside the map and full track coverage remains fitted, including dense inventories.

Standalone physical inspectors are no longer shown by their constructor. Their owning window registers and configures modality before the initial show; asynchronous loading begins on the next event-loop turn. Registration also safely hides and restores an already visible dialog when changing its parent/modality. Embedded comparison inspectors retain their existing behavior.

An unsaved format draft still prevents closing its owning workspace until reviewed; it does not prevent unrelated inspectors from closing. Native QtTest checks click FSI Close, use native dialog close, retain the dirty draft, and verify workspace-close protection. All eight QtTest entries passed, including setup/cleanup. Existing source/byte/comparison and detach/draft tests were included. Axis rectangles were checked at 77 and 512 tracks.

The external preview launcher now opens an unchanged catalogue definition. It no longer duplicates/renames a definition at startup, which previously manufactured an unsaved draft even without user edits. It selects track 48 only for visual review; sources remain unchanged. The launcher injection is recorded in preview-startup.cpp and is not part of the shipping application entry point.
