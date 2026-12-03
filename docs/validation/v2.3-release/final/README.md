# Final 2.3.0 release verification

The five exact application builds identify version 2.3.0, channel Release, application source commit `210fa864409ec3c0da093d9f2164a299d76d1361`. Each passed 26 QtTest cases, seven backend groups, 33 WordStar checks and moved-package verification. Windows x86-64 and Linux x86-64 use emulation; native x86-64 hardware is not claimed.

The Windows single-executable downloads and Linux self-extracting downloads passed diagnostics, CLI export, bundled Unicode-path WordStar rendering, and package checks with poisoned Python settings and an empty caller PATH. The macOS DMG passed container verification, mounted read-only package checks, signature verification and Unicode-path WordStar rendering. Package/source immutability, no-overwrite behavior and final-track exports passed.

Final Linux wrapper verification found two older PATH assumptions. Commits `441ef10` and `eed7b11` refresh extraction and entry launchers; the application and renderer binaries are unchanged. Linux records include the refreshed launcher hash/revision. Exact staging source for the other platforms is retained in the source companion. Source verification matches all tracked application files, locked source archives, Debian Qt checksums and 427 prepared renderer files. Private historical documents and rendered samples are excluded.

All five downloads are prepared. Publication and tagging remain separate from these checks. The final source archive and checksum manifest are assembled beside the downloads and verified after assembly.
