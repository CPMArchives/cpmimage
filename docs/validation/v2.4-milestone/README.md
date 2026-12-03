# Milestone mixed-side qualification — December 3, 2026

The external captures are Larry's Osborne Milestone `MILST-1.IMD` and `MILSTN-2.IMD`. They are not redistributed. The original folders contain extracted reference files in `Disk 1 - program files` and `Disk 2 - sample files`. Source and file hashes are recorded in `qualification.json`.

Both captures have 40 cylinders and two recorded heads. Head 0 contains the Osborne filesystem: FM 250 kbps, ten 256-byte sectors per track, 102400 bytes. Head 1 contains MFM 250 kbps, nine 512-byte sectors per track, 184320 bytes. Both head-1 payloads are identical (184272 bytes of F6 and 48 zero bytes). This is a format-like pattern, not evidence of a second CP/M filesystem. Do not concatenate the heads into one uniform filesystem or discard the other head.

The independently built ImageDisk `imdu` utility produces each head's RAW view by excluding the other head (`-B -Q -X1=0-255` or `-X0=0-255`). Its output matches Workbench's decoded, sector-ID-ordered payloads exactly. Independent `cpmls`/`cpmcp`, using the pinned `osb1sssd` definition, list and extract all two program files and twelve sample files. Every extracted byte matches the supplied reference files. Reference provenance is Larry's supplied folder; it is not a separate fresh capture of the historical disks.

Run `prototype/tests/milestone_check.py` with `CPMWB_MILESTONE_DIR` set to that Milestone folder, and `CPMWB_IMDU`, `CPMWB_CPMLS`, `CPMWB_CPMCP` set to the standalone tool executables. External inputs are optional; missing configuration skips this suite. No fixture bytes are generated or padded. Captures and reference files are read-only inputs; output goes to a temporary directory.

## 2.4 consequence

This is a useful first **mixed-side interpretation** fixture, rather than a conventional filesystem spanning two sides. The next implementation step is recognizing the verified head-0 filesystem while retaining all head-1 evidence. Automatic recognition is not yet implemented by this qualification. Editing/output must remain restricted until reverse mapping and preservation of both heads (including recording modes, sector records, status and comments) have been verified. A conventional filesystem spanning two sides still needs a separate fixture. These checks currently qualify extraction on macOS only; five-target acceptance and Save/reopen coverage remain outstanding.
