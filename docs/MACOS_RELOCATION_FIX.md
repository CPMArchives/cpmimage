# macOS LibDsk relocation correction

2026-12-01, macOS ARM64.

The installed v2.1 helper and eight cpmtools executables referred to a
LibDsk dylib in /tmp/cpmimage-v20.4Oq9VJ. The app contained the required
library in Contents/Frameworks, but those executables did not use it.
The main executable also retained an absolute Qt build search path.

macos_dependencies.py now relocates every bundled LibDsk load using a path
relative to the consuming binary, removes absolute runtime search paths,
and rejects non-system absolute dependencies and missing loader-relative
libraries. package-macos.py runs relocation after staging all utilities
and audits before signing. audit-macos.py uses the same checks.

Validation:

- The original app was rejected by the audit.
- The repaired and re-signed app passes dependency auditing of 84 Mach-O files
  and deep, strict signature verification.
- A real compiled helper and nested CLI utility run with a bundled library
  after their original build directory has been deleted. The regression
  also rejects a missing library.
- The packaged broker loads 148 disk definitions, opens the independent IBM
  3740 fixture, and exports TAIL.BIN with the expected SHA-256 while the source
  image remains unchanged.
- The repaired installation passes the dependency audit and /cpmls listing.
- A local corrected DMG has been prepared. The installed original is backed up
  alongside that review DMG. GitHub release assets have not been replaced.

- Maintainer confirmed OCC1-001.RAW and OCC1-001.IMD both open using the
  osborne1 definition, each listing 44 files and 2/185 KiB free.
