# Morrow MD2 legacy TD0 EOF qualification

2026-12-04, macOS arm64. Source: Maslin momd2r16.td0, SHA-256
64dc9bcd646bd61d2c891ce681ad41dbd3690964ebcdbeedb51f7717a6e6fe89.

This advanced-compressed TD0 1.4 ends at a complete track boundary without FF.
Workbench now accepts that boundary only for version 1.4, retaining an explicit
missing-marker warning. This is compatibility support, not evidence that every
such archive is complete. Partial headers/payloads, empty archives, and newer
version EOF cases remain rejected. Original archives are unchanged.

Independent Dave Dunfield TD02IMD.COM conversion in DOSBox-X yields 40 single-sided
tracks, five 1024-byte sectors with IDs 1..5 per track, MFM 250 kbps. All 200
records are available and carry no recorded errors. All 204800 normalized payload
bytes match Workbench conversion. The existing morsddd definition fits; all 23
exports match standalone cpmtools extraction from the independent conversion.

Both reserved boot tracks (10240 bytes) are fully present and match, SHA-256:
b0dac093820990f33a650140d86a3c49c2b90a5ee3a86f53bb1d0e2f3fb84f6c.
No emulator or physical-machine boot test was performed.

Real Qt window test verifies the missing-marker warning, morsddd selection,
23 displayed files and independently qualified SYSGEN.COM export hash.
Native conversion tests include legacy EOF with/without comments and reject
truncation. Linux and Windows have not been rebuilt for this change.
