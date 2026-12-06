# v2.5 — unreleased development

This document records development work; v2.5 has not been released.

## Guided command console

Workbench → Command Console exposes bundled cpmtools, LibDsk and ImageDisk utilities without a launcher prefix. Filtered suggestions, gray completion, arrow-key acceptance, contextual help, active-image format/path defaults, history, scrollback and transcript copying guide command construction. Completion uses each utility's real syntax and the effective diskdefs catalogue.

The console identifies saved source bytes separately from unsaved private edits. Direct writes require confirmation, respect image ownership and cannot modify open Workbench images. Commands stream output and can be cancelled with their descendants. It is a line-oriented utility console; full-screen terminal emulation and general-purpose shell syntax are not included.

See the roadmap and focused validation evidence for remaining v2.5 work and platform qualification status.
