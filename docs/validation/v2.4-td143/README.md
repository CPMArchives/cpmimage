# TD143 disk-definition correction

Qualified December 4, 2026 on macOS arm64. Source Maslin td143ssdd8/td143-1.td0,
SHA-256 e997ea91de9c5e277ee68dd5c9e4007667314da272feabe9938d8389ced20b98.

The capture is healthy: 77 single-head tracks, 8 x 1024 bytes, IDs 1..8,
MFM 500 kbps; 616 records, zero affected sectors. Native and independent
Dunfield TD02IMD.COM conversion agree on all 630784 payload bytes. The original
absence of converted files was not evidence of capture damage.

Corrected existing td143ssdd8 rather than introducing a second identifier:
sector size 512 -> 1024; sectors per track 9 -> 8; allocation blocks 1024 ->
2048; maximum directory entries 64 -> 128. Tracks 77, skew 0, reserved tracks
0 and os 2.2 remain as before. The old header already claimed this Maslin
image and 630784 bytes, but its fields described only 354816 bytes and its
comment said 512 x 16. The physical inventory establishes 1024 x 8.

The first 4096 bytes contain the directory. Active extents continue past slot
63 through slot 108, and the first allocated file block is block 2. A 2048-byte
allocation block places that first file at byte 4096. There are 308 allocation
blocks, requiring 16-bit allocation references. The corrected native check
reports all 128 directory slots, 308 blocks and no findings.

All 98 file sizes and hashes match across original TD0, converted IMD and RAW,
unmodified standalone cpmtools extraction from independent converter output,
and a direct directory/allocation reconstruction. Native Qt tests select the
correct definition, display 98 entries and verify OSMASTER.SYS (a multi-extent
file near the end of the directory) through normal export in all containers.
Original source files remain unchanged. No padding or repair is involved.

No separately reserved boot-track region is defined by this interpretation.
Every original sector remains present in the full images, including the first
track and vendor metadata stored in deleted directory slots. All listed loader
and system files are included in the 98-file qualification. Boot execution and
TurboDOS-specific metadata updates during editing have not been qualified;
this is a read/extraction qualification, not a claim of write interoperability.
Linux and Windows require requalification before release.

LibDsk recording geometry/rate are recorded in the definition comments. No
built-in LibDsk preset is guessed. The correction is indexed in docs/upstream;
it has not been submitted externally.
