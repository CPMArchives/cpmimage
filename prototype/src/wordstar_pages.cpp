// SPDX-License-Identifier: GPL-3.0-or-later
#include "zoom_shortcuts.h"
#include "wordstar_pages.h"
#include "wordstar_preview.h"
#include <QApplication>
#ifdef Q_OS_WIN
#include <QtCore/qt_windows.h>
#endif
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QGridLayout>
#include <QSignalBlocker>
#include <QMap>
#include <QPointer>
#include <QCryptographicHash>
#include <QDialog>
#include <QDialogButtonBox>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImageReader>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QMessageBox>
#include <QPlainTextEdit>
#include <QProcess>
#include <QPushButton>
#include <QScrollArea>
#include <QScrollBar>
#include <QStyleFactory>
#include <QTemporaryDir>
#include <QTimer>
#include <QVBoxLayout>
#include <memory>

QString wordStarPagesRenderer() {
    const auto override=qEnvironmentVariable("CPMWB_WORDSTAR_RENDERER");
#ifdef Q_OS_WIN
    const QString name="cpmimage-wordstar-pages.exe";
#else
    const QString name="cpmimage-wordstar-pages";
#endif
    const QStringList paths{override,QCoreApplication::applicationDirPath()+"/helpers/"+name,QCoreApplication::applicationDirPath()+"/"+name};
    for(const auto &path:paths)if(!path.isEmpty() && QFileInfo(path).isExecutable() && QFileInfo(path).isFile())return path;
    return {};
}
bool recognizesWordStarPages(const QByteArray &bytes) {
    if (bytes.size() >= 128 && static_cast<unsigned char>(bytes[0]) == 0x1d && bytes[3] == 0) {
        const int length = static_cast<unsigned char>(bytes[1]) | (static_cast<unsigned char>(bytes[2]) << 8);
        if (length >= 4 && length + 3 <= bytes.size() && bytes[length + 2] == char(0x1d)) return true;
    }
    return WordStarPreview::recognizes(bytes);
}
static QWidget *renderWordStarPages(const QByteArray &bytes, QWidget *parent, const QJsonObject &settings, QPushButton *settingsToggle, QWidget *settingsPanel) {
    auto *progress=new QWidget(parent);progress->setObjectName("wordStarPageResult");
    auto *waiting=new QVBoxLayout(progress);
    auto *status=new QLabel("Preparing read-only pages…");status->setObjectName("wordStarPagesStatus");status->setWordWrap(true);waiting->addWidget(status);
    auto *cancel=new QPushButton("Cancel rendering");cancel->setObjectName("wordStarPagesCancel");cancel->setAutoDefault(false);waiting->addWidget(cancel);
    const auto renderer=wordStarPagesRenderer();
    const auto unavailable=[=](const QString &message){status->setText(message+" Switch to Text or Hex to inspect the file.");progress->setProperty("renderFailed",true);parent->setProperty("renderFailed",true);cancel->hide();};
    if(renderer.isEmpty() || bytes.size()>1024*1024){unavailable("A page preview is unavailable for this file.");return progress;}
    auto scratch=std::make_shared<QTemporaryDir>();
    if(!scratch->isValid()){unavailable("Cannot prepare a private preview copy.");return progress;}
    QFile input(scratch->filePath("document.ws"));
    if(!input.open(QIODevice::WriteOnly)||input.write(bytes)!=bytes.size()){unavailable("Cannot prepare a private preview copy.");return progress;}input.close();
    auto *worker=new QProcess(progress);auto *timer=new QTimer(worker);timer->setSingleShot(true);timer->setInterval(60000);
#ifdef Q_OS_WIN
    worker->setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args){args->flags |= CREATE_NO_WINDOW;});
#endif
    auto cancelled=std::make_shared<bool>(false);
    QObject::connect(cancel,&QPushButton::clicked,worker,[=]{*cancelled=true;if(worker->state()!=QProcess::NotRunning)worker->kill();unavailable("Page rendering cancelled.");});
    QObject::connect(progress,&QObject::destroyed,worker,[worker,cancelled]{*cancelled=true;if(worker->state()!=QProcess::NotRunning){worker->kill();worker->waitForFinished(1000);}});
    QObject::connect(timer,&QTimer::timeout,worker,[=]{worker->kill();});
    auto env=QProcessEnvironment::systemEnvironment();env.insert("QT_QPA_PLATFORM","offscreen");worker->setProcessEnvironment(env);
    QObject::connect(worker,&QProcess::errorOccurred,progress,[=](QProcess::ProcessError error){if(error==QProcess::FailedToStart){*cancelled=true;unavailable("The page renderer could not start.");}});
    QObject::connect(worker,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),progress,[=](int code,QProcess::ExitStatus exit){
        timer->stop();if(*cancelled)return;
        const auto fail=[&](const QString &message){unavailable(message);};
        if(code || exit!=QProcess::NormalExit){fail("The page renderer could not complete this document.");return;}
        QFile file(scratch->filePath("pages/manifest.json"));if(!file.open(QIODevice::ReadOnly)||file.size()>4*1024*1024){fail("The page preview is incomplete.");return;}
        const auto manifest=QJsonDocument::fromJson(file.readAll()).object();const auto pages=manifest["pages"].toArray();
        const QString digest=QString::fromLatin1(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex());
        if(manifest["schema"].toInt()!=1||manifest["source_sha256"].toString()!=digest||pages.isEmpty()||pages.size()>80){fail("The page preview could not be verified.");return;}
        QList<QPixmap> images;quint64 pixels=0;
        for(int n=0;n<pages.size();++n){const QString expected=QString("page-%1.png").arg(n+1,3,10,QChar('0'));if(pages[n].toObject()["file"].toString()!=expected){fail("The page preview could not be verified.");return;}
            const QString path=scratch->filePath("pages/"+expected);QFileInfo info(path);if(!info.isFile()||info.isSymLink()||info.size()>10*1024*1024){fail("A preview page is missing.");return;}
            QImageReader reader(path);const auto size=reader.size();pixels+=quint64(qMax(0,size.width()))*quint64(qMax(0,size.height()));
            if(size.width()<=0||size.height()<=0||size.width()>1800||size.height()>1800||pixels>90000000){fail("The page preview is too large.");return;}
            const auto image=reader.read();if(image.isNull()){fail("A preview page could not be read.");return;}images.append(QPixmap::fromImage(image));
        }
        auto *dialog=progress;
        status->hide();cancel->hide();
        auto *layout=waiting;auto *notice=new QLabel(QString("Read-only page preview · %1 of %2 pages").arg(pages.size()).arg(manifest["page_count"].toInt()));notice->setWordWrap(true);layout->addWidget(notice);
        const auto geometries=manifest["page_geometry_twips"].toArray();
        if(!geometries.isEmpty()){
            const auto first=geometries.first().toObject();
            auto *widthNotice=new QLabel(QString("First-page text width: %1 in. Document margin commands take precedence over preview defaults.").arg((first["right"].toDouble()-first["left"].toDouble())/1440.0,0,'f',2));
            widthNotice->setObjectName("wordStarTextWidthNotice");widthNotice->setWordWrap(true);layout->addWidget(widthNotice);
        }
        auto *row=new QHBoxLayout;auto *minus=new QPushButton("−"),*reset=new QPushButton("100%"),*plus=new QPushButton("+");
        minus->setObjectName("wordStarPageZoomOut");reset->setObjectName("wordStarPageZoomReset");plus->setObjectName("wordStarPageZoomIn");minus->setAccessibleName("Zoom out");plus->setAccessibleName("Zoom in");reset->setToolTip("Reset page zoom to 100%");
        row->addWidget(minus);row->addWidget(reset);row->addWidget(plus);row->addStretch();layout->addLayout(row);
        const auto findings=manifest["findings"].toArray();
        if(!findings.isEmpty()){notice->setText(notice->text()+" · Some formatting is incomplete.");auto *details=new QPushButton("Rendering details…");details->setObjectName("wordStarPageDetails");row->addWidget(details);
            QObject::connect(details,&QPushButton::clicked,dialog,[=]{auto *d=new QDialog(dialog);d->setAttribute(Qt::WA_DeleteOnClose);d->setWindowTitle("Rendering details");d->resize(600,360);auto *l=new QVBoxLayout(d);auto *text=new QPlainTextEdit;text->setReadOnly(true);QStringList lines;for(const auto &v:findings)lines.append(v.toString());text->setPlainText(lines.join('\n'));l->addWidget(text);auto *b=new QDialogButtonBox(QDialogButtonBox::Close);l->addWidget(b);QObject::connect(b,&QDialogButtonBox::rejected,d,&QDialog::close);d->show();});}
        row->addWidget(settingsToggle);settingsToggle->show();
        layout->addWidget(settingsPanel);settingsPanel->setVisible(settingsToggle->isChecked());
        auto *area=new QScrollArea;area->setObjectName("wordStarPageScroll");area->setWidgetResizable(true);area->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        auto *paper=new QWidget;auto *stack=new QVBoxLayout(paper);stack->setAlignment(Qt::AlignHCenter|Qt::AlignTop);QList<QLabel *> labels;
        for(int n=0;n<images.size();++n){auto *label=new QLabel;label->setObjectName(QString("wordStarPage%1").arg(n+1));label->setAlignment(Qt::AlignCenter);stack->addWidget(label);labels.append(label);auto *number=new QLabel(QString("Page %1").arg(n+1));number->setAlignment(Qt::AlignCenter);stack->addWidget(number);}
        area->setWidget(paper);layout->addWidget(area);
        // A standalone bar avoids Cocoa's transient/overlay scroll-area behavior.
        auto *horizontal=new QScrollBar(Qt::Horizontal,dialog);horizontal->setObjectName("wordStarPageHorizontalScroll");horizontal->setAccessibleName("Scroll page horizontally");
        if(auto *style=QStyleFactory::create("Fusion")){style->setParent(horizontal);horizontal->setStyle(style);}
        horizontal->setFixedHeight(18);horizontal->setMinimumWidth(100);
        const bool dark=horizontal->palette().color(QPalette::Window).lightness()<128;
        horizontal->setStyleSheet(QString("QScrollBar:horizontal { height: 18px; background: %1; margin: 0px; border: 1px solid %2; border-radius: 4px; } QScrollBar::handle:horizontal { background: %2; min-width: 32px; border-radius: 4px; margin: 2px; } QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; } QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }").arg(dark?"#303030":"#e3e3e3",dark?"#a0a0a0":"#707070"));
        auto *internal=area->horizontalScrollBar();
        QObject::connect(internal,&QScrollBar::rangeChanged,dialog,[=](int minimum,int maximum){horizontal->setRange(minimum,maximum);horizontal->setPageStep(internal->pageStep());});
        QObject::connect(internal,&QScrollBar::valueChanged,horizontal,&QScrollBar::setValue);
        QObject::connect(horizontal,&QScrollBar::valueChanged,internal,&QScrollBar::setValue);
        horizontal->setRange(internal->minimum(),internal->maximum());horizontal->setPageStep(internal->pageStep());layout->addWidget(horizontal);

        const auto zoom=[=](int percent){
            percent=qBound(50,percent,200);dialog->setProperty("zoomPercent",percent);reset->setText(QString::number(percent)+"%");minus->setEnabled(percent>50);plus->setEnabled(percent<200);
            int widest=0;
            for(int n=0;n<labels.size();++n){const auto scaled=images[n].scaled(images[n].size()*percent/100,Qt::KeepAspectRatio,Qt::SmoothTransformation);labels[n]->setPixmap(scaled);labels[n]->setMinimumSize(scaled.size());widest=qMax(widest,scaled.width());}
            const auto margins=stack->contentsMargins();paper->setMinimumWidth(widest+margins.left()+margins.right());
        };
        QObject::connect(minus,&QPushButton::clicked,dialog,[=]{zoom(dialog->property("zoomPercent").toInt()-25);});QObject::connect(plus,&QPushButton::clicked,dialog,[=]{zoom(dialog->property("zoomPercent").toInt()+25);});QObject::connect(reset,&QPushButton::clicked,dialog,[=]{zoom(100);});zoom(100);
        auto *pageZoomKeys=new ZoomShortcuts(dialog->window(),dialog);pageZoomKeys->add(area,minus,reset,plus);
        QObject::connect(dialog,&QObject::destroyed,[scratch]{});dialog->setProperty("renderReady",true);parent->setProperty("pageGeometry",manifest["page_geometry_twips"].toArray().toVariantList());parent->setProperty("renderReady",true);
    });
    // The helper writes all images under pages/; only a bounded manifest is read.
    const auto output=scratch->filePath("pages");QDir().mkpath(output);
    QStringList arguments{input.fileName(),output};
    if(!settings.isEmpty()){
        QFile options(scratch->filePath("view-settings.json"));
        const auto content=QJsonDocument(settings).toJson(QJsonDocument::Compact);
        if(!options.open(QIODevice::WriteOnly)||options.write(content)!=content.size()){unavailable("Cannot prepare page settings.");return progress;}
        options.close();arguments.append(options.fileName());
    }
    worker->start(renderer,arguments);timer->start();return progress;
}

QWidget *createWordStarPages(const QByteArray &bytes, QWidget *parent) {
    auto *panel=new QWidget(parent);panel->setObjectName("wordStarPagesPanel");
    auto *layout=new QVBoxLayout(panel);layout->setContentsMargins(0,0,0,0);
    auto *toggle=new QPushButton("Page settings…");toggle->setObjectName("wordStarPageSettingsToggle");toggle->setCheckable(true);toggle->setAutoDefault(false);
    auto *heading=new QHBoxLayout;heading->addWidget(toggle);heading->addStretch();layout->addLayout(heading);
    auto *settings=new QWidget;settings->setObjectName("wordStarPageSettings");auto *grid=new QGridLayout(settings);grid->setContentsMargins(0,0,0,0);
    auto *explanation=new QLabel("Preview defaults only. Document commands take precedence; the file stays unchanged.");explanation->setWordWrap(true);grid->addWidget(explanation,0,0,1,4);
    auto *paper=new QComboBox;paper->setObjectName("wordStarPagePaper");paper->addItems({"Letter (8.5 × 11 in)","Legal (8.5 × 14 in)","A4","Wide carriage (14⅞ × 11 in)","Custom"});
    auto *paperLabel=new QLabel("Paper");paperLabel->setBuddy(paper);paper->setAccessibleName("Paper");grid->addWidget(paperLabel,1,0);grid->addWidget(paper,1,1,1,3);
    const QMap<QString,int> defaults{{"paper_width",12240},{"paper_height",15840},{"page_offset",1152},{"left",0},{"right",9360},{"top",720},{"bottom",1920},{"header",480},{"footer",480}};
    const QList<QPair<QString,QString>> descriptions{{"paper_width","Paper width"},{"paper_height","Paper height"},{"page_offset","Page offset"},{"left","Left indent"},{"right","Right boundary"},{"top","Top margin"},{"bottom","Bottom margin"},{"header","Header gap"},{"footer","Footer gap"}};
    QMap<QString,QDoubleSpinBox *> fields;
    for(int n=0;n<descriptions.size();++n){
        const auto key=descriptions[n].first;auto *field=new QDoubleSpinBox;field->setObjectName("wordStarSetting_"+key);field->setDecimals(3);field->setSingleStep(0.1);field->setSuffix(" in");field->setKeyboardTracking(false);
        field->setRange(key.startsWith("paper_")?3:0,key=="paper_width"?16:18);field->setValue(defaults[key]/1440.0);
        if(key=="left")field->setToolTip("Additional indentation after the page offset (WordStar .LM).");
        if(key=="right")field->setToolTip("Right text boundary measured from the page offset (WordStar .RM).");
        const int row=2+n/2,column=(n%2)*2;auto *label=new QLabel(descriptions[n].second);label->setBuddy(field);grid->addWidget(label,row,column);grid->addWidget(field,row,column+1);fields[key]=field;
    }
    auto *apply=new QPushButton("Apply to preview");apply->setObjectName("wordStarPageSettingsApply");apply->setAutoDefault(false);
    auto *restore=new QPushButton("Restore WordStar defaults");restore->setObjectName("wordStarPageSettingsRestore");restore->setAutoDefault(false);
    auto *actions=new QHBoxLayout;actions->addWidget(apply);actions->addWidget(restore);actions->addStretch();grid->addLayout(actions,7,0,1,4);
    auto *pending=new QLabel("Unapplied changes — click Apply to preview.");pending->setObjectName("wordStarPageSettingsPending");pending->setWordWrap(true);pending->hide();grid->addWidget(pending,8,0,1,4);
    auto *error=new QLabel;error->setObjectName("wordStarPageSettingsError");error->setWordWrap(true);error->hide();grid->addWidget(error,9,0,1,4);
    layout->addWidget(settings);settings->hide();QObject::connect(toggle,&QPushButton::toggled,settings,&QWidget::setVisible);
    auto result=std::make_shared<QPointer<QWidget>>();
    const auto render=[=](const QJsonObject &values){
        error->hide();pending->hide();
        // Keep the controls alive while replacing the worker and page content.
        toggle->setParent(panel);heading->insertWidget(0,toggle);toggle->show();
        settings->setParent(panel);layout->insertWidget(1,settings);settings->setVisible(toggle->isChecked());
        if(*result)delete result->data();
        panel->setProperty("renderReady",false);panel->setProperty("renderFailed",false);*result=renderWordStarPages(bytes,panel,values,toggle,settings);layout->addWidget(*result,1);
    };
    QObject::connect(paper,qOverload<int>(&QComboBox::currentIndexChanged),panel,[=](int index){
        if(index==4)return;
        const double width=index==2?210/25.4:index==3?14.875:8.5,height=index==1?14:index==2?297/25.4:11;
        QSignalBlocker widthBlock(fields["paper_width"]),heightBlock(fields["paper_height"]);
        fields["paper_width"]->setValue(width);fields["paper_height"]->setValue(height);fields["right"]->setValue(index==3?13.2:6.5);
    });
    for(const auto &key:{QString("paper_width"),QString("paper_height")})QObject::connect(fields[key],qOverload<double>(&QDoubleSpinBox::valueChanged),panel,[=]{QSignalBlocker block(paper);paper->setCurrentIndex(4);});
    for(auto *field:fields)QObject::connect(field,qOverload<double>(&QDoubleSpinBox::valueChanged),panel,[=]{pending->show();});
    QObject::connect(paper,qOverload<int>(&QComboBox::currentIndexChanged),panel,[=]{pending->show();});
    QObject::connect(apply,&QPushButton::clicked,panel,[=]{
        QJsonObject values;for(auto it=fields.begin();it!=fields.end();++it)values[it.key()]=qRound(it.value()->value()*1440);
        if(values["right"].toInt()-values["left"].toInt()<360 || values["page_offset"].toInt()+values["right"].toInt()>values["paper_width"].toInt() || values["top"].toInt()+values["bottom"].toInt()+720>values["paper_height"].toInt()){
            error->setText("Leave room for the text: the right boundary plus page offset must fit the paper, and the margins must leave a usable text area.");error->show();return;
        }
        render(values);
    });
    QObject::connect(restore,&QPushButton::clicked,panel,[=]{
        for(auto it=fields.begin();it!=fields.end();++it){QSignalBlocker block(it.value());it.value()->setValue(defaults[it.key()]/1440.0);}
        {QSignalBlocker block(paper);paper->setCurrentIndex(0);}render({});
    });
    render({});return panel;
}

void showWordStarPages(const QByteArray &bytes, const QString &title, QWidget *parent) {
    auto *dialog=new QDialog(parent);dialog->setObjectName("wordStarPagesDialog");dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle(title+" — WordStar pages (Prototype)");dialog->resize(960,860);
    auto *layout=new QVBoxLayout(dialog);layout->addWidget(createWordStarPages(bytes,dialog));
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);layout->addWidget(buttons);
    QObject::connect(buttons,&QDialogButtonBox::rejected,dialog,&QDialog::close);dialog->show();
}
