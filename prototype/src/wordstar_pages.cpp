// SPDX-License-Identifier: GPL-3.0-or-later
#include "wordstar_pages.h"
#include "wordstar_preview.h"
#include <QApplication>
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
QWidget *createWordStarPages(const QByteArray &bytes, QWidget *parent) {
    auto *progress=new QWidget(parent);progress->setObjectName("wordStarPagesPanel");
    auto *waiting=new QVBoxLayout(progress);
    auto *status=new QLabel("Preparing read-only pages…");status->setObjectName("wordStarPagesStatus");status->setWordWrap(true);waiting->addWidget(status);
    auto *cancel=new QPushButton("Cancel rendering");cancel->setObjectName("wordStarPagesCancel");cancel->setAutoDefault(false);waiting->addWidget(cancel);
    const auto renderer=wordStarPagesRenderer();
    const auto unavailable=[=](const QString &message){status->setText(message+" Switch to Text or Hex to inspect the file.");progress->setProperty("renderFailed",true);cancel->hide();};
    if(renderer.isEmpty() || bytes.size()>1024*1024){unavailable("A page preview is unavailable for this file.");return progress;}
    auto scratch=std::make_shared<QTemporaryDir>();
    if(!scratch->isValid()){unavailable("Cannot prepare a private preview copy.");return progress;}
    QFile input(scratch->filePath("document.ws"));
    if(!input.open(QIODevice::WriteOnly)||input.write(bytes)!=bytes.size()){unavailable("Cannot prepare a private preview copy.");return progress;}input.close();
    auto *worker=new QProcess(progress);auto *timer=new QTimer(worker);timer->setSingleShot(true);timer->setInterval(60000);
    auto cancelled=std::make_shared<bool>(false);
    QObject::connect(cancel,&QPushButton::clicked,worker,[=]{*cancelled=true;if(worker->state()!=QProcess::NotRunning)worker->kill();unavailable("Page rendering cancelled.");});
    QObject::connect(progress,&QObject::destroyed,worker,[worker]{if(worker->state()!=QProcess::NotRunning){worker->kill();worker->waitForFinished(1000);}});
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
            if(size.width()<=0||size.height()<=0||size.width()>1600||size.height()>1800||pixels>90000000){fail("The page preview is too large.");return;}
            const auto image=reader.read();if(image.isNull()){fail("A preview page could not be read.");return;}images.append(QPixmap::fromImage(image));
        }
        auto *dialog=progress;
        status->hide();cancel->hide();
        auto *layout=waiting;auto *notice=new QLabel(QString("Read-only page preview · %1 of %2 pages").arg(pages.size()).arg(manifest["page_count"].toInt()));notice->setWordWrap(true);layout->addWidget(notice);
        auto *row=new QHBoxLayout;auto *minus=new QPushButton("−"),*reset=new QPushButton("100%"),*plus=new QPushButton("+");
        minus->setObjectName("wordStarPageZoomOut");reset->setObjectName("wordStarPageZoomReset");plus->setObjectName("wordStarPageZoomIn");minus->setAccessibleName("Zoom out");plus->setAccessibleName("Zoom in");reset->setToolTip("Reset page zoom to 100%");
        row->addWidget(minus);row->addWidget(reset);row->addWidget(plus);row->addStretch();layout->addLayout(row);
        const auto findings=manifest["findings"].toArray();
        if(!findings.isEmpty()){notice->setText(notice->text()+" · Some formatting is incomplete.");auto *details=new QPushButton("Rendering details…");details->setObjectName("wordStarPageDetails");row->addWidget(details);
            QObject::connect(details,&QPushButton::clicked,dialog,[=]{auto *d=new QDialog(dialog);d->setAttribute(Qt::WA_DeleteOnClose);d->setWindowTitle("Rendering details");d->resize(600,360);auto *l=new QVBoxLayout(d);auto *text=new QPlainTextEdit;text->setReadOnly(true);QStringList lines;for(const auto &v:findings)lines.append(v.toString());text->setPlainText(lines.join('\n'));l->addWidget(text);auto *b=new QDialogButtonBox(QDialogButtonBox::Close);l->addWidget(b);QObject::connect(b,&QDialogButtonBox::rejected,d,&QDialog::close);d->show();});}
        auto *area=new QScrollArea;area->setObjectName("wordStarPageScroll");area->setWidgetResizable(true);auto *paper=new QWidget;auto *stack=new QVBoxLayout(paper);stack->setAlignment(Qt::AlignHCenter|Qt::AlignTop);QList<QLabel *> labels;
        for(int n=0;n<images.size();++n){auto *label=new QLabel;label->setObjectName(QString("wordStarPage%1").arg(n+1));label->setAlignment(Qt::AlignCenter);stack->addWidget(label);labels.append(label);auto *number=new QLabel(QString("Page %1").arg(n+1));number->setAlignment(Qt::AlignCenter);stack->addWidget(number);}
        area->setWidget(paper);layout->addWidget(area);
        const auto zoom=[=](int percent){percent=qBound(50,percent,200);dialog->setProperty("zoomPercent",percent);reset->setText(QString::number(percent)+"%");minus->setEnabled(percent>50);plus->setEnabled(percent<200);for(int n=0;n<labels.size();++n)labels[n]->setPixmap(images[n].scaled(images[n].size()*percent/100,Qt::KeepAspectRatio,Qt::SmoothTransformation));};
        QObject::connect(minus,&QPushButton::clicked,dialog,[=]{zoom(dialog->property("zoomPercent").toInt()-25);});QObject::connect(plus,&QPushButton::clicked,dialog,[=]{zoom(dialog->property("zoomPercent").toInt()+25);});QObject::connect(reset,&QPushButton::clicked,dialog,[=]{zoom(100);});zoom(100);
        QObject::connect(dialog,&QObject::destroyed,[scratch]{});dialog->setProperty("renderReady",true);
    });
    // The helper writes all images under pages/; only a bounded manifest is read.
    const auto output=scratch->filePath("pages");QDir().mkpath(output);
    worker->start(renderer,{input.fileName(),output});timer->start();return progress;
}

void showWordStarPages(const QByteArray &bytes, const QString &title, QWidget *parent) {
    auto *dialog=new QDialog(parent);dialog->setObjectName("wordStarPagesDialog");dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle(title+" — WordStar pages (Prototype)");dialog->resize(960,860);
    auto *layout=new QVBoxLayout(dialog);layout->addWidget(createWordStarPages(bytes,dialog));
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);layout->addWidget(buttons);
    QObject::connect(buttons,&QDialogButtonBox::rejected,dialog,&QDialog::close);dialog->show();
}
