# Disk investigation workflow

Status: agreed product direction, December 3, 2026. This defines a long-term coverage target, not additional release gates for 2.4. Individual delivery slices require evidence and qualification.

## Coverage target

Workbench should support every applicable disk-image-based step in Larry Kraemer’s workflow, including its ANADISK-style analysis, without requiring users to shuttle images and settings between utilities. Examining a live running CP/M system remains external. Physical acquisition and evidence absent from an image are outside this target; missing timing or bytes cannot be recovered merely by adding an analyzer.

Larry’s tutorial and worked examples provide the workflow model. The supplied proposal is design input, not an adopted assignment of features to versions 2.4–3.0. Reproduce relevant analysis independently using Workbench’s supported components; this does not authorize incorporating ANADISK source or treating every historical utility operation as representable in every container.

## Connected workflow

1. Examine the original capture: container, tracks, sides, recorded addresses, sector sizes, modes, order, payload availability and capture findings.
2. Propose an interpretation: select or develop physical geometry and CP/M filesystem definitions. Keep recorded observations separate from hypotheses.
3. Test it: inspect directory structures, allocation references and file readability under the selected interpretation. Changes update private views and leave the source unchanged.
4. Compare and verify: use another capture, supplied extracted files or independent tools. Report the exact coverage and unresolved ambiguity.
5. Save the reviewed result: definitions, mapping/transform parameters, evidence reports and explicitly requested derived images. Editing/output requires the applicable preservation checks.

Views should share source identity, selected track/sector/file and the active interpretation where valid. Moving between the analyzer, format editor and filesystem preview should preserve context. Any parameter change must invalidate stale findings. Hypotheses, recorded facts and independently checked results must remain visibly distinct.

## Required capability coverage, without a release assignment

- Physical inventory and graphical track/sector navigation, retaining duplicate IDs, errors, missing records and differing layouts.
- Linked hex/ASCII inspection; image-wide text and byte-pattern searches with addresses and explicit unavailable regions.
- Sector, track and arbitrary byte-range export, with source provenance and truthful handling of incomplete coverage.
- Explicit interpretation of a selected byte region as a candidate CP/M directory; inspect fields, extents, allocation pointers and inconsistencies, and follow references only under a defined mapping.
- Interactive geometry, numbering, side/track order, skew, offsets, extent handling and track-specific exceptions, with live generated definitions and validation.
- Reversible complemented-data and ordering interpretations, distinguishing a private analytical view from publishing a transformed image. Apply filesystem skew once.
- File extraction, comparison, reviewed conversion/reconstruction and reusable definitions, preserving all evidence required by the selected operation.
- Reports recording source hashes, observations, hypotheses, transform order, tests, extraction results and limitations.

An extraction view selecting one side is not a recovered whole disk. Unallocated space is not necessarily blank. Successful reads and clean consistency checks do not establish historical integrity. Arbitrary sector editing and sophisticated automated discovery are not prerequisites for the read-only analyzer.

## Worked-example acceptance ledger

Review Larry’s actual examples one by one before claiming complete coverage. For each, record the source/version and page or section, input provenance/hash, manual steps, equivalent Workbench actions, evidence, limitations and remaining friction. Classify each step as supported, partially supported, unsupported or external by design. A supplied proposal summary alone does not establish tutorial-wide coverage.

Current starting evidence:

| Example | Established coverage | Remaining qualification |
| --- | --- | --- |
| Teletek mixed boot tracks | Independently checked RAW and file extraction; existing five-target evidence | Do not generalize the qualified cases to every mixed layout |
| Milestone mixed sides | Ordinary opening and investigation identify side 0; both head RAW oracles and all 14 supplied files match on macOS | Reverse writes and other-target qualification; not a filesystem spanning both sides |
| Ampro Little Board spanning filesystem | Qualified automatic IMD mapping, independent RAW, 63 matching files, 39 files referencing both heads; five-target backend Save As/Discard/Save/reopen and metadata checks | Other layouts, automatic TD0 mapping, UI and release packaging |

These are starting fixtures, not a completed audit of the tutorial. See `docs/validation/v2.3-investigation/teletek.md`, `docs/validation/v2.4-milestone/README.md` and `docs/validation/v2.4-ampro/README.md`.

## Delivery approach

Keep the existing 2.4 mapping and reversible-interpretation commitments. Use the worked-example ledger to choose subsequent analyzer slices and review their release assignment explicitly. Do not silently adopt the proposal’s expanded 2.4 list, new 2.8 milestone or changes to later milestones. Continue the general side-order and transactional format-change work as the current 2.4 implementation sequence; use each fixture to improve the connected workflow as well as backend coverage.


## Tutorial first, tools before guided automation — agreed December 4, 2026

Larry Kraemer's image-based workflow is required capability coverage, not the limit of Workbench's toolkit. Audit every tool and operation he uses, including independently implemented ANADISK-style analysis, so he can transfer his process. Equivalent capabilities need not copy the original tool interfaces. Also inventory useful operations demonstrated by Workbench investigations: independent decoder comparison, parameter-table inspection, gap-to-file tracing, reference comparison and provenance-backed extraction. Live examination of a running CP/M system remains external.

Start with a worked tutorial explaining observations, assumptions, tests and optional alternative checks using real images. Identify each action as available, incomplete or missing and link its qualification evidence; do not imply an external/manual investigation is already a Workbench capability. Keep the underlying tools directly accessible.

Repeated deterministic patterns can become automation. When there are clear alternatives, test each and show its directory, allocation, availability and extraction results side by side for user choice. Retain more than two alternatives when evidence warrants them. A choice records an interpretation, not verification; insufficient evidence remains an explicit outcome. Guided windows can be added incrementally after the tutorial demonstrates useful decisions.

| Capability | Current status | Next qualification |
| --- | --- | --- |
| Physical metadata, sector inspection and capture findings | Available for supported containers | Preserve complete comments and exact recording rates; do not equate archive health with capture completeness |
| Native directory/allocation inspection and complete extraction under supported mappings | Available | Continue cross-platform and historical fixture qualification |
| Automatic candidate parameter-block discovery and interpretation | Missing | Bounded discovery, byte offsets, candidate conflicts and verification against the actual capture |
| Per-file tracing through incomplete mappings | Partial in macOS 2.4 recovery preview | CP/M 2.2 single-head captures with a completely recorded directory have per-file missing/conflicting-sector coverage. Partial directory recovery, multiple heads and other allocation variants remain missing. |
| Export only completely recorded files from an incomplete disk | Partial in macOS 2.4 recovery preview | Coverage-qualified files and complete reserved boot bytes can be exported. Incomplete files are withheld and boot gaps block boot export. Missing directory slots remain unsupported; no filler or reference bytes are recovered. |
| Independent decoder/reference comparison | Partial | Existing physical/file comparisons help; external converter orchestration and reference selection remain manual |
| Tutorial and coverage audit of Larry's actual examples | Incomplete | Build the worked-example ledger from his source material before claiming full coverage |

The lcpm22 investigation is an acceptance example, not a completed recovery feature: external checks establish four completely recorded files, nine visible incomplete files and eight unavailable directory slots under the supported 18-slot hypothesis. Workbench currently rejects the incomplete mapping as a whole. See ../validation/v2.4-lcpm22/README.md.

The RM rml22c56 example now exercises this bounded product recovery path: 24 intact files and all 6144 reserved boot bytes, with the missing sector explicitly retained as unavailable. It does not complete the lcpm22 acceptance example above, whose directory itself has unavailable slots. The existing native filesystem engine remains authoritative for the directory, allocation validation and extraction; an independent coverage walker verifies that every emitted byte comes from a qualified recorded sector.
