# Build and package the read-only prototype

Run commands from the repository root. Python 3.9+, CMake 3.21+, a C++17 compiler and Qt 6.7+ Widgets/Test are development prerequisites. Qualification used Qt 6.12.0. The v0.1 runtime is the baseline; the v0.2 navigation review changes the GUI while retaining the read-only broker/helper. See `V0_2_NAVIGATION_REVIEW.md` for the current validation scope. Downloaded sources, build products, native toolchains and VM state are ignored by Git.

## macOS accessibility requirement

Qt 6.12.0 has a native Cocoa accessibility crash when selected table cells are queried (QTBUG-149612). Offscreen test success does not establish native safety. For the v0.2 native UI, use the private source build below: `build-qt-unix.sh macos` applies the recorded upstream fix. Keep the application and platform plugin on the same Qt build; do not mix Homebrew and private runtimes. Homebrew Qt itself is not patched by these scripts. See [the local review findings](V0_2_NAVIGATION_REVIEW.md).

## macOS developer build

Install Apple command-line developer tools, CMake and Qt. The pinned backend inputs are about 1.2 MB; they are downloaded from their official sites and verified before use.

```sh
python3 packaging/scripts/fetch-dependencies.py --group backend
sh packaging/scripts/build-helper-macos.sh
cmake -S prototype -B build/gui -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH=/path/to/Qt
cmake --build build/gui -j2
export CPMIMAGE_ROOT="$PWD"
export CPMIMAGE_HELPER="$PWD/packaging/cpmimage-helper-macos"
export CPMIMAGE_PYTHON="$(command -v python3)"
python3 -I -B prototype/tests/broker_check.py
python3 -I -B prototype/tests/final_track_check.py --root "$PWD" \
  --helper "$CPMIMAGE_HELPER" --report /tmp/cpmimage-final-track.json
ctest --test-dir build/gui --output-on-failure --timeout 90
build/gui/cpmimage-review.app/Contents/MacOS/cpmimage-review \
  --root "$PWD" --python "$CPMIMAGE_PYTHON" --helper "$CPMIMAGE_HELPER"
```

The helper build applies the recorded cpmtools bridge patch. It builds a private shared libdsk; no Homebrew libdsk is required by that helper recipe. A developer Qt installation is sufficient for testing, but not a relocatable binary release. Never package arbitrary Homebrew dependencies without rebuilding the corresponding notice/source inventory.

## Debian developer build

Install build-essential, CMake, Python and Qt6 development packages. `prototype/build-linux.sh` contains the fresh native helper/libdsk build, including the glibc header compatibility option, bridge patch, GUI build and tests:

```sh
python3 packaging/scripts/fetch-dependencies.py --group backend
sh prototype/build-linux.sh
```

It builds the GUI under `prototype/build/qt`. For a previously configured backend tree, `packaging/scripts/build-helper-linux.sh` rebuilds just the patched read-only helper. Set the three `CPMIMAGE_*` variables as above, using `prototype/build/helper-readonly`, to run the extra final-track suite.

## Private runtimes and relocatable packages

`packaging/dependencies.json` pins the exact source/binary inputs by URL and SHA-256. `fetch-dependencies.py --verify-only` checks cached files without downloading. Source archives are intentionally not committed; binary distribution must carry the matching corresponding-source companion generated below.

```sh
python3 packaging/scripts/fetch-dependencies.py --group runtime
python3 packaging/scripts/fetch-dependencies.py --group validator
sh packaging/scripts/build-qt-unix.sh macos  # use linux on Debian
sh packaging/scripts/build-python.sh macos  # use linux on Debian
```

The validator group includes the pinned Draft 2020-12 implementation and its CPython 3.13 wheels for macOS ARM64, Linux ARM64 and x86-64, and Windows ARM64 and x86-64. Assemblers verify the hashes again and stage the wheels into the private interpreter. Unix stages the wheels in the private Python library directory so both upstream and Debian builds find them in isolated mode. Windows uses the embedded interpreter's explicit `python313._pth` search list. Package assembly requires no pip or network access after fetching the inputs. For source-tree editor tests, use Python 3.10 or later and install `prototype/requirements-disk-format.txt` into the interpreter used for `CPMIMAGE_PYTHON`. Use Python 3.13 to match the release runtime.

Build the GUI against the private Qt installation:

```sh
cmake -S prototype -B packaging/app-macos -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$PWD/packaging/qt-macos/install" \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=14.4
cmake --build packaging/app-macos -j2
python3 packaging/scripts/package-macos.py
python3 packaging/scripts/audit-macos.py
```

For Linux substitute `app-linux` and `qt-linux/install`, omit the macOS deployment flag, then run `package-linux.py` and `audit-linux.py`. The native Linux helper is taken from `prototype/build/helper-readonly`. Linux packaging needs `patchelf` and the X11/XCB, OpenGL/EGL, fontconfig and xkbcommon development/runtime stack. See the explicit XCB requirement in `build-qt-unix.sh`; a Qt build lacking XCB must not be called a desktop package. The minimal qualification build disables the D-Bus accessibility bridge, which remains a release limitation.

Notice generation reads the pinned Qt/Python source trees extracted by those build recipes. For Windows assembly on a host not building Unix runtimes, unpack the fetched Qt archive under `packaging/qt-source` and Python under `packaging/build-python-linux` first, so the same upstream licenses/attributions can be read.

Mac packages use ad-hoc signatures and target macOS 14.4, but execution has only been qualified on macOS 27.2. They are not notarized. Linux packages were tested on Debian 13 ARM64; they are not universal Linux binaries.

## Windows ARM64 qualification recipe

The GUI uses official Qt6.12 MSVC2022 ARM64 and native MSVC19.44/SDK10.0.26100. The isolated C helper remains cross-built by LLVM-MinGW23; no C++ ABI crosses the process boundary.

1. `fetch-dependencies.py --group windows` fetches the exact Qt, portable CMake, embedded Python and LLVM-MinGW inputs. Extract LLVM-MinGW under `windows-runtime` and the Python embed ZIP into `windows-runtime/offline-media/CPMImageTests/python`. Extract the Qt7z archive into `packaging/qt-msvc` using sevenzip, without an extra top-level directory.
2. On the Mac build host, run `build-helper-windows.sh`. It applies the same bridge patch and emits `prototype/build-windows/helper-readonly.exe`.
3. For the original offline native kit recipe, `fetch-msvc.py` and `fetch-sdk-cabs.py` download only the pinned public payload records in `packaging/toolchain-inputs`. `extract-msvc.py` uses ZIP extraction and `msiextract` (msitools) without installing an IDE. `stage-msvc-media.py` and `zip-msvc-kit.py` assemble the portable development kit. Each developer must review and accept the applicable Microsoft terms independently; these scripts neither establish a license nor accept an agreement.
4. Extract that kit as `C:\CPMImageMSVC`. Run `stage-app-sources.py --helper prototype/build-windows/helper-readonly.exe` and extract the source ZIP under `C:\CPMImageSource`; the fixed staging prefix is `cpmimage-feasibility` regardless of the checkout name. Copy/extract embedded Python under that root's `windows-runtime/offline-media/CPMImageTests/python` directory.
5. Run `build-msvc.cmd` in Windows. `CPMIMAGE_ROOT`, `CPMIMAGE_HELPER` and `CPMIMAGE_PYTHON` can override the default source/helper/interpreter paths. The kit paths, release CRT import libraries, native ARM64 resource tools and Release/MD probe configuration are intentionally pinned.
6. Pull the resulting `cpmimage-review.exe` back to the packaging host and run `package-windows.py /path/to/cpmimage-review.exe`, then `audit-windows.py` (requires the pinned LLVM readobj tool).

The complete Windows kit acquisition/extraction sequence was not rerun. The v0.2 navigation/icon source was rebuilt and tested natively using the existing offline ARM64 kit; see `V0_2_NAVIGATION_REVIEW.md`. Prior v0.1 packaging qualification is recorded separately from the v0.2 GUI changes. The committed Microsoft payload plans replace reliance on a mutable live catalog. No SDK/compiler/IDE binaries enter the product or source companion.

## Package verification and corresponding source

```sh
python3 packaging/scripts/check-package.py /absolute/path/to/packaged-executable \
  --fixture "$PWD/fixtures/ibm3740-independent.raw" \
  --final-track-manifest "$PWD/fixtures/final-track-manifest.json" \
  --report /tmp/cpmimage-package-check.json
```

Repeat after moving the whole bundle to a path containing spaces/Unicode and hiding developer runtime prefixes. The checker removes developer search paths, poisons Python environment variables, checks exact exports, no overwrite, rapid exports and source/package immutability. It uses the actual package's broker/helper/private interpreter.

After committing reviewed source, `archive-review.py --source-only` creates the source companion from tracked source plus the pinned cpmtools/LibDsk/Qt/Python and disk-utility source archives. It rejects a dirty tracked tree. Available runtime configuration/SBOM records are included. Without `--source-only`, collect all five platform product directories under `packaging/dist` first; the script also archives them and writes SHA256SUMS. ZIP creation preserves framework symlinks and executable permissions.

Do not distribute binaries without that matching companion and the generated notices. Developer toolchains remain excluded. This milestone does not implement a public release, CI matrix, installer, signing identity, or notarization workflow.

### v2.1 disk utilities

Fetch the pinned ImageDisk, libimd, and PDCursesMod sources with
`python3 packaging/scripts/fetch-dependencies.py --group disk-utilities`.
Include these archives in the corresponding-source companion.

Build the LibDsk tools with `sh packaging/scripts/build-libdsk-utilities.sh`
(using the absolute script path from inside an extracted LibDsk 1.5.22 tree).
CLI tools link LibDsk 1.5.22 statically, with the same checked-inventory and
Windows callback-compatibility patches as the internal helper.
Apply the existing macOS configure patch or copy the newer cpmtools
`config.guess` and `config.sub` as needed for the host. For Windows, use the
same LLVM-MinGW compiler and configure host arguments as the helper build.
Set `CPMIMAGE_LIBDSK_BIN` to the resulting `tools` directory.

Configure `packaging/disk-utilities` with CMake. Set `LIBIMD_SOURCE` and
`IMD_UTILS_SOURCE` to the extracted, pinned source directories. Unix builds
use system curses. Debian runtime hosts need the curses shared library and a
compatible terminal description. Windows builds also require `PDCURSES_SOURCE` pointing to
the pinned PDCursesMod tree, and can use the LLVM-MinGW compiler for the
target architecture. Build and install the six executables, then set
`CPMIMAGE_IMAGEDISK_BIN` to the install's `bin` directory.


### macOS library relocation

After staging all helpers and utility executables, package-macos.py applies
bundle-relative LibDsk paths to every Mach-O file and removes absolute
runtime search paths before signing. audit-macos.py rejects external library
loads outside Apple's system library directories, absolute runtime search
paths, and missing loader-relative dependencies. This includes temporary
build locations under /tmp.

Run the focused relocation regression with
`python3 packaging/scripts/check-macos-relocation.py` on macOS. It builds
small helper and CLI executables, removes their original library build
folder, and verifies both run using the bundled library. It also checks that
the audit rejects the original dependencies and a missing bundled library.

## Version and build identification

About BetterW/B shows the application version, build date in UTC,
source commit, operating system, build/runtime architectures, Qt and bundled
cpmtools/LibDsk/ImageDisk revisions. Copy Details copies the same text. Qt places
About in the application menu on macOS and Help on Windows/Linux.

CMake defaults to version 2.6.0 and channel Preview. Preview window titles include
`BetterW/B — v2.6.0 Preview`; release titles retain the normal application name. The build
channel is independent of `CMAKE_BUILD_TYPE`: an optimized build can still be a
preview. A checkout supplies its commit automatically and marks local edits as
`-modified`. Source exports without an explicit commit display `unknown (source
export)` rather than claiming a revision.

For a release, build from the approved clean commit and configure with
`-DCPMWB_VERSION=2.2 -DCPMWB_BUILD_CHANNEL=Release`. When building an exported
source tree, also supply `-DCPMWB_BUILD_COMMIT=<full-approved-commit>`.
Unidentified or modified source identifiers are rejected for the Release channel.
`--diagnostics` reports the same compiled version/channel/commit/build date.

## WordStar renderer for 2.3 packages

Fetch locked upstream sources with `python3 packaging/scripts/fetch-dependencies.py --group wordstar`. Then run `python3 packaging/scripts/build-wordstar.py --output packaging/wordstar-macos-arm64 --qt /path/to/Qt --jobs 3` (use `wordstar-linux-arm64`, `wordstar-linux-x86-64`, `wordstar-windows-arm64` or `wordstar-windows-x86-64` for other targets). Run Windows builds in the appropriate MSVC environment; cross builds accept repeated `--cmake-arg=...` settings. The output directory must be fresh. The build disables upstream dependency downloads and records input/renderer hashes plus a complete prepared tree and modification patch.

The normal platform packagers read this build record. `CPMWB_WORDSTAR_RENDERER` may explicitly select an already qualified helper. Release packages include shared Qt PrintSupport and source-backed WordStar/dependency notices. No system fonts or private historical documents are redistributed. Include every `wordstar` dependency archive, the prepared modified source, adapter and build/validation records in the matching corresponding-source companion. `stage-release-candidate.py` can refresh an explicitly selected qualified runtime; its candidate record hashes all staged application sources and binaries.
