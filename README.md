# BetterW/B (Better Workbench)

BetterW/B is the new name for CP/M Image Workbench starting with version 2.6.0. It is a graphical file manager for CP/M disk images on macOS, Windows, and Linux. It bundles cpmtools for command-line use.

[Application icon and wordmark](prototype/resources/README.md)

## Download BetterW/B v2.6.0

Get the five platform packages, corresponding source, and SHA-256 checksums from the [v2.6.0 release downloads](https://github.com/CPMArchives/cpmimage/releases/tag/v2.6.0#assets). See the [release notes](docs/RELEASE_NOTES_v2.6.md) and [qualification report](docs/validation/v2.6-release/README.md).

- **macOS ARM64 (Apple silicon)** — Open the DMG and drag **CPMImageWorkbench.app** to **Applications**. The app is ad hoc signed and is not notarized.
- **Windows ARM64 and x86-64** — Download and run the executable for your architecture.
- **Linux ARM64 and x86-64** — Download the executable for your architecture and make it executable with `chmod +x`.

## What you can do

- Run the bundled cpmtools, LibDsk, and ImageDisk utilities in the guided Command Console or from the shell through `cpmwb`.
- Keep multiple disk images open in tabs, tear tabs off into separate windows, and drag files between images.
- Preview directory interpretations before applying them, and recover explicitly reviewed batches from compared images.

- Open RAW, IMD, JV3, DMK, and supported standard CPCEMU DSK images. Some structured layouts and conversions require a physical mapping profile.
- Open supported TeleDisk (.TD0) images as unsaved RAW tabs. Save suggests the original basename with a .raw extension. Double-sided and noncanonical layouts require a verified physical mapping profile.
- Browse user areas and export individual files, selections, or entire user areas. In batch exports, choose which files to convert from CRLF to LF and trim at the first CP/M Ctrl+Z marker. Unchecked files keep their stored bytes. The file list shows record counts and the footer shows free filesystem space.
- Import, rename, delete, and move files between user areas, edit supported attributes, and transfer files between open images.
- Create or format images using a selected disk definition and manage reserved system tracks. Edits stay in a private working copy until Save or Save As.
- Search 656 catalogue definitions and check their provenance and verification status. Of these, 365 can be used to interpret images. The format picker can suggest candidates and accepts manual selection.

## Workbench

The **Workbench** menu gives you access to disk analysis and recovery tools. To show the optional toolbar, choose **View → Workbench Toolbar**.

- **Analyze Disk** ranks plausible disk definitions and proposes candidates for supported layouts when the catalogue has no match. Review proposals in the Disk Format Editor.
- **Physical Disk** and **Filesystem** inspect disk geometry, directory entries, and allocation blocks. With a verified sector mapping, you can follow an allocation block to its source sectors.
- **Compare Images** compares directory structure and file contents across open images.
- **Check Filesystem** reports inconsistencies and explains proposed repairs. Compare findings against a known-good image. Explicitly approved extent-bit repairs affect the working copy until you save. Findings such as shared blocks remain review-only.
- View a sector in read-only hex from **Workbench → Physical Disk Inspector…**, or inspect the reserved system region from **Edit → View Reserved System Tracks…**.

About BetterW/B reports the version, source revision, build date, platform, and bundled dependency versions. Use **Copy Details** when reporting a problem. It appears in the app menu on macOS and under Help on Windows/Linux.

## Disk Format Editor

Open **File → Disk Format Editor…** or launch it from the format picker. Create a definition, duplicate a catalogue entry, or import a standalone `diskdefs` file or a 22DISK definition. Validate the definition, check it against an image, then save it to the picker or export it as a standalone definition. Reopen an image to apply an updated definition.

For IMD, JV3, and DMK images, the editor can check the sector mapping. Existing compatible mapping sidecars retain their original bytes when you open, check, or export from an image. The editor previews changes before you explicitly replace a legacy sidecar. See [Disk Format Editor help](docs/HELP.md#edit-disk-format-definitions).

## File and archive viewer

- Select a file and press **V** or **Enter**, or double-click it to open the read-only viewer. Press **T** to switch between text and hex. In text mode, press **7** to toggle stripping the high bit for WordStar-style text.
- Preview supported Squeeze (SQ) and Crunch (CR) files. After successful decompression, switch between the original and decompressed bytes.
- Browse LBR and ARK archives, including nested archives. Use **Up/Down** to select a member, **V** to view it, and **Esc** to return to the parent archive.
- Export a viewed archive member using its active byte stream, or select several members in the current LBR or ARK and export them to a folder. Choose original bytes or decompressed bytes when available. Multi-member export skips existing destination names.
- Text mode recognizes Ctrl+Z in the last CP/M record even when leftover bytes follow it, handles high-bit line endings like the one in `ABSTRACT.062`, and shows embedded bell characters visibly, as in `KFORMAT.SUB`. Hex still shows the stored bytes.

See [BetterW/B Help](docs/HELP.md) for everyday workflows. The same guide is available offline from the application's **Help** menu.

## Command line

Run `cpmwb` with a utility selector. On macOS, use the executable inside the installed app:

```sh
/Applications/CPMImageWorkbench.app/Contents/MacOS/cpmwb /cpmls -f ibm-3740 disk.raw
```

The Windows and Linux downloads include the target architecture in their filenames. Use the downloaded filename or rename the file to `cpmwb.exe` on Windows or `cpmwb` on Linux. Selectors include `/cpmls`, `/cpmrm`, `/cpmcp`, `/cpmchmod`, `/cpmchattr`, `/mkfs.cpm`, `/fsck.cpm`, and `/fsed.cpm`. Use `/diskdefs=PATH` to override the bundled catalogue.

The v2.1 CLI also exposes the LibDsk tools (`/dsktrans`, `/dskform`,
`/dskid`, `/dskdump`, `/dskscan`, `/dskutil`, `/md3serial`, and
`/apriboot`) and Howard Harte’s ImageDisk tools (`/imda`, `/imdchk`,
`/imdu`, `/imdcmp`, `/bin2imd`, and `/imdv`). Use
`cpmwb /dskid -type tele disk.td0` to select the TeleDisk driver explicitly.
For `dskid`, use `-type`; the `-itype` input option belongs to conversion
utilities such as `dsktrans`. Editing utilities write directly to the files you
supply, outside the GUI’s Save and Discard workflow.

## Build and packaging

BetterW/B uses Qt 6 Widgets and C++17, a separate Python broker, and a native helper built from pinned cpmtools 2.23 and LibDsk 1.5.22 sources in the v2.6.0 release. See the [build instructions](docs/BUILDING.md), [engineering specification](docs/ENGINEERING_SPEC.md), and [roadmap](docs/ROADMAP.md).

The committed fixtures are independently generated test data. Private VM state, downloaded dependencies, toolchain binaries, and generated application packages are excluded from Git. Redistributable binary packages include corresponding source and third-party notices.

For packaging, apply `packaging/scripts/configure-utility-catalogue.py` to a
pinned cpmtools 2.23 source tree before compiling the standalone utilities.
The script applies the v0.6 formatter fixes and requires `patch` on PATH.
Build the complete suite with a curses implementation for `fsed.cpm` and
set `CPMIMAGE_CPMTOOLS_BIN` to the native build output when assembling the
package. Include any Windows utility runtime DLLs in that directory.

For the Windows ARM64 RAW utility build, extract cpmtools 2.23 and PDCurses 3.9
into sibling directories under a scratch directory. From an ARM64 MSVC
developer shell, run `python packaging/scripts/build-utilities-msvc.py SCRATCH`
and set `CPMIMAGE_CPMTOOLS_BIN` to `SCRATCH/bin`. The Windows console editor
links PDCurses statically and the utilities share the package's MSVC runtime.
This recipe uses the upstream RAW file backend. It has no LibDsk container
options. Upstream cpmtools 2.23 opens images read-only in `fsed.cpm`.

## License

Project code is **GPL-3.0-or-later**. See [LICENSE](LICENSE). Third-party components retain their own licenses. See [Licensing and third-party notices](docs/LICENSING.md).
