# Five-target Ampro qualification — December 4, 2026

Candidate source: `781e8eb535c4` (Ampro inference/preservation plus the Windows compressed-TD0 scratch correction and platform-appropriate independent CLI coverage). Native helpers and private Python runtimes come from the qualified 2.3.0 packages; no native helper or GUI code changed in this qualification slice. This tests the new Python backend with those runtimes, not a newly built 2.4 installer or the full UI redesign.

The same six suites run on each target: TD02IMD CLI, container mapping, the external Ampro spanning-filesystem fixture, container Save/catalogue, investigation and IMD inspection. The external Ampro test has no skips: all 63 files, 39 spanning both heads, no manual mapping file, exact unchanged Save As, edit/Discard, edit/Save/reopen, saved-file extraction, capture structure preservation and original TD0 preservation are checked. The final saved IMD is independently decoded by IMDU and all 64 files (63 originals plus the new binary) are compared through standalone cpmtools.

Windows standalone cpmtools is built without LibDsk. The test explicitly verifies that limitation and uses independent IMDU-to-RAW plus cpmtools there; it does not pretend direct standalone IMD access passed. Linux/macOS additionally compare standalone cpmtools reading the original IMD directly. Workbench's native helper provides the mapped IMD access on all targets.

Each full group contains 37 tests: 34 passes and three skips for separately configured external OSMO/INTGR/Milestone captures. These optional skips do not include the Ampro fixture. Result JSON records identify the source hashes and native helper hash; source dictionaries are compared after normalizing path separators. Guest source snapshots live in isolated test directories and do not replace installed application files.

Windows runs in the existing ARM64 Windows VM, with x86-64 execution through Windows emulation. Linux runs in the existing ARM64 Debian VM, with x86-64 execution through its configured user-mode emulation. These are executable target checks, not claims of native x86-64 hardware testing.

## Findings resolved during qualification

The first harness bundle omitted the broker adapter module; that setup failure was corrected before feature validation. The compressed historical Ampro TD0 then exposed a real Windows scratch-path defect: a LibDsk mkstemp fallback tried `/tmp`, and the old broker workaround covered only `teledisk-records`. `9d149a0` makes inspect/convert use the same private working directory and gives the CLI native calls their own private decompression scratch. A focused Windows native-reader probe changed from failure to success; final suites include the actual compressed capture. The raw-only standalone CLI difference is represented explicitly in `781e8eb`.

## Remaining scope

This qualification covers the narrowly admitted Ampro IMD layout and its existing mapped write workflow. It does not establish automatic TD0 mapping, other nonstandard layouts, complemented-data interpretation, arbitrary repairs, GUI redesign acceptance or 2.4 release readiness. Those remain separate roadmap items.
