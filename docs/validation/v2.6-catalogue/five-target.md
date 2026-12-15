# Expanded catalogue qualification, December 15, 2026

The five staged 2.6.0 Preview targets reproduced the 656-entry catalogue and
accepted its 365 executable definitions. All three SIG/M volumes retained a
single populated interpretation, `ibm-3740`. Every exported file matched the
expanded archive. Linux x64 under QEMU exceeded the GUI deadline on two
isolated searches in the initial runs. The [helper follow-up](#posix-helper-follow-up)
brought both below 30 seconds. Native Linux x64 latency remains open.

## What ran

The application and Qt tests were built from `6a9fde9` with existing target
runtimes and helpers. The second pass staged the revised broker and extent
code alongside those binaries. The [results](five-target.json) include
binary, input and test hashes, build identities, initial failures, final
return codes, elapsed times and package checks. The roadmap hash refers to
the staged copy before this report. These were development builds.

- macOS ARM64 ran locally. The Debian ARM64 guest ran the Linux builds under
  Xvfb, using QEMU user emulation for x64. The Windows 11 ARM64 guest ran
  ARM64 and emulated x64 builds. Before building, removing 24 older Workbench
  extraction caches increased free Windows space from 152 MB to 1.75 GB.
  The two newest caches were retained. Free space was 1.72 GB after cleanup.
- Each target ran 34 backend tests and five Qt tests, with no skips, plus
  generator and staged-package checks. These covered provenance, overrides,
  aliases, research holds, separate media choices, recovery, extent continuity,
  live preview, stale replies and the short-RAW picker. Package checks covered
  three exports, 20 rapid exports, six final-track cases and six editor cases.
  Source and package integrity checks passed.
- The catalogue returned 657 choices including the boot-derived Amstrad option.
  All 286 research holds and five unsupported entries stayed outside automatic
  trials. Catalogue classifications stayed unchanged. Of the 656 definitions,
  22 are image-verified, 484 are provisional and 150 have no recorded
  Workbench verification.

## Recognition controls

| Original | Source bytes | Missing from nominal extent | Files | Exported bytes |
| --- | ---: | ---: | ---: | ---: |
| SIGMV001.DSK | 132,992 | 123,264 | 11 | 116,608 |
| SIGMV006.DSK | 256,128 | 128 | 20 | 236,800 |
| SIGMV008.DSK | 256,256 | 0 | 25 | 234,624 |

The [December 8 controls](../sigm-picker-regression/README.md) supplied
the image hashes and expected file counts. The broker inspected copies under
the same anonymous filename, accounted for all 365 candidates, previewed
each directory and opened it explicitly. Each IBM 3740 result was clean.
No Amstrad candidate appeared. Volume 008 also retained two empty candidates,
`22disk-mol3` and `scp640`. Initial and revised runs agreed. Source hashes
were unchanged.

The [file references](sigm-file-references.json) record sizes and SHA-256
digests from the corresponding expanded archive folders `sigmv001`,
`sigmv006` and `sigmv008`, independently of the Workbench exports. The
two-digit prefix identifies the CP/M user. Volume 008's `00SIG/M.LIB`
corresponds to the archive's `SIG_M.LIB`. The test uses neutral output
filenames and checks all 56 files (588,032 bytes) per target. Two final-track
exports also matched the [saved POSIX results](../2026-11-10/final-track-corpus.json).
The original volumes and expanded files remain outside the repository.

The empty IBM 3740 control yielded 44 weak candidates and an explicit
unidentified result. Two equivalent external definitions supplied in reverse
alphabetical order produced the same ambiguous result twice, with `alpha`
ahead of `beta`. These are targeted false-positive checks. The full archive
comparison remains a release checkpoint.

## Findings and timing

Both Windows pickers initially lost the expected Seiko label because the
broker decoded UTF-8 provenance using the system code page. It now requests
UTF-8 explicitly. A regression check covers the middle dot in the label.
The generator and expanded test also needed explicit sibling import paths
under isolated Python. Initial macOS write checks lacked access to ownership
locks and passed with normal lock access.

The prior sector ordering repeatedly searched a growing list, including on
a 32,768-sector track. Sequential orders now use a range. Other implicit
orders track occupied slots in a bitmap. Extent checks reuse the order, and
RAW inputs skip redundant recovery hashes when there are no physical records
or no sibling capture. The linked-capture validation path remains in place.
All 365 orders matched the reference calculation using explicit tables or
`compare_kraemer_catalogue.slots`. On macOS, the median CPU time for building
the orders alone fell from 4,616 ms to 0.219 ms over three trials. This
measurement excludes filesystem probing and file I/O.

Times are in seconds except for cancellation, which is in milliseconds.

| Target | Startup | Cancel (ms) | Empty | SIGMV001 | SIGMV006 | SIGMV008 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| macOS ARM64 | 3.09 | 6.7 | 17.45 | 3.82 | 3.95 | 16.10 |
| Windows ARM64 | 1.85 | 85.1 | 7.69 | 2.37 | 2.26 | 6.61 |
| Windows x64 emulated | 2.74 | 219.0 | 11.51 | 2.84 | 2.86 | 9.70 |
| Linux ARM64 | 0.70 | 4.5 | 4.66 | 1.27 | 1.20 | 3.69 |
| Linux x64 QEMU | 14.93 | 471.7 | 95.96 | 26.56 | 20.90 | 48.40 |
| Linux x64 QEMU, isolated | 4.99 | 343.2 | 36.63 | 7.99 | 8.53 | 30.22 |

Startup includes the first catalogue response, about 669 KB within the 2 MiB
limit. Cancellation was requested 50 ms after dispatch. The cancellation
column measures time from the request to a cancelled reply. A fresh catalogue
request then returned the same rows. Recognition times cover the broker round
trip. The [results](five-target.json) also record preview and reload times.

The matrix used single samples with concurrent qualification jobs. To
check the effect of load, macOS also ran the same workload in original,
revised, revised, original order after the Windows guest shut down.
SIGMV006 took 4.95 and 4.30 seconds originally and 1.51 and 1.36
seconds with the changes. The full-length SIGMV008 took 8.36 and 7.91
seconds originally and 4.61 and 5.23 seconds with the changes. These
observations describe this test machine.

The Qt window starts a 30-second deadline per request. The broker tests
allowed longer so slow responses could be measured. The emulated Linux x64
run exceeded 30 seconds on the empty control and SIGMV008. Both still
exceeded the deadline after the other qualification jobs finished.
Check both cases on native Linux x64 before release. The application
deadline is unchanged.

## POSIX helper follow-up

The broker launches a separate guard with each native helper on macOS and
Linux. Previously the guard started Python with site initialization, loaded
the subprocess module and checked for completion every 20 ms. Even small
directory reads could pay the full polling interval. With hundreds of
definitions this affected both catalogue searches and exports.

The guard now skips site initialization, launches the resolved executable
with `posix_spawn` and waits for exit using `waitpid`. A 20 ms timer checks
for parent death during that wait. The guard requires its own process
group, so cancellation and broker termination can still stop the group.
Windows continues to use Job Objects. No changes to candidate limits,
ranking, read-only review, or GUI timeouts were needed.

| Target and run | Startup (s) | Cancel (ms) | Empty (s) | SIGMV001 (s) | SIGMV006 (s) | SIGMV008 (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| macOS ARM64 before | 0.59 | 3.5 | 5.31 | 1.20 | 1.21 | 4.08 |
| macOS ARM64 after | 0.40 | 1.7 | 2.01 | 0.47 | 0.47 | 1.52 |
| Linux ARM64 after | 0.27 | 0.6 | 1.08 | 0.25 | 0.24 | 0.78 |
| Linux x64 QEMU earlier isolated run | 4.99 | 343.2 | 36.63 | 7.99 | 8.53 | 30.22 |
| Linux x64 QEMU after | 4.03 | 162.9 | 22.63 | 5.38 | 5.36 | 16.74 |

These are single measurements. The macOS comparison used the same runtime
and helper before and after the change. Linux used a rebuilt helper and the
earlier isolated results above as a reference. The tests measured individual
broker requests, not the elapsed time of the whole test suite. Native x64
hardware and packaged release builds remain separate checks.

Each of the three targets passed 15 broker tests, two catalogue tests and
one full SIG/M export test without skips. The [test record](posix-guard.json)
includes timings, input hashes and recognition results. All 365 automatic
candidates were accounted for. The empty disk yielded 44 weak matches and
the tie test kept the same ordering. Only `ibm-3740` returned populated
directories for the three SIG/M volumes. All 56 exports matched the
independent reference sizes and hashes.

Broker checks covered cancellation and reuse, orphan cleanup and normal
and signal exit codes. An older oversize test also failed on the unchanged
baseline. The revised cases check that one extra sector is preserved under
read-only access and that partial sectors and tails longer than one track
are rejected. On macOS the two offscreen Qt checks for catalogue status
and short RAW recognition also passed.

## Reproduction

Set `CPMIMAGE_ROOT` to the staged directory containing `prototype` and
`fixtures`, `CPMIMAGE_PYTHON` and `CPMIMAGE_HELPER` to its runtime and helper,
and `CPMWB_SIGM_DIR` to a directory containing the three original DSKs.
Use the target's normal library paths and a writable private home directory.
From the checkout run

```sh
"$CPMIMAGE_PYTHON" -I -B tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER" --check
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p broker_check.py
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p catalogue_workload_check.py
"$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p sigm_exports_check.py
```

Without the SIG/M directory the external tests skip. A qualifying run
requires both external tests to execute. Use the five Qt method names in
`gui_cases` with the matching `gui-check` build and source root. For the
remaining backend suites see `backend_cases` in the results.
