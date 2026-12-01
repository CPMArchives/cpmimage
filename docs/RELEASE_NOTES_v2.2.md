# CP/M Image Workbench v2.2 — draft release notes

Status: draft for review. Not tagged or published. Final packages, matching source and SHA-256 checksums will be prepared from the approved merged commit.

## Changes since v2.1

- Upgrade the internal image helper and all eight bundled LibDsk command-line utilities to LibDsk 1.5.22. This corrects identification of TeleDisk tracks carrying the FM flag.
- Inspect TD0 archives with recorded capture errors read-only. Show affected tracks and sectors, recorded reasons and available hex bytes. The status line identifies read-only inspection and explains that no editable working image was created. Preserve missing payloads and ambiguous sector evidence; clean archives retain verified import.
- Correct implicit RAW-image geometry in the cpmtools LibDsk backend. Disk-definition geometry supplies the layout rather than retaining a misleading boot-sector side-order guess. Explicit LibDsk format selections remain supported.
- Correct macOS bundled-library relocation so the installed application does not depend on temporary build directories.
- Add About CP/M Image Workbench with version/build/dependency details and Copy Details, plus clearly identified preview window titles.
- Expand command-line help with the cpmtools, LibDsk and ImageDisk selectors, including their actual command names.
- Add the project website and its disk-format showcase.

## Safety and compatibility

Recorded-error TD0 inspection does not establish reliable file contents and does not enable repair or Save of uncertain data. Original TD0 archives remain protected. Verified repairs continue to require approval, operate on a private working image, and reach a destination only through Save.

Workbench carries documented local patches for checked TD0 inventory, explicit IMD write modes and a Windows callback signature. The reported FM-bit issue is fixed upstream in 1.5.22; these local patches have not been submitted upstream. See LICENSING.md and V2_2_LIBDSK_REVIEW.md for provenance and validation.

## Validation and release gate

Focused qualification covers macOS ARM64, Windows ARM64 and x86-64, and Linux ARM64 and x86-64. The x86-64 checks use Windows ARM64 emulation and QEMU user emulation respectively. Full Windows/Linux native GUI suites were not rerun. Final release artifacts must still be built and smoke-tested after merge; checksums and publication require separate approval.
