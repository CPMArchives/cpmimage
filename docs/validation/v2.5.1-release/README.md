# Workbench 2.5.1 patch qualification — December 14, 2026

**PASS** on macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64.
Application revision: `42125483eb6f9df0c542767717fd878e4b01e0a0`, Release, 2.5.1.
Later release commits add documentation/evidence only; application code is unchanged.

## Scope

The only application change since v2.5.0 is PR #144 (`26bd2d9`): retain populated,
accepted reading candidates in the default interpretation list despite nominal
extent mismatch, provided their definition digest matches and findings are current.
The synthetic regression waits for asynchronous compatibility results, verifies
IBM-3740 remains selected and preserves exclusion of an unrelated too-small format.
The source/backend/catalogue/runtime/helper/utilities/renderer are unchanged from
v2.5.0; reuse its five-target qualification for unaffected behavior. No 2.6 layout,
expanded-catalogue or VDK research features are included.

## Checks

Each Windows/Linux OS records 17 passing build, GUI, backend and package groups
across two architectures. Each architecture passes the new short-RAW regression,
existing picker rank/rejection, live interpretation, stale preview/closure and
physical-only opening tests, plus the format-preview backend suite. Portable
packages pass Release/version/revision identity, isolated-environment checks,
byte exports, final-track fixtures and source/package preservation checks.

macOS passes the same five GUI functions with the bundled Python runtime, package
checks and the dependency audit for all 86 Mach-O files. The first GUI invocation
used host Python and failed the physical-only test; rerunning the same executable
with the intended bundled runtime passes all five (macos-gui-final.txt). The signed
DMG passes verification and mounted-app diagnostics. Signing is ad hoc, with no
notarization claim. The macOS recipe reuses the qualified v2.5.0 package, replaces
the GUI executable/identity/docs, deploys and relocates dependencies, then signs the
whole bundle. No dependency versions changed.

The Windows VM exhausted disk space while staging x86-64 after ARM64 passed.
Disposable v2.5.1 staging/cache/object files and redundant prior-release download
copies were cleared; the already built x86-64 executable then passed all remaining
checks. Build results and ARM64 results were retained. resume-windows.py records
the continuation. No original image, user settings or VM security/network settings
were changed. Windows x86-64 uses ARM emulation; Linux x86-64 uses QEMU/binfmt.

See windows-result.json, linux-result.json and the per-target logs/manifests.
Guest artifact SHA-256 and length manifests are checked after file transfer,
before publication. Complete corresponding source reuses the hash-verified v2.5.0
source input archives and retains current source plus build recipes and evidence.
Checksums accompany all five downloads and corresponding source.
