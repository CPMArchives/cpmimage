# Larry Kraemer workflow walkthrough — v2.5 review

Prepared for a joint walkthrough, not a claim of tutorial-wide coverage. Source: [Larry’s HOWTO](https://retrocmp.de/emulator/z80pack/howto_libdsk-cpmtools.pdf), forum print snapshot dated July 15, 2023, 135 pages. Follow the original examples; the application need not copy their utility interfaces.

| Tutorial step | Workbench route | Review status |
| --- | --- | --- |
| Install/access tools, pp. 1–8 | Bundled utilities and Command Console | Available; five-target console checks |
| Examine geometry and sector records, pp. 9–12 | Physical Disk Inspector | IMD/TD0 recorded observations available; other uninterpreted containers currently expose original bytes |
| Locate directory/name bytes, p. 12 | Sector hex view, Interpret using…, offset/editor trials | Partial; assess need for integrated whole-image pattern search |
| Derive parameters, pp. 9–14 | Format Investigation and Disk Format Editor | Existing DPB/DPH/XLT probing; assess decoded-field visibility and conflicts |
| Create/test definitions, pp. 10–12 | Editor, directory-only trials, checked Apply | Available within supported mappings; review interchange limitations |
| List, extract and check files | File browser, Export, Filesystem Check, console | Available; distinguish legible directories from complete reads |
| Teletek example, pp. 72–76 | Mixed first-track read-only interpretation; original remains intact | Established listing/file-byte evidence; replay the user-facing route |
| Inspect a running CP/M machine, pp. 8–9 | External system tools | External by design; image bytes cannot supply missing live state |

Optional Workbench extension: compare captures and explicitly choose files through reviewed batch recovery. No preferred source is selected automatically.

## First worked example

Use `tsysmstr.td0` from the [Teletek qualification](../validation/v2.3-investigation/teletek.md), SHA-256 `6cad3963cea060cf22dc2009afd6596f998d7fba6c218b35810462a463622c5e`. The original and companion capture have been rechecked against the existing manifest; earlier conversion/extraction results are reused.

1. Open the original and inspect its recorded track layouts.
2. Explain the different first track using visible evidence.
3. Review the filesystem interpretation and its retained/excluded regions.
4. Inspect directory/allocation evidence and representative files.
5. Export and compare with the existing independent-byte evidence.
6. Record each missing or awkward action before moving to the next tutorial example.

For each reviewed step, append the exact source page, input hash, Workbench action, observed result and any gap. Do not mark the remaining tutorial examples complete from this one example.

## Observed walkthrough — December 6, 2026

Teletek example, pp. 72–76; input hash as above. Direct TD0 opening initially failed because the generic scoped mapper rejected prefix offset plus reserved logical tracks. After correction, the native preview visibly loaded all 36 files. Automatic recognition accepts the existing definition in 3.12 seconds. See [affected checks](../validation/v2.5-mixed-track-opening/README.md).

First checkpoint: Workbench → Physical Disk Inspector → Source details identifies the original TD0 and its SHA-256. Track 0/head 0 contains 26 × 128-byte sectors; selecting track 1/head 0 shows 26 × 256-byte sectors. Technical evidence exposes per-sector byte sizes. Workbench reads this directly without a user conversion to IMD or padded RAW. The opening retains the 3328-byte prefix and the subsequent reserved logical boot track.

Observed usability gaps: Source details currently displays container/name/hash but not the TD0 archive version/header bytes used in Larry’s initial header check. Sector sizes are easiest to see in the expanded Technical evidence table; a concise track-size/encoding summary would make the mixed layout easier to understand. The inspector also conservatively reports ambiguous original boundaries; it does not join observations. These are recorded for review, not silently treated as completed features.

The corrected preview is left at the physical-inspection checkpoint with its loaded file directory behind it. Next: explain the filesystem parameters and directory location, then inspect representative file/allocation evidence. The remaining tutorial examples have not yet been walked through.
