# v2.5 command console — focused development checks

The console is available from Workbench → Command Console. It resolves the bundled utilities directly, uses a command/option catalogue for completion and contextual help, and snapshots the effective CP/M definitions through the active broker. The command/format/image completion sequence, quoted paths, clipboard/history, empty-image menu route and process-tree cancellation pass focused Mac ARM64 tests. Nine backend cases cover real listing/export/edit operations, source preservation, open image and hard-link protection, cooperative ownership conflicts, explicit write confirmation, literal shell characters and effective custom/session definitions.

The command catalogue describes cpmtools 2.23, LibDsk 1.5.22 and the pinned imd-utils revision in packaging/dependencies.json. Its built-in LibDsk geometry/driver suggestions were enumerated from the bundled 1.5.22 dskid; runtime --formats/--types commands can expose additions. CP/M identifiers come from the effective active catalogue, not this LibDsk list.

This is a line-oriented command console, not a shell or full-screen terminal emulator. Native full-screen utilities need a real terminal. Image writes require confirmation, are direct rather than private Save/Discard edits, and cannot target open Workbench images. The runner holds existing ownership locks through command exit, while the GUI contains and cancels the process tree. Reads/exports of the saved source remain possible; pending private edits are explicitly excluded.

Windows/Linux and packaged-runtime checks are pending. This is development evidence, not final v2.5 release qualification.
