# CP/M Image Workbench v2.3.0

Status: final 2.3.0 packages verified; awaiting publication.

## Changes

- Drag image tabs into new windows or between existing Workbench windows. Unsaved contents, source ownership, and open inspectors stay with the image session.
- See the entire allocation space in Filesystem Structure Inspector by default. Zoom in and out, fit the whole disk, and highlight a selected file’s blocks across all its extents. Rounded block cells distinguish directory, allocated, unallocated, unknown, and conflicting references. Allocation does not establish content integrity; reserved system tracks are outside this map.
- Convert TeleDisk archives from the command line with `cpmwb /td02imd INPUT.TD0 [OUTPUT.IMD]`. Creates an IMD plus a TXT report and supports terminal redirection. Existing output files are protected. Conversion verifies recorded sector data and representable error states; it does not repair capture errors or prove a complete filesystem. Retain the original TD0 for metadata IMD cannot represent.
- Provide a read-only WordStar page view inside the original file viewer using WordTsar layout, while retaining Workbench classic formatting. Recognized classic and later WordStar documents default to pages; manual WordStar attempts remain available from Text and Hex, with zoom, rendering details and recoverable failures. A collapsible Page settings panel provides preview-only paper dimensions (including wide-carriage) and fallback margins; document commands take precedence. The renderer uses WordStar margin and line-height defaults. The renderer is included in the 2.3 candidate packages, with Qt PrintSupport, retained notices and corresponding source. Rendering remains incomplete for some printer-specific commands.
- Recognize classic CP/M WordStar documents and provide a styled reading view with basic emphasis, spacing, character widths (`.CW` and normal/alternate pitch), continuous underline (`.UL`) and page breaks. Viewer zoom retains relative widths and emphasis. Plain Text and original Hex remain available.
- Keep sparsely high-bit-marked source files in Text mode rather than auto-detecting WordStar from a few marked word endings.
- Recognize high-bit text automatically in the file viewer, including the Teletek BACKUP.MAC source. Keep valid UTF-8 unchanged and binary data in Hex; explicit Text mode shows otherwise unsupported bytes as escapes. Viewing never rewrites source or export bytes.
- Command-line help includes TD02IMD and uses the actual executable name, `cpmwb`.
- Dropping an ordinary file onto a destination tab or elsewhere in its window opens import review for that image, rather than treating the file as a disk image. Recognized external disk images still open separately.

## Investigation additions

- Guided unknown-format investigation accepts known parameters, shows candidate hypotheses and rejection reasons, and opens selected drafts in the existing format editor against the investigated source.
- Investigation evidence exports as JSON, including hashes, parameter constraints, recorded observations, candidate definitions and mapping evidence, checks, applicable extraction results, tool declarations/fingerprints and limitations.
- Original physical capture comparison supports IMD and TD0 evidence independently of filesystem comparison. Differences and uncertainty are shown first. Inspect recorded samples from either capture and export evidence without changing the sources. The comparison uses Capture A/B columns with bold filenames and embedded side-by-side recorded-byte and full disk-information views, preserving recorded identities and leaving the active image session unchanged.
- Add conservative read-only mixed boot-track views with verified data geometry, preserving every source byte. These cover equal-capacity reserved tracks and a complete physical prefix matching a declared byte offset. The Teletek Systemaster definition is checked against the historical B00/C00 captures: all 36 files on each disk match independent command-line extraction. Arbitrary historical layouts are not implied.

## Scope and limitations

Compressed TD0 track boundaries and recording metadata are not available from the current inventory; those groups are explicitly ambiguous rather than paired. Uncertain/missing payloads are never filled. Physical comparison performs no merge or repairs. Mixed boot-track views remain read-only; layouts outside the stated byte-preserving case are rejected.

The original disk images remain protected by the existing private working-image and explicit Save workflow. Read-only images remain read-only. Tab movement operates between windows of the same Workbench process.

## Qualification

Focused checks cover native macOS ARM64 and Windows/Linux ARM64 and x86-64, including 26 QtTest passes per target, the investigation/comparison backend groups and full historical Teletek extraction. See docs/validation/v2.3-investigation for raw results, exact source fingerprints and runner limits. x86-64 checks use Windows emulation and Linux QEMU rather than native x86-64 hardware. Final portable-package/source/checksum review and publication remain separate steps after feature review.

The combined 2.3.0-rc1 candidates also passed seven backend groups, 33 WordStar formatting checks and moved-package checks on all five targets. See [combined candidate qualification](validation/v2.3-release/README.md). Final portable wrappers and matching source/checksum review remain release gates.

Final Release-mode builds and portable downloads passed on all five targets. The macOS DMG was tested read-only after mounting; Windows single executables and Linux self-extracting downloads passed isolated package checks. See [final verification](validation/v2.3-release/final/README.md).
