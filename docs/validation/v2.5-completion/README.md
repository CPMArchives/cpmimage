# v2.5 interpretation and reviewed recovery integration

Development integration of the existing console/live-preview branches. Native macOS checks cover failed-open retention, original-byte inspection, directory-only previews, stale replies and reviewed batch recovery. Real backend tests verify source preservation, content fingerprints, no-clobber publication, revision checks, private-image atomic imports, supported attributes and Discard. All 55 focused result groups pass across macOS ARM64, Windows ARM64/x86-64 and Linux ARM64/x86-64; see final-result.json. This is targeted feature qualification, not the final complete release qualification.

Physical inspection without a filesystem retains IMD/TD0 sector observations; other containers expose original bytes without inventing geometry. Recorded capacity is used only to exclude whole-image contradictions; scoped interpretations remain available through All definitions. Repeated capture records do not count as additional filesystem capacity.

The first Linux console runs used the package root instead of bin as the utility directory. Their failures are retained in linux/; linux-followup/ records passing reruns with the corrected environment, without app changes. Windows and the new live-interpretation/recovery checks passed without that adjustment. The isolated Mac packaged-runtime probe also passes preview, original-byte inspection, selected-content recovery, import/Discard and unchanged source/package checks.

The batch starts with no selected source. Prepared imports are applied together, using the reviewed destination revision. A cancelled batch keeps completed host exports and identifies files not imported; no source copy is selected automatically.
