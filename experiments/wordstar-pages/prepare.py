#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare the pinned WordTsar tree with the read-only prototype adapter.

Dependencies are copied from an existing qualified WordTsar build, without .git.
No runtime network downloads occur. Build/source materials remain separate from
Workbench's release packaging until the prototype is qualified.
"""
import argparse,difflib,hashlib,shutil,zipfile,tarfile,json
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
# WordStar's page offset is 0.8 inch (1152 twips), additive to .LM.
# Patch both initial state and reset: every full layout replays from reset defaults.
edit('src/core/layout/layoutstate.cpp',lambda s:s.replace('mPageOffsetOdd = 1440;           // 1 inch','mPageOffsetOdd = 1152;           // WordStar default: 0.8 inch').replace('mPageOffsetEven = 1440;          // 1 inch','mPageOffsetEven = 1152;          // WordStar default: 0.8 inch'))
edit('src/core/layout/layoutbase.cpp',lambda s:s.replace('mLayoutState->SetPageOffsetOdd(1440);   // 1 inch','mLayoutState->SetPageOffsetOdd(1152);   // WordStar default: 0.8 inch').replace('mLayoutState->SetPageOffsetEven(1440);  // 1 inch','mLayoutState->SetPageOffsetEven(1152);  // WordStar default: 0.8 inch'))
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
    const bool landscape = mLayout->GetLandscapeMode();
    const int width = landscape ? 15840 : 12240, height = landscape ? 12240 : 15840;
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
(src/'workbench-modifications.patch').write_text(''.join(changes))
print(src)
