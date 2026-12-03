# 2.3.0-rc1 combined candidate qualification

All five combined staged candidates passed: macOS ARM64, Windows ARM64 and x86-64, Linux ARM64 and x86-64. Each ran the focused GUI suite (26 QtTest passes), seven backend groups, 33 WordStar formatting checks, and moved-package checks using paths with spaces and Unicode. Original documents and images remain unchanged. Historical sample documents are private and are not included here.

macOS used native ARM64; Windows and Linux used ARM64 virtual machines. Windows x86-64 ran under emulation and Linux x86-64 under QEMU; native x86-64 hardware is not claimed. Qt is 6.12.0 except Linux x86-64 (Debian Qt 6.8.2).

Application binaries identify commit 27341be9e7686a8f2353b902b379a3f401143fa0 and version 2.3.0-rc1. Subsequent packaging and renderer fixes are committed through 32f44dd; per-target build records retain actual binary and input hashes. The renderer includes Windows scalable-font, fractional-metric and Unicode-path fixes. The shared GUI regression verifies keyboard behavior as part of viewer checks; a broader UI keyboard-shortcut audit is deferred until after 2.3.

These records qualify the staged combined candidates. Final portable wrappers, matching source companion and checksums remain release gates. PR #113 and the packaging PR require review/merge before final version stamping and publication. No tag or public release has been created.
