# cpm86-11 extension-only filename qualification

December 4, 2026; macOS arm64 development preview.

Source: Maslin capture supplied locally as `ibmpc-514ss/cpm86-11.td0`; SHA-256 and extraction hashes in qualification.json. The recorded layout is 40 cylinders, two heads, eight 512-byte sectors per track. The existing `ibmpc-514ds` definition, alternating logical track order and two reserved logical tracks, reads 21 files.

The failure was strict directory validation rejecting a zero-byte extension-only `.LIB` file. Unmodified cpmtools already lists and exports this file. The bridge now accepts a completely space-filled eight-byte stem with a nonempty valid extension; ordinary leading-space names and entirely blank names remain invalid. Read-only adapter name validation accepts the corresponding opaque image name. Import/new-name validation remains strict. No diskdefs entry or mapping sidecar was added.

All 21 files, including `.LIB`, exported identically from TD0, IMD and RAW. Independent standalone cpmtools extraction from the original converted RAW with `ibmpc-514ds` matched all file hashes. Sources remained unchanged.

Detection also finds a structurally readable `eagle-pc-320`/side-major alternative. A readable directory and successful reads do not prove file content ordering or historical identity. Keep this ambiguity visible; use the independently qualified `ibmpc-514ds` interpretation for this capture. Broader content-based discrimination remains roadmap work.

Synthetic regression checks include `.LIB` listing/export, blank stems without extensions, invalid extension characters and host-path-like names. Filesystem and catalogue suites pass. Linux/Windows execution is not claimed here; all native builders apply the shared patch.

## Window response follow-up

The first `2.4.0-cpm86-fix` package corrected native and Python validation but missed the Qt window response validator. The window therefore rejected `.LIB` even though broker-level listing and extraction succeeded. The follow-up aligns that response check with the reader. Native window tests exercise both offered definitions for TD0 and IMD, the catalogue match for RAW, and a synthetic extension-only file. Each path displays the directory, selects `.LIB`, exports its empty contents, and verifies source preservation. See native-window.txt (six cases plus setup/cleanup, all passed).
