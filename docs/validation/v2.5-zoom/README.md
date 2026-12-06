# v2.5 zoom shortcuts — development checkpoint

Focused macOS ARM64 Qt 6.12/offscreen checks pass for all five functions recorded here. These cover routing between panes, editable-control isolation, plus/Shift-equals handling, bounds through existing buttons, reset, and actual file/WordStar/map integration. Tests reuse the released helper/runtime/renderer; no recognition corpus was rerun. Focused checks now pass on all five targets. Windows/Linux x86-64 run under emulation; physical-key and broader input-method certification remain outside these checks.

An initial development run used an obsolete helper path and stalled in physical inspection before reaching the changed controls; rerunning with the qualified packaged helper passed. The separate final logs here use that packaged helper.

Cross-platform checkpoint: all five functions pass on Windows ARM64/x86-64 and Linux ARM64. Linux x86-64 passes all five functions with the isolated native window-activation timing follow-up at test revision 1d99242; application code remains 757a2d5. x86-64 guests use emulation. Initial transferred sources had old timestamps and reused stale objects; the final driver touches changed inputs and verifies the prototype source manifest. Initial and corrected-build attempts remain recorded.
