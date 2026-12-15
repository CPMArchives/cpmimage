# v2.6.0 Preview qualification • December 14, 2026

**All five targets passed** after the targeted follow-ups below. Each completed
41 backend cases, six GUI cases and the package checks with no skips.
The checks cover explicit OUTBACK profiles, RAW hypotheses, preservation on
Save As, existing side orders and the expanded catalogue. The [historical comparison](../historical.md)
covers Xerox 16/8 traversal on temporary address-normalized images. It leaves
automatic recognition and writing of those TD0 captures open.

The [results](results.json) record the shared case names, package checks,
input hashes and target-specific diagnostics, binary hashes and exit codes.
The application revision was `c991723d8d6bf3dd6eb3e0fb1b066d9804bbdc81`.
Follow-up changes affected the offline catalogue builder (`bc17ffc`), tests and documentation.
The generated catalogue, metadata and runtime code stayed identical.

## Environment

| Target | Execution | GUI checks |
| --- | --- | --- |
| macOS ARM64 | Native, locally signed app | Qt offscreen |
| Windows ARM64 | Windows 11 ARM guest | Windows Qt platform |
| Windows x86-64 | x64 emulation in that guest | Windows Qt platform |
| Linux ARM64 | Debian 13 ARM guest | Xvfb |
| Linux x86-64 | Cross-built, QEMU user emulation in that guest | Xvfb |

Each target used a fresh application and GUI test build, the current backend
and catalogue, and previously staged dependencies from 2.5.1 on macOS and
2.5.0 in the guests. The package check ran against the staged executable.
The backend tests ran against the corresponding source with the staged helper
and Python. The application diagnostics confirmed architecture, completeness,
version, channel, revision and resource root. The staged files listed under
`inputs_sha256` matched the source. This is focused Preview qualification.
It does not cover distribution installers or the release corpus comparison.
Wall times include emulation and concurrent tests and should not be used to
assess interactive performance.

## Reproduction and coverage

Run from the application checkout. Set `APP` to the staged executable and
`REPORT` to an output path. Set `CPMIMAGE_ROOT`,
`CPMIMAGE_HELPER` and `CPMIMAGE_PYTHON` for the target. Set the two
[historical Xerox and Ampro variables](../historical.md#reproduction) plus
`CPMWB_AMPRO_TD0` and `CPMWB_BONDWELL_TD0` for the original captures.
Keep the target Qt and helper libraries available to the test executables.

```sh
for group in outback outback_ampro outback_xerox side_order raw_layout disk_format_broker expanded_catalogue
do
    "$CPMIMAGE_PYTHON" -I -B -m unittest discover -v -s prototype/tests -p "${group}_check.py" || exit 1
done
"$CPMIMAGE_PYTHON" -I -B tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER" --check
"$CPMIMAGE_PYTHON" -I -B packaging/scripts/check-package.py "$APP" \
    --fixture fixtures/ibm3740-independent.raw \
    --final-track-manifest fixtures/final-track-manifest.json --report "$REPORT"
```

Use the six names under `gui_cases` as arguments to the target `gui-check`.
Check for zero skips. Qt setup and cleanup are excluded from the six.
The backend count includes inherited cases run by discovery, including one
grouped-track test exercised by both the RAW and side-order suites. The
package checks cover three reference exports, 20 rapid exports, six final-track
cases, six editor cases, environment isolation and unchanged inputs and packages.
For regeneration, also run the builder without `--check` in a private copy and
compare both resulting files against the staged SHA-256 values.

## Initial failures and targeted follow-up

- On Windows the standalone GUI test process initially lacked `Qt6Test.dll`
  (exit `0xC0000135`). Adding the matching build kit to the test process search
  path resolved it. The application package did not need a test dependency.
- On Windows the offline generator used the local code page to read a UTF-8
  master comment. That changed the master fingerprint. The corrected generator
  and both evidence tests ran on all five targets. Each regenerated catalogue
  and metadata file matched its tracked counterpart byte for byte.
- The historical Bondwell control expected Save As despite conflicting
  directory sizes. Both 2.5.1 and 2.6.0 report 128 entries in the recorded
  parameters and 64 in `bw14`. The updated test requires read-only refusal,
  no output file, all 23 expected file hashes and the full logical view hash
  from export evidence. Ampro still requires all 63 file hashes and a complete
  RAW Save As. Both original captures must remain unchanged.
- The initial Linux x86-64 side-order process reached the 900-second group
  limit during the ambiguity case. Two synthetic cases had completed. The
  corrected historical control passed separately, and the unfinished case
  passed alone in 687 seconds. Use individual test filters or a longer group
  timeout under QEMU.

Final counts include each corrected case once. Initial nonzero exit codes
remain in the results for traceability. Unchanged successful cases were
retained. The additional Xerox checks use the active directory allocations
on the 8-inch reference disk.
