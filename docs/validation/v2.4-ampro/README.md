# Ampro Little Board CP/M disk — first spanning-filesystem fixture

External input: `lb-cpm-g.td0` in the locally supplied Don Maslin archive (`maslin_archives/1997/sydex/ampro`). The original is not bundled or modified. Source, derived RAW and per-file hashes are in `qualification.json`; the generated IMD hash describes this run, not a timestamp-independent conversion contract.

The verified TD0-to-IMD conversion records 40 cylinders, two heads, MFM 250 kbps, ten 512-byte sectors per track. IDs are 17–26, physically interleaved. Logical RAW order is cylinder then head, ascending sector ID; the result is 409600 bytes. The pinned `ampro400d` filesystem definition uses 2048-byte blocks, 128 directory slots and two reserved logical tracks.

Independent IMDU `-B -Q` output matches every decoded payload in this order. Standalone cpmtools reads all 63 files both directly from IMD (`-T imd -f ampro400d`) and from that RAW. Workbench with an explicit physical mapping extracts the same bytes for every file. Parsed directory block references identify 39 files using both heads: `head = floor((10240 + block * 2048 + sector_offset) / 5120) mod 2`, checked at each 512-byte sector of every referenced block. Thus this is one filesystem spanning both sides, unlike the Milestone captures.

Repeat with `CPMWB_AMPRO_TD0`, `CPMWB_IMDU`, `CPMWB_CPMLS`, `CPMWB_CPMCP`, `CPMIMAGE_ROOT`, `CPMIMAGE_HELPER`, then run `prototype/tests/ampro_spanning_check.py`. The test converts into private temporary storage, writes its mapping beside the private IMD only, and verifies original-source preservation. It does not distribute the capture or alter the installed catalogue.

## Boundaries and next gate

This qualifies read/extraction with an explicit mapping on macOS. Automatic mapping is not enabled by this commit. Sector IDs starting at 17, scan interleave, side order and named LibDsk geometry must agree before broadening inference. Save/reopen, original recording order/status/comments preservation, negative/ambiguous cases and all-five-target checks remain gates for automatic editable support. The existing read-only-head browse guard is intended for RAW partial views, not direct structured-container opening; the qualification uses a private full IMD session and performs no edits or saves.
