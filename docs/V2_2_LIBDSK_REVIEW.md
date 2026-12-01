# v2.2 unified LibDsk upgrade — local review

Status: implementation and focused qualification complete; local review preview.
Not pushed, tagged or published. Full release-package assembly remains a separate
release review step. Evidence date: 2026-12-01.

## Dependency and behavior

Both the internal helper and the existing eight LibDsk CLI tools use 1.5.22.
The pinned official archive is 1,338,603 bytes, SHA-256
`810f800bcc7665f4c1b35e19aaecb35f3729b712ad1d807105059b4bdb1cf049`.
The earlier cached input was the exact decompressed upstream tar; its C/header
source contents were independently compared with the official download.
No legacy 1.4.2 archive is required by the new dependency manifest.

The upstream reader handles the TD0 FM track-head flag correctly. Standalone
CLI opens retain the upstream path and are not subject to Workbench's inventory
limits; the isolated helper opts into checked preflight before opening TD0. The three
problem archives now work with standalone dskid, and the helper retains original
sector evidence before the newer LDBS backend normalizes it. Neither a successful
CLI identification nor LDBS normalization establishes that damaged file contents
are reliable. Workbench retains its separate inspection and verified-import paths.

Local patches, applied consistently by the build recipes:

- `libdsk-1.5.22-workbench-inventory.patch`: port the bounded TD02 snapshot and
  strict verified inventory; validate header/comment CRCs and compression bounds,
  preserve missing payloads, repeated IDs and capture/checksum findings, and
  release each private snapshot on close. Original sector evidence is retained
  before LDBS conversion. Unsupported/multivolume inputs remain rejected.
- `libdsk-1.5.22-imd-explicit-mode.patch`: let the helper supply each explicitly
  verified IMD mode rather than accepting the upstream 250/300 kbps write guess.
  Ordinary calls retain the upstream default. All six mapped modes round-trip.
- `libdsk-1.5.22-windows-open-callback.patch`: correct the Windows NT WDM open
  callback signature for the current driver interface. It does not change image
  parsing; no physical device testing is claimed.

These are local Workbench patches, not upstream submissions. No upstream report
was sent: the FM-bit bug is already corrected in 1.5.22. Notices and source
companion inputs describe the current version and patches. The older patches
remain as repository history, not active build inputs.

The macOS shared dependency is now libdsk.5.dylib. Relocation and its regression
check were updated. Linux staging excludes leftover libdsk.so.3 files. Native
helper recipes force cpmtools bridge recompilation against the new headers.
`cpmwb /utility` dispatch remains unchanged. The user's `wb` launcher was read
but not modified; it continues to point to the installed application. The review
preview is separate and does not replace the installed app.

## Qualification

| Target | Runtime used | CLI suite | Helper suite | Explicit IMD modes |
| --- | --- | ---: | --- | --- |
| macOS ARM64 | Native macOS, Qt 6.12.0 | 32 checks passed | 39 passed | All six passed |
| Windows ARM64 | Native Windows 11 ARM64 VM | 32 checks passed | 21 passed, including modes | All six passed |
| Windows x86-64 | x86-64 execution under Windows ARM64 emulation | 32 checks passed | 21 passed, including modes | All six passed |
| Linux ARM64 | Native Debian 13 ARM64 VM | 32 checks passed | 21 passed, including modes | All six passed |
| Linux x86-64 | Debian x86-64 binaries under registered QEMU user emulation | 32 checks passed | 21 passed, including modes | All six passed |

The CLI suite executes every existing LibDsk selector with `-version` and
`-types`, checks all three unchanged TD0s with dskid, dskscan and a selected
CRC-flagged-sector read, verifies DSK/IMD/RAW payload round trips, and checks a
missing-file failure. ImageDisk/cpmtools selector lists are unchanged. The CLI
checks use the actual packaged dispatcher, not direct utility invocation alone.

The helper suites exercise read-only evidence, missing/ambiguous data rejection,
source/session preservation, RAW physical links, IMD/JV3/DMK Save and reopen,
filesystem findings, declined/mixed repair operations, and verified extent
repair Save and Discard. Source hashes and payloads match the prior findings:

| TD0 | Tracks | Sector records | Affected records |
| --- | ---: | ---: | ---: |
| RT-60A | 28 | 58 | 57 |
| OSMO-EMU | 6 | 20 | 19 |
| OSMOS-DD | 3 | 3 | 3 |

Additional native Mac checks:

- Four known-good Maslin TD0 imports, Save/reopen and independent file hashes.
- Existing edit suite, including the timestamp check against unmodified POSIX
  cpmtools; the final 39-test Mac suite has no skips.
- Seven focused Qt cases, plus initialization/cleanup: About/build metadata/clipboard,
  preview filename tabs, read-only TD0/status line, Physical Disk Inspector,
  read-only repair plan, reference-slot evidence and Save workflow (all passed).
- Packaged broker catalogue, three TD0 inspections and independent RAW export.
- Eight cpmtools executables rebuilt against the new library in the Mac preview.
- RAW geometry tests on failing/control 4 MiB images and the sparse 512 MiB image,
  extraction/write/read/full-image equality against the unmodified POSIX backend,
  plus explicit raw,ibm360 and libdsk:format paths. Explicit non-linear OUTBACK
  read/write offsets also passed for raw,ibm720 and libdsk:format ibm720.
- Relocated helper/CLI regression, 84-binary dependency audit, and ad-hoc code
  signature verification of the local preview.

The x86-64 checks above are emulated execution, not tests on physical x86-64
machines. Full native GUI suites were not rerun on Windows/Linux; their current
package dispatchers and migrated native helpers were exercised. The help table was added to cpmwb itself and verified in the Mac preview;
the user’s wb wrapper is unchanged. About uses the standard macOS application
menu role and Help on Windows/Linux, with Copy Details, build date/commit,
platform/architectures and dependency revisions. Preview titles identify v2.2;
Release titles keep the normal name. Release configuration rejects unidentified
or modified source revisions. The diagnostics output includes compiled build identity. No upstream 1.5.x writing-to-TD0 feature
is exposed through Workbench Save; the original archive-protection policy stays.

## Review and release boundary

The native Mac test harness uses the POSIX reference tools for timestamp checks
and LibDsk-enabled cpmtools for container interoperability; a RAW-only oracle
cannot validate IMD/DSK/JV3 inputs. Debian helpers were rebuilt from the current
source before the final passing runs.

The updated macOS preview is staged separately from /Applications, with all
three TD0s available for review. After acceptance, push a review PR. Assemble
and smoke-test all five final v2.2 release artifacts, collect matching source,
checksums and release notes, and obtain publication approval before tagging.
Post-v2.2 feature implementation remains governed by the roadmap's separate
milestone review gates.
