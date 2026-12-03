# v2.3 investigation and physical comparison qualification

The current review snapshot is recorded in `final/source-sha256.json`; `final/preview-manifest.json` identifies the separately staged macOS preview. These are development checks, not a published-release or portable-package certification.

## Current feature coverage

- Guided investigation: supplied parameter constraints, unknown geometry, catalogue rejection reasons, bounded hypotheses from recorded layouts, review in the format editor against the correct source, source hashes and applicable file-export evidence.
- Physical comparison: equal payloads with different compression, reordered records, changed bytes, missing payloads, absent records, mode differences, duplicate IDs and repeated tracks, TD0 capture flags versus archive checksums, missing cross-container metadata, filtered row identity, explicit observation selection, report publication and changed-source rejection. The independent bundled IMDCMP confirms the qualified IMD cases.
- Mixed boot-track mapping: equal-capacity reserved tracks and complete declared prefixes. Wrong offsets, partial tracks, uncertain sectors and nonmatching data geometry fail without padding or omission.
- Historical Teletek B00/C00 captures: independent IMDU bytes, independent CPMLS listing and CPMCP extraction, 36 files per disk including the zero-length entry and slash-containing filename, source originals unchanged. See [the repeatable recipe](teletek.md).
- GUI regressions include tab movement and ownership, existing image/file drop routing, allocation map zoom/highlighting, read-only opening and original supplied regression captures.

## Test environments and limits

macOS runs natively on ARM64 with Qt 6.12. Windows ARM64 runs in the existing Windows VM; Windows x86-64 binaries run under Windows emulation. Linux ARM64 runs in the existing Debian VM; Linux x86-64 binaries and their matching backend/helper run under QEMU. No native x86-64 hardware claim is made.

Each final GUI log reports 20 passed, zero failures and zero skips when complete. The shared backend group consists of physical comparison (9), investigation (5), mixed boot mapping (3), TD02IMD (5), catalogue (8), and historical Teletek extraction (1). macOS also checks IMD inspection (10), container mapping (5), and TD0 inspection (6), with the supplied captures enabled.

The Linux x86-64 full catalogue group initially exceeded the runner's 300-second allowance. Preserve that failure log as `linux-x86-64-catalogue-initial-timeout.txt`; only the catalogue and historical extraction groups are rerun with a 900-second allowance. Prior completed GUI and feature results remain applicable because source bytes are unchanged. This is an emulation test-runner allowance, not a change to application deadlines.

Top-level logs record earlier development checkpoints. Their source snapshots differ from `final/`; do not combine them into a claim that all earlier checks ran on the final source. `v2.3-baseline/` records the independently tested merged baseline before these additions.

## Manual preview review

The isolated macOS preview opens a private Teletek IMD directly into a read-only tab with 36 files. With every optional investigation parameter blank, it finds the Teletek hypothesis and clean consistency checks. Ordinary successful opening does not require using the investigation dialog. Automated test windows are separate from the maintainer's preview and close when their checks finish.

The original capture remains inspectable, and reverse mapping is not enabled. Compressed TD0 original track boundaries/rates remain unavailable from the current inventory, so physical comparison retains ambiguous groups rather than guessing matches. Matching observed bytes or extraction results do not establish historical correctness or repair the disk.

Final release packaging, corresponding source/checksum review and publication remain separate steps after feature review.

## Presentation follow-up

After maintainer feedback that the screens were unclear, `clarity/` records the updated presentation: a task explanation, collapsed optional parameters, plain result meanings and next steps, and technical evidence hidden by default. Its three focused interface tests pass on all five targets (5 results including setup/cleanup). The macOS check uses the offscreen platform to avoid covering the maintainer’s session with automated windows. The source fingerprint in `clarity/` is the current interface snapshot; Python backend bytes are unchanged from `final/`.

The Linux x86-64 Teletek test also reached the unchanged helper deadline during an export while the VM was compiling the presentation update. The failure is preserved in `final/linux-x86-64-teletek-load-timeout.txt`. With compilation finished, the isolated rerun passed in 61.155 seconds with the same application deadlines; its log, source fingerprint and per-file manifest have `teletek-idle` names. All five platform manifests agree on both disk views and every exported file hash.

The revised macOS preview was staged, signed, verified and launched as `/tmp/CPMWorkbenchV23InvestigationPreview4.app`. Desktop inspection of this presentation revision was not completed: the computer connection expired. The earlier presentation’s historical opening/investigation was visually verified; the revised controls and explanations are covered by the focused tests. Final maintainer visual review is still needed.
