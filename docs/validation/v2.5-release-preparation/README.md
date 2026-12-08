# v2.5.0 release preparation — December 7, 2026

Application candidate: `4869ed9`. This is not a published release or a completed five-target release qualification.

## Completed

- Bounded Teletek comparison: v2.4.1 has the mixed-track opening limitation; current mapping fix supports it. Corrected the new physical-plausibility prefix arithmetic and recognized-choice selection. See ../v2.5-mixed-track-opening.
- Mac Release-configuration build, Preview identity 2.5.0 / 4869ed9.
- 37 isolated GUI checks and 9 backend suites (46 result groups). The initial menu-inventory expectation omitted the new console M mnemonic; test-only correction passes in the retained follow-up. Other groups pass. The mixed-boot suite skips its separate stock-cpmtools check when not configured; independent historical extraction evidence is retained separately. Tests may report explicitly gated optional fixtures as skipped; see raw logs.
- Native macOS menu check exits 0.
- General package check passes byte-verified and rapid exports, final-track cases, runtime isolation and unchanged package/source inventory.
- Portable integration probe passes direct bundled utility access, separate edited copies, active-source write refusal, effective definitions, directory-only preview, original-byte inspection, reviewed fingerprint recovery, atomic private import/Discard and source/package preservation.
- Help corrected for Cmd/Ctrl0 reset, = zoom-in, console columns and inspector details. Release notes and roadmap updated.

## Outstanding release gates

- Windows ARM64/x86-64 and Linux ARM64/x86-64 final affected checks against this candidate. UTM CLI lists no VMs in the current environment; macOS denies access to UTM's group-container storage, including an escalated read. Earlier five-target feature results remain valid for their recorded revision but are not final results for this correction.
- Restore the existing VM qualification environment, rerun changed paths, then review the combined final result.
- Finish final release identity and package review; assemble all five downloads, complete corresponding source (including pinned dependency inputs and local patches) and checksums from the qualified revision. Validate relocation and installation surfaces.
- Merge the reviewed implementation and preparation commits. Tagging, publishing the release, replacing website downloads and claiming release-ready status remain separate final actions.

## Deferred scope

Larry's remaining walkthrough, broader unknown-image recognition, further parameter-evidence presentation and additional investigation examples/holdouts are follow-up work. Existing bounded parameter scanning and evidence reports remain available. Some scoped mixed-track layouts cannot supply native directory-only preview even when checked Apply works; this limitation is documented in Help and release notes. Do not infer a general-purpose terminal or automatic preferred-copy recovery.
