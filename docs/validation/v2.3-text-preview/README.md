# Automatic high-bit text preview regression

The reported BACKUP.MAC is readable assembler source with nine high-bit bytes. Its unchanged bytes are identified in sample.json; the third-party file is not redistributed. The viewer now checks ordinary text first and then whether ignoring the high bit gives readable text. Recognized high-bit text starts in Text with Highbit ON. Valid UTF-8 remains unchanged. Binary control data remains in Hex. Explicit Text mode renders unsupported bytes as escapes instead of refusing to show the file.

The focused fileViewer GUI regression passed on native macOS ARM64, Windows ARM64 and x86-64, and Linux ARM64 and x86-64. The x86-64 targets run through Windows emulation and QEMU. macOS also runs with an independent synthetic marked assembler sample; all five targets run with the actual BACKUP.MAC bytes imported into a private test image under the test's .MAC filename. The test does not depend on an extension whitelist.

Each run checks automatic mode selection, high-bit on/off, original Hex values, valid UTF-8, binary defaults and Hex widths, Ctrl-Z display handling, empty files, focus/independent windows and byte-for-byte unchanged source image contents. macOS uses Qt offscreen to avoid covering the maintainer's session. Source fingerprints match the tested files.

The separately staged /tmp/CPMWorkbenchV23TextPreview.app was signed, verified and launched using a private Teletek IMD copy. The recognition is a display interpretation, not an assertion of historical file integrity or a repair. Original/export bytes are unchanged.
