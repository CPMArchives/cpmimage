// SPDX-License-Identifier: GPL-3.0-or-later
// Workbench prototype adapter, 2026-12-03. Linked with AGPLv3+ WordTsar.
// No editing UI is exposed; input and output are private temporary files.
#include <QApplication>
#include <QFile>
#include <QDir>
#include <QFontDatabase>
#include <QFontMetricsF>
#include <QCryptographicHash>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QJsonDocument>
#include <QMap>
#include "src/workbench_page_defaults.h"
#include <QRegularExpression>
#include <QTemporaryDir>
#include <QTimer>
#include "src/workbench_wordstar_preview.h"
#include "src/gui/editor/editorctrl.h"
#include "src/gui/utils/fontutils.h"
#include "src/gui/print/printout.h"
#include "src/files/wordstar/wordstarfile.h"
#include "src/gui/debugreport/debugreport.h"
cDebugReport *gReport = nullptr;

static QFont baseFont() {
#ifdef __APPLE__
    QFontDatabase::addApplicationFont("/System/Library/Fonts/Menlo.ttc");
    QFont font("Menlo", 12);
#elif defined(Q_OS_WIN)
    // The Windows offscreen backend uses FreeType and does not enumerate the
    // OS font collection. Register installed scalable faces; never copy them.
    const auto folder=qEnvironmentVariable("WINDIR","C:/Windows")+"/Fonts/";
    for(const auto *name:{"cour.ttf","courbd.ttf","couri.ttf","courbi.ttf",
                         "arial.ttf","arialbd.ttf","ariali.ttf","arialbi.ttf",
                         "times.ttf","timesbd.ttf","timesi.ttf","timesbi.ttf"})
        QFontDatabase::addApplicationFont(folder+QString::fromLatin1(name));
    QFont font("Courier New",12);
    font.setHintingPreference(QFont::PreferNoHinting);
#else
    QFont font = QFontDatabase::systemFont(QFontDatabase::FixedFont); font.setPointSizeF(12);
#endif
    font.setStyleHint(QFont::TypeWriter); font.setFixedPitch(true); return font;
}
// Resolve pitch from actual font metrics, rather than assuming a backend's
// font-stretch percentage maps linearly to glyph advances.
static QFont pitchedFont(const QFont &base, int width120) {
    const double target = width120 * 12.0;
    const auto measure = [](const QFont &font) { QFontMetricsF m(font); return m.horizontalAdvance("M") * 1440.0 / m.fontDpi(); };
    int low=1,high=4000;
    while(low<high){const int mid=(low+high)/2;QFont font=base;font.setStretch(mid);if(measure(font)<target)low=mid+1;else high=mid;}
    QFont font=base;font.setStretch(low);
    if(low>1){QFont previous=base;previous.setStretch(low-1);if(qAbs(measure(previous)-target)<qAbs(measure(font)-target))font=previous;}
    return font;
}
static void toggle(cDocument *doc, int before, int after) {
    if (bool(before & (WordStarPreview::Bold|WordStarPreview::DoubleStrike)) != bool(after & (WordStarPreview::Bold|WordStarPreview::DoubleStrike))) doc->BeginBold();
    if ((before ^ after) & WordStarPreview::Italic) doc->BeginItalics();
    if ((before ^ after) & WordStarPreview::Underline) doc->BeginUnderline();
    if ((before ^ after) & WordStarPreview::Strikeout) doc->BeginStrikeThrough();
    // Close vertical style before opening the other one: they are mutually exclusive.
    if ((before & WordStarPreview::Superscript) && !(after & WordStarPreview::Superscript)) doc->BeginSuperscript();
    if ((before & WordStarPreview::Subscript) && !(after & WordStarPreview::Subscript)) doc->BeginSubscript();
    if ((after & WordStarPreview::Superscript) && !(before & WordStarPreview::Superscript)) doc->BeginSuperscript();
    if ((after & WordStarPreview::Subscript) && !(before & WordStarPreview::Subscript)) doc->BeginSubscript();
}
static bool loadClassic(cDocument *doc, const QByteArray &bytes, const QFont &base, QJsonArray &findings, QJsonArray &evidence) {
    int printable=0;
    for (auto ch:bytes) {const int v=static_cast<unsigned char>(ch)&127; if(v>=32 || v==9 || v==10 || v==13)++printable;}
    if (!bytes.isEmpty() && printable*100/bytes.size()<80) return false;
    // Stored soft returns are wrap opportunities in page mode. Hard returns
    // and column-one commands remain structural; the reading view is unchanged.
    QByteArray flow;flow.reserve(bytes.size());bool lineStart=true;
    for(int n=0;n<bytes.size();++n){
        const int value=static_cast<unsigned char>(bytes[n]);
        if(value==0x8d && n+1<bytes.size() && (bytes[n+1]&127)==10){
            if(n+2<bytes.size() && (bytes[n+2]&127)=='.'){flow+="\r\n";lineStart=true;}
            else {
                if(flow.isEmpty() || (flow.back()&127)!=' ')flow+=' ';
                int next=n+2;while(next<bytes.size() && static_cast<unsigned char>(bytes[next])==0xa0)++next;
                n=next-2;lineStart=false;
            }
            ++n;
        }else if(value==0xa0 && !lineStart){if(flow.isEmpty() || (flow.back()&127)!=' ')flow+=' ';}
        else {flow+=bytes[n];if((value&127)==13 || (value&127)==10)lineStart=true;else if((value&127)>32)lineStart=false;}
    }
    const auto decoded=WordStarPreview::decode(flow);
    if(decoded.formattingLimited){findings.append("The formatting-run limit was reached; some emphasis may be incomplete.");}
    if(decoded.unsupported) findings.append("Unsupported classic controls remain visible as escaped bytes in the reading view.");
    QVector<int> styles(decoded.text.size(),0),widths(decoded.text.size(),12);
    for(const auto &span:decoded.spans)for(int n=span.start;n<span.start+span.length;++n){styles[n]=span.style;widths[n]=span.width120;}
    int activeStyle=0,activeWidth=12;
    bool tableMode=false;double currentLeft=workbenchPageDefault("CPMWB_WORDSTAR_LEFT",0)/1440.0;
    const auto advance=[&](int width){const auto font=pitchedFont(base,width);QFontMetricsF metrics(font);return metrics.horizontalAdvance("M")*1440.0/metrics.fontDpi();};
    if(qEnvironmentVariableIsEmpty("CPMWB_WORDSTAR_CUSTOM_RIGHT"))doc->Insert((".rm "+QString::number(65*advance(12)/1440.0,'f',8)+"\"\r").toStdString());
    QList<QPair<QString,double>> pendingMargins;
    const auto format=[&](int index) {
        const int style=index<styles.size()?styles[index]:0,width=index<widths.size()?widths[index]:12;
        toggle(doc,activeStyle,style);activeStyle=style;
        if(width!=activeWidth){
            QFont font=pitchedFont(base,width);
            sInternalFonts value{};value.name=FontUtils::FontToDescriptor(font);value.fontname=value.name;value.haveWSFont=false;value.size=font.pointSizeF();doc->InsertFont(value);
            QFontMetricsF measured(font);evidence.append(QJsonObject{{"width120",width},{"stretch",font.stretch()},{"advance_twips",measured.horizontalAdvance("M")*1440.0/measured.fontDpi()}});
            activeWidth=width;
        }
    };
    static const QRegularExpression margin("^\\.(lm|rm|po|pm)\\s*([0-9]+)\\s*$",QRegularExpression::CaseInsensitiveOption);
    for(int i=0;i<decoded.text.size();) {
        const int start=i,end=decoded.text.indexOf('\n',i);const int stop=end<0?decoded.text.size():end;
        const QString line=decoded.text.mid(i,stop-i);
        if(line=="[Page break]"){toggle(doc,activeStyle,0);activeStyle=0;doc->Insert(std::string(".pa\r"));i=stop+(end>=0);continue;}
        const auto match=margin.match(line);
        if(match.hasMatch()){
            const QString command=match.captured(1).toLower();const double columns=match.captured(2).toDouble();
            if(columns>=0 && columns<=255)pendingMargins.append({command,columns});
            else findings.append("A classic margin is outside the prototype's supported range.");
            i=stop+(end>=0);continue;
        }
        if(!line.isEmpty() && !line.startsWith('.')) {
            for(const auto &margin:pendingMargins){
                const double columns=margin.first=="lm"?qMax(0.0,margin.second-1):margin.second;
                const double inches=columns*advance(widths.value(i,12))/1440.0;
                if(margin.first=="lm")currentLeft=inches;
                doc->Insert(("."+margin.first+" "+QString::number(inches,'f',6)+"\"\r").toStdString());
                evidence.append(QJsonObject{{"command",margin.first+" "+QString::number(margin.second)},{"inches",inches},{"columns",margin.second}});
            }
            pendingMargins.clear();
        }
        const bool tableRow=line.count('|')>=3 || (line.count('_')>=20 && !line.contains(QRegularExpression("[A-Za-z0-9]")));
        if(!line.startsWith('.') && tableRow!=tableMode){doc->Insert(std::string(tableRow?".aw off\r":".aw on\r"));tableMode=tableRow;}
        const int indent=!tableRow && !line.startsWith('.')?decoded.softIndents.value(start):0;
        if(indent>0){
            const double left=currentLeft+indent*advance(widths.value(i,12))/1440.0;
            doc->Insert((".lm "+QString::number(left,'f',8)+"\"\r").toStdString());
            evidence.append(QJsonObject{{"soft_indent_columns",indent},{"left_inches",left}});i+=indent;
        }

        // Keep command recognition at column one, never behind a font/style tag.
        if(line.startsWith('.') && line.size()>=3){doc->Insert(line.left(3).toStdString());i+=3;}

        while(i<stop){
            format(i);int run=i+1;while(run<stop && styles[run]==styles[i] && widths[run]==widths[i])++run;
            doc->Insert(decoded.text.mid(i,run-i).toUtf8().toStdString());i=run;
        }
        if(end>=0){toggle(doc,activeStyle,0);activeStyle=0;doc->Insert(std::string("\r"));if(indent>0)doc->Insert((".lm "+QString::number(currentLeft,'f',8)+"\"\r").toStdString());i=end+1;}else i=stop;
        if(i==start)break;
    }
    return true;
}
int main(int argc,char **argv) {
#ifdef __APPLE__
    qputenv("QT_FONT_DPI","72");
#else
    qputenv("QT_FONT_DPI","96");
#endif
    QApplication app(argc,argv);const auto arguments=app.arguments();if(arguments.size()!=3 && arguments.size()!=4)return 2;
    QJsonObject viewDefaults{{"paper_width",12240},{"paper_height",15840},{"page_offset",1152},{"left",0},{"right",9360},{"top",720},{"bottom",1920},{"header",480},{"footer",480}};
    QJsonObject supplied;
    if(arguments.size()==4){
        QFile settings(arguments.at(3));if(!settings.open(QIODevice::ReadOnly)||settings.size()>8192)return 9;
        QJsonParseError error;const auto parsed=QJsonDocument::fromJson(settings.readAll(),&error);
        if(error.error!=QJsonParseError::NoError || !parsed.isObject())return 9;
        supplied=parsed.object();
        for(auto it=supplied.begin();it!=supplied.end();++it){
            if(!viewDefaults.contains(it.key()) || !it.value().isDouble())return 9;
            const auto value=it.value().toDouble();if(value!=qRound(value) || value<0 || value>25920)return 9;
            viewDefaults[it.key()]=it.value();
        }
    }
    const auto number=[&](const char *name){return viewDefaults[name].toInt();};
    if(number("paper_width")<4320 || number("paper_width")>23040 || number("paper_height")<4320 || number("paper_height")>25920 ||
       number("right")-number("left")<360 || number("page_offset")+number("right")>number("paper_width") ||
       number("top")+number("bottom")+720>number("paper_height"))return 9;
    for(auto it=viewDefaults.begin();it!=viewDefaults.end();++it)qputenv(("CPMWB_WORDSTAR_"+it.key().toUpper()).toLatin1(),QByteArray::number(it.value().toInt()));
    if(supplied.contains("right"))qputenv("CPMWB_WORDSTAR_CUSTOM_RIGHT","1");else qunsetenv("CPMWB_WORDSTAR_CUSTOM_RIGHT");
    QTemporaryDir config;if(!config.isValid())return 3;
    qputenv("CPMWB_WORDSTAR_CONFIG",config.path().toUtf8());
    QFile input(arguments.at(1));if(!input.open(QIODevice::ReadOnly)||input.size()>1024*1024)return 4;
    const auto bytes=input.readAll();const QString output=arguments.at(2);if(!QDir().mkpath(output))return 5;
    const QFont base=baseFont();
#ifdef Q_OS_WIN
    if(!QFontDatabase::isSmoothlyScalable(base.family()))return 10;
#endif
    auto *editor=new cEditorCtrl;editor->SetFont(FontUtils::FontToDescriptor(base));
    auto *doc=editor->GetDocument();doc->Clear();QJsonArray findings,marginEvidence;
    const bool later=bytes.startsWith(char(0x1d));bool loaded=false;
    if(later){cWordstarFile reader(editor);loaded=reader.LoadFile(input.fileName().toStdString());findings.append("Later WordStar structures are interpreted by the prototype; some printer, graphics and note features remain incomplete.");}
    else loaded=loadClassic(doc,bytes,base,findings,marginEvidence);
    if(!loaded)return 6;
    auto *layout=editor->GetLayout();layout->SetShowControl(SHOW_NONE);layout->SetActiveParagraph(-1);layout->SetMarkersVisible(false);layout->LayoutDocument(doc);
    QJsonArray commands,runs,commandReport;
    for(int n=0;n<doc->GetNumberofParagraphs();++n){
        auto *para=layout->GetParagraphLayout(n);if(!para)continue;
        if(para->isCommand)commandReport.append(QJsonObject{{"text",QString::fromStdString(doc->GetParagraphText(n)).trimmed()},{"status",int(para->dotStatus)}});
        if(para->isCommand && para->dotStatus!=DOT_GOOD){const auto command=QString::fromStdString(doc->GetParagraphText(n)).trimmed();if(!commands.contains(command))commands.append(command);}
        for(const auto &line:para->lines)for(const auto &seg:line.segments)if(runs.size()<8192){
            std::vector<std::string> glyphs;seg.GetGraphemes(doc,glyphs);QString text;for(const auto &glyph:glyphs)text+=QString::fromStdString(glyph);
            QJsonArray positions;for(auto position:seg.position)if(positions.size()<400)positions.append(double(position));
            runs.append(QJsonObject{{"paragraph",n},{"page_x_twips",double(line.pagex)},{"page_y_twips",double(line.pagey)},{"text",text.left(300)},{"font",QString::fromStdString(seg.font)},{"sup",seg.isSuperscript},{"sub",seg.isSubscript},{"width",double(seg.totalWidth)},{"page",int(line.pagenumber)},{"length",int(seg.length)},{"positions",positions}});
        }
    }
    for(const auto &command:commands)findings.append("Not fully rendered: "+command.toString());
    const int total=layout->GetNumberOfPages(),count=qMin(total,80);QJsonArray pages;
    cPrintout printer(editor);
    for(int n=1;n<=count;++n){QString name=QString("page-%1.png").arg(n,3,10,QChar('0'));const auto page=printer.RenderPageImage(n,96);if(!page.save(QDir(output).filePath(name)))return 7;pages.append(QJsonObject{{"file",name},{"width",page.width()},{"height",page.height()}});}
    QJsonArray headers,footers,geometry;
    for(int n=1;n<=count;++n){
        const auto info=layout->GetPageInfo(n);
        geometry.append(QJsonObject{{"page",n},{"paper_width",double(info.paperwidth)},{"paper_height",double(info.paperheight)},{"page_offset",double(info.pageoffset)},{"left",double(info.leftmargin)},{"right",double(info.rightmargin)},{"top",double(info.topmargin)},{"bottom",double(info.bottommargin)},{"header",double(info.headermargin)},{"footer",double(info.footermargin)}});
        for(const auto &hf:layout->GetPageHeaders(n)){QString text;for(const auto &g:hf.graphemes)text+=QString::fromStdString(g);headers.append(QJsonObject{{"page",n},{"text",text}});}
        for(const auto &hf:layout->GetPageFooters(n)){QString text;for(const auto &g:hf.graphemes)text+=QString::fromStdString(g);footers.append(QJsonObject{{"page",n},{"text",text}});}
    }
    if(total>count)findings.append(QString("Showing the first %1 of %2 pages.").arg(count).arg(total));
    QJsonObject result{{"schema",1},{"renderer","WordTsar 0.5.1850 + Workbench classic formatting"},{"source_sha256",QString::fromLatin1(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex())},{"classic_adapter",!later},{"page_count",total},{"pages",pages},{"findings",findings},{"margin_evidence",marginEvidence},{"layout_runs",runs},{"commands",commandReport},{"headers",headers},{"footers",footers},{"page_geometry_twips",geometry},{"view_defaults_twips",viewDefaults}};
    QFile manifest(QDir(output).filePath("manifest.json"));if(!manifest.open(QIODevice::WriteOnly))return 8;manifest.write(QJsonDocument(result).toJson());return 0;
}
