# v2.5 interpretation and reviewed recovery integration

Development integration of the existing console/live-preview branches. Native macOS checks cover failed-open retention, original-byte inspection, directory-only previews, stale replies and reviewed batch recovery. Real backend tests verify source preservation, content fingerprints, no-clobber publication, revision checks, private-image atomic imports, supported attributes and Discard. Combined Windows/Linux qualification is pending.

Physical inspection without a filesystem retains IMD/TD0 sector observations; other containers expose original bytes without inventing geometry. Recorded capacity is used only to exclude whole-image contradictions; scoped interpretations remain available through All definitions. Repeated capture records do not count as additional filesystem capacity.

The batch starts with no selected source. Prepared imports are applied together, using the reviewed destination revision. A cancelled batch keeps completed host exports and identifies files not imported; no source copy is selected automatically.
