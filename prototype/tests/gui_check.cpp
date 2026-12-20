// SPDX-License-Identifier: GPL-3.0-or-later
#include "workspace.h"
#include "command_console.h"
#include <QInputMethodEvent>
#include "zoom_shortcuts.h"
#include "directory_preview.h"
#include "physical_disk_inspector.h"
#include "file_attributes.h"
#include "disk_format_editor.h"
#include <QCheckBox>
#include <QGroupBox>
#include "filesystem_check.h"
#include "filesystem_inspector.h"
#include "allocation_map.h"
#include "wordstar_preview.h"
#include "wordstar_pages.h"
#include <QDoubleSpinBox>
#include <QStackedWidget>
#include <QScrollArea>
#include <QTextCursor>
#include <QTextCharFormat>
#include <QPixmap>
#include <QScrollBar>
#include <QCryptographicHash>
#include <QFile>
#include <QMimeData>
#include <QDragEnterEvent>
#include <QDropEvent>
#include <QSignalSpy>
#include <QShortcut>
#include <QContextMenuEvent>
#include <QScopeGuard>
#include <QSpinBox>
#include <QTemporaryDir>
#include <QDir>
#include <QFileDialog>
#include <QLineEdit>
#include <QInputDialog>
#include <QApplication>
#include <QElapsedTimer>
#include <QProcess>
#include <QJsonDocument>
#include <QJsonArray>
#include <QPushButton>
#include <QListWidget>
#include <QTableWidget>
#include <QSplitter>
#include <QLabel>
#include <QComboBox>
#include <QtTest>
#include <QSettings>
#include <QAction>
#include <QDialogButtonBox>
#include <QMessageBox>
#include <memory>
#include <tuple>
#include <QTextEdit>
#include <QPlainTextEdit>

static QFileDialog *fileDialog() {
    for (auto *w : QApplication::topLevelWidgets())
        if (auto *d = qobject_cast<QFileDialog *>(w); d && d->isVisible()) return d;
    return nullptr;
}

// Display labels include aliases and verification status. Select by stable ID.
static QList<QListWidgetItem *> formatItems(QListWidget *list, const QString &id) {
    QList<QListWidgetItem *> matches;
    for (int i = 0; i < list->count(); ++i) {
        auto *item = list->item(i);
        if (item->data(Qt::UserRole).toJsonObject()["id"].toString() == id) matches.append(item);
    }
    return matches;
}

class GuiCheck : public QObject {
    Q_OBJECT
private slots:
    void zoomShortcutsRouteToFocusedPane() {
        QWidget scope;auto *layout=new QVBoxLayout(&scope);auto *first=new QLineEdit;auto *second=new QLineEdit;layout->addWidget(first);layout->addWidget(second);
        auto *out=new QPushButton("−"),*reset=new QPushButton("100%"),*in=new QPushButton("+");auto *out2=new QPushButton("−"),*reset2=new QPushButton("Fit"),*in2=new QPushButton("+");
        for(auto *b:{out,reset,in,out2,reset2,in2}){b->setAutoDefault(false);layout->addWidget(b);}
        ZoomShortcuts keys(&scope);keys.add(first,out,reset,in);keys.add(second,out2,reset2,in2);
        QSignalSpy firstIn(in,&QPushButton::clicked),secondIn(in2,&QPushButton::clicked),secondOut(out2,&QPushButton::clicked),secondReset(reset2,&QPushButton::clicked);
        scope.show();scope.activateWindow();first->setFocus();QApplication::processEvents();
        QTest::keyClick(first,Qt::Key_Plus,Qt::ControlModifier|Qt::ShiftModifier);QCOMPARE(firstIn.count(),1);QCOMPARE(secondIn.count(),0);
        second->setFocus();QApplication::processEvents();QTest::keyClick(second,Qt::Key_Equal,Qt::ControlModifier);QCOMPARE(secondIn.count(),1);
        QTest::keyClick(second,Qt::Key_Minus,Qt::ControlModifier);QCOMPARE(secondOut.count(),1);
        QTest::keyClick(second,Qt::Key_0,Qt::ControlModifier);QCOMPARE(secondReset.count(),1);
        QTest::keyClicks(second,"a+-=0");QCOMPARE(second->text(),QString("a+-=0"));
        in2->setEnabled(false);QTest::keyClick(second,Qt::Key_Plus,Qt::ControlModifier);QCOMPARE(secondIn.count(),1);
        second->hide();reset2->hide();QTest::keyClick(first,Qt::Key_Equal,Qt::ControlModifier);QCOMPARE(firstIn.count(),2);
    }
    void commandConsoleCompletionAndExecution() {
        QTemporaryDir temp;
        const QString root=qEnvironmentVariable("CPMIMAGE_ROOT");
        const QString image=temp.filePath("disk with spaces.raw");
        QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",image));
        QFile source(image);QVERIFY(source.open(QIODevice::ReadOnly));const auto before=source.readAll();source.close();
        CommandConsole::Context context;
        context.image=image;context.format="ibm-3740";context.catalogue=root+"/fixtures/diskdefs";
        context.formats=QJsonArray{QJsonObject{{"id","ibm-3740"},{"description","128-byte sectors"}},QJsonObject{{"id","ampro200"}}};
        context.files=QJsonArray{QJsonObject{{"name","00BINARY.BIN"}}};context.dirty=true;context.settingsFile=temp.filePath("console.ini");
        auto *console=new CommandConsole({root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),{}},context,[image]{return QStringList{image};});
        console->setProperty("utilitiesDirectory",qEnvironmentVariable("CPMIMAGE_UTILITIES"));
        console->show();
        if(const auto capture=qEnvironmentVariable("CPMIMAGE_CONSOLE_GRID_CAPTURE");!capture.isEmpty()){QApplication::processEvents();QVERIFY(console->grab().save(capture));}
        auto *input=console->findChild<ConsoleLine *>("consoleInput");
        auto *list=console->findChild<QListWidget *>("consoleSuggestions");
        auto *help=console->findChild<QPlainTextEdit *>("consoleHelp");
        auto *output=console->findChild<QPlainTextEdit *>("consoleTranscript");
        QVERIFY(input && list && help && output);QCOMPARE(list->count(),23);QApplication::processEvents();
        QTRY_VERIFY(list->visualItemRect(list->item(22)).bottom()<list->viewport()->height());
        QVERIFY(list->visualItemRect(list->item(2)).left()>list->visualItemRect(list->item(1)).left());
        auto *zoomIn=console->findChild<QPushButton *>("consoleZoomIn");auto *zoomReset=console->findChild<QPushButton *>("consoleZoomReset");QVERIFY(zoomIn && zoomReset);
        const auto originalFont=output->font().pointSizeF();zoomIn->click();QVERIFY(output->font().pointSizeF()>originalFont);QCOMPARE(console->property("consoleZoomPercent").toInt(),125);
        zoomReset->click();QCOMPARE(output->font().pointSizeF(),originalFont);
        input->setFocus();QTest::keyClicks(input,"cpml");QCOMPARE(list->count(),1);QCOMPARE(input->ghost,QString("s"));
        QTest::keyClick(input,Qt::Key_Right);QCOMPARE(input->text(),QString("cpmls -f "));
        QCOMPARE(list->currentItem()->text(),QString("ibm-3740"));QVERIFY(help->toPlainText().contains("default"));QVERIFY(help->toPlainText().contains("128-byte sectors"));
        QTest::keyClick(input,Qt::Key_Down);QCOMPARE(list->currentItem()->text(),QString("ampro200"));
        QTest::keyClick(input,Qt::Key_Up);QTest::keyClick(input,Qt::Key_Right);QCOMPARE(input->text(),QString("cpmls -f ibm-3740 "));
        QCOMPARE(list->currentItem()->text(),CommandConsole::quote(image));QVERIFY(help->toPlainText().contains("Unsaved"));
        QTest::keyClick(input,Qt::Key_Right);QVERIFY(input->text().contains(CommandConsole::quote(image)));
        bool complete=false;auto args=CommandConsole::words(input->text(),&complete);QVERIFY(complete);QCOMPARE(args.last(),image);
        const auto text=input->text();input->setCursorPosition(1);QTest::keyClick(input,Qt::Key_Right);QCOMPARE(input->cursorPosition(),2);QCOMPARE(input->text(),text);
        input->setCursorPosition(text.size());QTest::keyClick(input,Qt::Key_Escape);QCOMPARE(list->count(),0);QVERIFY(console->isVisible());QCOMPARE(input->text(),text);
        QTest::keyClick(input,Qt::Key_Return);
        QTRY_VERIFY_WITH_TIMEOUT(output->toPlainText().contains("Exit status 0"),30000);
        QVERIFY(output->toPlainText().contains("binary.bin",Qt::CaseInsensitive));
        console->findChild<QPushButton *>("consoleCopy")->click();QCOMPARE(QApplication::clipboard()->text(),output->toPlainText());
        QTest::keyClick(input,Qt::Key_Up,Qt::ControlModifier);QCOMPARE(input->text(),text);
        if(const auto capture=qEnvironmentVariable("CPMIMAGE_CONSOLE_CAPTURE");!capture.isEmpty())QVERIFY(console->grab().save(capture));
        input->selectAll();QTest::keyClicks(input,"imdu -EC=");
        QVERIFY(list->count()>0);QVERIFY(list->currentItem()->text().startsWith("-EC="));
        console->close();
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),before);
    }
    void commandConsoleCancellationStopsDescendants() {
        QTemporaryDir temp;const QString root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QVERIFY(QDir().mkpath(temp.filePath("prototype")));
        QVERIFY(QFile::copy(root+"/prototype/console_commands.json",temp.filePath("prototype/console_commands.json")));
        const QString ticks=temp.filePath("ticks");
        QFile script(temp.filePath("prototype/command_console.py"));QVERIFY(script.open(QIODevice::WriteOnly));
        const QByteArray runner="import sys,subprocess,json\nspec=json.loads(sys.stdin.buffer.readline())\ncode=\"import sys,time; f=open(sys.argv[1],'ab',buffering=0); [(f.write(b'x'),time.sleep(.05)) for _ in range(1200)]\"\np=subprocess.Popen([sys.executable,'-u','-c',code,"+QJsonDocument(QJsonArray{ticks}).toJson(QJsonDocument::Compact).mid(1).chopped(1)+"])\np.wait()\n";
        script.write(runner);script.close();
        CommandConsole::Context context;context.settingsFile=temp.filePath("console.ini");
        auto *console=new CommandConsole({temp.path(),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),{},{}},context,{});
        console->show();auto *input=console->findChild<ConsoleLine *>("consoleInput");
        QTest::keyClicks(input,"cpmls");QTest::keyClick(input,Qt::Key_Return);
        QTRY_VERIFY_WITH_TIMEOUT(QFileInfo(ticks).size()>0,10000);
        console->findChild<QPushButton *>("consoleCancel")->click();
        auto *state=console->findChild<QLabel *>("consoleState");QTRY_VERIFY(state->text().startsWith("Cancelled"));
        const auto size=QFileInfo(ticks).size();QTest::qWait(300);QCOMPARE(QFileInfo(ticks).size(),size);
        console->close();
    }
    void commandConsoleMenuAndCatalogueContext() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("definitions"));
        window.show();QSignalSpy done(&window,&Window::completed);window.loadCatalogue();QTRY_VERIFY_WITH_TIMEOUT(done.count()>0,30000);
        auto *action=window.findChild<QAction *>("commandConsoleAction");QVERIFY(action);action->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<CommandConsole *>("commandConsole"),30000);
        auto *console=window.findChild<CommandConsole *>("commandConsole");QVERIFY(console->isVisible());
        auto *input=console->findChild<ConsoleLine *>("consoleInput");QTest::keyClicks(input,"cpml");QTest::keyClick(input,Qt::Key_Right);
        auto *list=console->findChild<QListWidget *>("consoleSuggestions");QVERIFY(list->count()>50);
        auto *search=console->findChild<QLineEdit *>("consoleHelpSearch");QTest::keyClicks(search,"ibm-3740");QVERIFY(list->count()>=1);for(int i=0;i<list->count();++i)QVERIFY(list->item(i)->text().contains("ibm-3740"));
        console->close();
    }
    void commandConsoleInputMethodDoesNotExecute() {
        QTemporaryDir temp;CommandConsole::Context context;context.settingsFile=temp.filePath("console.ini");
        auto *console=new CommandConsole({qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),{},{}},context,{});
        console->show();auto *input=console->findChild<ConsoleLine *>("consoleInput");
        QTest::keyClicks(input,"cpml");
        // Exercise the routing guard without asking a native OS input service
        // to finish a synthetic composition it did not start.
        input->composing=true;const QString before=input->text();
        QTest::keyClick(input,Qt::Key_Right);QCOMPARE(input->text(),before);
        QTest::keyClick(input,Qt::Key_Return);QVERIFY(!console->running());QVERIFY(console->isVisible());
        input->composing=false;console->close();
    }
    void commandConsolePhysicalArrowCompletion() {
        QTemporaryDir temp;CommandConsole::Context context;
        context.image=temp.filePath("disk with spaces.raw");context.format="ibm-3740";
        context.formats=QJsonArray{QJsonObject{{"id","ibm-3740"}}};context.settingsFile=temp.filePath("settings.ini");
        auto *console=new CommandConsole({qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),{},{}},context,{});
        console->show();auto *input=console->findChild<ConsoleLine *>("consoleInput");input->setFocus();
        QTest::keyClicks(input,"cpml");QTest::keyClick(input,Qt::Key_Right,Qt::KeypadModifier);
        QCOMPARE(input->text(),QString("cpmls -f "));
        QTest::keyClick(input,Qt::Key_Right,Qt::KeypadModifier);QCOMPARE(input->text(),QString("cpmls -f ibm-3740 "));
        QTest::keyClick(input,Qt::Key_Right,Qt::KeypadModifier);QVERIFY(input->text().contains(CommandConsole::quote(context.image)));
        const QString before=input->text();input->setCursorPosition(1);QTest::keyClick(input,Qt::Key_Right,Qt::KeypadModifier);
        QCOMPARE(input->cursorPosition(),2);QCOMPARE(input->text(),before);
        input->setCursorPosition(before.size());QTest::keyClick(input,Qt::Key_Right,Qt::ShiftModifier|Qt::KeypadModifier);QCOMPARE(input->text(),before);
        input->selectAll();QTest::keyClicks(input,"fsck");QTest::keyClick(input,Qt::Key_Right,Qt::KeypadModifier);
        QCOMPARE(input->text(),QString("fsck.cpm -n -f "));
        console->close();
    }
    void commandConsoleEditsSeparateCopyAndOffersOpen() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        const QString image=temp.filePath("original.raw"),copy=temp.filePath("edited.raw");
        QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",image));QFile source(image);QVERIFY(source.open(QIODevice::ReadOnly));const auto before=source.readAll();source.close();
        CommandConsole::Context context;context.image=image;context.format="ibm-3740";context.catalogue=root+"/fixtures/diskdefs";context.settingsFile=temp.filePath("settings.ini");
        auto *console=new CommandConsole({root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),{}},context,[image]{return QStringList{image};});
        console->setProperty("utilitiesDirectory",qEnvironmentVariable("CPMIMAGE_UTILITIES"));console->show();
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,true);const auto restore=qScopeGuard([]{QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,false);});
        QTimer answer;connect(&answer,&QTimer::timeout,this,[copy]{
            if(auto *box=qobject_cast<QMessageBox *>(QApplication::activeModalWidget());box && box->text().contains("This utility can modify"))box->button(QMessageBox::Yes)->click();
            if(auto *dialog=fileDialog()){dialog->selectFile(copy);QMetaObject::invokeMethod(dialog,"accept",Qt::QueuedConnection);}
        });answer.start(20);
        auto *input=console->findChild<ConsoleLine *>("consoleInput");QTest::keyClicks(input,"cpmrm -f ibm-3740 "+CommandConsole::quote(image)+" 0:BINARY.BIN");QTest::keyClick(input,Qt::Key_Return);
        auto *openCopy=console->findChild<QPushButton *>("consoleOpenEditedCopy");QVERIFY(openCopy);QTRY_VERIFY_WITH_TIMEOUT(openCopy->isVisible(),30000);answer.stop();
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),before);source.close();
        QSignalSpy opened(console,&CommandConsole::editedCopyReady);openCopy->click();QCOMPARE(opened.count(),1);
        const QString actual=opened.first().first().toString();QCOMPARE(QDir(QFileInfo(actual).absolutePath()).canonicalPath(),QDir(temp.path()).canonicalPath());
        QFile edited(actual);QVERIFY(edited.open(QIODevice::ReadOnly));QVERIFY(edited.readAll()!=before);
        console->close();
    }
    void commandConsoleQuoting() {
        for(const auto &word:QStringList{"plain","a path with spaces.raw","C:\\disks with spaces\\","quote\"name","O'Brien.raw","","$(literal)","//.COM"}) {
            bool complete=false;const auto parsed=CommandConsole::words(CommandConsole::quote(word),&complete);
            QVERIFY(complete);QCOMPARE(parsed,QStringList{word});
        }
        bool complete=true;CommandConsole::words("cpmls \"unfinished",&complete);QVERIFY(!complete);
    }
    void incompatibleOpenRetainsOriginalPhysicalBytes() {
        QTemporaryDir temporary;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");const auto path=temporary.filePath("uninterpreted.raw");QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",path));
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"));window.show();QSignalSpy done(&window,&Window::completed);
        window.inspectImage(path,"4mb-hd","raw");QTRY_VERIFY_WITH_TIMEOUT(done.size()>0,30000);
        QVERIFY(window.property("physicalInspectionOnly").toBool());QCOMPARE(window.property("imagePath").toString(),path);
        auto *formats=window.findChild<QPushButton *>("chooseFormat");QVERIFY(formats->isEnabled());QCOMPARE(formats->text(),QString("Interpret using…"));
        auto *inspect = window.findChild<QPushButton *>("noticeInspect");
        auto *retry = window.findChild<QPushButton *>("noticeFormats");
        QVERIFY(inspect && inspect->isVisible() && inspect->isEnabled());
        QVERIFY(retry && retry->isVisible() && retry->isEnabled());
        inspect->click();
        QTRY_VERIFY(window.findChild<QDialog *>("originalByteInspector"));auto *bytes=window.findChild<QPlainTextEdit *>("originalSourceBytes");QVERIFY(bytes && bytes->isReadOnly());QTRY_VERIFY(!bytes->toPlainText().isEmpty());
        QVERIFY(bytes->toPlainText().startsWith("00000000"));QFile original(path);QVERIFY(original.open(QIODevice::ReadOnly));QFile fixture(root+"/fixtures/ibm3740-independent.raw");QVERIFY(fixture.open(QIODevice::ReadOnly));QCOMPARE(original.readAll(),fixture.readAll());window.findChild<QDialog *>("originalByteInspector")->close();
    }
    static QByteArray protectedDmkFixture() {
        // Two single-sided 512-byte tracks. Doubled FM, ID 129, deleted mark.
        QByteArray data = QByteArray::fromHex("ff02000210").leftJustified(16, 0);
        data += QByteArray::fromHex("8000").leftJustified(128, 0);
        const auto record = QByteArray::fromHex("fe00008100c95b000000f8") +
                            QByteArray(128, 'D') + QByteArray::fromHex("5a09"); // bad CRC (5a08)
        for (char ch : record) { data.append(ch); data.append(ch); }
        return data.leftJustified(16 + 1024, 0);
    }
    void reviewedHistoricalImagesOpenWithoutAPicker() {
        const QString disks = qEnvironmentVariable("CPMWB_KRAEMER_DISKS");
        if (disks.isEmpty()) QSKIP("Private Kraemer images unavailable");
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        QTimer dismiss;
        QString prompt;
        connect(&dismiss, &QTimer::timeout, this, [&] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                prompt = dialog->windowTitle() + " " + dialog->objectName();
                dialog->reject();
            }
        });
        dismiss.start(100);
        const auto check = [&](QString input, QString name, QString fmt, int entries) {
            const auto path = temp.filePath(name);
            QVERIFY(QFile::copy(disks + "/" + input, path));
            done.clear();
            prompt.clear();
            window.inspectImage(path, {}, {});
            QTRY_VERIFY_WITH_TIMEOUT(!prompt.isEmpty() || !done.isEmpty(), 35000);
            QVERIFY2(prompt.isEmpty(), qPrintable(input + " opened " + prompt));
            QVERIFY(done.takeFirst()[0].toBool());
            QCOMPARE(window.findChild<QPushButton *>("chooseFormat")->text(), fmt);
            QCOMPARE(window.entryCount(), entries);
            QVERIFY(!QFile::exists(path + ".mapping.json"));
            QVERIFY(!QFile::exists(path + ".cpmformat.json"));
        };
        check("avatar/AVARTAR2.IMD", "one.imd", "avatar-tc1", 19);
        check("Oettle-Reichler/005.IMD", "two.imd", "oer-epc-780", 84);
        check("Oettle-Reichler/001.img", "three.raw", "oer-epc-702", 84);
        check("avatar/AVATAR1A.BIN", "four.raw", "avatar-tc1", 26);
        if (QFile::exists(disks + "/_VERIFIED/amp3/e-ulcalc/e-ulcalc.raw")) {
            check("_VERIFIED/amp2/mmsb180c/mmsb180c.raw", "five.raw", "amp2", 25);
            check("_VERIFIED/amp3/e-ulcalc/e-ulcalc.raw", "six.raw", "amp3", 8);
            check("_VERIFIED/myz80/a.dsk", "seven.dsk", "myz80", 19);
            auto *areas = window.findChild<QListWidget *>("userAreas");
            QVERIFY(areas);
            areas->setCurrentRow(0);  // All users, including 9 files in user 1 and 1 in user 3.
            QTRY_COMPARE(window.entryCount(), 29);
        }
    }
    void protectedDmkShowsRecordedBytesAndEmptyTrack() {
        QTemporaryDir temp;
        const auto path = temp.filePath("protected.dmk");
        const auto data = protectedDmkFixture();
        QFile image(path);
        QVERIFY(image.open(QIODevice::WriteOnly));
        QCOMPARE(image.write(data), data.size());
        image.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.inspectImage(path, {}, {});
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(), 30000);
        QVERIFY(window.property("physicalInspectionOnly").toBool());
        auto *notice = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(notice && notice->isVisible() && notice->text().contains("Read-only DMK"));
        QVERIFY(notice->text().contains("Deleted data mark"));
        auto *inspect = window.findChild<QPushButton *>("noticeInspect");
        QVERIFY(inspect && inspect->isVisible() && inspect->isEnabled());
        inspect->click();
        QTRY_VERIFY(window.findChild<QTableWidget *>("physicalDiskSectors"));
        auto *sectors = window.findChild<QTableWidget *>("physicalDiskSectors");
        QTRY_COMPARE(sectors->rowCount(), 1);
        QCOMPARE(sectors->horizontalHeaderItem(0)->text(), QString("Track offset order"));
        QCOMPARE(sectors->item(0, 1)->text(), QString("129"));
        QCOMPARE(sectors->item(0, 3)->text(), QString("FM"));
        QVERIFY(sectors->item(0, 4)->text().contains("CRC mismatch"));
        QVERIFY(sectors->item(0, 4)->text().contains("Deleted"));
        auto *bytes = window.findChild<QPlainTextEdit *>("physicalDiskBytes");
        QTRY_VERIFY(bytes && bytes->toPlainText().contains("|DDDDDDDDDDDDDDDD|"));
        auto *evidence = window.findChild<QPlainTextEdit *>("physicalDiskEvidence");
        QVERIFY(evidence && evidence->toPlainText().contains("byte_stride"));
        auto *tracks = window.findChild<QComboBox *>("physicalDiskTrack");
        QCOMPARE(tracks->count(), 2);
        tracks->setCurrentIndex(1);
        auto *status = window.findChild<QLabel *>("physicalDiskTrackStatus");
        QTRY_VERIFY(status && status->text().contains("No sector IDs"));
        QVERIFY(bytes->toPlainText().isEmpty());
        QCOMPARE(sectors->rowCount(), 0);
        window.findChild<QDialog *>("physicalDiskInspector")->close();
        QVERIFY(image.open(QIODevice::ReadOnly));
        QCOMPARE(image.readAll(), data);
    }
    void protectedJv3ShowsOriginalDescriptors() {
        QTemporaryDir temporary;
        const auto path = temporary.filePath("protected.jv3");
        QByteArray data(8704, char(0xff));
        data.replace(0, 6, QByteArray::fromHex("0007210007a9"));
        data[8703] = 0;
        data += QByteArray(128, 'A') + "XYZ";
        QFile image(path);
        QVERIFY(image.open(QIODevice::WriteOnly));
        QCOMPARE(image.write(data), data.size());
        image.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.inspectImage(path, {}, {});
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(), 30000);
        QVERIFY(window.property("physicalInspectionOnly").toBool());
        auto *notice = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(notice && notice->isVisible() && notice->text().contains("write-protected"));
        auto *inspect = window.findChild<QPushButton *>("noticeInspect");
        QVERIFY(inspect && inspect->isVisible() && inspect->isEnabled());
        inspect->click();
        QTRY_VERIFY(window.findChild<QTableWidget *>("physicalDiskSectors"));
        auto *sectors = window.findChild<QTableWidget *>("physicalDiskSectors");
        QTRY_COMPARE(sectors->rowCount(), 2);
        QCOMPARE(sectors->horizontalHeaderItem(0)->text(), QString("Descriptor order"));
        QCOMPARE(sectors->item(0, 3)->text(), QString("FM"));
        QCOMPARE(sectors->item(1, 3)->text(), QString("MFM"));
        QVERIFY(sectors->item(0, 4)->text().contains("Duplicate"));
        auto *bytes = window.findChild<QPlainTextEdit *>("physicalDiskBytes");
        QTRY_VERIFY(bytes && bytes->toPlainText().contains("41 41 41"));
        sectors->selectRow(1);
        QTRY_VERIFY(bytes->toPlainText().contains("|XYZ|"));
        auto *status = window.findChild<QLabel *>("physicalDiskByteStatus");
        QVERIFY(status->text().contains("descriptor position 2"));
        QVERIFY(status->text().contains("3 of 128 bytes"));
        QVERIFY(status->text().contains("CRC error"));
        auto *dialog = window.findChild<QDialog *>("physicalDiskInspector");
        auto *buttons = dialog->findChild<QDialogButtonBox *>();
        for (auto *button : buttons->buttons())
            if (button->text().contains("Original bytes")) button->click();
        QTRY_VERIFY(window.findChild<QPlainTextEdit *>("originalSourceBytes"));
        auto *original = window.findChild<QPlainTextEdit *>("originalSourceBytes");
        QTRY_VERIFY(original->toPlainText().startsWith("00000000"));
        QVERIFY(image.open(QIODevice::ReadOnly));
        QCOMPARE(image.readAll(), data);
    }
    void originalXeroxReadingChoice() {
        const auto folder = qEnvironmentVariable("CPMWB_XEROX_DIR");
        if (folder.isEmpty()) QSKIP("External Xerox 16/8 captures not configured");
        QTemporaryDir temp;
        const auto image = temp.filePath("capture.td0");
        QVERIFY(QFile::copy(folder + "/16-8dev5.td0", image));
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      temp.filePath("settings.ini"), temp.filePath("definitions"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.loadCatalogue();
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        QTimer choose;
        bool offered = false;
        connect(&choose, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            choose.stop();
            auto *items = dialog->findChild<QListWidget *>("formatPickerList");
            auto *buttons = dialog->findChild<QDialogButtonBox *>();
            if (!items || !items->currentItem() || !buttons ||
                !items->currentItem()->text().contains("XER7") ||
                buttons->button(QDialogButtonBox::Open)->text() != "Open read-only") {
                dialog->reject();
                return;
            }
            offered = true;
            buttons->button(QDialogButtonBox::Open)->click();
        });
        choose.start(30);
        window.inspectImage(image);
        QVERIFY(done.wait(45000));
        QVERIFY(offered);
        QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 25);
        auto *notice = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(notice && notice->isVisible());
        QVERIFY(notice->text().contains("OUTBACK"));
    }

    void expandedCatalogueExplainsStatusAndWithholdsResearchTrials() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");QTemporaryDir temp;
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("definitions"));window.show();
        QSignalSpy done(&window,&Window::completed);window.loadCatalogue();QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        bool checked=false;QTimer poll;QElapsedTimer elapsed;elapsed.start();
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            if(elapsed.elapsed()>15000){poll.stop();dialog->reject();return;}
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list || !list->count())return;
            if(!list->item(0)->data(Qt::UserRole).toJsonObject()["compatibility"].isObject())return;
            auto *group=dialog->findChild<QComboBox *>();group->setCurrentIndex(1);
            auto *search=dialog->findChild<QLineEdit *>("formatPickerSearch");
            search->setText("bettercpm-mm-80t-ds-data");
            auto *notes=dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics");
            if (list->count()!=1 || !notes || !notes->toPlainText().contains("explicit ALT mapping")) {
                poll.stop();dialog->reject();QFAIL("Missing IMD save condition in catalogue evidence");
            }
            for (const auto &pair : QList<QPair<QString, QString>>{
                    {"Mitsubishi PLC", "22disk-mit2"}, {"Seiko · 5.25-inch", "22disk-sei1"},
                    {"PCW 8256 · 5.25-inch", "22disk-ams1"}, {"PCW 9256", "22disk-amsd"},
                    {"Ampro · medium disputed", "amp3"}, {"Ampro · 3.5-inch", "amp5"},
                    {"CCS 40DS preset", "bettercpm-ccs-40ds"}, {"CPMSIM default preset", "bettercpm-default"}}) {
                search->setText(pair.first);
                if (list->count()!=1 || list->item(0)->data(Qt::UserRole).toJsonObject()["id"]!=pair.second
                    || !list->item(0)->text().contains(pair.first)
                    || !dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("Shares RAW parameters")) {
                    poll.stop();dialog->reject();QFAIL(qPrintable("Missing separate RAW choice for " + pair.first));
                }
            }
            for (const auto &pair : QList<QPair<QString, QString>>{
                    {"zen9", "ibm-3740"}, {"Zenith Z-100", "ibm-3740"},
                    {"22disk-trsc", "morsddd"}, {"Hurricane CP/M", "morsddd"},
                    {"22disk-cas2", "22disk-fuj2"}, {"Casio FP-1100", "22disk-fuj2"},
                    {"22disk-zeng", "22disk-osbb"}, {"Zenith Z-37 ED", "22disk-osbb"}}) {
                search->setText(pair.first);
                // A machine such as the Zenith Z-100 has other valid layouts.
                int matches = 0;
                for (int i=0; i<list->count(); ++i) {
                    if (list->item(i)->data(Qt::UserRole).toJsonObject()["id"] == pair.second) {
                        list->setCurrentRow(i);
                        ++matches;
                    }
                }
                if (matches!=1 || (!pair.first.contains(' ') && list->count()!=1)
                    || !dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("Layout alias")) {
                    poll.stop();dialog->reject();QFAIL(qPrintable("Expected one shared layout for " + pair.first));
                }
            }
            search->setText("22disk-A1");
            bool matched=false;
            for(int i=0;i<list->count();++i)
                if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="ibm-3740")
                    matched=list->item(i)->text().contains("22disk-A1");
            if(!matched){poll.stop();dialog->reject();QFAIL("Missing A1 alias for ibm-3740");}
            search->setText("scopy-IBM3740");
            if (list->count()!=1 || list->item(0)->data(Qt::UserRole).toJsonObject()["id"]!="ibm-3740"
                || !list->item(0)->text().contains("scopy-IBM3740")
                || !dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("row 102")) {
                poll.stop();dialog->reject();QFAIL("SCopy must find IBM 3740 and identify its worksheet row");
            }
            search->setText("22disk-JET1");
            if (list->count()!=1 || list->item(0)->data(Qt::UserRole).toJsonObject()["id"]!="22disk-cal1"
                || !dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("ORDER SIDES")) {
                poll.stop();dialog->reject();QFAIL("JET1 must locate the reviewed Jet-80 layout");
            }
            search->setText("22disk-TRSI");
            if (list->count()!=1 || list->item(0)->data(Qt::UserRole).toJsonObject()["id"]!="22disk-trs9"
                || !dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("Single-sided Montezuma")) {
                poll.stop();dialog->reject();QFAIL("Kraemer TRSI must find the single-sided layout and explain the identifier collision");
            }
            for (const auto query : {"22disk-SEE2", "Seequa Chameleon"}) {
                search->setText(query);
                if (list->count()!=1 || list->item(0)->data(Qt::UserRole).toJsonObject()["id"]!="22disk-ibm2"
                    || !list->item(0)->text().contains("22disk-SEE2")
                    || dialog->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Open)->isEnabled()) {
                    poll.stop();dialog->reject();QFAIL("Research aliases must keep the source name searchable and opening disabled");
                }
            }
            search->setText("scopy-siemens6");
            const auto scopyFindings=dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText();
            if (list->count()!=1 || !list->item(0)->text().contains("research only")
                || !list->item(0)->text().contains("Siemens SMP-SYS 900 Format 2")
                || !scopyFindings.contains("DISKDEF row 268") || !scopyFindings.contains("head ID 2")
                || scopyFindings.contains("available for a directory-only trial")
                || dialog->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Open)->isEnabled()) {
                poll.stop();dialog->reject();QFAIL("SCopy research must retain source and head labels with opening disabled");
            }
            search->setText("22disk-XER7");
            const auto findings=dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText();
            if(list->count()!=1 || !list->item(0)->text().contains("research only")
               || !list->item(0)->text().contains("XEROX 16/8")
               || !findings.contains("Larry Kraemer") || !findings.contains("163 blocks")
               || findings.contains("available for a directory-only trial")
               || dialog->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Open)->isEnabled()) {
                poll.stop();dialog->reject();QFAIL("Provisional XER7 must explain its source and block discrepancy without allowing a trial");
            }
            search->clear();
            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="trsf") {
                list->setCurrentRow(i);poll.stop();const auto close=qScopeGuard([dialog]{dialog->reject();});
                QVERIFY(list->item(i)->text().contains("unsupported research entry"));
                QVERIFY(!dialog->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Open)->isEnabled());
                QVERIFY(dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics")->toPlainText().contains("Unknown directive sides"));
                QVERIFY(dialog->findChild<QLabel *>("formatPreviewStatus")->text().contains("Research entry"));
                checked=true;return;
            }
        });poll.start(20);window.findChild<QPushButton *>("chooseFormat")->click();QVERIFY(checked);
    }

    void liveFormatPreviewKeepsSessionUntilApply() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");QTemporaryDir temp;QVERIFY(temp.isValid());
        const auto path=temp.filePath("directory.raw");QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",path));
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("definitions"));window.show();
        // Only this test needs two names for identical IBM 3740 geometry.
        QSignalSpy done(&window,&Window::completed);
        window.loadCatalogue(root+"/prototype/tests/preview-alias.diskdefs");
        QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        window.openImage(path,"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *chooser=window.findChild<QPushButton *>("chooseFormat");QVERIFY(chooser->isEnabled());
        for(bool apply:{false,true}) {
            QTimer poll;int stage=0;bool checked=false;QElapsedTimer elapsed;elapsed.start();
            connect(&poll,&QTimer::timeout,&window,[&]{
                auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
                if(elapsed.elapsed()>15000){poll.stop();dialog->reject();return;}
                auto *preview=dialog->findChild<QWidget *>("formatDirectoryPreview");auto *list=dialog->findChild<QListWidget *>("formatPickerList");
                if(!preview || !list)return;
                auto *files=preview->findChild<QTableWidget *>("formatPreviewFiles");
                if(stage==0 && files->rowCount()==3) {
                    QCOMPARE(chooser->text(),QString("ibm-3740"));
                    const auto aliases = formatItems(list, "ibm-3740-alias");
                    if (aliases.size() == 1) {list->setCurrentItem(aliases.first());stage=1;return;}
                    poll.stop();dialog->reject();return;
                }
                if(stage==1 && preview->property("previewFormat").toString()=="ibm-3740-alias") {
                    auto *buttons=dialog->findChild<QDialogButtonBox *>();if(!buttons->button(QDialogButtonBox::Open)->isEnabled())return;
                    QCOMPARE(window.entryCount(),1);QCOMPARE(chooser->text(),QString("ibm-3740"));
                    checked=true;poll.stop();if(apply)buttons->button(QDialogButtonBox::Open)->click();else dialog->reject();
                }
            });
            poll.start(10);chooser->click();QVERIFY(checked);
            if(apply){QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());QCOMPARE(chooser->text(),QString("ibm-3740-alias"));}
            else {QCOMPARE(chooser->text(),QString("ibm-3740"));done.clear();}
        }
        QFile original(root+"/fixtures/ibm3740-independent.raw"),actual(path);QVERIFY(original.open(QIODevice::ReadOnly));QVERIFY(actual.open(QIODevice::ReadOnly));QCOMPARE(actual.readAll(),original.readAll());
    }

    void directoryPreviewSupersedesStaleRepliesAndSurvivesClosure() {
        QList<QJsonObject> requests;QList<DirectoryPreview::Reply> replies;
        auto *pane=new DirectoryPreview([&](QJsonObject request,DirectoryPreview::Reply reply){requests<<request;replies<<std::move(reply);},{{"session","private"}},nullptr);
        pane->show();pane->selected({{"id","first"}});QTRY_COMPARE(requests.size(),1);
        pane->selected({{"id","second"}});pane->selected({{"id","latest"}});
        replies.takeFirst()({{"entries",QJsonArray{QJsonObject{{"name","00STALE.TXT"},{"size",128}}}}},{});
        QTRY_COMPARE(requests.size(),2);QCOMPARE(requests.last()["format"].toString(),QString("latest"));
        auto *table=pane->findChild<QTableWidget *>("formatPreviewFiles");QCOMPARE(table->rowCount(),0);
        replies.takeFirst()({{"entries",QJsonArray{QJsonObject{{"name","07LATEST.TXT"},{"size",256},{"attr",0}}}},{"scope","Private fixture"}},{});
        QTRY_VERIFY(!pane->pending());QCOMPARE(table->rowCount(),1);QCOMPARE(table->item(0,0)->text(),QString("7"));
        QCOMPARE(table->item(0,1)->text(),QString("LATEST.TXT"));
        pane->selected({{"id","closing"}});QTRY_COMPARE(requests.size(),3);delete pane;
        replies.takeFirst()({},"Cancelled after the dialog closed");
    }

    void directMenuAccessAndTextEntry() {
        QMainWindow window;
        window.menuBar()->setNativeMenuBar(false);
        auto *body=new QWidget;auto *layout=new QVBoxLayout(body);
        auto *button=new QPushButton("Browse");auto *edit=new QLineEdit;
        layout->addWidget(button);layout->addWidget(edit);window.setCentralWidget(body);
        QList<QMenu *> menus;
        for(const auto &title:{"File","Edit","View","Workbench","Settings","Help"}) {
            auto *menu=window.menuBar()->addMenu(title);menu->addAction("Example");menus.append(menu);
        }
        configureMenuAccess(window.menuBar());window.show();window.activateWindow();button->setFocus();
        QTRY_COMPARE(QApplication::activeWindow(),&window);
        for(auto *menu:menus) {
            const auto name=menuAccessName(menu);const auto key=Qt::Key(name.front().unicode());
#ifndef Q_OS_MACOS
            QCOMPARE(QKeySequence::mnemonic(menu->title()),QKeySequence(Qt::ALT|key));
#endif
            QTest::keyPress(button,Qt::Key_Alt);
#ifdef Q_OS_MACOS
            QCOMPARE(menu->title(),name);
            QVERIFY(menu->menuAction()->property("menuAccessIndicatorActive").toBool());
#endif
            QTest::keyClick(button,key,Qt::AltModifier);
            QTRY_VERIFY(menu->isVisible());
            QTest::keyRelease(button,Qt::Key_Alt);QTest::keyClick(menu,Qt::Key_Escape);
            QTRY_VERIFY(!menu->isVisible());button->setFocus();
            // Mouse-opened menus use the same unmodified command letters.
            QSignalSpy invoked(menu->actions().first(),&QAction::triggered);
            menu->popup(window.mapToGlobal(QPoint(10,30)));
            QTest::keyClick(menu,Qt::Key_E);
            QCOMPARE(invoked.size(),1);QVERIFY(!menu->isVisible());
        }
        edit->setFocus();QTest::keyClicks(edit,"filename");QCOMPARE(edit->text(),QString("filename"));
#ifdef Q_OS_MACOS
        QKeyEvent optionText(QEvent::KeyPress,Qt::Key_F,Qt::AltModifier,QString::fromUtf8("ƒ"));
        QApplication::sendEvent(edit,&optionText);
        QCOMPARE(edit->text(),QString::fromUtf8("filenameƒ"));
#endif
        QKeyEvent altGrText(QEvent::KeyPress,Qt::Key_E,Qt::ControlModifier|Qt::AltModifier,"@");
        QApplication::sendEvent(edit,&altGrText);QVERIFY(edit->text().endsWith('@'));
        for(auto *menu:menus)QVERIFY(!menu->isVisible());
    }
    void nativeMacMenusKeepScreenAnchorsAndTitles() {
#ifdef Q_OS_MACOS
        QMainWindow window;window.setGeometry(180,220,600,400);
        QList<QMenu *> menus;
        for(const auto &name:{"File","Edit","View","Workbench","Settings","Help"}) {
            auto *menu=window.menuBar()->addMenu(name);menu->addAction("Example");menus<<menu;
        }
        configureMenuAccess(window.menuBar());window.show();window.activateWindow();
        QTRY_VERIFY(window.isActiveWindow());
        // Cocoa completes menu-bar font/layout updates after window activation.
        QTest::qWait(200);
        int x=0,y=0,hx=0,hy=0;
        QTRY_VERIFY(macMenuAnchor("Workbench",&x,&y));QVERIFY(y<window.geometry().top());
        QVERIFY(macMenuAnchor("Help",&hx,&hy));
        const QPoint original(x,y),help(hx,hy);
        QTest::keyPress(&window,Qt::Key_Alt);QCoreApplication::processEvents();
        QVERIFY(macMenuAnchor("Workbench",&x,&y));QCOMPARE(QPoint(x,y),original);
        QVERIFY(macMenuAnchor("Help",&hx,&hy));QCOMPARE(QPoint(hx,hy),help);
        for(auto *menu:menus)QCOMPARE(menu->title(),menuAccessName(menu));
        QTest::keyRelease(&window,Qt::Key_Alt);window.move(540,420);QCoreApplication::processEvents();
        QVERIFY(macMenuAnchor("Workbench",&x,&y));QCOMPARE(QPoint(x,y),original);
#else
        QSKIP("Native macOS menu bar only");
#endif
    }

    void textEditorsKeepTypingAndStandardCommands() {
        QMainWindow window;auto *body=new QWidget;auto *layout=new QVBoxLayout(body);window.setCentralWidget(body);
        auto *line=new QLineEdit;auto *plain=new QPlainTextEdit;auto *rich=new QTextEdit;auto *combo=new QComboBox;combo->setEditable(true);
        for(auto *widget:QList<QWidget *>{line,plain,rich,combo})layout->addWidget(widget);
        QList<QAction *> actions;
        for(const auto &key:{QKeySequence::Copy,QKeySequence::Cut,QKeySequence::Paste}) {auto *action=new QAction(&window);action->setShortcut(key);window.addAction(action);actions<<action;}
        int commands=0;for(auto *action:actions)connect(action,&QAction::triggered,&window,[&]{++commands;});
        int interpretations=0;
        for(auto key:{Qt::Key_Q,Qt::Key_Z,Qt::Key_Y,Qt::Key_T,Qt::Key_W,Qt::Key_7})connect(new QShortcut(QKeySequence(key),&window),&QShortcut::activated,&window,[&]{++interpretations;});
        window.show();window.activateWindow();QTRY_VERIFY(window.isActiveWindow());
        for(auto *editor:QList<QWidget *>{line,plain,rich,combo->lineEdit()}) {
            editor->setFocus();QTRY_VERIFY(editor->hasFocus());QTest::keyClicks(editor,"QZYTW7");
            QTest::keySequence(editor,QKeySequence::SelectAll);QTest::keySequence(editor,QKeySequence::Copy);
            QCOMPARE(QApplication::clipboard()->text(),QString("QZYTW7"));
            QTest::keySequence(editor,QKeySequence::Cut);QTest::keySequence(editor,QKeySequence::Paste);
            QTest::keySequence(editor,QKeySequence::SelectAll);QTest::keySequence(editor,QKeySequence::Copy);
            QCOMPARE(QApplication::clipboard()->text(),QString("QZYTW7"));
        }
        QCOMPARE(commands,0);QCOMPARE(interpretations,0);
    }

    void fileMenuCommandAccessKeys() {
        QMainWindow window;window.menuBar()->setNativeMenuBar(false);
        auto *menu=window.menuBar()->addMenu("File");
        const QStringList titles{"Open Image…","New Image…","Recent Images","Pinned Images","Format Image…","Save","Convert to Editable Image…","Save As…","Discard unsaved changes…","Export…","Image information…","Load diskdefs catalogue…","Use bundled diskdefs","Disk Format Editor…","Pin Current Image"};
        const QString expected="ONRPFSCADXILUET";
        for(const auto &title:titles) {
            if(title=="Recent Images" || title=="Pinned Images")menu->addMenu(title)->addAction("Sample image");
            else menu->addAction(title);
        }
        configureMenuAccess(window.menuBar());window.show();window.activateWindow();QTRY_VERIFY(window.isActiveWindow());
        for(int i=0;i<titles.size();++i) {
            auto *action=menu->actions()[i];QCOMPARE(action->property("menuAccessKey").toString(),expected.mid(i,1));
            QSignalSpy invoked(action,&QAction::triggered);
            menu->popup(window.mapToGlobal(QPoint(10,30)));QTest::keyClick(menu,Qt::Key(expected[i].unicode()));
            if(auto *submenu=action->menu()) {QTRY_VERIFY(submenu->isVisible());submenu->close();menu->close();}
            else {QCOMPARE(invoked.size(),1);QVERIFY(!menu->isVisible());}
        }
        auto *save=menu->actions()[5];save->setEnabled(false);QSignalSpy invoked(save,&QAction::triggered);
        menu->popup(window.mapToGlobal(QPoint(10,30)));QTest::keyClick(menu,Qt::Key_S);QCOMPARE(invoked.size(),0);menu->close();
    }
    void editSystemTracksAccessSequence() {
        QMainWindow window;window.menuBar()->setNativeMenuBar(false);
        auto *edit=window.menuBar()->addMenu("Edit");
        for(const auto &title:{"Copy Files","Cut Files","Paste Files","Rename…","Import files…","Delete…","Move to user area…","Attributes…"})edit->addAction(title);
        auto *system=edit->addMenu("System Tracks");
        for(const auto &title:{"Export system tracks…","Replace system tracks…","View Reserved System Tracks…"})system->addAction(title);
        configureMenuAccess(window.menuBar());window.show();window.activateWindow();QTRY_VERIFY(window.isActiveWindow());
        const QString keys="CXVRIDUAS";
        for(int i=0;i<edit->actions().size();++i)QCOMPARE(edit->actions()[i]->property("menuAccessKey").toString(),keys.mid(i,1));
        const QString systemKeys="ERV";
        for(int i=0;i<system->actions().size();++i)QCOMPARE(system->actions()[i]->property("menuAccessKey").toString(),systemKeys.mid(i,1));
        QSignalSpy viewed(system->actions()[2],&QAction::triggered);
        QTest::keyClick(&window,Qt::Key_E,Qt::AltModifier);QTRY_VERIFY(edit->isVisible());
        QTest::keyClick(edit,Qt::Key_S);QTRY_VERIFY(system->isVisible());
        QTest::keyClick(system,Qt::Key_V);QCOMPARE(viewed.size(),1);
        QVERIFY(!edit->isVisible());QVERIFY(!system->isVisible());
    }
    void workspaceMenuMappingsAndFullScreen() {
        QTemporaryDir temp;
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),{}},temp.filePath("settings.ini"));
        workspace.menuBar()->setNativeMenuBar(false);workspace.addSession();workspace.show();workspace.activateWindow();
        QTRY_VERIFY(workspace.isActiveWindow());
        const QMap<QString,QString> expected{{"File","ONRPFSCADXILUET"},{"Edit","CXVRIEDUASM"},{"View","VOBUTWMF"},{"Workbench","DPFCKIOM"},{"Settings","FKSHOM"},{"Help","AHOL"}};
        QMenu *view=nullptr;
        for(auto *item:workspace.menuBar()->actions())if(auto *menu=item->menu()) {
            QString actual;QSet<QString> used;
            for(auto *action:menu->actions())if(!action->isSeparator()) {
                const auto key=action->property("menuAccessKey").toString();QVERIFY(!key.isEmpty());QVERIFY(!used.contains(key));used.insert(key);actual+=key;
            }
            QCOMPARE(actual,expected[menuAccessName(menu)]);
            if(menuAccessName(menu)=="View")view=menu;
        }
        QVERIFY(view);auto *full=workspace.findChild<QAction *>("fullScreenAction");QVERIFY(full);
        view->popup(workspace.mapToGlobal(QPoint(10,30)));QTest::keyClick(view,Qt::Key_F);
        QTRY_VERIFY(workspace.isFullScreen());QVERIFY(full->isChecked());
        full->trigger();QTRY_VERIFY(!workspace.isFullScreen());QVERIFY(!full->isChecked());
        workspace.showFullScreen();QTRY_VERIFY(full->isChecked());workspace.showNormal();QTRY_VERIFY(!full->isChecked());
    }
    void openingReasonsStayVisible() {
        QTemporaryDir temp;
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto path = temp.filePath("short.raw");
        const auto fixture = root + "/fixtures/ibm3740-independent.raw";
        QVERIFY(QFile::copy(fixture, path));
        QVERIFY(QFile::resize(path, 9984));
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON","python3"), qEnvironmentVariable("CPMIMAGE_HELPER"),
                      30000, 2000, {}, temp.filePath("settings.ini"), temp.filePath("definitions"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.inspectImage(path, "ibm-3740", "raw");
        QVERIFY(done.wait(30000));
        QVERIFY(!done.takeFirst().first().toBool());
        auto *notice = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(notice && notice->isVisible());
        QVERIFY2(notice->text().contains("beyond the end"), qPrintable(notice->text()));
        QVERIFY(notice->text().contains("short.raw with ibm-3740"));
        QVERIFY(notice->text().contains("complete copy"));
        QVERIFY(!notice->text().contains("image_truncated"));
        auto *details = window.findChild<QPushButton *>("noticeDetails");
        QVERIFY(details && details->isVisible() && details->isEnabled());
        bool sawCode = false;
        QTimer::singleShot(0, &window, [&] {
            if (auto *box = qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                sawCode = box->informativeText().contains("image_truncated");
                box->accept();
            }
        });
        details->click();
        QVERIFY(sawCode);
        window.openImage(fixture, "ibm-3740", "raw");
        QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(window.lastError()));
        QVERIFY(!notice->isVisible() && !details->isVisible());
    }
    void recoveryExplainsWithheldFiles() {
        QTemporaryDir temp;
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile raw(root + "/fixtures/ibm3740-independent.raw");
        QVERIFY(raw.open(QIODevice::ReadOnly));
        QFile imd(temp.filePath("partial.imd"));
        QVERIFY(imd.open(QIODevice::WriteOnly));
        imd.write("IMD 1.18: Synthetic recovery control\r\n\x1a");
        for (int c = 0; c < 77; ++c) {
            const char header[] = {0, char(c), 0, 26, 0};
            imd.write(header, sizeof header);
            for (int id = 1; id <= 26; ++id) imd.putChar(char(id));
            for (int id = 1; id <= 26; ++id) {
                // User 15's TAIL.BIN starts in block 4, six logical slots into track 3.
                imd.putChar(char(c == 3 && id == 11 ? 5 : 1));
                imd.write(raw.read(128));
            }
        }
        imd.close();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON","python3"), qEnvironmentVariable("CPMIMAGE_HELPER"),
                      30000, 2000, {}, temp.filePath("settings.ini"), temp.filePath("definitions"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        QFile defs(temp.filePath("diskdefs"));
        QVERIFY(defs.open(QIODevice::WriteOnly));
        defs.write("diskdef test-3740\n seclen 128\n tracks 77\n sectrk 26\n blocksize 1024\n maxdir 64\n skew 6\n bootsec 52\n os 2.2\nend\n");
        defs.close();
        window.loadCatalogue(defs.fileName());
        QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst().first().toBool());
        bool explained = false;
        QTimer picker;
        connect(&picker, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            auto *box = dialog->findChild<QDialogButtonBox *>();
            auto *button = box->button(QDialogButtonBox::Open);
            if (!button->isEnabled()) return;
            auto *findings = dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics");
            explained = findings->isVisible() && button->text() == "Open read-only"
                && findings->toPlainText().section('\n', 0, 0).contains("TAIL.BIN (user 15)");
            picker.stop();
            button->click();
        });
        picker.start(25);
        window.inspectImage(imd.fileName());
        QVERIFY(done.wait(30000));
        picker.stop();
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(window.lastError()));
        QVERIFY(explained);
        auto *notice = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(notice && notice->isVisible());
        QVERIFY2(notice->text().contains("TAIL.BIN (user 15)"), qPrintable(notice->text()));
        QVERIFY(notice->text().contains("recorded read error"));
        QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        QVERIFY(!window.findChild<QPushButton *>("noticeConvert")->isVisible());
        auto *details = window.findChild<QPushButton *>("noticeDetails");
        QVERIFY(details && details->isVisible() && details->isEnabled());
        bool sawLocation = false;
        QTimer::singleShot(0, &window, [&] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                auto *text = dialog->findChild<QTextEdit *>("imageInformationText");
                sawLocation = text && text->toPlainText().contains("cylinder 3, head 0, sector 11");
                dialog->accept();
            }
        });
        details->click();
        QVERIFY(sawLocation);
        QVERIFY(notice->isVisible());
    }
    void readOnlyViewExplainsUnavailableConversion() {
        QTemporaryDir temp;
        auto path = qEnvironmentVariable("CPMWB_READONLY_VIEW");
        if (path.isEmpty()) {
            path = temp.filePath("extra.raw");
            QVERIFY(QFile::copy(qEnvironmentVariable("CPMIMAGE_ROOT") + "/fixtures/ibm3740-independent.raw", path));
            QFile image(path);
            QVERIFY(image.open(QIODevice::Append));
            QCOMPARE(image.write(QByteArray(128, 'X')), 128);
        }
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));
        window.show();QSignalSpy done(&window,&Window::completed);
        window.openImage(path,"ibm-3740","raw");
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),1,30000);
        QVERIFY2(done.takeFirst()[0].toBool(),qPrintable(window.lastError()));
        auto *notice=window.findChild<QLabel *>("readOnlyNotice");QVERIFY(notice && notice->isVisible());
        QVERIFY(notice->text().contains("Read-only"));
        if (qEnvironmentVariable("CPMWB_READONLY_VIEW").isEmpty())
            QVERIFY(notice->text().contains("128 trailing bytes"));
        auto *details = window.findChild<QPushButton *>("noticeDetails");
        QVERIFY(details->isVisible());
        bool correctView = false;
        QTimer::singleShot(0, &window, [&] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                auto *text = dialog->findChild<QTextEdit *>("imageInformationText");
                correctView = text && text->toPlainText().contains("Why read-only")
                    && !dialog->findChild<QPushButton *>("checkEditableConversion");
                dialog->accept();
            }
        });
        details->click();
        QVERIFY(correctView);
        auto *conversion=window.findChild<QAction *>("convertReadOnlyImage");QVERIFY(conversion);
        auto *menu=qobject_cast<QMenu *>(conversion->parent());QVERIFY(menu);
        QMetaObject::invokeMethod(menu,"aboutToShow",Qt::DirectConnection);QVERIFY(conversion->isEnabled());
        bool explained=false;
        QTimer poll;connect(&poll,&QTimer::timeout,&window,[&]{
            auto *box=qobject_cast<QMessageBox *>(QApplication::activeModalWidget());if(!box)return;
            explained=box->text().contains("does not yet provide a verified editable conversion") && box->text().contains("original is unchanged");
            box->accept();
        });poll.start(20);conversion->trigger();poll.stop();QVERIFY(explained);
    }
    void diskFormatEditorSelectsHistoricalBlock() {
        // This test supplies its own path and dismisses the chooser immediately.
        // Do not race the Windows native picker while its thread is starting.
        const bool nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
        const auto restoreDialogs = qScopeGuard([nativeDisabled] {
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
        });
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      temp.filePath("settings.ini"), temp.filePath("definitions"));
        window.show();
        QFile file(temp.filePath("definitions.txt"));
        QVERIFY(file.open(QIODevice::WriteOnly));
        const QByteArray block("BEGIN ZZ9 Test historical import\r\nDENSITY MFM, LOW\r\n"
            "CYLINDERS 2 SIDES 2 SECTORS 4,512\r\nSIDE1 0 1,3,2,4\r\n"
            "SIDE2 242 1,3,2,4\r\nORDER CYLINDERS\r\n"
            "BSH 3 BLM 7 EXM 0 DSM 4 DRM 31 AL0 80H AL1 0 OFS 1\r\nEND\r\n");
        auto skip = block;
        skip.replace("ZZ9", "SK9").replace("4,512", "4 512 SKIP").replace("MFM, LOW", "MFM LOW");
        file.write("NOTE review\r\n" + skip + block);
        file.close();
        bool passed = false;
        QTimer::singleShot(0, &window, [&] {
            auto *editor = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(editor);
            const auto close = qScopeGuard([editor] { editor->done(QDialog::Rejected); });
            auto *records = editor->findChild<QComboBox *>("diskFormatRecords");
            QTRY_VERIFY_WITH_TIMEOUT(records->count() > 1, 15000);
            auto *name = editor->findChild<QLineEdit *>("diskFormatIdentifier");
            auto *validation = editor->findChild<QLabel *>("diskFormatValidation");
            name->setText("keep-me");
            for (const QString &id : {QString("SK9"), QString("ZZ9")}) {
                editor->findChild<QPushButton *>("diskFormatImport")->click();
                auto *chooser = editor->findChild<QFileDialog *>("diskFormatImportDialog");
                QVERIFY(chooser);
                emit chooser->fileSelected(file.fileName());
                chooser->reject();
                QTRY_VERIFY(editor->findChild<QDialog *>("diskFormatImportChoices"));
                auto *list = editor->findChild<QTableWidget *>("diskFormatImportRows");
                QCOMPARE(list->rowCount(), 2);
                auto *search = editor->findChild<QLineEdit *>("diskFormatImportSearch");
                auto *review = editor->findChild<QPushButton *>("diskFormatImportReview");
                search->setText("no results");
                QVERIFY(!review->isEnabled());
                search->setText(id.toLower());
                QCOMPARE(list->item(list->currentRow(), 2)->text(), id);
                QVERIFY(review->isEnabled());
                review->click();
                if (id == "SK9") {
                    QTRY_VERIFY(editor->findChild<QDialog *>("diskFormatSourceDialog"));
                    auto *info = editor->findChild<QDialog *>("diskFormatSourceDialog");
                    QVERIFY(info->findChild<QLabel *>()->text().contains("SKIP"));
                    info->reject();
                    QTRY_VERIFY(!editor->findChild<QDialog *>("diskFormatSourceDialog"));
                    QCOMPARE(name->text(), QString("keep-me"));
                }
            }
            QTRY_COMPARE(name->text(), QString("zz9"));
            QVERIFY(editor->findChild<QPlainTextEdit *>("diskFormatGeneratedLayout")->toPlainText().contains("recorded_heads"));
            QVERIFY(editor->findChild<QLabel *>("diskFormatDerived")->text().contains("DSM 4"));
            QVERIFY(!editor->findChild<QComboBox *>("diskFormatSideOrder")->isEnabled());
            QVERIFY(editor->findChild<QPlainTextEdit *>("diskFormatGeneratedDiskdefs")->toPlainText().contains("workbench:blocks=5"));
            QCOMPARE(editor->findChild<QComboBox *>("diskFormatSideOrder")->currentIndex(), 2);
            QCOMPARE(editor->findChild<QLineEdit *>("diskFormatSlots")->text(), QString("0,2,1,3"));
            QCOMPARE(editor->findChild<QPushButton *>("diskFormatExport")->text(), QString("Export interpretation…"));
            editor->findChild<QPushButton *>("diskFormatSource")->click();
            auto *source = editor->findChild<QDialog *>("diskFormatSourceDialog");
            QVERIFY(source);
            QCOMPARE(source->findChild<QPlainTextEdit *>()->toPlainText(), QString::fromUtf8(block).replace("\r\n","\n"));
            source->reject();
            editor->findChild<QPushButton *>("diskFormatValidate")->click();
            QTRY_VERIFY(validation->text().contains("accepted"));
            editor->findChild<QPushButton *>("diskFormatSave")->click();
            QTRY_VERIFY(records->findData("zz9") >= 0);
            passed = true;
        });
        window.findChild<QAction *>("diskFormatEditorAction")->trigger();
        QVERIFY(passed);
        QVERIFY(file.open(QIODevice::ReadOnly));
        QCOMPARE(file.readAll(), "NOTE review\r\n" + skip + block);
    }

    void diskFormatEditorShowsUnspecifiedLayout() {
        DiskFormatEditor editor([](QJsonObject, DiskFormatEditor::Reply reply) { reply({}, {}); }, {}, {}, {}, nullptr);
        auto *preview = editor.findChild<QPlainTextEdit *>("diskFormatGeneratedLayout");
        QVERIFY(preview);
        const auto text = preview->toPlainText();
        QVERIFY(text.contains("preset: unspecified"));
        QVERIFY(text.contains("logical_tracks:"));
        QVERIFY(text.contains("sector_bytes:"));
        QVERIFY(text.contains("Physical geometry: not yet resolved"));
        QVERIFY(!editor.hasUnsavedWork());
    }
    void diskFormatEditorRetainsAndAuthorsOutbackOrder() {
        const auto record=QJsonDocument::fromJson(R"JSON({"schema_version":2,"record_id":"12345678-1234-4234-8234-123456789012","identifier":"outback-test","definition":{"seclen":128,"tracks":8,"sectrk":8,"blocksize":1024,"maxdir":32,"dirblks":null,"os":"2.2","boot":{"unit":"tracks","count":2},"skew":{"mode":"step","step":1},"logicalextents":null,"offset":{"unit":"bytes","value":0},"libdsk_format":null},"layout":{"track_order":[[0,0],[1,0],[2,0],[3,0],[3,1],[2,1],[1,1],[0,1]],"default":{"mode":5,"size":128,"sectors":[9,10,11,12,13,14,15,16]}}})JSON").object();
        QJsonObject sent;
        DiskFormatEditor editor([&](QJsonObject message,DiskFormatEditor::Reply reply){
            if(message["op"]=="definition_import")reply({{"record",record},{"diagnostics",QJsonArray{}}},{});
            else {if(message["op"]=="definition_validate")sent=message["record"].toObject();reply({},{});}
        },{},{},{},nullptr);
        editor.importText(QString::fromUtf8(QJsonDocument(record).toJson()));editor.show();
        auto *order=editor.findChild<QComboBox *>("diskFormatSideOrder");QVERIFY(order);QCOMPARE(order->currentIndex(),2);QVERIFY(order->currentText().contains("OUTBACK"));
        editor.findChild<QPushButton *>("diskFormatValidate")->click();QCOMPARE(sent["layout"],record["layout"]);
        order->setCurrentIndex(1);order->setCurrentIndex(2);
        editor.findChild<QPushButton *>("diskFormatValidate")->click();QCOMPARE(sent["layout"],record["layout"]);
        QCOMPARE(sent["schema_version"].toInt(),2);
    }

    void diskFormatEditorReviewsComplementedInterpretation() {
        const auto record=QJsonDocument::fromJson(R"JSON({"schema_version":3,"record_id":"12345678-1234-4234-8234-123456789012","identifier":"complemented-test","definition":{"seclen":512,"tracks":4,"sectrk":4,"blocksize":1024,"maxdir":32,"dirblks":null,"os":"2.2","boot":{"unit":"sectors","count":4},"skew":{"mode":"default"},"logicalextents":null,"offset":{"unit":"bytes","value":0},"libdsk_format":null},"layout":{"track_order":[[0,0],[0,1],[1,0],[1,1]],"default":{"mode":5,"size":512,"sectors":[1,3,2,4]},"tracks":{"0/1":{"mode":4}},"complement_data":true}})JSON").object();
        QJsonObject sent;
        DiskFormatEditor editor([&](QJsonObject message,DiskFormatEditor::Reply reply){
            if(message["op"]=="definition_import")reply({{"record",record},{"diagnostics",QJsonArray{}}},{});
            else {if(message["op"]=="definition_validate")sent=message["record"].toObject();reply({},{});}
        },{},{},{},nullptr);
        editor.importText(QString::fromUtf8(QJsonDocument(record).toJson()));editor.show();
        auto *flag=editor.findChild<QCheckBox *>("diskFormatComplementData");auto *layout=editor.findChild<QPlainTextEdit *>("diskFormatGeneratedLayout");
        QVERIFY(flag && flag->isChecked() && flag->isEnabled());QVERIFY(layout->toPlainText().contains("complement_data"));
        flag->setChecked(false);editor.findChild<QPushButton *>("diskFormatValidate")->click();
        QCOMPARE(sent["schema_version"].toInt(),2);QVERIFY(!sent["layout"].toObject().contains("complement_data"));QVERIFY(sent["layout"].toObject()["tracks"].toObject().contains("0/1"));
        flag->setChecked(true);editor.findChild<QPushButton *>("diskFormatValidate")->click();
        QCOMPARE(sent["schema_version"].toInt(),3);QVERIFY(sent["layout"].toObject()["complement_data"].toBool());
        QCOMPARE(editor.findChild<QPushButton *>("diskFormatExport")->text(),QString("Export interpretation…"));
    }
    void diskFormatEditorProtectsUnsavedClose() {
        DiskFormatEditor::Reply saveReply;
        DiskFormatEditor editor([&](QJsonObject message, DiskFormatEditor::Reply reply) {
            if (message["op"] == "definition_save") saveReply = reply;
            else reply({}, {});
        }, {}, {}, {}, nullptr);
        editor.show();
        auto *name = editor.findChild<QLineEdit *>("diskFormatIdentifier");
        QVERIFY(name);
        name->setText("unsaved-test");
        QVERIFY(editor.hasUnsavedWork());
        auto choose = [&](QMessageBox::StandardButton choice) {
            QTimer::singleShot(0, &editor, [&, choice] {
                auto *prompt = editor.findChild<QMessageBox *>("diskFormatUnsavedPrompt");
                QVERIFY(prompt);
                prompt->button(choice)->click();
            });
        };
        choose(QMessageBox::Cancel);
        editor.close();
        QVERIFY(editor.isVisible());
        QCOMPARE(name->text(), QString("unsaved-test"));
        choose(QMessageBox::Cancel);
        QTest::keyClick(&editor, Qt::Key_Escape);
        QVERIFY(editor.isVisible());
        choose(QMessageBox::Save);
        editor.reject();
        QVERIFY(saveReply);
        QVERIFY(editor.isVisible());
        editor.close(); // Pending save cannot discard the draft.
        QVERIFY(editor.isVisible());
        saveReply({}, "Save failed");
        QVERIFY(editor.isVisible());
        QVERIFY(editor.hasUnsavedWork());
        choose(QMessageBox::Save);
        editor.reject();
        saveReply({}, {});
        QVERIFY(!editor.isVisible());
        QVERIFY(!editor.hasUnsavedWork());
        QVERIFY(editor.savedDefinition());
        editor.show();
        name->setText("another-draft");
        choose(QMessageBox::Discard);
        editor.close();
        QVERIFY(!editor.isVisible());
    }
    void previewLabelStaysOutOfImageTabs() {
        QTemporaryDir temp;
        RuntimePaths paths;
        paths.root = qEnvironmentVariable("CPMIMAGE_ROOT");
        paths.python = qEnvironmentVariable("CPMIMAGE_PYTHON", "python3");
        paths.helper = qEnvironmentVariable("CPMIMAGE_HELPER");
        Workspace workspace(paths, temp.filePath("settings.ini"));
        auto &page = workspace.addSession();
        auto *tabs = workspace.findChild<QTabWidget *>();
        QVERIFY(tabs);
        QCOMPARE(workspace.windowTitle(), workbenchWindowTitle());
        page.setWindowTitle(workbenchWindowTitle() + " — sample — disk.raw *");
        QCOMPARE(tabs->tabText(0), QString("sample — disk.raw *"));
        page.setWindowTitle(workbenchWindowTitle());
        QCOMPARE(tabs->tabText(0), QString("Untitled"));
    }
    void aboutReportsBuildAndCopiesDetails_data() {
        QTest::addColumn<bool>("dark");
        QTest::newRow("light") << false;
        QTest::newRow("dark") << true;
    }
    void aboutReportsBuildAndCopiesDetails() {
        QFETCH(bool, dark);
        const auto original = QApplication::palette();
        const auto restore = qScopeGuard([original] { QApplication::setPalette(original); });
        auto palette = original;
        palette.setColor(QPalette::Window, dark ? QColor("#202020") : QColor("#eeeeee"));
        palette.setColor(QPalette::WindowText, dark ? Qt::white : Qt::black);
        palette.setColor(QPalette::Base, dark ? QColor("#151515") : QColor("#ffffff"));
        palette.setColor(QPalette::Text, dark ? Qt::white : Qt::black);
        QApplication::setPalette(palette);
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), "python3",
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      temp.filePath("settings.ini"), temp.filePath("definitions"));
        auto *action = window.findChild<QAction *>("aboutWorkbenchAction");
        QVERIFY(action);
        QCOMPARE(action->menuRole(), QAction::AboutRole);
        QCOMPARE(window.windowTitle(), workbenchWindowTitle());
        if (QStringLiteral(CPMWB_BUILD_CHANNEL) == "Release")
            QCOMPARE(window.windowTitle(), QString("BetterW/B"));
        else
            QCOMPARE(window.windowTitle(), QStringLiteral("BetterW/B — v" CPMWB_VERSION " Preview"));
        bool checked = false;
        QTimer::singleShot(0, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(dialog);
            const auto close = qScopeGuard([dialog] { dialog->reject(); });
            auto *details = dialog->findChild<QPlainTextEdit *>("aboutBuildDetails");
            auto *copy = dialog->findChild<QPushButton *>("copyBuildDetails");
            QVERIFY(details); QVERIFY(copy); QVERIFY(details->isReadOnly());
            QCOMPARE(dialog->windowTitle(), QString("About BetterW/B"));
            auto *mark = dialog->findChild<QLabel *>("aboutWordmark");
            QVERIFY(mark && !mark->pixmap().isNull());
            const QImage expected(dark ? ":/icons/betterwb-dark.png" : ":/icons/betterwb-light.png");
            QCOMPARE(mark->pixmap().toImage(), QPixmap::fromImage(expected).toImage());
            QCOMPARE(mark->accessibleName(), QString("BetterW/B"));
            QVERIFY(!QPixmap(":/icons/cpmimage.png").isNull());
            const auto text = details->toPlainText();
            QVERIFY(text.startsWith(QStringLiteral("BetterW/B " CPMWB_VERSION)));
            const auto capture = qEnvironmentVariable("CPMIMAGE_ABOUT_CAPTURE");
            if (!capture.isEmpty()) QVERIFY(dialog->grab().save(capture + (dark ? "-dark.png" : "-light.png")));
            for (const auto &field : {"Build date (UTC):", "Git commit:",
                    "Platform:", "Build architecture:", "Runtime architecture:",
                    "cpmtools: 2.23", "LibDsk: 1.5.22", "ImageDisk tools: 0.1.1"})
                QVERIFY2(text.contains(field), field);
            copy->click();
            QCOMPARE(QApplication::clipboard()->text(), text);
            checked = true;
        });
        action->trigger();
        QVERIFY(checked);
    }
    void diskFormatEditorRefreshesPickerAndPinsOpenImage() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      temp.filePath("settings.ini"), temp.filePath("definitions"));
        QSignalSpy done(&window, &Window::completed);
        window.show();
        window.loadCatalogue();
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        const auto original = window.entryCount();
        auto *action = window.findChild<QAction *>("diskFormatEditorAction");
        QVERIFY(action);
        bool editorPassed = false;
        QTimer::singleShot(0, &window, [&] {
            auto *editor = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(editor);
            const auto close = qScopeGuard([editor] { editor->done(QDialog::Rejected); });
            QCOMPARE(editor->objectName(), QString("diskFormatEditor"));
            auto *identifier = editor->findChild<QLineEdit *>("diskFormatIdentifier");
            auto *records = editor->findChild<QComboBox *>("diskFormatRecords");
            auto *validation = editor->findChild<QLabel *>("diskFormatValidation");
            auto *save = editor->findChild<QPushButton *>("diskFormatSave");
            auto *sector = editor->findChild<QSpinBox *>("diskFormatSectorSize");
            auto *boot = editor->findChild<QSpinBox *>("diskFormatBootCount");
            QVERIFY(identifier && records && validation && save && sector && boot);
            QCOMPARE(identifier->text(), QString());
            QCOMPARE(sector->value(), 0);
            QCOMPARE(boot->value(), 0);
            QCOMPARE(editor->findChild<QComboBox *>("diskFormatOs")->currentIndex(), 0);
            QTRY_VERIFY(records->findData("ibm-3740") >= 0);
            editor->findChild<QPushButton *>("diskFormatValidate")->click();
            QTRY_VERIFY2(validation->text().contains("invalid_definition"),qPrintable(validation->text()));
            const auto index = records->findData("ibm-3740");
            records->setCurrentIndex(index);
            emit records->activated(index);
            QTRY_VERIFY(validation->text().contains("Catalogue entry"));
            QVERIFY(validation->text().contains("Synthetic RAW") && validation->text().contains("Synthetic IMD"));
            QVERIFY(!identifier->isEnabled());
            editor->findChild<QPushButton *>("diskFormatDuplicate")->click();
            QCOMPARE(identifier->text(), QString());
            QVERIFY(identifier->isEnabled());
            QCOMPARE(sector->value(), 128);
            QVERIFY(editor->findChild<QLabel *>("diskFormatDerived")->text().contains("256256 bytes"));
            identifier->setText("gui-editor-3740");
            editor->findChild<QLineEdit *>("diskFormatDisplayName")->setText("GUI editor test format");
            auto *preview=editor->findChild<QPlainTextEdit *>("diskFormatGeneratedDiskdefs");QVERIFY(preview);QVERIFY(preview->toPlainText().contains("seclen 128"));
            QVERIFY(editor->findChild<QLabel *>("diskFormatMatchesSummary"));
            auto *matches=editor->findChild<QTableWidget *>("diskFormatMatches");QVERIFY(matches);bool exactMatch=false;
            for(int i=0;i<matches->rowCount();++i)if(matches->item(i,0)->text()=="ibm-3740"){QVERIFY2(matches->item(i,1)->text()=="Exact settings",qPrintable(matches->item(i,2)->text()));exactMatch=true;}QVERIFY(exactMatch);
            if(const auto capture=qEnvironmentVariable("CPMIMAGE_FORMAT_CAPTURE");!capture.isEmpty())QVERIFY(editor->grab().save(capture));
            auto *group=editor->findChild<QGroupBox *>("diskFormatFilesystemGroup");QVERIFY(group);group->setChecked(false);QVERIFY(!preview->isVisible());QVERIFY(!identifier->isVisible());group->setChecked(true);QVERIFY(preview->isVisible());
            save->click();
            QTRY_VERIFY(records->findData("gui-editor-3740") >= 0);
            QTRY_VERIFY(save->isEnabled());
            editorPassed = true;
        });
        action->trigger();
        QVERIFY(editorPassed);
        QCOMPARE(window.entryCount(), original);
        auto *picker = window.findChild<QPushButton *>("chooseFormat");
        QVERIFY(picker && picker->isEnabled());
        bool found = false;
        QTimer::singleShot(0, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(dialog);
            const auto close = qScopeGuard([dialog, &found] {
                if (found) dialog->accept();
                else dialog->reject();
            });
            auto *search = dialog->findChild<QLineEdit *>("formatPickerSearch");
            auto *list = dialog->findChild<QListWidget *>("formatPickerList");
            QVERIFY(search && list);
            search->setText("GUI editor test format");
            QCOMPARE(list->count(), 1);
            QCOMPARE(list->item(0)->data(Qt::UserRole).toJsonObject()["id"].toString(), QString("gui-editor-3740"));
            QVERIFY(!list->item(0)->data(Qt::UserRole).toJsonObject()["definition_sha256"].toString().isEmpty());
            found = true;
        });
        picker->click();
        QVERIFY(found);
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        auto *areas = window.findChild<QListWidget *>("userAreas");
        auto *files = window.findChild<QTableWidget *>("fileList");
        areas->setCurrentRow(1);
        for (int i = 0; i < files->rowCount(); ++i)
            if (files->item(i, 0)->data(Qt::UserRole).toString() == "00BINARY.BIN") window.selectEntry(i);
        window.exportFile(temp.filePath("before.bin"));
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());

        bool revisionSaved = false;
        QTimer::singleShot(0, &window, [&] {
            auto *editor = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(editor);
            const auto close = qScopeGuard([editor] { editor->done(QDialog::Rejected); });
            auto *records = editor->findChild<QComboBox *>("diskFormatRecords");
            QTRY_VERIFY(records->findData("gui-editor-3740") > 0);
            const int index = records->findData("gui-editor-3740");
            records->setCurrentIndex(index);
            emit records->activated(index);
            editor->findChild<QSpinBox *>("diskFormatBlockSize")->setValue(2048);
            editor->findChild<QPushButton *>("diskFormatSave")->click();
            auto *status = editor->findChild<QLabel *>("diskFormatValidation");
            QTRY_COMPARE(status->text(), QString("Definition saved."));
            QTRY_VERIFY(editor->findChild<QPushButton *>("diskFormatSave")->isEnabled());
            revisionSaved = true;
        });
        action->trigger();
        QVERIFY(revisionSaved);
        window.exportFile(temp.filePath("after.bin"));
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        QFile before(temp.filePath("before.bin")), after(temp.filePath("after.bin"));
        QVERIFY(before.open(QIODevice::ReadOnly) && after.open(QIODevice::ReadOnly));
        QCOMPARE(after.readAll(), before.readAll());
    }

    void diskFormatEditorChecksMappingAndCancelsConversion() {
        const bool nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
        const auto restore = qScopeGuard([nativeDisabled] {
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
        });
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        QByteArray imd("IMD 1.18: Qt regression\r\n\x1a");
        for (char cylinder = 0; cylinder < 2; ++cylinder) {
            for (char head = 0; head < 2; ++head) {
                const char track[] = {5, cylinder, head, 4, 2, 1, 2, 3, 4};
                imd.append(track, sizeof track);
                for (int slot = 0; slot < 4; ++slot) {
                    imd.append(char(2));
                    imd.append(char(0xe5));
                }
            }
        }
        const QByteArray legacy = R"({"track_order":[[0,0],[0,1],[1,0],[1,1]],"default":{"mode":5,"size":512,"sectors":[1,3,2,4]},"note":"preserve"})";
        const auto imagePath = temp.filePath("example.imd");
        QFile image(imagePath), sidecar(imagePath + ".mapping.json");
        QVERIFY(image.open(QIODevice::WriteOnly));
        QCOMPARE(image.write(imd), imd.size());
        image.close();
        QVERIFY(sidecar.open(QIODevice::WriteOnly));
        QCOMPARE(sidecar.write(legacy), legacy.size());
        sidecar.close();
        QFile definition(temp.filePath("legacy.FDF"));
        QVERIFY(definition.open(QIODevice::WriteOnly));
        definition.write("diskdef gui-imd\n seclen 20000\n tracks 4\n sectrk 4\n blocksize 1024\n"
                         " maxdir 32\n boottrk 1\n mystery 7\nend\n");
        definition.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"),
                      temp.filePath("definitions"));
        window.show();
        bool passed = false;
        QTimer::singleShot(0, &window, [&] {
            auto *editor = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(editor);
            const auto close = qScopeGuard([editor] { editor->done(QDialog::Rejected); });
            auto *records = editor->findChild<QComboBox *>("diskFormatRecords");
            QTRY_VERIFY_WITH_TIMEOUT(records->count() > 1, 15000);
            editor->findChild<QPushButton *>("diskFormatImport")->click();
            auto *chooser = editor->findChild<QFileDialog *>("diskFormatImportDialog");
            QVERIFY(chooser);
            // Deliver the selected path without relying on the platform file browser.
            emit chooser->fileSelected(definition.fileName());
            chooser->reject();
            QTRY_VERIFY(editor->findChild<QLabel *>("diskFormatDiagnostics")->text().contains("mystery"));
            QCOMPARE(editor->findChild<QSpinBox *>("diskFormatSectorSize")->value(), 20000);
            editor->findChild<QLineEdit *>("diskFormatCheckPath")->setText(imagePath);
            const QList<QPair<QString, int>> fields{{"SectorSize", 512}, {"Tracks", 4}, {"Sectors", 4},
                {"BlockSize", 1024}, {"Entries", 32}, {"BootCount", 1}};
            for (const auto &[field, value] : fields)
                editor->findChild<QSpinBox *>("diskFormat" + field)->setValue(value);
            auto *apply = editor->findChild<QPushButton *>("diskFormatUseMapping");
            QVERIFY(!apply->isEnabled());
            editor->findChild<QPushButton *>("diskFormatCheck")->click();
            QTRY_VERIFY(apply->isEnabled());
            QVERIFY(editor->findChild<QLabel *>("diskFormatCompatibility")->text().contains("sidecar RAW-slot mapping"));
            editor->findChild<QSpinBox *>("diskFormatSectorSize")->setValue(128);
            editor->findChild<QSpinBox *>("diskFormatTracks")->setValue(8);
            editor->findChild<QSpinBox *>("diskFormatSectors")->setValue(2);
            QVERIFY(apply->isEnabled());
            apply->click();
            for (const auto &[field, value] : fields)
                QCOMPARE(editor->findChild<QSpinBox *>("diskFormat" + field)->value(), value);
            auto *compatibility = editor->findChild<QLabel *>("diskFormatCompatibility");
            editor->findChild<QPushButton *>("diskFormatCheck")->click();
            QTRY_VERIFY(compatibility->text().contains("Weak match: empty directory"));
            QVERIFY(compatibility->text().contains("4 tracks, 4 sectors per track, 512 bytes per sector"));
            editor->findChild<QSpinBox *>("diskFormatTracks")->setValue(5);
            QVERIFY(!compatibility->text().contains("directory readable"));
            editor->findChild<QPushButton *>("diskFormatCheck")->click();
            QTRY_VERIFY(compatibility->text().contains("The sector mapping could not be verified"));
            QVERIFY(compatibility->text().contains("5 tracks"));
            QVERIFY(compatibility->text().contains("directory was not checked"));
            QVERIFY(!apply->isEnabled());
            editor->findChild<QSpinBox *>("diskFormatTracks")->setValue(4);

            bool previewed = false;
            QTimer previewTimer;
            connect(&previewTimer, &QTimer::timeout, editor, [&] {
                auto *preview = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
                if (!preview) return;
                previewed = preview->detailedText().contains("preserve");
                preview->button(QMessageBox::Cancel)->click();
            });
            previewTimer.start(10);
            editor->findChild<QPushButton *>("diskFormatPreviewMapping")->click();
            QTRY_VERIFY(previewed);
            passed = true;
        });
        auto *action = window.findChild<QAction *>("diskFormatEditorAction");
        QVERIFY(action);
        action->trigger();
        QVERIFY(passed);
        QVERIFY(sidecar.open(QIODevice::ReadOnly));
        QCOMPARE(sidecar.readAll(), legacy);
        QVERIFY(image.open(QIODevice::ReadOnly));
        QCOMPARE(image.readAll(), imd);
    }

    void compactToolbarAndImageInformation() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show();
        auto *information=window.findChild<QPushButton *>("imageInformation");
        auto *action=window.findChild<QAction *>("imageInformationAction");
        auto *name=window.findChild<QLabel *>("imageName");
        auto *cancel=window.findChild<QPushButton *>("cancelOperation");
        QVERIFY(information);QVERIFY(action);QVERIFY(name);QVERIFY(cancel);
        QVERIFY(!information->isEnabled());QVERIFY(!action->isEnabled());QVERIFY(cancel->isHidden());
        QVERIFY2(window.width()<=580,qPrintable(QString::number(window.minimumSizeHint().width())));
        QSignalSpy done(&window,&Window::completed);
        const auto source=root+"/fixtures/ibm3740-independent.raw";
        window.openImage(source,"ibm-3740","raw");
        QVERIFY(!information->isEnabled());QVERIFY(!cancel->isHidden());
        QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(information->isEnabled());QVERIFY(action->isEnabled());QVERIFY(cancel->isHidden());
        QCOMPARE(name->text(),QString("ibm3740-independent.raw"));QVERIFY(window.windowTitle().contains(name->text()));
        for(auto *label:window.findChildren<QLabel *>()) QVERIFY(!label->text().contains("SHA-256"));
        auto dialogText=[&](bool menu) {
            QString text;
            QTimer::singleShot(100,&window,[&]{
                if(auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                    if(auto *field=dialog->findChild<QTextEdit *>("imageInformationText")) text=field->toPlainText();
                    dialog->reject();
                }
            });
            if(menu) action->trigger();else information->click();
            return text;
        };
        auto details=dialogText(false);
        QVERIFY(details.contains(QFileInfo(source).absoluteFilePath()));QVERIFY(details.contains("ibm-3740"));
        QVERIFY(details.contains("Container: raw"));QVERIFY(details.contains("Files: 3"));
        QVERIFY(details.contains("Populated user areas: 3 of 16"));
        QFile original(source);QVERIFY(original.open(QIODevice::ReadOnly));const auto bytes=original.readAll();
        QVERIFY(details.contains(QString::fromLatin1(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex())));
        QVERIFY(details.contains("Read-only normalization: None."));
        QTemporaryDir temp;window.selectEntry(0);window.exportFile(temp.filePath("export.bin"));
        QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(!window.findChild<QLabel *>("selectionStatus")->text().contains("SHA-256"));
        details=dialogText(true);QVERIFY(details.contains("Last completed export"));
        QVERIFY(details.contains("110009dcee21620b166f3abfecb5eff7a873be729d1c2d53822e7acc5f34eb9b"));
        QFile trimmed(temp.filePath("trimmed.raw"));QVERIFY(trimmed.open(QIODevice::WriteOnly));trimmed.write(bytes.left(bytes.size()-128));trimmed.close();
        window.openImage(trimmed.fileName(),"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        details=dialogText(false);QVERIFY(details.contains("tail filled with E5"));QVERIFY(!details.contains("Last completed export"));
        QVERIFY(!window.findChild<QLabel *>("selectionStatus")->text().contains("tail"));
        window.openImage(root+"/fixtures/ibm3740-truncated.raw","ibm-3740","raw");
        QVERIFY(done.wait(15000));QVERIFY(!done.takeFirst()[0].toBool());
        QVERIFY(!information->isEnabled());QVERIFY(name->toolTip().isEmpty());
    }

    void physicalInspectorsShowRecordedNumberingWithoutChangingScanOrder() {
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        window.findChild<QAction *>("physicalCompareAction")->trigger();
        auto *dialog = window.findChild<QDialog *>("physicalComparison");
        QVERIFY(dialog);
        for (const auto &side : {QString("Left"), QString("Right")}) {
            QByteArray imd("IMD 1.18: numbered tracks\x1a");
            for (int c = 0; c < 4; ++c) {
                for (int h = 0; h < 2; ++h) {
                    const int recorded = side == "Left" ? c + h*4 : 2*c + h;
                    for (int value : {5, c, 128+h, 2, 0, 2, 1, recorded, recorded, 2, 65+c*2+h, 2, 97+c*2+h})
                        imd.append(char(value));
                }
            }
            QFile file(temp.filePath(side + ".imd"));
            QVERIFY(file.open(QIODevice::WriteOnly));
            QCOMPARE(file.write(imd), imd.size());
            file.close();
            dialog->findChild<QLineEdit *>("physical" + side)->setText(file.fileName());
        }
        dialog->findChild<QPushButton *>("physicalCompareRun")->click();
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QTableWidget *>("physicalComparisonRows")->rowCount() > 0, 15000);
        dialog->findChild<QTabBar *>("physicalComparisonPages")->setCurrentIndex(3);
        QTRY_COMPARE_WITH_TIMEOUT(dialog->findChildren<QLabel *>("physicalDiskNumbering").size(), 2, 15000);
        for (const auto &side : {QString("Left"), QString("Right")}) {
            auto *inspector = dialog->findChild<QWidget *>("physical" + side + "Pane");
            const QString type = side == "Left" ? "COLUMBIA" : "EVEN-ODD";
            QCOMPARE(inspector->findChild<QLabel *>("physicalDiskNumbering")->text(), type + " numbering");
            QVERIFY(inspector->findChild<QLabel *>("physicalDiskSource")->text().contains("16 sector headers"));
            auto *picker = inspector->findChild<QComboBox *>("physicalDiskTrack");
            QTRY_VERIFY(picker->isEnabled());
            picker->setCurrentIndex(3);
            auto *status = inspector->findChild<QLabel *>("physicalDiskByteStatus");
            QTRY_VERIFY(status->text().contains(side == "Left" ? "Recorded 5/1" : "Recorded 3/1"));
            QVERIFY(status->text().contains("Track 1/1"));
            QVERIFY(status->text().contains("scan position 1 · Recorded"));
            QVERIFY(status->text().contains("sector ID 2"));
            QTRY_VERIFY(inspector->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().contains("44 44"));
        }
        dialog->reject();
        window.findChild<QAction *>("investigateFormatAction")->trigger();
        auto *investigation = window.findChild<QDialog *>("formatInvestigation");
        QVERIFY(investigation);
        investigation->findChild<QLineEdit *>("investigationSource")->setText(temp.filePath("Left.imd"));
        investigation->findChild<QLineEdit *>("known-tracks")->setText("8");
        investigation->findChild<QPushButton *>("investigateRun")->click();
        auto *summary = investigation->findChild<QLabel *>("investigationSummary");
        QTRY_VERIFY_WITH_TIMEOUT(summary->text().contains("COLUMBIA numbering"), 15000);
        investigation->findChild<QTabBar *>("investigationPages")->setCurrentIndex(2);
        auto *tracks = investigation->findChild<QTableWidget *>("investigationRows");
        QTRY_COMPARE(tracks->rowCount(), 8);
        QCOMPARE(tracks->item(3, 0)->text(), QString("Track 1/1"));
        QCOMPARE(tracks->item(3, 1)->text(), QString("2 recorded sectors · recorded as 5/1"));
        QVERIFY(!investigation->findChild<QPushButton *>("reviewInvestigationHypothesis")->isEnabled());
    }

    void mixedDirectoryJumpUsesRecordedScanPosition() {
        QTemporaryDir temp;
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile fixture(root + "/fixtures/ibm3740-independent.raw");
        QVERIFY(fixture.open(QIODevice::ReadOnly));
        const auto raw = fixture.readAll();
        QByteArray imd("IMD 1.18: mixed boot in reverse order\x1a");
        for (int c = 76; c >= 0; --c) {
            const int size = c < 2 ? 256 : 128, count = 3328 / size;
            for (int value : {c < 2 ? 2 : 5, c, 0, count, c < 2 ? 1 : 0}) imd.append(char(value));
            for (int id = count; id > 0; --id) imd.append(char(id));
            for (int id = count; id > 0; --id)
                imd.append(char(1)).append(raw.mid(c * 3328 + (id - 1) * size, size));
        }
        QFile file(temp.filePath("mixed.imd"));
        QVERIFY(file.open(QIODevice::WriteOnly));
        QCOMPARE(file.write(imd), imd.size());
        file.close();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(file.fileName(), "ibm-3740", "imd");
        QVERIFY(done.wait(15000));
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError()));
        window.findChild<QAction *>("physicalDiskInspectorAction")->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<QPushButton *>("physicalDiskDirectory"), 15000);
        auto *jump = window.findChild<QPushButton *>("physicalDiskDirectory");
        QVERIFY(jump->isVisible());
        QVERIFY(!window.findChild<QCheckBox *>("physicalDiskMetadataToggle")->isChecked());
        QCOMPARE(window.findChild<QLabel *>("physicalDiskDirectoryLocation")->text(),
                 QString("Directory · 2/0 · ID 1 · view byte 6,656"));
        auto *picker = window.findChild<QComboBox *>("physicalDiskTrack");
        auto *sectors = window.findChild<QTableWidget *>("physicalDiskSectors");
        auto *bytes = window.findChild<QPlainTextEdit *>("physicalDiskBytes");
        jump->click();
        QTRY_COMPARE(picker->currentIndex(), 74);
        QTRY_COMPARE(sectors->currentRow(), 25);
        QCOMPARE(sectors->item(25, 1)->text(), QString("1"));
        QTRY_VERIFY(bytes->toPlainText().contains(QString::fromLatin1(raw.mid(6656, 16).toHex(' '))));
        sectors->setCurrentCell(0, 0);
        jump->click();
        jump->click();
        QTRY_COMPARE(sectors->currentRow(), 25);
        QTRY_VERIFY(bytes->toPlainText().contains(QString::fromLatin1(raw.mid(6656, 16).toHex(' '))));
        auto *region = window.findChild<QLabel *>("physicalSectorRegion");
        auto *inspect = window.findChild<QPushButton *>("physicalInspectBlock");
        QVERIFY(region && inspect && inspect->isEnabled());
        QVERIFY(region->text().contains("Directory slots 0–3"));
        picker->setCurrentIndex(76);
        QTRY_VERIFY(region->text().contains("Retained boot prefix"));
        QVERIFY(!inspect->isEnabled());
        picker->setCurrentIndex(74);
        QTRY_VERIFY(picker->isEnabled());
        // The first sector of block 3 is sector ID 16 in a reverse scan.
        sectors->setCurrentCell(10, 0);
        QTRY_VERIFY(region->text().contains("block 3 + 0 bytes"));
        inspect->click();
        QTRY_VERIFY(window.findChild<QDialog *>("filesystemStructureInspector"));
        auto *fs = window.findChild<QDialog *>("filesystemStructureInspector");
        auto *allocation = fs->findChild<AllocationMap *>("filesystemAllocationMap");
        QTRY_COMPARE_WITH_TIMEOUT(allocation->selectedBlock(), 3, 15000);
        auto *back = fs->findChild<QPushButton *>("filesystemGoToPhysicalSectors");
        QVERIFY(back && back->isEnabled());
        back->click();
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<QComboBox *>("physicalBlockSectors"), 15000);
        auto *ordered = window.findChild<QComboBox *>("physicalBlockSectors");
        QCOMPARE(ordered->count(), 8);
        auto *linked = ordered->window()->findChild<QLabel *>("physicalSectorRegion");
        QTRY_VERIFY(linked->text().contains("block 3 + 0 bytes"));
        QVERIFY(ordered->itemText(2).contains("3/0 · ID 1"));
        emit ordered->activated(2);
        QTRY_VERIFY(linked->text().contains("block 3 + 256 bytes"));
        QCOMPARE(ordered->currentIndex(), 2);
        auto *linkedBytes = ordered->window()->findChild<QPlainTextEdit *>("physicalDiskBytes");
        QVERIFY(linkedBytes->toPlainText().contains(QString::fromLatin1(raw.mid(3*3328, 16).toHex(' '))));
        QVERIFY(file.open(QIODevice::ReadOnly));
        QCOMPARE(file.readAll(), imd);
    }

    void mixedDensityPreservesFirstTrackInBothInspectors() {
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        window.findChild<QAction *>("physicalCompareAction")->trigger();
        auto *dialog = window.findChild<QDialog *>("physicalComparison");
        QVERIFY(dialog);
        for (const auto &side : {QString("Left"), QString("Right")}) {
            QByteArray imd("IMD 1.18: density only\x1a");
            for (int c = 0; c < 4; ++c) {
                const int mode = c == 0 && side == "Left" ? 2 : 5;
                for (int value : {mode, c, 0, 2, 0, 2, 1, 2, 65+c, 2, 97+c})
                    imd.append(char(value));
            }
            QFile file(temp.filePath(side + ".imd"));
            QVERIFY(file.open(QIODevice::WriteOnly));
            QCOMPARE(file.write(imd), imd.size());
            file.close();
            dialog->findChild<QLineEdit *>("physical" + side)->setText(file.fileName());
        }
        dialog->findChild<QPushButton *>("physicalCompareRun")->click();
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QTableWidget *>("physicalComparisonRows")->rowCount() > 0, 15000);
        dialog->findChild<QTabBar *>("physicalComparisonPages")->setCurrentIndex(3);
        auto *inspector = dialog->findChild<QWidget *>("physicalLeftPane");
        QTRY_VERIFY_WITH_TIMEOUT(inspector->findChild<QLabel *>("physicalDiskDensity"), 15000);
        QVERIFY(!inspector->findChild<QPushButton *>("physicalDiskDirectory"));
        QVERIFY(inspector->findChild<QLabel *>("physicalDiskSource")->text().contains("256 bytes"));
        QTRY_VERIFY(inspector->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().contains("41 41"));
        auto *control = dialog->findChild<QWidget *>("physicalRightPane");
        QTRY_VERIFY(control->findChild<QLabel *>("physicalDiskSource"));
        // The right pane can still be reading its sector after the left is ready.
        // Finish both requests before starting another operation on this window.
        QTRY_VERIFY(control->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().contains("41 41"));
        QVERIFY(!control->findChild<QLabel *>("physicalDiskDensity"));
        dialog->reject();
        window.findChild<QAction *>("investigateFormatAction")->trigger();
        auto *investigation = window.findChild<QDialog *>("formatInvestigation");
        QVERIFY(investigation);
        investigation->findChild<QLineEdit *>("investigationSource")->setText(temp.filePath("Left.imd"));
        investigation->findChild<QLineEdit *>("known-tracks")->setText("4");
        // This tiny fixture exercises the density observation. Constrain the
        // filesystem search to one trial, especially on emulated targets.
        investigation->findChild<QLineEdit *>("known-block_size")->setText("1024");
        investigation->findChild<QLineEdit *>("known-directory_entries")->setText("16");
        investigation->findChild<QLineEdit *>("known-boot_sectors")->setText("0");
        investigation->findChild<QLineEdit *>("known-skew")->setText("0");
        investigation->findChild<QPushButton *>("investigateRun")->click();
        auto *summary = investigation->findChild<QLabel *>("investigationSummary");
        QTRY_VERIFY_WITH_TIMEOUT(summary->text().contains("22DISK SKIP is a hypothesis"), 15000);
    }

    void physicalComparisonShowsDmkAndPartialJv3() {
        QTemporaryDir temp;
        auto dmk = protectedDmkFixture();
        dmk[18] = 1; // pointer into the table, alongside the real ID 129
        const auto jv3 = QByteArray::fromHex("008161").leftJustified(8704, char(0xff)) + "XYZ";
        const auto a = temp.filePath("A.DMK"), b = temp.filePath("B.jv3");
        for (auto pair : {qMakePair(a, dmk), qMakePair(b, jv3)}) {
            QFile file(pair.first);
            QVERIFY(file.open(QIODevice::WriteOnly));
            QCOMPARE(file.write(pair.second), pair.second.size());
        }
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));
        window.show();
        window.findChild<QAction *>("physicalCompareAction")->trigger();
        auto *dialog = window.findChild<QDialog *>("physicalComparison");
        QVERIFY(dialog);
        QVERIFY(dialog->findChild<QLabel *>("physicalComparisonSummary")->text().contains("DMK or JV3"));
        dialog->findChild<QLineEdit *>("physicalLeft")->setText(a);
        dialog->findChild<QLineEdit *>("physicalRight")->setText(b);
        dialog->findChild<QPushButton *>("physicalCompareRun")->click();
        auto *rows = dialog->findChild<QTableWidget *>("physicalComparisonRows");
        QTRY_COMPARE_WITH_TIMEOUT(rows->rowCount(), 4, 15000);
        QCOMPARE(rows->item(1,2)->text(), QString("—/—/—"));
        QCOMPARE(rows->item(2,2)->text(), QString("0/0/129"));
        QCOMPARE(rows->item(2,4)->text(), QString("Partial · 3 bytes"));
        rows->selectRow(2);
        auto *pages = dialog->findChild<QTabBar *>("physicalComparisonPages");
        pages->setCurrentIndex(2);
        auto *left = dialog->findChild<QPlainTextEdit *>("physicalLeftBytes");
        auto *right = dialog->findChild<QPlainTextEdit *>("physicalRightBytes");
        QTRY_VERIFY_WITH_TIMEOUT(left->toPlainText().contains("44 44"), 15000);
        QTRY_VERIFY_WITH_TIMEOUT(right->toPlainText().contains("58 59 5a"), 15000);
        QVERIFY(right->toPlainText().contains("Partial payload"));
        QVERIFY(left->extraSelections().isEmpty());
        QVERIFY(dialog->findChild<QComboBox *>("physicalLeftObservation")->currentText().contains("Track offset"));
        QVERIFY(dialog->findChild<QComboBox *>("physicalRightObservation")->currentText().contains("Descriptor"));
        pages->setCurrentIndex(3);
        QTRY_COMPARE_WITH_TIMEOUT(dialog->findChildren<QTableWidget *>("physicalDiskSectors").size(), 2, 15000);
        auto tables = dialog->findChildren<QTableWidget *>("physicalDiskSectors");
        QTRY_COMPARE_WITH_TIMEOUT(tables[0]->rowCount()+tables[1]->rowCount(), 3, 15000);
        QVERIFY(tables[0]->horizontalHeaderItem(0)->text() != tables[1]->horizontalHeaderItem(0)->text());
    }
    void physicalComparisonReadsOriginalCaptureEvidence() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();
        QSignalSpy done(&window,&Window::completed);window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QByteArray left("IMD 1.18: synthetic GUI fixture\x1a");left+=QByteArray::fromHex("05000001000102410501000100020242");auto right=left;right[right.size()-1]='Z';
        const auto a=temp.filePath("left.IMD"),b=temp.filePath("right.IMD");for(auto pair:{qMakePair(a,left),qMakePair(b,right)}){QFile f(pair.first);QVERIFY(f.open(QIODevice::WriteOnly));f.write(pair.second);}
        auto *action=window.findChild<QAction *>("physicalCompareAction");QVERIFY(action);action->trigger();
        auto *dialog=window.findChild<QDialog *>("physicalComparison");QVERIFY(dialog);
        dialog->findChild<QLineEdit *>("physicalLeft")->setText(a);dialog->findChild<QLineEdit *>("physicalRight")->setText(b);
        auto *pages=dialog->findChild<QTabBar *>("physicalComparisonPages");QVERIFY(pages);QCOMPARE(pages->count(),4);
        pages->setCurrentIndex(1);
        dialog->findChild<QPushButton *>("physicalCompareRun")->click();auto *rows=dialog->findChild<QTableWidget *>("physicalComparisonRows");
        QTRY_COMPARE_WITH_TIMEOUT(rows->rowCount(),4,15000);QCOMPARE(rows->item(3,5)->text(),QString("Different evidence"));rows->selectRow(3);
        QVERIFY(dialog->findChild<QLineEdit *>("physicalLeft")->isHidden());
        QCOMPARE(dialog->findChild<QLabel *>("physicalCaptureAFilename")->text(),QString("left.IMD"));
        QVERIFY(dialog->findChild<QLabel *>("physicalCaptureAFilename")->font().bold());
        QVERIFY(!dialog->findChild<QLabel *>("physicalCaptureAHeading")->font().bold());
        QVERIFY(dialog->findChild<QPlainTextEdit *>("physicalComparisonDetails")->isHidden());
        QVERIFY(dialog->findChild<QLabel *>("physicalComparisonExplanation")->toolTip().contains("which copy is correct"));
        pages->setCurrentIndex(2);
        auto *leftBytes=dialog->findChild<QPlainTextEdit *>("physicalLeftBytes");
        auto *rightBytes=dialog->findChild<QPlainTextEdit *>("physicalRightBytes");QVERIFY(leftBytes && rightBytes);
        QTRY_VERIFY_WITH_TIMEOUT(leftBytes->toPlainText().contains("42"),15000);
        QTRY_VERIFY_WITH_TIMEOUT(rightBytes->toPlainText().contains("5a"),15000);
        QCOMPARE(leftBytes->extraSelections().size(),128);QCOMPARE(rightBytes->extraSelections().size(),128);
        QCOMPARE(leftBytes->extraSelections().first().cursor.selectedText(),QString("42"));
        auto *fit=dialog->findChild<QCheckBox *>("physicalFitBytes");QVERIFY(fit && fit->isChecked());
        QTRY_COMPARE(leftBytes->font(),rightBytes->font());
        const auto originalBytes=leftBytes->toPlainText();
        dialog->resize(1600,950);QCoreApplication::processEvents();QCoreApplication::processEvents();
        const auto largerSize=leftBytes->font().pointSizeF();
        dialog->resize(1000,700);QCoreApplication::processEvents();QCoreApplication::processEvents();
        QTRY_VERIFY(leftBytes->font().pointSizeF()<largerSize);
        QVERIFY(leftBytes->font().pointSizeF()>=9);QCOMPARE(leftBytes->font(),rightBytes->font());
        QCOMPARE(leftBytes->toPlainText(),originalBytes);
        fit->setChecked(false);QTRY_COMPARE(leftBytes->font(),QFontDatabase::systemFont(QFontDatabase::FixedFont));
        fit->setChecked(true);QCoreApplication::processEvents();QCoreApplication::processEvents();
        if(!qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE").isEmpty())QVERIFY(dialog->grab().save(qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE")+"-bytes.png"));
        QVERIFY(dialog->findChildren<QDialog *>("physicalObservationInspector").isEmpty());
        QVERIFY(leftBytes->mapToGlobal(QPoint()).x()<rightBytes->mapToGlobal(QPoint()).x());
        dialog->resize(1100,700);
        pages->setCurrentIndex(3);
        pages->setCurrentIndex(2); // Inventories can finish loading while their page is hidden.
        QTRY_COMPARE_WITH_TIMEOUT(dialog->findChildren<QDialog *>("physicalDiskInspector").size(),2,15000);
        auto *leftFull=dialog->findChild<QWidget *>("physicalLeftPane")->findChild<QDialog *>("physicalDiskInspector");
        auto *rightFull=dialog->findChild<QWidget *>("physicalRightPane")->findChild<QDialog *>("physicalDiskInspector");QVERIFY(leftFull && rightFull);
        QVERIFY(!leftFull->isWindow());QVERIFY(!rightFull->isWindow());
        for(auto *full:{leftFull,rightFull}){
            QVERIFY(full->findChild<QWidget *>("physicalDiskMetadata")->isHidden());
            QVERIFY(full->findChild<QTableWidget *>("physicalDiskSectors")->height()>=75);
        }
        for(auto *full:{leftFull,rightFull}){
            QTRY_COMPARE_WITH_TIMEOUT(full->findChild<QTableWidget *>("physicalDiskSectors")->rowCount(),1,15000);
            QCOMPARE(full->findChild<QComboBox *>("physicalDiskTrack")->currentIndex(),1);
            QCOMPARE(full->findChild<QTableWidget *>("physicalDiskSectors")->selectionModel()->selectedRows().size(),1);
        }
        pages->setCurrentIndex(3);
        QVERIFY(leftFull->findChild<QLabel *>("physicalDiskSource")->text().contains("left.IMD"));
        QVERIFY(rightFull->findChild<QLabel *>("physicalDiskSource")->text().contains("right.IMD"));
        if(!qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE").isEmpty())QVERIFY(dialog->grab().save(qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE")+"-disk.png"));
        leftFull->findChild<QPushButton *>("viewSectorHex")->click();
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QWidget *>("physicalLeftPane")->findChild<QPlainTextEdit *>(),15000);
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QWidget *>("physicalLeftPane")->findChild<QPlainTextEdit *>()->toPlainText().contains("42"),15000);
        // Switching pages preserves the existing byte panes and browsed source inventory.
        auto *metadata=leftFull->findChild<QCheckBox *>("physicalDiskMetadataToggle");metadata->setChecked(true);
        pages->setCurrentIndex(2);
        QCOMPARE(dialog->findChild<QPlainTextEdit *>("physicalLeftBytes"),leftBytes);
        QCOMPARE(leftBytes->toPlainText(),originalBytes);
        pages->setCurrentIndex(3);
        QCOMPARE(dialog->findChild<QWidget *>("physicalLeftPane")->findChild<QDialog *>("physicalDiskInspector"),leftFull);
        QVERIFY(metadata->isChecked());metadata->setChecked(false);
        pages->setCurrentIndex(2);dialog->raise();dialog->activateWindow();leftBytes->setFocus();
        QTRY_VERIFY(dialog->isActiveWindow());
#ifdef Q_OS_MACOS
        const auto pageModifier=Qt::MetaModifier;
#else
        const auto pageModifier=Qt::ControlModifier;
#endif
        QTest::keyClick(leftBytes,Qt::Key_Right,pageModifier);QTRY_COMPARE(pages->currentIndex(),3);
        QTest::keyClick(dialog,Qt::Key_Left,pageModifier);QTRY_COMPARE(pages->currentIndex(),2);
        pages->setCurrentIndex(0);QTRY_COMPARE_WITH_TIMEOUT(rows->rowCount(),1,15000);
        QCOMPARE(rows->item(0,5)->text(),QString("Different evidence"));QVERIFY(rows->isColumnHidden(3));
        if(!qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE").isEmpty())QVERIFY(dialog->grab().save(qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE")+"-differences.png"));
        pages->setCurrentIndex(1);QTRY_COMPARE_WITH_TIMEOUT(rows->rowCount(),4,15000);
        QVERIFY(!rows->isColumnHidden(3));QCOMPARE(rows->currentRow(),3);
        if(!qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE").isEmpty())QVERIFY(dialog->grab().save(qEnvironmentVariable("CPMWB_COMPARISON_CAPTURE")+"-evidence.png"));
        rows->selectRow(1);pages->setCurrentIndex(2);
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QPlainTextEdit *>("physicalRightBytes")->toPlainText().contains("41"),15000);
        QCOMPARE(dialog->findChild<QPlainTextEdit *>("physicalLeftBytes")->extraSelections().size(),0);
        // Table arrow navigation changes the row without changing pages.
        pages->setCurrentIndex(1);rows->setFocus();QTest::keyClick(rows,Qt::Key_Down);
        QCOMPARE(pages->currentIndex(),1);
        pages->setCurrentIndex(3);dialog->findChild<QPushButton *>("physicalNextPage")->click();QTRY_COMPARE(pages->currentIndex(),0);
        QTRY_VERIFY(pages->isEnabled());dialog->findChild<QPushButton *>("physicalPreviousPage")->click();QTRY_COMPARE(pages->currentIndex(),3);
        QFile unchanged(a);QVERIFY(unchanged.open(QIODevice::ReadOnly));QCOMPARE(unchanged.readAll(),left);QCOMPARE(window.entryCount(),1);
        QFile unchangedRight(b);QVERIFY(unchangedRight.open(QIODevice::ReadOnly));QCOMPARE(unchangedRight.readAll(),right);QVERIFY(!window.windowTitle().endsWith('*'));
    }

    void physicalComparisonPagesPreserveIndependentObservations() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();
        // Two duplicate observations with large payloads: selecting one must never pair the other side implicitly.
        QByteArray bytes("IMD 1.18: page-state fixture\x1a");bytes+=QByteArray::fromHex("0500000205010102410242");
        const auto a=temp.filePath("A.IMD"),b=temp.filePath("B.IMD");
        for(const auto &name:{a,b}){QFile file(name);QVERIFY(file.open(QIODevice::WriteOnly));file.write(bytes);}
        window.findChild<QAction *>("physicalCompareAction")->trigger();
        auto *dialog=window.findChild<QDialog *>("physicalComparison");QVERIFY(dialog);
        dialog->findChild<QLineEdit *>("physicalLeft")->setText(a);dialog->findChild<QLineEdit *>("physicalRight")->setText(b);
        auto *pages=dialog->findChild<QTabBar *>("physicalComparisonPages");
        dialog->findChild<QPushButton *>("physicalCompareRun")->click();
        auto *rows=dialog->findChild<QTableWidget *>("physicalComparisonRows");QTRY_COMPARE_WITH_TIMEOUT(rows->rowCount(),1,15000);
        pages->setCurrentIndex(2);
        auto *aPicker=dialog->findChild<QComboBox *>("physicalLeftObservation");auto *bPicker=dialog->findChild<QComboBox *>("physicalRightObservation");
        QCOMPARE(aPicker->count(),2);QCOMPARE(bPicker->count(),2);
        auto *aBytes=dialog->findChild<QPlainTextEdit *>("physicalLeftBytes");auto *bBytes=dialog->findChild<QPlainTextEdit *>("physicalRightBytes");
        QTRY_VERIFY_WITH_TIMEOUT(aBytes->toPlainText().contains("41 41"),15000);QTRY_VERIFY_WITH_TIMEOUT(bBytes->toPlainText().contains("41 41"),15000);
        aPicker->setCurrentIndex(1);QTRY_VERIFY_WITH_TIMEOUT(aBytes->toPlainText().contains("42 42"),15000);
        QCOMPARE(bPicker->currentIndex(),0);QVERIFY(bBytes->toPlainText().contains("41 41"));
        QCOMPARE(aBytes->extraSelections().size(),4096);QCOMPARE(bBytes->extraSelections().size(),4096);
        auto *fit=dialog->findChild<QCheckBox *>("physicalFitBytes");fit->setChecked(false);
        QTRY_VERIFY(aBytes->verticalScrollBar()->maximum()>20);
        aBytes->verticalScrollBar()->setValue(10);QTRY_COMPARE(bBytes->verticalScrollBar()->value(),10);
        auto *link=dialog->findChild<QCheckBox *>("physicalLinkScrolling");link->setChecked(false);
        bBytes->verticalScrollBar()->setValue(0);aBytes->verticalScrollBar()->setValue(15);QCOMPARE(bBytes->verticalScrollBar()->value(),0);
        pages->setCurrentIndex(0);pages->setCurrentIndex(2);
        QCOMPARE(dialog->findChild<QPlainTextEdit *>("physicalLeftBytes"),aBytes);
        QCOMPARE(aPicker->currentIndex(),1);QVERIFY(!fit->isChecked());QVERIFY(!link->isChecked());
        QCOMPARE(aBytes->verticalScrollBar()->value(),15);QCOMPARE(bBytes->verticalScrollBar()->value(),0);
        // A new source invalidates both cached pages and does not retain stale bytes or export state.
        QPointer<QPlainTextEdit> oldBytes=aBytes;
        dialog->findChild<QLineEdit *>("physicalRight")->setText(a);
        QVERIFY(oldBytes.isNull());QCOMPARE(rows->rowCount(),0);QVERIFY(!dialog->findChild<QPushButton *>("physicalCompareBytes")->isEnabled());
        for(const auto &name:{a,b}){QFile file(name);QVERIFY(file.open(QIODevice::ReadOnly));QCOMPARE(file.readAll(),bytes);}
    }

    void milestoneInvestigationExplainsReadOnlyHead() {
        const auto directory = qEnvironmentVariable("CPMWB_MILESTONE_DIR");
        if (directory.isEmpty()) QSKIP("External Milestone fixture not configured");
        QTemporaryDir temporary;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temporary.filePath("settings.ini"));
        window.show();
        window.inspectImage(directory + "/MILST-1.IMD");
        QTRY_COMPARE_WITH_TIMEOUT(window.entryCount(), 2, 20000);
        QVERIFY(window.windowTitle().contains("read-only"));
        window.findChild<QAction *>("investigateFormatAction")->trigger();
        auto *dialog = window.findChild<QDialog *>("formatInvestigation");
        QVERIFY(dialog);
        dialog->findChild<QPushButton *>("investigateRun")->click();
        auto *rows = dialog->findChild<QTableWidget *>("investigationRows");
        QTRY_VERIFY_WITH_TIMEOUT(rows->rowCount() > 0, 30000);
        int found = -1;
        for (int row = 0; row < rows->rowCount(); ++row)
            if (rows->item(row, 0)->text() == "osb1sssd") found = row;
        QVERIFY(found >= 0);
        rows->selectRow(found);
        const auto text = dialog->findChild<QLabel *>("investigationExplanation")->text();
        QVERIFY(text.contains("Read-only filesystem view of recorded side 0"));
        QVERIFY(text.contains("Other recorded sides: 1"));
        dialog->reject();
    }

    void investigationComparesFilesAcrossSideOrders_data() {
        QTest::addColumn<bool>("numbered");
        QTest::addColumn<bool>("complemented");
        QTest::addColumn<bool>("mixed");
        QTest::addColumn<bool>("conflictingBoot");
        QTest::newRow("ordinary") << false << false << false << false;
        QTest::newRow("columbia") << true << false << false << false;
        QTest::newRow("columbia-complemented") << true << true << false << false;
        QTest::newRow("skip") << false << false << true << false;
        QTest::newRow("skip-conflict") << false << false << true << true;
    }

    void investigationComparesFilesAcrossSideOrders() {
        QFETCH(bool, numbered);
        QFETCH(bool, complemented);
        QFETCH(bool, mixed);
        QFETCH(bool, conflictingBoot);
#ifdef Q_OS_WIN
        // The test selects and dismisses the chooser while the Windows
        // native picker could still be starting on its own thread.
        const bool nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
        const auto restoreDialogs = qScopeGuard([nativeDisabled] {
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
        });
#endif
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QByteArray imd("IMD 1.18: side comparison\x1a");
        for (int c = 0; c < 4; ++c) {
            for (int h = 0; h < 2; ++h) {
                if (mixed && c == 0 && h == 0) {
                    // Four 128-byte FM sectors, half the size of an MFM track.
                    imd.append(QByteArray::fromHex("0200000400010203040246024602460246"));
                    continue;
                }
                for (int value : {5, c, numbered ? h | 0x80 : h, 8, 0, 1, 2, 3, 4, 5, 6, 7, 8})
                    imd.append(char(value));
                if (numbered)
                    imd.append(QByteArray(8, char(c + 4*h)));
                QByteArray track(1024, h ? char('A'+c) : char(0xe5));
                if (c == 2 && h == 0) {
                    QByteArray entry(32, '\0');
                    entry.replace(1, 11, "TEST    BIN");
                    entry[15] = 1;
                    entry[16] = 2; // First logical block on side 1.
                    track.replace(0, 32, entry);
                }
                if (complemented)
                    for (char &ch : track)
                        ch = char(~static_cast<unsigned char>(ch));
                for (int i = 0; i < 8; ++i)
                    imd.append(char(1)).append(track.mid(i*128, 128));
            }
        }
        QFile file(temp.filePath("orders.imd"));
        QVERIFY(file.open(QIODevice::WriteOnly));
        QCOMPARE(file.write(imd), imd.size());
        file.close();
        window.findChild<QAction *>("investigateFormatAction")->trigger();
        auto *dialog = window.findChild<QDialog *>("formatInvestigation");
        QVERIFY(dialog);
        auto *button = dialog->findChild<QPushButton *>("compareInvestigationOrders");
        QVERIFY(button && button->isHidden());
        dialog->findChild<QLineEdit *>("investigationSource")->setText(file.fileName());
        const QMap<QString,int> known{{"sector_size",128},{"tracks",8},{"sectors_per_track",8},
                                      {"block_size",1024},{"directory_entries",32},{"boot_sectors",16},{"skew",1}};
        for (auto it=known.begin(); it!=known.end(); ++it)
            dialog->findChild<QLineEdit *>("known-"+it.key())->setText(QString::number(it.value()));
        dialog->findChild<QPushButton *>("investigateRun")->click();
        if (numbered) {
            auto *summary = dialog->findChild<QLabel *>("investigationSummary");
            QTRY_VERIFY_WITH_TIMEOUT(summary->text().contains("COLUMBIA numbering"), 15000);
            auto *tabs = dialog->findChild<QTabBar *>("investigationPages");
            QTRY_VERIFY(tabs->isEnabled());
            tabs->setCurrentIndex(1);
        }
        QTRY_VERIFY_WITH_TIMEOUT(button->isVisible() && button->isEnabled(), 15000);
        auto *invert = dialog->findChild<QCheckBox *>("complementInvestigationOrders");
        QVERIFY(invert && !invert->isChecked());
        QCOMPARE(invert->isVisible(), numbered);
        if (complemented)
            invert->click();
        if (numbered) {
            QVERIFY(!dialog->findChild<QPushButton *>("reviewInvestigationHypothesis")->isEnabled());
            QVERIFY(dialog->findChild<QLabel *>("investigationExplanation")->text().contains("COLUMBIA"));
        }
        button->click();
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QTableWidget *>("orderComparisonFiles"), 15000);
        auto *table = dialog->findChild<QTableWidget *>("orderComparisonFiles");
        QCOMPARE(table->rowCount(), mixed ? 2 : 1);
        QCOMPARE(table->item(0, 0)->text(), QString("00 / TEST.BIN"));
        QCOMPARE(table->item(0, 1)->text(), QString("Bytes differ"));
        if (mixed) {
            QVERIFY(table->horizontalHeaderItem(2)->text().contains("Directory at 1/0"));
            for (int col : {3, 4})
                QVERIFY(table->horizontalHeaderItem(col)->text().contains("Directory at 2/0"));
        }
        for (int col : {3, 4}) {
            const auto hash = QCryptographicHash::hash(QByteArray(128, col == 3 ? 'A' : 'D'),
                                                       QCryptographicHash::Sha256).toHex();
            QVERIFY(table->item(0, col)->toolTip().contains(QString::fromLatin1(hash)));
            table->setCurrentCell(0, col);
            QCOMPARE(dialog->findChild<QLineEdit *>("comparisonHash")->text(), QString::fromLatin1(hash));
        }
        auto *check = dialog->findChild<QPushButton *>("orderReferenceCheck");
        auto *status = dialog->findChild<QLabel *>("orderReferenceStatus");
        auto *overview = dialog->findChild<QLabel *>("orderReferenceOverview");
        QVERIFY(overview);
        const auto initialOverview = overview->text();
        QVERIFY(check && check->isEnabled() && status);
        check->click();
        auto *cancelled = dialog->findChild<QFileDialog *>("orderReferenceChooser");
        QVERIFY(cancelled);
        cancelled->reject();
        QTRY_VERIFY(!dialog->findChild<QFileDialog *>("orderReferenceChooser"));
        QVERIFY(check->isEnabled());
        check->click();
        auto *invalid = dialog->findChild<QFileDialog *>("orderReferenceChooser");
        QVERIFY(invalid);
        emit invalid->fileSelected(file.fileName());
        invalid->reject();
        QTRY_VERIFY_WITH_TIMEOUT(check->isEnabled(), 15000);
        QVERIFY2(status->text().contains("separate from the disk image"), qPrintable(status->text()));
        QCOMPARE(overview->text(), initialOverview);
        QVERIFY(table->isEnabled());
        auto compare = [&](const QByteArray &data) {
            QFile reference(temp.filePath("known copy.bin"));
            QVERIFY(reference.open(QIODevice::WriteOnly));
            QCOMPARE(reference.write(data), data.size());
            reference.close();
            check->click();
            auto *picker = dialog->findChild<QFileDialog *>("orderReferenceChooser");
            QVERIFY(picker);
            emit picker->fileSelected(reference.fileName());
            picker->reject();
            QTRY_VERIFY_WITH_TIMEOUT(check->isEnabled(), 15000);
            QVERIFY2(status->text().contains("Reference "), qPrintable(status->text()));
        };
        compare(QByteArray(128, 'D'));
        QVERIFY(status->text().contains("OUTOUT differs"));
        QVERIFY(status->text().contains("OUTBACK matches"));
        QVERIFY2(overview->text().endsWith("OUTBACK."), qPrintable(overview->text()));
        const auto fileStatus = status->text();
        if (mixed) {
            QCOMPARE(table->item(1, 0)->text(), QString("Boot region"));
            QCOMPARE(table->item(1, 1)->text(), QString("Bytes differ"));
            table->setCurrentCell(1, 2);
            QVERIFY(!status->text().contains("OUTBACK matches"));
            const auto boot = QByteArray(512, 'F') + QByteArray(1024, conflictingBoot ? 'A' : char(0xe5));
            compare(boot);
            if (conflictingBoot) {
                QVERIFY(status->text().contains("ALT matches"));
                QVERIFY2(overview->text().contains("No order matches them all"), qPrintable(overview->text()));
            } else {
                QVERIFY(status->text().contains("ALT differs"));
                QVERIFY(status->text().contains("OUTOUT matches"));
                QVERIFY(status->text().contains("OUTBACK matches"));
                QCOMPARE(overview->text(), QString("All 2 checks match OUTBACK."));
            }
            table->setCurrentCell(0, 3);
            QCOMPARE(status->text(), fileStatus);
        }
        compare(QByteArray(128, 'A'));
        QVERIFY(status->text().contains("OUTOUT matches"));
        QVERIFY2(overview->text().contains("Conflicting copies for 00 / TEST.BIN"), qPrintable(overview->text()));
        const auto conflict = overview->text();
        dialog->findChild<QDialog *>("investigationOrderComparison")->reject();
        QTRY_VERIFY(!dialog->findChild<QDialog *>("investigationOrderComparison"));
        button->click();
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QLabel *>("orderReferenceOverview"), 15000);
        QCOMPARE(dialog->findChild<QLabel *>("orderReferenceOverview")->text(), conflict);
        dialog->findChild<QDialog *>("investigationOrderComparison")->reject();
        dialog->findChild<QTabBar *>("investigationPages")->setCurrentIndex(2);
        QTRY_VERIFY(button->isHidden());
        QVERIFY(invert->isHidden() && !invert->isChecked());
        QVERIFY(file.open(QIODevice::ReadOnly));
        QCOMPARE(file.readAll(), imd);
    }

    void guidedInvestigationKeepsCandidatesAsHypotheses() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();
        QSignalSpy done(&window,&Window::completed);window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *action=window.findChild<QAction *>("investigateFormatAction");QVERIFY(action);action->trigger();auto *dialog=window.findChild<QDialog *>("formatInvestigation");QVERIFY(dialog);
        QVERIFY(!dialog->findChild<QLineEdit *>("investigationSource")->text().isEmpty());
        auto *knownPanel=dialog->findChild<QWidget *>("investigationKnownPanel");QVERIFY(knownPanel && knownPanel->isHidden());
        auto *knownToggle=dialog->findChild<QCheckBox *>("investigationKnownToggle");QVERIFY(knownToggle);knownToggle->setChecked(true);QVERIFY(!knownPanel->isHidden());
        auto *technical=dialog->findChild<QCheckBox *>("showTechnicalEvidence");QVERIFY(technical && !technical->isChecked());QVERIFY(dialog->findChild<QPlainTextEdit *>()->isHidden());
        dialog->findChild<QLineEdit *>("investigationSource")->setText(root+"/fixtures/ibm3740-independent.raw");
        QMap<QString,int> known{{"sector_size",128},{"tracks",77},{"sectors_per_track",26},{"block_size",1024},{"directory_entries",64},{"boot_sectors",52},{"skew",6}};
        for(auto it=known.begin();it!=known.end();++it)dialog->findChild<QLineEdit *>("known-"+it.key())->setText(QString::number(it.value()));
        dialog->findChild<QPushButton *>("investigateRun")->click();auto *rows=dialog->findChild<QTableWidget *>("investigationRows");QTRY_VERIFY_WITH_TIMEOUT(rows->rowCount()>0,15000);
        QVERIFY(rows->item(0,2)->text().contains("No filesystem inconsistencies"));QVERIFY(dialog->findChild<QLabel *>("investigationExplanation")->text().contains("not proof"));QVERIFY(dialog->findChild<QPushButton *>("reviewInvestigationHypothesis")->isEnabled());
        auto *create=dialog->findChild<QPushButton *>("createCustomInvestigationFormat");QVERIFY(create&&create->isEnabled());
        if(const auto capture=qEnvironmentVariable("CPMIMAGE_INVESTIGATION_CAPTURE");!capture.isEmpty())QVERIFY(dialog->grab().save(capture));
        QCOMPARE(window.entryCount(),1);QVERIFY(!QFileInfo::exists(temp.filePath("ibm3740-independent.FDF")));
        const int resultCount=rows->rowCount();create->click();
        QPointer<QDialog> custom=window.findChild<QDialog *>("diskFormatEditor");QVERIFY(custom);QCOMPARE(custom->windowTitle(),QString("Format Editor"));
        // The editor loads the catalogue asynchronously, as the investigation does above.
        QTRY_VERIFY_WITH_TIMEOUT(custom->findChild<QComboBox *>("diskFormatRecords")->count()>1, 15000);
        QCOMPARE(custom->findChild<QLineEdit *>("diskFormatIdentifier")->text(),QString());
        QVERIFY(custom->findChild<QPlainTextEdit *>("diskFormatGeneratedDiskdefs"));
        QVERIFY(!custom->findChild<QPushButton *>("diskFormatSave")->isEnabled());custom->reject();QTRY_VERIFY(!custom);
        QVERIFY(dialog->isVisible());QCOMPARE(rows->rowCount(),resultCount);
        dialog->findChild<QLineEdit *>("known-tracks")->setText("40");QCOMPARE(rows->rowCount(),0);
    }

    void workspaceFileDropTargetsTabForImport() {
        QTemporaryDir temp;
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("settings.ini"));
        auto &destination = workspace.addSession();
        QSignalSpy done(&destination, &Window::completed);
        destination.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        workspace.addSession();
        workspace.show();
        auto *tabs = workspace.findChild<QTabWidget *>("workspaceTabs");
        QCOMPARE(tabs->currentIndex(), 1);
        const auto path = temp.filePath("SOURCE.PAR");
        QFile file(path); QVERIFY(file.open(QIODevice::WriteOnly)); file.write("parameter data"); file.close();
        QMimeData mime; mime.setUrls({QUrl::fromLocalFile(path)});
        bool reviewed = false;
        QTimer dismiss;
        connect(&dismiss, &QTimer::timeout, &workspace, [&] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                reviewed = dialog->windowTitle() == "Review import";
                dialog->reject();
            }
        });
        dismiss.start(10);
        const auto point = tabs->tabBar()->mapTo(&workspace, tabs->tabBar()->tabRect(0).center());
        QDragEnterEvent enter(point, Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(&workspace, &enter); QVERIFY(enter.isAccepted());
        QDropEvent drop(point, Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(&workspace, &drop); QVERIFY(drop.isAccepted());
        QTRY_VERIFY(reviewed);
        QCOMPARE(tabs->currentIndex(), 0);
        QCOMPARE(tabs->count(), 2);
    }

    void externalDiskImageDropsOpenInsteadOfImporting() {
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(qEnvironmentVariable("CPMIMAGE_ROOT") + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        const int count = window.entryCount();
        const auto originalTitle = window.windowTitle();
        QSignalSpy picked(&window, &Window::imagePicked);
        for (const QString &target : {QString("fileList"), QString("userAreas")}) {
            QList<QUrl> urls;
            for (const QString &suffix : {QString("RAW"), QString("IMD"), QString("TD0")}) {
                const auto path = temp.filePath(target + "." + suffix);
                QFile f(path); QVERIFY(f.open(QIODevice::WriteOnly)); f.write("synthetic drop routing fixture"); f.close();
                urls.append(QUrl::fromLocalFile(path));
            }
            QMimeData mime; mime.setUrls(urls);
            auto *view = window.findChild<QAbstractItemView *>(target)->viewport();
            QDragEnterEvent enter(QPoint(5,5), Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(view, &enter); QVERIFY(enter.isAccepted());
            QDropEvent drop(QPointF(5,5), Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(view, &drop); QVERIFY(drop.isAccepted());
        }
        QTRY_COMPARE(picked.size(), 6);
        QCOMPARE(window.entryCount(), count);
        QCOMPARE(window.windowTitle(), originalTitle);
    }

    void imageDiskSideBrowsesWithoutSaving() {
        const bool previousNativeDialogs = QCoreApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QCoreApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        const auto restoreDialogs = qScopeGuard([previousNativeDialogs] {
            QCoreApplication::setAttribute(Qt::AA_DontUseNativeDialogs, previousNativeDialogs);
        });
        QTemporaryDir temp;
        QByteArray data("IMD 1.18: Synthetic mixed geometry\r\n\x1a");
        for (int cylinder = 0; cylinder < 40; ++cylinder) {
            const char first[] = {2, char(cylinder), 0, 10, 1};
            data.append(first, sizeof first);
            for (int id=1; id<=10; ++id) data.append(char(id));
            for (int id=1; id<=10; ++id) { data.append(char(2)); data.append(char(0xe5)); }
            const char second[] = {5, char(cylinder), char(0x81), 1, 2, 1, char(2*cylinder), 2, char(0x5a)};
            data.append(second, sizeof second);
        }
        const auto path = temp.filePath("INTGR.IMD");
        QFile source(path); QVERIFY(source.open(QIODevice::WriteOnly));
        const auto actual = qEnvironmentVariable("CPMWB_INTGR");
        if (!actual.isEmpty()) { QFile input(actual); QVERIFY(input.open(QIODevice::ReadOnly)); data=input.readAll(); }
        source.write(data); source.close();
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("workspace.ini"));
        workspace.show(); auto &side = workspace.addSession();
        bool choseFormat=false, sawSaveDialog=false, sawInspection=false;
        QTimer picker;
        connect(&picker, &QTimer::timeout, &workspace, [&] {
            if (fileDialog()) sawSaveDialog=true;
            if (side.findChild<QDialog *>("imageDiskInspection")) sawInspection=true;
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            auto *search=dialog->findChild<QLineEdit *>("formatPickerSearch");
            if (!search) return;
            search->setText("osb1sssd");
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");
            if (!list || list->count()!=1) return;
            list->setCurrentRow(0); choseFormat=true; dialog->accept();
        });
        picker.start(10); side.inspectImage(path);
        QTRY_VERIFY_WITH_TIMEOUT(side.findChild<QTableWidget *>("fileList")->isEnabled(), 30000);
        picker.stop(); QCOMPARE(choseFormat, actual.isEmpty()); QVERIFY(!sawSaveDialog); QVERIFY(!sawInspection);
        auto *tabs=workspace.findChild<QTabWidget *>(); QCOMPARE(tabs->count(), 1);
        QCOMPARE(side.entryCount(), actual.isEmpty() ? 0 : 1);
        QVERIFY(tabs->tabText(0).contains("INTGR.IMD")); QVERIFY(!tabs->tabText(0).contains(".raw"));
        QVERIFY(side.findChild<QLabel *>("selectionStatus")->text().contains("Original unchanged"));
        QVERIFY(side.findChild<QLabel *>("readOnlyNotice")->text().contains("Only side 0"));
        QVERIFY(side.findChild<QPushButton *>("noticeConvert")->isVisible());
        QVERIFY(!side.findChild<QPushButton *>("toolbarSave")->isEnabled());
        QVERIFY(!side.findChild<QPushButton *>("toolbarImport")->isEnabled());
        for (auto *action : workspace.menuBar()->actions()) {
            if (!action->menu()) continue;
            for (auto *tool : action->menu()->actions())
                if (tool->text().contains("Physical Disk Inspector")) tool->trigger();
        }
        QTRY_VERIFY(side.findChild<QDialog *>("physicalDiskInspector"));
        auto *inspection=side.findChild<QDialog *>("physicalDiskInspector");
        QTRY_VERIFY(inspection->findChild<QTableWidget *>("physicalDiskSectors")->rowCount()>0);
        QVERIFY(inspection->findChild<QLabel *>("physicalDiskSource")->text().contains("INTGR.IMD"));
        QCOMPARE(inspection->findChild<QComboBox *>("physicalDiskTrack")->count(), 80);
        inspection->reject();
        QTimer infoTimer;
        bool informationChecked=false;QString informationText;
        connect(&infoTimer, &QTimer::timeout, &workspace, [&] {
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            auto *text=dialog->findChild<QTextEdit *>("imageInformationText");
            if (!text) return;
            const auto content=text->toPlainText();
            informationText=content;
            informationChecked=content.contains(path) && content.contains("complete image is read-only") &&
                content.contains("Original image SHA-256: "+QString::fromLatin1(QCryptographicHash::hash(data,QCryptographicHash::Sha256).toHex())) &&
                content.contains("File-browsing view SHA-256") && !content.contains("side.raw") && !content.contains("Edits affect");
            dialog->accept();
        });
        QTRY_VERIFY(side.findChild<QAction *>("imageInformationAction")->isEnabled());
        infoTimer.start(10); side.findChild<QAction *>("imageInformationAction")->trigger(); infoTimer.stop();
        QVERIFY2(informationChecked,qPrintable(informationText));
        if (!actual.isEmpty()) {
            const auto output=temp.filePath("INTGR.COM");
            side.selectEntry(0);
            QTRY_VERIFY(side.findChild<QAction *>("imageInformationAction")->isEnabled());
            QTRY_COMPARE(side.findChild<QTableWidget *>("fileList")->selectionModel()->selectedRows().size(),1);
            QSignalSpy completed(&side,&Window::completed); side.exportFile(output);
            QTRY_COMPARE_WITH_TIMEOUT(completed.size(),1,60000); QVERIFY(completed.takeFirst()[0].toBool());
            QFile file(output); QVERIFY(file.open(QIODevice::ReadOnly));
            QCOMPARE(QCryptographicHash::hash(file.readAll(),QCryptographicHash::Sha256).toHex(),
                QByteArray("0523d26dc64aa443354111af301d3c7ccd7043d5c9d109e19c56cc47675faabc"));
            bool conversionRejected=false, conversionSaveDialog=false;
            QTimer conversionTimer;
            connect(&conversionTimer,&QTimer::timeout,&workspace,[&] {
                if (fileDialog()) conversionSaveDialog=true;
                if (auto *message=qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                    conversionRejected=message->text().contains("different layouts"); message->accept();
                }
            });
            conversionTimer.start(10); side.findChild<QAction *>("convertReadOnlyImage")->trigger();
            QTRY_VERIFY_WITH_TIMEOUT(conversionRejected,10000); conversionTimer.stop(); QVERIFY(!conversionSaveDialog);
        }
        QCOMPARE(tabs->count(),1);
        QVERIFY(source.open(QIODevice::ReadOnly)); QCOMPARE(source.readAll(), data);
    }

    void multipleReadableSidesOpenFilesAutomatically_data() {
        QTest::addColumn<QString>("path"); QTest::addColumn<int>("files");
        QTest::newRow("MILST-1") << qEnvironmentVariable("CPMWB_MILST") << 2;
        QTest::newRow("MICROLNK") << qEnvironmentVariable("CPMWB_MICROLNK") << 1;
    }
    void multipleReadableSidesOpenFilesAutomatically() {
        QFETCH(QString,path); QFETCH(int,files);
        if (path.isEmpty()) QSKIP("External regression archive not provided");
        QFile input(path); QVERIFY(input.open(QIODevice::ReadOnly)); const auto before=input.readAll();
        QTemporaryDir temp;
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("workspace.ini"));
        workspace.show(); auto &window=workspace.addSession();
        bool sawDialog=false;
        QTimer timer; connect(&timer,&QTimer::timeout,&workspace,[&] {
            if (QApplication::activeModalWidget() || window.findChild<QDialog *>("imageDiskInspection")) sawDialog=true;
        });
        timer.start(10); window.inspectImage(path);
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<QTableWidget *>("fileList")->isEnabled(), 30000);
        timer.stop(); QVERIFY(!sawDialog); QCOMPARE(window.entryCount(),files);
        QVERIFY(workspace.findChild<QTabWidget *>()->tabText(0).contains(QFileInfo(path).fileName()+" (read-only)"));
        QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        QVERIFY(!window.findChild<QPushButton *>("toolbarImport")->isEnabled());
        input.seek(0); QCOMPARE(input.readAll(),before);
    }

    void externalMixedTrackRecognizedChoiceOpens() {
        const auto path=qEnvironmentVariable("CPMWB_TELETEK_IMAGE");
        if(path.isEmpty()) QSKIP("External historical capture not configured");
        QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("definitions"));
        QTimer pickerGuard;pickerGuard.setInterval(20);
        connect(&pickerGuard,&QTimer::timeout,&window,[&]{
            auto *picker=window.findChild<QDialog *>("formatPicker");if(!picker)return;
            auto *list=picker->findChild<QListWidget *>("formatPickerList");
            auto *buttons=picker->findChild<QDialogButtonBox *>();
            if(!list || !list->currentItem() || !buttons || !buttons->button(QDialogButtonBox::Open)->isEnabled())return;
            QCOMPARE(list->currentItem()->data(Qt::UserRole).toJsonObject()["id"].toString(),QString("teletek-systemaster"));
            pickerGuard.stop();picker->accept();
        });
        pickerGuard.start();window.show();window.inspectImage(path,{},"td0");
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);
        QTRY_COMPARE_WITH_TIMEOUT(files->rowCount(),36,30000);
        QVERIFY(!window.findChild<QDialog *>("formatPicker"));
    }

    void mixedImageDiskInspectionPreservesRecordedGeometry() {
        QTemporaryDir temp;
        QByteArray data("IMD 1.18: Synthetic mixed geometry\r\n\x1a");
        for (int cylinder = 0; cylinder < 2; ++cylinder) {
            const char first[] = {2, char(cylinder), 0, 2, 1, 1, 2, 2, char(0xe5), 4, char(0xe5)};
            data.append(first, sizeof first);
            const char second[] = {5, char(cylinder), char(0x81), 1, 2, 1, char(2*cylinder), 2, char(0x5a)};
            data.append(second, sizeof second);
        }
        const auto path = temp.filePath("mixed.imd");
        QFile source(path); QVERIFY(source.open(QIODevice::WriteOnly)); source.write(data); source.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show(); window.inspectImage(path);
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<QDialog *>("imageDiskInspection"), 15000);
        auto *dialog = window.findChild<QDialog *>("imageDiskInspection");
        auto *rows = dialog->findChild<QTableWidget *>("imageDiskSectors");
        auto *hex = dialog->findChild<QPlainTextEdit *>("imageDiskHex");
        auto *tracks = dialog->findChild<QComboBox *>("imageDiskTrack");
        auto *heads = dialog->findChild<QComboBox *>("imageDiskExportHead");
        QTRY_VERIFY(rows->isEnabled() && hex->toPlainText().contains("E5 E5"));
        QCOMPARE(tracks->count(), 4); QCOMPARE(heads->count(), 0);
        tracks->setCurrentIndex(3);
        QTRY_VERIFY(rows->rowCount() == 1 && rows->isEnabled() && hex->toPlainText().contains("5A 5A"));
        QCOMPARE(rows->item(0, 2)->text(), QString("2/1"));
        QVERIFY(hex->isReadOnly()); QCOMPARE(window.entryCount(), 0);
        QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        QVERIFY(window.findChild<QLabel *>("selectionStatus")->text().contains("Read-only IMD inspection"));
        dialog->reject();
        auto *reason = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(reason->isVisible() && reason->text().contains("deleted data mark"));
        QVERIFY(window.findChild<QPushButton *>("noticeInspect")->isVisible());
        QVERIFY(source.open(QIODevice::ReadOnly)); QCOMPARE(source.readAll(), data);
    }

    void teleDiskErrorsOpenReadOnlyAndKeepStatusVisible() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto crc = [](const QByteArray &data) {
            quint16 value = 0;
            for (unsigned char byte : data) {
                value ^= quint16(byte) << 8;
                for (int bit = 0; bit < 8; ++bit)
                    value = quint16((value << 1) ^ ((value & 0x8000) ? 0xa097 : 0));
            }
            return value;
        };
        QByteArray archive = QByteArray::fromHex("54440000150001000001");
        auto checksum = crc(archive);
        archive.append(char(checksum)); archive.append(char(checksum >> 8));
        QByteArray track = QByteArray::fromHex("020000");
        archive += track; archive.append(char(crc(track)));
        const QByteArray payload(128, 'X');
        archive += QByteArray::fromHex("0000010002");
        archive.append(char(crc(payload)));
        archive += QByteArray::fromHex("810000"); archive += payload;
        archive += QByteArray::fromHex("000002002000ff000000");
        const auto path = temp.filePath("Recorded errors.TD0");
        QFile source(path);
        QVERIFY(source.open(QIODevice::WriteOnly));
        QCOMPARE(source.write(archive), archive.size()); source.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.inspectImage(path);
        QTRY_VERIFY_WITH_TIMEOUT(window.findChild<QDialog *>("teleDiskInspection"), 15000);
        auto *dialog = window.findChild<QDialog *>("teleDiskInspection");
        auto *rows = dialog->findChild<QTableWidget *>("teleDiskSectors");
        auto *hex = dialog->findChild<QPlainTextEdit *>("teleDiskHex");
        auto *status = window.findChild<QLabel *>("selectionStatus");
        QTRY_COMPARE(rows->rowCount(), 2);
        QTRY_VERIFY(rows->isEnabled() && hex->toPlainText().contains("58 58"));
        QVERIFY(status->text().contains("Read-only TD0 inspection"));
        QVERIFY(status->text().contains("2 affected sectors"));
        QVERIFY(rows->item(0, 4)->text().contains("CRC error recorded during capture"));
        QCOMPARE(rows->item(0, 3)->text(), QString("Pass"));
        rows->selectRow(1);
        QTRY_VERIFY(rows->isEnabled() && hex->toPlainText().contains("No payload was recorded"));
        QVERIFY(status->text().contains("No editable working image"));
        QCOMPARE(window.entryCount(), 0);
        QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        QVERIFY(hex->isReadOnly());
        dialog->reject();
        QTRY_COMPARE(done.size(), 1);
        QVERIFY(done.first().first().toBool());
        QVERIFY(status->text().contains("Read-only TD0 inspection"));
        auto *reason = window.findChild<QLabel *>("readOnlyNotice");
        QVERIFY(reason->isVisible() && reason->text().contains("2 affected sectors"));
        auto *inspect = window.findChild<QPushButton *>("noticeInspect");
        QVERIFY(inspect && inspect->isVisible() && inspect->isEnabled());
        inspect->click();
        QTRY_VERIFY(window.findChild<QDialog *>("physicalDiskInspector"));auto *full=window.findChild<QDialog *>("physicalDiskInspector");
        QTRY_VERIFY(full->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().contains("58 58"));
        QVERIFY(full->findChild<QLabel *>("physicalDiskByteStatus")->text().contains("CRC error"));full->reject();
        QVERIFY(source.open(QIODevice::ReadOnly));
        QCOMPARE(source.readAll(), archive);
    }

    void physicalMapAxisLabelsDoNotOverlapSelectedTrack() {
        for(int count:{77,512}) {
            QTableWidget model(count,1);
            for(int row=0;row<count;++row){model.setVerticalHeaderItem(row,new QTableWidgetItem(QString("%1/0 [%2]").arg(row).arg(row+1)));model.setItem(row,0,new QTableWidgetItem);}
            PhysicalInventoryMap map(&model,nullptr);map.resize(620,180);map.show();
            for(int selected:{0,39,48,51,count-1}){
                model.setCurrentCell(selected,0);const auto labels=map.axisLabels();bool found=false;
                for(int i=0;i<labels.size();++i){found|=labels[i].first==selected;QVERIFY(labels[i].second.top()>=24);QVERIFY(labels[i].second.bottom()<=map.height());for(int j=i+1;j<labels.size();++j)QVERIFY(!labels[i].second.intersects(labels[j].second));}QVERIFY(found);
            }
            QSignalSpy clicked(&model,&QTableWidget::cellClicked);
            const qreal rowHeight=(map.height()-24.0-map.fontMetrics().height())/count;
            QMouseEvent click(QEvent::MouseButtonPress,QPointF(150,24+(count-.5)*rowHeight),QPointF(150,24+(count-.5)*rowHeight),Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);QApplication::sendEvent(&map,&click);
            QVERIFY(!clicked.isEmpty());QCOMPARE(clicked.last()[0].toInt(),count-1);
        }
    }

    void filePopupReusesActionsAndSelectionRules() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto image=temp.filePath("popup.raw");
        QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",image));
        QVERIFY(QFile::copy(root+"/fixtures/diskdefs",temp.filePath("diskdefs")));
        QFile input(temp.filePath("input"));QVERIFY(input.open(QIODevice::WriteOnly));input.write("popup sample");input.close();
        QProcess importer;importer.setWorkingDirectory(temp.path());
        importer.start(qEnvironmentVariable("CPMIMAGE_HELPER"),{"edit_import",image,"ibm-3740","raw","00SECOND.TXT",input.fileName()});
        QVERIFY(importer.waitForFinished());QCOMPARE(importer.exitCode(),0);
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));
        window.show();QSignalSpy done(&window,&Window::completed);
        window.openImage(image,"ibm-3740","raw");
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);QVERIFY(done.first()[0].toBool());
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files && files->rowCount()>1);
        files->selectRow(0);
        bool inspected=false;
        QTimer::singleShot(0,&window,[&]{
            auto *menu=qobject_cast<QMenu *>(QApplication::activePopupWidget());QVERIFY(menu);QCOMPARE(menu->objectName(),QString("fileActionsPopup"));
            for(const auto *name:{"editExportFilesAction","copyFilesAction","cutFilesAction","pasteFilesAction","renameFileAction","delete","move","attrs"}) {
                auto *action=window.findChild<QAction *>(name);QVERIFY(action);QVERIFY(menu->actions().contains(action));
            }
            QVERIFY(window.findChild<QAction *>("renameFileAction")->isEnabled());
            inspected=true;menu->close();
        });
        emit files->customContextMenuRequested(files->visualItemRect(files->item(0,0)).center());QVERIFY(inspected);
        files->selectionModel()->select(files->model()->index(1,0),QItemSelectionModel::Select|QItemSelectionModel::Rows);
        QVERIFY(window.findChild<QAction *>("copyFilesAction")->isEnabled());
        QVERIFY(window.findChild<QAction *>("cutFilesAction")->isEnabled());
        QVERIFY(!window.findChild<QAction *>("renameFileAction")->isEnabled());
        QVERIFY(window.findChild<QAction *>("attrs")->isEnabled());
        const auto selected=files->selectionModel()->selectedRows();bool keyboardPopup=false;
        QTimer::singleShot(0,&window,[&]{auto *menu=qobject_cast<QMenu *>(QApplication::activePopupWidget());QVERIFY(menu);QCOMPARE(files->selectionModel()->selectedRows(),selected);keyboardPopup=true;menu->close();});
        QContextMenuEvent keyboardContext(QContextMenuEvent::Keyboard,QPoint(-1,-1));
        QApplication::sendEvent(files->viewport(),&keyboardContext);QVERIFY(keyboardPopup);
        QFile source(image);QVERIFY(source.open(QIODevice::ReadOnly));const auto sourceBytes=source.readAll();source.close();
        bool edited=false;QTimer acceptAttributes;
        connect(&acceptAttributes,&QTimer::timeout,&window,[&]{
            if(auto *attributes=dynamic_cast<FileAttributesDialog *>(QApplication::activeModalWidget())) {
                QCOMPARE(attributes->findChild<QCheckBox *>("fileAttribute2")->checkState(),Qt::Unchecked);
                attributes->findChild<QToolButton *>("advancedAttributesToggle")->click();
                attributes->findChild<QCheckBox *>("fileAttribute2")->setChecked(true);edited=true;attributes->accept();
            } else if(auto *question=qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                if(auto *yes=question->button(QMessageBox::Yes))yes->click();
                else question->reject();
            }
        });
        done.clear();acceptAttributes.start(10);window.findChild<QAction *>("attrs")->trigger();acceptAttributes.stop();
        QVERIFY(edited);QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);QVERIFY(done.last()[0].toBool());
        for(int row=0;row<files->rowCount();++row)QVERIFY(files->item(row,2)->text().contains("F2"));
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),sourceBytes);source.close();
        files->clearSelection();QVERIFY(!window.findChild<QAction *>("copyFilesAction")->isEnabled());
    }

    void attributesMixedStatesPreserveUntouchedFlags() {
        const QJsonArray entries{QJsonObject{{"name","00FIRST.TXT"},{"attr",257},{"recorded_name_bits",17}},
                                 QJsonObject{{"name","00SECOND.TXT"},{"attr",512},{"recorded_name_bits",32}}};
        FileAttributesDialog dialog(entries,nullptr);dialog.show();
        auto *readOnly=dialog.findChild<QCheckBox *>("fileAttribute256");
        auto *system=dialog.findChild<QCheckBox *>("fileAttribute512");
        auto *f1=dialog.findChild<QCheckBox *>("fileAttribute1");
        auto *f2=dialog.findChild<QCheckBox *>("fileAttribute2");
        QCOMPARE(readOnly->checkState(),Qt::PartiallyChecked);QCOMPARE(system->checkState(),Qt::PartiallyChecked);
        QCOMPARE(f1->checkState(),Qt::PartiallyChecked);QCOMPARE(f2->checkState(),Qt::Unchecked);
        QCOMPARE(dialog.changeMask(),0);QCOMPARE(dialog.changedValues(),0);
        auto *toggle=dialog.findChild<QToolButton *>("advancedAttributesToggle");toggle->click();QVERIFY(f2->isVisible());
        QVERIFY(dialog.findChild<QLabel *>("otherRecordedAttributes")->text().contains("0x30"));
        readOnly->setCheckState(Qt::Unchecked);f2->setChecked(true);
        QCOMPARE(dialog.changeMask(),258);QCOMPARE(dialog.changedValues(),2);
        readOnly->setCheckState(Qt::PartiallyChecked);f2->setChecked(false);
        QCOMPARE(dialog.changeMask(),0);
        QTest::keyClick(&dialog,Qt::Key_Escape);QVERIFY(!dialog.isVisible());
    }

    void attributesExpansionFitsTextAndCollapses() {
        FileAttributesDialog dialog(QJsonArray{QJsonObject{{"name","00BINARY.BIN"},{"attr",0},{"recorded_name_bits",0}}},nullptr);
        dialog.show();QTRY_VERIFY(dialog.isVisible());
        QCoreApplication::processEvents();const QSize collapsed=dialog.size();
        auto *toggle=dialog.findChild<QToolButton *>("advancedAttributesToggle");
        for(int repeat=0;repeat<3;++repeat) {
            QCOMPARE(toggle->arrowType(),Qt::RightArrow);
            QTest::keyClick(toggle,Qt::Key_Space);QTRY_VERIFY(dialog.height()>collapsed.height());
            QCOMPARE(toggle->arrowType(),Qt::DownArrow);
            for(auto *label:dialog.findChildren<QLabel *>())if(label->isVisible() && label->wordWrap()) {
                QTRY_VERIFY(label->height()>=label->heightForWidth(label->width()));
                QVERIFY(label->mapTo(&dialog,label->rect().bottomRight()).y()<dialog.height());
            }
            QTest::keyClick(toggle,Qt::Key_Space);QTRY_COMPARE(dialog.size(),collapsed);
        }
        QCOMPARE(dialog.changeMask(),0);
    }

    void physicalMapZoomScrollAndFilter() {
        QTableWidget model(160,4);
        for(int row=0;row<160;++row){
            model.setVerticalHeaderItem(row,new QTableWidgetItem(QString("%1/%2").arg(row/2).arg(row%2)));
            for(int column=0;column<4;++column)model.setItem(row,column,new QTableWidgetItem);
        }
        QScrollArea scroll;scroll.setWidgetResizable(true);scroll.resize(620,220);
        auto *map=new PhysicalInventoryMap(&model,&scroll);scroll.setWidget(map);map->attachViewport(&scroll);scroll.show();
        model.setCurrentCell(150,2);
        QTRY_COMPARE(scroll.verticalScrollBar()->maximum(),0);
        map->zoomBy(1);
        QVERIFY(map->rowHeight()>=24);QVERIFY(!map->fitted());
        QTRY_VERIFY(scroll.verticalScrollBar()->maximum()>0);
        QTRY_VERIFY(scroll.verticalScrollBar()->value()>0);
        QCOMPARE(model.currentRow(),150);QCOMPARE(model.currentColumn(),2);
        const auto before=map->rowHeight();map->zoomBy(1);QVERIFY(map->rowHeight()>before);
        map->zoomBy(-1);QVERIFY(map->rowHeight()<before*1.5);
        map->setFocus();QTest::keyClick(map,Qt::Key_Down);
        QCOMPARE(model.currentRow(),151);QCOMPARE(model.currentColumn(),2);
        for(int row=0;row<160;++row)model.setRowHidden(row,row%2==0);
        map->filterChanged();map->fitMap();
        QTRY_COMPARE(scroll.verticalScrollBar()->maximum(),0);QVERIFY(map->fitted());
        QCOMPARE(model.currentRow(),151);QCOMPARE(model.currentColumn(),2);
        map->zoomBy(1);QTRY_VERIFY(scroll.verticalScrollBar()->maximum()>0);
        const auto oldHeight=map->height();scroll.resize(700,300);QTRY_COMPARE(map->height(),oldHeight);
        map->fitMap();QTRY_COMPARE(scroll.verticalScrollBar()->maximum(),0);
        QVERIFY(map->rowHeight()<24);
        map->setFocus();QTest::keyClick(map,Qt::Key_End);QCOMPARE(model.currentColumn(),3);
        QTest::keyClick(map,Qt::Key_Home);QCOMPARE(model.currentColumn(),0);
        model.setCurrentCell(151,3);delete model.takeItem(153,3);delete model.takeItem(153,2);
        QTest::keyClick(map,Qt::Key_Down);QCOMPARE(model.currentRow(),153);QCOMPARE(model.currentColumn(),1);
        QTest::keyClick(map,Qt::Key_Home,Qt::ControlModifier);QCOMPARE(model.currentRow(),1);QCOMPARE(model.currentColumn(),0);
        QTest::keyClick(map,Qt::Key_End,Qt::ControlModifier);QCOMPARE(model.currentRow(),159);QCOMPARE(model.currentColumn(),3);
        map->zoomBy(1);QTest::keyClick(map,Qt::Key_PageUp);QVERIFY(model.currentRow()<159);
        QTest::keyClick(map,Qt::Key_PageDown);QCOMPARE(model.currentRow(),159);
    }

    void inspectorWindowsCloseIndependentlyWithUnsavedFormatDraft() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Workspace workspace({root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),{}},temp.filePath("workspace.ini"));workspace.show();auto &page=workspace.addSession();
        QSignalSpy done(&page,&Window::completed);page.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);QVERIFY(done.first()[0].toBool());
        page.findChild<QAction *>("diskFormatEditorAction")->trigger();
        QPointer<DiskFormatEditor> editor=dynamic_cast<DiskFormatEditor *>(page.findChild<QDialog *>("diskFormatEditor"));QVERIFY(editor);
        QTRY_VERIFY(editor->findChild<QComboBox *>("diskFormatRecords")->count()>1);
        auto *name=editor->findChild<QLineEdit *>("diskFormatIdentifier");name->setText("retained-unsaved-draft");QVERIFY(editor->hasUnsavedWork());
        page.findChild<QAction *>("filesystemStructureInspectorAction")->trigger();
        QPointer<QDialog> filesystem=page.findChild<QDialog *>("filesystemStructureInspector");QVERIFY(filesystem);QTRY_COMPARE(filesystem->findChild<AllocationMap *>("filesystemAllocationMap")->count(),243);
        page.findChild<QAction *>("physicalDiskInspectorAction")->trigger();
        QPointer<QDialog> physical=page.findChild<QDialog *>("physicalDiskInspector");QTRY_VERIFY(physical=page.findChild<QDialog *>("physicalDiskInspector"));
        QTRY_VERIFY(!physical->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().isEmpty());
        QCOMPARE(filesystem->windowModality(),Qt::NonModal);QCOMPARE(physical->windowModality(),Qt::NonModal);QCOMPARE(editor->windowModality(),Qt::NonModal);
        QVERIFY(!QApplication::activeModalWidget());QVERIFY(!QGuiApplication::modalWindow());
        auto *close=filesystem->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Close);QVERIFY(close&&close->isEnabled());QTest::mouseClick(close,Qt::LeftButton);QTRY_VERIFY(!filesystem);
        QCOMPARE(name->text(),QString("retained-unsaved-draft"));QVERIFY(editor->hasUnsavedWork());
        QVERIFY(physical->close());QTRY_VERIFY(!physical);QVERIFY(editor&&editor->hasUnsavedWork());
        page.findChild<QAction *>("filesystemStructureInspectorAction")->trigger();filesystem=page.findChild<QDialog *>("filesystemStructureInspector");QVERIFY(filesystem);QVERIFY(filesystem->close());QTRY_VERIFY(!filesystem);
        bool warned=false;QTimer::singleShot(0,&workspace,[&]{auto *warning=qobject_cast<QMessageBox *>(QApplication::activeModalWidget());QVERIFY(warning);warned=true;warning->reject();});
        QVERIFY(!workspace.close());QVERIFY(warned);QVERIFY(editor&&editor->hasUnsavedWork());
        name->clear();editor->reject();QTRY_VERIFY(!editor);
    }

    void physicalDiskInspectorUsesActiveTab() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("workspace.ini"));
        workspace.show();
        auto &first = workspace.addSession();
        auto viewAction = [&workspace]() -> QAction * {
            for (auto *action : workspace.menuBar()->actions()) {
                if (auto *menu = action->menu(); menu && menuAccessName(menu) == "Workbench") {
                    for (auto *item : menu->actions())
                        if (item->objectName() == "physicalDiskInspectorAction") return item;
                }
            }
            return nullptr;
        };
        QVERIFY(viewAction());
        QVERIFY(!viewAction()->isEnabled());
        const auto disk = temp.filePath("Inspector source.dsk");
        QVERIFY(QFile::copy(root + "/fixtures/ampro200-independent.dsk", disk));
        QFile original(disk);
        QVERIFY(original.open(QIODevice::ReadOnly));
        const auto bytes = original.readAll();
        original.close();

        QSignalSpy firstDone(&first, &Window::completed);
        first.openImage(disk, "bettercpm-ampro-little-board", "dsk");
        QTRY_COMPARE_WITH_TIMEOUT(firstDone.size(), 1, 15000);
        QVERIFY(firstDone.first().first().toBool());
        QVERIFY(viewAction()->isEnabled());
        auto *button = first.findChild<QPushButton *>("workbench-physical-disk");
        QVERIFY(button && button->isEnabled());
        button->click();
        QTRY_VERIFY(first.findChild<QDialog *>("physicalDiskInspector"));
        auto *dialog = first.findChild<QDialog *>("physicalDiskInspector");
        QVERIFY(dialog->isVisible());
        auto *origin = dialog->findChild<QLabel *>("physicalDiskSource");
        auto *track = dialog->findChild<QComboBox *>("physicalDiskTrack");
        auto *sectors = dialog->findChild<QTableWidget *>("physicalDiskSectors");
        QVERIFY(origin && track && sectors);
        QVERIFY(origin->text().contains("Inspector source.dsk"));
        QVERIFY(origin->text().contains("Container: DSK"));
        QVERIFY(origin->text().contains(QString::fromLatin1(
            QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex())));
        QCOMPARE(track->count(), 40);
        QTRY_COMPARE(sectors->rowCount(), 10);
        auto *evidenceToggle=dialog->findChild<QCheckBox *>("physicalDiskEvidenceToggle");
        auto *evidence=dialog->findChild<QPlainTextEdit *>("physicalDiskEvidence");
        QVERIFY(evidenceToggle && evidence);
        QVERIFY(sectors->isVisible());QVERIFY(!evidence->isVisible());
        evidenceToggle->setChecked(true);
        QVERIFY(!sectors->isVisible());QVERIFY(evidence->isVisible());
        evidenceToggle->setChecked(false);
        QVERIFY(sectors->isVisible());QVERIFY(!evidence->isVisible());
        QCOMPARE(sectors->editTriggers(), QAbstractItemView::NoEditTriggers);
        QCOMPARE(sectors->horizontalHeaderItem(0)->text(), QString("Descriptor order"));
        QCOMPARE(sectors->item(0, 1)->text(), QString("1"));
        QCOMPARE(sectors->item(9, 1)->text(), QString("10"));
        QCOMPARE(sectors->item(9, 2)->text(), QString("512"));
        QCOMPARE(sectors->item(9, 4)->text(), QString("Recording status not reported"));
        track->setCurrentIndex(39);
        QTRY_VERIFY(track->isEnabled());
        QVERIFY(track->currentText().contains("Cylinder 39, head 0"));
        QTRY_COMPARE(sectors->rowCount(), 10);
        sectors->selectRow(0);
        auto *viewSector = dialog->findChild<QPushButton *>("viewSectorHex");
        QVERIFY(viewSector);QTRY_VERIFY((sectors->selectRow(0),viewSector->isEnabled()));
        QTRY_VERIFY(!dialog->findChild<QPlainTextEdit *>("physicalDiskBytes")->toPlainText().isEmpty());
        viewSector->click();
        auto *hexDialog = dialog->findChild<QDialog *>("diskHexViewer");
        QVERIFY(hexDialog);
        auto *hex = hexDialog->findChild<QPlainTextEdit *>();
        QVERIFY(hex && hex->isReadOnly());
        QTRY_VERIFY(!hex->toPlainText().isEmpty());
        QVERIFY(hexDialog->windowTitle().contains("Cylinder 39"));
        QCOMPARE(hex->toPlainText().split('\n').size(), 32);
        auto *inlineBytes=dialog->findChild<QPlainTextEdit *>("physicalDiskBytes");QVERIFY(inlineBytes);QVERIFY(inlineBytes->isReadOnly());QVERIFY(inlineBytes->toPlainText().contains('|'));
        auto cursor=inlineBytes->textCursor();cursor.setPosition(10);inlineBytes->setTextCursor(cursor);QCOMPARE(inlineBytes->extraSelections().size(),2);
        const auto fittedSize=inlineBytes->font().pointSizeF();
        dialog->findChild<QPushButton *>("physicalDiskZoomIn")->click();
        QVERIFY(inlineBytes->font().pointSizeF()>fittedSize);
        dialog->findChild<QPushButton *>("physicalDiskZoomOut")->click();
        dialog->findChild<QPushButton *>("physicalDiskZoomFit")->click();
        QTRY_VERIFY(qAbs(inlineBytes->font().pointSizeF()-fittedSize)<0.2);
        auto *mapScroll=dialog->findChild<QScrollArea *>("physicalMapScroll");
        auto *mapIn=dialog->findChild<QPushButton *>("physicalMapZoomIn");
        auto *mapFit=dialog->findChild<QPushButton *>("physicalMapFit");
        QVERIFY(mapScroll && mapIn && mapFit);
        const auto selectedTrack=track->currentIndex();const auto byteSize=inlineBytes->font().pointSizeF();
        hexDialog->hide();dialog->activateWindow();inlineBytes->setFocus();QTRY_COMPARE(QApplication::focusWidget(),inlineBytes);
        QTest::keyClick(inlineBytes,Qt::Key_Plus,Qt::ControlModifier);QVERIFY(inlineBytes->font().pointSizeF()>byteSize);
        QTest::keyClick(inlineBytes,Qt::Key_0,Qt::ControlModifier);QTRY_VERIFY(qAbs(inlineBytes->font().pointSizeF()-byteSize)<0.2);
        auto *zoomCanvas=dynamic_cast<PhysicalInventoryMap *>(dialog->findChild<QWidget *>("physicalDiskMapCanvas"));QVERIFY(zoomCanvas);zoomCanvas->setFocus();
        QTest::keyClick(zoomCanvas,Qt::Key_Plus,Qt::ControlModifier);QTRY_VERIFY(mapScroll->verticalScrollBar()->maximum()>0);
        QCOMPARE(inlineBytes->font().pointSizeF(),byteSize);QTest::keyClick(zoomCanvas,Qt::Key_0,Qt::ControlModifier);QVERIFY(zoomCanvas->fitted());

        mapIn->click();QTRY_VERIFY(mapScroll->verticalScrollBar()->maximum()>0);
        QCOMPARE(track->currentIndex(),selectedTrack);QCOMPARE(inlineBytes->font().pointSizeF(),byteSize);
        if(const auto capture=qEnvironmentVariable("CPMIMAGE_MAP_CAPTURE");!capture.isEmpty())QVERIFY(dialog->grab().save(capture));
        mapFit->click();QTRY_COMPARE(mapScroll->verticalScrollBar()->maximum(),0);
        QCOMPARE(inlineBytes->verticalScrollBarPolicy(),Qt::ScrollBarAlwaysOn);
        QTRY_VERIFY(inlineBytes->verticalScrollBar()->maximum()>0);
        inlineBytes->verticalScrollBar()->setValue(inlineBytes->verticalScrollBar()->maximum());
        QVERIFY(inlineBytes->cursorForPosition(QPoint(1,1)).blockNumber()>0);
        inlineBytes->verticalScrollBar()->setValue(0);
        if(const auto capture=qEnvironmentVariable("CPMIMAGE_PHYSICAL_CAPTURE");!capture.isEmpty())QVERIFY(dialog->grab().save(capture));
        hexDialog->reject();
        inlineBytes->setFocus();QApplication::processEvents();QTest::keyClick(inlineBytes,Qt::Key_Equal,Qt::ControlModifier);QVERIFY(inlineBytes->font().pointSizeF()>fittedSize);
        QTest::keyClick(inlineBytes,Qt::Key_0,Qt::ControlModifier);QTRY_VERIFY(qAbs(inlineBytes->font().pointSizeF()-fittedSize)<0.2);
        zoomCanvas=static_cast<PhysicalInventoryMap *>(dialog->findChild<QWidget *>("physicalDiskMapCanvas"));zoomCanvas->setFocus();QApplication::processEvents();
        QTest::keyClick(zoomCanvas,Qt::Key_Plus,Qt::ControlModifier);QVERIFY(!zoomCanvas->fitted());QCOMPARE(inlineBytes->font().pointSizeF(),byteSize);
        QTest::keyClick(zoomCanvas,Qt::Key_0,Qt::ControlModifier);QVERIFY(zoomCanvas->fitted());
        auto *mapCanvas=dialog->findChild<QWidget *>("physicalDiskMapCanvas");QVERIFY(mapCanvas);QTest::keyClick(mapCanvas,Qt::Key_Right);
        QTRY_VERIFY(dialog->findChild<QLabel *>("physicalDiskByteStatus")->text().contains("sector ID 2"));
        QTRY_VERIFY(!inlineBytes->toPlainText().isEmpty());
        QVERIFY(!first.windowTitle().endsWith(" *"));
        dialog->reject();
        QTRY_VERIFY(!first.findChild<QDialog *>("physicalDiskInspector"));

        first.findChild<QPushButton *>("workbench-filesystem")->click();
        auto *filesystem = first.findChild<QDialog *>("filesystemStructureInspector");
        QVERIFY(filesystem);
        auto *allocation = filesystem->findChild<QTableWidget *>("filesystemStructureRows");
        QTRY_VERIFY(allocation->rowCount() > 0);
        auto *allocationMap=filesystem->findChild<AllocationMap *>("filesystemAllocationMap");
        QTRY_VERIFY(allocationMap->count()>2);
        QTest::mouseClick(allocationMap->viewport(),Qt::LeftButton,Qt::NoModifier,allocationMap->blockRect(2).center().toPoint());
        QCOMPARE(allocationMap->selectedBlock(),2);
        auto *physical = filesystem->findChild<QPushButton *>("filesystemGoToPhysicalSectors");
        QVERIFY(physical && physical->isVisible());
        physical->click();
        QTRY_VERIFY(first.findChild<QDialog *>("physicalDiskInspector"));
        auto *linked = first.findChild<QDialog *>("physicalDiskInspector");
        auto *linkedTrack = linked->findChild<QComboBox *>("physicalDiskTrack");
        auto *linkedSectors = linked->findChild<QTableWidget *>("physicalDiskSectors");
        QVERIFY(linkedTrack && linkedSectors);
        QCOMPARE(linkedTrack->currentIndex(), 2);
        QTRY_COMPARE(linkedSectors->selectionModel()->selectedRows().size(), 2);
        QVERIFY(linkedSectors->item(8, 1)->isSelected() && linkedSectors->item(9, 1)->isSelected());
        linkedTrack->setCurrentIndex(3);
        QTRY_COMPARE(linkedSectors->selectionModel()->selectedRows().size(), 2);
        QVERIFY(linkedSectors->item(0, 1)->isSelected() && linkedSectors->item(1, 1)->isSelected());
        linked->reject();
        filesystem->reject();

        auto &second = workspace.addSession();
        QSignalSpy secondDone(&second, &Window::completed);
        second.openImage(root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(secondDone.size(), 1, 15000);
        QVERIFY(secondDone.first().first().toBool());
        QVERIFY(viewAction()->isEnabled());
        viewAction()->trigger();
        QTRY_VERIFY(second.findChild<QDialog *>("physicalDiskInspector"));
        auto *raw = second.findChild<QDialog *>("physicalDiskInspector");
        auto *rawOrigin = raw->findChild<QLabel *>("physicalDiskSource");
        QVERIFY(rawOrigin);
        QVERIFY(rawOrigin->text().contains("ibm3740-empty.raw"));
        QVERIFY(rawOrigin->text().contains("Container: RAW"));
        auto *rawSectors = raw->findChild<QTableWidget *>("physicalDiskSectors");
        QVERIFY(rawSectors);
        QTRY_COMPARE(rawSectors->rowCount(), 26);
        QCOMPARE(rawSectors->horizontalHeaderItem(1)->text(), QString("RAW slot"));
        QVERIFY(!first.findChild<QDialog *>("physicalDiskInspector"));
        raw->reject();

        QVERIFY(original.open(QIODevice::ReadOnly));
        QCOMPARE(original.readAll(), bytes);
    }

    void allocationMapUnknownStatesAndFailedReload() {
        QWidget parent;
        bool fail = false;
        auto *inspector = new FilesystemInspector([&](QJsonObject fields, FilesystemInspector::Reply reply) {
            if (fail) { reply({}, "The working image changed; reload the inspection."); return; }
            const bool blocks = fields["view"].toString() == "blocks";
            reply({{"revision", "map-revision"}, {"format", "test"}, {"block_count", 3},
                   {"block_size", 1024}, {"directory_blocks", 0}, {"extent_factor", 1},
                   {"total", blocks ? 3 : 0}, {"rows", blocks ? QJsonArray{
                       QJsonObject{{"block", 0}, {"state", "allocated"}},
                       QJsonObject{{"block", 1}, {"state", "free"}},
                       QJsonObject{{"block", 2}, {"state", "future-state"}}} : QJsonArray{}}}, {});
        }, "fixture.raw", &parent, -1, {}, 0);
        inspector->show();
        auto *map = inspector->findChild<AllocationMap *>("filesystemAllocationMap");
        auto *table = inspector->findChild<QTableWidget *>("filesystemStructureRows");
        QTRY_COMPARE(map->count(), 3);
        QVERIFY(map->fitsDisk());
        QVERIFY(map->description(1).contains("Unallocated"));
        QVERIFY(map->description(2).contains("Unknown"));
        QTest::keyClick(map, Qt::Key_End);
        QCOMPARE(map->selectedBlock(), 2);
        auto *inspect=inspector->findChild<QPushButton *>("filesystemGoToPhysicalSectors");
        QVERIFY(inspect->isVisible());QVERIFY(!inspect->isEnabled());QVERIFY(inspect->toolTip().contains("not available"));
        fail = true;
        inspector->findChild<QPushButton *>("filesystemReload")->click();
        QCOMPARE(table->rowCount(), 0);
        QCOMPARE(map->count(), 0);
        QVERIFY(!map->isVisible());
        QVERIFY(inspector->findChild<QLabel *>("filesystemStructurePage")->text().contains("working image changed"));
        inspector->reject();
    }

    void allocationMapWholeDiskZoomAndMultipleExtents() {
        QWidget parent;
        auto *inspector = new FilesystemInspector([](QJsonObject fields, FilesystemInspector::Reply reply) {
            const auto kind = fields["view"].toString();
            const int start = fields["start"].toInt();
            const int limit = fields["limit"].toInt();
            QJsonArray rows;
            const int total = kind == "blocks" ? 300 : 3;
            const int end = std::min(total, start + limit);
            for (int i = start; i < end; ++i) {
                if (kind == "blocks") rows.append(QJsonObject{{"block", i}, {"state", i < 2 ? "directory" : "allocated"}});
                else rows.append(QJsonObject{{"slot", i}, {"kind", "file"}, {"user", i == 2 ? 1 : 0},
                    {"name", "SAME"}, {"extension", "BIN"}, {"extent", i},
                    {"pointers", i == 0 ? QJsonArray{2, 3, QJsonValue::Null} : i == 1 ? QJsonArray{299, 3, 999} : QJsonArray{3, 150}}});
            }
            reply({{"revision", "snapshot"}, {"format", "test"}, {"block_count", 300},
                   {"block_size", 1024}, {"directory_blocks", 2}, {"extent_factor", 1},
                   {"total", total}, {"rows", rows}, {"next_start", end < total ? QJsonValue(end) : QJsonValue::Null}}, {});
        }, "fixture.raw", &parent, -1, {}, -1, {}, "01SAME.BIN");
        inspector->show();
        auto *map = inspector->findChild<AllocationMap *>("filesystemAllocationMap");
        auto *files = inspector->findChild<QComboBox *>("filesystemMapFiles");
        QTRY_COMPARE(map->count(), 300);
        QCOMPARE(files->count(), 3);
        QCOMPARE(files->currentData().toString(), QString("01SAME.BIN"));
        QCOMPARE(map->highlightedBlocks(), (QSet<int>{3, 150}));
        QVERIFY(map->fitsDisk());
        QVERIFY(map->viewport()->rect().contains(map->blockRect(299).center().toPoint()));
        files->setCurrentIndex(files->findData("00SAME.BIN"));
        QCOMPARE(map->highlightedBlocks(), (QSet<int>{2, 3, 299}));
        QVERIFY(map->description(3).contains("Conflicting file references"));
        QVERIFY(map->description(3).contains("User 0"));
        QVERIFY(map->description(3).contains("User 1"));
        files->setCurrentIndex(files->findData("01SAME.BIN"));
        QCOMPARE(map->highlightedBlocks(), (QSet<int>{3, 150}));
        map->setFocus();QApplication::processEvents();QTest::keyClick(map,Qt::Key_Equal,Qt::ControlModifier);
        QVERIFY(!map->fitsDisk());
        QTest::keyClick(map,Qt::Key_0,Qt::ControlModifier);QVERIFY(map->fitsDisk());
        inspector->findChild<QPushButton *>("filesystemMapZoomIn")->click();
        inspector->findChild<QPushButton *>("filesystemMapZoomOut")->click();
        QVERIFY(map->fitsDisk());
        for (int i = 0; i < 6; ++i) inspector->findChild<QPushButton *>("filesystemMapZoomIn")->click();
        QVERIFY(map->verticalScrollBar()->maximum() > 0);
        QTest::keyClick(map, Qt::Key_End);
        QTRY_COMPARE(map->selectedBlock(), 299);
        auto *table = inspector->findChild<QTableWidget *>("filesystemStructureRows");
        QVERIFY(table->horizontalHeaderItem(7)->text()=="Referenced blocks");
        inspector->findChild<QPushButton *>("filesystemMapFit")->click();
        QVERIFY(map->fitsDisk());
        QCOMPARE(map->verticalScrollBar()->maximum(), 0);
        QTest::mouseClick(map->viewport(), Qt::LeftButton, Qt::NoModifier, map->blockRect(150).center().toPoint());
        QTRY_COMPARE(map->selectedBlock(),150);
        QVERIFY(inspector->findChild<QLabel *>("filesystemBlockDetails")->text().contains("150"));
        QCOMPARE(map->highlightedBlocks(), (QSet<int>{3, 150}));
        inspector->reject();
    }

    void filesystemCombinedLayoutLinksFilesAndFindings() {
        QWidget parent; int checks=0;
        auto *inspector=new FilesystemInspector([&](QJsonObject fields,FilesystemInspector::Reply reply) {
            if(fields["op"]=="filesystem_check") {
                ++checks;reply({{"revision","combined"},{"status","findings"},{"finding_count",1},{"findings",QJsonArray{QJsonObject{{"code","shared_block"},{"slot",0},{"related_slot",2},{"block",3}}}}},{});return;
            }
            const auto kind=fields["view"].toString();const int start=fields["start"].toInt(),limit=fields["limit"].toInt();
            QJsonArray rows;const int total=kind=="blocks"?100:3;const int end=std::min(total,start+limit);
            for(int i=start;i<end;++i) {
                if(kind=="blocks")rows.append(QJsonObject{{"block",i},{"state",i==0?"directory":"allocated"}});
                else rows.append(QJsonObject{{"slot",i},{"kind","file"},{"user",i==2?1:0},{"name","REPORT"},{"extension","DOC"},{"record_count",16},{"extent",i},{"pointers",i==0?QJsonArray{2,3}:i==1?QJsonArray{99}:QJsonArray{3,70}}});
            }
            reply({{"revision","combined"},{"format","test"},{"block_count",100},{"block_size",1024},{"directory_blocks",1},{"extent_factor",1},{"total",total},{"rows",rows},{"next_start",end<total?QJsonValue(end):QJsonValue::Null}},{});
        },"combined.raw",&parent);
        inspector->show();
        auto *map=inspector->findChild<AllocationMap *>("filesystemAllocationMap");QTRY_COMPARE(map->count(),100);
        auto *files=inspector->findChild<QTableWidget *>("filesystemFiles");auto *details=inspector->findChild<QTableWidget *>("filesystemStructureRows");
        QCOMPARE(files->rowCount(),2);QVERIFY(files->isVisible());QVERIFY(details->isVisible());
        QTest::mouseClick(files->viewport(),Qt::LeftButton,Qt::NoModifier,files->visualItemRect(files->item(0,0)).center());QCOMPARE(map->highlightedBlocks(),(QSet<int>{2,3,99}));QCOMPARE(details->rowCount(),2);
        QCOMPARE(details->item(0,3)->text(),QString("REPORT.DOC"));
        QVERIFY(!inspector->findChild<QPushButton *>("filesystemExtents"));
        QVERIFY(!inspector->findChild<QPushButton *>("filesystemBlocks"));
        QCOMPARE(details->horizontalHeaderItem(7)->text(),QString("Referenced blocks"));
        QCOMPARE(details->item(0,7)->text(),QString("2, 3"));QVERIFY(map->isVisible()&&files->isVisible());
        files->selectRow(1);QCOMPARE(map->highlightedBlocks(),(QSet<int>{3,70}));QCOMPARE(details->rowCount(),1);QCOMPARE(details->item(0,2)->text(),QString("1"));
        const auto selectedRecords=details->rowCount();
        QTest::mouseClick(map->viewport(),Qt::LeftButton,Qt::NoModifier,map->blockRect(70).center().toPoint());
        QCOMPARE(map->selectedBlock(),70);QCOMPARE(details->rowCount(),selectedRecords);
        QCOMPARE(details->item(0,7)->text(),QString("3, 70"));
        auto *sectorButton=inspector->findChild<QPushButton *>("filesystemGoToPhysicalSectors");
        QCOMPARE(sectorButton->text(),QString("Inspect sectors…"));QVERIFY(sectorButton->isVisible());QVERIFY(!sectorButton->isEnabled());
        QVERIFY(inspector->findChild<QLabel *>("filesystemBlockDetails")->text().contains("Block 70"));
        QVERIFY(!inspector->findChild<QPushButton *>("filesystemShowReferences")->isVisible());
        inspector->findChild<QCheckBox *>("filesystemAllDirectorySlots")->setChecked(true);QCOMPARE(details->rowCount(),3);
        auto *vertical=inspector->findChild<QSplitter *>("filesystemVerticalSplit");auto *horizontal=inspector->findChild<QSplitter *>("filesystemHorizontalSplit");QVERIFY(vertical&&horizontal);
        vertical->setSizes({300,400});horizontal->setSizes({350,650});
        auto *pages=inspector->findChild<QTabBar *>("filesystemMainPages");pages->setCurrentIndex(1);QCOMPARE(checks,1);
        auto *findings=inspector->findChild<QTableWidget *>("filesystemInlineFindings");QCOMPARE(findings->rowCount(),1);
        inspector->findChild<QPushButton *>("filesystemFindingBlock")->click();QCOMPARE(pages->currentIndex(),0);QCOMPARE(map->selectedBlock(),3);QVERIFY(files->isVisible());
        pages->setCurrentIndex(1);QCOMPARE(checks,1);pages->setCurrentIndex(0);QCOMPARE(map->highlightedBlocks(),(QSet<int>{3,70}));
        auto *filter=inspector->findChild<QLineEdit *>("filesystemFileFilter");filter->setText("NO MATCH");QVERIFY(files->isRowHidden(0)&&files->isRowHidden(1));filter->clear();QVERIFY(!files->isRowHidden(0));
        inspector->reject();
    }

    void allocationMapRejectsPartialSnapshot() {
        QWidget parent;
        auto *inspector = new FilesystemInspector([](QJsonObject fields, FilesystemInspector::Reply reply) {
            if (fields["start"].toInt() > 0) { reply({}, "The working image changed during inspection."); return; }
            QJsonArray rows;
            if (fields["view"].toString() == "blocks")
                for (int i = 0; i < 128; ++i) rows.append(QJsonObject{{"block", i}, {"state", "free"}});
            const bool blocks = fields["view"].toString() == "blocks";
            reply({{"revision", "snapshot"}, {"format", "test"}, {"block_count", 300},
                   {"total", blocks ? 300 : 0}, {"rows", rows},
                   {"next_start", blocks ? QJsonValue(128) : QJsonValue::Null}}, {});
        }, "fixture.raw", &parent);
        inspector->show();
        auto *status = inspector->findChild<QLabel *>("filesystemStructurePage");
        QTRY_VERIFY(status->text().contains("changed during inspection"));
        auto *map = inspector->findChild<AllocationMap *>("filesystemAllocationMap");
        QCOMPARE(map->count(), 0);
        QVERIFY(!map->isVisible());
        QCOMPARE(inspector->findChild<QComboBox *>("filesystemMapFiles")->count(), 0);
        inspector->reject();
    }

    void allocationMapLargeDiskFitsAndResizes() {
        AllocationMap map;
        QJsonArray blocks;
        for (int i = 0; i < 65536; ++i) blocks.append(QJsonObject{{"block", i}, {"state", "free"}});
        map.resize(640, 360); map.setBlocks(blocks, {}); map.show();
        QTest::qWait(20);
        QCOMPARE(map.count(), 65536);
        QCOMPARE(map.verticalScrollBar()->maximum(), 0);
        QVERIFY(map.viewport()->rect().contains(map.blockRect(65535).center().toPoint()));
        map.resize(360, 640); QTest::qWait(20);
        QVERIFY(map.viewport()->rect().contains(map.blockRect(65535).center().toPoint()));
        map.zoom(1); QVERIFY(map.verticalScrollBar()->maximum() > 0);
        map.fitDisk(); QCOMPARE(map.verticalScrollBar()->maximum(), 0);
    }

    void filesystemStructureInspectorLinksWorkingImage() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("workspace.ini"));
        workspace.show();
        auto &first = workspace.addSession();
        auto viewAction = [&workspace]() -> QAction * {
            for (auto *action : workspace.menuBar()->actions())
                if (auto *menu = action->menu(); menu && menuAccessName(menu) == "Workbench")
                    for (auto *item : menu->actions())
                        if (item->objectName() == "filesystemStructureInspectorAction") return item;
            return nullptr;
        };
        QVERIFY(viewAction());
        QVERIFY(!viewAction()->isEnabled());
        const auto source = temp.filePath("working.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-empty.raw", source));
        QFile disk(source);
        QVERIFY(disk.open(QIODevice::ReadOnly));
        const auto bytes = disk.readAll();
        disk.close();
        QFile payload(temp.filePath("PROBE.BIN"));
        QVERIFY(payload.open(QIODevice::WriteOnly));
        QCOMPARE(payload.write(QByteArray(20000, 'P')), 20000);
        payload.close();

        QSignalSpy done(&first, &Window::completed);
        first.openImage(source, "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(done.size(), 1, 15000);
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(first.findChild<QLabel *>("selectionStatus")->text()));
        auto *areas = first.findChild<QListWidget *>("userAreas");
        QVERIFY(areas);
        areas->setCurrentRow(1);
        QTimer approve;
        connect(&approve, &QTimer::timeout, &first, [] {
            auto *modal = QApplication::activeModalWidget();
            if (!modal) return;
            if (auto *message = qobject_cast<QMessageBox *>(modal)) {
                if (auto *yes = message->button(QMessageBox::Yes)) yes->click();
                else message->reject();
            } else if (auto *review = qobject_cast<QDialog *>(modal)) {
                if (review->windowTitle() == "Review import") review->accept();
                else review->reject();
            }
        });
        approve.start(20);
        first.importFiles({payload.fileName()});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(), 1, 15000);
        approve.stop();
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(first.findChild<QLabel *>("selectionStatus")->text()));

        QVERIFY(viewAction()->isEnabled());
        first.findChild<QTableWidget *>("fileList")->setCurrentCell(0,0);
        first.findChild<QTableWidget *>("fileList")->selectRow(0);
        auto *workbenchButton = first.findChild<QPushButton *>("workbench-filesystem");
        QVERIFY(workbenchButton && workbenchButton->isEnabled());
        workbenchButton->click();
        auto *inspector = first.findChild<QDialog *>("filesystemStructureInspector");
        QVERIFY(inspector);
        const auto button = [inspector](const char *name) { return inspector->findChild<QPushButton *>(name); };
        auto *table = inspector->findChild<QTableWidget *>("filesystemStructureRows");
        auto *page = inspector->findChild<QLabel *>("filesystemStructurePage");
        auto *summary = inspector->findChild<QLabel *>("filesystemStructureSummary");
        QVERIFY(table && page && summary);
        auto *map = inspector->findChild<AllocationMap *>("filesystemAllocationMap");
        QTRY_COMPARE(map->count(),243);QTRY_COMPARE(table->rowCount(),2);
        QVERIFY(summary->text().contains("ibm-3740"));QVERIFY(summary->text().contains("includes unsaved changes"));
        QCOMPARE(table->editTriggers(),QAbstractItemView::NoEditTriggers);
        QCOMPARE(table->item(1,3)->text(),QString("PROBE.BIN"));
        table->selectRow(1);const auto slot=table->item(1,0)->text();
        QCOMPARE(table->item(1,4)->text(),QString("1"));QVERIFY(!table->item(1,7)->text().isEmpty());
        QCOMPARE(map->highlightedBlocks().size(),20);
        const auto selectedRecords=table->rowCount();
        const int block=18;
        QTest::mouseClick(map->viewport(),Qt::LeftButton,Qt::NoModifier,map->blockRect(block).center().toPoint());
        QCOMPARE(map->selectedBlock(),block);QCOMPARE(table->rowCount(),selectedRecords);
        QVERIFY(inspector->findChild<QLabel *>("filesystemBlockDetails")->text().contains("Block 18"));
        if (const auto capture=qEnvironmentVariable("CPMIMAGE_ALLOCATION_CAPTURE");!capture.isEmpty())QVERIFY(inspector->grab().save(capture));
        auto *all=inspector->findChild<QCheckBox *>("filesystemAllDirectorySlots");all->setChecked(true);
        QTRY_COMPARE(table->rowCount(),64);QVERIFY(table->isColumnHidden(1)==false);
        QVERIFY(page->text().contains("1–64 of 64"));
        QVERIFY(!button("filesystemNext")->isEnabled());
        QCOMPARE(map->count(),243);QVERIFY(map->highlightedBlocks().contains(block));
        auto *technical=inspector->findChild<QCheckBox *>("filesystemTechnicalToggle");technical->setChecked(true);
        button("filesystemShowReferences")->click();
        auto *refs=inspector->findChild<QTableWidget *>("filesystemBlockReferences");QTRY_COMPARE(refs->rowCount(),1);
        QCOMPARE(refs->item(0,0)->text(),slot);QCOMPARE(table->rowCount(),64);
        refs->selectRow(0);button("filesystemGoToSlot")->click();
        QTRY_COMPARE(table->item(table->currentRow(),0)->text(),slot);QCOMPARE(table->item(table->currentRow(),3)->text(),QString("PROBE.BIN"));
        auto *inspectionPages=inspector->findChild<QTabBar *>("filesystemMainPages");inspectionPages->setCurrentIndex(1);
        auto *findingStatus=inspector->findChild<QLabel *>("filesystemFindingsStatus");
        QTRY_VERIFY_WITH_TIMEOUT(!findingStatus->text().startsWith("Checking"),15000);
        QVERIFY(!findingStatus->text().contains("stale evidence"));QVERIFY(!findingStatus->text().contains("session changed"));
        inspectionPages->setCurrentIndex(0);QCOMPARE(table->item(table->currentRow(),3)->text(),QString("PROBE.BIN"));
        inspector->reject();
        QTRY_VERIFY(!first.findChild<QDialog *>("filesystemStructureInspector"));

        auto &second = workspace.addSession();
        QSignalSpy otherDone(&second, &Window::completed);
        second.openImage(root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(otherDone.size(), 1, 15000);
        QVERIFY(otherDone.first().first().toBool());
        viewAction()->trigger();
        auto *other = second.findChild<QDialog *>("filesystemStructureInspector");
        QVERIFY(other);
        auto *otherTable = other->findChild<QTableWidget *>("filesystemStructureRows");
        QTRY_COMPARE(other->findChild<AllocationMap *>("filesystemAllocationMap")->count(),243);
        other->findChild<QCheckBox *>("filesystemAllDirectorySlots")->setChecked(true);
        QTRY_COMPARE(otherTable->rowCount(), 64);
        QCOMPARE(otherTable->item(0, 1)->text(), QString("Unused slot"));
        QVERIFY(other->findChild<QLabel *>("filesystemStructureSummary")->text().contains("no unsaved changes"));
        other->reject();

        QVERIFY(first.windowTitle().endsWith(" *"));
        QVERIFY(disk.open(QIODevice::ReadOnly));
        QCOMPARE(disk.readAll(), bytes);
        QVERIFY(!QFile::exists(temp.filePath("working.FDF")));
    }

    void reviewedBatchRecoveryExportsImportsAndCancels() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT"),helper=qEnvironmentVariable("CPMIMAGE_HELPER");QTemporaryDir temp;QVERIFY(temp.isValid());QVERIFY(QFile::copy(root+"/fixtures/diskdefs",temp.filePath("diskdefs")));
        const auto leftPath=temp.filePath("left.raw"),rightPath=temp.filePath("right.raw");
        for(const auto &path:{leftPath,rightPath}){QVERIFY(QFile::copy(root+"/fixtures/ibm3740-empty.raw",path));for(int user: (path==leftPath?QList<int>{0,3,7}:QList<int>{0,7})){QFile input(temp.filePath("input.bin"));QVERIFY(input.open(QIODevice::WriteOnly));const char value=path==leftPath?(user?'l':'L'):(user?'r':'R');input.write(QByteArray(128,value));input.close();QProcess edit;edit.setWorkingDirectory(temp.path());edit.start(helper,{"edit_import",path,"ibm-3740","raw",QString("%1SAME.BIN").arg(user,2,10,QLatin1Char('0')),input.fileName()});QVERIFY(edit.waitForFinished());QCOMPARE(edit.exitCode(),0);}}
        QFile disk(leftPath);QVERIFY(disk.open(QIODevice::ReadOnly));const auto original=disk.readAll();disk.close();
        Workspace workspace({root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),helper,{}},temp.filePath("workspace.ini"));workspace.show();
        auto &left=workspace.addSession();QSignalSpy leftDone(&left,&Window::completed);left.openImage(leftPath,"ibm-3740","raw");QTRY_COMPARE_WITH_TIMEOUT(leftDone.size(),1,15000);QVERIFY(leftDone[0][0].toBool());
        auto &right=workspace.addSession();QSignalSpy rightDone(&right,&Window::completed);right.openImage(rightPath,"ibm-3740","raw");QTRY_COMPARE_WITH_TIMEOUT(rightDone.size(),1,15000);QVERIFY(rightDone[0][0].toBool());workspace.findChild<QTabWidget *>()->setCurrentWidget(&left);
        workspace.findChild<QAction *>("compareImagesAction")->trigger();auto *comparison=workspace.findChild<QDialog *>("imageComparison");QVERIFY(comparison);comparison->findChild<QPushButton *>("imageComparisonRun")->click();auto *files=comparison->findChild<QTableWidget *>("imageComparisonFiles");QTRY_COMPARE_WITH_TIMEOUT(files->rowCount(),3,15000);files->selectAll();comparison->findChild<QPushButton *>("comparisonReviewBatch")->click();
        auto *review=comparison->findChild<QDialog *>("reviewedBatchRecovery");QVERIFY(review);auto *table=review->findChild<QTableWidget *>("recoveryBatchReview");QCOMPARE(table->rowCount(),3);auto *mode=review->findChild<QComboBox *>("recoveryBatchDestination");QVERIFY(mode->findData(0)>=0);auto *folder=review->findChild<QLineEdit *>("recoveryBatchFolder");const auto exports=temp.filePath("exports");QVERIFY(QDir().mkpath(exports));folder->setText(exports);
        for(int row=0;row<3;++row){auto *pick=qobject_cast<QComboBox *>(table->cellWidget(row,3));QCOMPARE(pick->currentData().toInt(),-1);const int side=table->item(row,0)->text().contains("User 7")?1:0;pick->setCurrentIndex(pick->findData(side));}
        auto *run=review->findChild<QPushButton *>("recoveryBatchRun");auto *status=review->findChild<QLabel *>("recoveryBatchStatus");run->click();QTRY_VERIFY_WITH_TIMEOUT(status->text().contains("3 files completed"),15000);
        for(int user:{0,7}){QFile output(QDir(exports).filePath(QString("U%1_SAME.BIN").arg(user,2,10,QLatin1Char('0'))));QVERIFY(output.open(QIODevice::ReadOnly));QCOMPARE(output.readAll(),QByteArray(128,user?'r':'L'));}
        // Existing image names require explicit replacement, before any preparation.
        mode->setCurrentIndex(mode->findData(0));run->click();QVERIFY(status->text().contains("Resolve"));
        for(int row=0;row<3;++row)qobject_cast<QCheckBox *>(table->cellWidget(row,6))->setChecked(true);
        run->click();QTRY_VERIFY_WITH_TIMEOUT(status->text().contains("Reviewed files imported"),15000);QVERIFY(left.windowTitle().endsWith(" *"));QVERIFY(disk.open(QIODevice::ReadOnly));QCOMPARE(disk.readAll(),original);disk.close();
        // Cancel after one actual export; keep that completed file and skip the next.
        mode->setCurrentIndex(0);const auto cancelled=temp.filePath("cancelled");QVERIFY(QDir().mkpath(cancelled));folder->setText(cancelled);
        // Left revision changed after import, so recover both rows from unchanged right.
        for(int row=0;row<3;++row){auto *pick=qobject_cast<QComboBox *>(table->cellWidget(row,3));pick->setCurrentIndex(pick->findData(1)>=0?pick->findData(1):0);}
        const auto cancellation=connect(table,&QTableWidget::itemChanged,review,[review](QTableWidgetItem *item){if(item->column()==7 && item->text().startsWith("Exported:"))review->reject();});
        run->click();QTRY_VERIFY_WITH_TIMEOUT(status->text().contains("Cancelled")&&status->text().contains("1 files completed"),15000);disconnect(cancellation);QCOMPARE(QDir(cancelled).entryList(QDir::Files).size(),1);review->reject();comparison->reject();
    }

    void compareImagesShowsFilesAndDirectoryDifferences() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto helper = qEnvironmentVariable("CPMIMAGE_HELPER");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        QVERIFY(QFile::copy(root + "/fixtures/diskdefs", temp.filePath("diskdefs")));
        const auto leftPath = temp.filePath("left.raw");
        const auto rightPath = temp.filePath("right.raw");
        for (const auto &path : {leftPath, rightPath})
            QVERIFY(QFile::copy(root + "/fixtures/ibm3740-empty.raw", path));
        auto edit = [&](const QStringList &arguments) {
            QProcess process;
            process.setWorkingDirectory(temp.path());
            process.start(helper, arguments);
            return process.waitForFinished() && process.exitCode() == 0;
        };
        auto addFile = [&](const QString &image, const QString &name, char byte) {
            QFile input(temp.filePath("input.bin"));
            if (!input.open(QIODevice::WriteOnly)) return false;
            if (input.write(QByteArray(128, byte)) != 128) return false;
            input.close();
            return edit({"edit_import", image, "ibm-3740", "raw", name, input.fileName()});
        };
        QVERIFY(addFile(leftPath, "00SAME.BIN", 'S'));
        QVERIFY(addFile(leftPath, "00CHANGED.BIN", 'L'));
        QVERIFY(addFile(leftPath, "00ATTR.BIN", 'A'));
        QVERIFY(addFile(leftPath, "01MOVED.BIN", 'M'));
        QVERIFY(addFile(rightPath, "00CHANGED.BIN", 'R'));
        QVERIFY(addFile(rightPath, "00SAME.BIN", 'S'));
        QVERIFY(addFile(rightPath, "00ATTR.BIN", 'A'));
        QVERIFY(addFile(rightPath, "02MOVED.BIN", 'M'));
        QVERIFY(edit({"edit_attrs", rightPath, "ibm-3740", "raw", "00ATTR.BIN", "256"}));
        QFile leftDisk(leftPath), rightDisk(rightPath);
        QVERIFY(leftDisk.open(QIODevice::ReadOnly));
        QVERIFY(rightDisk.open(QIODevice::ReadOnly));
        const auto leftBytes = leftDisk.readAll(), rightBytes = rightDisk.readAll();
        leftDisk.close();
        rightDisk.close();

        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), helper, {}},
                            temp.filePath("workspace.ini"));
        workspace.show();
        auto &left = workspace.addSession();
        auto *action = workspace.findChild<QAction *>("compareImagesAction");
        QMenu *workbenchMenu = nullptr;
        for (auto *item : workspace.menuBar()->actions())
            if (item->menu() && menuAccessName(item->menu()) == "Workbench")
                workbenchMenu = item->menu();
        QVERIFY(workbenchMenu && workbenchMenu->actions().contains(action));
        QCOMPARE(workbenchMenu->actions().size(), 5);
        QVERIFY(action);
        QVERIFY(!action->isEnabled());
        QSignalSpy leftDone(&left, &Window::completed);
        left.openImage(leftPath, "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(leftDone.size(), 1, 15000);
        QVERIFY(leftDone.takeFirst().first().toBool());
        QVERIFY(!action->isEnabled());
        auto &right = workspace.addSession();
        QSignalSpy rightDone(&right, &Window::completed);
        right.openImage(rightPath, "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(rightDone.size(), 1, 15000);
        QVERIFY(rightDone.takeFirst().first().toBool());
        workspace.findChild<QTabWidget *>()->setCurrentWidget(&left);
        QVERIFY(action->isEnabled());
        bool onWorkbenchMenu = false;
        for (auto *item : workspace.menuBar()->actions())
            if (auto *menu = item->menu(); menu && menuAccessName(menu) == "Workbench")
                onWorkbenchMenu = menu->actions().contains(action);
        QVERIFY(onWorkbenchMenu);

        QFile pending(temp.filePath("PENDING.BIN"));
        QVERIFY(pending.open(QIODevice::WriteOnly));
        QCOMPARE(pending.write(QByteArray(128, 'U')), 128);
        pending.close();
        left.findChild<QListWidget *>("userAreas")->setCurrentRow(1);
        QTimer approve;
        connect(&approve, &QTimer::timeout, &left, [] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                if (auto *message = qobject_cast<QMessageBox *>(dialog)) {
                    if (auto *yes = message->button(QMessageBox::Yes)) yes->click();
                    else message->reject();
                } else if (dialog->windowTitle() == "Review import") dialog->accept();
                else dialog->reject();
            }
        });
        approve.start(20);
        left.importFiles({pending.fileName()});
        QTRY_COMPARE_WITH_TIMEOUT(leftDone.size(), 1, 15000);
        approve.stop();
        QVERIFY(leftDone.takeFirst().first().toBool());
        auto *workbenchButton = left.findChild<QPushButton *>("workbench-compare-images");
        QVERIFY(workbenchButton && workbenchButton->isEnabled());
        workbenchButton->click();
        auto *comparison = workspace.findChild<QDialog *>("imageComparison");
        QVERIFY(comparison);
        auto *target = comparison->findChild<QComboBox *>("imageComparisonTarget");
        QVERIFY(target);
        QCOMPARE(target->count(), 1);
        QVERIFY(target->currentText().contains("right.raw"));
        comparison->findChild<QPushButton *>("imageComparisonRun")->click();
        auto *files = comparison->findChild<QTableWidget *>("imageComparisonFiles");
        auto *directory = comparison->findChild<QTableWidget *>("imageComparisonDirectory");
        auto *summary = comparison->findChild<QLabel *>("imageComparisonSummary");
        QVERIFY(files && directory && summary);
        QTRY_COMPARE_WITH_TIMEOUT(files->rowCount(), 6, 15000);
        QVERIFY(summary->text().contains("left.raw"));
        QVERIFY(summary->text().contains("Unsaved changes included"));
        QCOMPARE(files->editTriggers(), QAbstractItemView::NoEditTriggers);
        const auto row = [files](const QString &name, int user = 0) {
            for (int index = 0; index < files->rowCount(); ++index)
                if (files->item(index, 0)->text().toInt() == user && files->item(index, 1)->text() == name) return index;
            return -1;
        };
        const int same = row("SAME.BIN"), changed = row("CHANGED.BIN"), attrs = row("ATTR.BIN");
        QVERIFY(same >= 0 && changed >= 0 && attrs >= 0);
        QCOMPARE(files->item(same, 2)->text(), QString("Identical"));
        QVERIFY(files->item(same, 3)->text().contains("Allocation"));
        QCOMPARE(files->item(changed, 2)->text(), QString("Content changed"));
        QCOMPARE(files->item(attrs, 2)->text(), QString("Attributes changed"));
        files->selectRow(changed);
        auto *viewRight = comparison->findChild<QPushButton *>("comparisonViewRight");
        QVERIFY(viewRight && viewRight->isEnabled());
        viewRight->click();
        QTRY_VERIFY(comparison->findChild<QPlainTextEdit *>("filePreviewText"));
        auto *viewer = comparison->findChild<QPlainTextEdit *>("filePreviewText");
        QCOMPARE(viewer->toPlainText(), QString(128, 'R'));
        qobject_cast<QDialog *>(viewer->window())->reject();

        const auto exportedPath = temp.filePath("CHANGED.BIN");
        auto *exportLeft = comparison->findChild<QPushButton *>("comparisonExportLeft");
        QVERIFY(exportLeft && exportLeft->isEnabled());
        const auto chooseExport = [exportLeft](const QString &destination) {
            const bool nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
            const auto restore = qScopeGuard([nativeDisabled] {
                QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
            });
            QTimer chooser;
            QObject::connect(&chooser, &QTimer::timeout, exportLeft, [&] {
                if (auto *dialog = fileDialog()) {
                    if (destination.isEmpty()) dialog->reject();
                    else {
                        dialog->setDirectory(QFileInfo(destination).absolutePath());
                        QMetaObject::invokeMethod(dialog, "accept");
                    }
                }
            });
            chooser.start(20);
            exportLeft->click();
        };
        chooseExport({});
        QVERIFY(!QFile::exists(exportedPath));
        chooseExport(exportedPath);
        QTRY_VERIFY(exportLeft->isEnabled());
        QVERIFY2(QFile::exists(exportedPath), qPrintable(comparison->findChild<QLabel *>("imageComparisonStatus")->text()));
        QFile exported(exportedPath);
        QVERIFY(exported.open(QIODevice::ReadOnly));
        QCOMPARE(exported.readAll(), QByteArray(128, 'L'));
        exported.close();
        QTRY_VERIFY(exportLeft->isEnabled());
        chooseExport(exportedPath);
        QTRY_VERIFY(comparison->findChild<QLabel *>("imageComparisonStatus")->text().contains("destination already exists"));
        QVERIFY(exported.open(QIODevice::ReadOnly));
        QCOMPARE(exported.readAll(), QByteArray(128, 'L'));


        files->selectRow(attrs);
        QVERIFY(comparison->findChild<QPlainTextEdit *>("imageComparisonFileDetails")->toPlainText().contains("Attributes RO"));
        auto *userAreas = comparison->findChild<QComboBox *>("imageComparisonArea");
        userAreas->setCurrentIndex(userAreas->findData(2));
        QCOMPARE(files->rowCount(), 1);
        QCOMPARE(files->item(0, 1)->text(), QString("MOVED.BIN"));
        QCOMPARE(files->item(0, 2)->text(), QString("Added"));
        comparison->findChild<QTabWidget *>()->setCurrentIndex(1);
        QVERIFY(directory->rowCount() >= 4);
        QVERIFY(comparison->findChild<QPlainTextEdit *>("imageComparisonSlotDetails")->toPlainText().contains("Blocks"));
        comparison->reject();
        QTRY_VERIFY(!workspace.findChild<QDialog *>("imageComparison"));
        QVERIFY(left.windowTitle().endsWith(" *"));
        QVERIFY(leftDisk.open(QIODevice::ReadOnly));
        QVERIFY(rightDisk.open(QIODevice::ReadOnly));
        QCOMPARE(leftDisk.readAll(), leftBytes);
        QCOMPARE(rightDisk.readAll(), rightBytes);
        QVERIFY(!QFile::exists(temp.filePath("left.FDF")));
        QVERIFY(!QFile::exists(temp.filePath("right.FDF")));
        right.close();
        QTRY_VERIFY(!action->isEnabled());
    }

    void filesystemFindingLinksToAllocationBlock() {
        QWidget parent;
        int block = -1;
        QString revision;
        auto *dialog = new FilesystemCheckDialog("active.raw", "ibm-3740",
            [](QJsonObject, FilesystemCheckDialog::Reply reply) {
                reply({{"status", "findings"}, {"mode", "working"}, {"revision", "checked-revision"},
                       {"block_count", 16}, {"finding_count", 2},
                       {"findings", QJsonArray{
                           QJsonObject{{"code", "reserved_block"}, {"slot", 2}, {"block", 1}},
                           QJsonObject{{"code", "block_out_of_range"}, {"slot", 3}, {"block", 20}}
                       }}}, {});
            }, [](int, QString) {}, [&](int selected, QString token) {
                block = selected;
                revision = token;
            }, &parent);
        dialog->show();
        dialog->findChild<QPushButton *>("filesystemCheckRun")->click();
        auto *go = dialog->findChild<QPushButton *>("filesystemCheckGoToBlock");
        auto *findings = dialog->findChild<QTableWidget *>("filesystemCheckFindings");
        QVERIFY(go && findings);
        QVERIFY(go->isEnabled());
        go->click();
        QCOMPARE(block, 1);
        QCOMPARE(revision, QString("checked-revision"));
        findings->selectRow(1);
        QVERIFY(!go->isEnabled());
        dialog->reject();

        QJsonObject request;
        auto *inspector = new FilesystemInspector(
            [&](QJsonObject fields, FilesystemInspector::Reply reply) {
                request = fields;
                reply({}, "The working image changed. Reload the results.");
            }, "active.raw", &parent, -1, revision, block);
        inspector->show();
        QTRY_COMPARE(request["view"].toString(), QString("blocks"));
        QCOMPARE(request["revision"].toString(), revision);
        auto *status = inspector->findChild<QLabel *>("filesystemStructurePage");
        QVERIFY(status && status->text().contains("working image changed"));
        QCOMPARE(inspector->findChild<QTableWidget *>("filesystemStructureRows")->rowCount(), 0);
        inspector->reject();
    }

    void filesystemRepairPlanIsReadOnly_data() {
        QTest::addColumn<int>("omitted");
        QTest::addColumn<bool>("readOnly");
        QTest::addColumn<bool>("mapped");
        QTest::addColumn<QString>("reason");
        QTest::newRow("partial") << 1 << false << true << QString("A complete list");
        QTest::newRow("mixed") << 0 << false << true << QString("Every finding");
        QTest::newRow("read-only") << 0 << true << true << QString("This image is open read-only");
        QTest::newRow("unmapped") << 0 << false << false << QString("This layout has no verified");
    }

    void filesystemRepairPlanIsReadOnly() {
        QFETCH(int, omitted);
        QFETCH(bool, readOnly);
        QFETCH(bool, mapped);
        QFETCH(QString, reason);
        QWidget parent;
        QStringList operations;
        auto *dialog = new FilesystemCheckDialog("active.raw", "ibm-3740",
            [&](QJsonObject fields, FilesystemCheckDialog::Reply reply) {
                operations << fields["op"].toString();
                reply({{"status", "findings"}, {"mode", "working"}, {"format", "ibm-3740"},
                       {"finding_count", 2 + omitted}, {"omitted", omitted}, {"repair_layout", mapped},
                       {"read_only", readOnly}, {"revision", "checked"}, {"definition_sha256", "definition"},
                       {"findings", QJsonArray{
                           QJsonObject{{"code", "invalid_extent_low"}, {"slot", 2}, {"observed", 35},
                                       {"extent_change", QJsonObject{{"field", "EX"}, {"slot_offset", 12},
                                                                     {"keep_mask", 31}, {"after", 3}}}},
                           QJsonObject{{"code", "shared_block"}, {"slot", 3}, {"related_slot", 2}, {"block", 8}}
                       }}}, {});
            }, [](int, QString) {}, [](int, QString) {}, &parent);
        dialog->show();
        auto *review = dialog->findChild<QPushButton *>("filesystemCheckReviewPlan");
        QVERIFY(review && !review->isEnabled());
        dialog->findChild<QPushButton *>("filesystemCheckRun")->click();
        QVERIFY(review->isEnabled());
        bool checked = false;
        QTimer::singleShot(0, dialog, [&] {
            auto *plan = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(plan);
            const auto close = qScopeGuard([plan] { plan->reject(); });
            const auto *details = plan->findChild<QPlainTextEdit *>("filesystemRepairPlan");
            QVERIFY(details && details->isReadOnly());
            const auto text = details->toPlainText();
            QCOMPARE(text.contains("Partial plan"), omitted != 0);
            QVERIFY(text.contains("Review only. " + reason));
            QVERIFY(!plan->findChild<QPushButton *>("filesystemRepairApply"));
            QVERIFY(text.contains("EX at byte +12 within the directory slot"));
            QVERIFY(text.contains("0x23 → 0x03"));
            QVERIFY(text.contains("Keep mask 0x1F"));
            QVERIFY(text.contains("Slot 2 · Observed 35"));
            QVERIFY(text.contains("35 → 3"));
            QVERIFY(text.contains("Block 8 · Related slot 2"));
            QVERIFY(text.contains("until ownership is verified"));
            checked = true;
        });
        review->click();
        QVERIFY(checked);
        QCOMPARE(operations, QStringList{"filesystem_check"});
        dialog->reject();
    }

    void filesystemCheckActiveFindingLinksToSlot() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        QFile fixture(root + "/fixtures/ibm3740-empty.raw");
        QVERIFY(fixture.open(QIODevice::ReadOnly));
        auto bytes = fixture.readAll();
        QByteArray entry(32, '\0');
        entry.replace(1, 11, "FILE    BIN");
        entry[12] = char(32);
        entry[15] = char(1);
        entry[16] = char(2);
        bytes.replace(2 * 26 * 128 + 2 * 32, entry.size(), entry);
        QFile image(temp.filePath("active.raw"));
        QVERIFY(image.open(QIODevice::WriteOnly));
        QCOMPARE(image.write(bytes), bytes.size());
        image.close();

        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(image.fileName(), "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(done.size(), 1, 15000);
        QVERIFY(done.first().first().toBool());
        auto *action = window.findChild<QAction *>("filesystemCheckAction");
        QVERIFY(action && action->isEnabled());
        auto *workbenchButton = window.findChild<QPushButton *>("workbench-check-filesystem");
        QVERIFY(workbenchButton && workbenchButton->isEnabled());
        workbenchButton->click();
        auto *dialog = window.findChild<QDialog *>("filesystemCheckDialog");
        QVERIFY(dialog);
        auto *mode = dialog->findChild<QComboBox *>("filesystemCheckMode");
        QVERIFY(mode && mode->currentText().contains("Active tab"));
        auto *run = dialog->findChild<QPushButton *>("filesystemCheckRun");
        auto *report = dialog->findChild<QTableWidget *>("filesystemCheckFindings");
        auto *identity = dialog->findChild<QLabel *>("filesystemCheckIdentity");
        auto *goToSlot = dialog->findChild<QPushButton *>("filesystemCheckGoToSlot");
        QVERIFY(run && report && identity && goToSlot);
        run->click();
        QTRY_COMPARE(report->rowCount(), 1);
        QVERIFY(identity->text().contains("Working image · ibm-3740"));
        QCOMPARE(report->editTriggers(), QAbstractItemView::NoEditTriggers);
        QCOMPARE(report->item(0, 0)->text(), QString("Invalid low extent byte"));
        QCOMPARE(report->item(0, 1)->text(), QString("2"));
        QCOMPARE(report->item(0, 6)->text(), QString("32"));
        QVERIFY(goToSlot->isVisible() && goToSlot->isEnabled());
        goToSlot->click();
        auto *inspector = window.findChild<QDialog *>("filesystemStructureInspector");
        QVERIFY(inspector);
        auto *directory = inspector->findChild<QTableWidget *>("filesystemStructureRows");
        QVERIFY(directory);
        QTRY_COMPARE(directory->rowCount(), 64);
        QCOMPARE(directory->item(directory->currentRow(), 0)->text(), QString("2"));
        QTRY_VERIFY(inspector->findChild<AllocationMap *>("filesystemAllocationMap")->count()>0);
        inspector->reject();
        auto *review = dialog->findChild<QPushButton *>("filesystemCheckReviewPlan");
        bool confirmed = false;
        QTimer::singleShot(0, dialog, [&] {
            auto *plan = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(plan);
            const auto close = qScopeGuard([plan] { if (plan->isVisible()) plan->reject(); });
            auto *apply = plan->findChild<QPushButton *>("filesystemRepairApply");
            QVERIFY(apply);
            const auto *details = plan->findChild<QPlainTextEdit *>("filesystemRepairPlan");
            QVERIFY(details && details->isReadOnly());
            const auto text = details->toPlainText();
            QVERIFY(text.contains("Working revision "));
            QVERIFY(text.contains("Disk definition SHA-256 "));
            QVERIFY(text.contains(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex()));
            QVERIFY(text.contains("EX at byte +12 within the directory slot · 0x20 → 0x00"));
            const auto capture = qEnvironmentVariable("CPMIMAGE_REPAIR_CAPTURE");
            if (!capture.isEmpty()) QVERIFY(plan->grab().save(capture));
            QTimer::singleShot(0, plan, [&] {
                auto *approval = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
                QVERIFY(approval);
                approval->button(QMessageBox::Cancel)->click();
            });
            apply->click();
            QVERIFY(plan->isVisible());
            QVERIFY(!window.windowTitle().endsWith(" *"));
            QTimer::singleShot(0, plan, [&] {
                auto *approval = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
                QVERIFY(approval);
                confirmed = true;
                approval->button(QMessageBox::Yes)->click();
            });
            apply->click();
        });
        review->click();
        QVERIFY(confirmed);
        QTRY_VERIFY(window.windowTitle().endsWith(" *"));
        QTRY_VERIFY(dialog->findChild<QLabel *>("filesystemCheckStatus")->text().contains("Repair applied"));
        dialog->reject();
        QVERIFY(image.open(QIODevice::ReadOnly));
        QCOMPARE(image.readAll(), bytes);
        QVERIFY(!QFile::exists(temp.filePath("active.FDF")));
    }

    void filesystemCheckExternalUnmountableAndIncomplete() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        QFile fixture(root + "/fixtures/ibm3740-empty.raw");
        QVERIFY(fixture.open(QIODevice::ReadOnly));
        const auto clean = fixture.readAll();
        auto damaged = clean;
        damaged[2 * 26 * 128] = char(0x7f);
        auto write = [&temp](const QString &name, const QByteArray &bytes) {
            QFile file(temp.filePath(name));
            return file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size();
        };
        QVERIFY(write("damaged.raw", damaged));
        QVERIFY(write("short.raw", clean.left(6657)));
        QVERIFY(write("clean.raw", clean));
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(temp.filePath("damaged.raw"), "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(done.size(), 1, 15000);
        QVERIFY(!done.first().first().toBool());
        auto *action = window.findChild<QAction *>("filesystemCheckAction");
        QVERIFY(action && action->isEnabled());
        bool onWorkbench = false;
        for (auto *item : window.menuBar()->actions())
            if (auto *menu = item->menu(); menu && menuAccessName(menu) == "Workbench")
                onWorkbench = menu->actions().contains(action);
        QVERIFY(onWorkbench);
        action->trigger();
        auto *dialog = window.findChild<QDialog *>("filesystemCheckDialog");
        QVERIFY(dialog);
        auto *mode = dialog->findChild<QComboBox *>("filesystemCheckMode");
        auto *format = dialog->findChild<QComboBox *>("filesystemCheckFormat");
        auto *path = dialog->findChild<QLineEdit *>("filesystemCheckPath");
        auto *run = dialog->findChild<QPushButton *>("filesystemCheckRun");
        auto *status = dialog->findChild<QLabel *>("filesystemCheckStatus");
        auto *identity = dialog->findChild<QLabel *>("filesystemCheckIdentity");
        auto *findings = dialog->findChild<QTableWidget *>("filesystemCheckFindings");
        QVERIFY(mode && format && path && run && status && identity && findings);
        QCOMPARE(mode->currentText(), QString("External image"));
        QTRY_VERIFY_WITH_TIMEOUT(format->findData("ibm-3740") >= 0, 15000);
        path->setText(temp.filePath("damaged.raw"));
        QVERIFY(!run->isEnabled());
        format->setCurrentIndex(format->findData("ibm-3740"));
        QVERIFY(run->isEnabled());
        run->click();
        QTRY_COMPARE(findings->rowCount(), 1);
        QVERIFY(identity->text().contains("damaged.raw"));
        QVERIFY(identity->text().contains("SHA-256"));
        QCOMPARE(findings->item(0, 0)->text(), QString("Invalid directory status"));
        QVERIFY(!dialog->findChild<QPushButton *>("filesystemCheckGoToSlot")->isVisible());

        path->setText(temp.filePath("short.raw"));
        QCOMPARE(findings->rowCount(), 0);
        run->click();
        QTRY_VERIFY(status->text().contains("Check incomplete while reading the directory"));
        QCOMPARE(findings->rowCount(), 0);
        path->setText(temp.filePath("clean.raw"));
        run->click();
        QTRY_VERIFY(status->text().contains("No inconsistencies found"));
        dialog->reject();
        QFile original(temp.filePath("damaged.raw"));
        QVERIFY(original.open(QIODevice::ReadOnly));
        QCOMPARE(original.readAll(), damaged);
        QVERIFY(!QFile::exists(temp.filePath("damaged.FDF")));
    }

    void filesystemRepairPlanComparesReferenceSlots() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile fixture(root + "/fixtures/ibm3740-empty.raw");
        QVERIFY(fixture.open(QIODevice::ReadOnly));
        auto good = fixture.readAll();
        constexpr int directory = 2 * 26 * 128;
        for (int i = 0; i < 2; ++i) {
            QByteArray entry(32, '\0');
            entry.replace(1, 11, i == 0 ? "FIRST   BIN" : "SECOND  BIN");
            entry[15] = 1;
            entry[16] = char(2 + i);
            good.replace(directory + i * 32, 32, entry);
        }
        auto damaged = good;
        damaged[directory + 12] = 35;
        damaged[directory + 32 + 16] = 2;
        const auto goodPath = temp.filePath("Known Good.raw");
        const auto damagedPath = temp.filePath("Damaged.raw");
        for (const auto &[path, bytes] : {std::pair{goodPath, good}, {damagedPath, damaged}}) {
            QFile file(path);
            QVERIFY(file.open(QIODevice::WriteOnly));
            QCOMPARE(file.write(bytes), bytes.size());
        }
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("workspace.ini"));
        workspace.show();
        auto &reference = workspace.addSession();
        QSignalSpy opened(&reference, &Window::completed);
        reference.openImage(goodPath, "ibm-3740", "raw");
        QTRY_COMPARE_WITH_TIMEOUT(opened.size(), 1, 15000);
        QVERIFY(opened.first().first().toBool());
        auto &empty = workspace.addSession();
        empty.findChild<QAction *>("filesystemCheckAction")->trigger();
        auto *check = empty.findChild<QDialog *>("filesystemCheckDialog");
        QVERIFY(check);
        auto *format = check->findChild<QComboBox *>("filesystemCheckFormat");
        QTRY_VERIFY_WITH_TIMEOUT(format->findData("ibm-3740") >= 0, 15000);
        format->setCurrentIndex(format->findData("ibm-3740"));
        check->findChild<QLineEdit *>("filesystemCheckPath")->setText(damagedPath);
        check->findChild<QPushButton *>("filesystemCheckRun")->click();
        auto *review = check->findChild<QPushButton *>("filesystemCheckReviewPlan");
        QTRY_VERIFY_WITH_TIMEOUT(review->isEnabled(), 15000);
        bool checked = false;
        QTimer::singleShot(0, check, [&] {
            auto *plan = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(plan);
            const auto close = qScopeGuard([plan] { plan->reject(); });
            auto *referenceChoice = plan->findChild<QComboBox *>("filesystemRepairReference");
            auto *slot = plan->findChild<QComboBox *>("filesystemRepairReferenceSlot");
            auto *evidence = plan->findChild<QPlainTextEdit *>("filesystemRepairReferenceEvidence");
            QVERIFY(referenceChoice && slot && evidence);
            auto *details = plan->findChild<QPlainTextEdit *>("filesystemRepairPlan");
            QVERIFY(details && details->toPlainText().contains("Review only. External checks"));
            QVERIFY(!plan->findChild<QPushButton *>("filesystemRepairApply"));
            QCOMPARE(referenceChoice->count(), 2);
            referenceChoice->setCurrentIndex(1);
            QTRY_VERIFY(evidence->toPlainText().contains("FIRST.BIN"));
            QVERIFY(evidence->toPlainText().contains("Reference revision "));
            QVERIFY(evidence->toPlainText().contains("Pointer 1 → block 2"));
            slot->setCurrentIndex(slot->findData(1));
            QTRY_VERIFY(evidence->toPlainText().contains("SECOND.BIN"));
            QVERIFY(evidence->toPlainText().contains("Pointer 1 → block 3"));
            checked = true;
        });
        review->click();
        QVERIFY(checked);
        check->reject();
        for (const auto &[path, bytes] : {std::pair{goodPath, good}, {damagedPath, damaged}}) {
            QFile file(path);
            QVERIFY(file.open(QIODevice::ReadOnly));
            QCOMPARE(file.readAll(), bytes);
        }
    }

    void flatExportConsolidatesIdenticalHostFile() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"));
        QSignalSpy done(&window, &Window::completed);
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000));
        QVERIFY(done.takeFirst()[0].toBool());
        auto *areas = window.findChild<QListWidget *>("userAreas");
        auto *files = window.findChild<QTableWidget *>("fileList");
        areas->setCurrentRow(0);
        for (int row = 0; row < files->rowCount(); ++row)
            if (files->item(row, 0)->data(Qt::UserRole).toString() == "00BINARY.BIN")
                window.selectEntry(row);
        QTemporaryDir output;
        QVERIFY(output.isValid());
        window.exportSelection(output.path());
        QVERIFY(done.wait(15000));
        QVERIFY(QFile::exists(output.filePath("BINARY.BIN")));
        done.clear();
        window.exportSelection(output.path());
        QVERIFY(done.wait(15000));
        QVERIFY(window.lastBatchReport().contains("Consolidated identical contents"));
    }

    void workspaceSwitchAndClose_data() {
        QTest::addColumn<bool>("saveOnClose");
        QTest::newRow("discard") << false;
        QTest::newRow("save") << true;
    }

    void workspaceSwitchAndClose() {
        QFETCH(bool, saveOnClose);
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}});
        workspace.show();
        auto &first = workspace.addSession();
        QSignalSpy firstDone(&first, &Window::completed);
        first.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        auto &second = workspace.addSession();
        QSignalSpy secondDone(&second, &Window::completed);
        second.openImage(root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QTRY_COMPARE(firstDone.size(), 1);
        QTRY_COMPARE(secondDone.size(), 1);
        QVERIFY(firstDone.first().first().toBool());
        QVERIFY(secondDone.first().first().toBool());
        auto *tabs = workspace.findChild<QTabWidget *>();
        QCOMPARE(tabs->currentWidget(), &second);
        auto *space = first.findChild<QLabel *>("diskSpace");
        QVERIFY(space);
        QCOMPARE(space->text(), QString("238/243 KiB free"));
        auto *emptySpace = second.findChild<QLabel *>("diskSpace");
        QVERIFY(emptySpace);
        QCOMPARE(emptySpace->text(), QString("241/243 KiB free"));
        QCOMPARE(first.entryCount(), 1);
        QCOMPARE(second.entryCount(), 0);
        tabs->setCurrentWidget(&first);
        auto *areas = first.findChild<QListWidget *>("userAreas");
        areas->setCurrentRow(0);
        tabs->setCurrentWidget(&second);
        QVERIFY(second.close());
        QCOMPARE(tabs->count(), 1);
        QCOMPARE(tabs->currentWidget(), &first);
        QCOMPARE(areas->currentRow(), 0);
        QCOMPARE(first.entryCount(), 3);
        areas->setCurrentRow(1);
        QAction *remove = nullptr;
        for (auto *action : first.findChildren<QAction *>())
            if (menuActionName(action) == "Delete…") remove = action;
        QVERIFY(remove);
        QTimer respond;
        QMessageBox::StandardButton choice = QMessageBox::Yes;
        connect(&respond, &QTimer::timeout, &workspace, [&] {
            auto *dialog = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            if (!dialog) return;
            const auto answer = choice == QMessageBox::Save && dialog->button(QMessageBox::Yes) ? QMessageBox::Yes : choice;
            if (auto *button = dialog->button(answer)) button->click();
        });
        // Edit a disposable image so ownership and export tests can run independently.
        QTemporaryDir scratch;
        const auto copy = scratch.filePath("dirty.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", copy));
        firstDone.clear();
        first.openImage(copy, "ibm-3740", "raw");
        QTRY_COMPARE(firstDone.size(), 1);
        QVERIFY(firstDone.takeFirst().first().toBool());
        respond.start(20);
        remove->trigger();
        QTRY_COMPARE(firstDone.size(), 1);
        QVERIFY(firstDone.takeFirst().first().toBool());
        QCOMPARE(space->text(), QString("239/243 KiB free"));
        QVERIFY(first.windowTitle().endsWith("*"));
        respond.stop();
        QString dialogTitle;
        QTimer dismiss;
        connect(&dismiss, &QTimer::timeout, &workspace, [&] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                dialogTitle = dialog->windowTitle();
                dialog->reject();
            }
        });
        auto *create = first.findChild<QPushButton *>("toolbarNew");
        QVERIFY(create);
        dismiss.start(20);
        create->click();
        QTRY_VERIFY(!dialogTitle.isEmpty());
        dismiss.stop();
        QCOMPARE(dialogTitle, QString("Choose disk format"));
        QCOMPARE(tabs->count(), 2);
        QVERIFY(tabs->currentWidget() != &first);
        QVERIFY(first.windowTitle().endsWith("*"));
        QVERIFY(tabs->currentWidget()->close());
        QCOMPARE(tabs->currentWidget(), &first);
        QTimer initialize;
        connect(&initialize, &QTimer::timeout, &workspace, [] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            if (dialog->objectName() == "formatPicker") {
                dialog->findChild<QLineEdit *>()->setText("ibm-3740");
                dialog->accept();
            } else if (dialog->windowTitle() == "Filesystem initialization") {
                dialog->accept();
            } else {
                dialog->reject();
            }
        });
        initialize.start(20);
        create->click();
        QCOMPARE(tabs->count(), 2);
        auto *created = tabs->currentWidget();
        QVERIFY(created != &first);
        QTRY_VERIFY(created->windowTitle().endsWith("*"));
        initialize.stop();
        QVERIFY(first.windowTitle().endsWith("*"));
        QCOMPARE(tabs->tabText(0), QString("dirty.raw *"));
        tabs->setCurrentWidget(&first);
        respond.start(20);
        choice = QMessageBox::Discard;
        QVERIFY(!created->close());
        QTRY_COMPARE(tabs->count(), 1);
        choice = QMessageBox::Cancel;
        QVERIFY(!first.close());
        QCOMPARE(tabs->count(), 1);
        QVERIFY(first.windowTitle().endsWith("*"));
        choice = saveOnClose ? QMessageBox::Save : QMessageBox::Discard;
        QVERIFY(!first.close());
        QTRY_COMPARE(tabs->tabText(0), QString("Untitled"));
        QCOMPARE(tabs->count(), 1);
        QVERIFY(workspace.isVisible());
        QVERIFY(workspace.close());
        QCOMPARE(tabs->count(), 0);
        QFile result(copy);
        QFile original(root + "/fixtures/ibm3740-independent.raw");
        QVERIFY(result.open(QIODevice::ReadOnly) && original.open(QIODevice::ReadOnly));
        QCOMPARE(result.readAll() != original.readAll(), saveOnClose);
        QCOMPARE(QFile::exists(copy + ".BAK"), saveOnClose);
    }

    void tabTransferWhileOpeningRebindsMenus() {
        QTemporaryDir temp;
        const RuntimePaths paths{qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), qEnvironmentVariable("CPMIMAGE_HELPER"), {}};
        Workspace source(paths, temp.filePath("source.ini")), target(paths, temp.filePath("target.ini"));
        source.show(); target.show();
        auto &remaining = source.addSession();
        auto &moving = source.addSession();
        auto &other = target.addSession();
        auto *left = source.findChild<QTabWidget *>("workspaceTabs");
        auto *right = target.findChild<QTabWidget *>("workspaceTabs");
        QSignalSpy done(&moving, &Window::completed), otherDone(&other, &Window::completed);
        other.openImage(paths.root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QTRY_COMPARE(otherDone.size(), 1); QVERIFY(otherDone.first().first().toBool());
        moving.openImage(paths.root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(source.moveSessionTo(&moving, target, 0));
        QTRY_COMPARE(done.size(), 1); QVERIFY(done.first().first().toBool());
        QCOMPARE(left->count(), 1); QCOMPARE(left->widget(0), &remaining);
        QCOMPARE(right->count(), 2); QCOMPARE(right->widget(0), &moving);
        QVERIFY(moving.readerRunning()); QVERIFY(right->tabText(0).contains("ibm3740-independent.raw"));
        auto *targetCompare = target.findChild<QAction *>("compareImagesAction");
        QVERIFY(targetCompare->isEnabled());
        QVERIFY(!source.findChild<QAction *>("compareImagesAction")->isEnabled());
        // Repeated transfers must not retain menu actions or toolbar connections from an old owner.
        for (int i = 0; i < 3; ++i) {
            QVERIFY(target.moveSessionTo(&moving, source));
            QVERIFY(source.moveSessionTo(&moving, target, 0));
        }
        QMenu *view = nullptr;
        for (auto *menu : moving.findChildren<QMenu *>()) if (menuAccessName(menu) == "View") view = menu;
        QVERIFY(view);
        const auto actions = view->actions();
        QCOMPARE(std::count_if(actions.cbegin(), actions.cend(), [](QAction *a) { return menuActionName(a) == "Move Tab to New Window"; }), 1);
        moving.findChild<QPushButton *>("workbench-compare-images")->click();
        auto *comparison = moving.findChild<QDialog *>("imageComparison");
        QVERIFY(comparison && comparison->isVisible());
        comparison->reject();
        QVERIFY(source.close());
        QVERIFY(moving.readerRunning());
        moving.setWindowTitle(workbenchWindowTitle() + " — retained-title");
        QCOMPARE(right->tabText(0), QString("retained-title"));
        QSettings targetSettings(temp.filePath("target.ini"), QSettings::IniFormat);
        const auto recent = targetSettings.value("recentImages").toStringList();
        const QFileInfo opened(paths.root + "/fixtures/ibm3740-independent.raw");
        QVERIFY(std::any_of(recent.cbegin(), recent.cend(), [&opened](const QString &path) { return QFileInfo(path) == opened; }));
    }

    void tabDetachLastTabKeepsEditorDraft() {
        QTemporaryDir temp;
        const RuntimePaths paths{qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), qEnvironmentVariable("CPMIMAGE_HELPER"), {}};
        Workspace source(paths, temp.filePath("workspace.ini")); source.show();
        auto &page = source.addSession();
        page.findChild<QAction *>("diskFormatEditorAction")->trigger();
        QPointer<QDialog> editor = page.findChild<QDialog *>("diskFormatEditor");
        QVERIFY(editor);
        auto *identifier = editor->findChild<QLineEdit *>("diskFormatIdentifier");
        QTRY_VERIFY(identifier->isEnabled()); identifier->setText("moved-draft");
        QPointer<Workspace> detached = source.detachSession(&page, QPoint(80, 80));
        QVERIFY(detached); QTRY_VERIFY(!source.isVisible());
        QVERIFY(editor && editor->isVisible());
        QCOMPARE(identifier->text(), QString("moved-draft"));
        QCOMPARE(detached->findChild<QTabWidget *>("workspaceTabs")->widget(0), &page);
        bool prompted = false;
        QTimer::singleShot(0, detached, [&] {
            auto *warning = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            QVERIFY(warning); prompted = true; warning->reject();
        });
        QVERIFY(!detached->close()); QVERIFY(prompted);
        QVERIFY(editor && editor->isVisible());
        identifier->clear(); editor->reject();
        detached->close(); QTRY_VERIFY(!detached);
    }

    void tabTransferPreservesUnsavedImageAndInspector() {
        QTemporaryDir temp;
        const RuntimePaths paths{qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), qEnvironmentVariable("CPMIMAGE_HELPER"), {}};
        Workspace source(paths, temp.filePath("source.ini")), target(paths, temp.filePath("target.ini"));
        source.show(); target.show();
        auto &page = source.addSession(); target.addSession();
        const auto image = temp.filePath("source.raw");
        QVERIFY(QFile::copy(paths.root + "/fixtures/ibm3740-empty.raw", image));
        QFile original(image); QVERIFY(original.open(QIODevice::ReadOnly)); const auto bytes = original.readAll(); original.close();
        QFile payload(temp.filePath("MOVED.BIN")); QVERIFY(payload.open(QIODevice::WriteOnly));
        QCOMPARE(payload.write(QByteArray(20000, 'M')), 20000); payload.close();
        QSignalSpy done(&page, &Window::completed);
        page.openImage(image, "ibm-3740", "raw"); QTRY_COMPARE(done.size(), 1); QVERIFY(done.takeFirst().first().toBool());
        page.findChild<QListWidget *>("userAreas")->setCurrentRow(1);
        QTimer approve;
        connect(&approve, &QTimer::timeout, &page, [] {
            if (auto *message = qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                if (auto *yes = message->button(QMessageBox::Yes)) yes->click(); else message->reject();
            } else if (auto *review = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                if (review->windowTitle() == "Review import") review->accept();
            }
        });
        approve.start(20); page.importFiles({payload.fileName()}); QTRY_COMPARE(done.size(), 1); approve.stop();
        QVERIFY(done.takeFirst().first().toBool()); QVERIFY(page.windowTitle().endsWith(" *"));
        page.findChild<QTableWidget *>("fileList")->selectRow(0);
        page.findChild<QAction *>("filesystemStructureInspectorAction")->trigger();
        QPointer<QDialog> inspector = page.findChild<QDialog *>("filesystemStructureInspector");
        QVERIFY(inspector);
        auto *map = inspector->findChild<AllocationMap *>("filesystemAllocationMap"); QTRY_COMPARE(map->count(), 243);
        const auto highlight = map->highlightedBlocks(); QVERIFY(!highlight.isEmpty());
        QVERIFY(source.moveSessionTo(&page, target));
        QTRY_VERIFY(!source.isVisible());
        QVERIFY(inspector && inspector->isVisible()); QCOMPARE(map->highlightedBlocks(), highlight);
        QVERIFY(page.windowTitle().endsWith(" *")); QVERIFY(page.readerRunning());
        inspector->reject();
        page.exportFile(temp.filePath("export.bin")); QTRY_COMPARE(done.size(), 1); QVERIFY(done.takeFirst().first().toBool());
        QFile exported(temp.filePath("export.bin")); QVERIFY(exported.open(QIODevice::ReadOnly));
        QCOMPARE(exported.readAll().left(20000), QByteArray(20000, 'M'));
        QVERIFY(original.open(QIODevice::ReadOnly)); QCOMPARE(original.readAll(), bytes);
        bool asked = false;
        QTimer::singleShot(0, &target, [&] {
            auto *prompt = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            QVERIFY(prompt); asked = true; prompt->button(QMessageBox::Cancel)->click();
        });
        QVERIFY(!page.close()); QVERIFY(asked); QVERIFY(page.readerRunning());
    }

    void tabDragBetweenWindowsAndEscape() {
        QTemporaryDir temp;
        Workspace source({}, temp.filePath("source.ini")), target({}, temp.filePath("target.ini"));
        source.move(0, 0); target.move(60, 60); source.show(); target.show();
        auto &moving = source.addSession(); source.addSession(); target.addSession();
        auto *left = source.findChild<QTabWidget *>("workspaceTabs");
        auto *right = target.findChild<QTabWidget *>("workspaceTabs");
        auto *bar = static_cast<TransferTabBar *>(left->tabBar());
        QTRY_COMPARE(bar->tabAt(bar->tabRect(0).center()), 0);
        const auto gesture = [](TransferTabBar *from, int index, QPoint global, bool cancel) {
            const QPoint point = from->tabRect(index).center();
            QMouseEvent press(QEvent::MouseButtonPress, QPointF(point), QPointF(from->mapToGlobal(point)), Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(from, &press);
            const QPoint outside(from->width() / 2, from->height() + 50);
            QMouseEvent move(QEvent::MouseMove, QPointF(outside), QPointF(from->mapToGlobal(outside)), Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(from, &move);
            QVERIFY(TransferTabBar::dragging());
            if (cancel) QTest::keyClick(from, Qt::Key_Escape);
            QMouseEvent release(QEvent::MouseButtonRelease, QPointF(from->mapFromGlobal(global)), QPointF(global), Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
            QApplication::sendEvent(from, &release);
            QVERIFY(!TransferTabBar::dragging());
            QVERIFY(QWidget::mouseGrabber() != from);
        };
        const QPoint destination = right->tabBar()->mapToGlobal(right->tabBar()->tabRect(0).center());
        gesture(bar, 0, destination, false);
        QCOMPARE(left->count(), 1); QCOMPARE(right->count(), 2); QCOMPARE(right->currentWidget(), &moving);
        auto *targetBar = static_cast<TransferTabBar *>(right->tabBar());
        gesture(targetBar, right->indexOf(&moving), target.mapToGlobal(QPoint(200, 300)), true);
        QCOMPARE(right->count(), 2); QVERIFY(right->indexOf(&moving) >= 0);
        // Each cycle changes the receiving window and closes the old last-tab source.
        QPointer<Workspace> current(&target);
        for (int cycle = 0; cycle < 3; ++cycle) {
            auto *currentTabs = current->findChild<QTabWidget *>("workspaceTabs");
            auto *currentBar = static_cast<TransferTabBar *>(currentTabs->tabBar());
            auto *other = static_cast<Window *>(currentTabs->widget(1 - currentTabs->indexOf(&moving)));
            gesture(currentBar, currentTabs->indexOf(&moving), current->mapToGlobal(QPoint(200, 300)), false);
            auto *detached = dynamic_cast<Workspace *>(moving.window());
            QVERIFY(detached && detached != current);
            auto *detachedTabs = detached->findChild<QTabWidget *>("workspaceTabs");
            detached->move(current->pos() + QPoint(500, 300));
            QCoreApplication::processEvents();
            gesture(currentBar, currentTabs->indexOf(other), detachedTabs->tabBar()->mapToGlobal(detachedTabs->tabBar()->tabRect(0).center()), false);
            QTRY_VERIFY(!current || !current->isVisible());
            QCOMPARE(detachedTabs->count(), 2);
            current = detached;
            current->move(60, 60); QCoreApplication::processEvents();
        }
        // Return pages to the stack-owned window for test cleanup.
        auto *currentTabs = current->findChild<QTabWidget *>("workspaceTabs");
        while (currentTabs->count()) QVERIFY(current->moveSessionTo(static_cast<Window *>(currentTabs->widget(0)), target));
        QTRY_VERIFY(!current);

    }

    void tabReorderAndForeignDragAreSafe() {
        QTemporaryDir temp;
        Workspace workspace({}, temp.filePath("workspace.ini"));
        auto &first = workspace.addSession(); auto &second = workspace.addSession(); auto &third = workspace.addSession();
        auto *tabs = workspace.findChild<QTabWidget *>("workspaceTabs");
        QVERIFY(workspace.moveSessionTo(&first, workspace, 3)); QCOMPARE(tabs->widget(2), &first);
        QVERIFY(workspace.moveSessionTo(&third, workspace, 0)); QCOMPARE(tabs->widget(0), &third);
        QCOMPARE(tabs->widget(1), &second);
        QMimeData fake; fake.setData("application/x-cpmwb-live-tab", "forged-pointer");
        QDragEnterEvent enter(QPoint(5, 5), Qt::MoveAction, &fake, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(tabs->tabBar(), &enter);
        QVERIFY(!enter.isAccepted()); QCOMPARE(tabs->count(), 3);
        QVERIFY(!TransferTabBar::dragging());
    }

    void workspaceCloseUnsavedTabs() {
        const bool nativeDisabled=QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,true);
        const auto restoreNative=qScopeGuard([nativeDisabled]{QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,nativeDisabled);});
        const auto maslin = qEnvironmentVariable("CPMIMAGE_MASLIN");
        if (maslin.isEmpty()) QSKIP("External Maslin corpus unavailable");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"),
                             qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}});
        workspace.show();
        auto *tabs = workspace.findChild<QTabWidget *>();
        QVERIFY(tabs);
        for (int i = 0; i < 3; ++i) {
            const auto source = temp.filePath(QString("XEROX-%1.TD0").arg(i));
            QVERIFY(QFile::copy(maslin + "/1995/sydex/xerox/820sys8s.td0", source));
            auto &page = workspace.addSession();
            page.inspectImage(source, "ibm-3740");
            QTRY_COMPARE_WITH_TIMEOUT(tabs->tabText(i), QString("XEROX-%1.raw *").arg(i), 15000);
        }
        int prompts = 0;
        bool cancelSecond = true;
        QTimer respond;
        connect(&respond, &QTimer::timeout, &workspace, [&] {
            auto *prompt = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            if (!prompt || !prompt->button(QMessageBox::Discard)) return;
            ++prompts;
            prompt->button(cancelSecond && prompts == 2 ? QMessageBox::Cancel : QMessageBox::Discard)->click();
        });
        respond.start(20);
        QVERIFY(!workspace.close());
        QTRY_COMPARE(prompts, 2);
        QVERIFY(workspace.isVisible());
        QCOMPARE(tabs->count(), 2);
        cancelSecond = false;
        QVERIFY(!workspace.close());
        QTRY_VERIFY(!workspace.isVisible());
        QCOMPARE(prompts, 4);
        QCOMPARE(tabs->count(), 0);
    }

    void workbenchToolbarPreservesDraftAndExit() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto profile = temp.filePath("workspace.ini");
        const RuntimePaths paths{qEnvironmentVariable("CPMIMAGE_ROOT"),
                                 qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                                 qEnvironmentVariable("CPMIMAGE_HELPER"), {}};
        Workspace workspace(paths, profile);
        workspace.show();
        auto &page = workspace.addSession();
        auto *edit = page.findChild<QAction *>("diskFormatEditorAction");
        auto *menu = page.findChild<QMenu *>("workbenchMenu");
        auto *toolbarToggle = page.findChild<QAction *>("workbenchToolbarVisible");
        auto *toolbar = page.findChild<QWidget *>("workbenchToolbar");
        QVERIFY(edit && menu && toolbarToggle && toolbar);
        const auto originalToolbar = toolbarToggle->isChecked();
        const auto restoreToolbar = qScopeGuard([originalToolbar] {
            QSettings("CPMArchives", "cpmimage").setValue("workbenchToolbarVisible", originalToolbar);
        });
        QVERIFY(!workspace.findChild<QAction *>("enableWorkbenchAction"));
        QVERIFY(workspace.menuBar()->actions().contains(menu->menuAction()));
        QVERIFY(edit->isVisible() && edit->isEnabled());
        toolbarToggle->setChecked(true);
        QVERIFY(toolbar->isVisible());
        edit->trigger();
        auto *editor = page.findChild<QDialog *>("diskFormatEditor");
        QVERIFY(editor);
        auto *identifier = editor->findChild<QLineEdit *>("diskFormatIdentifier");
        QVERIFY(identifier);
        QTRY_VERIFY(identifier->isEnabled());
        identifier->setText("retained-draft");
        toolbarToggle->setChecked(false);
        QVERIFY(editor->isVisible());
        QVERIFY(toolbar->isHidden());
        QVERIFY(workspace.menuBar()->actions().contains(menu->menuAction()));

        for (const auto *choice : {"Cancel and Return", "Review Draft"}) {
            bool offered = false;
            QTimer::singleShot(0, &workspace, [&] {
                auto *warning = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
                QVERIFY(warning);
                QCOMPARE(warning->buttons().size(), 2);
                for (auto *button : warning->buttons()) {
                    if (button->text() != QLatin1String(choice)) continue;
                    offered = true;
                    button->click();
                    return;
                }
                warning->reject();
            });
            QVERIFY(!workspace.close());
            QVERIFY(offered);
            QVERIFY(workspace.isVisible());
            QCOMPARE(identifier->text(), QString("retained-draft"));
            QVERIFY(editor->isVisible());
        }
        identifier->clear();
        workspace.close();
        QTRY_VERIFY(!workspace.isVisible());
    }

    void workbenchDiskAnalysis() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      temp.filePath("settings.ini"));
        auto *button = window.findChild<QPushButton *>("workbench-analyze-disk");
        QVERIFY(button && !button->isEnabled());
        window.show();
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QTRY_VERIFY_WITH_TIMEOUT(button->isEnabled(), 15000);
        button->click();
        auto *results = window.findChild<QListWidget *>("diskAnalysisCandidates");
        QVERIFY(results);
        QTRY_VERIFY_WITH_TIMEOUT(results->count() > 0, 30000);
        const auto matches = results->findItems("ibm-3740 —", Qt::MatchStartsWith);
        QVERIFY(!matches.isEmpty());
        auto *search = results->parentWidget()->findChild<QLineEdit *>();
        QVERIFY(search);
        search->setText("no-such-definition");
        QVERIFY(matches.first()->isHidden());
        search->clear();
        QVERIFY(!matches.first()->isHidden());
    }

    void toolbarVisibility() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto check = [&](bool mainVisible, bool workbenchVisible, bool toggle) {
            Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),
                          qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                          qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                          temp.filePath("settings.ini"));
            auto *main = window.findChild<QWidget *>("mainToolbar");
            auto *workbench = window.findChild<QWidget *>("workbenchToolbar");
            QVERIFY(main && workbench);
            QCOMPARE(!main->isHidden(), mainVisible);
            QCOMPARE(!workbench->isHidden(), workbenchVisible);
            if (toggle) {
                for (auto *action : window.findChildren<QAction *>())
                    if (menuActionName(action) == "Toolbar" || menuActionName(action) == "Workbench Toolbar")
                        action->trigger();
                QVERIFY(main->isHidden());
                QVERIFY(!workbench->isHidden());
            }
        };
        check(true, false, true);
        check(false, true, false);
    }

    void workspaceCloseSavingUnsavedTabs() {
        const auto maslin = qEnvironmentVariable("CPMIMAGE_MASLIN");
        if (maslin.isEmpty()) QSKIP("External Maslin corpus unavailable");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"),
                             qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}});
        workspace.show();
        auto *tabs = workspace.findChild<QTabWidget *>();
        QVERIFY(tabs);
        for (int i = 0; i < 4; ++i) {
            const auto source = temp.filePath(QString("XEROX-%1.TD0").arg(i));
            QVERIFY(QFile::copy(maslin + "/1995/sydex/xerox/820sys8s.td0", source));
            workspace.addSession().inspectImage(source, "ibm-3740");
            QTRY_COMPARE_WITH_TIMEOUT(tabs->tabText(i), QString("XEROX-%1.raw *").arg(i), 15000);
        }
        const bool nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
        const auto restore = qScopeGuard([nativeDisabled] {
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
        });
        QVERIFY(QDir(temp.path()).mkdir("saved"));
        const QDir destination(temp.filePath("saved"));
        QStringList saveDirectories;
        int savePrompts = 0;
        QTimer respond;
        connect(&respond, &QTimer::timeout, &workspace, [&] {
            if (auto *chooser = fileDialog()) {
                if (auto *filename = chooser->findChild<QLineEdit *>("fileNameEdit")) {
                    saveDirectories.append(chooser->directory().canonicalPath());
                    filename->setText(destination.filePath(QFileInfo(filename->text()).fileName()));
                    QMetaObject::invokeMethod(chooser, "accept");
                }
            } else if (auto *prompt = qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                if (auto *save = prompt->button(QMessageBox::Save)) {
                    ++savePrompts;
                    save->click();
                } else if (auto *yes = prompt->button(QMessageBox::Yes)) {
                    yes->click();
                }
            }
        });
        respond.start(20);
        QVERIFY(!workspace.close());
        QTRY_VERIFY_WITH_TIMEOUT(!workspace.isVisible(), 15000);
        QCOMPARE(savePrompts, 4);
        QCOMPARE(saveDirectories.size(), 4);
        for (const auto &directory : saveDirectories.mid(1))
            QCOMPARE(directory, destination.canonicalPath());
        QCOMPARE(tabs->count(), 0);
        for (int i = 0; i < 4; ++i)
            QCOMPARE(QFileInfo(destination.filePath(QString("XEROX-%1.raw").arg(i))).size(), qint64(256256));
    }

    void teleDiskImportSave() {
        const auto maslin = qEnvironmentVariable("CPMIMAGE_MASLIN");
        if (maslin.isEmpty()) QSKIP("External Maslin corpus unavailable");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto source = temp.filePath("XEROX.TD0");
        const auto destination = temp.filePath("XEROX.raw");
        QVERIFY(QFile::copy(maslin + "/1995/sydex/xerox/820sys8s.td0", source));
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"),
                             qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}});
        workspace.show();
        auto &window = workspace.addSession();
        window.inspectImage(source, "ibm-3740");
        auto *tabs = workspace.findChild<QTabWidget *>();
        QVERIFY(tabs);
        QTRY_COMPARE_WITH_TIMEOUT(tabs->tabText(tabs->currentIndex()),
                                  QString("XEROX.raw *"), 15000);
        QVERIFY(!QFile::exists(destination));

        QAction *save = nullptr;
        for (auto *action : window.findChildren<QAction *>())
            if (menuActionName(action) == "Save") save = action;
        QVERIFY(save && save->isEnabled());
        QString suggestion;
        QTimer confirm;
        connect(&confirm, &QTimer::timeout, &window, [&] {
            if (auto *chooser = fileDialog()) {
                if (auto *filename = chooser->findChild<QLineEdit *>("fileNameEdit")) {
                    suggestion = QFileInfo(filename->text()).fileName();
                    filename->setText(destination);
                    QMetaObject::invokeMethod(chooser, "accept");
                }
            } else if (auto *prompt = qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                if (auto *yes = prompt->button(QMessageBox::Yes)) yes->click();
                else prompt->reject();
            }
        });
        confirm.start(20);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        save->trigger();
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        QCOMPARE(suggestion, QString("XEROX.raw"));
        QTRY_COMPARE_WITH_TIMEOUT(tabs->tabText(tabs->currentIndex()),
                                  QString("XEROX.raw"), 15000);
        QCOMPARE(QFileInfo(destination).size(), qint64(256256));
    }

    void saveWorkflow() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto path = temp.filePath("test.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", path));
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
            qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(path, "ibm-3740", "raw");
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);
        QVERIFY(done.takeFirst()[0].toBool());
        auto findAction = [&](const QString &label) -> QAction * {
            for (auto *action : window.findChildren<QAction *>())
                if (menuActionName(action) == label) return action;
            return nullptr;
        };
        auto *save = findAction("Save");
        auto *saveAs = findAction("Save As…");
        auto *discard = findAction("Discard unsaved changes…");
        auto *remove = findAction("Delete…");
        QVERIFY(saveAs && discard && remove);
        QVERIFY(save);
        QTimer confirm;
        connect(&confirm, &QTimer::timeout, &window, [&] {
            auto *prompt = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            if (prompt) {
                if (auto *yes = prompt->button(QMessageBox::Yes)) yes->click();
                else prompt->reject();
            }
        });
        const auto destination = temp.filePath("copy.raw");
        connect(&confirm, &QTimer::timeout, &window, [&] {
            if (auto *chooser = fileDialog()) {
                if (auto *filename = chooser->findChild<QLineEdit *>("fileNameEdit")) {
                    filename->setText(destination);
                    QMetaObject::invokeMethod(chooser, "accept");
                }
            }
        });
        confirm.start(20);
        save->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError()));
        QVERIFY(QFile::exists(temp.filePath("test.FDF")));
        QVERIFY(!QFile::exists(temp.filePath("test.raw.BAK")));
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        saveAs->trigger();
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError()));
        QVERIFY(QFile::exists(destination));
        QVERIFY(window.windowTitle().contains("copy.raw"));
        const auto entries = window.entryCount();
        QVERIFY(entries > 0);
        window.selectEntry(0);
        remove->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError()));
        QCOMPARE(window.entryCount(), entries - 1);
        QVERIFY(window.windowTitle().endsWith("*"));
        discard->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(!done.isEmpty(),15000);
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError()));
        QCOMPARE(window.entryCount(), entries);
        QVERIFY(!window.windowTitle().endsWith("*"));
        QFile saved(destination), original(path);
        QVERIFY(saved.open(QIODevice::ReadOnly) && original.open(QIODevice::ReadOnly));
        QCOMPARE(saved.readAll(), original.readAll());
    }

    void rawLayoutHypothesisAndWeakEvidence() {
        QTemporaryDir temp;
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile defs(temp.filePath("diskdefs")); QVERIFY(defs.open(QIODevice::WriteOnly));
        defs.write("diskdef unfamiliar\n seclen 128\n tracks 8\n sectrk 8\n blocksize 1024\n maxdir 32\n boottrk 2\n skew 1\n os 2.2\nend\n"); defs.close();
        const auto path=temp.filePath("unknown.raw");
        QFile file(path); QVERIFY(file.open(QIODevice::WriteOnly)); file.write(QByteArray(8192,char(0xe5))); file.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));
        window.show(); QSignalSpy done(&window,&Window::completed);
        window.loadCatalogue(defs.fileName()); QVERIFY(done.wait(30000)); done.clear();
        QTimer poll; int stage=0; bool weak=false,invalidDisabled=false,selected=false;
        connect(&poll,&QTimer::timeout,&window,[&] {
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget()); if(!dialog)return;
            if(stage==0 && dialog->objectName()=="formatPicker") {
                auto *list=dialog->findChild<QListWidget *>("formatPickerList");
                auto *findings=dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics");
                weak=list && list->count()==1 && list->item(0)->text().contains("Weak match") && findings->toPlainText().contains("does not identify");
                stage=1; dialog->accept();
            } else if(stage==1 && dialog->objectName()=="formatPicker") {
                stage=6; dialog->reject();
            } else if(stage==2 && dialog->objectName()=="formatPicker") {
                stage=3; auto *button=dialog->findChild<QPushButton *>("formatPickerRawLayouts"); QTimer::singleShot(0,button,&QPushButton::click);
            } else if(stage==3 && dialog->objectName()=="rawLayoutHypothesis") {
                auto *buttons=dialog->findChild<QDialogButtonBox *>();
                invalidDisabled=!buttons->button(QDialogButtonBox::Ok)->isEnabled();
                dialog->findChild<QSpinBox *>("rawCylinders")->setValue(4);
                dialog->findChild<QSpinBox *>("rawSectors")->setValue(8);
                dialog->findChild<QSpinBox *>("rawSectorBytes")->setValue(128);
                stage=4; buttons->button(QDialogButtonBox::Ok)->click();
            } else if(stage==4 && dialog->objectName()=="formatPicker") {
                auto *list=dialog->findChild<QListWidget *>("formatPickerList");
                auto *findings=dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics");
                selected=list && list->count()==1 && findings->toPlainText().contains("RAW hypothesis") && findings->toPlainText().contains("side_major");
                stage=5; poll.stop(); dialog->accept();
            }
        }); poll.start(20);
        window.inspectImage(path); QVERIFY(done.wait(30000)); QVERIFY(weak); done.clear();
        window.inspectImage(path); QVERIFY(done.wait(30000)); QCOMPARE(stage,6); done.clear();
        QByteArray logical(8192,char(0xe5)); QByteArray entry(32,char(0));
        entry.replace(1,11,"TEST    BIN"); entry[15]=1; entry[16]=1;
        logical.replace(2048,32,entry); logical.replace(3072,128,QByteArray(128,'X'));
        QByteArray scan; for(int c=0;c<4;++c)for(int h=0;h<2;++h)scan+=logical.mid((h*4+c)*1024,1024);
        QVERIFY(file.open(QIODevice::WriteOnly|QIODevice::Truncate)); file.write(scan); file.close();
        stage=2; window.inspectImage(path); QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        QVERIFY(invalidDisabled); QVERIFY(selected); QCOMPARE(stage,5); QCOMPARE(window.entryCount(),1);
        QVERIFY(window.windowTitle().contains("unknown-interpreted.raw")); QVERIFY(window.windowTitle().endsWith("*"));
        QVERIFY(file.open(QIODevice::ReadOnly)); QCOMPARE(file.readAll(),scan);
    }

    void formatPickerRetainsRecognizedShortRaw() {
        QTemporaryDir temp;
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto path=temp.filePath("short.raw");
        QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",path));
        QFile image(path);QVERIFY(image.open(QIODevice::ReadWrite));
        QVERIFY(image.resize(image.size()-128));image.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("definitions"));
        window.show();QSignalSpy done(&window,&Window::completed);
        QFile catalogue(temp.filePath("diskdefs"));QVERIFY(catalogue.open(QIODevice::WriteOnly));
        for(const auto &[id,tracks]:QList<QPair<QByteArray,int>>{{"ibm-3740",77},{"z-larger",80},{"too-small",70}})
            catalogue.write("diskdef "+id+"\n seclen 128\n tracks "+QByteArray::number(tracks)
                +"\n sectrk 26\n blocksize 1024\n maxdir 64\n skew 6\n bootsec 52\n os 2.2\nend\n");
        catalogue.close();
        window.loadCatalogue(catalogue.fileName());QVERIFY(done.wait(30000));QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        bool checked=false;QTimer poll;
        connect(&poll,&QTimer::timeout,&window,[&] {
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");
            if(!list || !list->count())return;
            // Wait for asynchronous compatibility results, not the initial catalogue.
            if(!list->item(0)->data(Qt::UserRole).toJsonObject()["compatibility"].isObject())return;
            poll.stop();const auto close=qScopeGuard([dialog]{dialog->reject();});
            auto *group=dialog->findChild<QComboBox *>();QVERIFY(group);QCOMPARE(group->currentIndex(),0);
            QVERIFY(list->currentItem());
            QCOMPARE(list->currentItem()->data(Qt::UserRole).toJsonObject()["id"].toString(),QString("ibm-3740"));
            const auto row=list->currentItem()->data(Qt::UserRole).toJsonObject();
            QVERIFY(row["compatibility"].toObject()["reason"].toString().contains("nominal extent mismatch"));
            for(int i=0;i<list->count();++i)
                QVERIFY(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]!="too-small");
            checked=true;
        });
        poll.start(20);window.inspectImage(path);QVERIFY(done.wait(35000));poll.stop();QVERIFY(checked);
        QVERIFY(!done.takeFirst().first().toBool());QCOMPARE(window.entryCount(),0);
        QVERIFY(image.open(QIODevice::ReadOnly));QCOMPARE(image.size(),qint64(256128));
    }

    void formatPickerExplainsRankAndRejection() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile catalogue(temp.filePath("diskdefs"));
        QVERIFY(catalogue.open(QIODevice::WriteOnly));
        for (const auto &[id, tracks] : QList<QPair<QByteArray, int>>{
                 {"alpha", 77}, {"beta", 77}, {"larger", 80}, {"too-small", 70}}) {
            catalogue.write("diskdef " + id + "\n seclen 128\n tracks " + QByteArray::number(tracks)
                            + "\n sectrk 26\n blocksize 1024\n maxdir 64\n skew 6\n bootsec 52\n os 2.2\nend\n");
        }
        catalogue.close();
        const auto path = temp.filePath("short.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", path));
        QFile image(path);
        QVERIFY(image.open(QIODevice::ReadWrite));
        QVERIFY(image.resize(image.size() - 128));
        image.close();

        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, temp.filePath("settings.ini"), temp.filePath("definitions"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.loadCatalogue(catalogue.fileName());
        QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst().first().toBool());

        QTimer poll;
        bool checked = false;
        connect(&poll, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            poll.stop();
            const auto close = qScopeGuard([dialog] { dialog->reject(); });
            auto *list = dialog->findChild<QListWidget *>("formatPickerList");
            auto *findings = dialog->findChild<QPlainTextEdit *>("formatPickerDiagnostics");
            auto *group = dialog->findChild<QComboBox *>();
            QVERIFY(list && findings && group);
            group->setCurrentIndex(1);
            QCOMPARE(list->count(), 4);
            const auto alpha=formatItems(list, "alpha");QCOMPARE(alpha.size(),1);list->setCurrentItem(alpha.first());
            QVERIFY(findings->isReadOnly());
            QVERIFY(findings->toPlainText().contains("Candidate 1 of 3"));
            QVERIFY(findings->toPlainText().contains("equal evidence are ordered by format ID"));
            QVERIFY(findings->toPlainText().contains("128 bytes short"));
            QVERIFY(findings->toPlainText().contains("CP/M directory readable"));
            const auto larger = formatItems(list, "larger");
            QCOMPARE(larger.size(), 1);
            list->setCurrentItem(larger.first());
            QVERIFY(findings->toPlainText().contains("Ranks below beta because fewer missing bytes rank higher"));
            group->setCurrentIndex(1);
            const auto rejected = formatItems(list, "too-small");
            QCOMPARE(rejected.size(), 1);
            list->setCurrentItem(rejected.first());
            QVERIFY(findings->toPlainText().startsWith("The image size does not fit this format"));
            QCOMPARE(findings->verticalScrollBar()->value(), 0);
            QVERIFY(findings->toPlainText().contains("Not an automatic recognition candidate"));
            QVERIFY(findings->toPlainText().contains("RAW image size disagrees"));
            checked = true;
        });
        poll.start(20);
        window.inspectImage(path);
        QVERIFY(done.wait(30000));
        QVERIFY(checked);
        QVERIFY(!done.takeFirst().first().toBool());
    }

    void morrowRawAmbiguityStillAllowsVerifiedChoice() {
        const auto path=qEnvironmentVariable("CPMWB_MORROW_RAW");if(path.isEmpty())QSKIP("Morrow historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;bool warning=false;for(auto *label:dialog->findChildren<QLabel *>())if(label->text().contains("first row is not an identification"))warning=true;
            if(!warning){poll.stop();dialog->reject();return;}
            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="mordsdd") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),36);
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="DUMP.COM")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("DUMP.COM"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("DUMP.COM"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("9a99911c0fe0aaec22fdec61b1b2b03dd012ea12d20cc17f21c6f6d9c5399fe3"));
    }

    void td143CorrectedDefinitionReadsAllFiles() {
        const auto path=qEnvironmentVariable("CPMWB_TD143");if(path.isEmpty())QSKIP("TD143 historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="td143ssdd8") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),98);
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="OSMASTER.SYS")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("OSMASTER.SYS"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("OSMASTER.SYS"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("f601368a323fd46fab40e01ebd4149eea63c72195a914c8de635352010f8f4e4"));
    }

    void candidateBatchReads_data() {
        QTest::addColumn<QString>("name");QTest::addColumn<QString>("type");QTest::addColumn<QString>("definition");QTest::addColumn<int>("files");QTest::addColumn<QString>("exportName");QTest::addColumn<QByteArray>("expectedHash");
        const auto path=qEnvironmentVariable("CPMWB_CANDIDATE_MANIFEST");if(path.isEmpty())QSKIP("Historical batch manifest not configured");
        QFile manifest(path);QVERIFY(manifest.open(QIODevice::ReadOnly));const auto rows=QJsonDocument::fromJson(manifest.readAll()).array();QCOMPARE(rows.size(),8);
        for(const auto &value:rows){const auto row=value.toObject();for(const auto &type:{QString("td0"),QString("imd"),QString("raw")}){
            const auto label=row["name"].toString()+"-"+type;QTest::newRow(qPrintable(label))<<row["name"].toString()<<type<<row["format"].toString()<<row["files"].toInt()<<row["gui_file"].toString()<<row["gui_sha256"].toString().toLatin1();
        }}
    }
    void candidateBatchReads() {
        QFETCH(QString,name);QFETCH(QString,type);QFETCH(QString,definition);QFETCH(int,files);QFETCH(QString,exportName);QFETCH(QByteArray,expectedHash);
        QTemporaryDir temp;const auto path=qEnvironmentVariable("CPMWB_CANDIDATE_DIR")+"/"+definition+"/"+name+"/"+name+"."+type;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"),temp.filePath("formats"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool chose=false,ranked=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;
            ranked=list->count() && list->item(0)->data(Qt::UserRole).toJsonObject()["id"].toString()==definition;
            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"].toString()==definition){list->setCurrentRow(i);chose=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY2(chose,qPrintable(window.lastError()));QVERIFY(ranked);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        window.findChild<QListWidget *>("userAreas")->setCurrentRow(0);QCOMPARE(window.entryCount(),files);
        if(name.startsWith("cpm"))QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        auto *table=window.findChild<QTableWidget *>("fileList");QVERIFY(table);int selected=-1;for(int row=0;row<table->rowCount();++row)if(table->item(row,0)->data(Qt::UserRole).toString()==exportName)selected=row;QVERIFY(selected>=0);
        window.selectEntry(selected);window.exportFile(temp.filePath("verified.bin"));QVERIFY(done.wait(15000));QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QFile output(temp.filePath("verified.bin"));QVERIFY(output.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(output.readAll(),QCryptographicHash::Sha256).toHex(),expectedHash);
    }

    void necApcMixedBootDefinitionReadsAllFiles() {
        const auto path=qEnvironmentVariable("CPMWB_NEC_APC");if(path.isEmpty())QSKIP("NEC APC historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="nec-apc-turbodos") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),116);if(!path.endsWith(".raw"))QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="OSMASTER.SYS")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("OSMASTER.SYS"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("OSMASTER.SYS"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("7740dfe6aab113e2ad1679b793475e2ae0cfceeaf510423b2c9bf46d95d6ae2c"));
    }

    void legacyMorrowTd0OpensWithWarning() {
        const auto path=qEnvironmentVariable("CPMWB_MD2_TD0");if(path.isEmpty())QSKIP("Morrow historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;bool warning=false;for(auto *label:dialog->findChildren<QLabel *>())if(label->text().contains("without its final marker"))warning=true;
            if(!warning){poll.stop();dialog->reject();return;}
            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="morsddd") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),23);
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="SYSGEN.COM")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("SYSGEN.COM"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("SYSGEN.COM"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("4429760be4532be7d8d05fbd4c136f4c3f7c84cf2a3a7cfc6217232888193a3f"));
    }

    void pcwEmptyTailOpensReadOnly() {
        const auto path=qEnvironmentVariable("CPMWB_PCW9512");if(path.isEmpty())QSKIP("Morrow historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="pcw") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),25);QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="PIP.COM")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("PIP.COM"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("PIP.COM"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("acce36279b73ffd71b4b056ca3dbcdea39f2748d0f0b1445733b8e44298f767b"));
    }

    void incompleteCaptureRecoveryExportsFilesAndBoot() {
        const auto path=qEnvironmentVariable("CPMWB_RM_RECOVERY");if(path.isEmpty())QSKIP("RM historical capture not configured");QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool reviewed=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]=="rm-sd") {list->setCurrentRow(i);reviewed=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(30000));poll.stop();QVERIFY(reviewed);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));QCOMPARE(window.entryCount(),21);window.findChild<QListWidget *>("userAreas")->setCurrentRow(0);QCOMPARE(window.entryCount(),24);window.findChild<QListWidget *>("userAreas")->setCurrentRow(1);QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int dump=-1;for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()=="PIP.COM")dump=row;QVERIFY(dump>=0);window.selectEntry(dump);window.exportFile(temp.filePath("PIP.COM"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile result(temp.filePath("PIP.COM"));QVERIFY(result.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(result.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("bd4b427bb45bab737efa40a1fc9132db5a8931eb5522ec1574e085820c2f3db6"));
        bool checkedInfo=false;QTimer information;
        connect(&information,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog)return;
            auto *text=dialog->findChild<QTextEdit *>("imageInformationText");if(!text)return;
            checkedInfo=text->toPlainText().contains("Read-only recovery: 24 intact files") && text->toPlainText().contains("not a complete disk image") && !dialog->findChild<QPushButton *>("checkEditableConversion");
            dialog->accept();
        });information.start(10);window.findChild<QAction *>("imageInformationAction")->trigger();information.stop();QVERIFY(checkedInfo);
        const bool nativeDisabled=QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,true);const auto restoreNative=qScopeGuard([&]{QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,nativeDisabled);});QTimer picker;bool choseDestination=false;
        connect(&picker,&QTimer::timeout,&window,[&]{
            auto *dialog=fileDialog();if(!dialog)return;
            if(auto *filename=dialog->findChild<QLineEdit *>("fileNameEdit")){filename->setText(temp.filePath("BOOT.raw"));choseDestination=true;QMetaObject::invokeMethod(dialog,"accept");}
        });QTimer watchdog;watchdog.setSingleShot(true);connect(&watchdog,&QTimer::timeout,&window,[&]{if(auto *dialog=fileDialog())dialog->reject();});watchdog.start(10000);picker.start(10);window.findChild<QAction *>("systems_export")->trigger();watchdog.stop();picker.stop();QVERIFY(choseDestination);QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());
        QFile boot(temp.filePath("BOOT.raw"));QVERIFY(boot.open(QIODevice::ReadOnly));QCOMPARE(boot.size(),qint64(6144));QCOMPARE(QCryptographicHash::hash(boot.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("bde9d2322c271b249211524972f86c88af3e006a29ce28f37b602577676b598e"));
    }

    void unmatchedLobo3DetectionReturnsBeforeDeadline() {
        const auto path=qEnvironmentVariable("CPMWB_LCPM30A_TD0");if(path.isEmpty())QSKIP("Lobo CP/M 3 capture not configured");
        QTemporaryDir temp;Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);bool chose=false;QTimer poll;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            chose=true;poll.stop();dialog->reject();
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(35000));poll.stop();QVERIFY2(chose,qPrintable(window.lastError()));QVERIFY(!window.lastError().contains("cancellation"));QCOMPARE(window.entryCount(),0);
    }

    void loboCaptureDoesNotBecomeAnUnrelatedFormat_data() {
        QTest::addColumn<QString>("container");for(const auto &type:{QString("td0"),QString("imd"),QString("raw")})QTest::newRow(qPrintable(type))<<type;
    }
    void loboCaptureDoesNotBecomeAnUnrelatedFormat() {
        if(qEnvironmentVariable("CPMWB_LCPM_TD0").isEmpty())QSKIP("Lobo capture not configured");
        QFETCH(QString,container);QTemporaryDir temp;const auto original=qEnvironmentVariable("CPMWB_LCPM_TD0");const auto path=QFileInfo(original).path()+"/lcpm22."+container;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);bool checked=false;QTimer poll;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            poll.stop();const auto close=qScopeGuard([dialog]{dialog->reject();});auto *group=dialog->findChild<QComboBox *>();auto *list=dialog->findChild<QListWidget *>("formatPickerList");QVERIFY(group && list);group->setCurrentIndex(0);
            if(container=="raw") {QVERIFY(list->count()>0);for(int row=0;row<list->count();++row)QVERIFY(list->item(row)->text().contains("Weak match"));}
            else QCOMPARE(list->count(),0);
            checked=true;
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(60000));poll.stop();QVERIFY(checked);QVERIFY(!done.takeFirst().first().toBool());QCOMPARE(window.entryCount(),0);
    }

    void kayproHeadZeroReadonlyWindow_data() {
        QTest::addColumn<QString>("container");QTest::newRow("td0")<<QString("td0");QTest::newRow("imd")<<QString("imd");
    }
    void kayproHeadZeroReadonlyWindow() {
        if(qEnvironmentVariable("CPMWB_KPIV_TD0").isEmpty())QSKIP("Kaypro IV historical capture not configured");
        QFETCH(QString,container);QTemporaryDir temp;
        auto path=qEnvironmentVariable("CPMWB_KPIV_TD0");path=QFileInfo(path).path()+"/kpivdsdd."+container;
        QFile source(path);QVERIFY(source.open(QIODevice::ReadOnly));const auto original=source.readAll();source.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);
        QTimer picker;connect(&picker,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;
            for(int row=0;row<list->count();++row)if(list->item(row)->data(Qt::UserRole).toJsonObject()["id"]=="kpiv") {list->setCurrentRow(row);picker.stop();dialog->accept();return;}
        });picker.start(20);window.inspectImage(path);QVERIFY(done.wait(60000));picker.stop();QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        QCOMPARE(window.entryCount(),30);QVERIFY(window.windowTitle().contains("read-only"));
        QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        window.selectEntry(0);window.exportFile(temp.filePath("first.bin"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QVERIFY(QFileInfo(temp.filePath("first.bin")).size()>0);
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),original);QVERIFY(window.close());
    }

    void extensionOnlyNamesReachWindow_data() {
        QTest::addColumn<QString>("container");QTest::addColumn<QString>("format");
        QTest::newRow("synthetic-raw")<<QString("synthetic")<<QString("ibm-3740");
        if(!qEnvironmentVariable("CPMWB_CPM86_TD0").isEmpty())
            for(const auto &type:{QString("td0"),QString("imd"),QString("raw")})
                for(const auto &definition:{QString("ibmpc-514ds"),QString("eagle-pc-320")}) {
                    if(type=="raw" && definition=="eagle-pc-320")continue;
                    QTest::newRow(qPrintable(type+"-"+definition))<<type<<definition;
                }
    }
    void extensionOnlyNamesReachWindow() {
        QFETCH(QString,container);QFETCH(QString,format);
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QString path=qEnvironmentVariable("CPMWB_CPM86_TD0");
        QByteArray original;
        if(container=="synthetic") {
            QFile fixture(root+"/fixtures/ibm3740-empty.raw");QVERIFY(fixture.open(QIODevice::ReadOnly));original=fixture.readAll();
            QByteArray entry(32,char(0));entry.replace(1,11,"        LIB");original.replace(6656,32,entry);
            path=temp.filePath("extension.raw");QFile source(path);QVERIFY(source.open(QIODevice::WriteOnly));source.write(original);source.close();
        } else {
            path=QFileInfo(path).path()+"/cpm86-11."+container;QFile source(path);QVERIFY(source.open(QIODevice::ReadOnly));original=source.readAll();
        }
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"));window.show();
        QSignalSpy done(&window,&Window::completed);QTimer picker;bool chose=false;
        connect(&picker,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;
            for(int index=0;index<list->count();++index)
                if(list->item(index)->data(Qt::UserRole).toJsonObject()["id"].toString()==format) {
                    list->setCurrentRow(index);chose=true;picker.stop();dialog->accept();return;
                }
        });
        if(container=="synthetic")window.openImage(path,format,"raw");
        else {picker.start(20);window.inspectImage(path);}
        QVERIFY(done.wait(60000));picker.stop();QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        QCOMPARE(window.entryCount(),container=="synthetic"?1:21);
        if(container=="td0" || container=="imd")QVERIFY(chose);
        auto *files=window.findChild<QTableWidget *>("fileList");QVERIFY(files);int extensionRow=-1;
        for(int row=0;row<files->rowCount();++row)if(files->item(row,0)->text()==".LIB")extensionRow=row;
        QVERIFY(extensionRow>=0);window.selectEntry(extensionRow);window.exportFile(temp.filePath("exported.lib"));
        QVERIFY(done.wait(15000));QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        QFile exported(temp.filePath("exported.lib"));QVERIFY(exported.open(QIODevice::ReadOnly));QCOMPARE(exported.size(),0);
        QFile source(path);QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),original);
    }

    void nearMatchPickerOpensPrivateReadOnlyLayout() {
        QTemporaryDir temp;const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile defs(temp.filePath("diskdefs"));QVERIFY(defs.open(QIODevice::WriteOnly));
        defs.write("diskdef unfamiliar-format\n seclen 128\n tracks 8\n sectrk 8\n blocksize 1024\n maxdir 32\n boottrk 3\n skew 1\n os 2.2\nend\n");defs.close();
        QByteArray raw(8192,char(0xe5)),entry(32,char(0));entry.replace(1,11,"TEST    BIN");entry[15]=1;entry[16]=1;raw.replace(2048,32,entry);raw.replace(3072,128,QByteArray(128,'X'));
        QFile source(temp.filePath("unknown.raw"));QVERIFY(source.open(QIODevice::WriteOnly));source.write(raw);source.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"));window.show();QSignalSpy done(&window,&Window::completed);
        window.loadCatalogue(defs.fileName());QVERIFY(done.wait(30000));QVERIFY(done.takeFirst().first().toBool());
        bool checked=false;QTimer poll;
        connect(&poll,&QTimer::timeout,&window,[&]{
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;
            poll.stop();const auto close=qScopeGuard([dialog]{dialog->accept();});
            auto *list=dialog->findChild<QListWidget *>("formatPickerList");auto *review=dialog->findChild<QPushButton *>("formatPickerEditor");auto *buttons=dialog->findChild<QDialogButtonBox *>();
            QVERIFY(list && list->count()>0 && review && buttons);QCOMPARE(review->text(),QString("Review Candidate…"));QVERIFY(review->isEnabled());QVERIFY(buttons->button(QDialogButtonBox::Open)->isEnabled());QCOMPARE(buttons->button(QDialogButtonBox::Open)->text(),QString("Open read-only"));checked=true;
        });poll.start(20);window.inspectImage(source.fileName());QVERIFY(done.wait(60000));QVERIFY(checked);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        QCOMPARE(window.entryCount(),1);QVERIFY(window.windowTitle().contains("read-only"));QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());
        window.selectEntry(0);window.exportFile(temp.filePath("read.bin"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());
        QFile exported(temp.filePath("read.bin"));QVERIFY(exported.open(QIODevice::ReadOnly));QCOMPARE(exported.readAll(),QByteArray(128,'X'));
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),raw);
    }

    void qualifiedHistoricalCaptureReads_data() {
        QTest::addColumn<QString>("type");
        for(const auto &type:{QString("td0"),QString("imd"),QString("raw")})QTest::newRow(qPrintable(type))<<type;
    }
    void qualifiedHistoricalCaptureReads() {
        QFETCH(QString,type);
        const auto source=qEnvironmentVariable("CPMWB_QUALIFIED_SOURCE");
        const auto manifest=qEnvironmentVariable("CPMWB_QUALIFIED_PROOF");
        if(source.isEmpty() || manifest.isEmpty())QSKIP("Qualified historical capture not configured");
        QFile proofFile(manifest);QVERIFY(proofFile.open(QIODevice::ReadOnly));QJsonObject proof;
        for(const auto &value:QJsonDocument::fromJson(proofFile.readAll()).array())if(value.toObject()["name"]==QFileInfo(source).completeBaseName())proof=value.toObject();
        QVERIFY(!proof.isEmpty());const auto path=QFileInfo(source).path()+"/"+QFileInfo(source).completeBaseName()+"."+type;
        QFile original(path);QVERIFY(original.open(QIODevice::ReadOnly));const auto before=original.readAll();original.close();QTemporaryDir temp;
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"),temp.filePath("formats"));
        window.show();QSignalSpy done(&window,&Window::completed);QTimer poll;bool chose=false;
        connect(&poll,&QTimer::timeout,&window,[&]{auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());if(!dialog || dialog->objectName()!="formatPicker")return;auto *list=dialog->findChild<QListWidget *>("formatPickerList");if(!list)return;
            for(int i=0;i<list->count();++i)if(list->item(i)->data(Qt::UserRole).toJsonObject()["id"]==proof["format"]){list->setCurrentRow(i);chose=true;poll.stop();dialog->accept();return;}
        });poll.start(20);window.inspectImage(path);QVERIFY(done.wait(60000));poll.stop();QVERIFY(chose);QVERIFY2(done.takeFirst().first().toBool(),qPrintable(window.lastError()));
        bool readOnly=false;for(const auto &value:proof["sources"].toArray())if(value.toObject()["container"]==type)readOnly=value.toObject()["read_only_view"].isObject();
        QCOMPARE(window.windowTitle().contains("read-only"),readOnly);if(readOnly)QVERIFY(!window.findChild<QPushButton *>("toolbarSave")->isEnabled());window.findChild<QListWidget *>("userAreas")->setCurrentRow(0);QCOMPARE(window.entryCount(),proof["files"].toInt());
        auto *table=window.findChild<QTableWidget *>("fileList");QVERIFY(table);int selected=-1;for(int row=0;row<table->rowCount();++row)if(table->item(row,0)->data(Qt::UserRole).toString()==proof["gui_file"].toString())selected=row;QVERIFY(selected>=0);
        window.selectEntry(selected);window.exportFile(temp.filePath("verified.bin"));QVERIFY(done.wait(15000));QVERIFY(done.takeFirst().first().toBool());QFile exported(temp.filePath("verified.bin"));QVERIFY(exported.open(QIODevice::ReadOnly));QCOMPARE(QCryptographicHash::hash(exported.readAll(),QCryptographicHash::Sha256).toHex(),proof["gui_sha256"].toString().toLatin1());
        QVERIFY(original.open(QIODevice::ReadOnly));QCOMPARE(original.readAll(),before);
    }

    void scopedFilesystemViewDisablesWriting() {
        QTemporaryDir temp;
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile fixture(root+"/fixtures/ibm3740-independent.raw");
        QVERIFY(fixture.open(QIODevice::ReadOnly));const auto raw=fixture.readAll();
        QByteArray image("IMD scoped read-only test\x1a");
        for(int track=0;track<77;++track){
            image.append(char(0));image.append(char(track));image.append(char(0));image.append(char(26));image.append(char(0));
            for(int sector=1;sector<=26;++sector)image.append(char(sector));
            for(int sector=0;sector<26;++sector){image.append(char(1));image.append(raw.mid(track*3328+sector*128,128));}
        }
        for(int value:{0,77,0,1,0,1,2,90})image.append(char(value));
        QFile source(temp.filePath("extra.imd"));QVERIFY(source.open(QIODevice::WriteOnly));source.write(image);source.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),60000,2000,{},temp.filePath("settings.ini"));
        window.show();QSignalSpy done(&window,&Window::completed);
        window.openImage(source.fileName(),"ibm-3740","imd");QVERIFY(done.wait(60000));QVERIFY(done.takeFirst().first().toBool());
        QVERIFY(window.entryCount()>0);QVERIFY(window.windowTitle().contains("read-only"));
        for(auto *menu:window.findChildren<QMenu *>())QMetaObject::invokeMethod(menu,"aboutToShow",Qt::DirectConnection);
        for(auto *action:window.findChildren<QAction *>())
            if(menuActionName(action)=="Save" || menuActionName(action)=="Save As…" || menuActionName(action)=="Delete…")QVERIFY(!action->isEnabled());
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),image);QVERIFY(window.close());
    }

    void formatPickerOffersCheckedGeometryForReadOnlyOpen() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile catalogue(temp.filePath("diskdefs"));
        QVERIFY(catalogue.open(QIODevice::WriteOnly));
        catalogue.write("diskdef only-ibm\n seclen 128\n tracks 77\n sectrk 26\n"
                        " blocksize 1024\n maxdir 64\n skew 6\n bootsec 52\n os 2.2\nend\n");
        catalogue.close();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 60000, 2000, {}, temp.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.loadCatalogue(catalogue.fileName());
        QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst().first().toBool());

        QTimer poll;
        bool checked = false;
        connect(&poll, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            poll.stop();
            const auto close = qScopeGuard([dialog] { dialog->reject(); });
            auto *list = dialog->findChild<QListWidget *>("formatPickerList");
            auto *review = dialog->findChild<QPushButton *>("formatPickerEditor");
            auto *buttons = dialog->findChild<QDialogButtonBox *>();
            QVERIFY(list && review && buttons);
            QVERIFY(list->count() > 1);
            QVERIFY(list->currentItem()->text().contains("-byte blocks"));
            QVERIFY(!list->currentItem()->text().contains("candidate-"));
            QVERIFY(review->isEnabled());
            QCOMPARE(review->text(), QString("Review Candidate…"));
            // Geometry-search rows now carry a complete extraction proof and
            // a session-bound token. They can open privately without saving a definition.
            QVERIFY(buttons->button(QDialogButtonBox::Open)->isEnabled());
            checked = true;
        });
        poll.start(20);
        window.inspectImage(root + "/fixtures/ampro200-independent.dsk");
        QVERIFY(done.wait(60000));
        QVERIFY(checked);
        QVERIFY(!done.takeFirst().first().toBool());
    }

    void rememberedLayoutAlias() {
        QTemporaryDir temp;
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto path = temp.filePath("legacy.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", path));
        QFile image(path);
        QVERIFY(image.open(QIODevice::ReadOnly));
        const auto fingerprint = QString::fromLatin1(QCryptographicHash::hash(image.readAll(), QCryptographicHash::Sha256).toHex());
        image.close();
        const auto key = "imageFormats/" + QString::fromLatin1(QCryptographicHash::hash(
            (QDir::cleanPath(path) + '\n' + root + "/fixtures/diskdefs").toUtf8(), QCryptographicHash::Sha256).toHex());
        QSettings saved(temp.filePath("settings.ini"), QSettings::IniFormat);
        saved.setValue(key, QStringList{fingerprint, "zen9",
            "61f4b95d3ec86e8369cdb22440abf7aa997cb7672695360bac12c8b9c8c259c8", "raw"});
        saved.setValue("formatFavorites", QStringList{"zen9"});
        saved.sync();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON","python3"), qEnvironmentVariable("CPMIMAGE_HELPER"),
                      30000, 2000, {}, saved.fileName(), temp.filePath("definitions"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        bool reopened = false, favorite = false;
        QTimer poll;
        connect(&poll, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            if (reopened) {
                dialog->findChild<QComboBox *>()->setCurrentIndex(4);
                auto *list = dialog->findChild<QListWidget *>("formatPickerList");
                favorite = list->count() == 1 && list->item(0)->data(Qt::UserRole).toJsonObject()["id"] == "ibm-3740";
            }
            dialog->reject();
        });
        poll.start(20);
        window.inspectImage(path);
        QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(window.lastError()));
        auto *format = window.findChild<QPushButton *>("chooseFormat");
        QCOMPARE(format->text(), QString("zen9"));
        reopened = true;
        format->click();
        QVERIFY(favorite);
    }

    void formatSelection() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto path = temp.filePath("test.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", path));
        auto window = std::make_unique<Window>(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
            qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, QString(), temp.filePath("settings.ini"));
        window->show();
        QSignalSpy done(window.get(), &Window::completed);
        window->loadCatalogue();
        QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window->lastError()));

        QTimer picker;
        bool chose = false;
        connect(&picker, &QTimer::timeout, window.get(), [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            auto *group = dialog->findChild<QComboBox *>();
            auto *search = dialog->findChild<QLineEdit *>();
            auto *list = dialog->findChild<QListWidget *>();
            group->setCurrentIndex(1);
            search->setText("ibm");
            search->setFocus();
            QTest::keyClick(search, Qt::Key_Down);
            const auto firstRow = list->currentRow();
            QTest::keyClick(list, Qt::Key_Down);
            const bool keyboardNavigation = dialog->focusWidget() == list && list->currentRow() == firstRow + 1;
            search->setText("ibm-3740");
            const auto exact = formatItems(list, "ibm-3740");
            chose = keyboardNavigation && exact.size() == 1;
            if (chose) list->setCurrentItem(exact.first());
            for (auto *button : dialog->findChildren<QPushButton *>())
                if (button->text() == "Toggle favorite") button->click();
            dialog->accept();
            picker.stop();
        });
        picker.start(20);
        window->inspectImage(path);
        QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window->lastError()));
        QVERIFY(chose);
        const auto *source = window->findChild<QLabel *>("imageName");
        QCOMPARE(source->text(), QString("test.raw"));
        auto *format = window->findChild<QPushButton *>("chooseFormat");
        QCOMPARE(format->text(), QString("ibm-3740"));
        QSettings saved(temp.filePath("settings.ini"), QSettings::IniFormat);
        QCOMPARE(saved.value("formatFavorites").toStringList(), QStringList{"ibm-3740"});

        // Reopening uses the remembered choice and skips the picker.
        window->inspectImage(path);
        QVERIFY(done.wait(30000));
        QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window->lastError()));

        // Keep a real unsaved import through the incompatible selection and popup.
        const auto pendingPath = temp.filePath("UNSAVED.BIN");
        QFile pendingFile(pendingPath); QVERIFY(pendingFile.open(QIODevice::WriteOnly));
        pendingFile.write(QByteArray(128, 'U')); pendingFile.close();
        QTimer approveImport;
        connect(&approveImport, &QTimer::timeout, window.get(), [&] {
            if(auto *confirm=qobject_cast<QMessageBox *>(QApplication::activeModalWidget());confirm && confirm->text().contains("Edit the private working image"))confirm->button(QMessageBox::Yes)->click();
            if (auto *review = qobject_cast<QDialog *>(QApplication::activeModalWidget()))
                if (review->windowTitle() == "Review import") review->accept();
        });
        approveImport.start(20);
        window->importFiles({pendingPath});
        QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst()[0].toBool());
        approveImport.stop();
        QVERIFY(window->windowTitle().endsWith(" *"));
        // An incompatible reinterpretation warns and preserves the existing document.
        QTimer::singleShot(50, window.get(), [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            dialog->findChild<QComboBox *>()->setCurrentIndex(1);
            dialog->findChild<QLineEdit *>()->setText("apple-do");
            dialog->accept();
        });
        bool warned = false;
        QTimer dismiss;
        connect(&dismiss, &QTimer::timeout, window.get(), [&] {
            auto *warning = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            if (warning && warning->objectName() == "incompatibleFormatWarning") {
                warned = true;
                warning->button(QMessageBox::Ok)->click();
                dismiss.stop();
            }
        });
        dismiss.start(20);
        const int previousEntries = window->entryCount();
        const auto previousTitle = window->windowTitle();
        format->click();
        QVERIFY(done.wait(30000));
        QVERIFY(!done.takeFirst()[0].toBool());
        QVERIFY(warned);
        QCOMPARE(source->text(), QString("test.raw"));
        QCOMPARE(format->text(), QString("ibm-3740"));
        QCOMPARE(window->windowTitle(), previousTitle);
        QVERIFY(format->isEnabled());
        QCOMPARE(window->entryCount(), previousEntries);
        QTimer::singleShot(50, window.get(), [&] {
            auto *picker = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            QVERIFY(picker); picker->reject();
        });
        format->click();
        QCOMPARE(done.size(), 1); QVERIFY(!done.takeFirst()[0].toBool());
        QCOMPARE(window->windowTitle(), previousTitle);
        QCOMPARE(window->entryCount(), previousEntries);
        auto *files = window->findChild<QTableWidget *>("fileList");
        int retained = -1;
        for (int row = 0; row < files->rowCount(); ++row)
            if (files->item(row, 0)->text() == "UNSAVED.BIN") retained = row;
        QVERIFY(retained >= 0); files->selectRow(retained);
        QTRY_VERIFY(format->isEnabled());
        const auto exportedPath = temp.filePath("retained.bin");
        window->exportFile(exportedPath);
        QVERIFY(done.wait(30000)); QVERIFY(done.takeFirst()[0].toBool());
        QFile exported(exportedPath); QVERIFY(exported.open(QIODevice::ReadOnly));
        QCOMPARE(exported.readAll(), QByteArray(128, 'U'));
    }

    void exportPlanning() {
        QTemporaryDir dir; QVERIFY(dir.isValid());
        FilenamePolicy policy;
        auto entry=[](const QString &name){return QJsonObject{{"name",name},{"size",128}};};
        auto plan=planExport({entry("00SIG/M.LIB"),entry("00A:B.TXT")},dir.path(),3,policy);
        QVERIFY(plan.error.isEmpty()); QCOMPARE(plan.items.size(),2);
        QVERIFY(plan.items[0].destination.endsWith("/3/SIG_M.LIB"));
        QVERIFY(!QDir(dir.filePath("3")).exists()); // Preflight has no side effects.
        QVERIFY(!planExport({entry("00A/B.TXT"),entry("00A_B.TXT")},dir.path(),3,policy).error.isEmpty());
        QVERIFY(!planExport({entry("00A|B.TXT")},dir.path(),3,policy).error.isEmpty());
        QVERIFY(!planExport({entry("00CON.TXT")},dir.path(),3,policy).error.isEmpty());
        QFile existing(dir.filePath("binary.bin")); QVERIFY(existing.open(QIODevice::WriteOnly));existing.write("keep");existing.close();
        plan=planExport({entry("00BINARY.BIN")},dir.path(),-1,policy);
        QCOMPARE(plan.conflicts,QStringList{"BINARY.BIN"}); QVERIFY(plan.items[0].exists);
        QFile numbered(dir.filePath("3"));QVERIFY(numbered.open(QIODevice::WriteOnly));numbered.close();
        QVERIFY(!planExport({},dir.path(),3,policy).error.isEmpty());
    }
    void batchExportWorkflows() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile original(root+"/fixtures/ibm3740-independent.raw");QVERIFY(original.open(QIODevice::ReadOnly));
        auto bytes=original.readAll(); bytes[6656+32]=0;bytes.replace(6656+33,8,"SMALL   ");bytes[6656+64]=0;
        QTemporaryDir temp; QVERIFY(temp.isValid());
        QFile image(temp.filePath("batch.raw"));QVERIFY(image.open(QIODevice::WriteOnly));image.write(bytes);image.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"));
        QSignalSpy done(&window,&Window::completed);
        window.openImage(image.fileName(),"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *files=window.findChild<QTableWidget *>("fileList");files->selectAll();
        QTemporaryDir output;QVERIFY(output.isValid());
        window.exportSelection(output.path());QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(QDir(output.path()).entryList(QDir::Files).size(),3);
        QFile binary(output.filePath("BINARY.BIN"));QVERIFY(binary.open(QIODevice::ReadOnly));
        QCOMPARE(QCryptographicHash::hash(binary.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("110009dcee21620b166f3abfecb5eff7a873be729d1c2d53822e7acc5f34eb9b"));
        for(const auto &oracle:QList<QPair<QString,QByteArray>>{
            {"SMALL.BIN","cd6816b77f68d70001fc3eaa4d42bdd67cb5973b3151cc5292ecc02a3daac6ab"},
            {"TAIL.BIN","e92de1c61e03ecf17afd276aa6bad358b8b2cad5fe4e607a42152df1befd5a6f"}}) {
            QFile file(output.filePath(oracle.first));QVERIFY(file.open(QIODevice::ReadOnly));
            QCOMPARE(QCryptographicHash::hash(file.readAll(),QCryptographicHash::Sha256).toHex(),oracle.second);
        }
        QVERIFY(window.lastBatchReport().contains("3 exported"));
        window.exportSelection(output.path());QCOMPARE(done.size(),1);QVERIFY(!done.takeFirst()[0].toBool());
        window.exportSelection(output.path(),true);QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(window.lastBatchReport().contains("3 skipped"));
        QTemporaryDir mixed; QFile keep(mixed.filePath("binary.bin"));QVERIFY(keep.open(QIODevice::WriteOnly));keep.write("keep");keep.close();
        window.exportSelection(mixed.path(),true);QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(window.lastBatchReport().contains("2 exported · 1 skipped"));
        QVERIFY(keep.open(QIODevice::ReadOnly));QCOMPARE(keep.readAll(),QByteArray("keep"));
        QTemporaryDir subset;files->clearSelection();window.selectEntry(0);
        files->selectionModel()->select(files->model()->index(2,0),QItemSelectionModel::Select|QItemSelectionModel::Rows);
        window.exportSelection(subset.path());QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(QDir(subset.path()).entryList(QDir::Files),QStringList({"BINARY.BIN","TAIL.BIN"}));
        QTemporaryDir areas;files->clearSelection();window.selectEntry(0);window.exportUserArea(areas.path());QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(QDir(areas.filePath("0")).entryList(QDir::Files).size(),3);
        auto *navigation=window.findChild<QListWidget *>("userAreas");navigation->setCurrentRow(2);
        window.exportUserArea(areas.path());QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(QDir(areas.filePath("1")).exists());QVERIFY(QDir(areas.filePath("1")).isEmpty());
        QVERIFY(image.open(QIODevice::ReadOnly));QCOMPARE(image.readAll(),bytes);
        window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        navigation->setCurrentRow(8);window.exportUserArea(areas.path());QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        QFile seven(areas.filePath("7/BINARY.BIN"));QVERIFY(seven.open(QIODevice::ReadOnly));
        QCOMPARE(QCryptographicHash::hash(seven.readAll(),QCryptographicHash::Sha256).toHex(),QByteArray("cd6816b77f68d70001fc3eaa4d42bdd67cb5973b3151cc5292ecc02a3daac6ab"));
    }
    void batchCancellationAndFailure() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QFile original(root+"/fixtures/ibm3740-independent.raw");QVERIFY(original.open(QIODevice::ReadOnly));
        auto bytes=original.readAll();bytes[6656+32]=0;bytes.replace(6656+33,8,"SMALL   ");bytes[6656+64]=0;
        QTemporaryDir temp;QFile image(temp.filePath("batch.raw"));QVERIFY(image.open(QIODevice::WriteOnly));image.write(bytes);image.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"));
        QSignalSpy done(&window,&Window::completed);
        window.openImage(image.fileName(),"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *files=window.findChild<QTableWidget *>("fileList");files->selectAll();
        QTemporaryDir output;
        auto connection=connect(&window,&Window::exportProgress,&window,[&](int count,int){
            if(count==1) window.findChild<QPushButton *>("cancelOperation")->click();
        });
        window.exportSelection(output.path());QVERIFY(done.wait(15000));QVERIFY(!done.takeFirst()[0].toBool());
        disconnect(connection);
        QCOMPARE(QDir(output.path()).entryList(QDir::Files|QDir::Hidden).size(),1);
        QVERIFY(window.lastBatchReport().contains("1 exported"));QVERIFY(window.lastBatchReport().contains("2 not attempted"));
        QVERIFY(window.lastBatchReport().contains("Completed exports were retained"));
        // A file created after preflight must still never be replaced.
        QTemporaryDir race;
        connection=connect(&window,&Window::exportProgress,&window,[&](int count,int){
            if(count==0) { QFile file(race.filePath("BINARY.BIN"));if(file.open(QIODevice::WriteOnly)) file.write("raced"); }
        });
        window.exportSelection(race.path());QVERIFY(done.wait(15000));QVERIFY(!done.takeFirst()[0].toBool());disconnect(connection);
        QFile raced(race.filePath("BINARY.BIN"));QVERIFY(raced.open(QIODevice::ReadOnly));QCOMPARE(raced.readAll(),QByteArray("raced"));
        QVERIFY(window.lastBatchReport().contains("1 failed"));QVERIFY(window.lastBatchReport().contains("2 not attempted"));
        QTemporaryDir changed;
        connection=connect(&window,&Window::exportProgress,&window,[&](int count,int){
            if(count==1) { QFile file(image.fileName());if(file.open(QIODevice::WriteOnly)) file.write(bytes.left(bytes.size()-1)+"!"); }
        });
        window.exportSelection(changed.path());QVERIFY(done.wait(15000));QVERIFY(!done.takeFirst()[0].toBool());disconnect(connection);
        QVERIFY2(QDir(changed.path()).entryList(QDir::Files|QDir::Hidden).size()==1,qPrintable(window.lastBatchReport()));
        QVERIFY(window.lastBatchReport().contains("1 exported"));QVERIFY(window.lastBatchReport().contains("1 failed"));
        QVERIFY(window.lastBatchReport().contains("source image changed",Qt::CaseInsensitive));
    }

    void batchCancelDuringExtraction_data() {
        QTest::addColumn<bool>("closeBusy");
        QTest::newRow("cancel")<<false;
        QTest::newRow("close-busy")<<true;
    }
    void batchCancelDuringExtraction() {
#ifdef Q_OS_WIN
        QSKIP("POSIX helper-script fault fixture; normal batch cancellation remains covered on Windows.");
#else
        QFETCH(bool,closeBusy);
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QFile original(root+"/fixtures/ibm3740-independent.raw");QVERIFY(original.open(QIODevice::ReadOnly));
        auto bytes=original.readAll();bytes[6656+32]=0;bytes.replace(6656+33,8,"SMALL   ");bytes[6656+64]=0;
        QFile image(temp.filePath("batch.raw"));QVERIFY(image.open(QIODevice::WriteOnly));image.write(bytes);image.close();
        auto literal=[](const QString &value){auto b=QJsonDocument(QJsonArray{value}).toJson(QJsonDocument::Compact);return b.mid(1,b.size()-2);};
        const auto marker=temp.filePath("started"), partial=temp.filePath("partial-path");
        QFile wrapper(temp.filePath("slow-helper"));QVERIFY(wrapper.open(QIODevice::WriteOnly));
        wrapper.write("#!/usr/bin/env python3\nimport os,sys,pathlib,time\n"
            "if sys.argv[1]=='export' and sys.argv[5]=='00SMALL.BIN':\n"
            " pathlib.Path(sys.argv[6]).write_bytes(b'incomplete')\n pathlib.Path("+literal(partial)+").write_text(sys.argv[6])\n pathlib.Path("+literal(marker)+").touch()\n time.sleep(60)\n"
            "os.execv("+literal(qEnvironmentVariable("CPMIMAGE_HELPER"))+",["+literal(qEnvironmentVariable("CPMIMAGE_HELPER"))+"]+sys.argv[1:])\n");
        wrapper.close();QVERIFY(wrapper.setPermissions(QFile::ReadOwner|QFile::WriteOwner|QFile::ExeOwner));
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),wrapper.fileName());
        window.show();QSignalSpy done(&window,&Window::completed);
        window.openImage(image.fileName(),"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        window.findChild<QTableWidget *>("fileList")->selectAll();
        QTemporaryDir output;window.exportSelection(output.path());
        QTRY_VERIFY_WITH_TIMEOUT(QFile::exists(marker),5000);
        if(closeBusy) window.close();
        else window.findChild<QPushButton *>("cancelOperation")->click();
        if(done.isEmpty()) QVERIFY(done.wait(5000));QVERIFY(!done.takeFirst()[0].toBool());
        QCOMPARE(QDir(output.path()).entryList(QDir::Files|QDir::Hidden),QStringList{"BINARY.BIN"});
        QVERIFY(window.lastBatchReport().contains("1 exported · 0 skipped · 0 failed · 1 cancelled · 1 not attempted"));
        QFile staged(partial);QVERIFY(staged.open(QIODevice::ReadOnly));
        QVERIFY(!QFile::exists(QString::fromUtf8(staged.readAll())));
        if(closeBusy) QVERIFY(!window.isVisible());
#endif
    }
    void batchDirectoryDialog() {
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,true);
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");QTemporaryDir output,config;
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},config.filePath("settings.ini"));
        window.show();QSignalSpy done(&window,&Window::completed);
        window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *areas = window.findChild<QListWidget *>("userAreas");
        auto *files = window.findChild<QTableWidget *>("fileList");
        auto *action = window.findChild<QAction *>("exportAction");
        QVERIFY(areas && files && action);
        window.activateWindow();
        files->setFocus();
        QTRY_VERIFY(files->hasFocus());
        files->clearSelection();
        QVERIFY(!action->isEnabled());
        areas->setFocus();
        QTRY_VERIFY(action->isEnabled());
        bool visited=false;
        QTimer poll;poll.setInterval(25);
        connect(&poll,&QTimer::timeout,&window,[&]{
            if (auto *review = window.findChild<QDialog *>("batchTextExportReview"); review && review->isVisible()) review->accept();
            if(auto *dialog=fileDialog()) { visited=true;dialog->setDirectory(output.path());QMetaObject::invokeMethod(dialog,"accept"); }
        });poll.start();
        window.findChild<QPushButton *>("toolbarExport")->click();QVERIFY(visited);
        if(done.isEmpty()) QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());poll.stop();
        QVERIFY(QFile::exists(output.filePath("0/BINARY.BIN")));
        QSettings settings(config.filePath("settings.ini"),QSettings::IniFormat);
        QCOMPARE(settings.value("exports/directory").toString(),output.path());
        // Repeating the area export reaches the no-overwrite choice.
        bool conflict=false;
        connect(&poll,&QTimer::timeout,&window,[&]{
            if(auto *box=qobject_cast<QMessageBox *>(QApplication::activeModalWidget())) {
                conflict=true;
                for(auto *button:box->buttons()) if(button->text()=="Skip existing") { button->click();break; }
            }
        });poll.start();
        window.findChild<QPushButton *>("toolbarExport")->click();
        if(done.isEmpty()) QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());poll.stop();
        QVERIFY(conflict);QVERIFY(window.lastBatchReport().contains("1 skipped"));
        QTemporaryDir all, selected;
        auto destination = all.path();
        QString title;
        QTimer choose;
        connect(&choose, &QTimer::timeout, &window, [&] {
            if (auto *review = window.findChild<QDialog *>("batchTextExportReview"); review && review->isVisible()) review->accept();
            if (auto *dialog = fileDialog()) {
                title = dialog->windowTitle();
                dialog->setDirectory(destination);
                if (dialog->acceptMode() == QFileDialog::AcceptSave)
                    dialog->selectFile(destination + "/BINARY.BIN");
                QMetaObject::invokeMethod(dialog, "accept");
            }
        });
        areas->setCurrentRow(0);
        window.activateWindow();
        areas->setFocus();
        QTRY_VERIFY(areas->hasFocus());
        choose.start(25);
        QTest::keyClick(areas, Qt::Key_X);
        choose.stop();
        QCOMPARE(title, QString("Export all user areas"));
        QTRY_VERIFY(!done.isEmpty());
        QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(QFile::exists(all.filePath("0/BINARY.BIN")));
        QVERIFY(QDir(all.path()).entryList(QDir::Dirs | QDir::NoDotAndDotDot).size() > 1);

        areas->setCurrentRow(1);
        window.activateWindow();
        files->setFocus();
        QTRY_VERIFY(files->hasFocus());
        window.selectEntry(0);
        destination = selected.path();
        choose.start(25);
        action->trigger();
        choose.stop();
        QCOMPARE(title, QString("Export 1 selected file"));
        QTRY_VERIFY(!done.isEmpty());
        QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(QDir(selected.path()).entryList(QDir::Files), QStringList{"BINARY.BIN"});
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,false);
    }

    void filenameTranslationPolicy() {
        FilenamePolicy policy;
        QCOMPARE(policy.translate("SIG/M.LIB"),QString("SIG_M.LIB"));
        QCOMPARE(policy.translate("A:B\\C.TXT"),QString("A~B^C.TXT"));
        QCOMPARE(policy.translate("-CATALOG.310"),QString("-CATALOG.310"));
        QCOMPARE(policy.translate("A$+`.TXT"),QString("A$+`.TXT"));
        QVERIFY(!policy.problem("A/B.TXT",{"A/B.TXT","A_B.TXT"}).isEmpty());
        QVERIFY(!policy.problem("A|B.TXT",{}).isEmpty());
        QVERIFY(!FilenamePolicy::validateHostName("CON.TXT").isEmpty());
        QVERIFY(!FilenamePolicy::validateHostName("a.").isEmpty());
        QVERIFY(!FilenamePolicy::validateMappings({{"/","_"},{"/","~"}}).isEmpty());
        QVERIFY(!FilenamePolicy::validateMappings({{"/",":"}}).isEmpty());
        policy.mappings={{"/","_"},{"_","~"}};
        QCOMPARE(policy.translate("A/B_C.TXT"),QString("A_B~C.TXT")); // one pass
        QTemporaryDir dir; QVERIFY(dir.isValid());
        QSettings settings(dir.filePath("names.ini"),QSettings::IniFormat);
        QVERIFY(policy.save(settings));
        QSettings reloaded(dir.filePath("names.ini"),QSettings::IniFormat);
        FilenamePolicy restored; QVERIFY(restored.load(reloaded));
        QCOMPARE(restored.translate("A/B_C.TXT"),QString("A_B~C.TXT"));
        settings.setValue("filenames/mappings",42);
        FilenamePolicy fallback; QVERIFY(!fallback.load(settings));
        QCOMPARE(fallback.translate("SIG/M.LIB"),QString("SIG_M.LIB"));
    }
    void filenameSettingsDialog() {
        QTemporaryDir dir; QVERIFY(dir.isValid());
        const auto config=dir.filePath("settings.ini");
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"),qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"),30000,2000,{},config);
        auto *action=window.findChild<QAction *>("filenameSettingsAction"); QVERIFY(action);
        bool visited=false;
        QTimer::singleShot(100,&window,[&] {
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            auto *table=dialog->findChild<QTableWidget *>("filenameMappings");
            auto *preview=dialog->findChild<QLabel *>("filenamePreview");
            visited=table && table->rowCount()==3 && preview && preview->text().contains("SIG_M.LIB");
            if(table) table->item(0,1)->setText("~");
            dialog->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Save)->click();
        });
        action->trigger(); QVERIFY(visited);
        QSettings saved(config,QSettings::IniFormat); FilenamePolicy policy;
        QVERIFY(policy.load(saved)); QCOMPARE(policy.translate("SIG/M.LIB"),QString("SIG~M.LIB"));
        QTimer::singleShot(100,&window,[&] {
            auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog) return;
            dialog->findChild<QTableWidget *>("filenameMappings")->item(0,1)->setText("_");
            dialog->reject();
        });
        action->trigger(); saved.sync(); QVERIFY(policy.load(saved));
        QCOMPARE(policy.translate("SIG/M.LIB"),QString("SIG~M.LIB"));
    }
    void listingAndExport() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QVERIFY(!root.isEmpty());
        const auto helper = qEnvironmentVariable("CPMIMAGE_HELPER");
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), helper);
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 1);
        auto *names = window.findChild<QTableWidget *>("fileList");
        QVERIFY(names);
        QCOMPARE(names->item(0,0)->text(), QString("BINARY.BIN"));
        QCOMPARE(names->item(0,0)->data(Qt::UserRole).toString(), QString("00BINARY.BIN"));
        QTemporaryDir directory; QVERIFY(directory.isValid());
        const auto destination = directory.filePath("user 7 export.bin");
        window.findChild<QListWidget *>("userAreas")->setCurrentItem(window.findChild<QListWidget *>("userAreas")->item(8));
        window.selectEntry(0); window.exportFile(destination);
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QFile file(destination); QVERIFY(file.open(QIODevice::ReadOnly));
        const auto bytes = file.readAll(); QCOMPARE(bytes.size(), 256);
        QCOMPARE(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex(),
                 QByteArray("cd6816b77f68d70001fc3eaa4d42bdd67cb5973b3151cc5292ecc02a3daac6ab"));
        file.close();
        window.exportFile(destination);
        QVERIFY(done.wait(15000)); QVERIFY(!done.takeFirst()[0].toBool());
        QVERIFY(window.lastError().contains("already exists"));
        QVERIFY(file.open(QIODevice::ReadOnly)); QCOMPARE(file.readAll(), bytes);
        window.openImage(root + "/fixtures/ibm3740-truncated.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(!done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 0); // Never leave the previous directory exportable.
        window.openImage(root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 0);
        window.openImage(root + "/fixtures/ampro200-independent.dsk", "bettercpm-ampro-little-board", "dsk");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 1);
    }
    void replaceSelectedImage() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show(); QSignalSpy done(&window,&Window::completed);
        auto *table=window.findChild<QTableWidget *>("fileList"); QVERIFY(table);
        for(int iteration=0;iteration<6;++iteration) {
            window.openImage(root+"/fixtures/ibm3740-independent.raw","ibm-3740","raw");
            QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
            table->sortItems(iteration%3,Qt::DescendingOrder);
            table->selectAll();
            QSignalSpy selection(table,&QTableWidget::itemSelectionChanged);
            window.openImage(root+"/fixtures/ibm3740-empty.raw","ibm-3740","raw");
            QCOMPARE(selection.count(),0); // No callbacks during row deletion.
            QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
            QCOMPARE(table->rowCount(),0);
        }
    }
    void userAreaNavigation() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show();
        auto *areas = window.findChild<QListWidget *>("userAreas");
        auto *files = window.findChild<QTableWidget *>("fileList");
        auto *status = window.findChild<QLabel *>("selectionStatus");
        QVERIFY(areas); QVERIFY(files); QVERIFY(status);
        QCOMPARE(areas->count(), 17); QVERIFY(!areas->isEnabled());
        QSignalSpy done(&window, &Window::completed);
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        for (int area = 0; area < 16; ++area) {
            auto *item = areas->item(area + 1);
            QCOMPARE(item->text(), QString::number(area)); QVERIFY(!item->icon().isNull());
            const bool populated = area == 0 || area == 7 || area == 15;
            QCOMPARE(item->data(Qt::UserRole + 1).toInt(), populated ? 1 : 0);
            areas->setCurrentItem(item);
            QCOMPARE(files->rowCount(), populated ? 1 : 0);
            QCOMPARE(files->selectionModel()->selectedRows().size(), populated ? 1 : 0);
            QVERIFY(status->text().startsWith(QString("User area %1 ·").arg(area)));
            if (populated) QCOMPARE(files->item(0,0)->data(Qt::UserRole).toString().left(2).toInt(), area);
        }
        QVERIFY(areas->item(1)->icon().pixmap(24,24).toImage() !=
                areas->item(2)->icon().pixmap(24,24).toImage());
        areas->setCurrentItem(areas->item(8));
        QVERIFY(status->text().contains("1 of 1 files selected · 256 bytes"));
        QAction *showAll = nullptr;
        for (auto *action : window.findChildren<QAction *>())
            if (menuActionName(action) == "Show All User Areas") showAll = action;
        QVERIFY(showAll);
        showAll->trigger();
        QCOMPARE(areas->currentItem()->text(), QString("All"));
        QCOMPARE(files->rowCount(), 3);
        QVERIFY(!files->isColumnHidden(3));
        QVERIFY(files->selectionModel()->selectedRows().isEmpty());
        showAll->trigger();
        QCOMPARE(areas->currentItem()->text(), QString("7"));
        QVERIFY(files->isColumnHidden(3));
        window.openImage(root + "/fixtures/ibm3740-empty.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QVERIFY(areas->isEnabled()); QCOMPARE(files->rowCount(),0);
        QVERIFY(status->text().contains("0 of 0 files selected · 0 bytes"));
    }
    void multipleSelectionAndSorting() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        // Derive a disposable, valid three-file user-0 image from the independent fixture.
        QFile original(root + "/fixtures/ibm3740-independent.raw"); QVERIFY(original.open(QIODevice::ReadOnly));
        auto bytes = original.readAll();
        bytes[6656+15] = 8; // 1024 bytes within the existing allocated block.
        bytes[6656+32] = 0; bytes.replace(6656+33,8,"SMALL   ");
        bytes[6656+64] = 0;
        QTemporaryDir temp; QVERIFY(temp.isValid());
        QFile fixture(temp.filePath("selection.raw")); QVERIFY(fixture.open(QIODevice::WriteOnly));
        QCOMPARE(fixture.write(bytes),qint64(bytes.size())); fixture.close();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), qEnvironmentVariable("CPMIMAGE_HELPER"));
        window.show(); QSignalSpy done(&window,&Window::completed);
        window.openImage(fixture.fileName(),"ibm-3740","raw");
        QVERIFY(done.wait(15000)); QVERIFY2(done.takeFirst()[0].toBool(),qPrintable(window.lastError()));
        auto *files=window.findChild<QTableWidget *>("fileList");
        auto *areas=window.findChild<QListWidget *>("userAreas");
        auto *status=window.findChild<QLabel *>("selectionStatus");
        QCOMPARE(files->rowCount(),3);
        files->sortItems(1,Qt::AscendingOrder);
        QCOMPARE(files->item(2,1)->data(Qt::DisplayRole).toLongLong(),1024);
        QCOMPARE(files->item(2,0)->data(Qt::UserRole).toString(),QString("00BINARY.BIN"));
        files->sortItems(0,Qt::AscendingOrder);
        auto point=[&](int row) { return files->visualItemRect(files->item(row,0)).center(); };
        QTest::mouseClick(files->viewport(),Qt::LeftButton,Qt::NoModifier,point(0));
        QTest::mouseClick(files->viewport(),Qt::LeftButton,Qt::ShiftModifier,point(2));
        QCOMPARE(files->selectionModel()->selectedRows().size(),3);
        QVERIFY(status->text().contains("3 of 3 files selected · 1536 bytes"));
        QPushButton *exportButton=nullptr;
        for(auto *button:window.findChildren<QPushButton *>()) if(button->objectName() == "toolbarExport") exportButton=button;
        QVERIFY(exportButton); QVERIFY(exportButton->isEnabled());
        window.exportFile(temp.filePath("must-not-export.bin"));
        QVERIFY(done.isEmpty()); QVERIFY(!QFile::exists(temp.filePath("must-not-export.bin")));
        // Qt maps ControlModifier to the Command key on macOS.
        const auto individual=Qt::ControlModifier;
        QTest::mouseClick(files->viewport(),Qt::LeftButton,individual,point(1));
        QCOMPARE(files->selectionModel()->selectedRows().size(),2);
        files->setFocus(); QTest::keySequence(files,QKeySequence::SelectAll);
        QCOMPARE(files->selectionModel()->selectedRows().size(),3);
        files->clearSelection(); QVERIFY(!exportButton->isEnabled());
        QVERIFY(status->text().contains("0 of 3 files selected · 0 bytes"));
        window.selectEntry(0); QVERIFY(exportButton->isEnabled());
        files->sortItems(1,Qt::DescendingOrder);
        const auto output=temp.filePath("sorted.bin"); window.exportFile(output);
        QVERIFY(done.wait(15000)); QVERIFY(done.takeFirst()[0].toBool());
        QFile exported(output); QCOMPARE(exported.size(),qint64(1024));
        areas->setCurrentItem(areas->item(2));
        QCOMPARE(files->rowCount(),0); QVERIFY(!exportButton->isEnabled());
        areas->setCurrentItem(areas->item(1));
        QCOMPARE(files->selectionModel()->selectedRows().size(),1);
        QVERIFY(fixture.open(QIODevice::ReadOnly)); QCOMPARE(fixture.readAll(),bytes);
    }
    void qtDialogFlow() {
        // Exercise real button wiring and QFileDialog acceptance/cancellation.
        // Native platform dialogs are checked separately on the desktop.
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir config;
        QVERIFY(config.isValid());
        const auto settingsPath = config.filePath("settings.ini");
        QSettings settings(settingsPath, QSettings::IniFormat);
        settings.setValue("exports/directory", config.path());
        settings.sync();
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, settingsPath);
        window.show(); QSignalSpy done(&window, &Window::completed);
        auto button = [&](const QString &prefix) -> QPushButton * {
            for (auto *b : window.findChildren<QPushButton *>()) if (b->text().startsWith(prefix) || b->accessibleName().startsWith(prefix)) return b;
            return nullptr;
        };
        QTimer watchdog; watchdog.setInterval(4000);
        connect(&watchdog, &QTimer::timeout, &window, [] {
            if (auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) dialog->reject();
        });
        watchdog.setSingleShot(true);
        QTemporaryDir fixtureDirectory; QVERIFY(fixtureDirectory.isValid());
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", fixtureDirectory.filePath("fixture.raw")));
        bool visited = false;
        QTimer::singleShot(100, &window, [&] {
            auto *dialog = fileDialog();
            if (!dialog) return;
            visited = true; dialog->setDirectory(fixtureDirectory.path()); dialog->selectFile("fixture.raw");
            QTimer::singleShot(300, dialog, [dialog, &fixtureDirectory] { if (auto *edit = dialog->findChild<QLineEdit *>("fileNameEdit")) { edit->setText(fixtureDirectory.filePath("fixture.raw")); QTest::keyClick(edit, Qt::Key_Return); } });
        });
        QTimer picker;
        connect(&picker, &QTimer::timeout, &window, [&] {
            auto *dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget());
            if (!dialog || dialog->objectName() != "formatPicker") return;
            dialog->findChild<QComboBox *>()->setCurrentIndex(1);
            auto *list = dialog->findChild<QListWidget *>();
            const auto items = formatItems(list, "ibm-3740");
            if (items.size() == 1) {
                list->setCurrentItem(items.first());
                dialog->accept();
            } else dialog->reject();
            picker.stop();
        });
        picker.start(20);
        watchdog.start();
        QVERIFY(button("Open")); button("Open")->click(); QVERIFY(visited);
        watchdog.stop();
        if (done.isEmpty()) QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst()[0].toBool()); QCOMPARE(window.entryCount(),1);
        window.activateWindow();
        auto *files = window.findChild<QTableWidget *>("fileList");
        files->setFocus();
        QTRY_VERIFY(files->hasFocus());
        const auto output = config.filePath("dialog export.bin");
        QString selectedOutput;
        visited = false;
        watchdog.start();
        QTimer::singleShot(100, &window, [&] {
            auto *dialog = fileDialog();
            if (!dialog) return;
            visited = dialog->selectedFiles() == QStringList{config.filePath("BINARY.BIN")};
            auto *edit = dialog->findChild<QLineEdit *>("fileNameEdit");
            if (!edit) return;
            edit->setText(QFileInfo(output).fileName());
            selectedOutput = dialog->selectedFiles().value(0);
            QMetaObject::invokeMethod(dialog, "accept");
        });
        QVERIFY(button("Export")); button("Export")->click(); QVERIFY(visited);
        QCOMPARE(selectedOutput, output);
        watchdog.stop();
        if (done.isEmpty()) QVERIFY(done.wait(30000));
        QVERIFY(done.takeFirst()[0].toBool());
        QFile file(output); QVERIFY(file.open(QIODevice::ReadOnly)); QCOMPARE(file.size(),512);
        QCOMPARE(QCryptographicHash::hash(file.readAll(),QCryptographicHash::Sha256).toHex(),
                 QByteArray("110009dcee21620b166f3abfecb5eff7a873be729d1c2d53822e7acc5f34eb9b"));
        QTimer::singleShot(100, &window, [&] {
            if (auto *dialog = fileDialog()) dialog->reject();
        });
        button("Open")->click(); QCOMPARE(window.entryCount(),1); QVERIFY(done.isEmpty());
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
    }
    void readerFailures_data() {
        QTest::addColumn<QByteArray>("script");
        QTest::newRow("crash") << QByteArray("import sys; sys.stdin.readline(); sys.exit(9)\n");
        QTest::newRow("truncated") << QByteArray("import sys; sys.stdin.readline(); sys.stdout.write('{'); sys.stdout.flush()\n");
        QTest::newRow("bad-json") << QByteArray("import sys; sys.stdin.readline(); print('bad',flush=True); sys.stdin.read()\n");
        QTest::newRow("overflow") << QByteArray("import sys; sys.stdin.readline(); print('x'*270000,flush=True); sys.stdin.read()\n");
        const QByteArray prefix = "import sys,json,time\nr=json.loads(sys.stdin.readline())\n";
        QTest::newRow("bad-schema") << prefix + "print(json.dumps(dict(v=1,id=r['id'],ok=True,result=dict(session='x',source_sha256='a'*64,entries=[dict(name='../../x',size=1,attr=0)]))),flush=True)\ntime.sleep(60)\n";
        QTest::newRow("wrong-size-type") << prefix + "print(json.dumps(dict(v=1,id=r['id'],ok=True,result=dict(session='x',source_sha256='a'*64,entries=[dict(name='00X.BIN',size='1',attr=0)]))),flush=True)\ntime.sleep(60)\n";
        QTest::newRow("unresponsive") << QByteArray("import sys,time,signal\nif hasattr(signal,'SIGTERM'): signal.signal(signal.SIGTERM,signal.SIG_IGN)\nsys.stdin.readline()\ntime.sleep(60)\n");
    }
    void readerFailures() {
        QFETCH(QByteArray, script);
        QTemporaryDir fakeRoot; QVERIFY(fakeRoot.isValid());
        QDir dir(fakeRoot.path()); QVERIFY(dir.mkdir("prototype"));
        QFile broker(dir.filePath("prototype/broker.py")); QVERIFY(broker.open(QIODevice::WriteOnly));
        broker.write(script); broker.close();
        Window window(fakeRoot.path(), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"),
                      QTest::currentDataTag() == QByteArray("unresponsive") ? 800 : 15000, 300);
        QSignalSpy done(&window, &Window::completed);
        const auto realRoot = qEnvironmentVariable("CPMIMAGE_ROOT");
        window.openImage(realRoot + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(20000)); QVERIFY(!done.takeFirst()[0].toBool());
        QCOMPARE(window.entryCount(), 0);
        QTRY_VERIFY_WITH_TIMEOUT(!window.readerRunning(), 3000);
        QCoreApplication::processEvents();
        QCOMPARE(done.count(), 0); // Failure must complete exactly once, including queued pipe output.
        // Restart with the real broker and prove that failure did not poison the UI.
        QFile real(realRoot + "/prototype/broker.py"); QVERIFY(real.open(QIODevice::ReadOnly));
        auto code = real.readAll();
        const auto encoded = QJsonDocument(QJsonArray{realRoot}).toJson(QJsonDocument::Compact);
        code.replace("    args = parser.parse_args()", "    args = parser.parse_args()\n    args.root = Path(" + encoded.mid(1,encoded.size()-2) + ")");
        QVERIFY(broker.open(QIODevice::WriteOnly | QIODevice::Truncate)); broker.write(code); broker.close();
        window.openImage(realRoot + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QVERIFY(done.wait(20000)); QVERIFY2(done.takeFirst()[0].toBool(), qPrintable(window.lastError())); QCOMPARE(window.entryCount(), 1);
    }
    void processTreeTermination_data() {
        QTest::addColumn<bool>("closeBusy");
        QTest::newRow("deadline") << false;
        QTest::newRow("close-busy") << true;
    }
    void processTreeTermination() {
        QFETCH(bool, closeBusy);
        QTemporaryDir root; QVERIFY(root.isValid()); QDir dir(root.path()); QVERIFY(dir.mkdir("prototype"));
        const auto marker = dir.filePath("escaped"); const auto started = dir.filePath("started");
        auto literal = [](const QString &s) {
            auto j = QJsonDocument(QJsonArray{s}).toJson(QJsonDocument::Compact);
            return j.mid(1,j.size()-2);
        };
        QFile broker(dir.filePath("prototype/broker.py")); QVERIFY(broker.open(QIODevice::WriteOnly));
        // Grandchild proves tree containment; a direct broker kill alone cannot pass.
        const QByteArray grandchild = "import pathlib,time; time.sleep(2); pathlib.Path(" + literal(marker) + ").touch()";
        const QByteArray child = "import subprocess,sys,pathlib,time; subprocess.Popen([sys.executable,'-c'," + literal(QString::fromUtf8(grandchild)) + "]); pathlib.Path(" + literal(started) + ").touch(); time.sleep(60)";
        broker.write("import sys,subprocess,time,signal\nif hasattr(signal,'SIGTERM'): signal.signal(signal.SIGTERM,signal.SIG_IGN)\nsys.stdin.readline()\nsubprocess.Popen([sys.executable,'-c'," + literal(QString::fromUtf8(child)) + "])\ntime.sleep(60)\n"); broker.close();
        Window window(root.path(), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), "unused", 1200, 300);
        window.show(); QSignalSpy done(&window, &Window::completed);
        window.openImage("unused", "ibm-3740", "raw");
        QTRY_VERIFY_WITH_TIMEOUT(QFile::exists(started), 1000);
        if (closeBusy) window.close();
        if (done.isEmpty()) QVERIFY(done.wait(5000));
        QVERIFY(!done.takeFirst()[0].toBool());
        QTRY_VERIFY_WITH_TIMEOUT(!window.readerRunning(), 2000);
        QTest::qWait(2300); QVERIFY(!QFile::exists(marker));
        if (closeBusy) QVERIFY(!window.isVisible());
    }
    void missingReader() {
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), "/no-such-python", "unused");
        QSignalSpy done(&window, &Window::completed);
        window.openImage("unused", "ibm-3740", "raw");
        if (done.isEmpty()) QVERIFY(done.wait(5000));
        QVERIFY(!done.takeFirst()[0].toBool());
        QVERIFY(window.lastError().contains("Cannot start"));
    }

    void browserPaneFocus() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir scratch;
        QVERIFY(scratch.isValid());
        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {},
                      scratch.filePath("settings.ini"));
        window.show();
        window.activateWindow();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(root + "/fixtures/ibm3740-independent.raw", "ibm-3740", "raw");
        QTRY_COMPARE(done.size(), 1);
        QVERIFY(done.first().first().toBool());
        auto *areas = window.findChild<QListWidget *>("userAreas");
        auto *files = window.findChild<QTableWidget *>("fileList");
        QVERIFY(areas);
        QVERIFY(files);
        areas->setCurrentRow(0);
        QCOMPARE(files->rowCount(), 3);
        files->selectRow(0);
        files->selectionModel()->select(files->model()->index(2, 0),
                                       QItemSelectionModel::Select | QItemSelectionModel::Rows);
        areas->setFocus();
        QTRY_VERIFY(areas->hasFocus());
        const auto selected = files->selectionModel()->selectedRows();
        const auto current = files->currentIndex();
        const auto *area = areas->currentItem();
        for (auto modifier : {Qt::NoModifier, Qt::ShiftModifier}) {
            for (int step = 0; step < 8; ++step) {
                QTest::keyClick(QApplication::focusWidget(), Qt::Key_Tab, modifier);
                QCOMPARE(QApplication::focusWidget(), step % 2 == 0 ?
                         static_cast<QWidget *>(files) : areas);
                QCOMPARE(files->selectionModel()->selectedRows(), selected);
                QCOMPARE(files->currentIndex(), current);
                QCOMPARE(areas->currentItem(), area);
            }
        }
        QTest::keyClick(areas, Qt::Key_Down);
        QCOMPARE(areas->currentRow(), 1);
        QTest::keyClick(areas, Qt::Key_Up);
        QCOMPARE(areas->currentRow(), 0);
        QTest::keyClick(areas, Qt::Key_Tab);
        files->selectRow(0);
        QTest::keyClick(files, Qt::Key_Down);
        QCOMPARE(files->currentRow(), 1);
        QTest::keyClick(files, Qt::Key_Up);
        QCOMPARE(files->currentRow(), 0);
        auto *choose=window.findChild<QPushButton *>("chooseFormat");auto *info=window.findChild<QPushButton *>("imageInformation");
        QTest::keyClick(files,Qt::Key_Escape);QCOMPARE(QApplication::focusWidget(),choose->isEnabled()?choose:info);
        if(choose->isEnabled()){QTest::keyClick(choose,Qt::Key_Tab);QCOMPARE(QApplication::focusWidget(),info);}
        files->selectRow(0);window.activateWindow();
        for(const auto &entry:{qMakePair(Qt::Key_F2,QString("Rename")),qMakePair(Qt::Key_F4,QString("Attributes —")),qMakePair(Qt::Key_F6,QString("Move file"))}) {
            files->setFocus();QTRY_VERIFY(files->hasFocus());bool opened=false;
            QTimer::singleShot(0,&window,[&]{auto *dialog=qobject_cast<QDialog *>(QApplication::activeModalWidget());QVERIFY(dialog);QVERIFY(dialog->windowTitle().startsWith(entry.second));opened=true;dialog->reject();});
            QTest::keyClick(files,entry.first);QVERIFY(opened);
        }
    }

    void openImageMenuShortcut() {
        // Test Workbench's action/shortcut routing with an inspectable Qt chooser.
        // OS-native file panels need a separate platform UI automation driver.
        const bool nativeDisabled=QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,true);
        const auto restoreNative=qScopeGuard([nativeDisabled]{QApplication::setAttribute(Qt::AA_DontUseNativeDialogs,nativeDisabled);});
        Workspace workspace({qEnvironmentVariable("CPMIMAGE_ROOT"),
                             qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}});
        workspace.addSession();
        auto &page = workspace.addSession();
        workspace.show();
        workspace.activateWindow();
        QTRY_VERIFY(workspace.isActiveWindow());
        QAction *open = nullptr;
        for (auto *menu : workspace.menuBar()->actions()) {
            if (!menu->menu() || menuAccessName(menu->menu()) != "File") continue;
            for (auto *action : menu->menu()->actions())
                if (menuActionName(action) == "Open Image…") open = action;
        }
        QVERIFY(open);
        QCOMPARE(open->shortcut(), QKeySequence(QKeySequence::Open));
        QPushButton *toolbar = nullptr;
        for (auto *button : page.findChildren<QPushButton *>())
            if (button->accessibleName() == menuActionName(open)) toolbar = button;
        QVERIFY(toolbar);
        QSignalSpy triggered(open, &QAction::triggered);
        bool opened = false;
        QTimer dismiss;
        connect(&dismiss, &QTimer::timeout, &workspace, [&] {
            if (auto *dialog = fileDialog()) {
                opened = dialog->windowTitle() == "Open CP/M image";
                dialog->reject();
            }
        });
        dismiss.start(20);
        const auto shortcut = open->shortcut()[0];
        QTest::keyClick(&workspace, shortcut.key(), shortcut.keyboardModifiers());
        QVERIFY(opened);
        QCOMPARE(triggered.size(), 1);
        opened = false;
        open->trigger();
        QVERIFY(opened);
        opened = false;
        toolbar->click();
        QVERIFY(opened);
    }
    void openMultipleImagesFromPicker() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto first = temp.filePath("First.raw"), second = temp.filePath("Second disk.raw");
        for (const auto &path : {first, second}) {
            QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", path));
            QFile definition(QFileInfo(path).absolutePath() + "/" + QFileInfo(path).completeBaseName() + ".FDF");
            QVERIFY(definition.open(QIODevice::WriteOnly));
            QVERIFY(definition.write("diskdef ibm-3740\n seclen 128\n tracks 77\n sectrk 26\n"
                                     " blocksize 1024\n maxdir 64\n skew 6\n boottrk 2\n os 2.2\nend\n") > 0);
        }
        Workspace workspace({root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                             qEnvironmentVariable("CPMIMAGE_HELPER"), {}}, temp.filePath("settings.ini"));
        auto &page = workspace.addSession();
        workspace.show();
        const auto nativeDisabled = QApplication::testAttribute(Qt::AA_DontUseNativeDialogs);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs);
        const auto restore = qScopeGuard([nativeDisabled] {
            QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, nativeDisabled);
        });
        QTimer choose;
        connect(&choose, &QTimer::timeout, &workspace, [&] {
            if (auto *dialog = fileDialog()) {
                choose.stop();
                QCOMPARE(dialog->fileMode(), QFileDialog::ExistingFiles);
                dialog->setDirectory(temp.path());
                auto *name = dialog->findChild<QLineEdit *>("fileNameEdit");
                QVERIFY(name);
                name->setText(QStringLiteral("\"First.raw\" \"Second disk.raw\""));
                QMetaObject::invokeMethod(dialog, "accept");
            }
        });
        choose.start(20);
        QPushButton *open = nullptr;
        for (auto *button : page.findChildren<QPushButton *>())
            if (button->accessibleName() == "Open Image…") open = button;
        QVERIFY(open);
        open->click();
        auto *tabs = workspace.findChild<QTabWidget *>();
        QCOMPARE(tabs->count(), 2);
        QTRY_COMPARE(tabs->tabText(0), QString("First.raw"));
        QTRY_COMPARE(tabs->tabText(1), QString("Second disk.raw"));
    }
    void wordStarParser() {
        QByteArray bytes("\x02" "IMPORTANT" "\x02" " normal ");
        bytes += QByteArray("\x13" "underlined" "\x13" " ") + QByteArray("\x19" "italic" "\x19" " ");
        bytes += QByteArray("\x18" "struck" "\x18" " ") + QByteArray("\x14" "sup" "\x14" " ");
        bytes += QByteArray("\x16" "sub" "\x16" " ") + QByteArray("\x04" "double" "\x04");
        bytes += QByteArray::fromHex("a08d0a") + QByteArray(80,'a') + QByteArray::fromHex("a08d0a");
        bytes += QByteArray("page\x0c") + QByteArray::fromHex("1e1f1b411c1d") + "\x1a" "hidden trailer";
        const auto decoded=WordStarPreview::decode(bytes);
        QVERIFY(decoded.text.startsWith("IMPORTANT normal underlined italic struck sup sub double"));
        QVERIFY(decoded.text.contains("[Page break]"));QVERIFY(decoded.text.contains("\\x1B"));
        QVERIFY(!decoded.text.contains("hidden trailer"));QVERIFY(decoded.unsupported);
        const auto styleAt=[&](const QString &word){int style=0;const int position=decoded.text.indexOf(word);for(const auto &span:decoded.spans)if(position>=span.start && position<span.start+span.length)style=span.style;return style;};
        QCOMPARE(styleAt("IMPORTANT"),int(WordStarPreview::Bold));
        QCOMPARE(styleAt("normal"),0);QCOMPARE(styleAt("underlined"),int(WordStarPreview::Underline));
        QCOMPARE(styleAt("italic"),int(WordStarPreview::Italic));QCOMPARE(styleAt("struck"),int(WordStarPreview::Strikeout));
        QCOMPARE(styleAt("sup"),int(WordStarPreview::Superscript));QCOMPARE(styleAt("sub"),int(WordStarPreview::Subscript));
        QCOMPARE(styleAt("double"),int(WordStarPreview::DoubleStrike));
        QVERIFY(!WordStarPreview::recognizes(bytes)); // Extended structures remain explicit, not auto-identified.
        QByteArray classic("\x02" "IMPORTANT" "\x02");
        for(int i=0;i<3;++i)classic+=QByteArray(" readable classic WordSta")+char(0xf2)+char(0xa0)+QByteArray("text ")+char(0x8d)+char(10);
        QVERIFY(WordStarPreview::recognizes(classic));QVERIFY(!WordStarPreview::recognizes(QByteArray(500,'\0')+classic));
        QVERIFY(!WordStarPreview::recognizes("plain source with no WordStar markers"));
        QByteArray sparseMarkedSource;
        for(int i=0;i<12;++i)sparseMarkedSource+=QByteArray(150,'a')+char(0xf2)+"\r\n";
        QVERIFY(!WordStarPreview::recognizes(sparseMarkedSource));
        const auto widths=WordStarPreview::decode(QByteArray(".CW 24\r\nwide\r\n\x02\x01" "alternate\r\n.cw7\r\nnarrow\x0e" "normal\x02\r\n.cw 0\r\n.cw 481\r\n.cw invalid\r\n"));
        QVERIFY(!widths.text.contains(".CW 24"));QVERIFY(!widths.text.contains(".cw7"));
        QVERIFY(widths.text.contains(".cw 0"));QVERIFY(widths.text.contains(".cw 481"));QVERIFY(widths.text.contains(".cw invalid"));
        const auto widthAt=[&](const QString &word){const int position=widths.text.indexOf(word);for(const auto &span:widths.spans)if(position>=span.start && position<span.start+span.length)return span.width120;return 12;};
        QCOMPARE(widthAt("wide"),24);QCOMPARE(widthAt("alternate"),10);QCOMPARE(widthAt("narrow"),7);QCOMPARE(widthAt("normal"),24);
        for(const auto &span:widths.spans)if(span.start==widths.text.indexOf("normal"))QVERIFY(span.style & WordStarPreview::Bold);
        const auto underlines=WordStarPreview::decode(QByteArray("\x13" "first second\r\n.UL ON\r\nthird fourth\r\n.ul off\r\nfifth sixth\x13\r\n.ul unknown\r\n"));
        QVERIFY(!underlines.text.contains(".UL ON"));QVERIFY(!underlines.text.contains(".ul off"));QVERIFY(underlines.text.contains(".ul unknown"));
        const auto underlinedAt=[&](int position){for(const auto &span:underlines.spans)if(position>=span.start && position<span.start+span.length)return bool(span.style & WordStarPreview::Underline);return false;};
        QVERIFY(underlinedAt(0));QVERIFY(!underlinedAt(underlines.text.indexOf(" second")));
        QVERIFY(underlinedAt(underlines.text.indexOf(" fourth")));QVERIFY(!underlinedAt(underlines.text.indexOf(" sixth")));
        const auto indented=WordStarPreview::decode(QByteArray::fromHex("a0a0")+"Indented\r\n");
        QCOMPARE(indented.softIndents.value(0),2);QVERIFY(indented.text.startsWith("  Indented"));
        QByteArray many;for(int i=0;i<10000;++i)many+=QByteArray("\x02" "a" "\x02" "b");
        const auto bounded=WordStarPreview::decode(many);QVERIFY(bounded.formattingLimited);QCOMPARE(bounded.spans.size(),4096);QCOMPARE(bounded.text.size(),20000);
    }

    void wordStarViewer() {
        const auto root=qEnvironmentVariable("CPMIMAGE_ROOT"), helper=qEnvironmentVariable("CPMIMAGE_HELPER");
        QTemporaryDir temp;QVERIFY(temp.isValid());const auto image=temp.filePath("wordstar.raw");
        QVERIFY(QFile::copy(root+"/fixtures/ibm3740-independent.raw",image));QVERIFY(QFile::copy(root+"/fixtures/diskdefs",temp.filePath("diskdefs")));
        QByteArray data("\x02" "IMPORTANT" "\x02" " ");
        data+=QByteArray("\x19" "italic" "\x19" " ")+QByteArray("\x13" "underlined" "\x13" " ");
        for(int i=0;i<3;++i)data+=QByteArray(" readable classic WordSta")+char(0xf2)+char(0xa0)+QByteArray("text ")+char(0x8d)+char(10);
        data+="\x0c" "end\x1a";
        const auto sample=qEnvironmentVariable("CPMWB_WORDSTAR_SAMPLE");if(!sample.isEmpty()){QFile file(sample);QVERIFY(file.open(QIODevice::ReadOnly));data=file.readAll();}
        const bool printTest=data.startsWith(".hePRINT.TST");const QString boldWord=printTest?"Boldface":"IMPORTANT";
        QFile input(temp.filePath("input"));QVERIFY(input.open(QIODevice::WriteOnly));QCOMPARE(input.write(data),data.size());input.close();
        QProcess importer;importer.setWorkingDirectory(temp.path());importer.start(helper,{"edit_import",image,"ibm-3740","raw","00WORDSTAR.DOC",input.fileName()});QVERIFY(importer.waitForFinished());QCOMPARE(importer.exitCode(),0);
        QFile source(image);QVERIFY(source.open(QIODevice::ReadOnly));const auto before=source.readAll();source.close();
        Window window(root,qEnvironmentVariable("CPMIMAGE_PYTHON","python3"),helper,30000,2000,{},temp.filePath("settings.ini"));window.show();
        QSignalSpy done(&window,&Window::completed);window.openImage(image,"ibm-3740","raw");QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *table=window.findChild<QTableWidget *>("fileList");const auto entries=table->findItems("WORDSTAR.DOC",Qt::MatchExactly);QCOMPARE(entries.size(),1);
        table->selectRow(entries.first()->row());window.findChild<QAction *>("viewFileAction")->trigger();QVERIFY(done.wait(15000));QVERIFY(done.takeFirst()[0].toBool());
        auto *text=window.findChild<QPlainTextEdit *>("filePreviewText");QVERIFY(text);auto *dialog=qobject_cast<QDialog *>(text->window());QVERIFY(dialog);
        auto *wordStar=dialog->findChild<QPushButton *>("previewWordStar");auto *high=dialog->findChild<QPushButton *>("previewHighBit");auto *mode=dialog->findChild<QPushButton *>("previewMode");
        if(!wordStarPagesRenderer().isEmpty()) {
            QVERIFY(wordStar && wordStar->isChecked());
            auto *views=dialog->findChild<QStackedWidget *>("previewViews");QVERIFY(views);
            auto *panel=dialog->findChild<QWidget *>("wordStarPagesPanel");QVERIFY(panel);
            QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);
            QCOMPARE(views->currentWidget(),panel);
            QVERIFY(!dialog->findChild<QPushButton *>("previewWordStarPages"));
            QVERIFY(!dialog->findChild<QDialog *>("wordStarPagesDialog"));
            auto *page=panel->findChild<QLabel *>("wordStarPage1");QVERIFY(page && !page->pixmap().isNull());
            auto *plus=panel->findChild<QPushButton *>("wordStarPageZoomIn");auto *reset=panel->findChild<QPushButton *>("wordStarPageZoomReset");
            auto *pageArea=panel->findChild<QScrollArea *>("wordStarPageScroll");wordStar->setFocus();QApplication::processEvents();QTest::keyClick(wordStar,Qt::Key_Equal,Qt::ControlModifier);QCOMPARE(reset->text(),QString("125%"));QTest::keyClick(pageArea,Qt::Key_0,Qt::ControlModifier);QCOMPARE(reset->text(),QString("100%"));
            const auto capture=qEnvironmentVariable("CPMWB_WORDSTAR_PAGES_CAPTURE");if(!capture.isEmpty())QVERIFY(dialog->grab().save(capture));
            mode->click();QVERIFY(!wordStar->isChecked());QCOMPARE(views->currentWidget(),text);QVERIFY(!text->toPlainText().isEmpty());
            mode->click();QTRY_VERIFY(text->toPlainText().startsWith("00000000"));QVERIFY(wordStar->isEnabled());
            wordStar->click();QVERIFY(wordStar->isChecked());QCOMPARE(views->currentWidget(),panel);
            wordStar->click();QVERIFY(!wordStar->isChecked());QCOMPARE(views->currentWidget(),text);
            wordStar->click();QCOMPARE(views->currentWidget(),panel);
            dialog->close();QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),before);return;
        }
        QVERIFY(wordStar && wordStar->isChecked());QCOMPARE(high->text(),QString("Highbit: ON (7)"));QVERIFY(!high->isEnabled());
        QVERIFY(text->toPlainText().contains(boldWord));QVERIFY(!text->toPlainText().contains("\\x02"));if(data.contains(char(12)))QVERIFY(text->toPlainText().contains("[Page break]"));
        const auto formatAt=[&](QString word){QTextCursor cursor(text->document());const int position=text->toPlainText().indexOf(word);cursor.setPosition(position);cursor.setPosition(position+1,QTextCursor::KeepAnchor);return cursor.charFormat();};
        QCOMPARE(formatAt(boldWord).fontWeight(),int(QFont::Bold));
        if(printTest){
            QCOMPARE(formatAt("5 characters per inch").fontStretch(),200);
            QCOMPARE(formatAt("17.1 characters per inch").fontStretch(),58);
            QVERIFY(!text->toPlainText().contains("\n.cw 24\n",Qt::CaseInsensitive));
            QVERIFY(!text->toPlainText().contains("\\x01"));QVERIFY(!text->toPlainText().contains("\\x0E"));
            QVERIFY(formatAt("Italics/Alternate").fontItalic());QVERIFY(formatAt("Noncontinuous underline").fontUnderline());
            QVERIFY(!text->toPlainText().contains("\n.ul on\n",Qt::CaseInsensitive));
            QVERIFY(!text->toPlainText().contains("\n.ul off\n",Qt::CaseInsensitive));
            QVERIFY(!formatAt(" underline").fontUnderline());
            QVERIFY(formatAt("Strike out").fontStrikeOut());QCOMPARE(formatAt("Double strike").fontWeight(),int(QFont::Bold));
            QCOMPARE(formatAt("SuperScript").verticalAlignment(),QTextCharFormat::AlignSuperScript);
            QCOMPARE(formatAt("SubScript").verticalAlignment(),QTextCharFormat::AlignSubScript);
            const int position=text->toPlainText().indexOf("WordStar",text->toPlainText().indexOf("and almost any combination"));QVERIFY(position>=0);
            QTextCursor combined(text->document());combined.setPosition(position);combined.setPosition(position+1,QTextCursor::KeepAnchor);
            QVERIFY(combined.charFormat().fontItalic());QVERIFY(combined.charFormat().fontUnderline());QCOMPARE(combined.charFormat().fontWeight(),int(QFont::Bold));
            QCOMPARE(combined.charFormat().verticalAlignment(),QTextCharFormat::AlignSuperScript);
            dialog->resize(900,850);QCoreApplication::processEvents();
        }
        auto *zoomIn=dialog->findChild<QPushButton *>("previewZoomIn");auto *zoomOut=dialog->findChild<QPushButton *>("previewZoomOut");auto *zoomReset=dialog->findChild<QPushButton *>("previewZoomReset");
        QVERIFY(zoomIn && zoomOut && zoomReset);const auto originalText=text->toPlainText();const auto originalSize=text->font().pointSizeF();
        text->setFocus();QApplication::processEvents();QTest::keyClick(text,Qt::Key_Equal,Qt::ControlModifier);QCOMPARE(zoomReset->text(),QString("125%"));QVERIFY(text->font().pointSizeF()>originalSize);
        QCOMPARE(text->toPlainText(),originalText);QCOMPARE(formatAt(boldWord).fontWeight(),int(QFont::Bold));
        if(printTest)QCOMPARE(formatAt("5 characters per inch").fontStretch(),200);
        for(int n=0;n<10;++n)zoomIn->click();QCOMPARE(zoomReset->text(),QString("250%"));QVERIFY(!zoomIn->isEnabled());
        for(int n=0;n<10;++n)zoomOut->click();QCOMPARE(zoomReset->text(),QString("50%"));QVERIFY(!zoomOut->isEnabled());
        zoomReset->click();QCOMPARE(text->font().pointSizeF(),originalSize);QCOMPARE(text->toPlainText(),originalText);
        const auto capture=qEnvironmentVariable("CPMWB_WORDSTAR_CAPTURE");if(!capture.isEmpty())QVERIFY(dialog->grab().save(capture));
        if(sample.isEmpty()){QVERIFY(formatAt("italic").fontItalic());QVERIFY(formatAt("underlined").fontUnderline());}
        wordStar->click();QVERIFY(high->isEnabled());QVERIFY(text->toPlainText().contains("\\x02"));
        high->click();mode->click();QTRY_VERIFY(text->toPlainText().startsWith("00000000  "+QString::fromLatin1(data.left(3).toHex(' ').toUpper())));QVERIFY(wordStar->isEnabled());
        QCOMPARE(formatAt("00000000").fontWeight(),int(QFont::Normal));mode->click();wordStar->click();
        QVERIFY(text->toPlainText().contains(boldWord));QCOMPARE(formatAt(boldWord).fontWeight(),int(QFont::Bold));dialog->close();
        QVERIFY(source.open(QIODevice::ReadOnly));QCOMPARE(source.readAll(),before);
    }

    void wordStarPagesPreview() {
        if(wordStarPagesRenderer().isEmpty())QSKIP("Optional prototype renderer is not installed");
        QByteArray data("\x02" "WordStar" "\x02" " page preview\r\n");
        const auto sample=qEnvironmentVariable("CPMWB_WORDSTAR_SAMPLE");if(!sample.isEmpty()){QFile file(sample);QVERIFY(file.open(QIODevice::ReadOnly));data=file.readAll();}
        QWidget parent;parent.show();showWordStarPages(data,"WordStar prototype",&parent);
        QTRY_VERIFY_WITH_TIMEOUT(parent.findChild<QDialog *>("wordStarPagesDialog"),60000);
        auto *dialog=parent.findChild<QDialog *>("wordStarPagesDialog");
        QTRY_VERIFY_WITH_TIMEOUT(dialog->findChild<QWidget *>("wordStarPagesPanel")->property("renderReady").toBool(),60000);
        auto *page=dialog->findChild<QLabel *>("wordStarPage1");QVERIFY(page);QVERIFY(!page->pixmap().isNull());
        QVERIFY(dialog->findChild<QScrollArea *>("wordStarPageScroll"));
        const auto originalSize=page->pixmap().size();auto *plus=dialog->findChild<QPushButton *>("wordStarPageZoomIn");auto *reset=dialog->findChild<QPushButton *>("wordStarPageZoomReset");
        QVERIFY(plus && reset);plus->click();QCOMPARE(reset->text(),QString("125%"));QVERIFY(page->pixmap().width()>originalSize.width());reset->click();QCOMPARE(page->pixmap().size(),originalSize);
        auto *pageArea=dialog->findChild<QScrollArea *>("wordStarPageScroll");dialog->activateWindow();QVERIFY(QTest::qWaitForWindowActive(dialog));pageArea->setFocus();QTRY_COMPARE(QApplication::focusWidget(),pageArea);
        QTest::keyClick(pageArea,Qt::Key_Plus,Qt::ControlModifier);QCOMPARE(reset->text(),QString("125%"));
        QTest::keyClick(pageArea,Qt::Key_0,Qt::ControlModifier);QCOMPARE(page->pixmap().size(),originalSize);
        QVERIFY(dialog->findChildren<QPlainTextEdit *>().isEmpty());
        const auto capture=qEnvironmentVariable("CPMWB_WORDSTAR_PAGES_CAPTURE");if(!capture.isEmpty()){QCoreApplication::processEvents();QVERIFY(dialog->grab().save(capture));}
        QPointer<QDialog> pointer(dialog);dialog->close();QTRY_VERIFY(pointer.isNull());
    }

    void wordStarPageSettings() {
        if(wordStarPagesRenderer().isEmpty())QSKIP("Optional prototype renderer is not installed");
        QWidget parent;auto *panel=createWordStarPages("Page settings probe\r\n.pa\r\nSecond page probe\r\n",&parent);parent.show();
        QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);
        auto *toggle=panel->findChild<QPushButton *>("wordStarPageSettingsToggle");
        auto *form=panel->findChild<QWidget *>("wordStarPageSettings");QVERIFY(toggle && form && form->isHidden());QVERIFY(toggle->parentWidget()!=panel);toggle->click();QVERIFY(!form->isHidden());
        auto *paper=panel->findChild<QComboBox *>("wordStarPagePaper");auto *apply=panel->findChild<QPushButton *>("wordStarPageSettingsApply");auto *restore=panel->findChild<QPushButton *>("wordStarPageSettingsRestore");QVERIFY(paper && apply && restore);
        const auto geometry=[&]{return panel->property("pageGeometry").toList().first().toMap();};
        QCOMPARE(geometry()["paper_width"].toDouble(),12240.0);QCOMPARE(geometry()["top"].toDouble(),720.0);QCOMPARE(geometry()["bottom"].toDouble(),1920.0);
        const auto original=panel->findChild<QLabel *>("wordStarPage1")->pixmap().size();
        paper->setCurrentIndex(3);QVERIFY(!panel->findChild<QLabel *>("wordStarPageSettingsPending")->isHidden());apply->click();QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);
        QVERIFY(panel->findChild<QLabel *>("wordStarPageSettingsPending")->isHidden());
        auto *scroll=panel->findChild<QScrollArea *>("wordStarPageScroll");QVERIFY(scroll);QCOMPARE(scroll->horizontalScrollBarPolicy(),Qt::ScrollBarAlwaysOff);
        panel->resize(850,750);QCoreApplication::processEvents();
        auto *horizontal=panel->findChild<QScrollBar *>("wordStarPageHorizontalScroll");QVERIFY(horizontal);
        QTRY_VERIFY(horizontal->maximum()>0);QVERIFY(horizontal->isVisible());QCOMPARE(horizontal->height(),18);
        QVERIFY(!horizontal->style()->styleHint(QStyle::SH_ScrollBar_Transient,nullptr,horizontal));
        horizontal->setValue(horizontal->maximum());QTRY_VERIFY(scroll->widget()->x()<0);
        QCOMPARE(scroll->horizontalScrollBar()->value(),horizontal->maximum());
        horizontal->setValue(0);QTRY_COMPARE(scroll->widget()->x(),0);
        QVERIFY(panel->findChild<QLabel *>("wordStarTextWidthNotice"));
        QCOMPARE(geometry()["paper_width"].toDouble(),21420.0);QCOMPARE(geometry()["right"].toDouble(),19008.0);
        auto *page=panel->findChild<QLabel *>("wordStarPage1");QVERIFY(page->pixmap().width()>original.width());QCOMPARE(page->pixmap().height(),original.height());
        panel->findChild<QPushButton *>("wordStarPageZoomIn")->click();QCOMPARE(geometry()["paper_width"].toDouble(),21420.0);
        auto *left=panel->findChild<QDoubleSpinBox *>("wordStarSetting_left");auto *right=panel->findChild<QDoubleSpinBox *>("wordStarSetting_right");QVERIFY(left && right);left->setValue(15);right->setValue(6.5);apply->click();
        QVERIFY(!panel->findChild<QLabel *>("wordStarPageSettingsError")->isHidden());QCOMPARE(geometry()["paper_width"].toDouble(),21420.0);
        restore->click();QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);QCOMPARE(paper->currentIndex(),0);QCOMPARE(left->value(),0.0);
        QCOMPARE(panel->findChild<QLabel *>("wordStarPage1")->pixmap().size(),original);QCOMPARE(geometry()["top"].toDouble(),720.0);
        auto *top=panel->findChild<QDoubleSpinBox *>("wordStarSetting_top");top->setValue(1.25);apply->click();QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);QCOMPARE(geometry()["top"].toDouble(),1800.0);
        paper->setCurrentIndex(1);apply->click();restore->click();
        QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderReady").toBool(),60000);QVERIFY(!panel->property("renderFailed").toBool());
        QCOMPARE(geometry()["paper_width"].toDouble(),12240.0);QCOMPARE(geometry()["top"].toDouble(),720.0);
        delete panel;
    }

    void wordStarPagesCancel() {
        if(wordStarPagesRenderer().isEmpty())QSKIP("Optional prototype renderer is not installed");
        QWidget parent;auto *panel=createWordStarPages(QByteArray(10000,'A'),&parent);
        auto *cancel=panel->findChild<QPushButton *>("wordStarPagesCancel");QVERIFY(cancel);cancel->click();
        QTRY_VERIFY(panel->property("renderFailed").toBool());QVERIFY(panel->findChild<QLabel *>("wordStarPagesStatus")->text().contains("cancelled"));
        delete panel;
        auto *binary=createWordStarPages(QByteArray(512,'\0'),&parent);
        QTRY_VERIFY_WITH_TIMEOUT(binary->property("renderFailed").toBool(),60000);
        QVERIFY(binary->findChild<QLabel *>("wordStarPagesStatus")->text().contains("Text or Hex"));
        delete binary;
    }

    void fileViewer() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto helper = qEnvironmentVariable("CPMIMAGE_HELPER");
        QTemporaryDir scratch;
        QVERIFY(scratch.isValid());
        const auto image = scratch.filePath("preview.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", image));
        QVERIFY(QFile::copy(root + "/fixtures/diskdefs", scratch.filePath("diskdefs")));
        const auto input = scratch.filePath("input");
        for (const auto &name : {QString("00NOTE.TXT"), QString("00EMPTY.TXT"), QString("00HIGH.TXT"), QString("00MARKED.MAC"), QString("00UTF8.TXT")}) {
            QFile payload(input);
            QVERIFY(payload.open(QIODevice::WriteOnly));
            if (name.contains("NOTE")) QVERIFY(payload.write("Hello\r\nWorld\x1a stale final record bytes") > 0);
            if (name.contains("HIGH")) QCOMPARE(payload.write(QByteArray::fromHex("c8e9")), 2);
            if (name.contains("MARKED")) {
                QByteArray source("; readable assembler source with an explicitly marked byte\r\n");
                source += QByteArray(160, ';') + "\r\n" + QByteArray::fromHex("096cc40964652c627566660d0a") + "\x1a";
                const auto realSample = qEnvironmentVariable("CPMWB_TEXT_SAMPLE");
                if (!realSample.isEmpty()) { QFile sample(realSample); QVERIFY(sample.open(QIODevice::ReadOnly)); source=sample.readAll(); }
                QVERIFY(payload.write(source)>0);
            }
            if (name.contains("UTF8")) QCOMPARE(payload.write(QByteArray::fromHex("636166c3a90d0a")), 7);
            payload.close();
            QProcess import;
            import.setWorkingDirectory(scratch.path());
            import.start(helper, {"edit_import", image, "ibm-3740", "raw", name, input});
            QVERIFY(import.waitForFinished());
            QCOMPARE(import.exitCode(), 0);
        }
        QFile source(image);
        QVERIFY(source.open(QIODevice::ReadOnly));
        const auto before = source.readAll();
        source.close();

        Window window(root, qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"), helper,
                      30000, 2000, {}, scratch.filePath("settings.ini"));
        window.show();
        window.activateWindow();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(image, "ibm-3740", "raw");
        QTRY_COMPARE(done.size(), 1);
        QVERIFY(done.takeFirst().first().toBool());
        auto *table = window.findChild<QTableWidget *>("fileList");
        auto *action = window.findChild<QAction *>("viewFileAction");
        QVERIFY(table && action);
        for (const auto &name : {QString("NOTE.TXT"), QString("EMPTY.TXT"), QString("BINARY.BIN"), QString("HIGH.TXT"), QString("MARKED.MAC"), QString("UTF8.TXT")}) {
            const auto matches = table->findItems(name, Qt::MatchExactly);
            QCOMPARE(matches.size(), 1);
            window.activateWindow();
            table->setFocus();
            table->selectionModel()->select(table->model()->index(matches.first()->row(), 0),
                QItemSelectionModel::ClearAndSelect | QItemSelectionModel::Rows);
            QTRY_VERIFY(table->hasFocus());
            QVERIFY(action->isEnabled());
            if (name == "NOTE.TXT") QTest::keyClick(table, Qt::Key_V);
            else if (name == "EMPTY.TXT") QTest::keyClick(table, Qt::Key_Return);
            else if (name == "HIGH.TXT") action->trigger();
            else {
                const auto point = table->visualItemRect(matches.first()).center();
                QTest::mouseClick(table->viewport(), Qt::LeftButton, Qt::NoModifier, point);
                QTest::mouseDClick(table->viewport(), Qt::LeftButton, Qt::NoModifier, point);
            }
            QTRY_COMPARE(done.size(), 1);
            QVERIFY(done.takeFirst().first().toBool());
            QDialog *viewer = nullptr;
            for (auto *dialog : window.findChildren<QDialog *>())
                if (dialog->isVisible()) viewer = dialog;
            QVERIFY(viewer);
            QCOMPARE(viewer->windowTitle(), name + " · User area 0");
            auto *text = viewer->findChild<QPlainTextEdit *>("filePreviewText");
            QVERIFY(text && text->isReadOnly());
            QTRY_VERIFY2(text->hasFocus(),qPrintable(name));
            auto *mode = viewer->findChild<QPushButton *>("previewMode");
            auto *high = viewer->findChild<QPushButton *>("previewHighBit");
            QVERIFY(mode && high);
            QCOMPARE(high->text(), QString(name == "HIGH.TXT" || name == "MARKED.MAC" ? "Highbit: ON (7)" : "Highbit: OFF (7)"));
            QCOMPARE(mode->text(), QString(name == "BINARY.BIN" ? "text/HEX (T)" : "TEXT/hex (T)"));
            QVERIFY(!high->isChecked());
            if (name == "NOTE.TXT") {
                QCOMPARE(text->toPlainText(), QString("Hello\nWorld"));
                QTest::keyClick(text, Qt::Key_T);
                QTRY_VERIFY(text->toPlainText().startsWith("00000000  48 65 6C 6C 6F 0D 0A 57  6F 72 6C 64 1A"));
                QVERIFY(text->toPlainText().contains("1A 20"));
                QCOMPARE(mode->text(), QString("text/HEX (T)"));
                QVERIFY(!mode->isCheckable());
                mode->click();
                QCOMPARE(text->toPlainText(), QString("Hello\nWorld"));
                action->trigger();
                QTRY_COMPARE(done.size(), 1);
                QVERIFY(done.takeFirst().first().toBool());
                QDialog *second = nullptr;
                for (auto *dialog : window.findChildren<QDialog *>())
                    if (dialog != viewer && dialog->isVisible()) second = dialog;
                QVERIFY(second);
                auto *secondText = second->findChild<QPlainTextEdit *>("filePreviewText");
                QVERIFY(secondText);
                QTRY_VERIFY(secondText->hasFocus());
                QTest::keyClick(secondText, Qt::Key_T);
                QTRY_VERIFY(secondText->toPlainText().startsWith("00000000"));
                QCOMPARE(text->toPlainText(), QString("Hello\nWorld"));
                QTest::keyClick(secondText, Qt::Key_Escape);
                QTRY_VERIFY(viewer->isVisible());
                auto *close = viewer->findChild<QDialogButtonBox *>()->button(QDialogButtonBox::Close);
                close->click();
            } else if (name == "HIGH.TXT") {
                QCOMPARE(text->toPlainText(), QString("Hi"));
                QTest::keyClick(text, Qt::Key_7);
                QVERIFY(text->toPlainText().contains("\\xC8\\xE9"));
                QTest::keyClick(text, Qt::Key_7);
                QCOMPARE(high->text(), QString("Highbit: ON (7)"));
                QVERIFY(text->toPlainText().startsWith("Hi"));
                mode->click();
                QTRY_VERIFY(text->toPlainText().startsWith("00000000  C8 E9"));
                QVERIFY(!high->isEnabled());
                QTest::keyClick(text, Qt::Key_7);
                mode->click();
                QCOMPARE(high->text(), QString("Highbit: ON (7)"));
                QVERIFY(text->toPlainText().startsWith("Hi"));
                QTest::keyClick(text, Qt::Key_Escape);
            } else if (name == "UTF8.TXT") {
                QCOMPARE(text->toPlainText(), QString::fromUtf8("caf\xc3\xa9\n"));
                QVERIFY(viewer->findChild<QLabel *>("previewTextNotice")->isHidden());
                viewer->close();
            } else if (name == "MARKED.MAC") {
                QVERIFY(text->toPlainText().contains("lD\tde,buff"));
                auto *notice=viewer->findChild<QLabel *>("previewTextNotice");QVERIFY(notice && notice->isHidden());
                QTest::keyClick(text,Qt::Key_7);
                QVERIFY(text->toPlainText().contains("\\xC4"));QVERIFY(!notice->isHidden());
                QVERIFY(notice->text().contains("Highbit"));
                QTest::keyClick(text,Qt::Key_7);
                QVERIFY(text->toPlainText().contains("lD\tde,buff"));
                QVERIFY(notice->isHidden());
                mode->click();QTRY_VERIFY(text->toPlainText().contains("C4"));
                mode->click();QVERIFY(text->toPlainText().contains("lD\tde,buff"));
                QTest::keyClick(text,Qt::Key_7);QVERIFY(text->toPlainText().contains("\\xC4"));
                viewer->close();
            } else if (name == "BINARY.BIN") {
                QTRY_VERIFY(text->toPlainText().startsWith("00000000"));
                const int previousMinimum=text->minimumWidth(),previousMaximum=text->maximumWidth();
                for (const int width : {8, 16, 32, 64}) {
                    const int cells = 10 + 3 * width + (width - 1) / 8 + 2 + width + 1;
                    const int wanted=text->fontMetrics().horizontalAdvance(QString(cells, 'W'))+2*text->document()->documentMargin()+8;
                    // Native window minimums/screens can prevent these sizes. Exercise
                    // the byte pane itself, retaining exact 8/16/32/64-column assertions.
                    text->setFixedWidth(wanted+text->width()-text->viewport()->width());
                    viewer->resize(viewer->width()+wanted-text->viewport()->width(),400);
                    QTRY_COMPARE(text->property("hexWidth").toInt(), width);
                    const auto rows = text->toPlainText().split('\n');
                    QVERIFY(rows.size() >= 2);
                    QCOMPARE(rows[0].indexOf('|'), rows[1].indexOf('|'));
                    QCOMPARE(rows[1].left(8).toInt(nullptr, 16), width);
                }
                text->setMinimumWidth(previousMinimum);text->setMaximumWidth(previousMaximum);
                if(!wordStarPagesRenderer().isEmpty()) {
                    auto *wordStar=viewer->findChild<QPushButton *>("previewWordStar");QVERIFY(wordStar && wordStar->isEnabled());
                    wordStar->click();QVERIFY(wordStar->isChecked());
                    auto *panel=viewer->findChild<QWidget *>("wordStarPagesPanel");QVERIFY(panel);
                    QTRY_VERIFY_WITH_TIMEOUT(panel->property("renderFailed").toBool(),60000);
                    mode->click();QVERIFY(!wordStar->isChecked());mode->click();
                    QTRY_VERIFY(text->toPlainText().startsWith("00000000"));
                }
                QTest::keyClick(text, Qt::Key_Escape);
            } else {
                QCOMPARE(text->toPlainText(), QString());
                viewer->close();
            }
            QTRY_VERIFY(!window.findChild<QPlainTextEdit *>("filePreviewText"));
            QTRY_VERIFY(table->hasFocus());
            QCOMPARE(table->selectionModel()->selectedRows().first().row(), matches.first()->row());
        }
        QVERIFY(source.open(QIODevice::ReadOnly));
        QCOMPARE(source.readAll(), before);
        QVERIFY(!window.windowTitle().endsWith('*'));
    }

    void sigmPascalViewerAndBatchExport() {
        const auto source = qEnvironmentVariable("CPMIMAGE_SIGM_062");
        if (source.isEmpty()) QSKIP("Set CPMIMAGE_SIGM_062 to test the historical SIG/M image.");
        QTemporaryDir scratch;
        const auto image = scratch.filePath("sigm.raw");
        QVERIFY(QFile::copy(source, image));
        QFile imageFile(image);
        QVERIFY(imageFile.open(QIODevice::ReadOnly));
        const auto before = imageFile.readAll();
        imageFile.close();
        Window window(qEnvironmentVariable("CPMIMAGE_ROOT"), qEnvironmentVariable("CPMIMAGE_PYTHON", "python3"),
                      qEnvironmentVariable("CPMIMAGE_HELPER"), 30000, 2000, {}, scratch.filePath("settings.ini"));
        window.show();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(image, "ibm-3740", "raw");
        QTRY_COMPARE(done.size(), 1);
        QVERIFY(done.takeFirst().first().toBool());
        auto *files = window.findChild<QTableWidget *>("fileList");
        QVERIFY(files);
        QStringList names{"DOCOMM.PAS", "DOTEXT.PAS", "CRCK.COM"};
        for (const auto &name : names + QStringList{"ABSTRACT.062", "KFORMAT.SUB"}) {
            const auto matches = files->findItems(name, Qt::MatchExactly);
            QCOMPARE(matches.size(), 1);
            window.activateWindow();
            files->setFocus();
            files->setCurrentCell(matches.first()->row(), 0);
            QTRY_VERIFY(files->hasFocus());
            QTest::keyClick(files, Qt::Key_V);
            QTRY_VERIFY(window.findChild<QPlainTextEdit *>("filePreviewText"));
            auto *view = window.findChild<QPlainTextEdit *>("filePreviewText");
            const auto text = view->toPlainText();
            if (name.endsWith(".PAS")) {
                QVERIFY(!text.startsWith("00000000"));
                QVERIFY(!text.contains(QChar(0x1a)));
                QVERIFY(text.contains("KFORMAT", Qt::CaseInsensitive));
            } else if (name == "ABSTRACT.062") {
                QVERIFY(text.contains("first\n     group standard"));
            } else if (name == "KFORMAT.SUB") {
                QCOMPARE(text.count(QChar(0x2407)), 5);
                QVERIFY(text.contains("pascal docomm.bbxB", Qt::CaseInsensitive));
            } else {
                QTRY_VERIFY(view->toPlainText().startsWith("00000000"));
            }
            view->window()->close();
            QTRY_VERIFY(!window.findChild<QPlainTextEdit *>("filePreviewText"));
        }
        done.clear();
        files->clearSelection();
        for (const auto &name : names) {
            const auto row = files->findItems(name, Qt::MatchExactly).first()->row();
            files->selectionModel()->select(files->model()->index(row, 0),
                                           QItemSelectionModel::Select | QItemSelectionModel::Rows);
        }
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        QTimer chooser;
        connect(&chooser, &QTimer::timeout, &window, [&] {
            if (auto *review = window.findChild<QDialog *>("batchTextExportReview"); review && review->isVisible()) {
                auto *choices = review->findChild<QListWidget *>("batchTextExportFiles");
                for (int row = 0; row < choices->count(); ++row)
                    if (choices->item(row)->text().contains(".PAS")) choices->item(row)->setCheckState(Qt::Checked);
                review->accept();
            }
            if (auto *dialog = fileDialog()) {
                dialog->setDirectory(scratch.path());
                QMetaObject::invokeMethod(dialog, "accept");
            }
        });
        chooser.start(25);
        window.findChild<QPushButton *>("toolbarExport")->click();
        chooser.stop();
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        QTRY_COMPARE(done.size(), 1);
        QVERIFY2(done.takeFirst().first().toBool(), qPrintable(window.lastBatchReport() + window.lastError()));
        // Reference hashes from standalone cpmcp, with -t for the Pascal sources.
        const QStringList hashes{
            "8fb58afdc3eccdc52dc39674185b6b2902381ce9c6716442372b325e1d1c8ced",
            "645ee7b03e829789e4463160a0a0dc8357042ec89be1d61e7d650ebde52ed938",
            "aa6960f95c1415476bcaebc5aae8ccd08a04e0509d4aa0724a4ffc265453f20f"
        };
        for (qsizetype index = 0; index < names.size(); ++index) {
            const auto &name = names[index];
            QFile exported(scratch.filePath(name));
            QVERIFY(exported.open(QIODevice::ReadOnly));
            const auto bytes = exported.readAll();
            if (name.endsWith(".PAS")) {
                QCOMPARE(bytes.size(), name == "DOCOMM.PAS" ? 4034 : 4712);
                QVERIFY(!bytes.contains('\x1a'));
                QVERIFY(!bytes.contains('\r'));
            } else QCOMPARE(bytes.size(), 1280);
            QCOMPARE(QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex()),
                     hashes[index]);
        }
        QVERIFY(imageFile.open(QIODevice::ReadOnly));
        QCOMPARE(imageFile.readAll(), before);
    }

    void archiveViewer() {
        const auto root = qEnvironmentVariable("CPMIMAGE_ROOT");
        const auto helper = qEnvironmentVariable("CPMIMAGE_HELPER");
        const auto python = qEnvironmentVariable("CPMIMAGE_PYTHON", "python3");
        QTemporaryDir scratch;
        QVERIFY(scratch.isValid());
        QProcess generator;
        generator.start(python, {"-B", root + "/prototype/tests/archive_check.py", scratch.path()});
        QVERIFY(generator.waitForFinished());
        QCOMPARE(generator.exitCode(), 0);
        const auto image = scratch.filePath("preview.raw");
        QVERIFY(QFile::copy(root + "/fixtures/ibm3740-independent.raw", image));
        QVERIFY(QFile::copy(root + "/fixtures/diskdefs", scratch.filePath("diskdefs")));
        for (const auto &[name, file] : {std::pair{"00NOTE.TQT", "sq"},
                                       std::pair{"00NOTE.TZT", "cr"},
                                       std::pair{"00OUTER.ARK", "ark"}}) {
            QProcess import;
            import.setWorkingDirectory(scratch.path());
            import.start(helper, {"edit_import", image, "ibm-3740", "raw", name, scratch.filePath(file)});
            QVERIFY(import.waitForFinished());
            QCOMPARE(import.exitCode(), 0);
        }
        QProcess importY;
        importY.setWorkingDirectory(scratch.path());
        importY.start(helper, {"edit_import", image, "ibm-3740", "raw", "00TEST.MYC", root + "/fixtures/archive/crlzh-test.myc"});
        QVERIFY(importY.waitForFinished());
        QCOMPARE(importY.exitCode(), 0);
        QFile source(image);
        QVERIFY(source.open(QIODevice::ReadOnly));
        const auto original = source.readAll();
        source.close();
        Window window(root, python, helper, 30000, 2000, {}, scratch.filePath("settings.ini"));
        window.show();
        window.activateWindow();
        QSignalSpy done(&window, &Window::completed);
        window.openImage(image, "ibm-3740", "raw");
        QTRY_COMPARE(done.size(), 1);
        QVERIFY(done.takeFirst().first().toBool());
        auto *files = window.findChild<QTableWidget *>("fileList");
        QVERIFY(files);
        const auto opened = [&](const QString &title) -> QDialog * {
            for (auto *dialog : window.findChildren<QDialog *>())
                if (dialog->isVisible() && dialog->windowTitle() == title) return dialog;
            return nullptr;
        };
        const auto open = [&](QString name, Qt::Key key) {
            window.activateWindow();
            files->setFocus();
            const auto matches = files->findItems(name, Qt::MatchExactly);
            QCOMPARE(matches.size(), 1);
            files->selectionModel()->select(files->model()->index(matches.first()->row(), 0),
                QItemSelectionModel::ClearAndSelect | QItemSelectionModel::Rows);
            QTRY_VERIFY(files->hasFocus());
            QTest::keyClick(files, key);
            QTRY_VERIFY(opened(name + " · User area 0"));
        };
        for (const auto &[name, key, text] : {
                std::tuple{"NOTE.TQT", Qt::Key_V, "A"}, std::tuple{"NOTE.TQT", Qt::Key_Q, "A"},
                std::tuple{"NOTE.TZT", Qt::Key_Z, "B"}}) {
            open(name, key);
            auto *dialog = opened(QString(name) + " · User area 0");
            QVERIFY(dialog);
            auto *view = dialog->findChild<QPlainTextEdit *>("filePreviewText");
            auto *stream = dialog->findChild<QComboBox *>("previewStream");
            QVERIFY(view && stream);
            QTRY_VERIFY(view->hasFocus());
            QCOMPARE(view->toPlainText(), QString(text));
            auto *interpretation = dialog->findChild<QComboBox *>("previewInterpretation");
            QVERIFY(interpretation);
            interpretation->setCurrentIndex(interpretation->findData("raw"));
            QTRY_COMPARE(dialog->findChild<QComboBox *>("previewInterpretation")->currentData().toString(), QString("raw"));
            QTRY_VERIFY(dialog->findChild<QComboBox *>("previewInterpretation")->isEnabled());
            view = dialog->findChild<QPlainTextEdit *>("filePreviewText");
            QTest::keyClick(view, QString(name).contains("TZT") ? Qt::Key_Z : Qt::Key_Q);
            QTRY_VERIFY(dialog->findChild<QComboBox *>("previewStream"));
            QCOMPARE(opened(QString(name) + " · User area 0"), dialog);
            view = dialog->findChild<QPlainTextEdit *>("filePreviewText");
            stream = dialog->findChild<QComboBox *>("previewStream");
            QCOMPARE(view->toPlainText(), QString(text));
            QTest::keyClick(view, Qt::Key_T);
            stream->setCurrentIndex(1);
            QTRY_VERIFY(view->toPlainText().startsWith(key == Qt::Key_Z ? "00000000  76 FE" : "00000000  76 FF"));
            stream->setCurrentIndex(0);
            QTRY_VERIFY(view->toPlainText().startsWith(key == Qt::Key_Z ? "00000000  42" : "00000000  41"));
            dialog->close();
        }
        open("TEST.MYC", Qt::Key_V);
        auto *yDialog = opened("TEST.MYC · User area 0");
        auto *yChoice = yDialog->findChild<QComboBox *>("previewInterpretation");
        QVERIFY(yChoice && yDialog->findChild<QComboBox *>("previewStream"));
        yChoice->setCurrentIndex(yChoice->findData("raw"));
        QTRY_VERIFY(!yDialog->findChild<QComboBox *>("previewStream"));
        auto *yText = yDialog->findChild<QPlainTextEdit *>("filePreviewText");
        QTest::keyClick(yText, Qt::Key_Y);
        QTRY_VERIFY(yDialog->findChild<QComboBox *>("previewStream"));
        QCOMPARE(yDialog->findChild<QComboBox *>("previewInterpretation")->currentData().toString(), QString("lzh"));
        QPointer<QDialog> yGuard(yDialog);
        QTest::keyClick(yDialog->findChild<QPlainTextEdit *>("filePreviewText"), Qt::Key_Escape);
        QTRY_VERIFY(yGuard.isNull());
        open("BINARY.BIN", Qt::Key_Z);
        auto *raw = opened("BINARY.BIN · User area 0");
        QVERIFY(raw && !raw->findChild<QComboBox *>("previewStream"));
        raw->close();
        open("OUTER.ARK", Qt::Key_V);
        auto *outer = opened("OUTER.ARK · User area 0");
        QVERIFY(outer);
        const auto openMember = [](QDialog *dialog, const QString &name) {
            auto *members = dialog->findChild<QTableWidget *>("archiveMembers");
            QVERIFY(members && members->rowCount() > 0);
            QCOMPARE(members->item(0, 0)->text(), name);
            const auto point = members->visualItemRect(members->item(0, 0)).center();
            QTest::mouseClick(members->viewport(), Qt::LeftButton, Qt::NoModifier, point);
            QTest::mouseDClick(members->viewport(), Qt::LeftButton, Qt::NoModifier, point);
        };
        auto *outerMembers = outer->findChild<QTableWidget *>("archiveMembers");
        QVERIFY(outerMembers);
        // Archives default to their directory, and Original bytes is reversible in place.
        auto *interpretation = outer->findChild<QComboBox *>("previewInterpretation");
        QVERIFY(interpretation);
        QCOMPARE(interpretation->currentData().toString(), QString("auto"));
        interpretation->setCurrentIndex(interpretation->findData("raw"));
        QTRY_VERIFY(outer->findChild<QPlainTextEdit *>("filePreviewText"));
        QVERIFY(!outer->findChild<QTableWidget *>("archiveMembers"));
        interpretation = outer->findChild<QComboBox *>("previewInterpretation");
        interpretation->setCurrentIndex(interpretation->findData("auto"));
        QTRY_VERIFY(outer->findChild<QTableWidget *>("archiveMembers"));
        QCOMPARE(opened("OUTER.ARK · User area 0"), outer);
        outerMembers = outer->findChild<QTableWidget *>("archiveMembers");
        QTRY_VERIFY(outerMembers->hasFocus());
        QCOMPARE(outerMembers->currentRow(), 0);
        QTest::keyClick(outerMembers, Qt::Key_Down);
        QCOMPARE(outerMembers->currentRow(), 1);
        QTest::keyClick(outerMembers, Qt::Key_Up);
        QCOMPARE(outerMembers->currentRow(), 0);
        auto *batchExport = outer->findChild<QPushButton *>("exportArchiveSelection");
        auto *batchStatus = outer->findChild<QLabel *>("archiveExportStatus");
        QVERIFY(batchExport && batchStatus);
        outerMembers->selectionModel()->select(outerMembers->model()->index(1, 0),
                                                QItemSelectionModel::Select | QItemSelectionModel::Rows);
        QCOMPARE(outerMembers->selectionModel()->selectedRows().size(), 2);
        QTemporaryDir batchFolder;
        QVERIFY(batchFolder.isValid());
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        QTimer batchChooser;
        auto batchDestination = batchFolder.path();
        connect(&batchChooser, &QTimer::timeout, this, [&] {
            if (auto *dialog = fileDialog()) {
                dialog->setDirectory(batchDestination);
                QMetaObject::invokeMethod(dialog, "accept");
            }
        });
        const auto exportBatch = [&] {
            batchChooser.start(25);
            batchExport->click();
            batchChooser.stop();
        };
        exportBatch();
        QTRY_VERIFY(batchStatus->text().startsWith("2 exported · 0 skipped"));
        QFile second(batchFolder.filePath("SECOND.TXT"));
        QVERIFY(second.open(QIODevice::ReadOnly));
        QCOMPARE(second.readAll(), QByteArray("Second member"));
        QFile nested(batchFolder.filePath("INNER.LBR"));
        QVERIFY(nested.open(QIODevice::ReadOnly));
        QFile library(scratch.filePath("lbr"));
        QVERIFY(library.open(QIODevice::ReadOnly));
        QCOMPARE(nested.readAll(), library.readAll());
        second.close();
        nested.close();
        exportBatch();
        QTRY_VERIFY(batchStatus->text().startsWith("0 exported · 2 skipped"));
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        outerMembers->setCurrentCell(0, 0);
        outer->activateWindow();
        outerMembers->setFocus();
        QTRY_VERIFY(outerMembers->hasFocus());
        QTest::keyClick(outerMembers, Qt::Key_V);
        QTRY_VERIFY(opened("INNER.LBR"));
        auto *innerMembers = opened("INNER.LBR")->findChild<QTableWidget *>("archiveMembers");
        QVERIFY(innerMembers);
        QTRY_VERIFY(innerMembers->hasFocus());
        auto *inner = opened("INNER.LBR");
        auto *innerExport = inner->findChild<QPushButton *>("exportArchiveSelection");
        auto *innerStatus = inner->findChild<QLabel *>("archiveExportStatus");
        QVERIFY(innerExport && innerStatus);
        innerMembers->selectAll();
        QCOMPARE(innerMembers->selectionModel()->selectedRows().size(), 2);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        batchChooser.start(25);
        innerExport->click();
        batchChooser.stop();
        QTRY_VERIFY(innerStatus->text().startsWith("2 exported · 0 skipped"));
        QFile hello(batchFolder.filePath("HELLO.TQT"));
        QVERIFY(hello.open(QIODevice::ReadOnly));
        QCOMPARE(hello.readAll(), QByteArray("A"));
        QFile other(batchFolder.filePath("OTHER.TXT"));
        QVERIFY(other.open(QIODevice::ReadOnly));
        QCOMPARE(other.readAll(), QByteArray("Other member"));
        QTemporaryDir originalFolder;
        QVERIFY(originalFolder.isValid());
        batchDestination = originalFolder.path();
        auto *batchStream = inner->findChild<QComboBox *>("archiveExportStream");
        QVERIFY(batchStream);
        batchStream->setCurrentIndex(1);
        batchChooser.start(25);
        innerExport->click();
        batchChooser.stop();
        QTRY_VERIFY(innerStatus->text().startsWith("2 exported · 0 skipped"));
        QFile originalMember(originalFolder.filePath("HELLO.TQT")), expectedMember(scratch.filePath("sq"));
        QVERIFY(originalMember.open(QIODevice::ReadOnly));
        QVERIFY(expectedMember.open(QIODevice::ReadOnly));
        QCOMPARE(originalMember.readAll(), expectedMember.readAll());
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        inner->activateWindow();
        innerMembers->setCurrentCell(0, 0);
        innerMembers->setFocus();
        QTRY_VERIFY(innerMembers->hasFocus());
        QTest::keyClick(innerMembers, Qt::Key_V);
        QTRY_VERIFY(opened("HELLO.TQT"));
        auto *memberText = opened("HELLO.TQT")->findChild<QPlainTextEdit *>("filePreviewText");
        QVERIFY(memberText);
        auto *memberDialog = opened("HELLO.TQT");
        auto *exportMember = memberDialog->findChild<QPushButton *>("exportArchiveMember");
        auto *memberStream = memberDialog->findChild<QComboBox *>("previewStream");
        QVERIFY(exportMember && memberStream);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, true);
        for (int index : {0, 1}) {
            memberStream->setCurrentIndex(index);
            const auto destination = scratch.filePath(QString("export-%1").arg(index));
            QTimer chooser;
            connect(&chooser, &QTimer::timeout, this, [&] {
                if (auto *dialog = fileDialog()) {
                    auto *edit = dialog->findChild<QLineEdit *>("fileNameEdit");
                    if (!edit) return;
                    edit->setText(destination);
                    QMetaObject::invokeMethod(dialog, "accept");
                }
            });
            chooser.start(25);
            exportMember->click();
            chooser.stop();
            QFile exported(destination), squeezed(scratch.filePath("sq"));
            QVERIFY2(exported.open(QIODevice::ReadOnly), qPrintable(QDir(scratch.path()).entryList(QDir::Files).join(", ")));
            QVERIFY(squeezed.open(QIODevice::ReadOnly));
            QCOMPARE(exported.readAll(), index == 0 ? QByteArray("A") : squeezed.readAll());
        }
        const auto beforeCancel = QDir(scratch.path()).entryList();
        QTimer cancelExport;
        connect(&cancelExport, &QTimer::timeout, this, [] {
            if (auto *dialog = fileDialog()) dialog->reject();
        });
        cancelExport.start(25);
        exportMember->click();
        cancelExport.stop();
        QCOMPARE(QDir(scratch.path()).entryList(), beforeCancel);
        QApplication::setAttribute(Qt::AA_DontUseNativeDialogs, false);
        QTest::keyClick(memberText, Qt::Key_Escape);
        QTRY_VERIFY(!opened("HELLO.TQT"));
        QTRY_VERIFY(innerMembers->hasFocus());
        QCOMPARE(innerMembers->currentRow(), 0);
        QTest::keyClick(innerMembers, Qt::Key_Escape);
        QTRY_VERIFY(!opened("INNER.LBR"));
        QTRY_VERIFY(outerMembers->hasFocus());
        QCOMPARE(outerMembers->currentRow(), 0);
        openMember(outer, "INNER.LBR");
        QTRY_VERIFY(opened("INNER.LBR"));
        outer->close();
        inner = opened("INNER.LBR");
        QVERIFY(inner);
        openMember(inner, "HELLO.TQT");
        QTRY_VERIFY(opened("HELLO.TQT"));
        inner->close();
        auto *child = opened("HELLO.TQT");
        QVERIFY(child);
        auto *text = child->findChild<QPlainTextEdit *>("filePreviewText");
        QVERIFY(text);
        QCOMPARE(text->toPlainText(), QString("A"));
        child->close();
        QVERIFY(source.open(QIODevice::ReadOnly));
        QCOMPARE(source.readAll(), original);
    }

};
QTEST_MAIN(GuiCheck)
#include "gui_check.moc"
