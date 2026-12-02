# Tab detachment and transfer qualification

Validated December 2, 2026 on branch `work/v2.3-tab-windows`. Development preview: `2.3.0-tabs3`; no release or remote push is implied.

| Target | Final result | Execution |
| --- | --- | --- |
| macOS ARM64 | 13 passed; 0 failures; 0 skips | Native macOS 27.2; Qt offscreen automated checks; macOS preview launched for review |
| Windows ARM64 | 13 passed; 0 failures; 0 skips | Windows 11 ARM64 VM; MSVC / Qt 6.12 |
| Windows x86-64 | 13 passed; 0 failures; 0 skips | Windows-on-ARM x86-64 emulation |
| Linux ARM64 | 13 passed; 0 failures; 0 skips | Debian 13 ARM64 VM; Xvfb/XCB |
| Linux x86-64 | 13 passed; 0 failures; 0 skips | QEMU user-mode x86-64 execution; Xvfb/XCB |

Counts include QtTest setup/cleanup and two automatic IMD-opening data cases. Logs record individual cases. Source hashes from all four guest results were verified against the host checkout after the final runs. Existing v2.2.2 helper/runtime payloads were reused; the change is in the GUI.

## Coverage

- Move a session while opening; retain its live reader and route subsequent title, recent-image and comparison behavior through its new owner.
- Transfer a privately edited image with an open allocation inspector; retain the highlight, selection, private bytes and cancellation behavior, export the edited file, and verify unchanged original source bytes.
- Detach the last tab with an unsaved format-editor draft; close the empty source, preserve the draft, and keep its close protection in the destination.
- Rebind owner-specific menus and toolbar actions after repeated moves without duplicate actions or old-window callbacks.
- Deliver press/move/release gestures through the tab bar, drop into another window, cancel with Escape, and verify mouse-grab cleanup.
- Reproduce three full cycles of detaching a tab, transferring the other tab into that new window, closing the old last-tab source, and detaching again from the new owner. No gesture case is skipped in the final suite.
- Preserve local reorder behavior and reject foreign tab MIME data. Tabs never cross process boundaries.
- Retain existing format-editor draft, allocation inspector, IMD read-only opening and Save workflow regressions.

The original native QDrag implementation was replaced after manual preview testing exposed tabs becoming stuck following repeated transfers. The final implementation explicitly owns and ends the mouse gesture and uses hit testing only among live Workbench windows. A transparent tab thumbnail supplies drag feedback. Keyboard/menu detachment is available through View → Move Tab to New Window.

This is focused feature qualification, not a complete release regression or native x86-64 hardware qualification. Automated gestures do not substitute for every physical input device/window-manager combination; the tabs3 preview remains available for manual review. File-path assertions use QFileInfo identity so Windows slash spelling does not create a false failure.
