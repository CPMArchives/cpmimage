Side-by-side physical capture comparison
=========================================

macOS local preview validation: 11 backend tests passed; four GUI checks plus setup/cleanup passed; the focused layout capture check passed. Both source columns and embedded inspectors were visually inspected using offscreen captures. Tests verify byte highlighting, switching views, independent source identities, focused track/sector selection, inline sector bytes, matching rows and unchanged source captures/working image. Reads are queued through the existing single-operation reader. Windows and Linux qualification remains pending.

Compact layout follow-up: all four GUI checks plus setup/cleanup passed. The comparison check also verifies collapsed source details and sector-table height of at least 150 logical pixels at a 1100 × 700 window size. The captured compact disk view was visually inspected.

Fit-to-pane follow-up: four GUI checks plus setup/cleanup passed. The comparison check verifies common font sizing, font reduction after resizing smaller, a readable lower bound, restoration of the standard font, unchanged byte text and preserved difference highlights.

Approved Capture A/B layout: the final focused GUI check and 11 backend tests passed. The GUI check verifies bold filenames, normal Capture A/B headings, hidden full paths, fitted text and unchanged originals. User confirmed the native macOS layout and fitting in the capture-ab preview.
