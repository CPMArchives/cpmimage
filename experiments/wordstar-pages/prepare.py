#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare the pinned WordTsar tree with the read-only prototype adapter.

Dependencies are copied from an existing qualified WordTsar build, without .git.
No runtime network downloads occur. Build/source materials remain separate from
Workbench's release packaging until the prototype is qualified.
"""
import argparse,difflib,hashlib,shutil,zipfile,tarfile,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('destination',type=Path);p.add_argument('--dependencies',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2];archive=root/'vendor/wordtsar-0.5.1850-src.zip'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='0e7768edac31dfd9dd8467e561b4d761a090434d149b5b6d08a1148e25662a02'
a.destination.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(archive) as z:z.extractall(a.destination)
src=a.destination/'wordtsar-0.5.1850'
if a.dependencies:
    shutil.copytree(a.dependencies,src/'third-party',dirs_exist_ok=True,ignore=shutil.ignore_patterns('.git','.hg'))
else:
    manifest=json.loads((root/'experiments/wordstar-pages/dependencies.json').read_text())
    dependencies=root/'vendor'/manifest['archive']
    assert hashlib.sha256(dependencies.read_bytes()).hexdigest()==manifest['sha256']
    with tarfile.open(dependencies) as tar:tar.extractall(src/'third-party')
changes=[]
def edit(rel,fn):
 path=src/rel;before=path.read_text();after=fn(before);assert before!=after,rel
 path.write_text(after);changes.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
# Read-only rendering never invokes spell checking. Keep the editor linkable
# without OS spell services or an extra Hunspell runtime/dictionary dependency.
edit('src/core/spellcheck/spellcheck.h',lambda s:re.sub(r'    // Platform-specific members\..*?\n};','};',re.sub(r'#ifdef _WIN32\n#include <spellcheck.h>.*?#endif\n','',s,flags=re.S),flags=re.S))
edit('src/core/spellcheck/spellcheck.cpp',lambda s:s[:s.index('#include <iostream>')]+'''#include "spellcheck.h"
cSpellChecker::cSpellChecker(const std::string &language):mLanguage(language) {}
cSpellChecker::~cSpellChecker() = default;
bool cSpellChecker::CheckWord(const std::string &) { return true; }
std::vector<std::string> cSpellChecker::suggestions(const std::string &) { return {}; }
bool cSpellChecker::AddWord(const std::string &) { return false; }
''')
edit('CMakeLists.txt',lambda s:s.replace('      hunspell\n','').replace('if (Apple)','if (APPLE)').replace('set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "" FORCE)','set(CMAKE_OSX_ARCHITECTURES "${CMAKE_HOST_SYSTEM_PROCESSOR}" CACHE STRING "Build architecture")'))
# A disposable read-only worker reports failures to Workbench. It does not
# install the upstream editor's process-wide crash handler or write crash dumps.
edit('src/third-party/chillout/src/chillout/chillout.cpp',lambda s:'''// SPDX-License-Identifier: AGPL-3.0-or-later
// Workbench read-only worker: editor crash-dump hooks are intentionally inactive.
#include "chillout.h"
namespace Debug {
void Chillout::init(const string_t &,const string_t &) {}
void Chillout::deinit() {}
void Chillout::setBacktraceCallback(const std::function<void(const char * const)> &) {}
void Chillout::setCrashCallback(const std::function<void()> &) {}
void Chillout::backtrace() {}
#ifdef _WIN32
void Chillout::createCrashDump(CrashDumpSize) {}
#else
void Chillout::createCrashDump() {}
#endif
}
''')
edit('CMakeLists.txt',lambda s:s.replace('      Dbghelp\n','').replace('qt_add_executable(WordTsar WIN32 MACOSX_BUNDLE','qt_add_executable(WordTsar MACOSX_BUNDLE').replace('WIN32_EXECUTABLE TRUE','WIN32_EXECUTABLE FALSE').replace('qt_add_executable(WordTsar MACOSX_BUNDLE ${SOURCES})','list(FILTER SOURCES EXCLUDE REGEX "/third-party/chillout/src/chillout/(windows|posix)/")\nqt_add_executable(WordTsar MACOSX_BUNDLE ${SOURCES})'))
# The Windows helper has a plain main entry point and no editor GUI manifest.
edit('CMakeLists.txt',lambda s:s.replace('qt_add_executable(WordTsar MACOSX_BUNDLE ${SOURCES})','if(WIN32)\nadd_executable(WordTsar ${SOURCES})\nelse()\nqt_add_executable(WordTsar MACOSX_BUNDLE ${SOURCES})\nendif()'))
# Preserve Unicode paths when the upstream later-format reader opens its input.
edit('src/files/wordstar/wordstarfile.cpp',lambda s:'''#include <cstdio>
#include <string>
#ifdef _WIN32
#include <filesystem>
#endif
static FILE *workbenchOpenWordStar(const std::string &name) {
#ifdef _WIN32
    return _wfopen(std::filesystem::u8path(name).c_str(),L"rb");
#else
    return std::fopen(name.c_str(),"rb");
#endif
}
'''+s.replace('fopen(filename.c_str(), "rb")','workbenchOpenWordStar(filename)'))
# WordStar's page offset is 0.8 inch (1152 twips), additive to .LM.
# Patch both initial state and reset: every full layout replays from reset defaults.
edit('src/core/layout/layoutstate.cpp',lambda s:s.replace('mPageOffsetOdd = 1440;           // 1 inch','mPageOffsetOdd = 1152;           // WordStar default: 0.8 inch').replace('mPageOffsetEven = 1440;          // 1 inch','mPageOffsetEven = 1152;          // WordStar default: 0.8 inch'))
edit('src/core/layout/layoutbase.cpp',lambda s:s.replace('mLayoutState->SetPageOffsetOdd(1440);   // 1 inch','mLayoutState->SetPageOffsetOdd(1152);   // WordStar default: 0.8 inch').replace('mLayoutState->SetPageOffsetEven(1440);  // 1 inch','mLayoutState->SetPageOffsetEven(1152);  // WordStar default: 0.8 inch'))
# At WordStar's default six lines per inch: MT=3, MB=8, HM=FM=2.
edit('src/core/layout/layoutstate.cpp',lambda s:s.replace('mTopMargin = 1440;', 'mTopMargin = 720;').replace('mBottomMargin = 1440;', 'mBottomMargin = 1920;').replace('mHeaderMargin = 475;', 'mHeaderMargin = 480;').replace('mFooterMargin = 475;', 'mFooterMargin = 480;').replace('mLineHeight = NOT_SET;', 'mLineHeight = 240;').replace('// Page offsets (default to 1 inch for binding margin)', '// WordStar defaults (margins in twips).'))
edit('src/core/layout/layoutbase.cpp',lambda s:s.replace('SetTopMargin(1440);', 'SetTopMargin(720);').replace('SetBottomMargin(1440);', 'SetBottomMargin(1920);').replace('SetHeaderMargin(720);', 'SetHeaderMargin(480);').replace('SetFooterMargin(720);', 'SetFooterMargin(480);').replace('SetLineHeight(NOT_SET);', 'SetLineHeight(240);'))
# Resolve opening commands before the first body line. Otherwise a horizontal
# margin box can mask MT/MB changes and leave stale page-one header geometry.
edit('src/core/layout/layoutbase.cpp',lambda s:s.replace('    if (CheckMarginChange())\n    {\n        CreateMarginBox(mCurrentPage);', '''    const auto openingBoxes = GetBoxesOnPage(mCurrentPage);
    const bool emptyPage = !openingBoxes.empty() && std::all_of(openingBoxes.begin(), openingBoxes.end(), [this](BOX_T index) {
        const auto *box = GetBoxByIndex(index); return box && CoordsEqual(box->currentY, 0);
    });
    if (emptyPage) {
        UpdatePageBox();
        for (const auto index : openingBoxes) {
            auto *box = mPageManager->GetBoxByIndexMutable(index);
            box->pageInfo.paperwidth = mLayoutState->GetPaperWidth();
            box->pageInfo.paperheight = mLayoutState->GetPageLength() > 0 ? mLayoutState->GetPageLength() : mLayoutState->GetPaperHeight();
            box->pageInfo.topmargin = mLayoutState->GetTopMargin();
            box->pageInfo.bottommargin = mLayoutState->GetBottomMargin();
            box->pageInfo.leftmargin = mLayoutState->GetLeftMargin();
            box->pageInfo.rightmargin = mLayoutState->GetRightMargin();
            box->pageInfo.headermargin = mLayoutState->GetHeaderMargin();
            box->pageInfo.footermargin = mLayoutState->GetFooterMargin();
            box->pageInfo.pageoffset = mCurrentPage % 2 == 0 ? mLayoutState->GetPageOffsetEven() : mLayoutState->GetPageOffsetOdd();
        }
    }
    if (CheckMarginChange())
    {
        CreateMarginBox(mCurrentPage);''',1))
# Preview-only fallback settings are validated before the editor/layout is made.
def page_settings(s):
    s='#include "src/workbench_page_defaults.h"\n'+s
    fields={'PageOffsetOdd':('PAGE_OFFSET',1152),'PageOffsetEven':('PAGE_OFFSET',1152),
            'LeftMargin':('LEFT',0),'RightMargin':('RIGHT',9360),'TopMargin':('TOP',720),
            'BottomMargin':('BOTTOM',1920),'HeaderMargin':('HEADER',480),'FooterMargin':('FOOTER',480),
            'PaperWidth':('PAPER_WIDTH',12240),'PaperHeight':('PAPER_HEIGHT',15840),'PageLength':('PAPER_HEIGHT',15840)}
    for field,(key,value) in fields.items():
        expression='workbenchPageDefault("CPMWB_WORDSTAR_'+key+'", '+str(value)+')'
        s=s.replace('m'+field+' = '+str(value)+';', 'm'+field+' = '+expression+';')
        s=s.replace('Set'+field+'('+str(value)+');', 'Set'+field+'('+expression+');')
    return s
edit('src/core/layout/layoutstate.cpp',page_settings)
edit('src/core/layout/layoutbase.cpp',page_settings)
# Keep scalable fractional metrics on Windows rather than grid-fitting pitch to pixels.
edit('src/gui/utils/fontutils.cpp',lambda s:s.replace('    return font;\n}', '#ifdef Q_OS_WIN\n    font.setHintingPreference(QFont::PreferNoHinting);\n#endif\n    return font;\n}',1))
# Preserve extension fields through WordTsar font descriptors and actual painting.
edit('src/gui/utils/fontutils.cpp',lambda s:s.replace('    return ss.str();','    ss << "|" << (font.stretch() > 0 ? font.stretch() : 100) << "|" << (font.strikeOut() ? "1" : "0");\n    return ss.str();',1).replace('    return font;\n}', '''    if (fields.size() >= 9) {
        try { const int stretch = std::stoi(fields[7]); font.setStretch(stretch == 0 ? 100 : std::clamp(stretch, 1, 4000)); } catch (...) {}
        font.setStrikeOut(fields[8] == "1");
    }
    return font;
}''',1))
edit('src/gui/layout/layout.cpp',lambda s:s.replace('    mFont.setUnderline(mLayoutState->IsUnderlineActive());','    mFont.setUnderline(mLayoutState->IsUnderlineActive());\n    mFont.setStrikeOut(mLayoutState->IsStrikethroughActive());').replace("// Strikethrough doesn't affect font metrics, just visual rendering", 'mLayoutState->SetStrikethroughActive(!mLayoutState->IsStrikethroughActive());').replace('            QFont tempFont(QString::fromStdString(internalfont.name));','            QFont tempFont = internalfont.name.find(\'|\') != std::string::npos ? FontUtils::FontFromDescriptor(internalfont.name) : QFont(QString::fromStdString(internalfont.name));'))
# A bounded image output entry point: no printer selection or editable window.
edit('src/gui/print/printout.h',lambda s:s.replace('    void PrintPreview(void);','    void PrintPreview(void);\n    QImage RenderPageImage(int page, int dpi);'))
edit('src/gui/print/printout.cpp',lambda s:s+'''
// Workbench read-only prototype modification, 2026-12-03.
QImage cPrintout::RenderPageImage(int page, int dpi) {
    const auto info = mLayout->GetPageInfo(page);
    const int width = qRound(info.paperwidth), height = qRound(info.paperheight);
    if (width <= 0 || height <= 0 || width > 27000 || height > 27000) return {};
    QImage image(qRound(width * dpi / 1440.0), qRound(height * dpi / 1440.0), QImage::Format_RGB32);
    image.setDotsPerMeterX(qRound(dpi / 0.0254)); image.setDotsPerMeterY(qRound(dpi / 0.0254));
    image.fill(Qt::white);
    QPainter painter(&image); painter.setWindow(0, 0, width, height);
    mScale = double(image.width()) / width;
    printPage(page, &painter); painter.end(); return image;
}
''')
# Paint every run against the same line baseline, including smaller scripts.
edit('src/gui/print/printout.h',lambda s:s.replace('    double mScale;', '    double mWorkbenchRoll = 0;\n    double mScale;'))
edit('src/gui/print/printout.cpp',lambda s:s.replace('void cPrintout::DrawLine(const sLineLayout &line, cDocument* document, QPainter *painter)\n{', 'static std::pair<double,double> workbenchLineMetrics(const sLineLayout &line) {\n    double ascent=0,height=0;\n    for(const auto &segment:line.segments){\n        QFont font=FontUtils::FontFromDescriptor(segment.font);\n        if(segment.isSubscript || segment.isSuperscript)font.setPointSizeF(font.pointSizeF()/0.58);\n        QFontMetricsF metrics(font);const double scale=1440.0/metrics.fontDpi();\n        ascent=qMax(ascent,metrics.ascent()*scale);height=qMax(height,metrics.height()*scale);\n    }\n    return {ascent,height};\n}\nvoid cPrintout::DrawLine(const sLineLayout &line, cDocument* document, QPainter *painter)\n{\n    const auto metrics=workbenchLineMetrics(line);mWorkbenchRoll=metrics.second*0.3;').replace('DrawSegment(segment, document, line.pagex, line.pagey, painter);','DrawSegment(segment, document, line.pagex, line.pagey + metrics.first - segment.segmentheight, painter);').replace('    const sLineLayout& line = hfLine.line;','    const sLineLayout& line = hfLine.line;\n    const auto lineMetrics=workbenchLineMetrics(line); mWorkbenchRoll=lineMetrics.second*0.3;').replace('COORD_T graphemeY = line.pagey;', 'COORD_T graphemeY = line.pagey + lineMetrics.first - segment.segmentheight;').replace('graphemeY += segment.segmentheight * 0.3;', 'graphemeY += mWorkbenchRoll;').replace('graphemeY -= segment.segmentheight * 0.3;', 'graphemeY -= mWorkbenchRoll;'))

# Isolate config without repurposing user environment/home directories.
edit('src/core/utils/config.cpp',lambda s:s.replace('std::string cConfig::GetConfigDir(void)\n{','std::string cConfig::GetConfigDir(void)\n{\n    if (const char *path = std::getenv("CPMWB_WORDSTAR_CONFIG")) return path;'))
# Use device DPI in text measurement rather than platform assumptions.
edit('src/gui/layout/qttextmeasurement.cpp',lambda s:s.replace('pixelWidth * FONTSCALE','pixelWidth * (1440.0 / mFontMetrics->fontDpi())',1).replace('pixelWidth * FONTSCALE','pixelWidth * (1440.0 / tempMetrics.fontDpi())'))
shutil.copyfile(root/'experiments/wordstar-pages/renderer.cpp',src/'src/main.cpp')
shutil.copyfile(root/'prototype/src/wordstar_preview.h',src/'src/workbench_wordstar_preview.h')
shutil.copyfile(root/'experiments/wordstar-pages/page_defaults.h',src/'src/workbench_page_defaults.h')
(src/'workbench-modifications.patch').write_text(''.join(changes))
print(src)
