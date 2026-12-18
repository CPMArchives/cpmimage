# BetterW/B 2.6.0 release qualification

December 19, 2026 · [Published release](https://github.com/CPMArchives/cpmimage/releases/tag/v2.6.0)

The feature freeze began at `cfccdfc`. The [release notes](../../RELEASE_NOTES_v2.6.md)
describe the scope. The [checksums](SHA256SUMS.txt) identify the five release
builds and corresponding source. The [test matrix](qualification.json) records
the platform, binary identities, workload timings, passed cases and earlier
failed attempts. The [collection results](collection.json) identify inputs by
SHA-256 without including disk contents or local paths.

## Changes during qualification

- [Molecular Series 9](https://github.com/CPMArchives/cpmimage/pull/179).
  A labelled two-sided disk with extra unidentified samples could lose its
  verified alternating reading. The broker now checks that a known complete
  file spans both sides and distinguishes the traversal before accepting that
  reading. It also rejects an oversized interpretation that consumed the
  unaddressed tail. All three captures reopened as `22disk-sie2`. All 14 files
  and the boot bytes matched. Recovery and Xerox controls passed.
- [Windows UTC timestamps](https://github.com/CPMArchives/cpmimage/pull/180).
  On the Pacific-time guest a January 1 import at midnight UTC was stored
  eight hours early on both Windows targets. The 2.5.1 x64 helper reproduced
  it. The Windows helper now reads UTC file times from the open handle.
  A new regression assertion checks the raw CP/M Plus directory slot before
  reopening. All five builds stored and reopened January 1, 2021 00:00 UTC
  (`5b 3d 00 00`) and July 1, 2021 12:34 UTC (`10 3e 12 34`).
- The terminal-sample test had an expectation superseded by the different-size
  rule in `a964282`. It now verifies the retained byte count for a healthy
  short record outside the nominal region and rejects a healthy nominal-sized
  record or a mismatched address. This correction affected tests only.

## Release builds

| Target | Application revision | Execution |
| --- | --- | --- |
| macOS ARM64 | `bcab9f3` | Apple silicon, mounted DMG and staged bundle |
| Windows ARM64 | `f0da89b` | Windows 11 ARM64 guest |
| Windows x86-64 | `f0da89b` | Windows 11 ARM64 guest with x64 translation |
| Linux ARM64 | `bcab9f3` | Debian 13 ARM64 guest |
| Linux x86-64 | `bcab9f3` | Debian 13 under QEMU, plus native x64 checks below |

The source archive at `2f1cd02` includes both helper source revisions, the
verified upstream archives, local patches, licensing materials, build records
and a per-file manifest. The Windows fix changed code guarded by `_WIN32`
and a test. The macOS and Linux packages retain the revision actually built.
All 3,473 listed source files were checked after archiving.

The macOS dependency audit covered 86 Mach-O files. The DMG passed verification
and mounted application checks. The signature is ad hoc and the app is
unnotarized. Windows uses the existing portable launcher with the new
seven-size icon resource. A clean launcher relink lacked the static Microsoft
runtime library. The application and helper were rebuilt for each Windows
architecture. Each Linux and Windows executable passed isolated installation
and diagnostics. Checks across all targets covered the release version and
architecture, three binary exports, 20 rapid exports, six final-track cases,
six format-editor cases, interpreter isolation and unchanged package and input
hashes.

## Regression coverage

Each target passed 62 desktop test functions covering 69 cases. The 24 backend
groups cover 294 cases on macOS and Linux and 293 on Windows. The omitted
Windows case uses a POSIX executable shim to simulate an incomplete extraction.
macOS passed 192 further checks in 23 groups, including independent filesystem
creation with unmodified RAW cpmtools 2.23 and the cancellation test with a
relocatable helper. All five matched the [56 SIG/M file references](../v2.6-catalogue/sigm-file-references.json)
on volumes 001, 006 and 008. The historical archive test used the pinned
[80un Crunch sample](https://github.com/avwohl/80un/tree/29f48645fbc60589f17895bc3db275232b6deb49/tests/samples/crunch).

- The matrix keeps successful checks on unchanged components from the frozen
  build (`results`), the recovery fix (`verified`), and the Windows time fix
  (`corrected`). The remaining labels identify focused reruns. Earlier failure
  codes remain for traceability. For a failed group only individually passing
  desktop rows count. The newer package checks always supersede earlier ones.
- The first package checks watched a shared scratch folder while other tests
  were writing there. Each final executable was checked in its own folder.
  The initial Windows test runner lacked Qt test libraries on its path and a
  supplemental attempt lacked the platform plugin path. The isolated reruns
  used the matching Qt test installation and deployed plugins. Linux WordStar
  and workspace cases ran with the renderer and historical fixture present.
- The mixed-layout warning after an Osborne export missed one Windows ARM64
  check under load. The final Windows ARM64 build passed the historical case
  and four further historical/blank pairs with the original deadlines. The
  earlier intermittent failure has no confirmed cause.
- Windows standalone cpmtools is RAW-only and rejects the optional `-T` switch
  used by the independent container test. The Windows broker passed the
  create, save, reopen and payload comparisons with that external step disabled.
  macOS ran the independent container checks with LibDsk. The UTC controls
  used an independently formatted CP/M Plus image on every target.
- [Native x64 recognition](https://github.com/CPMArchives/cpmimage/actions/runs/50345902772)
  took 574.9 ms for the blank side with 345 weak candidates and 125.3 ms for
  SIGMV008. [Native Debian desktop checks](https://github.com/CPMArchives/cpmimage/actions/runs/50346436332)
  passed side browsing, the format picker and save in 1.620, 4.304 and 0.494
  seconds. The emulated picker exceeded 60 seconds. No deadlines were
  increased. The native runner exercised the same application sources,
  while the actual Linux x64 portable was checked in the guest.

## Collection comparison


The Mac comparison covered 289 groups (188 verified, 95 unverified and
six damaged) across 857 image files, with 852 distinct SHA-256 values.
Each version used its own catalogue, broker and helper. Both used the same
Python 3.13 interpreter and the same read-only inputs. The comparison checked
source and sibling hashes before and after each group and normalized known
format aliases. All requests returned, with no timeouts or source changes.

| Container | Files tested | 2.5.1 with directory entries | 2.6.0 with directory entries |
| --- | ---: | ---: | ---: |
| RAW | 286 | 199 | 208 |
| IMD | 284 | 194 | 204 |
| TD0 | 287 | 195 | 205 |
| Total | 857 | 588 | 617 |

All 588 retained a populated reading. Across the 601 files with any previous
candidate, none lost every candidate. No retained definition returned a lower
directory count. The 29 additional populated readings span ten disk groups,
including the three VT180 disks. These are detection results. Multiple layouts
can yield plausible directories and the count alone does not verify files.

Three TRS-80 RAWs lost the competing research readings `trse` or `trsf`. The
verified `trs5` reading kept the same 54, 7 and 39 entries for `cpmpm816`,
`lifeboat` and `trsiilbt` respectively. Both versions returned the same
TeleDisk format error on `pc-tech.td0`.

### Independent byte checks

The packaged Mac reader opened 475 of the 478 images with external byte
references. Every one of 14,504 exported files and all 469 applicable boot
regions matched the reference hashes. These counts include separate captures
of the same disk. The remaining three captures are the same Kaypro disk.

**Known limitation.** Direct opening of `kpii/kii-blnk` in RAW, IMD and TD0
rejects trailing records on both 2.5.1 and 2.6.0. The original 40 tracks were
identical across the three inputs (204,800 bytes). An independent extraction
from a private copy of that region matched the archived `00D.COM` and boot
hashes. No trailing data was stripped from an original and the rejection
rule remains in place.
