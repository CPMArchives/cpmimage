# CP/M Image Workbench 2.4.1

This release improves keyboard access, file actions and inspection workflows. Qualified on macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64.

- Open menus directly with Option+F/E/V/W/S/H on macOS or Alt+F/E/V/W/S/H on Windows/Linux. Assigned letters activate commands immediately. Mac menus retain native styling and arrow navigation; System Tracks commands live under Edit → System Tracks.
- File right-click menus expose View, Export, Copy, Cut, Paste, Rename, Move, Delete and Attributes using the same actions and enablement as the menu bar.
- Attributes supports mixed-state batch editing and an Advanced disclosure for F1–F4. Only explicitly changed bits are applied; unrelated recorded bits are preserved. The dialog expands and collapses to fit its contents.
- The Physical Disk Inspector's upper map has independent +/−/Fit controls, readable zoomed cells and scrolling.
- File previews offer Auto, Original bytes, Squeezed (Q), Crunched (Z) and CrLZH (Y) interpretation. Escape closes the viewer. Recognized archives open to a member list, with member viewing/export and nested archives.
- Improved keyboard focus, context menus, map navigation and cancelled-dialog focus restoration. Read-only sessions explain limitations and conversion availability.

## Downloads and source

Choose the download for your platform and architecture. Linux downloads are self-extracting executables; make them executable before running. The Mac DMG contains an ad-hoc signed application; Apple notarization is not claimed.

`SHA256SUMS.txt` covers all five downloads and the complete corresponding-source archive. Use the attached corresponding source for pinned dependency archives, modified renderer sources, patches and build records; GitHub's automatic source archives do not include all dependency inputs.

Application builds identify `4cc61ad`; corresponding source identifies `1b2bf69`. Application/packaging code is identical between those revisions; subsequent commits record qualification. [Qualification evidence](https://github.com/CPMArchives/cpmimage/tree/v2.4.1/docs/validation/v2.4.1) records affected final checks and reused unchanged baseline results. Windows x86-64 uses ARM emulation and Linux x86-64 uses QEMU/binfmt. Two optional backend fixture checks are explicitly skipped. Automated checks do not certify every physical Fn/media-key, input-method, native file-picker or screen-reader configuration.

Zoom keyboard shortcuts and broader interpretation/recognition research remain follow-up work.
