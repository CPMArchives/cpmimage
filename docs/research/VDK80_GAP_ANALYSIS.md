# VDK-80 technical gap analysis

Date: December 8, 2026. Workbench baseline: released **v2.5.0**, tag commit `ae767155936fa216c603c2ba0072291a406448f7` (application `918aaa3891f51102ce95f1a24236094b305ee255`). VDK-80-Linux baseline: `c71a720ddee000378dc5163285e5df427946c75f`.

## Decision

Retain Workbench's architecture and authoritative cpmtools filesystem engine. Do not port VDK-80's CP/M discovery algorithm. Its useful contributions are independent TRS-80 container behavior, foreign-filesystem structural knowledge and a small, explicit hypothesis-search example. Workbench already exceeds it in bounded competing interpretations, source preservation, extraction verification and recovery review.

The most useful next increment is **read-only DMK/JV3 observation inventory**, reusing the existing physical evidence interface while keeping strict editable mappings separate. Pair it with clearer layer-specific recognition outcomes. Extend DPB/discovery tests within the existing v2.6 investigation increment; do not create a parallel discovery engine or new milestone.

No release-blocking Workbench regression was established. v2.5.0 remains released. This is an audit and proposal, not qualification of new image support. No application behavior, catalogue, machine associations or original archival images were changed.

## Method and limits

Reviewed the pinned VDK sources (`vdi/osi/v80`, `cpm`, `dmk/jv1/jv3`, and the foreign filesystem Load/CheckDir paths), copyright notice, VDI geometry types and accompanying historical HTML documentation. The historical examples describe older versions; they do not establish behavior of the Linux port. Reviewed Workbench's engineering specification, roadmap, broker, mapping, DPB/extent evidence, investigation, recovery and corresponding tests. Existing five-target release evidence was reused instead of rerunning it.

Eleven small Workbench capability probes are retained in [probe.py](../validation/vdk80-investigation/probe.py) and [results](../validation/vdk80-investigation/probe-results.json). They establish ordinary-read controls and current rejection boundaries. The DMK FM probe changes an IDAM density bit to reach the rejection branch; it is **not** a complete valid doubled-FM fixture. No VDK executable was built or run, and no cross-tool sector/file differential qualification is claimed. Original archival fixtures, valid doubled-FM samples and foreign filesystem false-positive measurements remain implementation prerequisites.

External comparisons use pinned [VDK source](https://github.com/magore/VDK-80-Linux/tree/c71a720ddee000378dc5163285e5df427946c75f), Tim Mann's [JV1/JV3 specification](https://www.tim-mann.org/trs80/dskspec.html), and the [DMK structure reference](https://www.trs-80.com/sub-tips-file-formats.htm). Differences must be resolved against documented bytes and independent tools, not by declaring either implementation authoritative.

## Architecture: seven responsibilities

| Responsibility | Workbench evidence | Finding |
| --- | --- | --- |
| Container identification | `broker.py:image_container`; dedicated IMD/TD0 decoders, container adapters | Separate from CP/M selection, although RAW is a fallback and does not positively identify a historical format. |
| Physical geometry | IMD/TD0 inventories in `physical_comparison.py`; `investigation.py:observations` | Per-track/sector evidence exists. RAW length explicitly does not prove geometry. DMK/JV3 lack equivalent tolerant capture inventory. |
| Logical mapping | `container_mapping.py:PhysicalMapping`, `raw_layout.py`, `scoped_view.py`, `capture_extent.py` | Explicit mappings, side-order trials and bounded private views already separate physical observations from filesystem address space. |
| Filesystem identity | Broker candidate evaluation; `experiments/process-comparison/helper.c` via `adapters.py`, using cpmtools list/check | CP/M evidence is assessed; no dedicated TRSDOS/NewDOS/etc. positive detector was found in the reviewed application paths. |
| CP/M parameters | `dpb_probe.py`, `near_match.py`, `investigation.py` | Recorded DPB/DPH/XLT evidence plus bounded generated hypotheses already exist. |
| Integrity | Broker `consistency_evidence/check_filesystem`, `extent_evidence.py`, native helper | Separate allocation/extent diagnostics, controlled repairs and complete extraction checks; listing alone is insufficient. |
| Extraction/recovery | `capture_recovery.py`, `directory_recovery.py`, comparison and batch recovery | Intact-file coverage, explicit choices and source/revision checks exist. Partial-file export is a distinct future feature. |

VDK's CVDI/COSI split is conceptually useful but does not justify restructuring the Qt → broker → isolated helper design. Its `VDI_GEOMETRY` contains first-track and last/rest descriptors, which is less expressive than Workbench's IMD/TD0 observation inventory. Workbench's `capture_inspector` explicitly admits only IMD/TD0; `source_bytes` can still expose original bytes without CP/M recognition. A failed strict DMK/JV3 mapping therefore does not currently gain the same sector-level fallback. This is a real capability gap, not evidence that such media are corrupt.

## CP/M discovery: verified differences

VDK `cpm.cpp:GetDiskParams` iterates OFF 0–3, directory sectors from one full data track down to one sector, and SKF below half the sectors per track. It jumps to `Found` on the first `CheckDir` success, then infers allocation settings. `DirRW` permits side order through existing option flags; it does not independently search every side order.

`CheckDir` accepts deleted entries but rejects a used directory sector following an all-E5 sector (ignoring the last 16 bytes when testing emptiness). It rejects a directory with no occupied entries and uses a restricted filename character list. This is not a reliable skew oracle: ordinary deletion can produce a hole. Lowercase itself is allowed in VDK's list; the problem is broader CP/M filename/status semantics, not simply uppercase-only matching.

`Is8Bit` and `GetBLS` examine **one directory sector**, despite a larger candidate directory. The former uses relative allocation-number heuristics; the latter divides total record-based size by nonzero allocation slots and rounds to supported block sizes. The source has no guard before division when that slot count is zero. `GetALM` uses integer division with a minimum of one, rather than general ceiling division for a directory spanning a fractional number of blocks. These are VDK source findings, not reproduced Workbench defects. Its `Open`, `Read`, `Write` and several other CP/M operations return `ERROR_NOT_SUPPORTED` with apparent implementations inside comments; it is not a CP/M extraction oracle.

| Question | Workbench now | Remaining opportunity |
| --- | --- | --- |
| First match or competing interpretations? | Broker retains candidates, ranks evidence, reports ambiguity/search limits; near-match results cap at eight without pretending the search completed. | Preserve competing extracted manifests in regression cases; avoid treating a deterministic first row as identification. |
| Reserved space / directory / block search? | Explicit known parameters, catalogue neighbours and DPB-backed candidates; geometry/extent checks. | `near_match.variants` changes one field with a 96-trial budget. Generic `investigation.proposals` defaults are 1/2/4 KiB blocks, 32/64/128 entries, 0/1/2 tracks reserved, skew 0/2/6. These are bounded defaults, not exhaustive inference. Broaden only against measured holdouts. |
| Skew/interleave and sides? | Recorded XLT/DPH linkage, supported scalar/table translations, side-order/logical-track trials and RAW layout hypotheses. | More BIOS variants and nonstandard translation evidence; retain physical scan order separately from CP/M translation. VDK SKF is not directly interchangeable with cpmtools skew. |
| 8/16-bit allocation, BLS/EXM/DSM? | Recorded parameter validation, native cpmtools semantics, extent continuity and extraction verification. | Catalogue-independent inference when no credible DPB survives; score whole directories and retain multiple valid widths/sizes. Do not copy first-sector heuristics. |
| Empty directories? | Successful explicit interpretation can be empty; `evaluate_candidate` calls this weak evidence, while proposals require stronger populated evidence. | Test valid-empty versus unknown-format wording through the UI. Empty is not damage. |
| Sparse/deleted directories? | Separate native filesystem/extent checks; no VDK-style empty-sector barrier found in reviewed Python paths. | Add the exact used/E5/used directory-sector fixture across translations, including first-sector-all-deleted cases. Source review alone is not a native end-to-end proof. |
| Integrity and CP/M Plus? | Block bounds, reserved/shared blocks, duplicate/missing extents, record counts; supported CP/M Plus timestamp evidence. | Deliberately misleading tables, labels/timestamps and directory-shaped random payloads must remain negative/ambiguous holdouts. |

Existing tests worth extending: `dpb_probe_check.py` (conflicts, translation/deblocking and side-spanning extents), `recognition_variations_check.py` (distant definitions), `near_match_check.py` (empty/ambiguous proposals), `filesystem_check_check.py` (shared/reserved/out-of-range blocks and extents), `extent_evidence_check.py` and `lowercase_names_check.py`. This is an extension of existing coverage, not a claim these features are missing.

## Container audit

| Case | VDK source | Workbench v2.5.0 | Recommendation |
| --- | --- | --- | --- |
| DMK geometry | `FindGeometry` samples first/last cylinders and both sides; IDAM pointers, FM duplication and first/rest differences | `transfer_dmk` validates every mapped track but requires MFM, sorted unique pointers, expected IDs/size, normal data marks and valid CRCs | Inventory all physical tracks before deriving any uniform view. Retain IDAM index/offset, raw ID, encoding, payload and CRC findings. |
| Mixed FM/MFM and doubled FM | VDK density flags select doubled-byte stepping unless header options suppress it | Unsupported by strict DMK reader; header options beyond single-sided rejected | Add read-only support after documented fixtures. Never silently discard every second byte without validating representation. |
| Nonuniform sizes/IDs/sides | VDK first/rest summaries and min/max IDs lose interior detail | Explicit track profiles and noncontiguous IDs exist; current DMK mapping expects each track's declared uniform sector size | Preserve per-record sizes and raw IDs in observation inventory. Do not clear sector-ID bit 7 as VDK geometry code does. |
| Missing/duplicate/error sectors | VDK sector lookup is not a forensic duplicate-choice model | DMK/JV3 strict reads reject ambiguity/errors; IMD/TD0 inventory retains them | Keep rejection for editable views; allow separately labelled read-only observations and recovery coverage. |
| Deleted marks / CRC | VDK searches DAM values F8–FB; successful lookup does not establish an independent CRC oracle | DMK checks ID/data CRC and rejects deleted marks; JV3 rejects flags 0x6c | Preserve original marks/errors as evidence. Deleted DAM alone is not corruption; density determines JV3 DAM meaning. |
| Write protection | Header behavior must be qualified per adapter | DMK protected reads work, writes refuse; JV3 `inspect_jv3` rejects writeprot=0 even for reads | Support protected JV3 read-only; keep writes refused. This is an existing support restriction, not a demonstrated regression. |
| Truncation / bounds | VDK loads track buffers and scans pointer-relative records | Workbench has exact DMK length/bounds checks and JV3 descriptor/payload checks | Tolerant inventory must report available bytes without weakening strict checks or zero-filling missing records. |
| JV3 layouts | VDK descriptor inventory plus first/rest summary | Full descriptor scan checks sizes/density and mapped membership; duplicates, special marks and short payloads fail | Retain descriptor order, second header boundaries and free-slot storage; add forensic representation rather than replace LibDsk I/O. |
| JV1 | VDK dedicated 10×256 single-sided layout | No explicit JV1 adapter/positive container identity found; payload can be interpreted as RAW with supplied geometry | Offer labelled JV1 hypothesis only. Length/extension is insufficient proof, and inferred track-17 DAM is not a recorded byte. |

Tim Mann documents JV3 writeprot=0 as a valid extension and maps its density, side, size, CRC and DAM flags. Thus Workbench's write-protected refusal and special-mark refusal are limitations, not proof of malformed media. DMK CRC validation in Workbench is a strength to retain. No container round-trip/write support should expand merely because a tolerant inventory can display a sector.

## Foreign filesystem identification and failure reporting

VDK contains TRSDOS I/III/4, NewDOS/80, RapiDOS, DoubleDOS and MicroDOS/OS-80 implementations. Its automatic `LoadOSI` takes the first accepted handler. NewDOS examines PDRIVE geometry then directory structures; TRSDOS paths check directory/granule relationships; MicroDOS/OS-80 checks fixed strings in boot sectors. These are useful leads, not sufficient classifiers to transplant. In particular a string match can occur inside an ordinary CP/M file or boot payload.

No dedicated positive foreign-filesystem detector was found in the reviewed Workbench application source. Do not confuse a CP/M `diskdefs` name containing a machine/OS family with detection of that foreign filesystem.

Recommended read-only detector contract: consume observations plus an explicit mapping hypothesis, return filesystem candidates with structural tests, evidence byte ranges, confidence, conflicting candidates and incomplete coverage. For NewDOS/TRSDOS require mutually consistent geometry, directory location, allocation metadata and entry bounds; treat a signature alone as a hint. Retain competing CP/M evidence. Unsupported/encrypted/damaged structures must remain unresolved rather than become a negative CP/M verdict. No foreign writes or extraction in the initial increment.

Workbench already has separate layout/directory/consistency/extraction evidence and specific errors (`unsupported_container`, `physical_mapping`, etc.). The gap is consistent user-visible and machine-readable outcomes across opening, investigation and archival reports, not the absence of diagnostics. Prefer separate fields:

- Container: identified / hypothesis / unsupported / unrecognized, with provenance.
- Physical coverage: complete / partial / damaged / unknown, naming affected observations.
- Filesystem: CP/M / positively identified foreign system / unresolved, allowing competitors.
- Interpretation: supported / ambiguous / weak / search-incomplete, with tested bounds.
- Integrity and extraction: checked findings and complete/withheld/recovered coverage, independent of identity.

A malformed container may contain recoverable bytes. An unsupported valid feature is not damage. An empty directory is not corruption. Failure of CP/M searches never proves a foreign filesystem. Use existing terminology where possible rather than replacing everything with one new combined status.

## Forensics, safety and licensing

Existing explicit interpretations, physical-only opening, original-source inspection, private working copies, full-file recovery, comparison and reviewed batch actions already fulfill much of VDK's override motivation. Do not add three artificial modes. Future relaxations should name the skipped rule, retain original findings and never improve automatic confidence. A partial export must carry missing byte ranges and assumptions and must not be presented as complete; current intact-file recovery deliberately withholds uncovered files.

VDK's CLI opens the source with `r+` and main returns zero after error paths. Do not launch it against original collection files, rely on its exit status, or bundle it as a new runtime dependency. Future differential experiments must use disposable copies, hash before/after, enforce timeouts and inspect actual sector results.

VDK copyright names Miguel Dutra and the Linux port by Mike Gore and grants GPLv3-or-later. Workbench is GPLv3-or-later, but any future source reuse still needs notices, attribution, corresponding-source and dependency review. No VDK code has been incorporated by this audit; the retained probe is independently written against Workbench APIs.

## Prioritized recommendations reconciled to the roadmap

| Priority | Concrete increment | Existing roadmap home | Required acceptance |
| --- | --- | --- | --- |
| P1 | Tolerant DMK/JV3 inventory, including protected JV3 reads; strict mappings remain separate | v2.6 mixed-layout investigation | All-track observations, density/size/ID/mark/errors preserved; independent byte oracle; original hashes unchanged; no newly enabled writes. |
| P1 | Consistent layered recognition result and rejection/limit explanations | v2.6 investigation increment, versioned further in v2.9 | Empty, unsupported, damaged, unresolved and ambiguous outcomes stay distinct in GUI/broker/reports; no false foreign/corrupt verdict. |
| P1 | Close exact discovery test gaps before expanding inference | v2.6 bounded parameter/mixed-layout work | Used/E5/used sectors; empty first directory sector; 8/16-bit alternatives; misleading DPB/XLT; multi-track directory; holdout false positives and deterministic limits. |
| P2 | Broaden parameter search only for demonstrated holdout gaps | Existing intelligent-investigation sequence | Candidate budgets/cancellation, all-directory consistency and independent extracted-byte checks; preserve rivals and weak empty evidence. |
| P2 | Pilot one structural foreign-filesystem detector (NewDOS/80 or TRSDOS chosen by available fixtures) | Unassigned pre-3.0 investigation backlog; select a future increment after corpus measurement | Positive and cross-family negative fixtures, embedded-signature negatives, damaged/empty cases and competing CP/M result; identification only. |
| P2 | Broader sparse/multihead coverage and partial-file diagnostic exports | v2.8 coverage; v2.9/v3.0 provenance/resume | Explicit unavailable byte ranges, stale-source checks, no fabricated bytes or automatic preferred-copy selection. |
| P3 | Explicit JV1 hypothesis and interchange metadata | Reusable profiles in v2.7, subject to evidence | RAW alias/hypothesis, not signature-based identification; preserve implicit versus recorded facts. |

No new release number, filesystem parser replacement, physical-drive work or host mounting change is proposed. Foreign extraction remains an unassigned possible later feature; foreign modification is outside scope.

## Qualification plan before implementation claims

1. Reuse existing container save, physical/source inspection, DPB, extent, side-order and recovery suites; add cases to those groups where they belong.
2. Obtain documented archival DMK/JV3 controls and at least one independently generated doubled-FM fixture. Include first/last-normal but interior-irregular tracks, wrapped/invalid IDAM pointers, duplicate IDs, unusual sector numbers, mixed sizes/densities, all DAM variants, bad ID/data CRCs, protected headers and truncated headers/payloads. Corrupt bounds must fail safely while available observations remain distinguishable.
3. Exercise JV3 second descriptor block, free slots with storage, valid protected header and density-specific marks. Compare VDK, LibDsk/ImageDisk where supported, specification-derived expectations and raw source offsets. Compare sector digests and metadata, not aggregate geometry alone.
4. Add used/E5/used and heavily deleted directories under several skew/side orders, empty valid disks, multi-track directories and allocation width ambiguities. Compare complete file hashes with independent unmodified cpmtools. Add directory-shaped noise and unrelated embedded DPB/signature bytes as negatives.
5. When foreign identification is implemented, use multiple known images per admitted family plus other TRS-80 OSes and CP/M as negatives. Record evidence ranges and unresolved/conflicting cases; publish corpus counts and false positives without tuning to filenames.
6. Qualify added behavior on all five targets, with preservation/cancellation/resource-limit checks. Whole-corpus reruns belong at the release checkpoint; focused tests suffice during development.

## References and traceability

See [technical references](../TECHNICAL_REFERENCES.md) for attribution and stable source links. Workbench implementation references above are paths under `prototype/`; relevant policy is in [ENGINEERING_SPEC.md](../ENGINEERING_SPEC.md), [ROADMAP.md](../ROADMAP.md) and the physical/filesystem inspector designs. Existing baseline evidence is in [v2.5 release qualification](../validation/v2.5-release/README.md). Audit probes are intentionally separate from that release evidence.
