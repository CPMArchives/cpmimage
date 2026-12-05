# RM single-density capture investigation

RML22C56 — recorded file and boot-track recovery, 2026-12-04

Source: rm-sd/rml22c56.td0. Existing disk definition: rm-sd.
Source SHA-256: afe4af6d0381a83995a9b08f88a1c18ce7bcae560e90a0bc4430a5fc2122ca4d

The archive contains two identical records for track 19/head 0/sector 1,
but no sector 11 at that track. Additional sector ID 0 is recorded on
tracks 2..39 and is outside the rm-sd definition's ID 1..16 range.
No CRC errors or unavailable recorded payloads were reported.

All 24 listed files have complete recorded bytes, including three zero-length
entries. USER00, USER10 and USER15 preserve CP/M user areas and name collisions.
The missing sector is in FASTCOPY.COM's allocated final block, beyond its
37-record file EOF. Each recovered file was reconstructed only from available
recorded sectors and compared byte-for-byte with standalone cpmtools extraction
using rm-sd. A temporary analysis-only mount used a placeholder for the missing
slot; no recovered file or boot export includes that placeholder.

BOOT-TRACKS-0-2.raw contains all 6144 bytes of the three reserved tracks,
ordered by ascending cylinder and sector IDs 1..16. It excludes additional
ID 0. This is a boot-area export, not a full disk image or a bootability claim.

Independent Dunfield TD02IMD.COM decoding agrees on every recorded sector,
including duplicate multiplicity and payloads. No known-good historical file
reference or emulator/hardware boot test was used. Originals are unchanged.
The full capture remains incomplete; do not overwrite it with a normalized
or padded image. See recovery-report.json for per-file hashes.

User also reports all three pmc101 containers open; contents and bootability remain unverified.

## Requested reconstructed RAW, December 4, 2026

Created rml22c56-reconstructed.raw separately from all originals: 81920 bytes,
SHA-256 c8d7b819344d1aabf7cf488d6d5f0fb1dbb009af8da3aeece2e2668d846de5b0.
Only track 19/head 0/ID 11 is synthesized: 128 zero bytes at offset 40192
(0x9D00). Identical ID 1 copies agree; additional ID 0 observations are retained
in the original archive and excluded from this rm-sd layout. Mandatory JSON and
text reports accompany the RAW. All 24 exported entries and 6144 boot bytes
match the qualified hashes; actual booting remains untested. Original TD0 and
existing converted RAW/IMD are unchanged. Export used the Workbench recovery
engine and explicit reconstruction publisher. A GUI action and automatic report
recognition remain follow-up work; no new preview is required to read this RAW.
