# Approved Format Investigation and Format Editor design

Approved December 3, 2026. This records the approved layout and workflow; implemented in the UI redesign preview. References: format-editor-approved.html and format-investigation-approved.html. Mockup sample definitions, results and validation are illustrative, not production catalogue entries or complete backend validation.

## Workflow

Workbench's menu remains Investigate Unknown Format…. The investigation window title is Format Investigation. Look for a disk format runs analysis and displays candidates, failures and recorded-track evidence in that window. Review this format… and Create custom format… sit together beneath the results. Review opens the editor with the selected candidate; Create opens it blank and remains available without a candidate. Neither action belongs inside the editor. Returning from the editor preserves investigation results.

## Locked editor layout

Keep two peer areas side by side. From left to right: cpmtools input fields, generated diskdefs, LibDsk input fields, LibDsk layout-profile preview. In each input area, use two columns of compact fields. Numeric boxes should fit their expected values, rather than stretch across the available area. Keep previews narrow but readable. This supersedes the vertically stacked and single-column-field alternatives.

Both settings groups and their previews start visible. Collapsing a group also collapses its associated preview. Reflow on smaller displays rather than clip controls. Do not add excessive empty space or require an unnecessarily tall desktop window. Keep shared calculations, validation and actions compact below the editor. Matching existing formats uses a compact expandable summary below both areas; it updates even when collapsed.

## Linked definitions

cpmtools settings describe filesystem interpretation. LibDsk settings describe disk access/layout. Shared geometry has one editable source and derived values elsewhere, including logical tracks calculated from cylinders and heads for the supported mapping. Check the combined definition whenever either group changes. Do not silently change another explicitly entered value. Offer corrections the user applies explicitly.

Generated diskdefs updates live. Keep custom LibDsk layout/profile settings visibly distinct from diskdefs directives. Only emit libdsk:format for supported preset references. The exact supported driver settings, persistence and mappings must be verified during implementation; the mockup's proposed Workbench profile is not a claim of existing custom-layout support. Recording settings must explain driver applicability and cannot be inferred from RAW file length.

## Validation and existing formats

Recalculate capacity, directory offset and directory allocation from supported mappings. Mark required fields and impossible combinations inline. Disable Save for incomplete or invalid definitions. Image compatibility/readability is separate from internal validity; show mismatches without claiming a definition is historically correct. Never equate container byte length with physical capacity for structured images. Tests are explicit and become stale after relevant changes.

Match existing definitions as exact, possible (incomplete draft), or similar, identifying differences. Compare relevant layout and filesystem properties, not capacity alone. Browsing a match preserves the draft; replacing settings requires Use this definition. A valid custom format may be saved without a catalogue match. Saving definitions must not modify the source image.

Preserve complete existing fields, advanced mappings, checks, evidence and source identity during implementation. The mockup demonstrates a uniform geometry subset; it does not authorize dropping supported nonuniform geometry, mapping or other backend capabilities.

## Implemented backend boundaries

Explicit physical profiles are version-2 saved records; ordinary diskdefs-only records remain version 1. Older releases preserve and ignore version-2 records. The editor uses the existing strict mapping engine for IMD, JV3 and DMK verification. It does not silently apply such a profile to unsupported source containers. Named LibDsk presets and advanced cpmtools fields remain available. Recording rate and encoding use the supported six IMD modes; the complemented-data control now uses explicit version-3 saved interpretations for IMD/JV3/DMK payloads, preserving transform order and inverse writes. Cross-container output and creation of complemented images remain unavailable. Versioned interpretation export/import and per-image .cpmformat.json records preserve the flag; legacy mapping sidecars cannot carry it. No unsupported parameter is silently saved or applied.
