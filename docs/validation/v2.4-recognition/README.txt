Recognition audit — December 4, 2026

Baseline: 195 unresolved images from the original 250-image batch cohort.
No additional archives were collected. Classification is by the first observed
blocker, not proof that every disk in a group has the same ultimate cause.

33 no validated catalogue match
31 recorded read errors requiring per-file coverage analysis
30 archive descriptions identify non-CP/M scope
26 mixed track geometry
21 complete region followed by unaddressed scan samples
20 address convention or nonuniform capture
12 directory or independent verification failure
12 empty tracks or capture extent
9 conversion or parser failure
1 empty capture
Total: 195

Some directory/verification failures may be old verification-procedure limits,
not reader defects. Seven of the nine conversion/parser failures are parser
failures; the other two involve converter limitations. Successfully parsed
captures have no archive-payload checksum mismatches or explicitly unavailable
payloads. Recorded capture errors remain distinct from archive checksums.

First general fix: recognize a complete healthy uniform recorded region followed
by a bounded unaddressed scan tail. Require exact catalogue geometry, clean
filesystem consistency, and full extraction. Try track orders conservatively.
No filename rules, new disk definitions, filler bytes or source modification.
Open only a read-only filesystem view; retain all excluded observations in the
original inspector. IMD requires a fully address/payload-matched TD0 sibling,
since IMD loses the TD0 missing-ID distinction. RAW requires complete byte
matching to a sibling capture. Linked capture changes invalidate exports.

Ten previously unresolved disks now pass independent qualification:
beev13, cdp-mpc, beev10, k10frlod, k10hload, kaypro1, kp-trom,
pro884mx, md5-boot, md5-gen3.
273 files, compared in all three containers (819 exports). Proof includes
independent unmodified cpmtools extraction and a separate allocation/skew walker.
The other eleven members of the 21-image structural cohort still lack a passing
catalogue interpretation. Remaining unresolved from the baseline: 185.

All 55 previously verified controls pass in TD0, IMD and RAW (165 opens/exports),
with unchanged source hashes. Synthetic rejection, source-link and read-only
checks pass. Existing capture recovery, scoped view, container mapping, mixed
boot, TeleDisk inspection, IMD inspection and catalogue regression suites pass.
IMD/catalogue save tests required a rerun with ownership-lock directory access;
the original permission failures were not reader failures.

These results validate file extraction, not execution or bootability. Format IDs
can remain ambiguous when definitions produce equivalent filesystem bytes.
Collection folders have not been reclassified by this audit.

Evidence: classification.json.gz (all 195; compressed JSON), requalified.json (ten full proofs),
verified-controls.json (55 existing controls).

Next: investigate other address conventions and mixed boot/data geometry;
separate missing catalogue coverage from skew/parameter interpretation;
add per-file/boot-region coverage for recorded read errors; investigate the
remaining parser/converter failures. Retest this fixed corpus after each change.
