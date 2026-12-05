# CP/M Image Workbench 2.4.0

## Release status

Feature-frozen 2.4.0 candidate qualified on all five targets; release files are prepared for final review. No release tag or public release has been created. See [qualification records](validation/v2.4-release/final/README.md).

## Workbench interfaces

- The Filesystem Inspector keeps its allocation map, filtered file list and extent/block details together. File selection immediately highlights referenced blocks. Directory slots and findings remain accessible; pane dividers and view state are preserved.
- The Physical Disk Inspector links its recorded track/sector map to sector details and original hex/ASCII bytes. It retains duplicate observations, unavailable payloads and capture errors. The byte view fits 256 bytes, with zoom controls and a scrollbar for larger sectors.
- Comparison pages retain independent source observations and linked inspectors. Investigation results can be reviewed in the compact cpmtools/LibDsk editor or used as the starting point for a custom format.
- The format editor provides live generated definitions/layout previews, relevant catalogue matching, explicit use of a selected match and Save/Discard/Cancel protection for changed drafts.

## Reviewed interpretations and preservation

- Broader qualified multi-sided mapping handles alternating and side-major track order, sector numbering and supported mixed layouts. Unsupported or ambiguous interpretations remain inspectable or read-only.
- Changing an open document's format validates a private view first. Incompatible changes preserve the active format, filename, directory and unsaved work.
- Explicit physical profiles can now complement payload bytes for existing IMD, JV3 and DMK captures. Mapping determines physical slots, payload complementation produces the filesystem view, and cpmtools applies filesystem skew once.
- Editing remains private. Same-container Save and Save As reverse complementation and check the decoded round trip. Unchanged IMD capture structure, comments and compressed records are retained where applicable; DMK payload CRCs are updated for actual physical bytes.
- Version-3 interpretation records preserve complemented-data settings across restarts and export/import. Save can publish an image-name.cpmformat.json record with the image. Plain FDF files and legacy mapping sidecars do not silently substitute for that interpretation.

## Reliability and recovery

The candidate includes the recognition and TD0 reliability improvements accumulated before the release freeze: bounded parameter-based investigation, supported directory variants, explicit ambiguity, literal stored-name handling and read-only recovery of independently covered files and reserved boot bytes. Original captures and unresolved records remain available; missing bytes are not silently filled. Recognition remains an ongoing development stream, with no claim of universal format discovery.

## Supported boundaries

Complemented interpretations currently require an explicit supported IMD/JV3/DMK physical layout and retain the source container type when saving. New complemented-image creation, RAW/TD0 authoring and cross-container complemented output are deferred. Original physical inspection shows recorded bytes, not silently normalized filesystem bytes. Older releases do not apply version-3 stored interpretations.

Nonblocking interface refinements and the comprehensive keyboard/accessibility audit move to v2.4.1. Additional recognition work is independent of release readiness.

## Qualification and packaging

The release candidate passed the combined application/backend, Save/Discard/reopen/source-preservation, negative-case and packaged-runtime checks on macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64. Existing historical-subset results do not establish qualification of the combined candidate. x86-64 guest checks use emulation rather than native x86-64 hardware. Matching corresponding source, third-party notices, portable packages and verified checksums accompany the prepared downloads. Publication remains a separate action.
