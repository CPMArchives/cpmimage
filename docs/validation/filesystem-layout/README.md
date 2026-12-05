# Combined filesystem layout preview

The Structure page places the whole allocation map above a file list and a right-hand detail pane. File clicks highlight all referenced blocks and display cached extent records from the same verified revision. The existing directory/extent/block views, complete directory slots, references and physical-sector links remain available. Findings calls the existing read-only checker with the inspected working-image revision.

Ten focused GUI methods plus setup/cleanup pass: 12 QtTest passes on the offscreen backend and 12 on native macOS Cocoa. Checks cover linked file selection, same-named files in different user areas, multiple extents, zoom, stale/partial snapshots, complete directory slots, block/extent/slot navigation, real checker integration, physical-sector mapping, Findings links, and the comparison-page regressions. Windows/Linux qualification is pending.

The signed preview runs at /tmp/CPMWorkbenchFilesystemLayoutPreview.app and the user has reviewed the combined layout with their own disk. The initial Directory / Extents / Blocks selector is under review: filtered Directory and Extents are redundant for a selected file. A proposed follow-up combines these records, adds referenced block numbers and keeps block states/references inline when a map cell is selected; that follow-up has not been implemented.
