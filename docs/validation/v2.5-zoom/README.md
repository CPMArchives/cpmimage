# v2.5 zoom shortcuts — development checkpoint

Focused macOS ARM64 Qt 6.12/offscreen checks pass for all five functions recorded here. These cover routing between panes, editable-control isolation, plus/Shift-equals handling, bounds through existing buttons, reset, and actual file/WordStar/map integration. Tests reuse the released helper/runtime/renderer; no recognition corpus was rerun. Windows/Linux and native physical-key qualification remain pending.

An initial development run used an obsolete helper path and stalled in physical inspection before reaching the changed controls; rerunning with the qualified packaged helper passed. The separate final logs here use that packaged helper.
