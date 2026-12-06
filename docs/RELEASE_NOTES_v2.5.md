# CP/M Image Workbench 2.5 — development notes (unreleased)

These notes describe development checkpoints, not a published release or a completed v2.5 feature set.

- Focused-pane zoom shortcuts invoke existing controls: Cmd/Ctrl + and − zoom, and Cmd/Ctrl = fits or resets. Shift+= also zooms in. File and WordStar previews, allocation maps, physical track maps and sector bytes retain independent zoom and editable-text behavior. Focused checks pass on all five targets; physical keyboard/input-method and final combined release qualification remain separate.
- Ordinary catalogue interpretations have live, directory-only previews while navigating definitions, with conservative RAW extent constraints and All definitions/explanations. Apply runs normal checks; Cancel and failed trials retain the active interpretation and private edits. Stale results cannot replace the latest preview. A successful format change now updates the displayed format correctly.
- The empty window explains that an image must be opened or created before reviewing its interpretation.

Remaining v2.5 work includes broader recorded-geometry/original-container preview and inspection workflows, the built-in utility console, reviewed batch recovery, the planned investigation increment and combined qualification. Generated reading-layout proposals retain their existing reviewed workflow. Recognition research remains independent of release completion.
