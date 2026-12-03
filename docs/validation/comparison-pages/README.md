# Four-page physical comparison preview

macOS ARM64: four focused GUI methods plus setup/cleanup passed (6 QtTest passes). Native Cocoa checks for comparison and page-state preservation plus setup/cleanup passed (4 QtTest passes). All 11 backend comparison tests passed, including the independent ImageDisk comparison check.

Checks cover four-page and Ctrl-arrow navigation, ordinary table arrows, wraparound, independent duplicate observations, 4 KiB payloads, difference highlights, common fitting, linked/independent scrolling, per-filter evidence selection, preserved cached inspector/byte state, inventory loading while hidden, and source-change invalidation. Both original captures and the active working image remain unchanged. The shared source and filesystem inspectors also passed regression checks. Native captures of all four pages were visually reviewed. Windows and Linux qualification is pending.

The preview-only launch driver reuses the normal main program and compiled UI components, adding automatic opening of the existing sample comparison after startup. It is not part of the shipping application. The preview is isolated by bundle identifier and title from the 2.3.0 release.
