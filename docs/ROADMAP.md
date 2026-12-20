# CP/M Image Workbench — Development Roadmap

**Status:** [v2.6.0 released](https://github.com/CPMArchives/cpmimage/releases/tag/v2.6.0).\
**Project:** CPMArchives/cpmimage\
**Roadmap through:** v3.0, with Recovery Projects and linked visual investigation agreed as its direction\
**Current reconciliation:** December 20, 2026 — v2.7 investigation underway\
**Original 1.0 roadmap date:** November 14, 2026

This roadmap retains the historical development checkpoints, records the delivered v2.2 release work, and assigns the remaining backlog to milestones v2.3–v2.7. The [Engineering Specification](ENGINEERING_SPEC.md) governs product behavior and safety. Historical v1.4–v1.8 checkpoints were incorporated into v2.0 rather than implying separate releases. Later milestone implementation and release publication require their own review.

## Baseline — v0.2

The existing Qt 6 Widgets/C++17 GUI, Python broker, isolated native helper, pinned cpmtools 2.23, and LibDsk 1.4.2 form the development baseline. Existing read-only image browsing, limited formats/containers, ARM64 validation, and the odd-track correction are to be preserved unless changes are justified and reviewed.

The current five-format restriction is an implementation limitation, **not** a product requirement.

## v0.3 — Full diskdefs support and format selection

**Priority:** Immediate. This milestone is foundational and must not be deferred.

### v0.3.1 — Backend (internal checkpoint)

- Remove the application-maintained five-format whitelist.
- Resolve arbitrary valid disk definitions through the authoritative cpmtools-derived parser, without a duplicate filesystem parser.
- Preserve original diskdefs identifiers and all functionally significant geometry, translation, and LibDsk parameters.
- Return structured errors for invalid definitions and unsupported backend/container capabilities.

**Acceptance:** Definitions with differing geometry, allocation, and skew parameters work without format-specific application code; existing supported formats remain functional.

### v0.3.2 — Catalogue (internal checkpoint)

- Bundle the complete cpmtools `diskdefs` catalogue.
- Support user-selected external, custom, overridden, and deliberately reduced catalogues.
- Provide metadata for manufacturer/model grouping, system-family categories (including BetterCP/M where appropriate), and unclassified formats.
- Discover and load image-specific `.FDF` files with matching filename stems; accept standalone cpmtools-compatible definitions.
- Support `/diskdefs=PATH` as the global catalogue-selection option for GUI invocation; reject invalid catalogues explicitly.

**Acceptance:** The catalogue can be changed without modifying application code; a matching valid `.FDF` is recognized; custom definitions can be supplied independently of the bundled catalogue.

### v0.3.3 — GUI (internal checkpoint)

- Provide searchable, alphabetized, manufacturer/model/system-family format selection.
- Provide persistent favorites and recent-image format choices.
- Allow format switching without closing the source image.
- Establish format-selection precedence: explicit `/f`, matching image `.FDF`, remembered format, then assisted detection/selection. Rank plausible candidates by container, geometry, and directory evidence; preselect the highest-ranked candidate and allow manual selection from the complete catalogue. Use deterministic ties and require confirmation before writable operations on unfamiliar images.
- Preserve the Save / Discard / Cancel policy for format changes with unsaved work as writing support becomes available.

**Acceptance:** A user can choose any backend-supported definition, open and reinterpret images without closing them, and use custom/reduced catalogues through the GUI.

**Release policy:** v0.3.1–v0.3.3 are independently testable development checkpoints; they need not be published as three separate releases. Stop for maintainer review after the complete v0.3 milestone.

## v0.4 — Safe writing and file management

- Introduce private mutable working images, dirty-state tracking, Discard, Save, and Save As.
- Track selected versus explicitly confirmed-for-writing disk definitions separately per image session. Require confirmation before the first modification under an unconfirmed definition; changing definitions invalidates confirmation. Do not infer confirmation from read success, `.FDF`, or remembered format. Coordinate with `.FDF` warnings to avoid duplicate dialogs without suppressing mandatory write or integrity warnings.
- Implement safe output publication and appropriate conflict, interruption, and concurrent-change handling.
- Implement default-on, preference-disableable single-version `.BAK` backups for destination image bytes and existing `.FDF` files actually replaced. Do not rotate image backup for sidecar-only Save. Abort on required backup failure unless the user explicitly retries without backup. Specify and test non-atomic image/sidecar publication, interrupted saves, recovery, and truthful partial-failure reporting; never silently restore backups.
- Design source identity and single-writer ownership using native file identity and locking, including symlink/hard-link aliases, source replacement during publication, crash recovery, and external-change revalidation; avoid indefinite stale lockouts.
- Implement file import/export, rename, confirmed deferred deletion, supported RO/SYS/ARC Properties editing, optional text conversion, timestamp handling where supported, and filename collision safeguards.
- Import valid CP/M filenames automatically; review names requiring 8.3 shortening/translation in one editable batch dialog, detecting within-batch and destination collisions. Use Replace/Skip/Cancel with Skip preselected and Apply to All for batch conflicts.
- Implement single-file F2/context-menu Rename as a metadata-only update across extents; reject rename collisions without Replace. Deletion requires confirmation, changes only the working image, and is reversible through Discard of all unsaved changes (not per-operation Undo).
- Implement same-filesystem cross-user-area moves by updating user bytes across extents, without copying file data; preserve metadata and enforce destination collision checks.
- Support independent export, import, and replacement of reserved system-track bytes on existing images. Use the selected disk definition to locate the region, protect filesystem data, validate size, and define short-input padding. The user, not CP/M Image, determines whether supplied system software is bootable or appropriate.
- Generate or update an image-specific, standalone cpmtools-compatible `.FDF` on explicit Save or Save As by default, including an otherwise unmodified image; never create it merely on open, detection, or format selection. Provide a preference to disable automatic creation.
- Detect conflicting existing sidecars and define safe image-plus-sidecar publication/recovery behavior.
- Treat `.FDF` as a record of the user-selected interpretation, not proof of the underlying disk format or a filesystem conversion. Implement a Confirm Disk Definition warning on first sidecar creation and when replacing a sidecar with a different definition; allow persistent suppression of routine warnings, but never suppress detected integrity warnings. Cancel must abort Save without publication.

**Acceptance:** Write confirmation is enforced before modification and invalidated by format changes; backup rotation and sidecar-only saves preserve the correct previous versions; failed backup/publication does not silently discard recoverable data; Save As preserves its source and switches the active tab only on success. Edited images reopen correctly; unrelated contents and source images remain protected on failure; system-track bytes round-trip accurately; generated `.FDF` files can be parsed by independent unmodified cpmtools; first-save/changed-definition warnings, suppression preference, and cancellation behave as specified.

## v0.5 — Container interoperability

- Support opening, editing, and saving qualified IMD, DMK, and JV3 layouts alongside RAW. Save As can create container output from an existing working image.
- Use pinned LibDsk for IMD and JV3 sector I/O and a dedicated adapter for ordinary MFM DMK.
- Decode containers to the **RAW layout expected by unmodified cpmtools** using the selected disk definition, not merely numeric sector-ID order. Apply sector translation/skew exactly once.
- Implement reverse mapping for container encoding and qualify emulator-compatible output.
- Provide IMD comment viewing, editing, and preservation in Image Information.
- Report missing/ambiguous sectors and conversion limitations; never silently invent or discard essential data.
- Derive mappings for canonical single-sided layouts and reuse the verified mapping for Save. Require explicit profiles for multi-sided or noncanonical layouts and Save As to IMD, JV3, or DMK.
- Defer broader container-derived mapping. Keep standalone Amstrad FDF generation and batch text-export conversion as deferred file-management work.

**Acceptance:** Independent unmodified cpmtools can read generated RAW images with the corresponding `diskdefs` entry and extract correct file contents; IMD/DMK/JV3 conversions pass suitable round-trip and emulator checks; comments survive save/reopen.

## v0.6 — Image creation and formatting

- Create new images and format existing images using the same format engine and selected disk definition.
- Support applicable CP/M Plus labels and timestamp initialization.
- Reuse the system-track binary import mechanism for optional boot/system-track content.
- Require confirmation for destructive formatting and retain the private-working-image/save model.

**Acceptance:** Newly created and formatted RAW images are independently accessible by unmodified cpmtools using the corresponding definition; formatting does not alter the original source until Save.

## v0.7 — Multiple images and desktop transfers

- Support tabbed image sessions within each window and multiple independent application instances, with per-tab format, user area, and unsaved state. Allow shared read-only access but enforce a single writable owner per source, with external-change checks before save.
- Integrate cross-instance ownership: subsequent opens of an already writable-owned source use read-only access; Save As transfers writable ownership to the new destination only after safe publication, with old ownership released afterward. Test aliases, failed acquisition, and crash recovery.
- Support copying/moving files between images and user areas.
- Implement the required Show All virtual view across user areas, retaining source user identities in selections and prompting for destination user areas when importing or pasting.
- Implement default flat multi-area export and native drag-out, consolidating byte-identical same-name files and checking existing destination contents; offer Overwrite, Skip (default), Rename, or Cancel for differing-content collisions. Cancel stops the remainder; completed exports remain; report skipped and deduplicated files.
- Implement drag-and-drop, clipboard transfers, multiple selection, and conflict handling. Copy/Paste duplicates; Cut/Paste moves only after successful destination writing; drag-and-drop copies by default between user areas/images and requires an explicit action to move. Cross-instance transfers use native host clipboard/drag-and-drop without a custom interprocess protocol.
- Preserve the narrow left CP/M user-area sidebar (approximately 90–120 pixels by default, resizable) and wide right file-list pane; do not add a permanent host filesystem browser.
- Keep native drag-out temporary files available through asynchronous destination reads, including cancellation and failures. Use platform-appropriate cleanup and preserve the read-only source.
- Support native host file-manager drag-and-drop: drop images to open, host files onto user areas to import, CP/M files onto host folders to export, and files between open images to transfer. Distinguish opening an image from importing it as data by drop target.
- Write or update Help topics as features are implemented, using repository Markdown as the common source for offline and online Help.
- Integrate recent images and pinned image shortcuts.

**Acceptance:** Cross-image transfers preserve contents, handle partial failures safely, and do not lose source data before successful destination writes.

## v0.8 — Integration, command line, and usability

- Support GUI command-line image opening with `/img=PATH`, persistent `/f=FORMAT` for subsequent images, and global `/diskdefs=PATH`; provide conventional long-option equivalents.
- Implement a headless dispatcher for the **complete bundled cpmtools utility suite**, using original utility names and syntax, including `/cpmcp`, `/cpmchattr`, `/cpmls`, `/fsck.cpm`, and `/fsed.cpm`.
- A recognized utility selector **anywhere** on the command line always prevents GUI initialization. Multiple selectors or incompatible GUI-only options cause explicit errors, never GUI launch.
- Build and package the pinned standalone cpmtools executables for each supported host platform. Preserve arguments, stdin/stdout/stderr, and exit codes, with explicit Windows console qualification.
- Extend candidate discovery and evidence thresholds beyond the v0.3 checks.
- Complete preferences, progress/error presentation, and general workflow integration.
- Provide a dedicated read-only Image Information (image-level Properties) window showing relevant image details, filesystem capacity and usage, geometry, container mapping, the selected disk definition, and available diagnostics and compatibility information. The window has no editing controls. Existing editing operations remain available through their existing UI workflows.
- Finalize the narrow-sidebar file list with default Filename, Records, Size (bytes), Attributes columns; optional User and supported timestamps; numeric sorting, column-header Choose Columns, reorder/resize, and persistent layout. Display logical bytes as records × 128, not exact original length.
- Add All above numbered user areas, automatically show User in Show All and restore the normal column configuration when leaving it; implement View → Show All User Areas and Ctrl/Cmd+Shift+A as a per-tab toggle returning to the previously selected user area and clearing selections on view switches.
- Provide the five-button labeled toolbar (Open, New, Save | Import, Export), visible by default and persistently hideable via View → Toolbar. Keep sorting and other contextual commands off the toolbar.
- Implement target-specific context menus for files, user areas, empty file-list space, image tabs, and column headers, with selection-sensitive availability and consistent underlying actions. Double-click opens Properties in 1.0; F2 renames; Delete confirms; Properties edits RO/SYS/ARC and shows available metadata.
- Implement approved function keys: F1 Help, F2 Rename, F4 Properties, F5 Refresh, F6 Move to User; reserve F3 for a future viewer, leave F7–F9/F11–F12 unassigned, and respect native F10 menu behavior.
- Implement Ctrl/Cmd+O/S/C/X/V/A and Delete with native platform modifier conventions, state-sensitive availability, shared command handlers, and deletion confirmation.
- Integrate bundled searchable offline Help as the primary Help experience, accessible through the Help menu and F1 where appropriate, with context-sensitive entry points.
- Provide a Help-menu link to companion online documentation generated from the same repository Markdown source.
- Review native desktop visual consistency and refine the approved narrow-sidebar/right-file-list layout without redesigning the application.

**Acceptance:** GUI image/format arguments behave predictably; headless commands match the corresponding bundled utilities; the GUI never opens for utility dispatch, regardless of argument order. Providing existing `fsck.cpm` and `fsed.cpm` executables does **not** add GUI checker/repair/editor features.

## v0.9 — Qualification and packaging

- Run filesystem, geometry, sector-ordering, RAW interoperability, container, sidecar, system-track, and cross-platform regressions.
- Validate source preservation, interruption/recovery, error handling, CLI output/exit behavior, and package relocation.
- Establish and test the supported OS/CPU release matrix. Existing ARM64 macOS/Windows/Linux evidence is a starting point, not proof of x86-64 compatibility.
- Produce self-contained packages with required runtime dependencies, cpmtools executables, licensing, and corresponding-source materials.
- Publish online Help and complete documentation and release-readiness checks.
- Validate offline Help without network access, search, contextual topics, online/offline content consistency, and Help links.
- Qualify native UI appearance, sidebar sizing, column sorting/persistence, toolbar visibility, context menus, Properties, function-key and standard shortcuts (including macOS/Windows/Linux differences), tab/instance ownership, conflict behavior, safe rename/delete, filename review, and bidirectional drag-and-drop with host file managers on the release platforms.
- Qualify platform-specific locking and file-identity behavior across aliases, independent processes, safe replacement, Save As ownership transition, stale locks, and noncooperating external modifications.
- Qualify asynchronous native drag-out consumption and cleanup across release platforms.
- Qualify Show All's cross-user-area listing, keyboard toggle, source identity preservation, destination prompts, flat export, checksum/byte-comparison deduplication, host-existing-file comparisons, Rename conflicts, Skip/Cancel semantics, and native drag-out behavior.

**Acceptance:** Release targets have reproducible builds, qualified installers/packages, working bundled offline Help, published online documentation, verified native file-manager transfers, and documented evidence of the required workflows.

## v1.0 — Release

Publish the completed, qualified cross-platform CP/M disk-image file manager against the approved Engineering Specification.

The initial release is focused on filesystem and image management, not disk preservation or forensic editing.

## v1.1 — Read-only file viewer

Use V, Return, double-click, or View → View File to inspect one selected file in the current working image. Support ASCII and UTF-8 text with CP/M line endings and EOF padding, a labeled 1 MiB limit, and text selection and copy. Use T for Text/Hex and 7 for optional high-bit filtering in Text mode. Hex displays original bytes and adapts to the window width. Recognize and decode standalone SQ/CR and browse LBR/ARK, including nested members, in independent windows. Use Q and Z in the main file list to force SQ and CR. Qualify supported variants and surface raw fallback for unsupported data. File editing remains deferred.

## v1.2 — Text export and archive-member extraction

- Recognize Ctrl-Z in the final CP/M record of valid text even when leftover bytes follow it. Preserve the complete stream in Hex.
- Allow explicit per-file text conversion when exporting selections, one user area, or All user areas. Preserve stored bytes by default.
- Export one viewed LBR or ARK member at any nesting level using the selected original or decompressed byte stream and the viewer's existing limits.
- Export selected members from the current LBR or ARK to one folder, with a byte-stream choice and no overwrite of existing files.

**Acceptance:** The SIG/M Pascal examples open as text, a binary fixture opens in Hex, mixed batches preserve unchecked file bytes, and exported archive members match their selected streams. Exports leave source images unchanged.

## v1.3 — Disk Format Editor

**Shipped November 16, 2026.** Create, duplicate, import, validate, save, and export standalone cpmtools disk definitions from the editor. Saved definitions appear in the format picker, and users can check a definition against an image and preview legacy mapping sidecar conversion before replacement.

See the [published v1.3 release and downloads](https://github.com/CPMArchives/cpmimage/releases/tag/v1.3#assets), [Disk Format Editor help](HELP.md#edit-disk-format-definitions), and [package validation results](VALIDATION.md#v13-disk-format-editor-package-checks).

## v1.4 — TD0 Support & Physical Disk Inspection

- Complete and qualify TD0 import, already available in v1.4 Beta 1. Import supported TD0 images into unsaved RAW tabs using the source basename and preserve the original archive.
- Retain useful source metadata already obtained during decoding and inexpensive to keep when opening or converting TD0, DMK, IMD, JV3, and other supported containers. Retention belongs to the image session and applies regardless of container type. The read-only metadata describes the original source, remains available to the Disk Format Editor and other investigation tools for the life of the tab, and is discarded on close. Keep it out of RAW images, `.FDF` files, and additional sidecars.
- Provide a read-only Physical Disk Inspector for observed tracks, heads, sector IDs, sizes, order, and available status and source metadata. Report unavailable information explicitly and distinguish source observations from the current working image.

## v1.5 — Format Investigation & Diagnostics

- Extend the existing Disk Format Editor to compare observed physical layouts with candidate disk definitions and show geometry, sector-mapping, and filesystem plausibility diagnostics.
- Improve existing assisted format detection and explain the evidence for candidate rankings, mismatches, and unresolved ambiguities.
- Prioritize automatic discrimination between candidates that already produce legible directories: recorded parameters and translations, allocation/boot coverage, and positively matched file-content signatures. Keep equivalent layouts tied rather than inventing machine identity.
- Compare proposed directory size and reserved space with boot-resident parameter tables. Conflicts remain visible as unresolved evidence; a smaller readable directory must not silently establish a format. Offer private read-only recovery where the listed bytes are available, while keeping full-format qualification separate.
- Manual directory-preview scrolling is assigned to v2.5 below: filter by supported physical evidence, then preview directory records with arrow keys without file extraction or full verification. Do not restrict the list to definitions that already produce legible directories.

## v1.6 — Filesystem Structure Inspection

- Provide a read-only Filesystem Structure Inspector for CP/M directory entries, extents, and allocation blocks under the selected disk definition. Show how entries and extents reference blocks.

## v1.7 — Image Comparison

- Compare images at the filesystem level across directory structures and CP/M user areas. Identify added, removed, changed, and identical files using file contents and attributes, with structural differences visible where relevant.

## v1.8 — Filesystem Checking & Controlled Repair

- Check filesystem consistency and report findings with the affected structures and supporting evidence.
- Determine the extent of repair in an engineering review. Approve only operations with understood effects and qualified safety behavior. Show the proposed changes and require explicit approval before applying them to the private working image. Use the existing Save and Discard workflow.

## v2.0 — Automated Disk Analysis & Recovery Assistance

**Status:** Released.

- Extend existing format identification with deeper validation against available container metadata, geometry, sector mapping, directory entries, extent consistency, and allocation evidence.
- When the catalogue yields no plausible match, search a bounded set of CP/M 2.2 allocation, directory, reservation, and skew parameters. Draft definitions require a populated directory and a clean consistency check. Review them in the Disk Format Editor before saving or selecting one. Initially, search uses the qualified standard DSK layout, supported single-sided TD0 inventory, or the selected geometry of a working image. An external RAW file's length alone does not establish its track geometry.
- Automate filesystem analysis and comparison of related images. Explain inconsistencies, distinguish likely format mismatches from filesystem damage where evidence permits, and identify differences, duplicate contents, and potentially more complete or reliable copies.
- Produce evidence-based repair plans for review and require explicit user approval before applying any proposed modifications.
- Integrate navigation between physical observations, format definitions, filesystem structures, comparison results, and diagnostic findings within the relevant image session.

### Workbench interface (v2.0)

- Keep the Workbench menu available in the main application.
- Offer a separate **View → Workbench Toolbar** preference, off by default. Toggling the toolbar leaves open tools and drafts intact.

## v2.1 — Recovery from Image Comparisons and Disk Utilities

**Status:** Released. Read-only comparison recovery, bundled CLI suites, the ImageDisk inspector summary and IMD header timestamp are delivered. Physical comparison is assigned to v2.3.

### Read-only recovery from image comparisons

- From Compare Images, show each copy’s image name, CP/M user area, size, attributes, and whether its full contents could be read. Open either readable copy in the existing Text/Hex viewer. Present byte comparisons, readability, and filesystem findings separately so users can decide which copy to recover.
- Export one chosen copy from the current working image through the existing export dialog, filename translations, and conflict handling. Preserve the selected bytes by default. Report incomplete reads and leave no partial output.
- Validate with a known-good image and a damaged copy, plus a pair with two readable but differing versions. Compare exported bytes with independent cpmtools extractions where practical. Verify cancellation, filename conflicts, and preservation of both source images and their unsaved edits. Run focused macOS tests and Windows/Linux viewer and export smoke tests.

Batch recovery, transfers back into an image, automatic selection of a preferred copy, and new repair operations remain deferred. Broader container-derived mappings and standalone Amstrad FDF generation remain separate work.

### LibDsk and ImageDisk utilities

1. Bundle Howard Harte’s six ImageDisk utilities and expose them through the existing headless dispatcher as `cpmwb /imda`, `/imdchk`, `/imdu`, `/imdcmp`, `/bin2imd`, and `/imdv`. Pin the upstream revisions, include license notices, and verify argument, stream, and exit-status passthrough on all five release targets, including interactive IMDV. Document that CLI editing operates directly on the supplied files. Bundle the LibDsk 1.4.2 command-line utilities from the pinned source alongside ImageDisk and cpmtools. Dispatch under the original utility names, including `cpmwb /dskid -type tele disk.td0`. Verify that a packaged build identifies a representative TeleDisk image and that the original utility arguments, standard streams, and exit status pass through without opening the GUI. Include the LibDsk notices and corresponding source.
2. Review GUI integration separately from CLI packaging. Integrate qualified capabilities where they fill a Workbench gap. Start with an IMDA-style Physical Disk Inspector summary of required cylinders and heads, recorded modes and data rates, and an explicitly labeled maximum-track estimate. Evaluate physical IMD comparison as a complement to filesystem comparison. Keep LibDsk responsible for ordinary IMD I/O and retain existing validation and Save/Discard safeguards.

## v2.2 — Dependency alignment and TD0 reliability

**Status:** Released as v2.2, followed by v2.2.1 and v2.2.2 opening and inspection fixes. v2.2.2 was published December 2, 2026. Historical acceptance requirements below describe the release gates.

- Upgrade both the internal helper and bundled LibDsk CLI utilities to pinned LibDsk 1.5.22. Port Workbench's checked TD0 inventory and read-only inspection without losing original sector evidence or weakening verified-import checks.
- Preserve explicitly selected IMD modes when writing through the newer backend. Keep ordinary image opening, extraction, editing, controlled repairs, Save and Discard functional.
- Include the merged read-only TD0 inspection, macOS library-relocation correction, and cpmtools RAW geometry correction. Distinguish capture errors, archive checksum failures and unsupported layouts in diagnostics.
- Retain `cpmwb /utility` dispatch and existing launch scripts such as `wb /cpmls`. Update notices, corresponding source and dependency versions together.

**Acceptance:** All five release targets pass packaged CLI/stream/exit-status checks, the RT-60A, OSMO-EMU and OSMOS-DD checks, independent extraction/round-trip checks and applicable GUI/helper regressions. Sources remain unchanged during inspection. The macOS preview receives maintainer review. Review all five packages, corresponding source, checksums and release notes before tagging or publishing.

## Post-v2.2 sequence

The following milestones turn the remaining backlog into an ordered plan. They have no promised dates. Review the design and acceptance fixtures at each milestone's start; a roadmap assignment is not permission to begin implementation. Keep each release independently useful and review it before publishing.

| Milestone | User outcome | Dependencies |
| --- | --- | --- |
| v2.3 | Understand allocation visually, investigate unfamiliar layouts, compare images and move tabs between windows | Qualified v2.2 reader and retained source evidence |
| v2.4 | Open more multi-sided/nonstandard layouts without manual mapping files | v2.2 safety baseline; use v2.3 comparison fixtures for verification |
| v2.5 | Recover reviewed batches and transfer chosen copies into working images | Existing Compare Images recovery; v2.4 only for newly supported layouts |
| v2.6 | Apply additional repairs supported by specific evidence | Existing repair-plan/reference workflow; v2.5 recovery where needed |
| v2.7 | Export reusable Amstrad definitions without hidden dependencies | Existing format editor and sidecar validation |

### v2.3 — Visual investigation, layout foundations and tab movement

**Implementation review (December 3):** Allocation map, tab movement, TD02IMD/TXT and the file-drop correction are merged. Guided investigation, exportable evidence reports, original IMD/TD0 physical comparison, conservative mixed boot-track read-only views and the WordStar viewer/page-settings additions are merged through PR #112. Earlier focused core-feature checks passed on all five targets; the combined WordTsar page renderer and settings/scrolling candidate is now qualified on all five targets. This is not a release-complete status.

**Roadmap coverage audit:** Whole-disk allocation navigation/highlighting, tab transfer/ownership, guided hypotheses/reports, qualified mixed boot-track mapping, physical evidence comparison and read-only left/right observation bytes are implemented. The comparison-to-source navigation gap is now implemented in the approved local preview: Capture A/B panes embed the full Physical Disk Inspector, focus the selected recorded track/sector where unambiguous, retain duplicate observations and preserve the active image session. The compact layout uses bold filenames, collapsible metadata and fitted side-by-side bytes with difference highlighting. Combined candidate checks pass on all five targets; the comparison change still needs review and merge.

**Release gates:** WordTsar is integrated into pinned builds and normal packages on all five targets, with dependency/source/AGPL notices. Combined candidate regressions and packaged-runtime/relocation checks pass; see `docs/validation/v2.3-release`. Finish portable wrapper verification and matching source/checksum assembly. Reconcile release notes and validation records, review matching corresponding source and checksums, then merge any final fixes and approve tagging/publication.

**Qualified layout boundary:** Compressed TD0 track boundaries remain explicit unavailable evidence; no guessed join is permitted. Mixed boot-track views cover equal-capacity reserved tracks and an explicitly declared byte prefix, remain read-only where reverse mapping is unverified, and preserve the original captures. The historical Teletek B00/C00 captures match independent IMDU RAW output and all 36 file extractions per disk from Larry's padded-RAW workflow. Other historical layouts require their own qualification; broader reversible/multi-sided interpretation work remains assigned to v2.4.

- Deliver a whole-allocation-space map fitted by default, with zoom controls and file highlighting across every extent, backed by filesystem evidence and linked to existing references and physical sectors. Continue toward linked main-window browsing without treating allocated/readable blocks as proof of correct content. Show unallocated space distinctly from blank bytes, and explain regions outside allocation space.
- Begin broader verified mapping with real mixed boot-track, side-ordering and sector-numbering fixtures. Ship independently qualified cases here rather than waiting for v2.4; preserve all original tracks and use private read-only views where reverse mapping is unverified.
- Begin a guided **Investigate unknown format** workflow using the existing editor and candidate engine: show observations, accept known parameters, explain failed candidates and keep hypotheses distinct from verified evidence. Successful ordinary opening must not acquire an extra investigation step.
- Add an exportable investigation report incrementally: source hashes, tool versions, selected definition and mapping, recorded capture errors separately from archive checksum findings, checks, extraction results and unresolved limitations. Reports must be useful without Workbench and make no unsupported historical-integrity claim.
- Add browser-style tab movement: reorder tabs, detach into a new Workbench window, and move tabs between windows. Preserve unsaved work, source ownership and open utility dialogs. Verify on macOS, Windows and Linux. Deferred from v2.2.1 by user decision.
- Add physical comparison alongside the existing filesystem comparison. Start with qualified IMD and TD0 inputs, identifying the container/layout coverage explicitly.
- Compare track/head inventory, sector IDs, sizes, recorded order, recording modes and rates, available payload bytes, and recorded missing/error states. Distinguish an absent record, an unreadable payload, different bytes and unavailable metadata.
- Preserve the difference between original capture observations and the current working image. Join sectors only by unambiguous addresses; retain duplicates and explain ambiguous matches.
- Navigate from differences to both source inspectors and read-only hex views. Use the bundled ImageDisk comparison utility as an independent check where its semantics and input formats apply.

**Acceptance:** Allocation-map selection matches backend block identities, state and reference navigation across pages, including unallocated blocks; errors and stale evidence clear old visual results. No view infers integrity from allocation. New layout cases match independent extraction and retain original tracks. Reports reproduce observed findings and identify uncertainty. Tab movement preserves unsaved contents, selection, read-only state, source ownership and utility-dialog behavior across windows, including the last tab. Known-equal, reordered, changed-byte, missing-sector, duplicate-ID, mixed-mode and capture-error fixtures produce deterministic, explained differences. Equal filesystem contents with different physical layouts remain distinguishable. Independent comparisons agree within their stated coverage. Both sources, open working images and unsaved edits remain unchanged. Run focused tests on all five targets.

**Boundary:** Comparison proposes no merge and performs no repairs or physical writes.

### After v2.3 — Keyboard shortcut audit

Review every UI for consistent, discoverable keyboard access. Consider single-key shortcuts in browsing and inspection contexts, with platform-standard modifier combinations where appropriate. Keep typing in text fields safe, show shortcuts in the UI, and verify focus, conflicts and accessibility across platforms. This audit begins after 2.3 is released and is not a 2.3 release gate.

### v2.4 — Broader verified mapping and reversible interpretations

**Release scope frozen by the user, December 5:** Pause the image-recognition campaign. Its unresolved-image count and further detector improvements are not release gates. Finish the original Workbench features first, then qualify the combined candidate on macOS ARM64, Linux ARM64/x86-64 and Windows ARM64/x86-64, and prepare matching release packages, source and checksums. Recognition 16 is the frozen recognition baseline (154/250 original-cohort disks verified, 96 unresolved); preserve that work without further corpus collection or recognition-rule development. The recognition handoff is recorded in [HANDOFF-2026-12-05.txt](validation/v2.4-recognition/HANDOFF-2026-12-05.txt).

**Final scope decision, December 5:** Complemented-data support is the only remaining feature addition before v2.4. Finish it, freeze the feature set, and make only release-blocking fixes during qualification and release preparation. Feasible unfinished enhancements move to v2.4.1.

**Remaining feature/acceptance checklist:**
- [x] Reviewed complemented-data interpretation: visible explicit editor control, versioned persistence, clear transform ordering, private validation, qualified inverse writes and preservation checks. Reject unsupported output paths rather than silently dropping a transform.
- [x] Run regression checks for the implemented comparison, filesystem/physical inspectors, investigation and format-editor interfaces; fix release-blocking defects only. Remaining enhancements move to v2.4.1.
- [x] Defer the comprehensive keyboard/focus/accessibility audit and nonblocking interface enhancements to v2.4.1 (user-approved December 5).
- [x] Run the combined feature, Save/Discard/reopen/source-preservation and negative-case qualification on all five release targets; older subset results do not qualify the combined candidate.
- [x] Reconcile Help, roadmap and release notes; prepare five qualified packages, matching corresponding source, notices and checksums. See [final qualification](validation/v2.4-release/final/README.md).
- [ ] Merge the reviewed candidate, tag and publish after final review; these remain separate explicit actions.


**General side-order detection and safe format changes (December 4):** Replace the Ampro-specific inference shortcut with complete uniform two-sided IMD/strict TD0 order trials. Test alternating and side-major order using populated directories and clean structural checks; refuse empty-only or ambiguous evidence and retain explicit-profile precedence. Bondwell and Ampro supply opposing real-layout fixtures, file-byte oracles and preservation tests. Existing-document format changes now validate private working bytes first, warn modally on incompatibility and preserve filename, selected format, directory and unsaved edits; cancellation also preserves them. See [qualification](validation/v2.4-side-order/README.md) and [the Maslin recommendations assessment](design/MASLIN_RECOMMENDATIONS_REVIEW.md). Automatic RAW reordering still requires a separate geometry-hypothesis design; this does not adopt the entire proposed feature list as release gates.

**First spanning-filesystem fixture:** The external Ampro Little Board `lb-cpm-g.td0` capture now has repeatable macOS qualification through a verified IMD conversion and an explicit mapping. All 63 files match standalone cpmtools reading both IMD and independent IMDU RAW output; 39 files reference both recorded heads. The narrowly qualified `ampro400d` IMD layout now maps automatically. macOS checks cover independent extraction, unchanged byte-for-byte Save As, edit/Discard, edit/Save/reopen, original track/sector/header/comment preservation and standalone extraction of all 64 saved files (63 originals plus one test file). Negative fixtures reject near-matches. See [Ampro qualification](validation/v2.4-ampro/README.md). The final backend group passes on all five targets (34 passes and three unrelated optional external-fixture skips per target; Ampro runs without skips), with source/runtime hashes in the [qualification record](validation/v2.4-ampro/five-target/README.md). Qualification also fixed private scratch storage for compressed TD0 inspection/conversion on Windows. The subsequent generalization is described above; arbitrary mixed/ambiguous layouts, UI redesign qualification and release packaging remain pending.

**First external fixture:** Milestone program/sample captures now have repeatable macOS qualification: both recorded heads match independent IMDU RAW output, and all 14 head-0 files match Larry’s supplied reference extractions through standalone cpmtools. These are mixed-side captures, not a filesystem spanning both sides; head 1 is retained evidence. See [qualification and remaining gates](validation/v2.4-milestone/README.md). Ordinary opening already recognizes head 0; Format Investigation now reports the same read-only interpretation, including retained head-1 evidence. Real-capture backend checks and native macOS UI checks pass. Reverse-write qualification remains pending.

**Implementation audit (December 3, after v2.3.0):** v2.3.0 is released. The approved UI redesign is implemented in the local preview branch: comparison pages, linked filesystem records/map, physical inventory with hex/ASCII, and guided investigation with the compact cpmtools/LibDsk editor. Explicit saved physical profiles and live definition matching provide foundations for this milestone; these UI changes do not establish broader automatic mapping or reversible interpretation support. The format editor now requires Save, Discard or Cancel before closing a changed draft; native macOS close-path checks pass.

**Feature freeze, December 5:** Explicit complemented IMD/JV3/DMK interpretations, version-3 persistence and same-container inverse writes are complete. The broader transform/output combinations and comprehensive keyboard/accessibility audit are deferred to v2.4.1. Remaining v2.4 work is combined five-target qualification and package/source preparation; recognition research remains paused.

- Complete and broaden the layout work begun in v2.3, prioritizing independently verified file extraction over additional repair classes. Extend guided definition investigation and reports as new evidence becomes available.
- Add reviewed reversible interpretation transforms, including complemented data and track/side ordering where qualified. Preview and validate private views; record transform order and parameters. Never publish fabricated padding or an extraction-only view as a recovered original. Permit editing/conversion only when the required complete mapping and preservation checks succeed.
- Extend automatic mapping to explicitly qualified multi-sided and noncanonical layouts, starting with IMD and TD0. Add other existing containers only when covered by equivalent evidence and fixtures.
- Account for side ordering, non-one-based IDs, sector order/skew, track-specific exceptions, sparse tracks and mixed sector sizes. Keep unsupported or ambiguous layouts inspectable without guessing an editable mapping.
- Explain the evidence for each proposed mapping and retain explicit mapping profiles for cases that cannot be established automatically. Apply filesystem skew exactly once.
- Permit editing and container output only for layouts whose complete mapping and reverse mapping have been verified.

**Acceptance:** For every added layout, independently extracted file bytes match, mapped RAW bytes match an independent oracle, and supported Save/reopen and reverse conversions preserve the required bytes and metadata. Negative and ambiguous fixtures remain read-only or require an explicit profile. Test Save, Discard and original-source preservation on all five targets.

### v2.4.1 — Deferred refinements after the v2.4 feature freeze

User-approved December 5: keep the v2.4 release bounded. Defer the comprehensive keyboard/focus/accessibility audit, nonblocking interface refinements, and broader interpretation/output combinations not independently qualified for v2.4. Complemented-data support in v2.4 is explicit for existing IMD/JV3/DMK layouts, with same-container inverse writes and versioned metadata. New complemented-image creation, RAW/TD0 interpretation authoring and cross-container complemented output need separate qualification before enabling them. Image recognition continues as its own evolving workstream and is not a completion gate for either release.

- [x] Add **+ / − / Fit** zoom controls to the Physical Disk Inspector's upper track/sector map, independent of the lower hex-pane controls. Zoom in enlarges rows into readable, selectable cells rather than thin lines; provide a right-hand vertical scrollbar when rows exceed the viewport. Fit restores the whole-map overview for the active head filter. Preserve the selected track/sector while zooming and scrolling.

**Map zoom implementation (December 6):** Independent upper-map controls enlarge track rows to at least 24 pixels on the first zoom-in, with right-hand scrolling and selected-cell visibility. Fit follows the active head filter and window size. Focused map navigation, filtering, resize and inspector integration checks pass in the five-target qualification.

**Keyboard audit, first implementation (December 6):** Direct menu access uses Alt+F/E/V/W/S/H on Windows/Linux and Option+F/E/V/W/S/H on macOS, with platform access-key indicators. macOS Option input yields to text-entry controls. Open menus accept single command letters; File, Edit, View, Workbench and Settings use the user-specified mappings documented in Help. Edit groups reserved-system-track commands into **System Tracks (S)** with **E/R/V** for Export/Replace/View. View includes an explicit, state-synchronized **Full Screen (F)** action. Local macOS build, Qt menu/input/tab checks and native delegate checks pass; Windows/Linux native interaction and a macOS end-to-end keyboard walkthrough remain qualification work. This is the first part of the comprehensive keyboard/focus/accessibility audit, not completion of that audit. User-confirmed December 6: keep the remaining comprehensive audit in v2.4.1. On macOS, document Fn+function-key access (including Fn+F2/F4/F6 for the existing actions) when the top row is assigned to hardware media/dictation controls; keep menu access available too. F5 Refresh was a proposal only and is not assigned.

**Remaining keyboard audit (December 6):** The [audit inventory](validation/v2.4.1/keyboard-audit.json) records main/scoped commands, focus paths and test coverage. Added an Escape route out of the browser pane loop, selection-preserving keyboard popups, cancelled-file-dialog focus restoration, paged/end-point physical-map navigation, shorter-track handling and missing label relationships. Native macOS submenu tracking and menu activation after text entry were corrected. The common-source [automated five-target qualification baseline](validation/v2.4.1/qualification.json) passes: macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64. Native window/menu backends, scoped Qt dialog routing, editing, previews and moved portable packages are covered. Physical keyboard/media-key, OS-native panel interaction and screen-reader certification are not claimed by the automated harness. Subsequent macOS-only fixes use native menus for Option shortcuts, preserve system styling and arrow navigation, and immediately activate assigned command letters. Top-level labels remain standard native text: an independent AppKit test did not render underline, bold or color there. Native attributed underlines remain inside dropdowns; no overlay windows are used. Final source 4cc61ad is qualified on all five targets, with affected native-menu and Attributes checks rerun and unchanged baseline checks reused. Native submenu selection and left-arrow return were also verified interactively.

**File viewer refinement (December 6):** Interpret as defaults to Auto, with Original bytes and forced Squeezed (Q), Crunched (Z) and CrLZH/LZH-Crunch (Y) choices in the same window. Escape closes the viewer. Recognized LBR and ARK/ARC archives open to their member list, including nested archives; member viewing and export remain available. CrLZH uses a bounded decoder and a pinned upstream sample regression.

#### File actions and consistent menu access

Filename compatibility evidence: [SIG/M catalogue analysis](SIGM_FILENAME_EVIDENCE.md) and [CPMUG catalogue analysis](CPMUG_FILENAME_EVIDENCE.md) cover 7,185 named indexed entries, including 177 slash-containing entries and punctuation such as literal quotes, hash and percent. CPMUG also prints two mixed-case names; verify actual archive/directory bytes before treating those spellings as on-disk evidence. Use these examples for regression coverage; the observed set is not an exhaustive whitelist.

User-confirmed December 6 (rename “Properties…” to “Attributes…” in menus, the filename popup and dialog; retain F4): Copy/Cut/Paste, Rename, Delete, Move to user area and Attributes already exist in the Edit menu; View and Export are also supported. The primary v2.4.1 task is to expose the existing file actions in the filename right-click popup, reusing the same actions, handlers, shortcuts, selection rules and read-only restrictions. This is an access and consistency improvement, not a reimplementation of file management. Audit any remaining behavior gaps separately, including filename compatibility and batch attributes.

- [ ] Provide consistent menu-bar and filename right-click access to **Rename, Attributes, View, Export, Copy/Move and Delete**. Retain **F2** for single-file Rename and apply CP/M filename and collision validation. Distinguish documented naming conventions, actual CP/M version/utility behavior and bytes already recorded in directory entries; do not impose host filename restrictions. Stock CP/M 2.2 CCP uppercases command input but its filename parser accepts `/`, as also demonstrated by SIG/M volume 4 names such as `BMAP7/11.ASM` and `DIRS10/1.ASM`; support literal slash names in Rename and exact file operations. User decision, December 6: restrict newly created/imported and renamed CP/M filenames to uppercase until lowercase support is independently confirmed; silently convert lowercase input to uppercase, without an extra confirmation prompt. Preserve existing source directory bytes during inspection; apparent lowercase in a listing is not proof of lowercase filename storage. Treat `?` and `*` as wildcard syntax, not ordinary new-name characters. Never interpret literal directory names as host paths or wildcard selectors. Keep host filename translation at the export boundary and qualify round-trip handling without silent substitution. References: Digital Research CP/M 2.2 CCP `translate`, `delim` and `fillfcb` routines (https://github.com/brouhaha/cpm22/blob/main/ccp.asm); SIG/M volume 4 catalogue supplied by the user.
- [ ] Include the user-recalled Z-System help executable `//.COM` as a pending-confirmation compatibility case. Verify an original archive/directory sample and exercise repeated literal slashes without treating the name as a host path; do not describe the recollection as a verified finding.
- [ ] Keep filename characters and attribute bits separate. The user reports that BetterCP/M and some DIR utilities display letters in lowercase to indicate a set per-character attribute bit. Confirm exact utility/version behavior before interpreting catalogue case. Show attributes explicitly in Workbench and ensure editing attributes does not change the underlying seven-bit filename characters, or vice versa; preserve unsupported bits unless explicitly edited through a qualified operation.
- [x] Add the existing Attributes action to the filename popup. Keep the existing Read-only, System and Archive checkboxes prominent; retain timestamps where supported. Add an expandable **Advanced attributes** section exposing **F1–F4** as user-defined attributes, with system-specific descriptions only where documented. Display other recorded attribute bits and preserve them by default; enable editing only for qualified operating-system semantics. Do not present CP/M 3 F5–F8 interface/internal bits as universal ordinary file attributes. Reference: [Digital Research CP/M 3 Programmer's Guide, §2.3](https://deramp.com/downloads/digital_research/Manuals/CPM3/CPM3_Programmers_Guide_Apr83.pdf#page=54).
- [x] Support multi-file Attributes with **mixed / set / clear** attribute states, including advanced editable attributes. Initially mixed values remain unchanged unless explicitly edited; apply only the user's selected changes to each file, preserving unrelated and unsupported bits. Qualify the existing backend and implement only missing behavior.
- [x] Expose existing Copy/Cut/Paste, Move to user area and Delete actions in the filename popup. Reuse current transfer, destination/collision handling and delete confirmation. Audit transfers between user areas and open images without duplicating working operations; changes remain private until Save and reversible through Discard.
- [x] Define sensible multi-selection behavior and action enablement. Keep View and Export available for readable files in read-only images; disable mutations with an accessible explanation of why the image is read-only.

**Popup implementation (December 6):** View, Export, Copy, Cut, Paste, Rename, Move, Delete and Attributes now use the existing QAction objects from the filename popup. Menu and popup enablement share session/read-only/selection rules; clipboard changes refresh Paste. Single-file operations are disabled for multiple selections until their batch behavior is qualified. The popup and upper-map zoom pass focused local GUI checks. Advanced attributes and mixed-state batch editing are implemented in the following checkpoint; the delivered file-action paths are covered by the five-target GUI/backend matrix. Historical filename research cases remain follow-up compatibility work.

**Advanced/batch attribute implementation (December 6):** Attributes now supports up to 256 selected files, with mixed/set/clear states and collapsible F1–F4 controls. Only explicitly changed flags are applied. The helper preserves all unedited name/extension bits on each individual extent, including F5–F8, and reports the union of recorded name bits for read-only display. Batch edits publish atomically to the private working image. Local byte-level regressions cover multiple extents, untouched bits, failed batches, content export, Save/reopen and Discard; GUI checks cover mixed states and the shared action-to-backend path. Five-target qualification passes; final disclosure sizing and mixed-state/action checks pass on every target. Advanced uses a disclosure arrow, not an attribute checkbox.

**File-action acceptance:** Verify menu and right-click paths invoke the same existing operations; cover single/multiple selections, mixed attributes, rename and destination collisions, read-only sessions, Save and Discard. Preserve existing View and Export behavior. Cover uppercase-only new/renamed names, observed punctuation (including literal quote and slash), pending `//.COM` verification, and separation of seven-bit name characters from high-bit attributes.

### v2.5 — Live format interpretation, reviewed batch recovery and built-in command console

**Final qualification (December 8):** The implemented milestone is release-qualified on all five targets. Application revision `918aaa3` passed the final affected GUI/backend and portable-package checks; see [v2.5 release evidence](validation/v2.5-release/README.md). Console, live interpretation, reviewed batch recovery, zoom and inspector changes are complete for this release. Broader recognition and the remaining tutorial work continue separately.

**Release preparation (December 7):** Console, live interpretation, reviewed batch recovery and scoped zoom shortcuts are implemented. The bounded Teletek check found an existing mixed-track limitation plus a new prefix-capacity filtering regression; the general fixes and inspector detail layout are committed in `4869ed9`. The tutorial walkthrough and further recognition research are follow-up work, not release gates. Existing parameter scanning/report capability is retained; unfinished presentation and additional worked-example/holdout expansion remain research follow-up. Final candidate qualification, package/source/checksum assembly and publication remain required. Earlier five-target feature results do not substitute for final checks of changed code.


#### Zoom keyboard shortcuts

- [x] Provide keyboard shortcuts wherever zoom controls exist, including file/WordStar previews, allocation maps, physical track maps and sector-byte panes. User proposal, December 6: **Cmd+ / Cmd− / Cmd0**, with **Ctrl** equivalents on Windows/Linux, for Zoom in / Zoom out / Fit or Reset as appropriate to the view. Confirm the exact bindings during implementation, accounting for `+` usually sharing the `=` key and for international layouts. Scope commands to the focused view/pane so upper-map and lower-byte zoom remain independent; expose shortcuts in visible controls/tooltips and Help, retain text-entry behavior, and test limits, Fit/Reset and focus routing. Assigned to v2.5 by the user on December 6, after the v2.4.1 release.

**Zoom implementation:** Bindings now cover file text/hex and WordStar page previews, allocation maps, physical track maps, sector bytes and the command console. Cmd=/Ctrl= also zooms in; 0 restores 100% or Fit. Focus routes physical inspector commands to the corresponding pane. Native macOS checks pass for focus routing, unchanged ordinary text entry, zoom limits, reset/fit, physical inspector independence and WordStar page/text switching. Combined focused five-target checks now pass; final release qualification remains separate.

#### Live directory preview and format interpretation

- Make the image-layout chooser an **Interpret using…** workflow. Open an image for read-only physical inspection even when no filesystem definition succeeds; an incompatible selection must not prevent access to the recorded image evidence. Explain the empty-window state instead of presenting an unexplained disabled Choose format control.
- Default to **Physically plausible definitions**, excluding layouts contradicted by reliable source geometry. For example, when the source establishes two filesystem sides, exclude single-sided interpretations unless a supported scoped interpretation explains the mapping. Distinguish recorded geometry from inferred RAW geometry; RAW images will usually admit a broader list. Compatibility here means physically plausible, not an already readable directory or verified file contents.
- Let **Up/Down** immediately preview the selected definition's directory listing, file count and concise failure explanation. Read only the directory records needed for the preview; defer file extraction and normal full checks until **Apply**. Keep the source and active working image unchanged throughout preview.
- Provide **All definitions** with explicit exclusion reasons, so users can investigate alternatives rather than encounter unexplained rejection dialogs. Keep size/geometry conflicts visible; never silently pad, truncate or convert an image to make a definition fit.
- **Apply** runs normal checks and retains the chosen interpretation only on success. **Escape/Cancel** restores the original interpretation and listing. Failed previews or application attempts preserve the previous session and all unsaved edits; resolve pending edits explicitly before changing the active interpretation.
- Cancel or supersede stale previews during rapid navigation so an earlier result cannot replace the listing for the currently selected definition. Keep directory preview distinct from content integrity, format verification and machine identification.

**Development increment (December 6):** Ordinary catalogue interpretations have directory-only preview, latest-selection handling, conservative RAW extent filtering and checked Apply/Cancel, with [focused five-target evidence and a Mac packaged-runtime probe](validation/v2.5-live-format/README.md). Generated reading layouts retain their existing review flow. Original-container mapping/side constraints, persistent physical inspection without a filesystem and final combined release qualification are still open.

**Development increment:** The integrated build retains a physical-only image after an incompatible open, permits further interpretation trials, and exposes original bytes without inventing RAW geometry. IMD/TD0 retain their recorded-sector view. Recorded container capacity filters whole-image contradictions while preserving scoped trials in All definitions. Focused five-target and isolated Mac package checks pass; see [integration evidence](validation/v2.5-completion/README.md).

**Preview acceptance:** Exercise recorded single-/double-sided layouts, uncertain RAW geometry, multiple physically plausible definitions with different directory results, and images with no readable filesystem. Verify immediate keyboard navigation, exclusion explanations, latest-selection results, Apply/Cancel/failure restoration, pending edits and original-byte preservation on all five targets.

#### Built-in command console

- Provide a terminal-like window with direct access to the bundled cpmtools, LibDsk and ImageDisk utilities. Resolve bundled executables automatically: users type `cpmls ...`, for example, rather than `cpmwb /cpmls ...`; no separate installation or host PATH configuration is required.
- Use a large command/output pane with a prompt above a scrollable suggestions/help pane. At an empty prompt, list all available bundled commands; filter suggestions as the user types. Show context-sensitive help and examples for the selected command, switch, format or file argument in the lower pane.
- Offer completion for utility names, supported options, disk-definition identifiers and file paths, including paths containing spaces. Show the selected completion as gray, uncommitted text on the command line. **Up/Down** moves through the filtered suggestions without executing a command. **Right Arrow**, at the end of the line, accepts the suggestion and advances to the next argument or switch; inside the line it retains normal cursor movement. **Enter** executes the command; **Escape** dismisses suggestions while preserving typed text.
- Make completion argument-aware: after selecting a format switch, list the active diskdefs catalogue in the lower pane, with filtering, scrolling and contextual help. Continue with image paths and filenames from the selected image where the command requires them. Use each bundled utility's actual syntax: for example, typing `cpml` suggests `cpmls`, and accepting it can offer `-f ` followed by format identifiers. Offer required arguments first and keep optional switches selectable rather than inserting them endlessly.
- When opened from an image tab, use that image's current interpretation and image path as completion defaults. At a format argument, present the current format first as gray text, accepted with **Right Arrow**; at the input-image argument, do the same for the image filename/path, quoted as required. Keep alternatives available through filtering and Up/Down. Bind these defaults to the actual argument positions/options of each utility, rather than assuming common `/f=` or `/i=` switches: `cpmls`, for example, uses `-f FORMAT IMAGE`, with the image as a positional argument. Explain the selected default in the lower help pane. Clearly distinguish the source image from any private unsaved working image so the console does not silently operate on the wrong bytes.
- Include command history, working-directory selection, streaming output, a scrollback buffer and cancellation. Provide a **Copy** button to copy the console transcript, including commands and output, to the clipboard for pasting elsewhere; also support selecting and copying individual passages. Allow opening the console from an image tab with its directory and selected format available as context.
- Coordinate image-modifying commands with open sessions and existing ownership locks; do not permit unnoticed changes behind an active editing session. User-selected workflow, December 6: create a separate copy of the active saved source, execute modifying commands on that copy, then offer to open the edited copy in a new Workbench tab. Choose a new destination filename without replacing an existing file, identify the redirected path/command, and preserve the original tab and private unsaved edits. Read-only checks and exports do not require a copy.

**Development increment (December 6):** The line-oriented console is implemented with filtered/gray completion, contextual help, active-image defaults, effective catalogue snapshots, scrollback/copy/history and contained utility execution with image ownership checks. [Focused five-target checks and a Mac packaged-runtime probe](validation/v2.5-console/README.md) pass. Final combined v2.5 release qualification remains separate. Full-screen terminal emulation remains outside this initial console.

**Console acceptance:** Direct utility invocation, completion and help work with the packaged utilities on all five targets. Verify empty-prompt command discovery, live filtering, gray suggestions, Up/Down selection, Right Arrow acceptance versus cursor movement, Enter execution, Escape dismissal, argument-aware format/path completion and synchronized lower-pane help. Verify active-image format/path defaults, accepting or overriding each default, no-image startup and clear source/private-working-image identity with pending edits. Cover paths containing spaces, working-directory handling, output/error reporting, scrollback navigation, transcript and selection copying, cancellation and coordination with open images. A general-purpose shell, pipes and scripting are follow-up scope.

#### Reviewed batch recovery

- Extend Compare Images recovery from one selected copy to a reviewed batch. Show each source image, user area, readability, size, attributes and content differences before export or transfer.
- Let the user choose each source copy explicitly. Export through existing filename translation/conflict handling, or import chosen complete copies into a private working image using existing import validation.
- Preserve stored bytes by default. Report incomplete reads without publishing partial files or inventing missing bytes. Handle cancellation and conflicts truthfully, including already completed operations.

**Acceptance:** Known-good/damaged pairs and two readable-but-different copies produce exactly the user-selected bytes. Test repeated filenames across user areas, destination collisions, cancellation, partial failures and unsaved destination edits. Source images remain unchanged; changes to a destination image require Save and are reversible through Discard. Verify all five targets.

**Development increment:** Reviewed batch source selection, no-clobber exports, fingerprint checks, private-image batch imports, supported attribute transfer, revision checks and per-row cancellation outcomes are implemented. Focused GUI and real-backend checks pass on all five targets in the combined live-interpretation build; final release qualification remains separate.

**Boundary:** No automatic preferred-copy selection, automatic image merge or speculative reconstruction.

#### Format investigation increment — Parameter evidence and verification reports

**Existing foundation:** Bounded on-disk DPB, DPH/XLT and parameter-conflict analysis already exists in the investigation engine. The workflow review must distinguish that implementation from remaining presentation, worked-example and evidence-report gaps; the items below are acceptance targets, not a claim that scanning is absent.

- Add bounded discovery of candidate on-disk DPBs and related parameter records. Show offsets, decoded fields, range checks and conflicts with recorded geometry or directory/allocation evidence; reject accidental matches instead of treating a byte pattern as identification.
- Feed supported candidates into the existing near-match/editor workflow. Keep rapid directory preview separate from an explicit complete-file verification pass; report extraction coverage, per-user file hashes and unavailable bytes.
- Publish a worked investigation example and exportable evidence report. Establish a previously unseen holdout set across machine families; test reusable structural rules without filename, image-hash or one-off capture exceptions.

**Investigation acceptance:** Independently established parameter fixtures, false-positive patterns, conflicting copies and unfamiliar images exercise the same general algorithms. Full verification must expose unreadable files, ambiguity and work limits. Preserve originals and qualify the delivered increment on all five targets. Success is the bounded capability, not recognition of every image in a corpus.

### v2.6 — Additional evidence-based repair operations and mixed-layout investigation

**Feature freeze, December 19.** The [2.6.0 release scope](RELEASE_NOTES_v2.6.md)
is fixed at `cfccdfc`. Limit changes to regression fixes, release checks,
packaging and documentation. Carry additional partial-file mapping, new
repairs and new historical layouts forward. Keep the existing read-only
boundaries until independently qualified.

**2.6 branding.** BetterW/B (Better Workbench) uses the BetterCP/M family wordmark and floppy icon. Keep the existing application identifier, command names, settings paths and image formats.

**Preview delivery.** Group related changes by what a user can accomplish.
Carry each group through implementation, affected checks on all five
targets, fixes, documentation and a qualification record. Reuse results
for unchanged inputs. When a merge is requested, keep the tested source
commit and the results together in one pull request where practical.
Verify the merge on `main` before reporting completion.

**Release checkpoint, December 19.** The [five-target qualification](validation/v2.6-release/README.md)
covers the frozen scope, two fixes, the comparison with 2.5.1 and the
package checksums. All 588 previously populated readings retained a
directory and 29 additional images yielded entries. Keep historical
verification separate from recognition. Carry forward the Kaypro
`kii-blnk` trailing-record investigation and outstanding requests for
original captures.

**Delivery order agreed December 14:** Start with the expanded default catalogue and explicit provenance/verification status. Explicit OUTBACK comes next, followed by independently qualified recorded-address conventions and mixed-prefix coverage. Additional repairs require a concrete admitted operation and follow trustworthy interpretation; no unspecified repair class blocks the catalogue increment. CP/M remains the filesystem scope.

- Review additional repair classes against real and synthetic findings. Admit an operation only when its exact byte effects, preconditions and verification can be specified; otherwise retain an explanatory finding and recovery guidance.
- **2.6 preview, December 17.** Extent repair plans show the directory slot, EX/S2 byte offset, mask, before/after values, source and definition hashes, working revision and review-only reasons. Reference comparisons identify the revision used. The only permitted change remains clearing out-of-range extent bits. The [five-target qualification](validation/v2.6-betterwb-repair.json) covered the new branding and repair plans. Each target passed 11 interface cases, 8 filesystem checks and 11 physical comparisons. Installer and release qualification remain separate.
- Require explicit approval, revalidate the evidence immediately before applying, change only the private working image, and rerun relevant checks afterward.
- Keep ambiguous shared-block ownership and uncertain file contents outside automatic repair unless independent evidence resolves the ambiguity.

**Acceptance:** Each admitted repair has positive, ambiguous, stale-evidence and negative fixtures plus independent before/after byte checks. Save/reopen, Discard, declined approval and interrupted/failed application preserve the documented state. Run the qualified operations across all five targets. Approval of this milestone does not pre-approve an unspecified repair class.

#### Format investigation increment — Mixed boot/data layouts

**December 17, JV3 inspection.** Protected and damaged JV3 images now offer
read-only sector inspection directly from the opening notice. The
[five-target checks](validation/v2.6-jv3-inspection.md) cover mixed densities,
duplicate IDs, data marks, incomplete payloads and two descriptor blocks.
All 37 cases passed on each target. Filesystem access and write requirements
are unchanged. Independent archival JV3 samples remain open.

**December 17, DMK inspection.** The inspector now reads FM and MFM
records independently of filesystem mapping. It distinguishes duplicate IDs,
bad pointers, deleted marks, separate ID and data CRC failures and incomplete
records. All 49 [DMK inspection and regression checks](validation/v2.6-dmk-inspection.md)
passed on each of the five Preview targets. Independent archival DMK
captures remain outstanding for historical verification.

**December 17, physical comparison.** Compare Physical Captures now
accepts DMK and JV3 alongside IMD and TD0. It preserves the distinction
between descriptor order and track offsets and reports matching bytes
separately from missing recording details. All 47 [comparison and inspector
checks](validation/v2.6-dmk-jv3-comparison.md) passed on each of the five
Preview targets. Independent historical DMK and JV3 captures remain open.

**December 17, mixed boot layouts.** The Physical Disk Inspector now shows
the [first directory sector](validation/v2.6-mixed-directory.md) for
read-only IMD and TD0 views with a unique mapping. **Go to directory**
selects its original scan position. All five Preview targets passed the
same 29 backend and five desktop checks, including the Lifeboat IMD
control. Write eligibility is unchanged.

**December 18, linked allocation and sector maps.** For a uniquely mapped
mixed boot layout, follow a file's blocks through the recorded sectors in
CP/M order, including across heads and tracks. Select a sector to see
its role and return to the block and file references. If two side orders
agree on the directory but disagree on the blocks, only the directory
shortcut remains. All five Preview targets passed the same 45
[round-trip and regression checks](validation/v2.6-mixed-directory.md#tracing-allocation-blocks-to-the-capture-and-back),
including reconstruction of all seven Lifeboat files from the linked sectors.

- Extend mixed-layout investigation to additional numbering conventions, track groupings and side orders. For incomplete captures, identify which file ranges depend on missing or excluded records.
- Use parameter evidence from v2.5 to test bounded layout hypotheses. Carry complete-file verification and conflict reporting forward; unknown geometry remains explicit.
- Enable editing only for individually qualified complete reverse mappings. Keep unsupported or ambiguous layouts available for physical inspection and read-only recovery.

**Investigation acceptance:** Exercise real and synthetic mixed layouts with independent extracted-byte oracles, misleading parameter records and incomplete captures. Test preservation and any enabled inverse writes on all five targets; extend the unfamiliar-image holdout without tuning to individual samples.

#### RAW and IMD read/write coverage

The long-term target is read/write access to every CP/M format representable
in RAW or IMD. Track read and write evidence separately for each format and
container. Keep TD0 interpretation and archive publication separate.

**December 17.** The picker and Disk Format Editor now report [separate RAW
and IMD tests](validation/v2.6-catalogue/README.md#raw-and-imd-save-checks)
for five bundled definitions. All ten synthetic cases passed on all five
targets, as did the 56 SIG/M file comparisons. The double-sided Tandy IMD
needed an explicit alternating-side mapping to save.

**December 17, expanded controls.** [Eight more layouts and damaged images](validation/v2.6-catalogue/CONTAINER-DAMAGE.md)
bring coverage to 13 definitions in both containers on all five targets. The RAW
reader now rejects a guessed boot boundary when the directory shows missing
allocated sectors. All 26 complete-image and 88 damage checks passed on each
target. Keep native Linux x64 recognition timing open for the release checkpoint.

**December 17, opening explanations.** The [format picker and file list](validation/v2.6-catalogue/OPEN-EXPLANATIONS.md)
now show why a definition failed or why Workbench restricted access. The
notice links directly to the relevant checks. All five targets passed the
explanation and recovery checks. [Batched RAW recognition](validation/v2.6-catalogue/OPEN-EXPLANATIONS.md#raw-recognition-performance)
brought the isolated 345-match search from 63.53 to 9.49 seconds on
emulated Linux x64. Blank-side browsing passed on all five targets.
Check native Linux x64 timing and repeat the Windows ARM64 Osborne
conversion warning check at the release checkpoint.

The [December comparison](validation/v2.6-catalogue/kraemer/README.md)
joins the expanded master with Larry Kraemer’s 1.45B source. Investigate
disputed definitions against independent samples. Prioritize mixed-prefix
and recorded-address cases. Keep provisional entries distinct from
image-verified definitions and distinguish both from write qualification.

For each RAW and IMD interpretation, compare extracted files and reserved
bytes with independent references. Exercise edits on private copies, save,
reopen and verify changed and unrelated files. Check that the inverse mapping
preserves every unaffected sector, boot prefix, recorded address, error marker
and relevant container metadata. Require explicit mappings where evidence is
ambiguous. Report unsupported combinations and retain inspection or read-only
access when a lossless inverse has not been established.

#### Track traversal and recorded addressing — Larry Kraemer’s layout notes

**Explicit OUTBACK, December 14.** The editor and RAW investigation support explicit OUTBACK. Five-target Preview checks cover order trials, synthetic cross-head reads and inverse writes, versioned Save As/reopen and editor behavior. Two historical Xerox 16/8 disks reproduce four independent file references on normalized copies. The macOS Preview also reads both original TD0s through a provisional XER7 view. See [historical evidence](validation/v2.6-outback/historical.md) and [platform results](validation/v2.6-outback/five-target/README.md).

**Comparing side orders, December 16.** Format Investigation now offers a [read-only file comparison](validation/v2.6-outback/historical.md#comparing-side-orders) across ALT, OUTOUT and OUTBACK for eligible two-sided IMD and TD0 results, including ambiguous trials. The report preserves per-file hashes and incomplete checks. Automatic structured-capture trials still use ALT and OUTOUT. [All five Preview targets](validation/v2.6-outback/side-order-comparison.json) passed 18 backend and three interface checks each. Only OUTBACK matched all four independent Xerox file references.

**Xerox 16/8 allocation, December 15.** The [XER7 TD0 view](validation/v2.6-outback/historical.md#xer7-allocation-limit) now applies the same 163-block limit to directory checks, file access and reported capacity. On all five targets, four private RAW and IMD projections passed full-disk edits, discard, save and reopen with all 55 original files preserved. Keep the TD0 view read-only and the 175-block SCopy variant separate pending evidence distinguishing the two limits.

**Recorded numbering, December 16.** The Physical Disk Inspector and Format Investigation show COLUMBIA and EVEN-ODD sector-header patterns on consistent IMD and unambiguous TD0 observations. [Read-only comparison](validation/v2.6-recorded-numbering.md#comparing-files-by-physical-position) tests ALT, OUTOUT and OUTBACK using physical positions for matching rejected definitions. [All five Preview targets](validation/v2.6-recorded-numbering.md#five-target-qualification) passed 32 backend and five interface checks each with the bytes as captured.

**COLUMBIA complemented bytes, December 16.** The [read-only option](validation/v2.6-recorded-numbering.md#trying-complemented-bytes) passed 41 backend and five interface checks on each of the five Preview targets. Synthetic COLA and COLB comparisons recovered the expected file bytes across both sides in IMD and TD0. Original COLA, COLB and ARC2 captures are still needed to confirm the historical layouts. Opening these layouts and inverse writes remain open.

**Mixed-density boot tracks, December 15.** Preview measures one FM track at 0/0 followed by a uniform MFM region. Format Investigation tests read-only SKIP hypotheses with the first track either included in the reservation or accounted for by an external offset. [Focused qualification](validation/v2.6-skip.md#five-target-preview-qualification) passed on all five targets, including synthetic CRO6/CRO7 IMD and TD0 cases and a historical Lifeboat IMD. Six historical IMDs were checked on macOS. Next, seek original CRO6/CRO7 samples with independent file references. Literal `SKIP` import now explains the unresolved prefix. Catalogue promotion and reverse mapping remain open.

**Mixed-density side comparisons, December 16.** [Read-only SKIP trials](validation/v2.6-skip.md#comparing-side-orders) show the directory track and report boot and file hashes for ALT, OUTOUT and OUTBACK. [All five targets](validation/v2.6-skip.md#five-target-side-comparison-qualification) passed 46 backend and six Qt checks each. Only ALT matched both boot regions and all 204 files from the NEC APC and IBEX controls. CRO7 coverage remains synthetic.

**Checking known copies, December 16.** [Compare side orders](validation/v2.6-outback/historical.md#checking-a-known-copy) can check a file or SKIP boot region against an independent binary copy and retain the results in the investigation report. On all five targets, only OUTBACK matched each of the four Xerox reference files. The [qualification record](validation/v2.6-outback/historical.md#known-copy-qualification) covers the Windows test fix, Linux x64 timing sensitivity and the follow-up check that keeps interrupted side-order trials unresolved.

**Conflicting references, December 16.** [Combined results](validation/v2.6-outback/historical.md#combining-reference-checks) show which orders match every checked file and boot region, which remain unresolved and when the copies disagree. The window and exported report preserve competing evidence without selecting a layout. [All five Preview targets](validation/v2.6-outback/reference-conflicts.json) passed 36 backend and six Qt cases each without skips or retries.

**Provenance:** Larry Kraemer’s communication, supplied by the maintainer on December 13, 2026, cites his printed 22DISK v1.39 documentation. The historical meanings below are recorded as supplied; qualification against documentation and sample-image bytes is required before claiming additional support.

| Layout terminology | Meaning reported by Larry | v2.6 treatment |
| --- | --- | --- |
| ALT / SIDES | Alternate sides before advancing the cylinder. | Retain and test existing alternating traversal. |
| OUTOUT / EAGLE | Read all of side 0 from the outermost track inward, then side 1 in the same direction. | Retain and test existing ascending side-major traversal. |
| OUTBACK / CYLINDERS | Read side 0 ascending, then side 1 descending back to cylinder zero. | Explicit traversal selection and bounded investigation trials are in Preview. |
| COLUMBIA | Track numbering continues from side 0 onto side 1. For 40 cylinders, recorded track numbers span 0–79. | Compare bytes as captured or explicitly complemented. Check original COLA or COLB addresses, byte complementation and allocation limits independently. |
| EVEN-ODD | Side 0 carries even-numbered tracks and side 1 carries odd-numbered tracks. | Inspect and compare file hashes. Seek an original ARC2 capture to test traversal against known file bytes. |
| SKIP | Skip the initial single-density track for filesystem interpretation. | Inspect the original FM track and show its contribution to the directory offset in qualified read-only views. A missing track supplies no density evidence. |

- Keep container storage order, physical cylinder/head position, recorded sector-header addresses and CP/M logical mapping distinct. A traversal choice alone does not establish COLUMBIA or EVEN-ODD support. Show the mapping and its evidence explicitly.
- Larry identifies LibDsk’s `rawoo` and `rawob` drivers as useful for OUTOUT and OUTBACK. These are available through bundled utilities; their availability does not establish equivalent automatic GUI recognition, editable mappings or support for literal imported directives.
- Keep OUTBACK in the existing layout workflow. Test catalogue-independent hypotheses within existing work limits, retain competing interpretations and require review before persisting a profile.
- **Historical definition import, December 15.** Disk Format Editor accepts original and Kraemer 22DISK text and annotated diskdefs. Choose one block, review defaults, and retain its source with the explicit layout. Unsupported conventions stay available for inspection. The [five-target import checks](validation/v2.6-historical-import.md) cover 28 new provisional drafts with explicit extent limits, head-specific or sparse sector IDs, or the documented default traversal. Of Larry’s 582 headers, 310 convert, 264 need review and eight are incomplete. All five targets read synthetic RAW and IMD images for the 28 layouts and matched all 56 SIG/M reference files.
- **22DISK allocation limits, December 15.** [Reviewed all 55 lower limits](validation/v2.6-historical-import.md#smaller-allocation-limits). The 53 provisional interpretations passed the rebuilt helper checks on all five targets. JR01 and VAR1 still have directory and extent conflicts.
- **Recorded head labels, December 15.** [Reviewed 62 entries](validation/v2.6-historical-import.md#recorded-head-labels). Version 5 preserves the original labels on 44 more provisional interpretations. The 582 source entries now yield 407 importable, 167 under review and eight incomplete. The master and bundled catalogue are unchanged.
- **Oversized allocations, December 15.** [Reviewed all 141](validation/v2.6-historical-import.md#oversized-allocations). The importer explains the shortfall and retains the original source for review. AST1, DEC2 and MAG1 have sample-specific alternatives with matching file and boot hashes. Keep the five cases that cross the block pointer width boundary on hold for geometry evidence.
- **SKIP import review, December 15.** [Compared all 16 reservations](validation/v2.6-skip.md#historical-import-review). Nine fit only with the first track counted in OFS, six exceed both capacities and one fits either count. The editor shows the comparison. All remain under review.
- **Independent sector orders, December 15.** [Alternating sides](validation/v2.6-historical-import.md#independent-sector-orders) can now have different CP/M sector sequences. SHA5 imports provisionally. COL8 and NUM1 each exceed capacity by two blocks. Current totals are 408 importable, 166 held and eight incomplete.
- **Directory and extent conflicts, December 15.** [Investigated JR01, P112, VAR1 and IBX2](validation/v2.6-historical-import.md#directory-and-extent-conflicts). Three public kit disks verify the existing `p112` and `p112-old` RAW interpretations. The original four source blocks stay under review. Seek Junior 80 and Varian system disks and a known IBEX 7301 file larger than 48 KiB.
- **Import and report follow-up, December 15.** [Five targets passed](validation/v2.6-historical-import.md#import-and-report-follow-up) the SHA5, IBX2, P112 and recorded numbering checks. ARC2, COLA and COLB now give concrete sector-header predictions while awaiting historical captures. Investigation and physical comparison checksums match saved bytes on Windows, Linux and macOS.
- Keep reserved CP/M system space distinct from an excluded physical prefix. State whether a track count describes physical tracks, cylinders or CP/M logical tracks; do not apply `tracks = cylinders × sides` blindly to layouts with logical track grouping.

**Layout acceptance:** Use documented archival samples and synthetic fixtures with distinguishable track/sector payloads for each admitted traversal/address convention. Include mixed first-track density, misleading IDs, incomplete captures and wrong-order candidates. Compare complete extracted-file bytes with independent results, preserve original hashes/observations, and qualify on all five targets. Enable writes only after a complete inverse mapping independently passes round-trip, Save/reopen and Discard checks. Unqualified variants remain explicit hypotheses or read-only inspection cases.

**Release boundary:** These additions belong to the existing v2.6 mixed-layout investigation increment. Keep v2.5.1 focused on regression fixes; do not add new layout coverage to that patch release. An independently demonstrated regression in already supported behavior is handled separately. This remains CP/M layout work, not foreign-filesystem support.

#### Expanded default catalogue — provenance and verification status

**Expanded catalogue, December 15.** The [Kraemer review](validation/v2.6-catalogue/kraemer/MATCHES.md), [SCopy assembly](validation/v2.6-catalogue/scopy/ASSEMBLY.md) and [layout review](validation/v2.6-catalogue/LAYOUT-REVIEW.md) leave 656 definitions including 365 executable entries. Four former names remain searchable as aliases. Four additional pairs share RAW settings and retain their own identities. The [December 15 five-target checks](validation/v2.6-catalogue/five-target.md) covered the expanded metadata, recognition latency, cancellation, ambiguous and empty directories, and all 56 files on SIGMV001, SIGMV006 and SIGMV008. The [POSIX helper follow-up](validation/v2.6-catalogue/five-target.md#posix-helper-follow-up) brought isolated Linux x64 QEMU searches below the 30-second GUI deadline. Check native Linux x64 timing before release. Keep the whole-corpus comparison for the release checkpoint. See [implementation evidence](validation/v2.6-catalogue/README.md).

**Scope approved December 13, 2026:** Make the expanded master catalogue the source of Workbench’s default bundled catalogue, including usable provisional definitions. This belongs to v2.6; keep v2.5.1 focused on regression fixes.

- Generate runtime definitions and structured provenance/qualification metadata from the authoritative `diskdefs-master`, its tracked mirror and association ledger. Preserve research entries, comments, aliases and physical variants in the master. Do not replace the master with the smaller bundled catalogue or silently omit entries: retain unsupported research entries with explicit capability/import findings, outside executable candidate trials where necessary.
- Record origin separately from verification: upstream cpmtools, 22DISK-derived or other documented sources describe provenance, not correctness. Show image-verified, provisional and no recorded Workbench verification distinctly; upstream inclusion alone must not imply verification. Retain source/version, assumptions, evidence references, exact definition fingerprint and tested physical profile/view.
- Scope verification to the exact tested definition/layout and image evidence. Keep machine/model/ROM associations separately qualified; aliases and related machine names do not inherit verification automatically. Changed definitions must not silently retain verification status, and prior verified revisions must remain traceable.
- Make provisional definitions available in normal search/selection and show status, origin and assumptions in picker/editor diagnostics. Keep catalogue qualification separate from confidence in the current image: a verified definition can be wrong for that image, while a provisional definition can fit its evidence. Preserve competing interpretations and existing explicit write confirmation and integrity checks.
- Reconcile unsupported historical directives and aliases through existing import/profile mechanisms. Preserve significant geometry, addressing, skew, reservation and OS assumptions; explain unrepresentable fields rather than dropping them. Reuse Larry’s traversal/address-convention qualification above.
- Adjust bounded catalogue size and response limits for the expanded source and metadata, paginate/batch where needed, and measure candidate-search latency, cancellation and ambiguity. Preserve deterministic ranking and disclose bounded-search limits rather than presenting an incomplete search as an identification.

**Catalogue acceptance:** Account for every master entry as executable or explicitly unsupported research material; validate executable entries through the native engine. Verify metadata/fingerprint round trips, stale-status invalidation, aliases, source attribution and separately qualified machine associations. Compare established recognition and independent extracted-file hashes before/after expansion; exercise false positives, provisional matches, empty and ambiguous directories, external catalogues and unsupported directives. Qualify packaging, status presentation, performance/cancellation and source preservation on all five targets. Reuse completed evidence where inputs are unchanged; reserve whole-corpus comparison for the release checkpoint. Synchronize verified discoveries through the existing master workflow; bundling provisional entries does not promote them to verified.

### v2.7 — Standalone Amstrad disk-definition interchange and reusable investigation results

- Finish the deferred generation of standalone cpmtools-compatible definitions for supported boot-derived Amstrad layouts.
- Resolve all significant geometry, reservation, allocation and translation parameters; explain cases whose boot information is incomplete or contradictory.
- Review generated definitions in the existing editor. Preserve existing explicit Save/Save As sidecar rules and never create sidecars merely by inspecting an image.

**Acceptance:** Independent, unmodified cpmtools can parse the exported definition and extract the same file bytes without relying on Workbench's bundled catalogue or implicit boot probing. Conflicting and insufficient boot metadata are diagnosed rather than silently guessed. Verify source preservation and sidecar publication/cancellation behavior on all five targets.

#### Format investigation increment — Reviewed reusable definitions and provenance

The [December 20 Kraemer investigation](validation/v2.7-kraemer/README.md) reconciled 590 source IDs, verified two EPC layouts for reading and confirmed OUTBACK on two Avatar captures. [Write qualification](validation/v2.7-kraemer/README.md#raw-and-imd-write-qualification) passed all 60 RAW and IMD Save As cases across five targets using the selected definitions and mappings. Retain the following controls for reusable profiles.

- [Automatic recognition on macOS](validation/v2.7-kraemer/README.md#automatic-recognition) now rechecks the reserved area and every exported file before opening a reviewed profile. AVARTAR2.IMD distinguishes OUTBACK from OUTOUT by file bytes. Retain the explicit mapping workflow for unmatched copies. Qualify the new recognition path on Windows and Linux.
- EPC 005.IMD now favors the recorded 5 × 1024 sectors over a 10 × 512 regrouping when other evidence ties. The reviewed EPC files also distinguish companion RAW copies. Keep PC8000 and EPC evidence separate.

- Save reviewed investigation results as reusable definitions and explicit physical-layout profiles, retaining proposed/confirmed status, source hashes, changed fields, algorithm/tool versions and verification results.
- Revalidate saved results against each new image. Preserve aliases and distinct physical profiles; do not turn a successful prior selection into automatic confirmation of another capture.
- Generalize parameter-derived definition export where supported, building on the Amstrad interchange milestone. Keep upstream contribution records; public submissions remain separate authorized actions.

**Investigation acceptance:** Apply saved structural definitions to independent images, reject stale or conflicting evidence, and verify exported definitions with independent cpmtools where interchange is claimed. Test review, cancellation, source preservation and all five targets.

### v2.8 — Broader recovery coverage and file integrity overlays

- Continue format investigation with supported multihead, sparse and partially captured layouts, building on qualified mixed-layout mappings. Expand file-coverage analysis to additional supported filesystem variants; unavailable directory records remain unavailable unless independent evidence establishes them.
- Link each file to verified physical coverage. Show readable, uncertain, missing and unmapped regions, explaining the evidence behind the state rather than inferring integrity from a legible directory.
- Retain complete-file verification, parameter conflict reports, reusable definitions and unfamiliar-image holdout checks from earlier milestones.

**Acceptance:** Independent file-byte oracles and deliberately incomplete/conflicting captures establish coverage behavior. Withhold incomplete exports, preserve observations and qualify each added layout/overlay on all five targets. No speculative reconstruction is implied.

### v2.9 — Cross-capture investigation evidence and project foundations

- Continue general investigation improvements using the accumulated holdouts and unresolved structural patterns; choose bounded additions from evidence rather than promising universal recognition.
- Add a recovery evidence map linking matching and conflicting observations across related captures to their source provenance. Keep user-selected recovery decisions distinct from automatic format hypotheses.
- Version portable investigation reports and reusable result records so sources can be revalidated and the records can become inputs to v3.0 Recovery Projects. Persistent project storage and resume behavior remain subject to the v3.0 design review.

**Acceptance:** Reopening/importing evidence detects changed sources and preserves uncertainty and provenance. Conflicting captures remain separate; no automatic preferred-copy choice or merge. Qualify delivered evidence workflows on all five targets.

## Intelligent format investigation — approved direction, December 4, 2026

**Goal:** Bring Workbench's local image-based investigation as close as practical to the manual workflow demonstrated on the Maslin captures: inspect the evidence, test bounded explanations, verify extraction, explain differences and propose a reusable interpretation. This is deterministic offline analysis. Historical research through the internet and AI interpretation of external historical documents are outside this goal. A tested filesystem interpretation does not establish original machine identity or historical authenticity.

The first increment is near-match investigation, implemented in the current macOS 2.4 development preview. It tests bounded one-field neighbours, verifies complete extraction, and requires editor review. Mixed-layout investigation has an initial read-only increment for completely observed boot prefixes and extra captured tracks; editable reverse mapping and broader discovery remain planned. The remaining increments are approved roadmap work. User-confirmed December 6: deliver bounded format-investigation improvements in every milestone from v2.5 onward. The release allocation below complements the capability sequence; complete-file verification and independent holdout testing continue across releases. Recognition remains evolutionary and is not a universal-success release gate. Each milestone requires its own implementation and qualification.

| Milestone | Investigation delivery |
| --- | --- |
| v2.5 | Parameter-block evidence, explicit complete-file verification reports and unfamiliar-image holdout baseline. |
| v2.6 | Broader mixed boot/data layouts and independently qualified reverse mappings. |
| v2.7 | Reviewed reusable definitions/profiles, provenance and parameter-derived interchange. |
| v2.8 | Broader partial/multihead coverage and linked file integrity overlays. |
| v2.9 | Cross-capture evidence maps and versioned investigation records for project integration. |
| v3.0 and later | Integrate investigation into resumable Recovery Projects and continue bounded structural discovery, coverage and verification improvements; no universal-recognition completion target. |

| Sequence | Increment | Required outcome |
| --- | --- | --- |
| 1 — current | Near-match investigation | Compare structurally compatible catalogue definitions, test bounded changes to reserved space, allocation/directory settings and supported sector translation, reuse general side-order/logical-track trials, and present the exact differences for review. Eagle-like one-reserved-track variants must be proposed without knowing their machine name. RAW reordering retains an explicit geometry/source-order hypothesis. |
| 2 — planned | Parameter-block discovery | Locate candidate DPBs and related on-image settings, report byte offsets and decoded fields, and test them against actual directory/allocation and extraction evidence. Reject accidental byte-pattern matches, invalid ranges, inconsistent copies and unsupported variants. Repeated patterns support a hypothesis; they do not prove it. |
| 3 — planned | Mixed-layout investigation | Relate differing boot/data track sizes, densities, sector numbering, logical-versus-physical track grouping and additional captured tracks to candidate filesystem space. Explain retained/excluded regions and unavailable records. Preserve the complete source; require a verified reverse mapping for editable structured views. Never fabricate missing data or silently discard extra tracks. |
| 4 — planned, strengthened incrementally | Complete file verification | Attempt complete extraction of every listed file through the authoritative engine, verify allocated sectors and byte counts, and record per-user filename, size, attributes and content hashes. Explain incomplete/unavailable reads. Runtime extraction establishes readability under the interpretation; independent fixture oracles establish correctness during qualification. Both are distinct from historical authenticity. |
| 5 — planned | Reusable confirmed definitions and provenance | Save user-reviewed definitions and layout profiles with source hashes, proposed/confirmed status, changed fields, algorithm/tool versions and validation results. Reuse relevant evidence without treating a previous click or empty directory as truth. Preserve catalogue aliases; group equivalent semantics without merging distinct physical profiles. Track locally qualified additions in the upstream contribution index, with external submission as a separate authorized action. |

**Documented RAW reconstruction:** The RM example has a verified 81920-byte reconstructed RAW with one explicitly reported zero-filled slot, separate from the original capture. The exclusive publisher writes JSON/text reports before publishing RAW and rolls back failures. A user-facing export action and automatic recognition of reconstruction reports remain follow-up work; ordinary recovery browsing still never silently fills or saves a disk image.

**Tool coverage and tutorial:** Larry’s workflow is a required baseline, not an exclusive toolset. Audit his tools plus additional investigation capabilities; begin with a worked tutorial and optional checks. Automate repeated validated patterns later, and present tested alternatives for user choice without hiding uncertainty. The macOS 2.4 recovery preview now covers single-head CP/M 2.2 captures whose complete directory is recorded: it traces per-file coverage, withholds incomplete files, and exports boot bytes only when the entire reserved region is recorded. Temporary probe slots are never accepted as recovered evidence or exposed as disk-image output. Recovery of unavailable directory slots, multiple-head mappings and other filesystem variants remains planned. See [the tool-first delivery agreement](design/DISK_INVESTIGATION_WORKFLOW.md).

**Definition comments:** Retain supported LibDsk preset, recording mode/rate, physical geometry, sector IDs and tested side order as comments where observed or independently qualified. Label RAW geometry and source order as hypotheses. Preserve these notes through editor import, review and export; comments do not change image interpretation.

**Evidence presentation:** Distinguish strongly supported, plausible, ambiguous and insufficient-evidence results. Strong support requires a populated directory, clean supported structural checks and successful complete extraction. Empty-directory/size-only matches never identify a format. Multiple distinct successful interpretations remain explicit alternatives; file count or familiar machine names do not settle ambiguity. A work limit or cancellation means incomplete investigation, not proof of no matching format. Show assumptions, changed parameters and remaining limitations beside the proposed format, with Review proposed format… and exportable evidence.

**Controls and acceptance:** Keep originals and active unsaved sessions unchanged during all trials. Validate definitions through cpmtools; reuse container readers, the existing private-view model and editor instead of adding a parallel filesystem parser. Bound candidate generation, extraction and response size; support cancellation. Require user review before persisting a proposed definition/profile, and ordinary Save/Save As before publishing image changes. Retain regression coverage for positive, empty, malformed, ambiguous, mixed-layout and partially captured cases, with historical provenance and independent byte oracles. Cross-platform qualification remains a release gate for each delivered increment.

## Priority order — unfamiliar images to trustworthy extraction

Approved following review of Larry Kraemer’s workflow: prioritize broader verified layouts; linked allocation and sector maps; guided definition investigation; portable investigation reports; reversible interpretation transforms; then persistent Recovery Projects. Deliver useful visual views before v3.0 as their evidence is qualified. Reviewed batch recovery and additional repairs retain their milestones but depend on trustworthy interpretation; physical-media write-back stays longer-term. Browser-style tab movement remains in v2.3.

## Linked visual investigation — target v3.0, earlier delivery encouraged

**Agreed workflow coverage (December 3):** Use Larry Kraemer’s image-based workflow as the design and long-term acceptance model, including independently implemented ANADISK-style analysis. Workbench should cover every applicable image-based step; examining a live CP/M system remains external. Build a worked-example coverage ledger and keep observations, hypotheses and verification distinct. See [the agreed workflow](design/DISK_INVESTIGATION_WORKFLOW.md). This direction does not expand 2.4 release gates or adopt the supplied proposal’s later version assignments.

**Status:** Agreed December 2, 2026. Make visual disk investigation a central part of v3.0 alongside Recovery Projects. Ship independently useful views in earlier v2.x releases when their evidence, UI and platform tests are ready; the v3.0 target is not a reason to hold a completed view. These are planned features, not claims about the current release.

**User outcome:** See what is on a disk, where it lives, and what might be wrong. Link the file list, filesystem allocation and physical sector evidence so selecting a file highlights its blocks and corresponding sectors; selecting a block or sector explains its ownership and recorded condition.

| View | Required behavior | Earliest useful milestone |
| --- | --- | --- |
| Allocation map | Select a file to highlight its blocks; select a block to identify its owner(s). Distinguish reserved/system space, directory blocks, allocated blocks and unallocated space. Surface conflicting allocation references. | v2.3, independently of physical comparison, if filesystem evidence is qualified |
| Track and sector map | Visualize physical tracks, sides, sector sizes, mixed layouts, missing records and recorded capture errors; navigate to existing sector details and hex bytes. | v2.3–v2.4, alongside comparison and broader mapping |
| File integrity overlay | Trace files to affected sectors only where the mapping is verified. Distinguish complete readable content, uncertain content, missing data and unknown coverage; explain each conclusion. | v2.4–v2.5, as qualified mappings and recovery coverage permit |
| Visual image comparison | Highlight changed files, directory changes and physical differences outside the filesystem; link corresponding evidence from both images without conflating equal files with equal captures. | v2.3, extending the existing Compare Images workflow |
| Recovery evidence map | Show readable, uncertain and absent regions; display matching and conflicting observations from related captures with source provenance. | v2.5 onward, integrated into persistent Recovery Projects by v3.0 |

**Acceptance:** Use real backend findings and deterministic synthetic fixtures, not decorative or inferred block colors. Linked selection must honor filesystem skew and mapping exactly once. Preserve duplicates and conflicting owners; distinguish unavailable mapping from missing sectors. Unallocated does not mean blank or disposable. Recorded capture errors do not establish archive corruption, and a readable sector does not establish that its bytes are historically correct. Combine color with symbols, text and an accessible legend; explain findings on selection without interrupting ordinary browsing. Preserve original captures and unsaved work. Qualify every delivered view on all five targets.

**Demonstration:** Replace illustrative website mockups with recordings of released functionality. Once implemented, demonstrate selecting a file, highlighting its allocation and inspecting the corresponding sectors. Label future concepts as planned until they ship.

## v3.0 — Recovery Projects

**Status:** Agreed roadmap direction, confirmed December 1, 2026. Detailed design and implementation require separate review after the v2.x recovery milestones.

**Product goal:** Make recovery repeatable, understandable and easy to resume, with the linked visual investigation views above as a central part of the experience. Preserve the whole investigation—comparisons, findings, decisions and file provenance—so Workbench provides a coherent recovery workflow beyond individual command-line operations.

Bring related images, selected definitions/mappings, comparisons, findings and recovery decisions into a persistent project. Let users resume an investigation, revalidate source hashes, review a recovery plan, and trace each recovered file back to its source image, user area and evidence. Export a reviewed recovery result with a report of decisions and unresolved limitations.

A future design review must specify project storage/versioning, source identity and external-change handling, the treatment of unsaved working images, privacy in exported reports, and interruption/recovery behavior. Acceptance must include reproducible recovery from multiple sources, source preservation, provenance for each recovered item, stale-source detection and safe resume across all supported platforms. This milestone does not authorize automatic preferred-copy selection, speculative reconstruction or automatic merging.

## Longer-term backlog — no assigned release

- CFI image support: investigate the PcW16 rescue-disk kit (`pcw16_os/BOOT112.CFI`, `FDCOPY.COM`, `README.TXT`). Identify the CFI container structure and any existing LibDsk reader; qualify read-only inspection and lossless conversion before considering writing. The supplied README describes recreating a 1.44 MB rescue floppy using FDCOPY, but does not document the container. Preserve this as a future format sample; do not assume a CP/M filesystem or change the original kit. Requested December 4, 2026.

- Graphical filesystem/sector editing beyond the approved evidence-based repairs. Existing read-only hex views remain available.
- Physical image merging and speculative reconstruction of incomplete data.
- Physical floppy-drive access, low-level track editing and flux editing.
- Editable Image Properties, with a design that distinguishes reinterpretation, working-image modification and reusable disk-definition authoring.

These items need separate scope and safety/design review before milestone assignment. Batch text-export conversion is already delivered and is not deferred work. Graphical filesystem checking, limited controlled repairs, filesystem comparison and candidate diskdefs are also delivered; future milestones extend them rather than reintroduce them.


### Disk-definition catalogue persistence and CLI integration — milestone TBD

Carry this proposal forward for milestone assignment after the v2.5 release. Workbench already supports external diskdefs catalogues; this item concerns making user-authored or imported definitions persistent and making the same effective catalogue available to bundled command-line tools.

- Keep the bundled catalogue as the read-only baseline. Store user-added, edited, or imported definitions in a separate persistent user catalogue under the platform's application-data location.
- Reuse the existing diskdefs parser and editor validation. Reject invalid changes before replacing the saved catalogue, and provide actionable diagnostics, including the offending definition and line where available.
- Define deterministic resolution when a user definition has the same name as a bundled definition. The resolved catalogue must contain one effective definition per name; do not assume that concatenating files establishes the intended precedence.
- Save changes through a temporary file and replacement. Preserve an invalid existing overlay for recovery; if it cannot be loaded, fall back to the bundled catalogue and show a clear, non-blocking repair/reset message.
- Provide editor actions to save a definition to the user catalogue, remove an individual user override, and restore the bundled defaults. Preserve import/export of cpmtools-compatible diskdefs.
- Make the bundled CLI use the same resolved catalogue by default. Define how explicit `/diskdefs=PATH` interacts with the user catalogue, and verify the cpmtools file-selection mechanism; `-f` selects a format name, not a catalogue path.
- Qualify persistence, duplicate-name precedence, malformed-overlay recovery, reset, and GUI/CLI parity on all supported targets.

Remote catalogue updates and upstream-submission shortcuts are optional follow-on ideas, not part of this minimum scope. Assign these features to milestones only after reviewing dependencies and release scope.

## Engineering controls

- Maintain the Qt GUI → Python broker → isolated native helper architecture unless a consequential change is reviewed and approved.
- Use cpmtools as the authoritative filesystem engine and `diskdefs` interpreter; do not add an application-level format whitelist.
- Treat RAW compatibility with **independent, unmodified cpmtools** as the container interoperability invariant.
- Keep source images safe through the existing private working-image and Save/Discard model. Require explicit user approval for proposed diagnostic or repair modifications and explicit Save or Save As for publication.
- Preserve LibDsk's authority for supported container sector I/O and the existing dedicated adapters where applicable.
- Keep format investigation and filesystem maintenance distinct. They may share diagnostics and image-session context.
- Make analysis deterministic and explainable. Identify supporting evidence and distinguish plausible interpretations from verified findings.
- Make each intermediate release independently useful.
- Test and review each milestone independently. Do not interpret this roadmap as authorization to implement all milestones in a single Work assignment.
- Resolve open implementation details in the milestone where they matter, without reopening approved product requirements.
- Treat the approved 1.0 product/UI design as feature-frozen; **Show All User Areas is required** for 1.0, while the future file viewer is not a release blocker.

**2.3 final packaging (December 3):** Both feature and packaging PRs are merged. All five 2.3.0 Release builds and their portable downloads pass final checks; see `docs/validation/v2.3-release/final`. Matching source and checksum assembly is the final local preparation step. Tagging/publication remains separate.

## Upstream contribution tracking

Locally qualified format additions intended for eventual contribution are indexed in [docs/upstream](upstream/README.md). The Eagle PC 320 KiB definition is recorded with its exact entry, provenance, ordering requirements and 23-file extraction evidence; it is not yet submitted or accepted upstream. This tracking does not add public submission as an automatic release action.

## Candidate capture qualification — December 4, 2026

Delivered bounded single-head terminal-repeat handling and byte-proven RAW/sibling capture linkage for conservative intact-file recovery. Original observations and source hashes remain available. See validation/v2.4-candidates. This does not establish missing boot bytes. Multihead sparse recovery and incomplete-directory reconstruction remain future work; neither is inferred from this qualification.

## Recognition corpus audit — December 4, 2026

Use the 195-image unresolved cohort as a measured recognition regression corpus.
The first general fix supports bounded unaddressed scan tails as read-only
filesystem views; ten images pass full independent extraction in all three
containers. See validation/v2.4-recognition. Continue with address conventions,
mixed boot/data geometry, catalogue/skew coverage, per-file and boot-region
error coverage, and parser/converter failures. Separate verification-harness
limitations and non-CP/M archives from actual reader defects. Preserve baseline
results so improvements are measured rather than inferred from batch totals.

Recognition follow-up: complete captures with consistent recorded head labels
can be interpreted read-only, including RAW linked by full payload equality.
Use that evidence for bounded neighbouring-definition searches. Preserve
competing file manifests when clean candidates disagree; do not promote them
to new named formats automatically. Report newly readable disks separately
from new definitions and verification-procedure corrections.

Mixed boot/data recognition follow-up: feed a fully recorded, bounded
nonuniform boot prefix into neighbouring-definition search; carry the effective
byte offset and filesystem extent through extraction and review. RAW may use
sibling evidence only after complete payload matching and exact physical-track
boundary checks. Keep generated zero-boot definitions portable to stock
cpmtools by emitting boottrk 0. The ALSPA and Xerox capture additions are
tracked for eventual upstream review; no submission is automatic.

Recorded-parameter recognition: use validated DPB bytes to constrain geometry,
allocation and extent packing, then test sector translation separately. Support
logical tracks spanning physical sides, retain competing results and report
bounded-search limits. Current little-endian CP/M 2 scanning is conservative;
broader DPB variants, explicit BIOS translation-table evidence and other
architectures remain future coverage. The Sanyo and shared Televideo entries
are tracked locally for upstream review, with no automatic submission.


Recognition batch follow-up (December 5): ordinary complete captures can supply
validated DPB evidence, with linked DPH/XLT pointers constraining sector skew.
Parameter-backed complete prefixes may exclude bounded terminal records from a
private filesystem view while preserving every original record. Check extent
continuity independently of readable listings; distinct extent factors can list
the same names while losing leading bytes. Support historical lowercase names
with explicit case-collision refusal. Reuse cached inventories and completed
verification stages; invalidate only relevant dependencies, test affected groups,
and reserve whole-corpus reruns for release checkpoints. See
validation/v2.4-recognition/batch-176/README.txt. Persistent recovery projects and
broader non-CP/M coverage remain follow-up work.

Terminal-error coverage: keep archive findings separate from filesystem-byte
coverage. A complete parameter-backed region may be usable despite unrelated
errors beyond its extent. A catalogue-sized complete prefix may retain bounded
short erroneous terminal observations without inventing records. Interior errors
and normal track-sized failures still require sparse recovery. Nine more disks
qualified under these shared rules; no whole-corpus rerun was performed.

Unused recorded heads and old TD0 compression (December 5): complete single-sided
views may retain a wholly empty physical head, or a head containing only proven
unaddressed observations, without inventing sectors. Exact terminal rereads must
match original bytes; missing nominal boot tracks remain unavailable. Bounded
old-advanced TD0 1.x LZW expansion now feeds existing native checksum validation
and the converter in private scratch storage. Six DEC captures qualify with
existing dec_pro geometry. Keep packaging runtime-module coverage synchronized
with recognition dependencies; all top-level reader modules are now staged.
See validation/v2.4-recognition/batch-176/README-unused-head-and-legacy.txt.

## VDK-80 comparison — December 8, 2026

The [technical gap analysis](research/VDK80_GAP_ANALYSIS.md) compares released
v2.5.0 with pinned VDK-80 source. Existing ranking, DPB evidence, source
preservation and reviewed recovery are retained. No release-blocking regression
was established; this work does not alter the v2.5.0 release.

The [JV3](validation/v2.6-jv3-inspection.md) and
[DMK](validation/v2.6-dmk-inspection.md) inspectors provide the recommended
read-only inventories. Consistent layer-specific recognition outcomes and focused discovery/false-positive
fixtures remain investigation candidates. Broader parameter inference stays within the
existing intelligent-investigation sequence. Positive foreign-filesystem
identification is an unassigned pre-3.0 candidate pending documented positive and
negative fixtures. Partial coverage remains under v2.8 and evidence persistence
under v2.9/v3.0. No foreign modification, physical-drive or mounting scope changes
are introduced. See [technical references](TECHNICAL_REFERENCES.md) for attribution.
