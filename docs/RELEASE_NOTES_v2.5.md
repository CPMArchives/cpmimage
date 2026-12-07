# CP/M Image Workbench 2.5.0 — release preparation

Not yet published. Final cross-platform qualification and release assembly remain pending.

- **Built-in Command Console:** run bundled cpmtools, LibDsk and ImageDisk utilities directly. Filtered suggestions, gray completions, arrow-key acceptance, contextual help, active-image defaults, scrollback, copying and command history guide command entry. Modifying the active source creates a separate edited copy and offers to open it.
- **Live format interpretation:** browse physically plausible definitions with directory-only previews. Apply performs full checks; cancelled or failed trials preserve the current session and unsaved edits. Images without a readable filesystem remain available for physical inspection. Recognized candidates receive initial selection without hiding alternatives.
- **Reviewed batch recovery:** choose each source copy explicitly, export without overwriting existing files, or import complete reviewed copies into a private working image. Content fingerprints, destination revisions and per-row outcomes protect review decisions. Save publishes image edits; Discard reverses them.
- **Consistent zoom shortcuts:** Cmd/Ctrl + and − zoom, 0 resets or fits, and unshifted = also zooms in. Focus selects the pane being changed.
- **Physical inspection:** sector details are visible by default; Technical evidence substitutes diagnostic JSON. Physical-only tabs identify their source. General mixed-prefix reading retains both an explicit prefix and subsequent reserved logical tracks.

The console is line-oriented; shell expansion, pipes and full-screen terminal emulation remain outside its scope. Some scoped mixed-track layouts lack a directory-only preview even when checked Apply succeeds. Recognition research and Larry’s remaining tutorial walkthrough continue separately; neither recognition of every image nor completion of that tutorial is a release gate.

Earlier combined feature checks passed on all five targets. Qualification of the final candidate is tracked separately; do not represent earlier results as final checks. Downloads, complete corresponding source and SHA-256 checksums will be assembled from the final qualified revision before tagging/publication.
