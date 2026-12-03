# Bondwell 12 single-head IMD interleave correction

December 4, 2026. The external `bondwl12` IMD contains 40 head-0 tracks, mode 4, 18 sectors of 256 bytes, IDs 0–17 in physical scan interleave. Single-head IMD mapping now uses contiguous ascending recorded IDs, preserving the original scan order for save. Filesystem skew remains applied once downstream. This is general ID handling, not a Bondwell name rule. Duplicate/missing/error records and incompatible geometry remain rejected.

`qualification.json` records original source hashes and all 23 exported file hashes for IMD, TD0 and RAW. All agree. Detection includes bw12, explicit bw12 open succeeds, unchanged IMD Save As is byte-for-byte identical and reopens. Originals are unchanged. `local-driver.py` records the local reproduction environment; historical inputs remain external. The synthetic single-head interleave regression covers bases 0, 1 and 17, preservation and invalid IDs/geometry.
