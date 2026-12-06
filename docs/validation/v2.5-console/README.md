# v2.5 command console — focused development checks

The console is available from Workbench → Command Console. It resolves the bundled utilities directly, uses a command/option catalogue for completion and contextual help, and snapshots the effective CP/M definitions through the active broker. The command/format/image completion sequence, quoted paths, clipboard/history, empty-image menu route and process-tree cancellation pass focused Mac ARM64 tests. Nine backend cases cover real listing/export/edit operations, source preservation, open image and hard-link protection, cooperative ownership conflicts, explicit write confirmation, literal shell characters and effective custom/session definitions.

The command catalogue describes cpmtools 2.23, LibDsk 1.5.22 and the pinned imd-utils revision in packaging/dependencies.json. Its built-in LibDsk geometry/driver suggestions were enumerated from the bundled 1.5.22 dskid; runtime --formats/--types commands can expose additions. CP/M identifiers come from the effective active catalogue, not this LibDsk list.

This is a line-oriented command console, not a shell or full-screen terminal emulator. Native full-screen utilities need a real terminal. Image writes require confirmation, are direct rather than private Save/Discard edits, and cannot target open Workbench images. The runner holds existing ownership locks through command exit, while the GUI contains and cancels the process tree. Reads/exports of the saved source remain possible; pending private edits are explicitly excluded.

Final source 05bfe1a passes the five console GUI functions and nine backend cases on macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64. The existing direct-menu regression also passes (Mac baseline reused; guest final runs included it). The Mac uses Cocoa windows; Windows uses native Qt windows; Linux uses Xcb/Xvfb. x86-64 runs are emulated on ARM hosts. Input-method coverage exercises the composition routing guard; it does not certify physical keyboards, input methods or screen readers.

Baseline a67bf87 and final 05bfe1a reports, source manifests and build/test drivers are retained separately. The final follow-up adds detailed format help, attached-option completion, matching beyond the initial path-list limit, composition routing, and a regression for Enter inadvertently activating the directory chooser. Ordinary native Mac checks and the final routing case pass; an earlier synthetic native-composition experiment was stopped rather than counted as a pass.

The local Mac v2.5.0 Preview bundle passes strict signing verification and packaged-runtime checks with an isolated Python environment: bundled listing/export, verified exported bytes, refusal to write an open image, effective catalogue access, and unchanged source/package bytes. See macos-arm64-package.json. The preview is under /tmp/cpmwb-v25/console-preview; it does not replace an installed application.

This is focused development evidence, not final combined v2.5 release qualification. No release has been published.

## Physical Right Arrow follow-up

User testing found that completion ignored physical Mac arrow keys. Qt reports macOS arrows with KeypadModifier, while the initial tests sent NoModifier. The new commandConsolePhysicalArrowCompletion regression fails before the fix (cpml remains cpml) and passes afterward, accepting command/format/image defaults with KeypadModifier while preserving in-line movement and Shift+Arrow behavior. Ordinary completion/execution and composition-routing checks also pass with Cocoa. This follow-up is Mac-focused; the preceding five-target baseline is retained above. Qt documents the arrow flag in https://doc.qt.io/qt-6/qt.html#KeyboardModifier-enum.
