# CP/M Image Workbench 2.5.0

This release adds the guided command console, live interpretation trials, reviewed batch recovery and consistent zoom shortcuts.

- **Built-in Command Console:** run bundled cpmtools, LibDsk and ImageDisk utilities directly. Filtered suggestions, gray completions, arrow-key acceptance, contextual help, active-image defaults, scrollback, copying and command history guide command entry. Modifying the active source creates a separate edited copy and offers to open it.
- **Live format interpretation:** browse physically plausible definitions with directory-only previews. Apply performs full checks; cancelled or failed trials preserve the current session and unsaved edits. Images without a readable filesystem remain available for physical inspection. Recognized candidates receive initial selection without hiding alternatives.
- **Reviewed batch recovery:** choose each source copy explicitly, export without overwriting existing files, or import complete reviewed copies into a private working image. Content fingerprints, destination revisions and per-row outcomes protect review decisions. Save publishes image edits; Discard reverses them.
- **Consistent zoom shortcuts:** Cmd/Ctrl + and − zoom, 0 resets or fits, and unshifted = also zooms in. Focus selects the pane being changed.
- **Physical inspection:** sector details are visible by default; Technical evidence substitutes diagnostic JSON. Physical-only tabs identify their source. General mixed-prefix reading retains both an explicit prefix and subsequent reserved logical tracks.

The console is line-oriented; shell expansion, pipes and full-screen terminal emulation remain outside its scope. Some scoped mixed-track layouts lack a directory-only preview even when checked Apply succeeds. Recognition research and Larry’s remaining tutorial walkthrough continue separately; neither recognition of every image nor completion of that tutorial is a release gate.

Application builds identify `918aaa3`. Subsequent source commits record qualification, final documentation and release assembly; application code is unchanged. The five supported targets are macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64. Windows x86-64 runs under ARM emulation; Linux x86-64 uses QEMU/binfmt. Optional external fixtures remain explicitly skipped where not configured. See [release qualification](validation/v2.5-release/README.md) for the exact checks and retained baseline evidence.

The macOS DMG includes an Applications shortcut and an ad-hoc signed app. Apple notarization is not claimed. Linux downloads are self-extracting executables; make them executable before running.

Use the attached complete corresponding-source archive for pinned dependency inputs, the modified WordStar renderer, local patches and build records. GitHub's automatic source archives do not include all of those inputs. `SHA256SUMS.txt` covers all five downloads and the corresponding-source archive.
