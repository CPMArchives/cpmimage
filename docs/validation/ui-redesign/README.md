# UI redesign validation

Implemented Physical Disk Inspector and Format Investigation/Editor alongside the previously approved filesystem inspector.

Native macOS QtTest screen regression: 11 passes. Final editor/collapse/custom-workflow recheck: 4 passes. Final physical-map/keyboard/read-only-TD0 recheck: 5 passes. Original-source backend: 3 passes. Authored definition/profile backend: 17 passes. Comparison backend: 11 tests, one optional external-tool check skipped. TeleDisk metadata: 3 tests, one optional external-tool check skipped. Setup/cleanup entries are included in QtTest totals. Windows and Linux GUI qualification has not been performed for this preview.

Validated source byte identity after private working edits, capture fingerprints, duplicate scan observations, unavailable payloads, explicit layout persistence and reopening after broker restart, unsupported-profile rejection, custom editor navigation, generated previews, exact settings matching and paired section collapse. Sources remain unchanged. Existing mapping-sidecar publication retains confirmation and source checks.

Native screenshots were inspected during development. Physical-map columns represent recorded scan positions, preserving duplicate IDs and nonuniform tracks. Layout-profile records use schema version 2 so older releases safely skip them. The conceptual complement-data control is not exposed by this implementation; only supported backend interpretation fields are offered.
