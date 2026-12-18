# Expanded catalogue — first v2.6 increment

December 15, 2026. Preview development and qualification.

## Current master after layout consolidation

The [layout review](LAYOUT-REVIEW.md) consolidated four pairs. The master
contains 656 definitions with 365 executable layouts, 286 research holds
and five unsupported entries. The picker has 657 rows including Amstrad.
The [P112 kit checks](../v2.6-historical-import.md#p112) added RAW evidence
for two existing definitions. There are now 24 image-verified definitions,
484 provisional definitions and 148 without recorded verification.
The four former identifiers retain
their own source records and statuses in `layout_aliases`.

Three [media pairs and one CPMSIM preset pair](LAYOUT-REVIEW.md#separate-media-and-presets-that-share-raw-parameters)
have matching RAW parameters. The picker lists each choice separately and
shows the relationship and source disagreements. These links leave the
catalogue counts and verification statuses unchanged.

## RAW and IMD save checks

The [expanded qualification](CONTAINER-DAMAGE.md) covers 13 complete layouts
in both containers and exercises damaged copies of eight of them. The
[open-message review](OPEN-EXPLANATIONS.md) compares the reasons Workbench
reports with the evidence available during recovery. The original
five-target results below cover the first five layouts.

### Initial controls

December 17, 2026. All five complete [final-track controls](../../../fixtures/final-track-manifest.json)
passed the read, discard, save and reopen checks in both containers on all five targets.

| Bundled definition | RAW | IMD |
| --- | --- | --- |
| `ibm-3740` | Passed | Passed |
| `bettercpm-default` | Passed | Passed |
| `bcm2ss` | Passed | Passed |
| `bettercpm-ampro-little-board` | Passed | Passed |
| `bettercpm-mm-80t-ds-data` | Passed | Read-only by default. Passed with explicit ALT mapping |

The [test](../../../prototype/tests/container_evidence_check.py) verifies the
original fixture digest and adds a distinct byte pattern to reserved tracks
where present. It constructs IMD records in reverse sector order with both
literal and compressed data. It exports the final-track file and reserved
bytes, imports a new file on a private copy, discards the change and repeats
the import. It compares every saved byte with a prediction made independently
of the Workbench writer, including the directory, unaffected data, IMD
comment, addresses and sector encodings. Both files must export correctly
after reopening.

For the Tandy TRS-80 Model 4 control, the initial IMD edit must fail without
changing the image. The test then supplies the known order of heads 0 and 1
on each of 80 cylinders. This requirement applies to that test image.
The controls do not exercise truncated images or recorded errors.

The [results](../../../fixtures/diskdefs-container-checks.json) identify the
exact definition, fixture, source, exported file and saved image. The catalogue
builder checks the definition revision and reference export before including
a result. Pasted definitions, external catalogues and other layouts sharing
RAW parameters receive no synthetic save results. The tests leave historical
verification, recognition and write permissions unchanged.

Run `python3 prototype/tests/container_evidence_check.py` and
`python3 prototype/tests/expanded_catalogue_check.py` with the target runtime,
`CPMIMAGE_ROOT` and `CPMIMAGE_HELPER`. The Qt checks are
`expandedCatalogueExplainsStatusAndWithholdsResearchTrials` and
`diskFormatEditorRefreshesPickerAndPinsOpenImage`.

### Five-target results

The [qualification record](container-checks.json) lists 53 passing tests per
target with no skips. The tests cover ten container cases, ten expanded
catalogue checks, eight catalogue tests, two workload tests, one SIG/M
export test, twenty editor and broker checks and two Qt interface checks.
Each target matched all 56 [SIG/M file references](sigm-file-references.json)
across volumes 001, 006 and 008. Only `ibm-3740` yielded a populated directory
on each volume. Volume 006 offered only that definition.

The Windows 11 and Debian 13 Preview builds reported merge `f0eff08` and
passed application diagnostics. Both guests ran ARM64 natively and x64
under emulation. The macOS ARM64 results came from the local work on
`7881b40`, whose tree matches the merge. The Linux ARM64 Ampro draft test
initially lacked its reference manifest. After restoring the file from
the merged tree and checking its hash, that case passed on its own.

The emulated Linux x64 empty-image search took 30.54 seconds during
concurrent qualification and 21.35 seconds in isolation. Both returned
44 weak matches. The first exceeded the interface's 30-second deadline.
These timings measure individual broker requests. Native Linux x64
performance, installers and signing remain separate release checks.

## Previous master after the duplicate audit

The [duplicate audit](DUPLICATES.md) moved one synthetic IBM 3740 alias into
the GUI tests. The 660 remaining definitions include 369 executable entries,
286 research holds and five unsupported entries. The picker adds one
boot-derived Amstrad option, giving 661 rows.

## Previous master after the SCopy import

The [SCopy assembly](scopy/ASSEMBLY.md) added 56 provisional research
definitions to the previous 605. That assembly contained 661 definitions.
The picker listed 662 options including boot-derived Amstrad. The 370
executable definitions remained byte-identical.

## Previous master after the Kraemer import

The [duplicate review](kraemer/PEERS.md) reconciled the 11 groups from the
[615-entry assembly](kraemer/ASSEMBLY.md). Those 605 definitions
include 431 provisional, 22 image-verified and 152 without recorded verification.
The picker has 606 rows including boot-derived Amstrad.
The 370 executable definitions are byte-identical to the first increment.
The [conflict review](kraemer/CONFLICTS.md) added five source links and
explains the remaining discrepancies in the picker. The five-target
evidence below applies to the earlier increment. The [remaining match review](kraemer/MATCHES.md)
adds three more source links and prioritizes six sample requests.

The [SCopy comparison](scopy/README.md) reconciles 313 additional source
records. It adds 26 searchable layout aliases on 20 master entries. It
leaves the 605 definitions and their verification statuses unchanged.

## First increment

The generated default catalogue accounts for all 375 master definitions:
370 native-engine accepted executable definitions and five preserved unsupported
research entries (`trse`, `trsf`, `all1`, `JC`, `nkcmini`). Boot-derived Amstrad
remains a separate runtime option, making 376 visible catalogue rows.

Metadata records 22 image-verified, 201 provisional and 152 entries without
recorded verification. Verification requires matching active definition tokens,
source/proof hashes, an evidence path and no recorded transformed view. The exact
bundled text is fingerprinted; later changes or overrides invalidate its status.
Image-specific and unmatched association evidence is retained separately, not
promoted to a definition-wide or machine/model verification claim. These are
classifications of existing evidence, not new verified discoveries. The local
master and association ledger were not modified; no discovery sync is required.

Upstream identifiers are traced to the pinned cpmtools 2.23 archive by the
upstream index. This identifies origin, not unchanged semantics or verification.
22DISK and research attribution and assumptions remain in source comments and
metadata. Unknown directives are retained for editor review and excluded from
automatic trials; they are never silently stripped to make a definition run.

All three platform packaging recipes and both staging recipes include metadata.
The picker shows status and source notes; the editor shows catalogue status and
source/evidence references in its status tooltip. Existing saved records that
collide with newly bundled names retain precedence, with explicit override
findings and no inherited bundled status. New conflicting identifiers remain
refused. External catalogue selection stays independent.

## Validation

- Every executable entry accepted by the existing native cpmtools helper.
- Three expanded-catalogue tests: complete accounting/fingerprints; reproducible
  generation/native acceptance; actual broker research import, saved-name
  migration and external override status invalidation. See expanded-tests.txt.
- Existing catalogue suite: eight passed, including candidate ordering,
  precedence, sidecars, independent RAW layouts and Save As.
- Existing directory-preview suite: seven passed, including private edits,
  original-byte preservation and changed-source handling.
- macOS ARM64 Preview compiled successfully. Four focused Qt UI tests passed:
  status/research Apply gating, live preview, stale asynchronous replies and
  short-RAW candidate retention. See macos-gui.txt (six Qt passes including
  setup/cleanup; no skips).
- Cold local broker/catalogue load: see catalogue-load.json. Response is about
  341 KB, beyond the former 256 KiB GUI limit; catalogue responses now have a
  dedicated 2 MiB bound. Format trial replies retain their existing limits.
- Initial host-Python checks lacked jsonschema; bundled Python was used for
  final checks. Sandboxed write tests initially could not create ownership
  locks; affected suites passed with normal lock-file access.

## Reproduction

```
python3 tools/build_bundled_catalogue.py --helper /path/to/cpmimage-helper
python3 tools/build_bundled_catalogue.py --helper /path/to/cpmimage-helper --check
```

The generator never edits the master. Generated runtime definitions retain the
master's executable blocks; metadata retains complete unsupported blocks. Use a
Python runtime with the application's dependencies for broker tests.

## Five-target follow-up for the original 375 definitions

The [Preview matrix](../v2.6-outback/five-target/README.md) covers staged
packages, catalogue status, editor and picker behavior, and regeneration
through each target's native helper. The original Windows generator decoded
an em dash in the master with its local code page and changed the master hash.
The generator now reads UTF-8, writes UTF-8 bytes without platform newline
conversion and checks the exact output bytes. All five targets reproduce the
tracked catalogue and metadata. No definitions or statuses changed.

## Five-target follow-up for the current 656 definitions

The [December 15 results](five-target.md) cover the expanded catalogue,
Windows label decoding, recognition and cancellation timing, ambiguity,
empty directories and the three SIG/M regression volumes. All 56 files
matched their archive references on each target.

## Allocation limits and release checks

All five targets exercised the [53 layouts with smaller allocation limits](../v2.6-historical-import.md#smaller-allocation-limits)
in RAW and IMD. The [Windows and Linux runs](../v2.6-historical-import/allocation-platforms.json)
used rebuilt helpers. These tests establish how the supplied parameters
behave. Historical verification still depends on evidence for each layout.

The [2.6.0 qualification](../v2.6-release/README.md) records the 857-image
comparison with 2.5.1, native Linux x64 timings and four successful pairs
of historical Osborne and blank-side checks on the final Windows ARM64
build. The [earlier measurements](OPEN-EXPLANATIONS.md#raw-recognition-performance)
document the intermittent Windows warning and the effects of emulation.
