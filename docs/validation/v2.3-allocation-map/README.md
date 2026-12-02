# Whole-disk allocation map qualification

Validated December 2, 2026. Development preview on branch `work/v2.3-allocation-map`; no release package was produced.

| Target | Result | Execution |
| --- | --- | --- |
| macOS ARM64 | 8 focused checks passed (10 QtTest results including setup/cleanup) | Native macOS 27.2, Qt 6.12; live preview also inspected |
| Windows ARM64 | 13 QtTest results passed | Windows 11 ARM64 VM, MSVC/Qt 6.12 |
| Windows x86-64 | 13 QtTest results passed | Windows-on-ARM x86-64 emulation in the same VM |
| Linux ARM64 | 13 QtTest results passed | Debian 13 ARM64 VM; Xvfb/XCB |
| Linux x86-64 | 13 QtTest results passed | Debian VM; QEMU user-mode x86-64 execution; Xvfb/XCB |

Windows and Linux each ran the eight focused map/inspector checks plus read-only IMD side browsing and the MILST-1/MICROLNK automatic-opening data cases. Counts include QtTest setup and cleanup. Tests cover fit-to-disk and resizing through 65,536 blocks; zoom and scrolling; mouse/keyboard block navigation; multi-extent file highlighting; same names in different user areas; conflicting references; interrupted/stale reads; and existing inspector/repair navigation. Tests use disposable working images and verify source preservation where applicable.

The JSON reports identify the GUI test executable and source-file SHA-256 values. All reported source-file hashes were compared with the host checkout before commit. Windows generated Qt caches were rebuilt after source staging; the final logs explicitly show the new allocation-map tests executing. Linux tests use the packaged Python 3.13 executable and helper. Existing v2.2.2 helper/runtime payloads were reused because this change modifies the GUI, not their implementations.

This is focused feature qualification, not a full release regression or native x86-64 hardware qualification. The map covers filesystem allocation space; reserved system tracks are explicitly outside it. Allocation and readability do not establish historical content correctness.
