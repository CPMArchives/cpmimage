# BetterW/B 2.6.0

Better Workbench is the new name for CP/M Image Workbench. The application
identifier, settings and command names stay the same.

## Opening and investigating disks

- Search 656 catalogue definitions, including 365 executable layouts. The
  picker shows provenance, verification status and available read/write
  evidence. Research entries remain available for review.
- Import a 22DISK definition in the original syntax or Larry Kraemer's
  modified syntax. Review assumptions and unresolved fields before saving.
- See why an image failed to open or opened read-only directly in the
  picker and file view. Large RAW candidate searches use batched checks.
- Inspect DMK and JV3 sectors and compare captures. This includes physical
  inspection of records that cannot be interpreted as CP/M files.
- Try OUTBACK explicitly. Compare side orders against known files, inspect
  COLUMBIA and EVEN-ODD numbering, and investigate mixed-density boot tracks
  and SKIP reservations.
- Trace allocation blocks to recorded sectors and back on uniquely mapped
  mixed IMD and TD0 views. The physical map preserves the recorded scan
  order and the block list follows CP/M reading order.

## Editing and recovery

RAW and IMD save coverage has expanded. Write access still depends on a
complete reversible mapping for the selected layout. Extent repair previews
show the exact proposed byte changes and the evidence behind them. Only
out-of-range extent bits can be cleared by this repair.

TD0, mixed boot investigations, and DMK and JV3 inspection remain read-only.
Some historical layouts have synthetic controls only. An importable definition
does not establish that a particular disk matches it. Compare extracted files
against independent copies when the interpretation is ambiguous.

## Distribution

The five package targets are macOS ARM64, Windows ARM64 and x86-64, and
Linux ARM64 and x86-64. The macOS application uses ad hoc signing and is
not notarized. See the matching corresponding-source archive for build
inputs and local modifications.
