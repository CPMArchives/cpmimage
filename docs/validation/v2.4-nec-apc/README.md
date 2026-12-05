# NEC APC TurboDOS mixed-boot capture

Qualified December 4, 2026 on macOS arm64. Source: tdos-ds/tdos-cmd.td0,
SHA-256 307e3de58b151f1885ae59f641a97b6c5897ae00f7546afe2c29b59e1cc9108e.
Comment: "TurboDOS system disk - CP/M bootable - for NEC APC". This is capture
provenance, not an independent historical attribution or a boot execution test.

Healthy inventory: 77 cylinders, two physical heads, IDs 1..26, 4004 sectors,
zero recorded findings. Track 0/0 is FM 500 kbps with 26 x 128-byte sectors;
all other tracks are MFM 500 kbps with 26 x 256-byte sectors. Alternating heads
produce exactly the existing 1021696-byte RAW. First cylinder's two tracks
are the fully recorded 9984-byte boot prefix. The directory starts at cylinder
1/head 0. The remaining 152 uniform physical tracks contain the filesystem.

The existing tdos-ds entry describes another layout (1024 x 16, reserved track,
DateStamper/zsys). It remains unchanged. New nec-apc-turbodos is standalone
cpmtools-compatible for the unpadded RAW: sector size 256, tracks 152, sectors
per track 26, block size 2048, directory entries 256, skew 3, offset 9984,
boottrk 0, os 2.2. Physical recording geometry is retained in comments; no
unverified LibDsk preset is assigned. Offset expresses the actual recorded
prefix, not a guessed or padded boot-track size.

The general read-only filesystem-view mapper now accepts an exact offset when
a completely recorded physical prefix has that byte length, the entire source
inventory is contiguous and complete, and the remaining tracks fit the declared
uniform extent. Native listing, allocation checking and complete extraction
qualify the view. A different byte order must independently pass and ambiguity
is rejected. Native strict container conversion rules are unchanged.

All 116 files agree across TD0/IMD/RAW, unmodified cpmtools extraction from
independent Dunfield TD02IMD.COM conversion, and direct 16-bit allocation/
skew reconstruction. This includes multi-extent files and block numbers above
255. Every sector payload and the complete 9984-byte boot prefix agree. Full
source hashes and file hashes are in qualification.json. Originals unchanged.

Native Qt tests choose the definition, list 116 files and export OSMASTER.SYS
with its independently qualified hash in all three containers. Structured
containers stay read-only and retain all physical tracks/comments; RAW is a
normal exact-extent interpretation with its prefix preserved. Generic tests
exercise exact-offset views on an independent fixture and reject missing body
tracks and mismatched offsets. No boot execution or TurboDOS write-metadata
interoperability is claimed. Linux and Windows require requalification.

The boot prefix is fully preserved in the images; the existing system-track
export command does not yet treat an offset-only prefix as a reserved-track
region. This qualification does not claim that UI export capability.
