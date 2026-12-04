# Eight candidate disks: format and file qualification

Qualified December 4, 2026 on macOS arm64. All three containers (TD0, IMD and RAW) were checked for each disk. Source hashes and per-file hashes are in qualification.json. Boot execution has not been tested.

| Disk | Definition | Intact files | Boot coverage |
| --- | --- | ---: | --- |
| cpm822k1 | compupro-ssdd-256 | 36 | Track 0 unavailable; track 1 recorded |
| cpm822k2 | compupro-ssdd-256 | 36 | Track 0 unavailable; track 1 recorded |
| cpm8022h | compupro-ssdd-256 | 34 | Track 0 unavailable; track 1 recorded |
| lbsys-b | amp1 | 20 | Complete recorded reserved region |
| lbsys-e | amp1 | 23 | Complete recorded reserved region |
| lifeboat | trs5 | 7 | Complete recorded reserved region |
| trsiilbt | trs5 | 39 | Complete recorded reserved region |
| z100cpm | zen8 | 34 | Complete recorded reserved region |

All 229 files were exported from each of three versions (687 exports), compared with independent unmodified cpmtools extraction, and checked with a separate directory/allocation/skew walker. Dunfield TD02IMD conversion independently matches all recorded addresses, sector sizes and payloads of the Workbench IMDs. Flattened recorded payloads match all eight RAW files. Source bytes remained unchanged.

For trs5, the standalone LibDsk-backed cpmcp asserts on its non-sector-aligned 11520-byte prefix. The independent extraction test therefore removes precisely that recorded prefix from a private oracle copy and sets offset to zero in the otherwise identical definition. Workbench reads the original images with their prefix preserved.

## CompuPro: recoverable files, incomplete boot track

New compupro-ssdd-256 uses 77 tracks, 26 x 256-byte sectors, 2048-byte blocks, 128 directory entries, skew 9, two reserved tracks and logicalextents 1. Embedded BIOS sources and the binary DPB agree: SPT 52, BSH 4, BLM 15, EXM 0, DSM 242, DRM 127, AL0 C0, CKS 32, OFF 2. CP/M-80 2.2K/H capture comments and GBCBIOS2.ASM support attribution.

The captures contain 80 physical scan positions. Nominal tracks 1..76 are complete; track 0 contains only an unaddressed sample. The final three scans point back to cylinder 76: two non-filesystem samples and one complete byte-identical terminal-track repeat. Workbench conservatively excludes those extra scans only after proving the full repeat and healthy payloads. Conflicting repeats and excess trailing scans are rejected. It does not invent track 0. The 6656-byte track 1 is available, but the full boot region is incomplete. All file sectors are known and intact. The original sector inspector retains all observations.

RAW metadata is recovered from a sibling TD0 or IMD only after its complete ordered payloads match the entire RAW byte-for-byte. Names alone are insufficient. The linked capture hash is checked again before export. Keep the matching capture beside the RAW; otherwise this incomplete RAW has no independently established sector mapping. All three versions open read-only; no complete reconstructed disk is published.

## Existing definitions

amp1 fits lbsys-b/e, including their AMPRO boot banners. bettercpm-ampro-little-board is an equivalent geometry alias, not independent evidence that these are BetterCP/M releases. Both disks share one amp1 definition.

trs5 fits lifeboat/trsiilbt, including the complete mixed-density boot prefix. Their TRS-80 Model II/Lifeboat banners corroborate the interpretation. Other short-extent RAW candidates are weaker and are not treated as equivalent full-disk mappings.

zen8 needs logicalextents 1: its embedded DPB has EXM 0 (SPT 32, BSH 4, BLM 15, DSM 155, DRM 255, AL0 F0, CKS 64, OFF 2). This removes the incorrect extent interpretation. All 34 files now pass consistency and extraction checks. Historical provenance and actual bootability remain separate from these byte-level checks.

Observed LibDsk recording geometry was added to definition comments without inventing preset names. The new CompuPro entry and zen8 correction are tracked for eventual upstream review; nothing has been submitted.
