# Licensing and distribution materials

New cpmimage application, helper integration, broker, tests and packaging code is **GPL-3.0-or-later**, approved by the owner on 2026-11-10. The proposed source commit applies that license through root `LICENSE` and SPDX notices. Third-party code is not relicensed by this choice.

## Components

| Component | Version | Treatment |
|---|---|---|
| cpmtools | 2.23 | GPL-3.0-or-later; helper links internal filesystem/device objects |
| libdsk | 1.5.22 | Library-GPL-2.0-or-later and other retained source notices; combined helper is GPL3+ |
| Qt Core/Gui/Widgets | 6.12.0 qualification builds | Shared LGPL3 libraries with upstream third-party terms; Qt Test is development-only |
| CPython | 3.13.17 packages | PSF/historical and embedded-component terms, including HACL/mimalloc |
| LLVM-MinGW/MinGW/libffi | Windows C helper/runtime inputs | Original notices retained; no LLVM C++ runtime DLL is required by the helper |
| Microsoft CRT | release ARM64 VC143 runtime | Unmodified distributable runtime; retains Microsoft licensing |

The cpmtools 2.23 LibDsk backend carries `cpmtools-2.23-raw-linear-order.patch`, derived from CPMArchives/rcpm-cpmsim commit `d0e08be`. It prevents implicit RAW boot-sector probing from selecting unrelated side ordering. It remains a local correction with no upstream submission as of 2026-11-19. Explicit LibDsk formats remain supported. See [RAW geometry review](RAW_GEOMETRY_REVIEW.md).

The cpmtools/libdsk bridge patch has a dated modification notice and is included in `packaging/source`. The LibDsk 1.5.22 TeleDisk reader carries a ported local patch for CRC validation and checked sector inventory. The v0.2 macOS build recipe additionally backports upstream Qt commit `b74d6cb3c5e8418602494ae549b60839d88ef858` for QTBUG-149612; its original author/review metadata and regression test are retained in `packaging/source/qtbase-6.12.0-cocoa-accessibility.patch`, and generated macOS notices identify this modification. The process boundary does not remove copyleft obligations from the linked GPL helper.

`licenses/third-party` preserves the assembled upstream texts, copyright notices, Qt attribution records, cpmtools local-change notice, CPython notices, MinGW notices, and Microsoft terms. This is deliberately a conservative superset of upstream attributions. `packaging/scripts/notices.py` regenerates product notices from the exact pinned source trees. Platform binaries, toolchains and downloaded dependency archives are not committed.

## Read-only WordStar page renderer

The read-only `cpmimage-wordstar-pages` renderer uses pinned WordTsar 0.5.1850 under **AGPL-3.0-or-later**. Its Workbench adapter remains GPL-3.0-or-later; GPLv3/AGPLv3 section 13 permits the combination while retaining the applicable terms, including AGPL network-interaction requirements where relevant. The worker boundary does not remove these obligations.

`experiments/wordstar-pages` contains the adapter, preparation script, AGPL text and exact dependency provenance. `vendor/wordtsar-0.5.1850-src.zip` and its dependency source archive preserve upstream source and notices. Preparation generates an explicit modification patch. Source changes add font stretch/strikeout preservation, device-aware measurement, private configuration and bounded image rendering. Original Workbench parts are not relicensed by importing this component.

Private page-view previews include the renderer notice, matching source companion and shared Qt PrintSupport framework. The 2.3 platform packagers include the renderer, Qt PrintSupport and retained WordStar/dependency notices. `packaging/dependencies.json` locks fetchable source inputs; `build-wordstar.py` builds offline from verified archives. Final candidate qualification is recorded separately from this packaging integration. Historical test documents and system fonts are not part of the source package.

## Binary distribution requirements

The packaging workflow supplies a separate corresponding-source archive containing application/helper source, the exact cpmtools/libdsk/Qt/Python source archives, the patch and build scripts, and current configuration/SBOM material where available. Do not distribute a binary bundle without its matching notices and source companion. A web link to an upstream project alone is not the source plan.

Shared Qt components can be replaced/rebuilt; the application contains no DRM or signature-enforcement restriction on that right. A modified local Mac bundle can be ad-hoc re-signed with `codesign --force --deep --sign - /path/to/CPMImage.app`. No Apple developer identity is required for that local step. This is not notarization or permission to distribute a public release.

MSVC/Windows SDK development tools are not part of the product or GPL source companion. Each developer must obtain and accept the applicable vendor terms independently. Download/staging scripts do not establish another person's license or record automatic acceptance. The retained terms are provenance and notice material, not a transferable record of the original local VM user's acceptance. See [Microsoft's redistributable list](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution) before any public Windows binary release.

The source commit is an engineering milestone, not a legal opinion or a completed public-release compliance signoff.
