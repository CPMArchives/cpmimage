Recorded CP/M parameter evidence — December 4, 2026

Starting cohort: 180 unresolved images. No additional archives were collected.

Common fixes:
- Feed a verified complete region with bounded unaddressed scan samples into
  the existing neighbouring-definition search, instead of rejecting its
  geometry before searching. All original scan records remain inspectable.
- Scan at most 64 KiB / eight physical tracks of that region for little-endian
  CP/M 2 DPBs. Require block shift/mask agreement, valid extent packing,
  directory allocation bits/checksum count, and an exact match between the
  recorded block capacity and observed volume minus the reserved tracks.
- Use the recorded parameters as explicit hypotheses. Test scalar sector
  translations separately, preserving alternatives and search-limit status.
  At most four distinct tables / 64 table-derived trials are added to the
  existing 96 catalogue-neighbour trials. This is not an exhaustive search
  of arbitrary translation tables, unusual allocation masks or CP/M variants.
- Support one logical CP/M track spanning both physical sides. The Televideo
  captures use 40 logical tracks of 36 x 256 bytes, from 80 physical tracks
  of 18 x 256 bytes. Their recorded extent mask also requires logicalextents 1.
  Physical source addresses are never rewritten or discarded.

Qualified disks and new definitions:
smbc1000 -> sanyo-mbc1000, 32 files. Recorded DPB at byte 6221, matching the
  observed 40-cylinder/two-head body. Tested sector skew 3; reserved bytes 8192.
802-cpm -> televideo-802, 17 files. Three copies of the same DPB corroborate
  the geometry and extent packing. Tested sector skew 0; reserved bytes 18432.
tpc-1 -> televideo-802, 33 files. Matching DPB at byte 9816.
ts-803 -> televideo-802, 30 files. Matching DPB at byte 9475.
The Televideo disks share one entry and are grouped together. Archive index
attribution is retained; these entries do not claim all disks for these machines
have identical layouts. Both entries are recorded in docs/upstream, not submitted.
Observed mode, data rate and physical geometry are included as comments.
No LibDsk preset has been independently verified for these layouts.

All 112 files compare across all three containers (336 exported files), against
stock unmodified cpmtools 2.23 and a separate allocation/skew/final-record walker.
The independent oracle reconstructs the complete nominal region directly from
healthy original TD0 addresses. Excluded unaddressed observations remain in
all originals. All twelve reserved boot-byte exports match their original-payload
hashes. Source images and completed conversions remain unchanged. Actual boot
execution and semantic correctness of every program are not established.

All 70 previously qualified disks pass opens and largest-file hash exports in
TD0, IMD and RAW (210 control cases). Reader/recovery/mapping/scoped-view,
near-match, investigation, catalogue and recorded-table regression suites pass.
The table tests reject wrong capacities, allocation masks, checksums, block
shifts and truncated tables; duplicate copies preserve offsets, and differing
checksum-table evidence is not silently merged. Search does not use filenames.

The catalogue count is now 156, adding two entries in this round. Four newly
qualified disk folders leave 176 unresolved from the audit cohort. Evidence:
dpb-requalified.json, dpb-controls.json and dpb-search.json.gz. The separate
full-table search used a reduced unrelated catalogue so bundled entries could
not bypass the automatic discovery tests; it found one supported alternative
for each of the four captures in each container.
