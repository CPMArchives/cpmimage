#include "zoom_shortcuts.h"
#include "build_info.h"
#include "zoom_shortcuts.h"
#include "directory_preview.h"
#include <QPointer>
#include <QFormLayout>
#include <QSpinBox>
#include <QDateTime>
// SPDX-License-Identifier: GPL-3.0-or-later
#include "investigation_dialog.h"
#include "physical_comparison.h"
#include "physical_disk_inspector.h"
#include "wordstar_preview.h"
#include "wordstar_pages.h"
#include <QStackedWidget>
#include <QTextCursor>
#include <QTextCharFormat>
#include "window.h"
#include "command_console.h"
#include "menu_access.h"
#include "file_attributes.h"
#include "disk_format_editor.h"
#include "format_diagnostics.h"
#include "filesystem_inspector.h"
#include "filesystem_check.h"
#include <QEventLoop>
#include <QMetaMethod>
#include <QLocale>
#include <QCryptographicHash>
#include <algorithm>
#include <utility>
#include <QCloseEvent>
#include <QComboBox>
#include <QFileDialog>
#include <QFileInfo>
#include <QDir>
#include <QApplication>
#include <QClipboard>
#include <QMimeData>
#include <QDrag>
#include <QTextBrowser>
#include <QDesktopServices>
#include <QEventLoop>
#include <QDragEnterEvent>
#include <QTemporaryDir>
#include <QSaveFile>
#include <memory>
#include <QUrl>
#include <QStandardPaths>
#include <QKeySequence>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QPushButton>
#include <QTableWidget>
#include <QListWidget>
#include <QSplitter>
#include <QPainter>
#include <QStyle>
#include <QStyleHints>
#include <QUuid>
#include <QSignalBlocker>
#include <QVBoxLayout>
#include <QRegularExpression>
#include <cmath>
#include <QDialog>
#include <QDialogButtonBox>
#include <QFile>
#include <QGroupBox>
#include <QMenuBar>
#include <QMenu>
#include <QAction>
#include <QSettings>
#include <QLineEdit>
#include <QKeyEvent>
#include <QInputDialog>
#include <QCheckBox>
#include <QProgressBar>
#include <QMessageBox>
#include <QTextEdit>
#include <QPlainTextEdit>
#include <QFontDatabase>
#include <QStringDecoder>
#include <QScrollBar>
#include <QShortcut>
#include <QScopeGuard>
#include <QContextMenuEvent>
#include <QTextBlock>
#ifdef Q_OS_WIN
#include <windows.h>
#else
#include <signal.h>
#endif

static constexpr auto cutMime = "application/x-cpmimage-cut";
static constexpr auto receiptMime = "application/x-cpmimage-receipt";

class TransferFiles : public QMimeData {
public:
    QPointer<Window> origin;
    quint64 revision = 0;
    QString session;
    QHash<QString, QString> names;
};

// Only revision-checked identifiers from the active catalogue can restore a choice.
// Historical source labels (22DISK, SCopy) are search terms only.
static QJsonObject layoutAlias(const QJsonObject &row, const QString &name) {
    for (const auto &value : row["catalogue_status"].toObject()["layout_aliases"].toArray()) {
        const auto alias = value.toObject();
        if (alias["id"].toString() == name) return alias;
    }
    return {};
}

Window::Window(QString root, QString python, QString helper, int deadlineMs, int graceMs, QString noticesPath, QString settingsFile, QString definitionStore)
    : root(root), python(python), helper(helper), deadlineMs(deadlineMs), graceMs(graceMs), definitionStore(definitionStore) {
#ifndef Q_OS_WIN
    process.setUnixProcessParameters(QProcess::UnixProcessFlag::CreateNewSession);
#endif
    connect(&process, &QProcess::started, this, [this] {
        if (!containReader()) {
            stopReader(); fail("Cannot contain the image reader process tree."); return;
        }
        sendPending();
    });
    cancellationDeadline.setSingleShot(true);
    connect(&cancellationDeadline, &QTimer::timeout, this, [this] {
        stopReader(); resetImage();
        if (busy) fail("The image reader did not respond to cancellation and was stopped. Open the image again.");
    });
    setWindowTitle(workbenchWindowTitle());
    settings = settingsFile.isEmpty() ? new QSettings("CPMArchives", "cpmimage", this) :
        new QSettings(settingsFile, QSettings::IniFormat, this);
    const bool validSettings = filenamePolicy.load(*settings);
    auto *preferences = menuBar()->addMenu("Settings");
    auto *filenameSettings = preferences->addAction("Filename translations…");
    filenameSettings->setObjectName("filenameSettingsAction");
    filenameSettings->setShortcut(QKeySequence::Preferences);
    addAction(filenameSettings);
    connect(filenameSettings, &QAction::triggered, this, &Window::editFilenameSettings);
    for (const auto &option : QList<QPair<QString,QString>>{
            {"Keep automatic save backups", "saveBackups"},
            {"Save disk definitions beside images", "saveSidecar"},
            {"Show routine disk-definition save warnings", "warnSaveSidecar"},
            {"Convert single-file exports to text", "textExport"}}) {
        auto *action = preferences->addAction(option.first);
        action->setCheckable(true);
        action->setChecked(settings->value(option.second, option.second != "textExport").toBool());
        connect(action, &QAction::toggled, this, [this, option](bool checked) {
            settings->setValue(option.second, checked);
        });
    }
    auto *formatFavorites = preferences->addAction("Format favorites…");
    connect(formatFavorites, &QAction::triggered, this, [this] {
        QStringList entries = settings->value("formatFavorites").toStringList();
        entries.sort(Qt::CaseInsensitive);
        for (auto &entry : entries) {
            const bool available = std::any_of(catalogueRows.begin(), catalogueRows.end(), [&](const auto &row) {
                return row.toObject()["id"].toString() == entry || !layoutAlias(row.toObject(), entry).isEmpty();
            });
            if (!available) entry += " (unavailable in this catalogue)";
        }
        QMessageBox::information(this, "Format favorites",
            entries.isEmpty() ? QString("No favorites saved.") : entries.join('\n'));
    });
    auto *help = menuBar()->addMenu("Help");
    auto *about = help->addAction("About BetterW/B");
    about->setObjectName("aboutWorkbenchAction");
    about->setMenuRole(QAction::AboutRole);
    connect(about, &QAction::triggered, this, [this] { showWorkbenchAbout(this); });
    auto *guide = help->addAction("BetterW/B Help");
    guide->setShortcut(QKeySequence::HelpContents);
    connect(guide, &QAction::triggered, this, [this] {
        QDialog dialog(this);
        dialog.setWindowTitle("BetterW/B Help");
        dialog.resize(650, 540);
        auto *layout = new QVBoxLayout(&dialog);
        auto *search = new QLineEdit(&dialog);
        search->setPlaceholderText("Find in Help");
        layout->addWidget(search);
        auto *text = new QTextBrowser(&dialog);
        QFile markdown(":/help/guide.md");
        if (markdown.open(QIODevice::ReadOnly))
            text->setMarkdown(QString::fromUtf8(markdown.readAll()));
        layout->addWidget(text);
        connect(search, &QLineEdit::returnPressed, &dialog, [search, text] {
            if (search->text().isEmpty() || text->find(search->text())) return;
            text->moveCursor(QTextCursor::Start);
            text->find(search->text());
        });
        dialog.exec();
    });
    connect(help->addAction("Online Help"), &QAction::triggered, this, [] {
        QDesktopServices::openUrl(QUrl("https://github.com/CPMArchives/cpmimage/blob/main/docs/HELP.md"));
    });
    auto *licenses = help->addAction("License notices…");
    connect(licenses, &QAction::triggered, this, [this, noticesPath] {
        QDialog dialog(this); dialog.setWindowTitle("License notices"); dialog.resize(760, 540);
        auto *box = new QVBoxLayout(&dialog);
        auto *text = new QTextEdit; text->setReadOnly(true);
        QFile summary(QDir(noticesPath).filePath("THIRD-PARTY-NOTICES.txt"));
        text->setPlainText(summary.open(QIODevice::ReadOnly) ? QString::fromUtf8(summary.readAll()) :
            "cpmimage prototype: GPL-3.0-or-later. See the package's license-notice files.");
        box->addWidget(text);
        auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close);
        connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
        box->addWidget(buttons); dialog.exec();
    });
    resize(580, 580);
    auto *central = new QWidget(this);
    auto *layout = new QVBoxLayout(central);
    auto *toolbarWidget = new QWidget(central);
    toolbarWidget->setObjectName("mainToolbar");
    auto *toolbar = new QHBoxLayout(toolbarWidget);
    toolbar->setContentsMargins(0,0,0,0);
    formats = new QPushButton("Open or create an image first");
    formats->setObjectName("chooseFormat");

    openButton = new QPushButton("Open Image…");
    exportButton = new QPushButton("Export…");
    exportButton->setObjectName("toolbarExport");
    exportButton->setToolTip("Export… (X)");
    cancelButton = new QPushButton("Cancel");
    cancelButton->setObjectName("cancelOperation");
    openButton->setToolTip("Open image (Ctrl+O / Command+O)");
    auto *newButton = new QPushButton("New");
    newButton->setObjectName("toolbarNew");
    auto *saveButton = new QPushButton("Save");
    saveButton->setObjectName("toolbarSave");
    auto *importButton = new QPushButton("Import");
    importButton->setObjectName("toolbarImport");
    const QList<std::pair<QPushButton *, const char *>> toolbarButtons = {
        {openButton, "open"}, {newButton, "new"}, {saveButton, "save"},
        {importButton, "import"}, {exportButton, "export"}
    };
    const auto addCaption = [](QHBoxLayout *row, QWidget *icon, const QString &title) {
        auto *column = new QVBoxLayout;
        column->setSpacing(0);
        column->addWidget(icon, 0, Qt::AlignHCenter);
        auto *caption = new QLabel(title);
        caption->setAlignment(Qt::AlignCenter);
        column->addWidget(caption);
        row->addLayout(column);
    };
    auto *workbenchWidget = new QWidget(central);
    workbenchWidget->setObjectName("workbenchToolbar");
    auto *workbench = new QHBoxLayout(workbenchWidget);
    workbench->setContentsMargins(0, 0, 0, 0);
    QList<std::pair<QPushButton *, const char *>> workbenchIcons;
    for (const auto &[label, icon] : {
             std::pair{"Analyze Disk", "analyze-disk"}, std::pair{"Physical Disk", "physical-disk"},
             std::pair{"Filesystem", "filesystem"}, std::pair{"Compare Images", "compare-images"},
             std::pair{"Check Filesystem", "check-filesystem"}}) {
        auto *sample = new QPushButton(workbenchWidget);
        sample->setObjectName(QString("workbench-%1").arg(icon));
        sample->setAccessibleName(label);
        sample->setToolTip(label);
        sample->setIconSize(QSize(64, 64));
        sample->setFlat(true);
        sample->setStyleSheet("QPushButton { border: none; background: transparent; padding: 4px; }"
                              "QPushButton:focus { background: palette(mid); }");
        addCaption(workbench, sample, label);
        workbenchIcons.append({sample, icon});
    }
    workbench->addStretch();

    const auto updateToolbarIcons = [toolbarWidget, toolbarButtons, workbenchIcons] {
        const auto scheme = QApplication::styleHints()->colorScheme();
        const bool dark = scheme == Qt::ColorScheme::Dark ||
            (scheme == Qt::ColorScheme::Unknown &&
             toolbarWidget->palette().color(QPalette::Window).lightness() < 128);
        const auto theme = dark ? "dark" : "light";
        const auto artwork = [theme](const char *icon) {
            return QIcon(QString(":/icons/toolbar/%1/%2.png").arg(theme, icon));
        };
        for (const auto &[button, icon] : toolbarButtons)
            button->setIcon(artwork(icon));
        for (const auto &[button, icon] : workbenchIcons)
            button->setIcon(artwork(icon));
    };
    connect(QApplication::styleHints(), &QStyleHints::colorSchemeChanged,
            toolbarWidget, updateToolbarIcons, Qt::QueuedConnection);
    connect(qApp, &QApplication::paletteChanged, toolbarWidget, updateToolbarIcons, Qt::QueuedConnection);
    updateToolbarIcons();
    for (const auto &entry : toolbarButtons) {
        auto *button = entry.first;
        button->setAccessibleName(button->text());
        if (button->toolTip().isEmpty()) button->setToolTip(button->text());
        button->setIconSize(QSize(64, 64));
        button->setText({});
        button->setFlat(true);
        button->setStyleSheet("QPushButton { border: none; background: transparent; padding: 4px; }"
                              "QPushButton:focus { background: palette(mid); }");
    }
    addCaption(toolbar, openButton, "Open");
    addCaption(toolbar, newButton, "New");
    addCaption(toolbar, saveButton, "Save");
    addCaption(toolbar, importButton, "Import");
    addCaption(toolbar, exportButton, "Export");
    layout->addWidget(toolbarWidget);
    layout->addWidget(workbenchWidget);
    toolbar->addStretch();

    auto *imageRow=new QHBoxLayout;
    auto *layoutLabel=new QLabel("Image layout:");layoutLabel->setBuddy(formats);
    formats->setAccessibleName("Image layout");imageRow->addWidget(layoutLabel);
    imageRow->addWidget(formats,1);
    imageInfoButton=new QPushButton;
    imageInfoButton->setObjectName("imageInformation");
    imageInfoButton->setAccessibleName("Image information");
    imageInfoButton->setToolTip("Image information");
    QPixmap informationIcon(64, 64);
    informationIcon.setDevicePixelRatio(2);
    informationIcon.fill(Qt::transparent);
    {
        QPainter painter(&informationIcon);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.setPen(QPen(QColor("#81929d"), 3.5));
        painter.drawEllipse(QRectF(3, 3, 26, 26));
        painter.setPen(QPen(QColor("#dce6ec"), 2));
        painter.drawEllipse(QRectF(3, 3, 26, 26));
        painter.setPen(QPen(QColor("#00cbe8"), 3.5, Qt::SolidLine, Qt::RoundCap));
        painter.drawPoint(QPointF(16, 10));
        painter.drawLine(QPointF(16, 15), QPointF(16, 22));
    }
    imageInfoButton->setIcon(QIcon(informationIcon));
    imageInfoButton->setIconSize(QSize(32, 32));
    imageInfoButton->setFlat(true);
    imageInfoButton->setStyleSheet("QPushButton { border: none; background: transparent; padding: 4px; }"
                                  "QPushButton:focus { background: palette(mid); }");
    imageRow->addWidget(imageInfoButton);
    layout->addLayout(imageRow);
    source = new QLabel("No image open");
    source->setTextFormat(Qt::PlainText);
    source->setObjectName("imageName");
    source->setSizePolicy(QSizePolicy::Ignored,QSizePolicy::Preferred);
    source->setMinimumWidth(0);
    source->setTextInteractionFlags(Qt::TextSelectableByMouse);
    layout->addWidget(source);
    openingNotice = new QWidget;
    auto *noticeLayout = new QVBoxLayout(openingNotice);
    noticeLayout->setContentsMargins(0, 0, 0, 0);
    readOnlyNotice = new QLabel;
    readOnlyNotice->setObjectName("readOnlyNotice");
    readOnlyNotice->setTextFormat(Qt::PlainText);
    readOnlyNotice->setWordWrap(true);
    readOnlyNotice->setTextInteractionFlags(Qt::TextSelectableByMouse);
    noticeLayout->addWidget(readOnlyNotice);
    auto *actions = new QHBoxLayout;
    auto noticeButton = [actions](const char *name, const QString &text) {
        auto *button = new QPushButton(text);
        button->setObjectName(name);
        actions->addWidget(button);
        return button;
    };
    noticeDetails = noticeButton("noticeDetails", "Image details…");
    noticeInspect = noticeButton("noticeInspect", "Inspect disk…");
    noticeFormats = noticeButton("noticeFormats", "Try another format…");
    noticeConvert = noticeButton("noticeConvert", "Convert to Editable Image…");
    actions->addStretch();
    noticeLayout->addLayout(actions);
    connect(noticeDetails, &QPushButton::clicked, this, [this] {
        if (openingFailure.isEmpty()) { showImageInformation(); return; }
        QMessageBox box(QMessageBox::Information, "Opening details", {}, QMessageBox::Ok, this);
        box.setTextFormat(Qt::PlainText);
        box.setText(openingFailure);
        box.setInformativeText(openingDiagnostic);
        box.exec();
    });
    connect(noticeInspect, &QPushButton::clicked, this, [this] { showPhysicalDiskInspector(); });
    connect(noticeFormats, &QPushButton::clicked, formats, &QPushButton::click);
    connect(noticeConvert, &QPushButton::clicked, this, &Window::offerReadOnlyConversion);
    openingNotice->hide();
    layout->addWidget(openingNotice);
    auto *splitter = new QSplitter;
    splitter->setObjectName("browserSplitter");
    userAreas = new QListWidget;
    userAreas->setObjectName("userAreas");
    userAreas->setSelectionMode(QAbstractItemView::SingleSelection);
    userAreas->setIconSize(QSize(24, 24));
    userAreas->setAccessibleName("CP/M user areas");
    for (int area = 0; area < 16; ++area) {
        auto *item = new QListWidgetItem(QString::number(area), userAreas);
        item->setData(Qt::UserRole, area);
    }
    auto *areaPane = new QWidget;
    auto *areaLayout = new QVBoxLayout(areaPane);
    areaLayout->setContentsMargins(0,0,0,0);
    areaLayout->addWidget(new QLabel("User areas"));
    areaLayout->addWidget(userAreas);
    splitter->addWidget(areaPane);
    class FileTable : public QTableWidget {
    public:
        FileTable() : QTableWidget(0, 8) {}
        std::function<void()> dragFiles;
    protected:
        void startDrag(Qt::DropActions) override { dragFiles(); }
    };
    auto *fileTable = new FileTable;
    fileTable->dragFiles = [this] { offerFiles(true); };
    table = fileTable;
    table->setObjectName("fileList");
    table->setAccessibleName("Files in selected user area");
    table->setHorizontalHeaderLabels({"Filename", "Size (bytes)", "Attributes", "User", "Records", "Created", "Modified", "Accessed"});
    auto *header = table->horizontalHeader();
    header->setSectionsMovable(true);
    header->moveSection(header->visualIndex(4), 1);
    for (int column : {3, 5, 6, 7}) table->hideColumn(column);
    table->setTabKeyNavigation(false);
    for (auto *pane : {static_cast<QAbstractItemView *>(userAreas),
                       static_cast<QAbstractItemView *>(table)}) {
        pane->installEventFilter(this);
        pane->setStyleSheet("QAbstractItemView { border: 2px solid transparent; }"
                            "QAbstractItemView:focus { border-color: palette(highlight); }");
    }
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setSelectionMode(QAbstractItemView::ExtendedSelection);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->horizontalHeader()->setSectionResizeMode(0, QHeaderView::Interactive);
    table->setColumnWidth(0, 170);
    header->restoreState(settings->value("fileColumns/layout").toByteArray());
    const auto saveColumns = [this, header] {
        settings->setValue("fileColumns/layout", header->saveState());
    };
    connect(header, &QHeaderView::sectionMoved, this, saveColumns);
    connect(header, &QHeaderView::sectionResized, this, saveColumns);
    header->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(header, &QHeaderView::customContextMenuRequested, this, [this, header, saveColumns](const QPoint &point) {
        QMenu menu;
        auto *columns = menu.addMenu("Choose Columns");
        for (int column = 1; column < table->columnCount(); ++column) {
            auto *action = columns->addAction(table->horizontalHeaderItem(column)->text());
            action->setCheckable(true);
            action->setChecked(!table->isColumnHidden(column));
            const bool forceUser = column == 3 && userAreas->currentRow() == 0;
            action->setEnabled(!forceUser);
            connect(action, &QAction::toggled, this, [this, column, saveColumns](bool shown) {
                if (column == 3) settings->setValue("fileColumns/user", shown);
                table->setColumnHidden(column, !shown);
                saveColumns();
            });
        }
        menu.exec(header->mapToGlobal(point));
    });
    table->verticalHeader()->hide();
    table->setAlternatingRowColors(true);
    table->setSortingEnabled(true);
    table->sortItems(0, Qt::AscendingOrder);
    splitter->addWidget(table);
    splitter->setStretchFactor(1, 1);
    splitter->setSizes({90, 470});
    layout->addWidget(splitter, 1);
    auto *selectAll = new QAction("Select all", table);
    selectAll->setShortcut(QKeySequence::SelectAll);
    selectAll->setShortcutContext(Qt::WidgetShortcut);
    table->addAction(selectAll);
    connect(selectAll, &QAction::triggered, table, &QTableWidget::selectAll);

    status = new QLabel("Open an image to choose its disk definition.");
    status->setObjectName("selectionStatus");
    status->setTextFormat(Qt::PlainText);
    status->setWordWrap(true);
    status->setTextInteractionFlags(Qt::TextSelectableByMouse);
    auto *statusRow=new QHBoxLayout;
    statusRow->addWidget(status,1);
    diskSpace = new QLabel;
    diskSpace->setObjectName("diskSpace");
    diskSpace->setToolTip("Free and total CP/M filesystem space across all user areas.");
    diskSpace->hide();
    statusRow->addWidget(diskSpace);
    statusRow->addWidget(cancelButton);
    progress=new QProgressBar; progress->setObjectName("exportProgress"); progress->hide();
    layout->addWidget(progress);
    reportButton=new QPushButton("Export report…"); reportButton->setObjectName("exportReport"); reportButton->setEnabled(false);
    reportButton->hide();
    statusRow->addWidget(reportButton);
    layout->addLayout(statusRow);
    connect(reportButton,&QPushButton::clicked,this,&Window::showExportReport);
    table->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(table,&QTableWidget::customContextMenuRequested,this,[this](const QPoint &point){
        if(busy || session.isEmpty()) return;
        const auto *item=table->itemAt(point);
        if(item && !item->isSelected()) table->selectRow(item->row());
        table->setFocus(Qt::MouseFocusReason);
        setBusy(busy);
        QMenu menu;menu.setObjectName("fileActionsPopup");menu.setToolTipsVisible(true);
        menu.addAction(viewFileAction);menu.addAction(findChild<QAction *>("editExportFilesAction"));
        menu.addSeparator();
        for(const auto *name:{"copyFilesAction","cutFilesAction","pasteFilesAction"})menu.addAction(findChild<QAction *>(name));
        menu.addSeparator();
        for(const auto *name:{"renameFileAction","move","delete","attrs"})menu.addAction(findChild<QAction *>(name));
        menu.exec(table->viewport()->mapToGlobal(point));
    });
    userAreas->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(userAreas,&QListWidget::customContextMenuRequested,this,[this](const QPoint &point){
        if(busy || session.isEmpty()) return;
        auto *item=userAreas->itemAt(point); if(!item) return;
        userAreas->setCurrentItem(item);
        userAreas->setFocus(Qt::MouseFocusReason);
        QMenu menu; auto *action=menu.addAction("Export…");
        if(menu.exec(userAreas->viewport()->mapToGlobal(point))==action) exportAction->trigger();
    });
    auto *fileMenu=new QMenu("File",this);
    menuBar()->insertMenu(preferences->menuAction(),fileMenu);
    openAction = fileMenu->addAction("Open Image…");
    openAction->setShortcut(QKeySequence::Open);
    connect(openAction,&QAction::triggered,openButton,&QPushButton::click);
    auto *newAction = fileMenu->addAction("New Image…");
    newAction->setShortcut(QKeySequence::New);
    connect(newAction, &QAction::triggered, this, &Window::createImage);
    connect(fileMenu->addAction("Format Image…"), &QAction::triggered, this, [this] {
        if (busy || session.isEmpty()) return;
        const auto answer = QMessageBox::warning(this, "Format working image",
            QString("Erase all filesystem contents in %1 using %2? Reserved system tracks will be preserved. Changes stay private until Save.")
                .arg(QFileInfo(image).fileName(), format),
            QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel);
        if (answer != QMessageBox::Yes) return;
        auto options = initializeOptions(imageGeometry);
        if (options.isEmpty()) return;
        options["op"] = "format_image";
        options["session"] = session;
        begin(options);
    });
    auto *saveAction = fileMenu->addAction("Save");
    saveAction->setShortcut(QKeySequence::Save);
    connect(newButton, &QPushButton::clicked, newAction, &QAction::trigger);
    connect(saveButton, &QPushButton::clicked, saveAction, &QAction::trigger);
    connect(importButton, &QPushButton::clicked, this, [this] { chooseEdit("import"); });
    auto *convertAction = fileMenu->addAction("Convert to Editable Image…");
    convertAction->setObjectName("convertReadOnlyImage");
    connect(convertAction, &QAction::triggered, this, &Window::offerReadOnlyConversion);
    connect(fileMenu, &QMenu::aboutToShow, this, [this, convertAction] {
        convertAction->setEnabled(!busy && !sideOriginal.isEmpty());
        convertAction->setToolTip("Check whether this read-only view can be converted, or explain why no editable conversion is available.");
    });
    auto *saveAsAction = fileMenu->addAction("Save As…");
    saveAsAction->setShortcut(QKeySequence::SaveAs);
    connect(saveAction, &QAction::triggered, this, [this] { chooseSave(false); });
    connect(saveAsAction, &QAction::triggered, this, [this] { chooseSave(true); });
    connect(fileMenu, &QMenu::aboutToShow, this, [this, saveAction, saveAsAction] {
        saveAction->setEnabled(!busy && !session.isEmpty() && sideOriginal.isEmpty());
        saveAsAction->setEnabled(!busy && !session.isEmpty() && sideOriginal.isEmpty());
    });
    connect(fileMenu->addAction("Discard unsaved changes…"), &QAction::triggered, this, [this] {
        if (!busy && dirty && QMessageBox::question(this, "Discard edits", "Discard all unsaved changes?") == QMessageBox::Yes)
            begin({{"op","discard"}, {"session",session}});
    });
    auto *editMenu = menuBar()->addMenu("Edit");
    auto *copy = editMenu->addAction("Copy Files");
    copy->setObjectName("copyFilesAction");
    copy->setShortcut(QKeySequence::Copy);
    connect(copy, &QAction::triggered, this, [this] { offerFiles(false); });
    auto *cut = editMenu->addAction("Cut Files");
    cut->setObjectName("cutFilesAction");
    cut->setShortcut(QKeySequence::Cut);
    connect(cut, &QAction::triggered, this, [this] { offerFiles(false, true); });
    auto *paste = editMenu->addAction("Paste Files");
    paste->setObjectName("pasteFilesAction");
    paste->setShortcut(QKeySequence::Paste);
    connect(paste, &QAction::triggered, this, [this] {
        const auto *mime = QApplication::clipboard()->mimeData();
        if (!mime) return;
        QStringList paths;
        for (const auto &url : mime->urls())
            if (url.isLocalFile()) paths.append(url.toLocalFile());
        if (!paths.isEmpty()) chooseEdit("paste", paths);
    });
    table->viewport()->setAcceptDrops(true);
    userAreas->viewport()->setAcceptDrops(true);
    table->viewport()->installEventFilter(this);
    userAreas->viewport()->installEventFilter(this);
    table->setDragEnabled(true);
    table->setDragDropMode(QAbstractItemView::DragDrop);
    table->viewport()->setAcceptDrops(true);

    auto *rename = editMenu->addAction("Rename…");
    rename->setObjectName("renameFileAction");
    rename->setShortcut(Qt::Key_F2);
    table->addAction(rename);
    connect(rename, &QAction::triggered, this, [this] { chooseEdit("rename"); });
    QMenu *systemTracksMenu=nullptr;
    for (const auto &item : QList<QPair<QString,QString>>{{"Import files…","import"},
            {"Delete…","delete"},{"Move to user area…","move"},{"Attributes…","attrs"},
            {"Export system tracks…","systems_export"},{"Replace system tracks…","systems_import"}}) {
        if (item.second == "systems_export") {
            editMenu->addSeparator();systemTracksMenu=editMenu->addMenu("System Tracks");
            systemTracksMenu->setObjectName("systemTracksMenu");
        }
        auto *action = (item.second.startsWith("systems_") ? systemTracksMenu : editMenu)->addAction(item.first);
        action->setObjectName(item.second);
        if (item.second == "delete") action->setShortcut(QKeySequence::Delete);
        if (item.second == "attrs") action->setShortcut(Qt::Key_F4);
        if (item.second == "move") action->setShortcut(Qt::Key_F6);
        connect(action, &QAction::triggered, this, [this, item] { chooseEdit(item.second); });
    }
    auto *viewSystem = systemTracksMenu->addAction("View Reserved System Tracks…");
    viewSystem->setObjectName("viewReservedSystemTracks");
    connect(systemTracksMenu, &QMenu::aboutToShow, this, [this, viewSystem] {
        viewSystem->setEnabled(!busy && !session.isEmpty());
    });
    connect(viewSystem, &QAction::triggered, this, [this] {
        showDiskHex({}, "Reserved System Tracks", this);
    });
    const auto updateEditActions=[this] {setBusy(busy);};
    connect(editMenu,&QMenu::aboutToShow,this,updateEditActions);
    connect(systemTracksMenu,&QMenu::aboutToShow,this,updateEditActions);
    auto *commentAction = editMenu->addAction("Edit IMD comment…");
    connect(editMenu, &QMenu::aboutToShow, this, [this, commentAction] {
        commentAction->setEnabled(!busy && !session.isEmpty() && sideOriginal.isEmpty() && container == "imd");
    });
    connect(commentAction, &QAction::triggered, this, [this] {
        if (busy || session.isEmpty() || container != "imd") return;
        bool accepted = false;
        const auto comment = QInputDialog::getMultiLineText(this, "Edit IMD comment",
            "Comment", imdComment, &accepted);
        if (accepted && comment != imdComment)
            begin({{"op","imd_comment"},{"session",session},{"comment",comment}});
    });
    exportAction = fileMenu->addAction("Export…");
    exportAction->setObjectName("exportAction");
    connect(exportAction, &QAction::triggered, this, &Window::chooseContextExport);
    auto *editExport=new QAction("Export files…",editMenu);
    editExport->setObjectName("editExportFilesAction");
    editExport->setEnabled(exportAction->isEnabled());
    connect(exportAction,&QAction::changed,editExport,[this,editExport] {editExport->setEnabled(exportAction->isEnabled());});
    connect(editExport,&QAction::triggered,exportAction,&QAction::trigger);
    editMenu->insertAction(editMenu->findChild<QAction *>("delete"),editExport);
    fileMenu->addSeparator();
    imageInfoAction=fileMenu->addAction("Image information…");
    imageInfoAction->setObjectName("imageInformationAction");
    connect(imageInfoAction,&QAction::triggered,this,&Window::showImageInformation);
    connect(imageInfoButton,&QPushButton::clicked,this,&Window::showImageInformation);
    setCentralWidget(central);
    connect(openButton, &QPushButton::clicked, this, &Window::chooseImage);
    connect(exportButton, &QPushButton::clicked, exportAction, &QAction::trigger);
    connect(cancelButton, &QPushButton::clicked, this, &Window::cancel);
    connect(table, &QTableWidget::itemSelectionChanged, this, [this] {
        setBusy(busy); updateSelectionStatus();
    });
    auto *view = menuBar()->addMenu("View");
    auto *workbenchMenu = menuBar()->addMenu("Workbench");
    workbenchMenu->setObjectName("workbenchMenu");
    diskAnalysisAction = workbenchMenu->addAction("Disk Analysis…");
    diskAnalysisAction->setObjectName("diskAnalysisAction");
    connect(diskAnalysisAction, &QAction::triggered, this, &Window::showDiskAnalysis);
    physicalDiskAction = workbenchMenu->addAction("Physical Disk Inspector…");
    physicalDiskAction->setObjectName("physicalDiskInspectorAction");
    connect(physicalDiskAction, &QAction::triggered, this, [this] { showPhysicalDiskInspector(); });
    filesystemInspectorAction = workbenchMenu->addAction("Filesystem Structure Inspector…");
    filesystemInspectorAction->setObjectName("filesystemStructureInspectorAction");
    connect(filesystemInspectorAction, &QAction::triggered, this, [this] { showFilesystemInspector(); });
    filesystemCheckAction = workbenchMenu->addAction("Filesystem Check…");
    filesystemCheckAction->setObjectName("filesystemCheckAction");
    connect(filesystemCheckAction, &QAction::triggered, this, &Window::showFilesystemCheck);
    auto *investigateAction=workbenchMenu->addAction("Investigate Unknown Format…");
    investigateAction->setObjectName("investigateFormatAction");
    connect(investigateAction,&QAction::triggered,this,[this]{
        if(busy)return;
        const QPointer<Window> guard(this);
        auto *dialog=new InvestigationDialog([guard](QJsonObject fields,PhysicalComparison::Reply reply){
            if(!guard){reply({},"The Workbench window closed.");return;}
            guard->requestBrokerResult(std::move(fields),std::move(reply));
        },[guard](QString draft,QString source){if(guard)guard->showDiskFormatEditor({},draft,true,source);},sideOriginal.isEmpty()?(requestedImage.isEmpty()?image:requestedImage):sideOriginal,this);
        registerWorkbenchDialog(dialog);dialog->show();
    });
    auto *physicalCompareAction = workbenchMenu->addAction("Compare Physical Captures…");
    physicalCompareAction->setObjectName("physicalCompareAction");
    connect(physicalCompareAction, &QAction::triggered, this, [this] {
        if (busy) return;
        const QPointer<Window> guard(this);
        auto *dialog = new PhysicalComparison([guard](QJsonObject fields, PhysicalComparison::Reply reply) {
            if (!guard) { reply({}, "The image session has closed."); return; }
            guard->requestBrokerResult(std::move(fields), std::move(reply));
        }, sideOriginal.isEmpty() ? (requestedImage.isEmpty() ? image : requestedImage) : sideOriginal, this);
        registerWorkbenchDialog(dialog); dialog->show();
    });
    auto *consoleAction = workbenchMenu->addAction("Command Console…");
    consoleAction->setObjectName("commandConsoleAction");
    connect(consoleAction, &QAction::triggered, this, [this] {
        const QString sourcePath = sideOriginal.isEmpty() ? (requestedImage.isEmpty() ? image : requestedImage) : sideOriginal;
        CommandConsole::Context context{sourcePath, format, activeCatalogue, catalogueRows, directoryEntries, dirty};
        context.settingsFile = settings->fileName();
        const QPointer<Window> guard(this);
        requestBrokerResult({{"op", "console_context"}}, [guard, context](QJsonObject result, QString error) mutable {
            if (!guard) return;
            if (!error.isEmpty()) { QMessageBox::warning(guard, "Command Console", error); return; }
            context.definitions = result["definitions"].toString();
            context.formats = result["formats"].toArray();
            auto *console = new CommandConsole({guard->root, guard->python, guard->helper, {}}, context, [] {
                QStringList paths;
                for (auto *widget : QApplication::allWidgets()) if (auto *window = qobject_cast<Window *>(widget)) {
                    const QString source = window->sideOriginal.isEmpty() ? (window->requestedImage.isEmpty() ? window->image : window->requestedImage) : window->sideOriginal;
                    if (!source.isEmpty()) paths.append(source);
                }
                return paths;
            }, guard);
            connect(console,&CommandConsole::editedCopyReady,guard,[guard](const QString &path){if(guard)emit guard->imagePicked(path);});
            guard->registerWorkbenchDialog(console); console->show();
        });
    });
    bindWorkbenchAction("analyze-disk", diskAnalysisAction);
    bindWorkbenchAction("physical-disk", physicalDiskAction);
    bindWorkbenchAction("filesystem", filesystemInspectorAction);
    bindWorkbenchAction("check-filesystem", filesystemCheckAction);
    findChild<QPushButton *>("workbench-compare-images")->setEnabled(false);
    viewFileAction = view->addAction("View File…");
    viewFileAction->setObjectName("viewFileAction");
    connect(viewFileAction, &QAction::triggered, this, [this] { viewFile(); });
    connect(table, &QTableWidget::cellDoubleClicked, viewFileAction, &QAction::trigger);
    const auto addToolbarToggle = [this, view](const char *label, const char *key,
                                                QWidget *widget, bool defaultVisible) {
        auto *action = view->addAction(label);
        action->setObjectName(key);
        action->setCheckable(true);
        action->setChecked(settings->value(key, defaultVisible).toBool());
        widget->setVisible(action->isChecked());
        connect(action, &QAction::toggled, this, [this, widget, key](bool visible) {
            widget->setVisible(visible);
            settings->setValue(key, visible);
        });
    };
    addToolbarToggle("Toolbar", "toolbarVisible", toolbarWidget, true);
    addToolbarToggle("Workbench Toolbar", "workbenchToolbarVisible", workbenchWidget, false);
    showAllAction = view->addAction("Show All User Areas");
    showAllAction->setCheckable(true);
    showAllAction->setShortcut(QKeySequence(Qt::CTRL | Qt::SHIFT | Qt::Key_A));
    connect(showAllAction, &QAction::triggered, this, [this](bool checked) {
        userAreas->setCurrentRow(checked ? 0 : previousUserArea + 1);
    });
    connect(userAreas, &QListWidget::currentItemChanged, this, [this](QListWidgetItem *item) {
        if (item && item->data(Qt::UserRole).toInt() >= 0)
            previousUserArea = item->data(Qt::UserRole).toInt();
        showUserArea();
    });
    externalCatalogueAction = fileMenu->addAction("Load diskdefs catalogue…");
    bundledCatalogueAction = fileMenu->addAction("Use bundled diskdefs");
    diskFormatEditorAction = fileMenu->addAction("Disk Format Editor…");
    diskFormatEditorAction->setObjectName("diskFormatEditorAction");
    connect(diskFormatEditorAction, &QAction::triggered, this, [this] { showDiskFormatEditor({}, {}, workspaceManaged); });
    connect(externalCatalogueAction, &QAction::triggered, this, [this] {
        const auto path = QFileDialog::getOpenFileName(this, "Load diskdefs catalogue", cataloguePath);
        if (!path.isEmpty()) loadCatalogue(path);
    });
    connect(bundledCatalogueAction, &QAction::triggered, this, [this] { loadCatalogue(); });
    connect(formats, &QPushButton::clicked, this, [this] {
        if(session.isEmpty() && image==physicalPath && !physicalPath.isEmpty()){
            requestedImage=physicalPath;inspectedHash=physicalHash;inspectedContainer=physicalContainer;chooseFormat({},false);return;
        }
        inspectedHash = snapshotHash;
        inspectedContainer = container;
        chooseFormat({}, true);
    });
    connect(&process, &QProcess::readyReadStandardOutput, this, &Window::readReply, Qt::QueuedConnection);
    // Discard diagnostics continuously; they never become unbounded retained UI state.
    connect(&process, &QProcess::readyReadStandardError, this, [this] { process.readAllStandardError(); });
    connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError e) {
        if (busy && e == QProcess::FailedToStart) fail("Cannot start the isolated image reader. Check the local Python path.");
    });
    connect(&process, qOverload<int,QProcess::ExitStatus>(&QProcess::finished), this,
            [this](int, QProcess::ExitStatus) {
        cancellationDeadline.stop(); deadline.stop(); pending.clear();
#ifdef Q_OS_WIN
        if (readerJob) { CloseHandle(static_cast<HANDLE>(readerJob)); readerJob = nullptr; }
#endif
        if (busy) fail("The image reader stopped unexpectedly. Open the image again.");
        resetImage();
        if (closing) std::exchange(closing, {})();
    });
    deadline.setSingleShot(true);
    connect(&deadline, &QTimer::timeout, this, [this] {
        cancel();
        status->setText("Taking too long. Cancelling the operation…");
    });
    configureMenuAccess(menuBar());
    connect(QApplication::clipboard(),&QClipboard::dataChanged,this,[this]{setBusy(busy);});
    resetImage();
    if (!validSettings) status->setText("Saved filename mappings are invalid. Defaults are in use; review Settings → Filename translations.");
}

Window::~Window() {
    process.disconnect(this);
    process.closeWriteChannel();
    if (!process.waitForFinished(250)) { stopReader(); process.waitForFinished(2000); }
#ifdef Q_OS_WIN
    if (readerJob) CloseHandle(static_cast<HANDLE>(readerJob));
#endif
}
bool Window::containReader() {
#ifdef Q_OS_WIN
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    if (!job) return false;
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    HANDLE child = OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, FALSE, DWORD(process.processId()));
    const bool ok = child && SetInformationJobObject(job, JobObjectExtendedLimitInformation,
        &limits, sizeof(limits)) && AssignProcessToJobObject(job, child);
    if (child) CloseHandle(child);
    if (!ok) { CloseHandle(job); return false; }
    readerJob = job;
#endif
    return true;
}
void Window::stopReader() {
    pending.clear();
#ifdef Q_OS_WIN
    if (readerJob) TerminateJobObject(static_cast<HANDLE>(readerJob), 1);
#else
    if (process.processId() > 0) ::kill(-pid_t(process.processId()), SIGKILL);
#endif
    process.kill();
}
void Window::sendPending() {
    if (!pending.isEmpty()) { process.write(pending); pending.clear(); }
}
void Window::resetImage() {
    dirty = false; writeConfirmed = false; unpublished = false;
    session.clear(); image.clear(); directoryEntries = {}; imageNote.clear();
    openingFailure.clear(); openingDiagnostic.clear(); readOnlyView = {};
    snapshotHash.clear(); exportDiagnostics.clear();
    diskSpace->hide();
    { QSignalBlocker block(userAreas); userAreas->setCurrentItem(nullptr); userAreas->clearSelection(); }
    // Selection callbacks can enter widget/accessibility code while rows are being
    // removed. Clear selection before deleting items and notify only after reset.
    {
        const QSignalBlocker block(table);
        table->clearSelection();
        table->setCurrentItem(nullptr);
        table->setSortingEnabled(false);
        table->setRowCount(0);
        table->setSortingEnabled(true);
    }
    updateUserAreas();
    source->setText("No image open"); source->setToolTip({});
    formats->setText("Open or create an image first");
    setWindowTitle(workbenchWindowTitle()); setBusy(busy);
}
static bool hasCaptureInspector(const QString &container) {
    return container == "imd" || container == "td0" || container == "jv3" || container == "dmk";
}

void Window::updateOpeningNotice() {
    const bool failed = !openingFailure.isEmpty();
    const bool readOnly = !session.isEmpty() && !sideOriginal.isEmpty();
    const bool retained = session.isEmpty() && !physicalPath.isEmpty() && image == physicalPath;
    const bool inspectionOnly = retained && !inspectionStatus.isEmpty();
    openingNotice->setVisible(failed || readOnly || inspectionOnly);
    if (!failed && !readOnly && !inspectionOnly) return;
    openingNotice->setEnabled(!busy);
    noticeDetails->setText(failed ? "Opening details…" : "Image details…");
    noticeDetails->setVisible(failed ? !openingDiagnostic.isEmpty() : readOnly);
    noticeInspect->setVisible(retained || readOnly);
    noticeInspect->setText(retained && !hasCaptureInspector(physicalContainer)
                           ? "Inspect bytes…" : "Inspect disk…");
    noticeFormats->setVisible(retained && !catalogueRows.isEmpty());
    noticeConvert->setVisible(!failed && readOnly && !sideInspection.isEmpty() && sideNumber >= 0);
    if (failed) {
        readOnlyNotice->setText(openingFailure);
        return;
    }
    QString issue = sideInspection.value("first_sector_issue").toString();
    const auto reasons = sideInspection.value("reasons").toArray();
    if (issue.isEmpty() && !reasons.isEmpty()) issue = reasons.first().toString();
    if (inspectionOnly) {
        if (physicalContainer == "jv3" || physicalContainer == "dmk") {
            readOnlyNotice->setText(inspectionStatus + " Inspect the original sectors and any available bytes.");
            return;
        }
        if (physicalContainer == "td0")
            issue = QString("%1 affected sectors. Their contents may be missing or unreliable.").arg(sideInspection.value("affected").toInt());
        readOnlyNotice->setText("Read-only inspection — " + issue + " Inspect the original sectors or try another format.");
        return;
    }
    QString reason = imageNote;
    if (sideNumber >= 0) {
        reason = QString("Only side %1 is open. Workbench cannot safely save the whole disk from this view.").arg(sideNumber);
        if (!issue.isEmpty()) reason += " " + issue;
    } else if (reason.isEmpty() || reason == "None.") {
        reason = "Workbench could not verify how to save this layout safely.";
    }
    if (reason.size() > 480) reason = reason.left(480) + "…";
    if (readOnlyView.value("kind") != "intact_file_recovery") {
        if (!reason.startsWith("Read-only")) reason.prepend("Read-only — ");
        reason += " You can view and export the listed files.";
    }
    readOnlyNotice->setText(reason);
}
void Window::setBusy(bool value) {
    busy = value;
    updateOpeningNotice();
    openButton->setEnabled(!busy);
    openAction->setEnabled(!busy);
    findChild<QPushButton *>("toolbarNew")->setEnabled(!busy);
    for (const auto *name : {"toolbarSave", "toolbarImport"})
        findChild<QPushButton *>(name)->setEnabled(!busy && !session.isEmpty() && sideOriginal.isEmpty());
    formats->setEnabled(!busy && !image.isEmpty() && !catalogueRows.isEmpty());
    formats->setToolTip(image.isEmpty() ? "Open an image, or use New Image to choose a format for a new disk." : "Preview other directory interpretations without changing the image; Apply runs normal checks.");
    externalCatalogueAction->setEnabled(!busy);
    bundledCatalogueAction->setEnabled(!busy);
    diskFormatEditorAction->setEnabled(!busy);
    table->setEnabled(!busy && !session.isEmpty());
    userAreas->setEnabled(!busy && !session.isEmpty());
    showAllAction->setEnabled(userAreas->isEnabled());
    showAllAction->setChecked(userAreas->currentRow() == 0);
    updateExportAction();
    viewFileAction->setEnabled(!busy && !session.isEmpty() &&
                               table->selectionModel()->selectedRows().size() == 1);
    const int selected=table->selectionModel()->selectedRows().size();
    const bool readable=!busy && !session.isEmpty(),writable=readable && sideOriginal.isEmpty();
    for(const auto *name:{"copyFilesAction","cutFilesAction","pasteFilesAction","renameFileAction","delete","move","attrs","import","systems_import"}) {
        auto *action=findChild<QAction *>(name);if(!action)continue;
        const QString id=name;
        bool enabled=writable;
        if(id=="copyFilesAction")enabled=readable && selected>0;
        else if(id=="cutFilesAction")enabled=writable && selected>0;
        else if(id=="pasteFilesAction")enabled=writable && QApplication::clipboard()->mimeData() && QApplication::clipboard()->mimeData()->hasUrls();
        else if(id=="attrs")enabled=writable && selected>0 && selected<=256;
        else if(id=="renameFileAction" || id=="delete" || id=="move")enabled=writable && selected==1;
        action->setEnabled(enabled);
        action->setToolTip(!sideOriginal.isEmpty() && id!="copyFilesAction" ? "This image is read-only. See the read-only explanation above the file list." :
                          !enabled && readable && id!="pasteFilesAction" ? "Select a file for this action." : QString());
    }
    cancelButton->setEnabled(busy);
    cancelButton->setVisible(busy);
    imageInfoButton->setEnabled(!busy && !session.isEmpty());
    imageInfoAction->setEnabled(!busy && !session.isEmpty());
    diskAnalysisAction->setEnabled(!busy && !session.isEmpty());
    physicalDiskAction->setEnabled(!busy && (!session.isEmpty() || !sideInspection.isEmpty() || (!physicalPath.isEmpty() && image==physicalPath)));
    filesystemInspectorAction->setEnabled(!busy && !session.isEmpty());
    filesystemCheckAction->setEnabled(!busy);
    progress->setVisible(busy && batchActive);
    for (const auto &name : {QString("imageDiskBrowseSide")})
        for (auto *button : findChildren<QPushButton *>(name))
            button->setEnabled(!busy && button->property("sideAvailable").toBool());
    emit comparisonAvailabilityChanged();
}
bool Window::confirmWrite() {
    if (!sideOriginal.isEmpty()) { offerReadOnlyConversion(); return false; }
    return writeConfirmed || QMessageBox::question(this, "Confirm format for writing",
        QString("Edit the private working image using %1? Confirm that this is the intended interpretation.").arg(format),
        QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) == QMessageBox::Yes;
}
void Window::chooseEdit(const QString &action, QStringList paths, const TransferFiles *transfer) {
    if (busy || session.isEmpty()) return;
    if (!sideOriginal.isEmpty() && action != "systems_export") { offerReadOnlyConversion(); return; }
    const QPointer<QWidget> previousFocus=QApplication::focusWidget();
    const auto restoreFocus=qScopeGuard([this,previousFocus] {
        QTimer::singleShot(0,this,[this,previousFocus] {
            if(closing || busy || QApplication::activeModalWidget())return;
            QWidget *target=previousFocus?previousFocus.data():table;
            if(!target->isVisible() || !target->isEnabled())return;
            target->window()->activateWindow();target->setFocus(Qt::OtherFocusReason);
        });
    });
    QJsonObject request{{"op","edit"},{"session",session},{"action",action}};
    if (action.startsWith("systems_")) {
        const bool importing = action == "systems_import";
        const auto path = importing ? QFileDialog::getOpenFileName(this, "Select system-track binary")
                                    : QFileDialog::getSaveFileName(this, "Export system tracks");
        if (path.isEmpty()) return;
        request["op"] = action;
        request["path"] = path;
        if (importing) {
            if (QMessageBox::question(this, "Replace system tracks",
                "Replace the reserved region? Short input will be padded with E5.",
                QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes || !confirmWrite()) return;
            request["pad"] = true;
            request["confirmed"] = true;
        }
        begin(request);
        return;
    }
    QPointer<Window> cutOrigin;
    quint64 cutRevision = 0;
    QString cutSession;
    QJsonArray removedNames, importedPaths;
    QByteArray transferToken;
    bool accepted = false;
    if (action == "import" || action == "paste") {
        request["action"] = "import";
        QHash<QString, QString> cutNames;
        const auto *cut = transfer;
        if (!cut && action == "paste")
            cut = dynamic_cast<const TransferFiles *>(QApplication::clipboard()->mimeData());
        if (action == "paste" && !cut) {
            const auto *clipboard = QApplication::clipboard()->mimeData();
            if (clipboard) transferToken = clipboard->data(cutMime);
        }
        if (cut) {
            cutOrigin = cut->origin;
            cutRevision = cut->revision;
            cutSession = cut->session;
            cutNames = cut->names;
        }
        if (paths.isEmpty()) paths = QFileDialog::getOpenFileNames(this, "Import files");
        if (paths.isEmpty() || !userAreas->currentItem()) return;
        const QRegularExpression valid(R"CPM(^[A-Z0-9!#$%&'()@^_`{}~+/:\\|"-]{1,8}(\.[A-Z0-9!#$%&'()@^_`{}~+/:\\|"-]{1,3})?$)CPM");
        int area = userAreas->currentItem()->data(Qt::UserRole).toInt();
        if (area < 0) {
            bool accepted = false;
            area = QInputDialog::getInt(this, "Import destination", "User area",
                previousUserArea, 0, userAreas->count() - 2, 1, &accepted);
            if (!accepted) return;
        }
        const auto prefix = QString("%1").arg(area, 2, 10, QLatin1Char('0'));
        QSet<QString> existing;
        for (const auto &entry : directoryEntries) existing.insert(entry.toObject()["name"].toString());
        QDialog review(this);
        review.setWindowTitle("Review import");
        QVBoxLayout layout(&review);
        QTableWidget names(paths.size(), 2);
        names.setHorizontalHeaderLabels({"Host file", "CP/M filename"});
        names.horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        for (int row = 0; row < paths.size(); ++row) {
            const auto original = QFileInfo(paths[row]).fileName();
            auto *host = new QTableWidgetItem(original);
            host->setFlags(host->flags() & ~Qt::ItemIsEditable);
            names.setItem(row, 0, host);
            names.setItem(row, 1, new QTableWidgetItem(original.toUpper()));
        }
        QCheckBox text("Convert text to CP/M line endings and EOF marker");
        QDialogButtonBox buttons(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
        layout.addWidget(&names);
        layout.addWidget(&text);
        layout.addWidget(&buttons);
        connect(&buttons, &QDialogButtonBox::rejected, &review, &QDialog::reject);
        connect(&buttons, &QDialogButtonBox::accepted, &review, [&] {
            QSet<QString> used;
            for (int row = 0; row < paths.size(); ++row) {
                const auto name = names.item(row, 1)->text().toUpper();
                if (!valid.match(name).hasMatch() || used.contains(name)) {
                    QMessageBox::warning(&review, "Check import names", "Give each file a distinct CP/M 8.3 name.");
                    names.setCurrentCell(row, 1);
                    return;
                }
                used.insert(name);
            }
            review.accept();
        });
        if (review.exec() != QDialog::Accepted) return;
        QJsonArray items;
        QString defaultConflict;
        for (int row = 0; row < paths.size(); ++row) {
            const auto key = prefix + names.item(row, 1)->text().toUpper();
            const bool conflict = existing.contains(key);
            auto choice = defaultConflict;
            if (conflict && choice.isEmpty()) {
                QMessageBox prompt(QMessageBox::Question, "Import conflict",
                    key.mid(2) + " already exists.", QMessageBox::Cancel, this);
                auto *replace = prompt.addButton("Replace", QMessageBox::AcceptRole);
                auto *skip = prompt.addButton("Skip", QMessageBox::RejectRole);
                prompt.setDefaultButton(skip);
                auto *all = new QCheckBox("Apply to All");
                prompt.setCheckBox(all);
                prompt.exec();
                if (prompt.clickedButton() == replace) choice = "replace";
                else if (prompt.clickedButton() == skip) choice = "skip";
                else return;
                if (all->isChecked()) defaultConflict = choice;
            }
            if (conflict && choice == "skip") continue;
            const auto oldName = cutNames.value(paths[row]);
            if (cutOrigin == this && cutNames.values().contains(key)) continue;
            if (!oldName.isEmpty()) removedNames.append(oldName);
            importedPaths.append(paths[row]);
            items.append(QJsonObject{{"name",key},{"path",paths[row]},{"replace",conflict},{"text",text.isChecked()}});
        }
        if (items.isEmpty()) return;
        request["items"] = items;
    } else if(action=="attrs") {
        const auto rows=table->selectionModel()->selectedRows();if(rows.isEmpty() || rows.size()>256)return;
        QJsonArray entries,names;
        for(const auto &row:rows){const auto key=table->item(row.row(),0)->data(Qt::UserRole).toString();
            for(const auto &entry:directoryEntries)if(entry.toObject()["name"].toString()==key){entries.append(entry);names.append(key);break;}}
        if(entries.size()!=rows.size())return;
        FileAttributesDialog dialog(entries,this);
        if(dialog.exec()!=QDialog::Accepted || !dialog.changeMask())return;
        request["action"]="attrs_many";request["names"]=names;request["mask"]=dialog.changeMask();request["attributes"]=dialog.changedValues();
    } else {
        const auto rows = table->selectionModel()->selectedRows();
        if (rows.size() != 1) return;
        const auto key = table->item(rows.first().row(),0)->data(Qt::UserRole).toString();
        request["name"] = key;
        if (action == "rename") {
            auto name = QInputDialog::getText(this, "Rename", "CP/M filename", QLineEdit::Normal, key.mid(2), &accepted);
            if (!accepted || name.toUpper() == key.mid(2)) return;
            request["target"] = key.left(2) + name.toUpper();
        } else if (action == "move") {
            const auto area = QInputDialog::getInt(this, "Move file", "User area", key.left(2).toInt(), 0, 31, 1, &accepted);
            if (!accepted || area == key.left(2).toInt()) return;
            request["target"] = QString("%1").arg(area, 2, 10, QLatin1Char('0')) + key.mid(2);
        } else if (QMessageBox::question(this, "Delete file", "Delete " + key.mid(2) + " from the working image?",
                   QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes) return;
    }
    if (!confirmWrite()) return;
    request["confirmed"] = true;
    if (transferToken.size() == 36) {
        connect(this, &Window::completed, this, [transferToken, importedPaths](bool ok) {
            if (!ok) return;
            auto *clipboard = QApplication::clipboard();
            const auto *offer = clipboard->mimeData();
            if (!offer || offer->data(cutMime) != transferToken) return;
            auto *receipt = new QMimeData;
            receipt->setUrls(offer->urls());
            receipt->setData(receiptMime, QJsonDocument(QJsonObject{
                {"token", QString::fromLatin1(transferToken)}, {"files", importedPaths}
            }).toJson(QJsonDocument::Compact));
            clipboard->setMimeData(receipt);
        }, Qt::SingleShotConnection);
    }
    if (cutOrigin && !removedNames.isEmpty()) {
        connect(this, &Window::completed, this, [this, cutOrigin, cutRevision, cutSession, removedNames](bool ok) {
            if (!ok) return;
            const auto expected = cutRevision + (cutOrigin == this ? 1 : 0);
            if (!cutOrigin || cutOrigin->busy || cutOrigin->session != cutSession ||
                cutOrigin->imageRevision != expected || !cutOrigin->confirmWrite()) {
                status->setText("Files copied. Source files were retained.");
                return;
            }
            connect(cutOrigin, &Window::completed, this, [this](bool removed) {
                status->setText(removed ? "Files moved in the working images." :
                                          "Files copied. Source removal failed; duplicates remain.");
            }, Qt::SingleShotConnection);
            cutOrigin->begin({{"op","edit"},{"session",cutSession},{"action","delete_many"},
                              {"names",removedNames},{"confirmed",true}});
        }, Qt::SingleShotConnection);
    }
    begin(request);
}
QJsonObject Window::initializeOptions(const QJsonObject &geometry) {
    QDialog dialog(this);
    dialog.setWindowTitle("Filesystem initialization");
    QVBoxLayout layout(&dialog);
    QLabel details(QString("%1 tracks · %2 sectors per track · %3 bytes per sector")
        .arg(geometry["tracks"].toInt()).arg(geometry["sectors_per_track"].toInt())
        .arg(geometry["sector_size"].toInt()));
    QLineEdit label;
    label.setMaxLength(11);
    label.setPlaceholderText("Optional CP/M Plus disk label");
    QCheckBox timestamps("Initialize CP/M Plus timestamps");
    layout.addWidget(&details);
    if (geometry["cpm_plus"].toBool()) {
        layout.addWidget(&label);
        layout.addWidget(&timestamps);
    }
    QLineEdit bootPath;
    bootPath.setReadOnly(true);
    bootPath.setPlaceholderText("No system-track file selected");
    QPushButton bootButton("Choose system-track file…");
    QCheckBox pad("Pad short input with E5");
    if (geometry["boot_sectors"].toInt() > 0) {
        auto *bootDescription = new QLabel("Optional. Copy a binary file (such as a .bin) into the reserved system sectors.");
        bootDescription->setWordWrap(true);
        layout.addWidget(bootDescription);
        layout.addWidget(&bootButton);
        layout.addWidget(&bootPath);
        layout.addWidget(&pad);
        connect(&bootButton, &QPushButton::clicked, &dialog, [&] {
            bootPath.setText(QFileDialog::getOpenFileName(&dialog, "Choose file for reserved system sectors", {},
                "Binary files (*.bin);;All files (*)"));
        });
    }
    QDialogButtonBox buttons(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
    layout.addWidget(&buttons);
    connect(&buttons, &QDialogButtonBox::accepted, &dialog, &QDialog::accept);
    connect(&buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
    if (dialog.exec() != QDialog::Accepted) return {};
    return {{"confirmed", true}, {"label", label.text()}, {"timestamps", timestamps.isChecked()},
            {"boot_path", bootPath.text()}, {"pad", pad.isChecked()}};
}
void Window::chooseSave(bool saveAs) {
    if (!sideOriginal.isEmpty()) { offerReadOnlyConversion(); return; }
    saveAs = saveAs || unpublished;
    if (busy || session.isEmpty()) return;
    QString destination, selectedFilter;
    if (saveAs) {
        const QFileInfo previous(settings->value("saveDirectory").toString());
        const auto suggested = previous.isDir()
            ? QDir(previous.absoluteFilePath()).filePath(QFileInfo(image).fileName()) : image;
        destination = QFileDialog::getSaveFileName(this, "Save CP/M image as", suggested,
            "RAW disk images (*.raw *.img);;Standard CPCEMU DSK (*.dsk);;ImageDisk (*.imd);;JV3 (*.jv3);;DMK (*.dmk)", &selectedFilter, QFileDialog::DontConfirmOverwrite);
        if (destination.isEmpty()) { afterSave = {}; return; }
    }
    pendingSave = {{"op","save_plan"}, {"session",session}, {"destination",destination},
                   {"backups",settings->value("saveBackups",true).toBool()},
                   {"sidecar",settings->value("saveSidecar",true).toBool()}};
    if (saveAs) {
        QString type = "raw";
        if (selectedFilter.startsWith("Standard")) type = "dsk";
        else if (selectedFilter.startsWith("ImageDisk")) type = "imd";
        else if (selectedFilter.startsWith("JV3")) type = "jv3";
        else if (selectedFilter.startsWith("DMK")) type = "dmk";
        pendingSave["container"] = type;
    }
    begin(pendingSave);
}
bool Window::resolveEdits(std::function<void()> next) {
    if (!dirty) return true;
    const auto answer = QMessageBox::warning(this, "Unsaved changes", "Save changes before continuing?",
        QMessageBox::Save | QMessageBox::Discard | QMessageBox::Cancel, QMessageBox::Cancel);
    if (answer == QMessageBox::Save) {
        afterSave = std::move(next);
        chooseSave(false);
    } else if (answer == QMessageBox::Discard) {
        afterSave = std::move(next);
        begin({{"op","discard"}, {"session",session}});
    }
    return false;
}
void Window::createImage() {
    if (busy) return;
    if (!session.isEmpty() && isSignalConnected(QMetaMethod::fromSignal(&Window::newImageRequested))) {
        emit newImageRequested();
        return;
    }
    if (!resolveEdits([this] { createImage(); })) return;
    newImagePicker = true;
    if (catalogueRows.isEmpty()) loadCatalogue(cataloguePath);
    else chooseFormat({}, false);
}

void Window::chooseImage() {
    if (!receivers(SIGNAL(imagePicked(QString)))) {
        openFromPicker();
        return;
    }
    auto paths = QFileDialog::getOpenFileNames(this, "Open CP/M image",
        image.isEmpty() ? QDir::homePath() : image,
        "Disk images (*.raw *.img *.dsk *.imd *.jv3 *.dmk *.td0 *.TD0);;All files (*)");
    if (paths.isEmpty()) return;
    if (session.isEmpty() && !busy) inspectImage(paths.takeFirst());
    for (const auto &path : paths) emit imagePicked(path);
}
void Window::openFromPicker() {
    if (!resolveEdits([this] { chooseImage(); })) return;
    const QString path = QFileDialog::getOpenFileName(this, "Open CP/M image", image.isEmpty() ? QDir::homePath() : image,
        "Disk images (*.raw *.img *.dsk *.imd *.jv3 *.dmk *.td0 *.TD0);;All files (*)");
    if (path.isEmpty()) return;
    inspectImage(path);
}
void Window::acceptCatalogue(const QJsonObject &result) {
    catalogueRows = result["formats"].toArray();
    activeCatalogue = result["catalogue"].toString();
    cataloguePath = activeCatalogue;
    setBusy(busy);
}

void Window::requestBrokerResult(QJsonObject request, std::function<void(QJsonObject, QString)> reply) {
    if (busy) {
        reply({}, "Wait for the current image operation to finish.");
        return;
    }
    brokerResultHandler = std::move(reply);
    begin(std::move(request));
}

void Window::registerWorkbenchDialog(QDialog *dialog) {
    if (!workspaceManaged) return;
    const bool reshow=dialog->isVisible() && (dialog->parentWidget()!=this || dialog->windowModality()!=Qt::NonModal);
    if(reshow)dialog->hide();
    if (dialog->parentWidget() != this) dialog->setParent(this, dialog->windowFlags());
    dialog->setWindowModality(Qt::NonModal);
    if(reshow)dialog->show();
}

bool Window::showDiskFormatEditor(const QString &selectedFormat, const QString &draft, bool modeless, const QString &sourceOverride, const QJsonObject &rawHypothesis) {
    if (busy) return false;
    const auto checkedPath=sourceOverride.isEmpty() ? (requestedImage.isEmpty() ? image : requestedImage) : sourceOverride;
    auto *editor = new DiskFormatEditor([this,rawHypothesis,checkedPath](auto request, auto reply) {
        if (!rawHypothesis.isEmpty() && request["op"] == "definition_check_image" && request["image"].toString()==checkedPath)
            request["raw_layout"]=rawHypothesis;
        requestBrokerResult(std::move(request), std::move(reply));
    }, catalogueRows, sourceOverride.isEmpty() ? (requestedImage.isEmpty() ? image : requestedImage) : sourceOverride, selectedFormat, this);
    auto load = [this, editor, draft] {
        if (!draft.isEmpty()) {
            editor->importText(draft);
            return;
        }
        if (catalogueRows.isEmpty() || process.state() == QProcess::NotRunning) {
            requestBrokerResult({{"op", "catalogue"}, {"path", cataloguePath}},
                          [this, guard = QPointer<DiskFormatEditor>(editor)](auto result, auto failure) {
                if (failure.isEmpty()) acceptCatalogue(result);
                if (!guard) return;
                guard->setCatalogue(catalogueRows);
                guard->refreshRecords();
            });
        } else editor->refreshRecords();
    };
    QTimer::singleShot(0, editor, load);
    if (modeless) {
        editor->setAttribute(Qt::WA_DeleteOnClose);
        registerWorkbenchDialog(editor);
        connect(editor, &QDialog::finished, this, [this, editor] {
            if (editor->savedDefinition()) requestBrokerResult({{"op", "catalogue"}, {"path", cataloguePath}},
                [this](auto result, auto failure) {
                    if (failure.isEmpty()) acceptCatalogue(result);
                    else status->setText(failure);
                });
        });
        editor->show();
        return false;
    }
    editor->exec();
    const bool saved = editor->savedDefinition();
    delete editor;
    if (!saved) return false;
    // Refresh inside a short nested event loop so an already-open picker can
    // keep its original image selection and repopulate immediately.
    QEventLoop loop;
    bool refreshed = false;
    requestBrokerResult({{"op", "catalogue"}, {"path", cataloguePath}}, [&](auto result, auto failure) {
        if (failure.isEmpty()) {
            acceptCatalogue(result);
            refreshed = true;
        } else status->setText(failure);
        QTimer::singleShot(0, &loop, &QEventLoop::quit);
    });
    loop.exec();
    return refreshed;
}

void Window::loadCatalogue(const QString &path) {
    if (busy) return;
    begin({{"op", "catalogue"}, {"path", path}});
}
void Window::browseImageDiskSide(const QString &path, const QString &original, int head, const QString &format) {
    if (busy || !session.isEmpty()) return;
    sideDirectory = std::make_unique<QTemporaryDir>();
    const auto copy = sideDirectory->filePath("side.raw");
    if (!sideDirectory->isValid() || !QFile::copy(path, copy)) {
        fail("Cannot prepare a private copy for browsing this side."); return;
    }
    sideOriginal = original; sideNumber = head;
    setWindowTitle(workbenchWindowTitle() + " — " + QString("%1 (read-only)").arg(QFileInfo(original).fileName()));
    inspectImage(copy, format, "raw");
}
void Window::inspectImage(const QString &path, const QString &explicitFormat, const QString &type) {
    if (busy) return;
    inspectionStatus.clear();
    openingFailure.clear(); openingDiagnostic.clear();
    if (session.isEmpty()) physicalPath.clear();
    requestedImage = QFileInfo(path).absoluteFilePath();
    requestedFormat = explicitFormat;
    requestedContainer = type;
    if (catalogueRows.isEmpty() || process.state() == QProcess::NotRunning) {
        loadCatalogue(cataloguePath);
        return;
    }
    begin({{"op", "inspect"}, {"image", requestedImage}, {"explicit_format", requestedFormat}, {"container", requestedContainer},
           {"prefer_reviewed", true}});
}
void Window::openImage(const QString &path, const QString &fmt, const QString &type) {
    if (busy) return;
    requestedImage.clear();
    requestedFormat.clear();
    retainSource = false;
    sideOriginal.clear(); sideInspection = {}; sideNumber = -1;
    physicalPath.clear(); inspectionStatus.clear();
    resetImage();
    image = QFileInfo(path).absoluteFilePath();
    format = fmt;
    container = type;
    formats->setText(fmt);
    source->setText(QFileInfo(image).fileName()); source->setToolTip(image);
    begin({{"op", "open"}, {"image", image}, {"format", fmt}, {"container", type}});
}
static QString associationKey(const QString &image, const QString &catalogue) {
    return "imageFormats/" + QString::fromLatin1(QCryptographicHash::hash(
        (QDir::cleanPath(image) + '\n' + catalogue).toUtf8(), QCryptographicHash::Sha256).toHex());
}
void Window::openDefinition(const QJsonObject &definition, bool sidecar, bool switching) {
    if (switching) {
        QJsonObject request{{"op", "change_format"}, {"session", session}, {"format", definition["id"]}};
        if (definition.contains("definition_sha256")) request["definition_sha256"] = definition["definition_sha256"];
        begin(request);
        return;
    }
    const QString path = requestedImage;
    // Only an initial side-extraction request owns a pending side view.
    // Keep the previous session intact until an opening choice is made.
    if (!session.isEmpty()) {
        sideOriginal.clear();
        sideNumber = -1;
    }
    if (sideOriginal.isEmpty()) {
        inspectionStatus.clear();
        sideInspection = {};
    }
    requestedImage.clear();
    const auto fingerprint = inspectedHash;
    const auto previousSession = session;
    resetImage();
    image = path;
    format = definition["id"].toString();
    container = inspectedContainer;
    snapshotHash = fingerprint;
    formats->setText(format);
    source->setText(QFileInfo(image).fileName()); source->setToolTip(image);
    retainSource = switching;
    QJsonObject request{{"op","open"}, {"image",image}, {"format",format}, {"container",container},
                        {"sidecar",sidecar}, {"read_only",!sideOriginal.isEmpty()}};
    if (switching && !previousSession.isEmpty()) request["continue_session"] = previousSession;
    if (!fingerprint.isEmpty()) request["source_sha256"] = fingerprint;
    if (definition.contains("definition_sha256")) request["definition_sha256"] = definition["definition_sha256"];
    if (definition["raw_layout"].isObject()) request["raw_layout"] = definition["raw_layout"];
    if (definition["evaluation"].toObject()["reviewed_layout"].toBool()) request["require_reviewed"] = true;
    if (definition["reading_hypothesis"].isString()) request["reading_hypothesis"] = definition["reading_hypothesis"];
    begin(request);
}
void Window::chooseFormat(const QJsonObject &inspection, bool switching) {
    if (!switching && !resolveEdits([this] { formats->click(); })) return;
    const bool previewing=!newImagePicker && inspection["proposed"].toArray().isEmpty() && (switching || !requestedImage.isEmpty());
    const auto previousStatus=status->text();
    QDialog dialog(this);
    dialog.setObjectName("formatPicker");
    dialog.setWindowTitle(previewing ? "Interpret using…" : "Choose disk format");
    dialog.resize(previewing?850:650, previewing?680:480);
    auto *layout = new QVBoxLayout(&dialog);
    class FormatSearch : public QLineEdit {
    public:
        QListWidget *results = nullptr;
    protected:
        void keyPressEvent(QKeyEvent *event) override {
            if (event->key() == Qt::Key_Down && event->modifiers() == Qt::NoModifier &&
                results && results->count()) {
                results->setFocus(Qt::ShortcutFocusReason);
                event->accept();
                return;
            }
            QLineEdit::keyPressEvent(event);
        }
    };
    auto *search = new FormatSearch;
    search->setObjectName("formatPickerSearch");
    search->setPlaceholderText("Search disk definitions");
    layout->addWidget(search);
    auto *group = new QComboBox;
    group->addItems({previewing ? "Physically plausible definitions" : "Candidate interpretations", previewing ? "All definitions" : "All formats", "Manufacturer and model", "System family", "Favorites"});
    auto proposals = inspection["proposed"].toArray();
    constexpr int proposalsGroup = 5;
    if (!proposals.isEmpty()) group->addItem("Generated reading layouts");
    layout->addWidget(group);
    auto *list = new QListWidget;
    list->setObjectName("formatPickerList");
    search->results = list;
    layout->addWidget(list);
    QJsonObject previewContext;
    if(switching && !session.isEmpty())previewContext["session"]=session;
    else{previewContext["image"]=requestedImage;previewContext["container"]=inspectedContainer;}
    DirectoryPreview *directoryPreview=nullptr;
    if(previewing) {
        const QPointer<Window> guard(this);
        directoryPreview=new DirectoryPreview([guard](QJsonObject fields,DirectoryPreview::Reply reply){
            if(!guard){reply({},"The image session closed.");return;}
            guard->requestBrokerResult(std::move(fields),std::move(reply));
        },previewContext,&dialog);
        layout->addWidget(directoryPreview);
    }
    QJsonArray previewRows=catalogueRows;
    bool loadingChoices=previewing;
    auto *findings = new QPlainTextEdit;
    findings->setObjectName("formatPickerDiagnostics");
    findings->setAccessibleName("Format investigation findings");
    findings->setReadOnly(true);
    findings->setMaximumHeight(135);
    findings->hide();
    layout->addWidget(findings);
    auto *favorite = new QPushButton("Toggle favorite");
    layout->addWidget(favorite);
    QJsonObject rawHypothesis;
    auto *rawLayouts = new QPushButton("Try RAW layouts…");
    rawLayouts->setObjectName("formatPickerRawLayouts");
    rawLayouts->setAutoDefault(false);
    rawLayouts->setVisible(!switching && inspectedContainer == "raw" && !newImagePicker);
    layout->addWidget(rawLayouts);
    connect(rawLayouts, &QPushButton::clicked, &dialog, [&] {
        QDialog editor(&dialog);
        editor.setWindowTitle("RAW layout hypothesis");
        editor.setObjectName("rawLayoutHypothesis");
        auto *form = new QFormLayout(&editor);
        auto *notice = new QLabel("RAW has no recorded geometry. Starting values are not detected geometry. Enter a hypothesis; Workbench will test both logical side orders. Sectors within each track stay unchanged. A unique populated filesystem with clean checks is required. The original is preserved.");
        notice->setWordWrap(true); notice->setMaximumWidth(480); form->addRow(notice);
        auto number = [&](const QString &label, const QString &name, int low, int high, int value) {
            auto *field = new QSpinBox(&editor); field->setRange(low,high); field->setValue(value);
            field->setObjectName(name); form->addRow(label,field); return field;
        };
        const auto previous = inspection["raw_layout"].toObject();
        auto *cylinders = number("Cylinders", "rawCylinders", 2,256,previous["cylinders"].toInt(40));
        auto *heads = number("Heads", "rawHeads", 2,2,2);
        auto *sectors = number("Sectors per track", "rawSectors", 1,256,previous["sectors_per_track"].toInt(18));
        auto *bytes = number("Bytes per sector", "rawSectorBytes", 128,8192,previous["sector_size"].toInt(256));
        auto *order = new QComboBox(&editor); order->setObjectName("rawSourceOrder");
        order->addItem("Alternating sides (cylinder, then head)","alternating");
        order->addItem("All of side 0, then all of side 1","side_major");
        order->addItem("OUTBACK: side 0 ascending, then side 1 descending","outback");
        const int previousOrder=order->findData(previous["source_order"].toString());
        if(previousOrder>=0)order->setCurrentIndex(previousOrder);
        form->addRow("Track order in this RAW",order);
        auto *expected = new QLabel(&editor); form->addRow("Expected size",expected);
        auto *controls = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel,&editor);
        controls->button(QDialogButtonBox::Ok)->setText("Test layouts"); form->addRow(controls);
        auto update = [&] {
            const qint64 capacity = qint64(cylinders->value())*heads->value()*sectors->value()*bytes->value();
            const qint64 actual = QFileInfo(requestedImage).size();
            expected->setText(QString("%1 bytes · image %2 bytes").arg(capacity).arg(actual));
            controls->button(QDialogButtonBox::Ok)->setEnabled(capacity==actual && (bytes->value() & (bytes->value()-1))==0);
        };
        for(auto *field : {cylinders,heads,sectors,bytes}) connect(field,&QSpinBox::valueChanged,&editor,update);
        connect(controls,&QDialogButtonBox::accepted,&editor,&QDialog::accept);
        connect(controls,&QDialogButtonBox::rejected,&editor,&QDialog::reject); update();
        if(editor.exec()!=QDialog::Accepted) return;
        rawHypothesis={{"cylinders",cylinders->value()},{"heads",heads->value()},
                       {"sectors_per_track",sectors->value()},{"sector_size",bytes->value()},
                       {"source_order",order->currentData().toString()}};
        dialog.done(2);
    });
    auto *editFormats = new QPushButton("Disk Format Editor…");
    editFormats->setObjectName("formatPickerEditor");
    editFormats->setAutoDefault(false);
    layout->addWidget(editFormats);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Open | QDialogButtonBox::Cancel);
    layout->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::accepted, &dialog, &QDialog::accept);
    connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
    connect(list, &QListWidget::itemDoubleClicked, &dialog, [&] {
        if (buttons->button(QDialogButtonBox::Open)->isEnabled()) dialog.accept();
    });
    auto candidates = inspection["candidates"].toArray();
    if (inspection["diagnostics_truncated"].toBool()) {
        QHash<QString, QJsonObject> metadata;
        for (const auto &value : catalogueRows) {
            const auto row = value.toObject();
            metadata.insert(row["id"].toString(), row);
        }
        for (int i = 0; i < candidates.size(); ++i) {
            auto candidate = candidates[i].toObject();
            const auto row = metadata.value(candidate["id"].toString());
            if (row["definition_sha256"] == candidate["definition_sha256"])
                candidate["catalogue_status"] = row["catalogue_status"];
            candidates[i] = candidate;
        }
    }
    QHash<QString, int> candidatePositions;
    for (int index = 0; index < candidates.size(); ++index)
        candidatePositions.insert(candidates.at(index).toObject()["id"].toString(), index);
    auto updateButtons = [&] {
        const bool enabled = list->currentItem() && list->currentItem()->data(Qt::UserRole).toJsonObject()["executable"] != QJsonValue(false);
        const bool reviewing = group->currentIndex() == proposalsGroup;
        const bool readable = enabled && list->currentItem()->data(Qt::UserRole).toJsonObject()["reading_hypothesis"].isString();
        buttons->button(QDialogButtonBox::Open)->setEnabled(enabled && (!reviewing || readable) && !loadingChoices && (!directoryPreview || !directoryPreview->pending()));
        const auto selected = enabled ? list->currentItem()->data(Qt::UserRole).toJsonObject() : QJsonObject{};
        const int position = candidatePositions.value(selected["id"].toString(), -1);
        const auto candidate = position < 0 ? QJsonObject{} : candidates[position].toObject();
        const auto evaluation = candidate["evaluation"].toObject();
        const bool readOnly = !switching && !reviewing && !candidate.isEmpty()
            && candidate["definition_sha256"] == selected["definition_sha256"]
            && (evaluation["layout"].toObject()["kind"] == "read_only_filesystem_view"
                || !evaluation["recorded_parameter_conflicts"].toArray().isEmpty());
        buttons->button(QDialogButtonBox::Open)->setText((reviewing && readable) || readOnly ? "Open read-only" : previewing ? "Apply" : "Open");
        favorite->setVisible(!reviewing);
        favorite->setEnabled(enabled && !reviewing);
        editFormats->setEnabled((!reviewing || enabled) && !loadingChoices && (!directoryPreview || !directoryPreview->pending()));
        rawLayouts->setEnabled(!loadingChoices && (!directoryPreview || !directoryPreview->pending()));
        editFormats->setText(reviewing ? "Review Candidate…" : "Disk Format Editor…");
    };
    connect(list, &QListWidget::currentItemChanged, &dialog, updateButtons);
    if(directoryPreview) {
        directoryPreview->changed=updateButtons;
        connect(list,&QListWidget::currentItemChanged,&dialog,[&]{
            if(!loadingChoices)directoryPreview->selected(list->currentItem()?list->currentItem()->data(Qt::UserRole).toJsonObject():QJsonObject());
        });
    }
    const auto diagnostic = inspection["detection_warning"].toString();
    if (!diagnostic.isEmpty()) {
        auto *hint = new QLabel(diagnostic, &dialog);
        hint->setWordWrap(true);
        layout->insertWidget(0, hint);
    }
    QHash<QString, QJsonObject> rejected;
    for (const auto &value : inspection["rejected"].toArray()) {
        const auto rejection = value.toObject();
        rejected.insert(rejection["id"].toString(), rejection);
    }
    for (const auto &value : inspection["rejection_groups"].toArray()) {
        const auto finding = value.toObject();
        for (const auto &id : finding["ids"].toArray()) rejected.insert(id.toString(), finding);
    }
    int rejectedCount = inspection["rejected_count"].toInt();
    bool findingsInvalidated = false;
    auto showFindings = [&] {
        QStringList lines;
        if (const auto *item = list->currentItem()) {
            const auto id = item->data(Qt::UserRole).toJsonObject()["id"].toString();
            const int index = candidatePositions.value(id, -1);
            const auto selectedRow=item->data(Qt::UserRole).toJsonObject();
            const auto catalogueStatus=selectedRow["catalogue_status"].toObject();
            if (!catalogueStatus.isEmpty()) {
                lines << catalogueStatus["summary"].toString() << catalogueStatus["origin"].toString();
                for (const auto &note:catalogueStatus["source_notes"].toArray()) lines << note.toString();
                for (const auto &issue:catalogueStatus["capability_findings"].toArray()) lines << issue.toString();
                lines << "Catalogue verification does not establish the format of this image or confirm writing.";
            }

            if(previewing && selectedRow["executable"] != QJsonValue(false) && selectedRow["compatibility"].isObject()) {
                const auto compatibility=selectedRow["compatibility"].toObject();
                if(!compatibility["plausible"].toBool())lines << "Excluded from the default physical options; available for a directory-only trial in All definitions.";
                lines << compatibility["reason"].toString();
            }
            if (group->currentIndex()==proposalsGroup && selectedRow["evaluation"].isObject()) {
                lines.prepend(selectedRow["evidence"].toString());
                const auto evaluation=selectedRow["evaluation"].toObject();
                const auto verified=evaluation["file_verification"].toObject();
                lines << QString("Complete extraction checked: %1 files, %2 bytes. File contents are readable under this interpretation; historical identity is unconfirmed.")
                    .arg(verified["files"].toInt()).arg(verified["bytes"].toInteger());
                const auto support=selectedRow["support"].toString();
                lines << (support=="partial_recovery" ? "Recorded parameters support read-only file recovery. Some directory records remain unresolved and are retained for review." :
                          support=="conflicting_evidence" ? "This reading layout conflicts with boot parameter evidence. It may describe a different variant or an incomplete directory; use read-only recovery." :
                          support=="ambiguous" ? "Several alternatives passed. Compare their evidence; Workbench has not chosen between them." :
                          support=="strongly_supported" ? "Strongly supported reading layout. Historical identity remains unconfirmed." :
                          "Supported by the completed checks; the bounded investigation is incomplete.");
                if(selectedRow["reading_hypothesis"].isString())lines << "Open read-only to browse and export files without saving a disk definition.";
                const auto details=FormatDiagnostics::describe(evaluation); if(!details.isEmpty())lines<<details;
            } else if (index >= 0) {
                const auto candidate = candidates.at(index).toObject();
                const auto evaluation = candidate["evaluation"].toObject();
                const auto rank = evaluation["rank"].toArray();
                if (evaluation["directory"].toObject()["entries"].toInt()==0)
                    lines << "WEAK MATCH — EMPTY DIRECTORY. This does not identify the disk format or prove the disk is empty.";
                else lines << QString("Candidate %1 of %2 · populated directory.").arg(index + 1).arg(candidates.size());
                if (rank.size() >= 3 && candidates.size() > 1) {
                    const auto rankAt = [&candidates](int position) {
                        return candidates.at(position).toObject()["evaluation"].toObject()["rank"].toArray();
                    };
                    if ((index > 0 && rankAt(index - 1) == rank) ||
                        (index + 1 < candidates.size() && rankAt(index + 1) == rank)) {
                        lines << "Candidates with equal evidence are ordered by format ID.";
                    } else {
                        const int other = index > 0 ? index - 1 : 1;
                        const auto compared = rankAt(other);
                        if (compared.size() >= 3) {
                            const auto direction = index > 0 ? "Ranks below" : "Ranks above";
                            const auto otherId = candidates.at(other).toObject()["id"].toString();
                            QString reason;
                            if (rank.at(0) != compared.at(0))
                                reason = "a populated directory provides stronger evidence than an empty directory";
                            else if (rank.at(1) != compared.at(1))
                                reason = "full extent ranks ahead of a short extent";
                            else if (rank.at(2) != compared.at(2))
                                reason = "fewer missing bytes rank higher";
                            else if (rank.size()>=7 && compared.size()>=7 && rank.at(3)==compared.at(3) && rank.at(4)==compared.at(4)
                                     && (rank.at(5)!=compared.at(5) || rank.at(6)!=compared.at(6)))
                                reason = "more file contents match independently verified copies";
                            else if (rank.size()>=8 && compared.size()>=8 && rank.at(7)!=compared.at(7))
                                reason = "agreement with recorded boot parameters provides stronger evidence";
                            else if (rank.size()>=9 && compared.size()>=9 && rank.at(8)!=compared.at(8))
                                reason = "the recorded IMD sector sizes match without regrouping";
                            else if (rank != compared)
                                reason = "filesystem consistency provides stronger evidence";
                            if (!reason.isEmpty())
                                lines << QString("%1 %2 because %3.").arg(direction, otherId, reason);
                        }
                    }
                }
                const auto recovery=evaluation["layout"].toObject()["source_view"].toObject();
                if (!recovery.isEmpty()) {
                    const auto evidence = candidate["evidence"].toString();
                    lines.prepend(recovery["kind"] == "intact_file_recovery" ? evidence :
                                  "Read-only — " + recovery["read_only_reason"].toString(evidence));
                    const auto affected = FormatDiagnostics::viewDetails(recovery);
                    if (!affected.isEmpty()) lines.insert(1, affected);
                }
                if (!evaluation["recorded_parameter_conflicts"].toArray().isEmpty())
                    lines.prepend("Read-only — This layout disagrees with the boot parameters. The directory may be incomplete.");
                const auto details = FormatDiagnostics::describe(evaluation);
                lines << (details.isEmpty() ? candidate["evidence"].toString() : details);
            } else if (rejected.contains(id)) {
                const auto reason = rejected.value(id);
                lines << "Not an automatic recognition candidate."
                      << FormatDiagnostics::rejection(reason["stage"].toString(), reason["code"].toString());
                const auto detail = reason["detail"].toString();
                const auto summary = FormatDiagnostics::openingReason(reason["code"].toString(), detail);
                lines.prepend(summary);
                if (!detail.isEmpty() && !summary.contains(detail)) lines << detail;
            }
        }
        if (!findingsInvalidated && inspection["proposal_tested"].toInt() > 0) {
            if (inspection["near_match"].toObject()["tested"].toInt()>0)
                lines << "The catalogue is unchanged. Open a checked reading layout read-only, or choose Review Candidate… to inspect its definition and layout notes.";
            else lines << QString("No catalogue match for %1. %2 layouts passed the directory and consistency checks. Appearance here does not verify file contents. Select a layout and choose Review Candidate…")
                         .arg(QFileInfo(requestedImage.isEmpty() ? image : requestedImage).fileName())
                         .arg(inspection["proposal_matches"].toInt());
        }
        if (!findingsInvalidated && !inspection["proposal_note"].toString().isEmpty())
            lines << inspection["proposal_note"].toString();
        if (rejectedCount > 0 && group->currentIndex() != proposalsGroup) {
            lines << QString("%1 definitions rejected. Select a definition in %2 to see its available findings.")
                     .arg(rejectedCount).arg(group->itemText(1));
        }
        if (findingsInvalidated)
            lines << "The format catalogue changed. Reopen the image to run detection again.";
        else if (inspection["diagnostics_truncated"].toBool() || rejectedCount > rejected.size())
            lines << "Some detailed findings were omitted.";
        findings->setPlainText(lines.join('\n'));
        findings->moveCursor(QTextCursor::Start);
        findings->setVisible(!lines.isEmpty());
    };
    connect(list, &QListWidget::currentItemChanged, &dialog, showFindings);
    const QString favoritesKey = "formatFavorites";
    auto favorites = settings->value(favoritesKey).toStringList();
    auto populate = [&] {
        const auto selected = list->currentItem() ? list->currentItem()->data(Qt::UserRole).toJsonObject()["id"].toString()
                                                  : (switching ? format : candidates.isEmpty() ? QString() : candidates.first().toObject()["id"].toString());
        list->clear();
        const int mode = group->currentIndex();
        const auto rows = mode == proposalsGroup ? proposals : previewing ? previewRows : mode == 0 ? candidates : catalogueRows;
        for (const auto &value : rows) {
            auto row = value.toObject();
            const auto id = row["id"].toString();
            if (previewing && mode==0 && row["compatibility"].isObject()
                    && !row["compatibility"].toObject()["plausible"].toBool()) {
                // Nominal extent filtering must not hide a reading layout already
                // accepted for these source bytes (for example a short RAW image).
                if (findingsInvalidated || !candidatePositions.contains(id)) continue;
                const auto candidate=candidates.at(candidatePositions.value(id)).toObject();
                const auto evaluation=candidate["evaluation"].toObject();
                if (candidate["definition_sha256"]!=row["definition_sha256"]
                        || evaluation["layout"].toObject()["status"]!="passed"
                        || evaluation["directory"].toObject()["status"]!="passed"
                        || evaluation["directory"].toObject()["entries"].toInt()<=0) continue;
                auto compatibility=row["compatibility"].toObject();
                compatibility["plausible"]=true;
                compatibility["reason"]=compatibility["reason"].toString()
                    + " A populated directory was read under this interpretation; retained despite the nominal extent mismatch. Missing bytes and file contents remain subject to checks.";
                row["compatibility"]=compatibility;
            }
            if (inspection["raw_layout"].isObject()) row["raw_layout"] = inspection["raw_layout"];
            const bool isFavorite = favorites.contains(id) || std::any_of(favorites.cbegin(), favorites.cend(),
                [&](const QString &name) { return !layoutAlias(row, name).isEmpty(); });
            if (mode == 4 && !isFavorite) continue;
            const auto maker = row["manufacturer"].toString().isEmpty() ? QString("Unclassified") : row["manufacturer"].toString();
            const auto model = row["model"].toString();
            const auto family = row["family"].toString().isEmpty() ? QString("Unclassified") : row["family"].toString();
            const auto catalogueStatus=row["catalogue_status"].toObject();
            const auto variant = catalogueStatus["raw_peer"].toObject()["label"].toString();
            const auto display = row["display_name"].toString(variant.isEmpty() ? id : variant);
            QStringList aliases;
            for (const auto &value : catalogueStatus["kraemer_aliases"].toArray()) {
                const auto alias = "22disk-" + value.toString();
                if (alias.compare(id, Qt::CaseInsensitive) != 0) aliases << alias;
            }
            for (const auto &value : catalogueStatus["scopy_aliases"].toArray())
                aliases << "scopy-" + value.toString();
            QStringList aliasDescriptions;
            for (const auto &value : catalogueStatus["layout_aliases"].toArray()) {
                const auto alias = value.toObject();
                aliases << alias["id"].toString();
                aliasDescriptions << alias["display_name"].toString();
            }
            if (row["research_only"].toBool()) {
                for (const auto &note : catalogueStatus["source_notes"].toArray())
                    if (note.toString().startsWith("Source alias ")) aliasDescriptions << note.toString().section(" | ", 2);
            }
            const auto searchable = QStringList{id, display, maker, model, family} + aliases + aliasDescriptions;
            if (!searchable.join(' ').contains(search->text(), Qt::CaseInsensitive)) continue;
            QString label = display == id ? id : display + " — " + id;
            if (mode == 2) label = maker + " / " + model + " — " + id;
            if (mode == 3) label = family + " — " + id;
            if ((mode == 2 || mode == 3) && !variant.isEmpty()) label += " — " + variant;
            if (mode == 0 && row.contains("evidence")) label += " — " + row["evidence"].toString();
            if (mode == proposalsGroup) label = row["evidence"].toString();
            if (!catalogueStatus.isEmpty()) label += " — " + catalogueStatus["status"].toString().replace('_', ' ');
            if (!aliases.isEmpty()) label += " — " + aliases.join(", ");
            if (row["research_only"].toBool()) label += " — research only";
            else if (row["executable"] == QJsonValue(false)) label += " — unsupported research entry";
            auto *item = new QListWidgetItem(label, list);
            item->setData(Qt::UserRole, row);
            if (isFavorite) item->setToolTip("Favorite");
            if(previewing && row["compatibility"].isObject())item->setToolTip(row["compatibility"].toObject()["reason"].toString());
            if (id == selected || !layoutAlias(row, selected).isEmpty()) list->setCurrentItem(item);
        }
        if (mode != 0 && mode != proposalsGroup) list->sortItems();
        if (!list->currentItem() && list->count()) list->setCurrentRow(0);
        updateButtons();
        showFindings();
    };
    bool populatedCandidate=false;
    for(const auto &value:candidates)if(value.toObject()["evaluation"].toObject()["directory"].toObject()["entries"].toInt()>0)populatedCandidate=true;
    group->setCurrentIndex(previewing ? 0 : !proposals.isEmpty() && !populatedCandidate ? proposalsGroup : candidates.isEmpty() ? 1 : 0);
    connect(group, &QComboBox::currentIndexChanged, &dialog, populate);
    connect(search, &QLineEdit::textChanged, &dialog, populate);
    connect(favorite, &QPushButton::clicked, &dialog, [&] {
        const auto row = list->currentItem()->data(Qt::UserRole).toJsonObject();
        const auto id = row["id"].toString();
        if (!favorites.removeIf([&](const QString &name) {
            return name == id || !layoutAlias(row, name).isEmpty();
        })) favorites.append(id);
        settings->setValue(favoritesKey, favorites);
        populate();
    });
    connect(editFormats, &QPushButton::clicked, &dialog, [&] {
        const auto row = list->currentItem() ? list->currentItem()->data(Qt::UserRole).toJsonObject() : QJsonObject();
        const auto draft = row["definition"].toString();
        if (showDiskFormatEditor(draft.isEmpty() ? row["id"].toString() : QString(), draft, false, {}, row["raw_layout"].toObject())) {
            findingsInvalidated = findingsInvalidated || !candidates.isEmpty() || rejectedCount > 0;
            candidates = {};
            proposals = {};
            if (group->count() > proposalsGroup) group->removeItem(proposalsGroup);
            candidatePositions.clear();
            rejected.clear();
            rejectedCount = 0;
            group->setCurrentIndex(1);
            populate();
        }
    });
    populate();
    const bool creating = std::exchange(newImagePicker, false);
    if(previewing) {
        auto fields=previewContext;fields["op"]="interpretation_choices";
        const QPointer<QDialog> guard(&dialog);
        requestBrokerResult(fields,[&,guard](QJsonObject result,QString failure){
            if(!guard)return;
            loadingChoices=false;
            if(failure.isEmpty())previewRows=result["formats"].toArray();
            else {findings->setPlainText("Compatibility filtering unavailable: "+failure);findings->show();}
            populate();
            directoryPreview->selected(list->currentItem()?list->currentItem()->data(Qt::UserRole).toJsonObject():QJsonObject());
        });
    }
    const int outcome = dialog.exec();
    if (outcome==2) {
        begin({{"op","inspect"},{"image",requestedImage},{"container","raw"},{"raw_layout",rawHypothesis}});
        return;
    }
    if (outcome == QDialog::Accepted && list->currentItem() &&
        (group->currentIndex() != proposalsGroup || list->currentItem()->data(Qt::UserRole).toJsonObject()["reading_hypothesis"].isString())) {
        if (creating) {
            newDefinition = list->currentItem()->data(Qt::UserRole).toJsonObject();
            auto options = initializeOptions(newDefinition["geometry"].toObject());
            if (options.isEmpty()) return;
            options["op"] = "new_image";
            options["format"] = newDefinition["id"];
            options["definition_sha256"] = newDefinition["definition_sha256"];
            begin(options);
            return;
        }
        const auto selectedDefinition=list->currentItem()->data(Qt::UserRole).toJsonObject();
        if(busy) {
            const auto expectedSession=session,expectedImage=requestedImage;
            auto *ready=new QTimer(this);ready->setInterval(15);
            connect(ready,&QTimer::timeout,this,[this,ready,selectedDefinition,switching,expectedSession,expectedImage]{
                if(busy)return;
                ready->stop();ready->deleteLater();
                if(session==expectedSession && requestedImage==expectedImage)openDefinition(selectedDefinition,false,switching);
            });ready->start();
        } else openDefinition(selectedDefinition, false, switching);
    } else {
        requestedImage.clear();
        status->setText(busy ? "Finishing the read-only preview; the previous interpretation is unchanged." : switching ? previousStatus : "Format selection cancelled.");
        emit completed(false);
    }
}
int Window::entryCount() const { return table->rowCount(); }
void Window::selectEntry(int row) { table->selectRow(row); }
void Window::updateUserAreas() {
    if (!userAreas->count() || userAreas->item(0)->data(Qt::UserRole).toInt() != -1) {
        auto *all = new QListWidgetItem("All");
        all->setData(Qt::UserRole, -1);
        userAreas->insertItem(0, all);
    }
    int areas = 16;
    for (const auto &value : directoryEntries)
        areas = qMax(areas, value.toObject()["name"].toString().left(2).toInt() + 1);
    while (userAreas->count() > areas + 1) delete userAreas->takeItem(userAreas->count() - 1);
    while (userAreas->count() < areas + 1) {
        const int area = userAreas->count() - 1;
        auto *item = new QListWidgetItem(QString::number(area), userAreas);
        item->setData(Qt::UserRole, area);
    }
    for (int area = 0; area < areas; ++area) {
        int count = 0;
        for (const auto &value : directoryEntries)
            if (value.toObject()["name"].toString().left(2).toInt() == area) ++count;
        auto *item = userAreas->item(area + 1);
        item->setData(Qt::UserRole + 1, count);
        item->setToolTip(QString("User area %1 · %2 files").arg(area).arg(count));
        auto folder = style()->standardIcon(QStyle::SP_DirIcon).pixmap(24, 24);
        if (count) {
            QPainter painter(&folder);
            painter.setRenderHint(QPainter::Antialiasing);
            painter.setPen(QPen(palette().color(QPalette::Text), 2));
            painter.drawLine(8, 14, 16, 14);
            painter.drawLine(12, 10, 12, 18);
        }
        item->setIcon(QIcon(folder));
        item->setData(Qt::AccessibleTextRole,
            QString("User area %1, %2 files").arg(area).arg(count));
    }
}
void Window::showUserArea() {
    const QSignalBlocker block(table);
    const auto *area = userAreas->currentItem();
    const int currentArea = area ? area->data(Qt::UserRole).toInt() : -1;
    const QSignalBlocker headerBlock(table->horizontalHeader());
    table->setColumnHidden(3, !(area && currentArea == -1) &&
                           !settings->value("fileColumns/user", false).toBool());
    table->setSortingEnabled(false);
    table->clearSelection(); table->setCurrentItem(nullptr); table->setRowCount(0);
    for (const auto &value : directoryEntries) {
        const auto entry = value.toObject();
        const auto name = entry["name"].toString();
        if (!area || (currentArea >= 0 && name.left(2).toInt() != currentArea)) continue;
        const int row = table->rowCount(); table->insertRow(row);
        auto *file = new QTableWidgetItem(name.mid(2).toUpper());
        file->setData(Qt::UserRole, name); table->setItem(row, 0, file);
        auto *size = new QTableWidgetItem;
        const auto records = (entry["size"].toInteger() + 127) / 128;
        auto *recordCount = new QTableWidgetItem;
        recordCount->setData(Qt::DisplayRole, records);
        table->setItem(row, 4, recordCount);
        size->setData(Qt::DisplayRole, records * 128);
        for (const auto &field : QList<QPair<int, QString>>{{5, "ctime"}, {6, "mtime"}, {7, "atime"}}) {
            const auto seconds = entry[field.second].toInteger();
            auto *timestamp = new QTableWidgetItem;
            if (seconds > 0) timestamp->setData(Qt::DisplayRole, QDateTime::fromSecsSinceEpoch(seconds));
            table->setItem(row, field.first, timestamp);
        }
        table->setItem(row, 1, size);
        const int bits = entry["attr"].toInt(); QStringList flags;
        for (const auto &flag : QList<QPair<int,QString>>{{1,"F1"},{2,"F2"},{4,"F3"},{8,"F4"},{256,"Read-only"},{512,"System"},{1024,"Archive"}})
            if (bits & flag.first) flags << flag.second;
        auto *user = new QTableWidgetItem;
        user->setData(Qt::DisplayRole, name.left(2).toInt());
        table->setItem(row, 3, user);
        table->setItem(row, 2, new QTableWidgetItem(flags.isEmpty() ? "—" : flags.join(", ")));
    }
    table->setSortingEnabled(true);
    if (table->rowCount() && currentArea >= 0) table->selectRow(0);
    setBusy(busy); updateSelectionStatus();
}
void Window::updateDiskSpace(const QJsonObject &result) {
    const auto free = result["free_bytes"].toInteger(-1);
    const auto total = result["total_bytes"].toInteger(-1);
    diskSpace->setVisible(free >= 0 && total >= free);
    if (free >= 0 && total >= free) {
        diskSpace->setText(QString("%1/%2 KiB free")
            .arg(QLocale().toString(free / 1024.0, 'f', free % 1024 ? 1 : 0),
                 QLocale().toString(total / 1024.0, 'f', total % 1024 ? 1 : 0)));
    }
}

void Window::updateSelectionStatus() {
    if (busy || session.isEmpty() || !userAreas->currentItem()) return;
    const auto rows = table->selectionModel()->selectedRows();
    qint64 bytes = 0;
    for (const auto &row : rows) bytes += table->item(row.row(), 1)->data(Qt::DisplayRole).toLongLong();
    status->setText((sideOriginal.isEmpty() ? QString() : (sideNumber<0 ? QString("Read-only filesystem view · %1 · Original unchanged · ").arg(QFileInfo(sideOriginal).fileName()) : QString("Read-only · %1 · Side %2 · Original unchanged · ").arg(QFileInfo(sideOriginal).fileName()).arg(sideNumber))) + QString("%1 · %2 of %3 files selected · %4 bytes")
        .arg(userAreas->currentRow() == 0 ? QString("All user areas") :
            QString("User area %1").arg(userAreas->currentItem()->data(Qt::UserRole).toInt()))
        .arg(rows.size()).arg(table->rowCount()).arg(bytes));
}
QString Window::selectedExportName(QString *problem) const {
    const auto selected = table->selectionModel()->selectedRows();
    if (selected.size()!=1) return {};
    const auto name = table->item(selected.first().row(),0)->text();
    QStringList names;
    for (int row=0;row<table->rowCount();++row) names<<table->item(row,0)->text();
    *problem=filenamePolicy.problem(name,names);
    return filenamePolicy.translate(name);
}
void Window::editFilenameSettings() {
    if(busy) return;
    QDialog dialog(this); dialog.setWindowTitle("Filename translations"); dialog.resize(610,440);
    auto *layout=new QVBoxLayout(&dialog);
    auto *description=new QLabel("Translate characters when exporting. The same mappings apply on every OS. Original CP/M names stay uppercase. Import reversal is not enabled.");
    description->setWordWrap(true); layout->addWidget(description);
    auto *mappings=new QTableWidget(0,2); mappings->setObjectName("filenameMappings");
    mappings->setHorizontalHeaderLabels({"CP/M character","Exported character"});
    mappings->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    layout->addWidget(mappings);
    auto fill=[&](const QList<FilenameMapping> &values) {
        const QSignalBlocker blocker(mappings); mappings->setRowCount(values.size());
        for(int i=0;i<values.size();++i) {
            mappings->setItem(i,0,new QTableWidgetItem(values[i].source));
            mappings->setItem(i,1,new QTableWidgetItem(values[i].replacement));
        }
    };
    fill(filenamePolicy.mappings);
    auto *controls=new QHBoxLayout;
    auto *add=new QPushButton("Add"); auto *remove=new QPushButton("Remove"); auto *defaults=new QPushButton("Restore defaults");
    controls->addWidget(add);controls->addWidget(remove);controls->addWidget(defaults);layout->addLayout(controls);
    auto *example=new QLineEdit("SIG/M.LIB");example->setObjectName("filenameExample");
    auto *preview=new QLabel; preview->setObjectName("filenamePreview");preview->setWordWrap(true);
    layout->addWidget(new QLabel("Example CP/M filename:"));layout->addWidget(example);layout->addWidget(preview);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Save|QDialogButtonBox::Cancel);layout->addWidget(buttons);
    auto read=[&] {
        QList<FilenameMapping> values;
        for(int row=0;row<mappings->rowCount();++row)
            values.append({mappings->item(row,0)?mappings->item(row,0)->text():QString(),
                           mappings->item(row,1)?mappings->item(row,1)->text():QString()});
        return values;
    };
    auto refresh=[&] {
        FilenamePolicy candidate;candidate.mappings=read();
        const auto error=FilenamePolicy::validateMappings(candidate.mappings);
        buttons->button(QDialogButtonBox::Save)->setEnabled(error.isEmpty());
        const auto translated=candidate.translate(example->text());
        const auto invalid=FilenamePolicy::validateHostName(translated);
        preview->setText(!error.isEmpty()?error:example->text()+" → "+translated+
            (invalid.isEmpty()?QString():"\n"+invalid));
    };
    connect(mappings,&QTableWidget::itemChanged,&dialog,[&]{refresh();});
    connect(example,&QLineEdit::textChanged,&dialog,[&]{refresh();});
    connect(add,&QPushButton::clicked,&dialog,[&]{mappings->insertRow(mappings->rowCount());refresh();});
    connect(remove,&QPushButton::clicked,&dialog,[&]{if(mappings->currentRow()>=0)mappings->removeRow(mappings->currentRow());refresh();});
    connect(defaults,&QPushButton::clicked,&dialog,[&]{fill(FilenamePolicy::defaults());refresh();});
    connect(buttons,&QDialogButtonBox::accepted,&dialog,[&]{
        FilenamePolicy candidate;candidate.mappings=read();
        if(!candidate.save(*settings)){preview->setText("Could not save filename settings. Check the settings location and try again.");return;}
        filenamePolicy=candidate;dialog.accept();
    });
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    refresh();dialog.exec();
}
static constexpr qint64 previewLimit = 1024 * 1024;

void Window::viewFile(QString mode) {
    const auto rows = table->selectionModel()->selectedRows();
    if (busy || session.isEmpty() || rows.size() != 1) return;
    const auto name = table->item(rows.first().row(), 0)->data(Qt::UserRole).toString();
    auto directory = std::make_unique<QTemporaryDir>();
    if (!directory->isValid()) {
        status->setText("Cannot create private text preview.");
        return;
    }
    previewName = name;
    previewMode = std::move(mode);
    previewPane = exportPane == userAreas ? static_cast<QWidget *>(userAreas) : table;
    previewDirectory = std::move(directory);
    begin({{"op", "preview"}, {"session", session}, {"name", name},
           {"destination", previewDirectory->filePath("preview")}});
}

static QString previewText(QByteArray bytes, bool truncated, bool highBit, bool *binary = nullptr, QString *notice = nullptr) {
    if (highBit) for (auto &byte : bytes) byte = char(byte & 0x7f);
    const auto eof = bytes.indexOf('\x1a');
    if (eof >= 0 && !truncated &&
        ((eof > 0 && eof / 128 == (bytes.size() - 1) / 128) ||
         std::all_of(bytes.cbegin() + eof, bytes.cend(), [](char value) {
            return value == '\x1a' || value == '\0' || value == ' ';
        }))) bytes.truncate(eof);

    QStringDecoder decode(QStringDecoder::Utf8, truncated ? QStringDecoder::Flag::Default :
                                               QStringDecoder::Flag::Stateless);
    QString text = decode(bytes);
    // Some CP/M text has the high bit set on the LF byte of a CRLF pair.
    if (decode.hasError() && bytes.contains("\r\x8a")) {
        bytes.replace("\r\x8a", "\r\n");
        decode.resetState();
        text = decode(bytes);
    }
    const bool controls = std::any_of(text.cbegin(), text.cend(), [](QChar value) {
        return value.category() == QChar::Other_Control &&
               value != '\r' && value != '\n' && value != '\t' && value != '\a';
    });
    const bool unsupported = controls || decode.hasError();
    const auto plainByte = [](unsigned char value) {
        return value >= 32 || value == '\r' || value == '\n' || value == '\t' || value == '\a';
    };
    if (binary) *binary = unsupported;
    if (notice) *notice = unsupported
        ? "Some bytes are shown as \\xNN because they are not recognized as text. "
          "Highbit ignores the top bit for display; Hex shows the original bytes."
        : QString();
    if (decode.hasError()) {
        text.clear();
        for (unsigned char value : bytes) {
            if (value < 128 && plainByte(value) && value != 127) text += QChar(value);
            else text += QString("\\x%1").arg(value, 2, 16, QLatin1Char('0')).toUpper().replace('X', 'x');
        }
    } else if (controls) {
        QString escaped;
        for (QChar value : text) {
            if (value.category() == QChar::Other_Control && value != '\r' && value != '\n' && value != '\t' && value != '\a')
                escaped += QString("\\x%1").arg(int(value.unicode()), 2, 16, QLatin1Char('0')).toUpper().replace('X', 'x');
            else escaped += value;
        }
        text = escaped;
    }
    return text.replace("\r\n", "\n").replace('\r', '\n').replace(QChar(0x07), QChar(0x2407));
}

static QString hexRow(const QByteArray &bytes, qsizetype offset, int width, qsizetype base = 0) {
    static constexpr char digits[] = "0123456789ABCDEF";
    QString row = QString("%1  ").arg(base + offset, 8, 16, QChar('0')).toUpper();
    QString ascii;
    ascii.reserve(width);
    for (int i = 0; i < width; ++i) {
        if (i && i % 8 == 0) row += ' ';
        if (offset + i < bytes.size()) {
            const auto byte = static_cast<unsigned char>(bytes[offset + i]);
            row += QLatin1Char(digits[byte >> 4]);
            row += QLatin1Char(digits[byte & 15]);
            ascii += (byte >= 32 && byte < 127) ? QLatin1Char(char(byte)) : QLatin1Char('.');
            row += ' ';
        } else {
            row += "   ";
        }
    }
    return row + " |" + ascii + '|';
}

class PreviewTextEdit : public QPlainTextEdit {
public:
    std::function<void()> viewportResized;
    bool hex = false;
    bool highBit = false;
    bool wordStar = false;
protected:
    bool viewportEvent(QEvent *event) override {
        const auto handled = QPlainTextEdit::viewportEvent(event);
        if (event->type() == QEvent::Resize && viewportResized) viewportResized();
        return handled;
    }
};

void Window::showFilePreview(bool truncated) {
    auto directory = std::move(previewDirectory);
    if (!directory) { fail("Missing private text preview."); return; }
    QFile file(directory->filePath("preview"));
    if (!file.open(QIODevice::ReadOnly)) { fail("Cannot read the text preview."); return; }
    auto bytes = file.read(previewLimit + 1);
    if (file.error() != QFile::NoError || bytes.size() > previewLimit) {
        fail("Invalid text preview size.");
        return;
    }
    file.close();
    const auto name = previewName.mid(2);
    const auto title = QString("%1 · User area %2").arg(name).arg(previewName.left(2).toInt());
    inspectPreview(bytes, name, title, previewPane, truncated, previewMode);
}

void Window::inspectPreview(const QByteArray &bytes, const QString &name, const QString &title,
                            QWidget *pane, bool truncated, QString mode, int member,
                            QPointer<QWidget> directoryView,
                            std::function<void(bool, QByteArray, QByteArray)> extracted, QPointer<QDialog> replacement) {
    auto work = std::make_shared<QTemporaryDir>();
    const bool replacing=!replacement.isNull();
    const auto fallback = [this, bytes, name, title, pane, truncated, member, directoryView, extracted, replacement, replacing, mode] {
        if(replacing && !replacement)return;
        if (directoryView) directoryView->setEnabled(true);
        if (extracted) {
            extracted(false, {}, {});
        } else if (member >= 0) {
            QMessageBox::warning(this, "Cannot open member", "The archive worker could not read this member.");
        } else if (!closing) {
            showPreview(bytes, {}, {{"notice", "Archive worker could not inspect the file. Showing original bytes."},{"name",name},{"interpretationMode",mode}},
                        title, pane, truncated, directoryView, nullptr, replacement);
            emit completed(true);
        }
    };
    QFile input(work->filePath("input"));
    if (!work->isValid() || !input.open(QIODevice::WriteOnly) || input.write(bytes) != bytes.size()) {
        fallback();
        return;
    }
    input.close();
    auto *worker = new QProcess(this);
    QTimer::singleShot(10000, worker, [worker] { if (worker->state() != QProcess::NotRunning) worker->kill(); });
    connect(worker, &QProcess::errorOccurred, this, [worker, fallback](QProcess::ProcessError error) {
        if (error != QProcess::FailedToStart) return;
        fallback();
        worker->deleteLater();
    });
    connect(worker, &QProcess::finished, this, [=](int code, QProcess::ExitStatus exit) {
        worker->deleteLater();
        if (directoryView) directoryView->setEnabled(true);
        if (closing || (replacing && !replacement)) return;
        const auto output = worker->readAllStandardOutput();
        const auto document = output.size() <= 512 * 1024 ? QJsonDocument::fromJson(output) : QJsonDocument();
        if (exit != QProcess::NormalExit || code || !document.isObject()) { fallback(); return; }
        auto result = document.object();
        result.insert("interpretationMode",mode);
        if(replacing && replacement->property("previewMemberName").isValid())result.insert("memberExportName",replacement->property("previewMemberName").toString());
        if (member >= 0) result.insert("memberExportName", result.value("name").toString());
        QByteArray original = bytes, decoded;
        if (member >= 0) {
            QFile file(work->filePath("original"));
            if (!file.open(QIODevice::ReadOnly)) { fallback(); return; }
            original = file.read(previewLimit + 1);
            if (file.error() != QFile::NoError) { fallback(); return; }
        }
        QFile file(work->filePath("decoded"));
        if (file.exists()) {
            if (!file.open(QIODevice::ReadOnly)) { fallback(); return; }
            decoded = file.read(previewLimit + 1);
            if (file.error() != QFile::NoError) { fallback(); return; }
            if (decoded.isNull()) decoded = QByteArray("");
        }
        if (original.size() > previewLimit || decoded.size() > previewLimit) { fallback(); return; }
        if (extracted) { extracted(true, original, decoded); return; }
        const auto displayTitle = member >= 0 ? result["name"].toString(title) : title;
        if (!result["kind"].toString().isEmpty())
            showArchive(original, decoded, result, displayTitle, pane, directoryView,replacement);
        else showPreview(original, decoded, result, displayTitle, pane, truncated, directoryView,nullptr,replacement);
        if (member < 0) emit completed(true);
    });
    if (directoryView) directoryView->setEnabled(false);
    worker->start(python, {"-I", "-B", root + "/prototype/archive_view.py", work->path(),
                           name, mode, member < 0 ? QString("-") : QString::number(member),
                           truncated ? "1" : "0"});
}

static void clearPreviewLayout(QLayout *layout) {
    while(auto *item=layout->takeAt(0)) {
        if(auto *child=item->layout())clearPreviewLayout(child);
        if(auto *widget=item->widget())delete widget;
        delete item;
    }
}
static QDialog *preparePreviewDialog(QDialog *reuse,QWidget *parent) {
    if(!reuse)return new QDialog(parent);
    for(auto *shortcut:reuse->findChildren<QShortcut *>(QString(),Qt::FindDirectChildrenOnly))delete shortcut;
    if(auto *layout=reuse->layout()){clearPreviewLayout(layout);delete layout;}
    for(auto *timer:reuse->findChildren<QTimer *>(QString(),Qt::FindDirectChildrenOnly))delete timer;
    return reuse;
}

void Window::addInterpretationControls(QDialog *dialog,QVBoxLayout *layout,const QByteArray &bytes,
        const QJsonObject &result,const QString &title,QWidget *pane,bool truncated,QPointer<QWidget> returnTo) {
    auto *row=new QHBoxLayout;
    auto *label=new QLabel("Interpret as:");auto *choice=new QComboBox;
    choice->setObjectName("previewInterpretation");choice->setAccessibleName("Interpret as");label->setBuddy(choice);
    choice->addItem("Auto","auto");choice->addItem("Original bytes","raw");
    choice->addItem("Squeezed (Q)","sq");choice->addItem("Crunched (Z)","cr");choice->addItem("CrLZH / LZH-Crunch (Y)","lzh");
    const auto current=result.value("interpretationMode").toString("auto");choice->setCurrentIndex(qMax(0,choice->findData(current)));
    row->addWidget(label);row->addWidget(choice);row->addStretch();layout->addLayout(row);
    dialog->setProperty("previewMemberName",result["memberExportName"].toString());
    const auto name=result["name"].toString(title.section(" · ",0,0));
    connect(choice,&QComboBox::currentIndexChanged,dialog,[this,choice,bytes,name,title,pane,truncated,returnTo,guard=QPointer<QDialog>(dialog)] {
        if(!guard || !choice->isEnabled())return;
        choice->setEnabled(false);
        inspectPreview(bytes,name,title,pane,truncated,choice->currentData().toString(),-1,returnTo,{},guard);
    });
    for(const auto &entry:{qMakePair(Qt::Key_Q,QString("sq")),qMakePair(Qt::Key_Z,QString("cr")),qMakePair(Qt::Key_Y,QString("lzh"))}) {
        auto *shortcut=new QShortcut(QKeySequence(entry.first),dialog);
        connect(shortcut,&QShortcut::activated,dialog,[choice,mode=entry.second] {
            if(choice->isEnabled())choice->setCurrentIndex(choice->findData(mode));
        });
    }
}

void Window::showArchive(QByteArray bytes, QByteArray decoded, const QJsonObject &result,
                         const QString &title, QWidget *pane, QPointer<QWidget> returnTo, QDialog *reuse) {
    auto *dialog = preparePreviewDialog(reuse,this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle(title);
    if(!reuse)dialog->resize(620, 420);
    auto *layout = new QVBoxLayout(dialog);
    addInterpretationControls(dialog,layout,bytes,result,title,pane,false,returnTo);
    const auto entries = result["members"].toArray();
    auto *members = new QTableWidget(entries.size(), 3);
    members->setObjectName("archiveMembers");
    members->setHorizontalHeaderLabels({"Member", "Size (bytes)", "Stored (bytes)"});
    members->horizontalHeader()->setSectionResizeMode(0, QHeaderView::Stretch);
    members->setSelectionBehavior(QAbstractItemView::SelectRows);
    members->setSelectionMode(QAbstractItemView::ExtendedSelection);
    members->setEditTriggers(QAbstractItemView::NoEditTriggers);
    for (int row = 0; row < entries.size(); ++row) {
        const auto entry = entries[row].toObject();
        members->setItem(row, 0, new QTableWidgetItem(entry["name"].toString()));
        members->setItem(row, 1, new QTableWidgetItem(QString::number(entry["size"].toInteger())));
        members->setItem(row, 2, new QTableWidgetItem(QString::number(entry["stored"].toInteger())));
    }
    if (members->rowCount()) members->setCurrentCell(0, 0);
    layout->addWidget(members);
    const auto name = result["name"].toString();
    const auto data = decoded.isNull() ? bytes : decoded;
    const auto openMember = [=](int row, int) {
        if (members->isEnabled())
            inspectPreview(data, name, members->item(row, 0)->text(), pane, false, "auto", row, members);
    };
    connect(members, &QTableWidget::cellActivated, dialog, openMember);
    connect(members, &QTableWidget::cellDoubleClicked, dialog, openMember);
    auto *viewMember = new QShortcut(QKeySequence(Qt::Key_V), members);
    viewMember->setContext(Qt::WidgetWithChildrenShortcut);
    connect(viewMember, &QShortcut::activated, dialog, [=] {
        if (members->currentRow() >= 0) openMember(members->currentRow(), 0);
    });
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    auto *stream = new QComboBox;
    stream->setObjectName("archiveExportStream");
    stream->setAccessibleName("Archive export byte stream");
    stream->addItems({"Decompressed when available", "Original bytes"});
    layout->addWidget(stream);
    auto *exportStatus = new QLabel;
    exportStatus->setObjectName("archiveExportStatus");
    layout->addWidget(exportStatus);
    auto *exportMembers = buttons->addButton("Export selected…", QDialogButtonBox::ActionRole);
    exportMembers->setObjectName("exportArchiveSelection");
    exportMembers->setAutoDefault(false);
    const auto updateExport = [=] { exportMembers->setEnabled(!members->selectionModel()->selectedRows().isEmpty()); };
    connect(members->selectionModel(), &QItemSelectionModel::selectionChanged, dialog, updateExport);
    updateExport();
    connect(exportMembers, &QPushButton::clicked, dialog, [=] {
        auto selected = members->selectionModel()->selectedRows();
        if (selected.isEmpty()) return;
        std::sort(selected.begin(), selected.end(), [](const QModelIndex &a, const QModelIndex &b) {
            return a.row() < b.row();
        });
        const auto previous = settings->value("exports/directory", QDir::homePath()).toString();
        const auto path = QFileDialog::getExistingDirectory(dialog, "Export archive members", previous);
        if (path.isEmpty()) return;
        settings->setValue("exports/directory", path);
        const QDir destination(path);
        const bool preferDecoded = stream->currentIndex() == 0;
        auto *next = new QTimer(dialog);
        next->setSingleShot(true);
        const QPointer<QTimer> pending(next);
        members->setEnabled(false);
        exportMembers->setEnabled(false);
        stream->setEnabled(false);
        exportStatus->setText("Exporting archive members…");
        connect(next, &QTimer::timeout, dialog, [=, index = 0, written = 0, skipped = 0,
                                               failures = QStringList{}]() mutable {
            while (index < selected.size()) {
                const int row = selected[index++].row();
                const auto memberName = entries[row].toObject()["name"].toString();
                const auto hostName = filenamePolicy.translate(memberName);
                if (!FilenamePolicy::validateHostName(hostName).isEmpty()) {
                    failures << memberName;
                    continue;
                }
                const auto existing = destination.entryList(QDir::AllEntries | QDir::Hidden | QDir::System);
                if (std::any_of(existing.begin(), existing.end(), [&](const QString &entry) {
                    return entry.compare(hostName, Qt::CaseInsensitive) == 0;
                })) {
                    ++skipped;
                    continue;
                }
                inspectPreview(data, name, memberName, pane, false, "auto", row, {},
                    [&written, &failures, pending, dialog, target = destination.filePath(hostName), memberName, preferDecoded]
                    (bool ok, QByteArray original, QByteArray decoded) {
                        if (!pending || !dialog->isVisible()) return;
                        QFile output(target);
                        const auto &payload = preferDecoded && !decoded.isNull() ? decoded : original;
                        if (!ok || !output.open(QIODevice::WriteOnly | QIODevice::NewOnly)) {
                            failures << memberName;
                        } else {
                            const bool saved = output.write(payload) == payload.size() && output.flush();
                            output.close();
                            if (saved) ++written;
                            else { output.remove(); failures << memberName; }
                        }
                        pending->start(0);
                    });
                return;
            }
            exportStatus->setText(QString("%1 exported · %2 skipped (already exist) · %3 failed")
                                  .arg(written).arg(skipped).arg(failures.size()));
            exportStatus->setToolTip(failures.join('\n'));
            stream->setEnabled(true);
            members->setEnabled(true);
            members->setFocus();
            updateExport();
            next->deleteLater();
        });
        next->start(0);
    });
    auto *raw = buttons->addButton("View archive bytes…", QDialogButtonBox::ActionRole);
    connect(raw, &QPushButton::clicked, dialog, [=] { showPreview(bytes, {}, {{"memberExportName", result["memberExportName"]},{"name",name},{"interpretationMode","raw"}},
                                                             title, pane, false, members); });
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::close);
    layout->addWidget(buttons);
    members->setFocus();
    finishPreviewDialog(dialog, pane, returnTo);
}

void Window::showPreview(QByteArray bytes, QByteArray decoded, const QJsonObject &result,
                         const QString &title, QWidget *pane, bool truncated, QPointer<QWidget> returnTo, QWidget *dialogParent, QDialog *reuse) {
    auto *dialog = preparePreviewDialog(reuse,dialogParent ? dialogParent : this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle(title);
    auto *layout = new QVBoxLayout(dialog);
    addInterpretationControls(dialog,layout,bytes,result,title,pane,truncated,returnTo);
    if (truncated) layout->addWidget(new QLabel("Preview limited to the first 1 MiB."));
    const auto notice = result["notice"].toString();
    if (!notice.isEmpty() && !truncated) {
        auto *label = new QLabel(notice);
        label->setTextFormat(Qt::PlainText);
        label->setWordWrap(true);
        layout->addWidget(label);
    }
    auto *textNotice = new QLabel;
    textNotice->setObjectName("previewTextNotice");
    textNotice->setTextFormat(Qt::PlainText);
    textNotice->setWordWrap(true);
    textNotice->hide();
    layout->addWidget(textNotice);
    auto *viewer = new PreviewTextEdit;
    viewer->setObjectName("filePreviewText");
    viewer->setReadOnly(true);
    viewer->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    auto *views=new QStackedWidget(dialog);views->setObjectName("previewViews");
    views->addWidget(viewer);layout->addWidget(views);
    auto pagePanel=std::make_shared<QPointer<QWidget>>();

    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    auto *mode = new QPushButton("TEXT/hex (T)");
    mode->setObjectName("previewMode");
    mode->setAutoDefault(false);
    auto *highBit = new QPushButton("Highbit: OFF (7)");
    highBit->setObjectName("previewHighBit");
    highBit->setToolTip("Ignore the high bit in this text view. Original file bytes stay unchanged.");
    highBit->setAutoDefault(false);
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::close);
    auto *controls = new QHBoxLayout;
    controls->addWidget(mode);
    controls->addWidget(highBit);
    auto *wordStar = new QPushButton("WordStar: OFF (W)");
    wordStar->setObjectName("previewWordStar");
    wordStar->setCheckable(true);
    wordStar->setAutoDefault(false);
    wordStar->setToolTip("Show read-only WordStar pages. Turn off to inspect plain text controls.");
    controls->addWidget(wordStar);
    auto *zoomControls = new QHBoxLayout;
    zoomControls->addStretch();
    layout->insertLayout(layout->indexOf(views), zoomControls);
    auto *zoomOut = new QPushButton("−");
    auto *zoomReset = new QPushButton("100%");
    auto *zoomIn = new QPushButton("+");
    zoomOut->setObjectName("previewZoomOut"); zoomReset->setObjectName("previewZoomReset"); zoomIn->setObjectName("previewZoomIn");
    zoomOut->setAccessibleName("Zoom out"); zoomIn->setAccessibleName("Zoom in"); zoomReset->setAccessibleName("Reset zoom");
    zoomReset->setToolTip("Reset viewer zoom to 100%");
    for (auto *button : {zoomOut, zoomReset, zoomIn}) { button->setAutoDefault(false); zoomControls->addWidget(button); }
    const QFont baseFont = viewer->font();
    const auto setZoom = [=](int percent) {
        percent = qBound(50, percent, 250);
        QFont font = baseFont;
        const qreal baseSize = baseFont.pointSizeF() > 0 ? baseFont.pointSizeF() : 12;
        font.setPointSizeF(baseSize * percent / 100.0);
        viewer->setFont(font);
        viewer->setProperty("previewZoomPercent", percent);
        zoomReset->setText(QString::number(percent) + "%");
        zoomOut->setEnabled(percent > 50); zoomIn->setEnabled(percent < 250);
    };
    setZoom(100);
    connect(zoomOut, &QPushButton::clicked, dialog, [=] { setZoom(viewer->property("previewZoomPercent").toInt() - 25); });
    connect(zoomIn, &QPushButton::clicked, dialog, [=] { setZoom(viewer->property("previewZoomPercent").toInt() + 25); });
    connect(zoomReset, &QPushButton::clicked, dialog, [=] { setZoom(100); });
    auto *previewZoomKeys=new ZoomShortcuts(dialog);previewZoomKeys->add(viewer,zoomOut,zoomReset,zoomIn);

    QComboBox *stream = nullptr;
    if (!decoded.isNull()) {
        stream = new QComboBox;
        stream->setObjectName("previewStream");
        stream->addItems({"Decompressed", "Original"});
        controls->addWidget(stream);
    }
    const auto activeBytes = [=]() -> const QByteArray & {
        return stream && stream->currentIndex() == 0 ? decoded : bytes;
    };
    const auto memberName = result["memberExportName"].toString();
    if (!memberName.isEmpty()) {
        auto *save = new QPushButton("Export member…");
        save->setObjectName("exportArchiveMember");
        save->setAutoDefault(false);
        controls->addWidget(save);
        connect(save, &QPushButton::clicked, dialog, [=] {
            const auto hostName = filenamePolicy.translate(memberName);
            const auto problem = FilenamePolicy::validateHostName(hostName);
            if (!problem.isEmpty()) {
                QMessageBox::warning(dialog, "Cannot export member", problem);
                return;
            }
            const auto directory = settings->value("exports/directory", QDir::homePath()).toString();
            const QString caption = stream
                ? QString("Export member (%1)").arg(stream->currentText())
                : QString("Export archive member");
            const auto destination = QFileDialog::getSaveFileName(dialog, caption,
                QDir(directory).filePath(hostName), "All files (*)");
            if (destination.isEmpty()) return;
            const QFileInfo info(destination);
            if (info.isSymLink() || (info.exists() && !info.isFile()) ||
                !FilenamePolicy::validateHostName(info.fileName()).isEmpty()) {
                QMessageBox::warning(dialog, "Cannot export member", "Choose a valid regular file destination.");
                return;
            }
            const auto &payload = activeBytes();
            QSaveFile output(destination);
            if (!output.open(QIODevice::WriteOnly) || output.write(payload) != payload.size() || !output.commit()) {
                QMessageBox::warning(dialog, "Cannot export member", output.errorString());
                return;
            }
            settings->setValue("exports/directory", info.absolutePath());
        });
    }
    controls->addStretch();
    controls->addWidget(buttons);
    layout->addLayout(controls);

    const auto rowPixels = [viewer](int width) {
        return viewer->fontMetrics().horizontalAdvance(hexRow(QByteArray(width, 'W'), 0, width))
            + 2 * viewer->document()->documentMargin();
    };
    const auto margins = layout->contentsMargins();
    if(!reuse)dialog->resize(qMax(680, qCeil(rowPixels(16)) + margins.left() + margins.right() +
                               viewer->style()->pixelMetric(QStyle::PM_ScrollBarExtent) +
                               2 * viewer->frameWidth()), 480);
    auto *resizeTimer = new QTimer(dialog);
    resizeTimer->setSingleShot(true);
    resizeTimer->setInterval(40);
    auto renderHex = [viewer, rowPixels, activeBytes]() {
        const auto &bytes = activeBytes();
        int next = 8;
        for (int candidate : {16, 32, 64})
            if (rowPixels(candidate) <= viewer->viewport()->width()) next = candidate;
        const int width = viewer->property("hexWidth").toInt();
        if (next == width) return;
        const auto offset = width * viewer->cursorForPosition(QPoint(0, 0)).blockNumber();
        viewer->setProperty("hexWidth", next);
        QString text;
        for (qsizetype position = 0; position < bytes.size(); position += next) {
            if (position) text += '\n';
            text += hexRow(bytes, position, next);
        }
        viewer->setCurrentCharFormat(QTextCharFormat{});
        viewer->setPlainText(text);
        viewer->verticalScrollBar()->setValue(offset / next);
    };
    connect(resizeTimer, &QTimer::timeout, dialog, renderHex);
    viewer->viewportResized = [viewer, resizeTimer] {
        if (viewer->hex) resizeTimer->start();
    };
    const auto renderText = [viewer, activeBytes, truncated, textNotice] {
        QString notice;
        viewer->setCurrentCharFormat(QTextCharFormat{});
        if (viewer->wordStar) {
            const auto document = WordStarPreview::decode(activeBytes());
            viewer->setPlainText(document.text);
            for (const auto &span : document.spans) {
                QTextCursor cursor(viewer->document());
                cursor.setPosition(span.start);
                cursor.setPosition(span.start + span.length, QTextCursor::KeepAnchor);
                QTextCharFormat format;
                format.setFontWeight(span.style & (WordStarPreview::Bold | WordStarPreview::DoubleStrike) ? QFont::Bold : QFont::Normal);
                format.setFontStretch(qMax(1, qRound(span.width120 * 100.0 / 12)));
                format.setFontUnderline(span.style & WordStarPreview::Underline);
                format.setFontItalic(span.style & WordStarPreview::Italic);
                format.setFontStrikeOut(span.style & WordStarPreview::Strikeout);
                format.setVerticalAlignment(span.style & WordStarPreview::Superscript ? QTextCharFormat::AlignSuperScript :
                    span.style & WordStarPreview::Subscript ? QTextCharFormat::AlignSubScript : QTextCharFormat::AlignNormal);
                cursor.setCharFormat(format);
            }
            notice = "WordStar reading view: basic formatting, character widths and stored line breaks. Other printer and page-layout commands are not applied.";
            if (document.unsupported) notice += " Unsupported controls are shown as escapes.";
            if (document.formattingLimited) notice += " The formatting limit was reached; remaining text is shown without emphasis.";
        } else {
            viewer->setPlainText(previewText(activeBytes(), truncated, viewer->highBit, nullptr, &notice));
        }
        textNotice->setText(notice);
        textNotice->setVisible(!notice.isEmpty());
    };
    connect(wordStar, &QPushButton::toggled, dialog, [=](bool enabled) {
        const bool pages=enabled && !wordStarPagesRenderer().isEmpty();
        viewer->wordStar = enabled && !pages;
        wordStar->setText(enabled ? "WordStar: ON (W)" : "WordStar: OFF (W)");
        if (enabled) { viewer->setLineWrapMode(QPlainTextEdit::WidgetWidth);viewer->setVerticalScrollBarPolicy(Qt::ScrollBarAsNeeded);viewer->hex=false; mode->setText("TEXT/hex (T)");viewer->highBit = true; highBit->setText("Highbit: ON (7)");resizeTimer->stop(); }
        highBit->setEnabled(!viewer->hex && !enabled);
        zoomOut->setVisible(!pages);zoomReset->setVisible(!pages);zoomIn->setVisible(!pages);
        if(pages){
            textNotice->hide();
            if(*pagePanel && (*pagePanel)->property("renderFailed").toBool()){delete pagePanel->data();*pagePanel=nullptr;}
            if(!*pagePanel){*pagePanel=createWordStarPages(activeBytes(),views);views->addWidget(*pagePanel);}
            views->setCurrentWidget(*pagePanel);dialog->resize(qMax(dialog->width(),960),860);
        } else { views->setCurrentWidget(viewer);if(!viewer->hex)renderText(); }
    });
    connect(highBit, &QPushButton::clicked, dialog, [viewer, highBit, renderText] {
        viewer->highBit = !viewer->highBit;
        highBit->setText(viewer->highBit ? "Highbit: ON (7)" : "Highbit: OFF (7)");
        renderText();
    });
    connect(mode, &QPushButton::clicked, dialog, [=] {
        const bool wasPages=wordStar->isChecked();
        if(wasPages) wordStar->setChecked(false);
        const bool hex = viewer->hex = !wasPages && !viewer->hex;
        mode->setText(hex ? "text/HEX (T)" : "TEXT/hex (T)");
        highBit->setEnabled(!hex && !viewer->wordStar);
        wordStar->setEnabled(true);
        viewer->setLineWrapMode(hex ? QPlainTextEdit::NoWrap : QPlainTextEdit::WidgetWidth);
        viewer->setVerticalScrollBarPolicy(hex ? Qt::ScrollBarAlwaysOn : Qt::ScrollBarAsNeeded);
        if (hex) { textNotice->hide(); resizeTimer->start(0); }
        else {
            resizeTimer->stop();
            viewer->setProperty("hexWidth", 0);
            renderText();
        }
    });
    for (const auto &[key, button] : {std::pair{Qt::Key_T, mode}, std::pair{Qt::Key_7, highBit}, std::pair{Qt::Key_W, wordStar}})
        connect(new QShortcut(QKeySequence(key), dialog), &QShortcut::activated, button, &QPushButton::click);
    if (stream) connect(stream, &QComboBox::currentIndexChanged, dialog, [=] {
        const bool wasPages=wordStar->isChecked();
        if(wasPages)wordStar->setChecked(false);
        if(*pagePanel){delete pagePanel->data();*pagePanel=nullptr;}
        if(wasPages){wordStar->setChecked(true);return;}
        if (viewer->hex) {
            viewer->setProperty("hexWidth", 0);
            resizeTimer->start(0);
        } else renderText();
    });
    bool binary = false;
    QString encodingNotice;
    previewText(activeBytes(), truncated, false, &binary, &encodingNotice);
    bool highBitText = false;
    if (!encodingNotice.isEmpty() && std::any_of(activeBytes().cbegin(), activeBytes().cend(),
            [](char value) { return static_cast<unsigned char>(value) >= 128; })) {
        bool foldedBinary = true;
        previewText(activeBytes(), truncated, true, &foldedBinary);
        highBitText = !foldedBinary;
    }
    if ((!wordStarPagesRenderer().isEmpty() && !truncated && recognizesWordStarPages(activeBytes())) ||
        (!encodingNotice.isEmpty() && WordStarPreview::recognizes(activeBytes()))) wordStar->setChecked(true);
    else if (highBitText) highBit->click();
    else if (binary) mode->click();
    else renderText();
    viewer->setFocus();
    finishPreviewDialog(dialog, pane, returnTo);
}

void Window::finishPreviewDialog(QDialog *dialog, QWidget *pane, QPointer<QWidget> returnTo) {
    if (!returnTo) pane->setFocus(Qt::OtherFocusReason);
    if(!dialog->property("previewManaged").toBool())connect(dialog, &QDialog::finished, this, [this, pane, returnTo] {
        QTimer::singleShot(0, this, [pane, returnTo] {
            auto *target = returnTo && returnTo->isVisible() && returnTo->isEnabled()
                ? returnTo.data() : pane;
            if (!target->isVisible() || !target->isEnabled()) return;
            target->window()->activateWindow();
            target->setFocus(Qt::OtherFocusReason);
        });
    });
    dialog->setProperty("previewManaged",true);
    dialog->show();
    dialog->activateWindow();
    updateSelectionStatus();
}

void Window::updateExportAction() {
    const bool available = !busy && !session.isEmpty() &&
        ((exportPane == userAreas && userAreas->currentItem()) ||
         (exportPane == table && !table->selectionModel()->selectedRows().isEmpty()));
    exportAction->setEnabled(available);
    exportButton->setEnabled(available);
}

void Window::chooseContextExport() {
    if (!exportAction->isEnabled()) return;
    if (exportPane == userAreas) chooseBatch(true);
    else if (exportPane == table) chooseExport();
}

void Window::chooseExport() {
    const auto selected = table->selectionModel()->selectedRows();
    if (busy || session.isEmpty() || selected.isEmpty()) return;
    if(userAreas->currentRow() == 0 || selected.size()>1) { chooseBatch(false); return; }
    QString directory = settings->value("exports/directory",QStandardPaths::writableLocation(QStandardPaths::DownloadLocation)).toString();
    if (!QDir(directory).exists()) directory = QDir::homePath();
    QString problem;
    const QString hostName = selectedExportName(&problem);
    if (!problem.isEmpty()) { status->setText(problem); return; }
    const QString suggested = QDir(directory).filePath(hostName);
    const auto destination = QFileDialog::getSaveFileName(this, "Export 1 selected file", suggested,
        "All files (*)", nullptr, QFileDialog::DontConfirmOverwrite);
    if (!destination.isEmpty()) {
        settings->setValue("exports/directory",QFileInfo(destination).absolutePath());
        exportFile(destination);
    }
}
void Window::exportFile(const QString &destination) {
    const auto selected = table->selectionModel()->selectedRows();
    if (busy || session.isEmpty() || selected.size() != 1) return;
    const int row = selected.first().row();
    const auto problem = FilenamePolicy::validateHostName(QFileInfo(destination).fileName());
    if (!problem.isEmpty()) { status->setText(problem); return; }
    begin({{"op", "export"}, {"session", session},
           {"name", table->item(row, 0)->data(Qt::UserRole).toString()},
           {"destination", QFileInfo(destination).absoluteFilePath()},
           {"text", settings->value("textExport", false).toBool()}});
}
void Window::importFiles(const QStringList &paths) {
    if (!paths.isEmpty()) chooseEdit("import", paths);
}

void Window::offerFiles(bool drag, bool cut) {
    if (cut && !sideOriginal.isEmpty()) return;
    if (busy || session.isEmpty()) return;
    const auto entries = exportEntries(false);
    if (entries.isEmpty()) return;
    const auto cache = QStandardPaths::writableLocation(QStandardPaths::CacheLocation) + "/file-transfers";
    if (!QDir().mkpath(cache)) return;
    const QDir transferCache(cache);
    const auto cutoff = QDateTime::currentDateTime().addDays(-7);
    for (const auto &old : transferCache.entryInfoList({"transfer-*"}, QDir::Dirs | QDir::NoSymLinks))
        if (old.lastModified() < cutoff) QDir(old.absoluteFilePath()).removeRecursively();
    auto staging = std::make_shared<QTemporaryDir>(transferCache.filePath("transfer-XXXXXX"));
    if (!staging->isValid()) return;
    auto plan = planExport(entries, staging->path(), -1, filenamePolicy);
    if (!plan.error.isEmpty()) {
        status->setText(plan.error);
        return;
    }


    const auto revision = imageRevision;
    const auto originSession = session;
    if (drag) {
        // The native drag must start before returning from the view's mouse gesture.
        // Service broker replies while staging, but defer further user input.
        QEventLoop stagingLoop;
        bool ready = false;
        const auto completion = connect(this, &Window::completed, &stagingLoop, [&](bool ok) {
            ready = ok;
            stagingLoop.quit();
        });
        startBatch(plan, false);
        if (batchActive) stagingLoop.exec(QEventLoop::ExcludeUserInputEvents);
        disconnect(completion);
        if (!ready || session != originSession || imageRevision != revision) return;

        auto *mime = new TransferFiles;
        QList<QUrl> urls;
        for (const auto &item : plan.items) {
            urls.append(QUrl::fromLocalFile(item.destination));
            mime->names.insert(item.destination, item.name);
        }
        mime->setUrls(urls);
        mime->origin = this;
        mime->revision = revision;
        mime->session = originSession;

        // A native receiver can read these URLs after the gesture has ended.
        staging->setAutoRemove(false);
        auto *gesture = new QDrag(table);
        gesture->setMimeData(mime);
        gesture->exec(Qt::CopyAction);
        gesture->deleteLater();
        return;
    }

    connect(this, &Window::completed, this, [this, cut, staging, plan, revision, originSession](bool ok) {
        if (!ok) return;
        QList<QUrl> urls;
        for (const auto &item : plan.items) urls.append(QUrl::fromLocalFile(item.destination));
        auto *mime = new TransferFiles;
        mime->setUrls(urls);
        if (cut) {
            mime->origin = this;
            mime->revision = revision;
            mime->session = originSession;
            for (const auto &item : plan.items) mime->names.insert(item.destination, item.name);
        }
        // Clipboard consumers can resolve the URLs after this process exits.
        staging->setAutoRemove(false);
        if (cut) {
            const auto token = QUuid::createUuid().toString(QUuid::WithoutBraces);
            mime->setData(cutMime, token.toLatin1());
            auto *receiptListener = new QTimer(this);
            receiptListener->setInterval(500);
            connect(receiptListener, &QTimer::timeout, this,
                [this, receiptListener, token, plan, revision, originSession] {
                const auto *current = QApplication::clipboard()->mimeData();
                if (current && current->data(cutMime) == token.toLatin1()) return;
                receiptListener->stop();
                receiptListener->deleteLater();
                if (!current || busy || session != originSession || imageRevision != revision) return;
                const auto bytes = current->data(receiptMime);
                if (bytes.size() > 262144) return;
                const auto receipt = QJsonDocument::fromJson(bytes).object();
                if (receipt["token"].toString() != token || !receipt["files"].isArray()) return;
                const auto files = receipt["files"].toArray();
                QJsonArray names;
                for (const auto &item : plan.items)
                    if (files.contains(item.destination)) names.append(item.name);
                if (names.isEmpty() || names.size() != files.size()) return;
                if (QMessageBox::question(this, "Complete file move",
                    QString("The receiving instance confirmed importing %1 file(s). Remove those files from the source working image?")
                        .arg(names.size()), QMessageBox::Yes | QMessageBox::Cancel,
                        QMessageBox::Cancel) != QMessageBox::Yes) return;
                if (busy || session != originSession || imageRevision != revision || !confirmWrite()) return;
                begin({{"op","edit"},{"session",originSession},{"action","delete_many"},
                       {"names",names},{"confirmed",true}});
            });
            receiptListener->start();
        }
        QApplication::clipboard()->setMimeData(mime);
    }, Qt::SingleShotConnection);
    startBatch(plan, false);
}

static bool droppedDiskImage(const QString &path) {
    if (!QFileInfo(path).isFile()) return false;
    const auto extension = QFileInfo(path).suffix().toLower();
    if (QStringList{"raw", "img", "imd", "td0", "dsk", "jv3", "dmk"}.contains(extension)) return true;
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) return false;
    const auto header = file.read(64);
    return header.startsWith("IMD ") || header.startsWith("MV - CPCEMU Disk-File") ||
        header.startsWith("EXTENDED CPC DSK File") ||
        (header.size() >= 12 && (header.startsWith("TD") || header.startsWith("td")) &&
         header[2] == 0 && (header[9] == 1 || header[9] == 2));
}

bool Window::routeFileDrop(QDropEvent *event) {
    return eventFilter(table->viewport(), event);
}

bool Window::eventFilter(QObject *watched, QEvent *event) {
    if((watched==table || watched==table->viewport()) && event->type()==QEvent::ContextMenu &&
       static_cast<QContextMenuEvent *>(event)->reason()==QContextMenuEvent::Keyboard) {
        const auto selected=table->selectionModel()->selectedRows();
        auto *item=table->item(selected.isEmpty()?table->currentRow():selected.first().row(),0);
        if(item)table->scrollToItem(item);
        const auto point=item?table->visualItemRect(item).center():QPoint(0,0);
        emit table->customContextMenuRequested(point);return true;
    }
    if ((watched == userAreas || watched == table) && event->type() == QEvent::FocusIn) {
        exportPane = static_cast<QWidget *>(watched);
        updateExportAction();
    }
    if ((watched == userAreas || watched == table) &&
        event->type() == QEvent::KeyPress && QApplication::focusWidget() == watched) {
        const auto *key = static_cast<QKeyEvent *>(event);
        // Tab keeps the established two-pane browse loop; Escape leaves it.
        if(key->key()==Qt::Key_Escape && key->modifiers()==Qt::NoModifier) {
            auto *target=formats->isEnabled()?formats:imageInfoButton;
            if(target->isEnabled()){target->setFocus(Qt::OtherFocusReason);return true;}
        }
        if (watched == table &&
            (key->modifiers() & ~Qt::KeypadModifier) == Qt::NoModifier &&
            (key->key() == Qt::Key_V || key->key() == Qt::Key_Q || key->key() == Qt::Key_Z ||
             key->key() == Qt::Key_Return || key->key() == Qt::Key_Enter)) {
            if (key->key() == Qt::Key_Q) viewFile("sq");
            else if (key->key() == Qt::Key_Z) viewFile("cr");
            else viewFileAction->trigger();
            return true;
        }
        if (key->key() == Qt::Key_X && key->modifiers() == Qt::NoModifier) {
            exportAction->trigger();
            return true;
        }
        const bool forward = key->key() == Qt::Key_Tab && key->modifiers() == Qt::NoModifier;
        const bool backward = (key->key() == Qt::Key_Backtab ||
                               (key->key() == Qt::Key_Tab && key->modifiers() == Qt::ShiftModifier)) &&
                              !(key->modifiers() & ~Qt::ShiftModifier);
        if (forward || backward) {
            auto *other = watched == table ? static_cast<QWidget *>(userAreas) : table;
            if (other->isEnabled() && other->isVisible()) {
                other->setFocus(forward ? Qt::TabFocusReason : Qt::BacktabFocusReason);
                return true;
            }
        }
    }
    if (watched == table->viewport() || watched == userAreas->viewport()) {
        if (event->type() == QEvent::DragEnter || event->type() == QEvent::DragMove) {
            auto *drag = static_cast<QDropEvent *>(event);
            bool imageDrop = false;
            if (!dynamic_cast<const TransferFiles *>(drag->mimeData()))
                for (const auto &url : drag->mimeData()->urls())
                    imageDrop |= url.isLocalFile() && droppedDiskImage(url.toLocalFile());
            if (drag->mimeData()->hasUrls() && (imageDrop || (!busy && !session.isEmpty()))) {
                drag->setDropAction(Qt::CopyAction);
                drag->accept();
                return true;
            }
        }
        if (event->type() == QEvent::Drop) {
            auto *drop = static_cast<QDropEvent *>(event);
            QStringList paths;
            for (const auto &url : drop->mimeData()->urls())
                if (url.isLocalFile()) paths.append(url.toLocalFile());
            if (!dynamic_cast<const TransferFiles *>(drop->mimeData())) {
                QStringList images, imports;
                for (const auto &path : paths) (droppedDiskImage(path) ? images : imports).append(path);
                if (!images.isEmpty()) {
                    drop->setDropAction(Qt::CopyAction); drop->accept();
                    QTimer::singleShot(0, this, [this, images] {
                        for (const auto &path : images) emit imagePicked(path);
                    });
                    paths = imports;
                    if (paths.isEmpty() || busy || session.isEmpty()) return true;
                }
            }
            if (!busy && !session.isEmpty() && !paths.isEmpty()) {
                if (watched == userAreas->viewport()) {
                    if (auto *item = userAreas->itemAt(drop->position().toPoint()))
                        userAreas->setCurrentItem(item);
                }
                drop->setDropAction(Qt::CopyAction);
                drop->accept();
                const auto *local = dynamic_cast<const TransferFiles *>(drop->mimeData());
                auto transfer = std::make_shared<TransferFiles>();
                if (local && drop->modifiers().testFlag(Qt::ShiftModifier)) {
                    transfer->origin = local->origin;
                    transfer->revision = local->revision;
                    transfer->session = local->session;
                    transfer->names = local->names;
                }
                QTimer::singleShot(0, this, [this, paths, transfer] {
                    chooseEdit("import", paths, transfer.get());
                });
                return true;
            }
        }
    }
    return QMainWindow::eventFilter(watched, event);
}
QJsonArray Window::exportEntries(bool wholeArea) const {
    QJsonArray entries;
    if(wholeArea) {
        if(!userAreas->currentItem()) return entries;
        const int area=userAreas->currentItem()->data(Qt::UserRole).toInt();
        for(const auto &value:directoryEntries)
            if(value.toObject()["name"].toString().left(2).toInt()==area) entries.append(value);
    } else {
        for(const auto &row:table->selectionModel()->selectedRows()) {
            const auto name=table->item(row.row(),0)->data(Qt::UserRole).toString();
            for(const auto &value:directoryEntries)
                if(value.toObject()["name"].toString()==name) { entries.append(value); break; }
        }
    }
    return entries;
}
void Window::exportFlat(const QJsonArray &entries, const QString &directory, const QSet<QString> &textFiles) {
    auto staging = std::make_shared<QTemporaryDir>();
    if (!staging->isValid()) return;
    ExportPlan plan;
    plan.directory = staging->path();
    for (const auto &value : entries) {
        const auto entry = value.toObject();
        ExportItem item;
        item.name = entry["name"].toString();
        item.size = entry["size"].toInteger();
        item.destination = staging->filePath(QString::number(plan.items.size()));
        item.text = textFiles.contains(item.name);
        plan.items.append(item);
    }
    connect(this, &Window::completed, this, [this, staging, plan, directory](bool ok) {
        if (!ok) return;
        QStringList report;
        QString applyAll;
        for (const auto &item : plan.items) {
            QFile input(item.destination);
            if (!input.open(QIODevice::ReadOnly)) { report << item.name + " — Read failed"; continue; }
            const auto payload = input.readAll();
            auto name = filenamePolicy.translate(item.name.mid(2));
            if (!FilenamePolicy::validateHostName(name).isEmpty()) {
                report << item.name + " — Invalid destination name";
                continue;
            }
            QString target;
            while (true) {
                const QDir folder(directory);
                target = folder.filePath(name);
                for (const auto &existing : folder.entryList(QDir::AllEntries | QDir::Hidden | QDir::System | QDir::NoDotAndDotDot)) {
                    if (existing.compare(name, Qt::CaseInsensitive) == 0) {
                        target = folder.filePath(existing);
                        break;
                    }
                }
                const QFileInfo info(target);
                if (!info.exists() && !info.isSymLink()) {
                    if (QFile::copy(item.destination, target)) report << item.name + " — Exported";
                    else report << item.name + " — Write failed";
                    break;
                }
                QFile current(target);
                const bool regular = info.isFile() && !info.isSymLink();
                if (regular && info.size() == payload.size() && current.open(QIODevice::ReadOnly)
                    && current.readAll() == payload) {
                    report << item.name + " — Consolidated identical contents";
                    break;
                }
                current.close();
                QString choice = applyAll;
                if (choice.isEmpty()) {
                    QMessageBox prompt(QMessageBox::Warning, "Export conflict", name + " already exists.",
                                       QMessageBox::Cancel, this);
                    auto *overwrite = prompt.addButton("Overwrite", QMessageBox::DestructiveRole);
                    overwrite->setEnabled(regular);
                    auto *skip = prompt.addButton("Skip", QMessageBox::RejectRole);
                    auto *rename = prompt.addButton("Rename", QMessageBox::ActionRole);
                    auto *all = new QCheckBox("Apply to All");
                    prompt.setCheckBox(all);
                    prompt.setDefaultButton(skip);
                    prompt.exec();
                    if (prompt.clickedButton() == overwrite) choice = "overwrite";
                    else if (prompt.clickedButton() == skip) choice = "skip";
                    else if (prompt.clickedButton() == rename) choice = "rename";
                    else choice = "cancel";
                    if (all->isChecked() && (choice == "overwrite" || choice == "skip")) applyAll = choice;
                }
                if (choice == "rename") {
                    bool accepted = false;
                    const auto replacement = QInputDialog::getText(this, "Rename export", "New filename",
                        QLineEdit::Normal, name, &accepted);
                    if (!accepted) choice = "cancel";
                    else if (replacement.compare(name, Qt::CaseInsensitive) == 0 ||
                             !FilenamePolicy::validateHostName(replacement).isEmpty()) {
                        QMessageBox::warning(this, "Invalid export name", "Enter a distinct valid host filename.");
                        continue;
                    } else { name = replacement; continue; }
                }
                if (choice == "cancel") report << item.name + " — Cancelled";
                else if (choice == "skip" || !regular) report << item.name + " — Skipped";
                else {
                    QSaveFile output(target);
                    if (output.open(QIODevice::WriteOnly) && output.write(payload) == payload.size() && output.commit())
                        report << item.name + " — Exported";
                    else report << item.name + " — Write failed";
                }
                break;
            }
            if (report.last().endsWith(" — Cancelled")) break;
        }
        batchReport = report.join('\n');
        status->setText("Flat export finished. See Export report.");
    }, Qt::SingleShotConnection);
    startBatch(plan, false);
}

void Window::chooseBatch(bool wholeArea) {
    if(busy || session.isEmpty() || !userAreas->currentItem()) return;
    const bool allAreas = wholeArea && userAreas->currentRow() == 0;
    const auto entries = allAreas ? directoryEntries : exportEntries(wholeArea);
    if(!wholeArea && entries.isEmpty()) return;
    QString previous=settings->value("exports/directory",QStandardPaths::writableLocation(QStandardPaths::DownloadLocation)).toString();
    if(!QDir(previous).exists()) previous=QDir::homePath();
    const int area = wholeArea && !allAreas ? userAreas->currentItem()->data(Qt::UserRole).toInt() : -1;
    const auto title = allAreas ? QString("Export all user areas") :
        wholeArea ? QString("Export user area %1").arg(area) :
        QString("Export %1 selected file(s)").arg(entries.size());
    QSet<QString> textFiles;
    if (!entries.isEmpty()) {
        QDialog review(this);
        review.setObjectName("batchTextExportReview");
        review.setWindowTitle("Review text conversion");
        auto *layout = new QVBoxLayout(&review);
        layout->addWidget(new QLabel("Check the files to convert to text. Unchecked files keep their original bytes."));
        auto *files = new QListWidget;
        files->setObjectName("batchTextExportFiles");
        for (const auto &value : entries) {
            const auto name = value.toObject()["name"].toString();
            auto *item = new QListWidgetItem(QString("%1 (user %2)").arg(name.mid(2)).arg(name.left(2).toInt()), files);
            item->setData(Qt::UserRole, name);
            item->setCheckState(Qt::Unchecked);
        }
        layout->addWidget(files);
        auto *buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
        connect(buttons, &QDialogButtonBox::accepted, &review, &QDialog::accept);
        connect(buttons, &QDialogButtonBox::rejected, &review, &QDialog::reject);
        layout->addWidget(buttons);
        if (review.exec() != QDialog::Accepted) return;
        for (int row = 0; row < files->count(); ++row) {
            const auto *item = files->item(row);
            if (item->checkState() == Qt::Checked) textFiles.insert(item->data(Qt::UserRole).toString());
        }
    }
    while(true) {
        const auto directory = QFileDialog::getExistingDirectory(this, title, previous);
        if(directory.isEmpty()) return;
        previous=directory;
        if (!wholeArea && userAreas->currentRow() == 0) { exportFlat(entries, directory, textFiles); return; }
        auto plan = planExport(entries, directory, area, filenamePolicy, allAreas);
        if(!plan.error.isEmpty()) { QMessageBox::warning(this,"Cannot export",plan.error);return; }
        bool skip=false;
        if(!plan.conflicts.isEmpty()) {
            QMessageBox dialog(QMessageBox::Warning,"Existing destinations",
                QString("%1 destination name(s) already exist. Nothing will be overwritten.").arg(plan.conflicts.size()),QMessageBox::NoButton,this);
            auto *skipButton=dialog.addButton("Skip existing",QMessageBox::AcceptRole);
            auto *another=dialog.addButton("Choose another destination",QMessageBox::ActionRole);
            dialog.addButton(QMessageBox::Cancel); dialog.exec();
            if(dialog.clickedButton()==another) continue;
            if(dialog.clickedButton()!=skipButton) return;
            skip=true;
        }
        settings->setValue("exports/directory",directory);
        for (auto &item : plan.items) item.text = textFiles.contains(item.name);
        startBatch(plan,skip); return;
    }
}
void Window::exportSelection(const QString &directory,bool skipExisting) {
    if(busy || session.isEmpty()) return;
    const auto entries=exportEntries(false);
    if(entries.isEmpty()) return;
    if (userAreas->currentRow() == 0) { exportFlat(entries, directory); return; }
    startBatch(planExport(entries,directory,-1,filenamePolicy),skipExisting);
}
void Window::exportUserArea(const QString &directory,bool skipExisting) {
    if(busy || session.isEmpty() || !userAreas->currentItem()) return;
    startBatch(planExport(exportEntries(true),directory,userAreas->currentItem()->data(Qt::UserRole).toInt(),filenamePolicy),skipExisting);
}
void Window::startBatch(ExportPlan plan,bool skipExisting) {
    if(!plan.error.isEmpty() || (!skipExisting && !plan.conflicts.isEmpty())) {
        error=plan.error.isEmpty()?"Existing destinations found. Choose Skip existing or another destination; nothing was exported.":plan.error;
        status->setText(error); emit completed(false); return;
    }
    if(!QDir(plan.directory).exists() && !QDir().mkdir(plan.directory)) {
        error="Cannot create the numbered user-area folder."; status->setText(error);emit completed(false);return;
    }
    for (const auto &folder : plan.areaDirectories) {
        if (!QDir(folder).exists() && !QDir().mkdir(folder)) {
            error = "Cannot create the numbered user-area folder.";
            status->setText(error);
            emit completed(false);
            return;
        }
    }
    error.clear();
    batch=plan; batchIndex=0; batchActive=true; batchInFlight=false; batchCancelRequested=false;
    batchReport.clear(); reportButton->setEnabled(false); reportButton->hide();
    for(auto &item:batch.items) if(item.exists) item.outcome="Skipped: destination exists";
    progress->setRange(0,batch.items.size()); progress->setValue(0); progress->show();
    setBusy(true); emit exportProgress(0,batch.items.size());
    QTimer::singleShot(0,this,&Window::nextBatchFile);
}
void Window::nextBatchFile() {
    if(!batchActive || batchInFlight) return;
    if(batchCancelRequested) { finishBatch();return; }
    while(batchIndex<batch.items.size() && batch.items[batchIndex].outcome.startsWith("Skipped")) ++batchIndex;
    progress->setValue(batchIndex);
    if(batchIndex==batch.items.size()) { finishBatch();return; }
    if(session.isEmpty() || process.state()!=QProcess::Running) {
        error="The image session ended; open the image again."; finishBatch();return;
    }
    batchInFlight=true;
    const auto &item=batch.items[batchIndex];
    begin({{"op","export"},{"session",session},{"name",item.name},{"destination",item.destination},{"text",item.text}});
}
void Window::finishBatch() {
    if(!batchActive) return;
    int exported=0,skipped=0,failed=0,cancelled=0,remaining=0;
    QStringList lines;
    for(auto &item:batch.items) {
        if(item.outcome=="Exported") ++exported;
        else if(item.outcome.startsWith("Skipped")) ++skipped;
        else if(item.outcome.startsWith("Failed")) ++failed;
        else if(item.outcome.startsWith("Cancelled")) ++cancelled;
        else { item.outcome="Not attempted"; ++remaining; }
        lines<<item.name.mid(2)+" → "+item.destination+" — "+item.outcome;
    }
    const bool success=!batchCancelRequested && error.isEmpty() && failed==0 && remaining==0;
    const auto summary=QString("%1 exported · %2 skipped · %3 failed · %4 cancelled · %5 not attempted")
        .arg(exported).arg(skipped).arg(failed).arg(cancelled).arg(remaining);
    batchReport=summary+"\nDestination: "+batch.directory+"\n"+
        (batchCancelRequested?"Cancelled. Completed exports were retained.\n":QString())+
        (error.isEmpty()?QString():error+"\n")+lines.join('\n');
    batchActive=false; batchInFlight=false;
    deadline.stop(); cancellationDeadline.stop();setBusy(false);
    progress->setRange(0,qMax(1,int(batch.items.size())));
    progress->setValue(exported+skipped+failed+cancelled);
    reportButton->setEnabled(true); reportButton->show(); status->setText(summary);
    emit completed(success);
    if (closing) std::exchange(closing, {})();
}
void Window::offerReadOnlyConversion() {
    if(readOnlyView.value("kind") == "intact_file_recovery") {
        QMessageBox::information(this,"Read-only recovery","This capture has unavailable or conflicting sectors. Intact files and fully recorded boot tracks can be exported, but this recovery view cannot become a complete editable disk image.");
        return;
    }

    if (busy) return;
    if (sideInspection.isEmpty()) {
        QMessageBox::information(this, "Editable conversion unavailable",
            "Why this image is read-only:\n" +
            (imageNote.isEmpty() || imageNote == "None." ? QString("Workbench opened a private read-only interpretation of the source.") : imageNote) +
            "\n\nWorkbench does not yet provide a verified editable conversion for this type of read-only view. The current conversion path handles specific complete IMD inspection layouts; it does not handle every readable interpretation. This limitation alone does not mean the source is damaged."
            "\n\nThe original is unchanged. You can view and export readable files and inspect the original tracks and sectors."); return;
    }
    const auto token = sideInspection.value("token").toString();
    requestBrokerResult({{"op", "imd_conversion_plan"}, {"inspection", token}},
        [this, token](const QJsonObject &plan, const QString &failure) {
            if (!failure.isEmpty() || !plan["available"].toBool()) {
                QMessageBox::information(this, "Image remains read-only",
                    "The complete original image is unchanged.\n\n" + (failure.isEmpty() ? plan["reason"].toString() : failure) +
                    "\n\nYou can continue viewing and exporting verified CP/M files, or examine the complete original in Physical Disk Inspector.");
                return;
            }
            if (QMessageBox::question(this, "Convert complete image",
                plan["notice"].toString() + "\n\nCreate a new editable double-sided RAW image?",
                QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes) return;
            const auto destination = QFileDialog::getSaveFileName(this, "Save complete editable copy",
                QFileInfo(sideOriginal).absolutePath() + "/" + QFileInfo(sideOriginal).completeBaseName() + "-editable.raw",
                "RAW disk images (*.raw)", nullptr, QFileDialog::DontConfirmOverwrite);
            if (destination.isEmpty()) return;
            requestBrokerResult({{"op", "imd_convert"}, {"inspection", token}, {"plan", plan["plan"]},
                                 {"approved", true}, {"destination", destination}},
                [this, destination](const QJsonObject &, const QString &error) {
                    if (!error.isEmpty()) { QMessageBox::warning(this, "Cannot convert image", error); return; }
                    emit imagePicked(destination);
                });
        });
}

void Window::showImageInformation() {
    if(busy || session.isEmpty()) return;
    int populated=0;
    for(int area=1;area<userAreas->count();++area)
        if(userAreas->item(area)->data(Qt::UserRole+1).toInt()>0) ++populated;
    const auto note = imageNote == "None." ? "Read-only normalization: None." : imageNote;
    auto details=QString("Source image: %1\nImage layout: %2\nFormat identifier: %3\nContainer: %4\nFiles: %5\nPopulated user areas: %6 of %9\n\nSnapshot SHA-256: %7\n%8\n\nEdits affect a private copy until you save.\nThe selected definition is an interpretation of the source image.\nExport retains CP/M record padding.")
        .arg(image,formats->text(),format,container).arg(directoryEntries.size()).arg(populated).arg(snapshotHash,note).arg(userAreas->count()-1);
    if (!sideOriginal.isEmpty()) {
        details = QString("Source image: %1\nContainer: IMD\nOriginal image SHA-256: %2\n\nThis complete image is read-only. Workbench displays verified CP/M files through a private read-only view. The image has differing track layouts or recorded addresses; it cannot safely be edited in place. Every original track remains preserved and is available in Physical Disk Inspector.\n\nImage layout for file browsing: %3\nFiles: %4\nFile-browsing view SHA-256: %5\n\nFiles can be viewed and exported. To make changes, use Convert to Editable Image. Workbench offers a new double-sided image only if it can verify that the complete filesystem and every recorded sector payload are preserved. If that cannot be verified, the image remains read-only.\n\nExport retains CP/M record padding.")
            .arg(sideOriginal, sideFingerprint, format).arg(directoryEntries.size()).arg(snapshotHash);
    }
    const bool recovery=readOnlyView.value("kind") == "intact_file_recovery";
    if (!sideOriginal.isEmpty() && sideInspection.isEmpty() && !recovery)
        details=QString("Source image: %1\nContainer: %2\nFormat interpretation: %3\n\nWhy read-only:\n%4\n\nThe original is unchanged. Workbench can view and export files through this private interpretation, but no verified editable conversion is implemented for this view. This does not by itself indicate damage. File → Convert to Editable Image explains the current limitation.\n\nFile-browsing snapshot SHA-256: %5")
            .arg(sideOriginal,container,format,imageNote,snapshotHash);
    if(recovery)details=QString("Source image: %1\nFormat interpretation: %2\nOriginal SHA-256: %3\n\n%4\n\nThis is not a complete disk image. Only files whose recorded bytes are complete are listed. File export preserves CP/M record padding. Export system tracks is available only when every reserved byte is recorded. Editing, disk-image saving and interpretation of the temporary recovery view are blocked. Inspect the original capture for unavailable or conflicting sectors.")
        .arg(sideOriginal,format,snapshotHash,imageNote);
    const auto findings = FormatDiagnostics::viewDetails(readOnlyView);
    if (!findings.isEmpty()) details += "\n\n" + findings;
    QDialog dialog(this);dialog.setWindowTitle("Image information");dialog.resize(700,420);
    auto *layout=new QVBoxLayout(&dialog);
    auto *text=new QTextEdit;text->setObjectName("imageInformationText");text->setReadOnly(true);
    text->setPlainText(details+(exportDiagnostics.isEmpty()?QString():"\n\n"+exportDiagnostics));layout->addWidget(text);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    if (!sideOriginal.isEmpty() && !sideInspection.isEmpty() && !recovery) {
        auto *conversion = buttons->addButton("Check Editable Conversion…", QDialogButtonBox::ActionRole);
        conversion->setObjectName("checkEditableConversion");
        connect(conversion, &QPushButton::clicked, &dialog, [this, &dialog] { dialog.accept(); QTimer::singleShot(0, this, &Window::offerReadOnlyConversion); });
    }
    layout->addWidget(buttons);
    if (container == "imd") {
        if (!imdTimestamp.isEmpty()) text->append("\nIMD header timestamp: " + imdTimestamp);
        text->append("\nIMD comment:\n" + imdComment.toHtmlEscaped());
        text->moveCursor(QTextCursor::Start);
    }
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    dialog.exec();
}

void Window::bindWorkbenchAction(const char *icon, QAction *action) {
    const QString key = QString::fromLatin1(icon);
    auto *button = findChild<QPushButton *>(QString("workbench-%1").arg(icon));
    if (auto *old = workbenchBindings.value(key).data()) {
        disconnect(old, nullptr, button, nullptr);
        disconnect(button, nullptr, old, nullptr);
    }
    workbenchBindings[key] = action;
    button->setEnabled(action->isEnabled());
    connect(action, &QAction::changed, button, [button, action] {
        button->setEnabled(action->isEnabled());
    });
    connect(button, &QPushButton::clicked, action, &QAction::trigger);
}

void Window::showDiskAnalysis() {
    if (busy || session.isEmpty()) return;
    auto *dialog = new QDialog(this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle("Disk Analysis");
    dialog->resize(580, 420);
    auto *layout = new QVBoxLayout(dialog);
    auto *search = new QLineEdit(dialog);
    search->setPlaceholderText("Search format candidates");
    layout->addWidget(search);
    auto *results = new QListWidget(dialog);
    results->setObjectName("diskAnalysisCandidates");
    layout->addWidget(results);
    auto *summary = new QLabel("Checking the working RAW image…", dialog);
    summary->setWordWrap(true);
    layout->addWidget(summary);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, dialog);
    auto *review = buttons->addButton("Review Candidate…", QDialogButtonBox::ActionRole);
    review->setEnabled(false);
    connect(results, &QListWidget::currentItemChanged, review, [review](const QListWidgetItem *item) {
        review->setEnabled(item && !item->isHidden() && !item->data(Qt::UserRole).toString().isEmpty());
    });
    connect(review, &QPushButton::clicked, dialog, [this, results, dialog] {
        if (const auto *item = results->currentItem()) {
            const auto draft = item->data(Qt::UserRole).toString();
            if (!draft.isEmpty() && showDiskFormatEditor({}, draft, workspaceManaged)) dialog->close();
        }
    });
    layout->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::close);
    connect(search, &QLineEdit::textChanged, results, [results, review](const QString &query) {
        for (int i = 0; i < results->count(); ++i)
            results->item(i)->setHidden(!results->item(i)->text().contains(query, Qt::CaseInsensitive));
        if (const auto *item = results->currentItem())
            review->setEnabled(!item->isHidden() && !item->data(Qt::UserRole).toString().isEmpty());
    });
    registerWorkbenchDialog(dialog);
    dialog->show();
    requestBrokerResult({{"op", "inspect"}, {"session", session}},
                        [guard = QPointer(dialog), search, results, summary](const QJsonObject &result, const QString &error) {
        if (!guard) return;
        if (!error.isEmpty()) { summary->setText(error); return; }
        const auto candidates = result["candidates"].toArray();
        const auto proposals = result["proposed"].toArray();
        for (const auto &entry : candidates.isEmpty() ? proposals : candidates) {
            const auto candidate = entry.toObject();
            const auto label = candidate["id"].toString() + " — " + candidate["evidence"].toString();
            auto *item = new QListWidgetItem(label, results);
            item->setData(Qt::UserRole, candidate["definition"].toString());
            item->setHidden(!label.contains(search->text(), Qt::CaseInsensitive));
        }
        if (!candidates.isEmpty()) {
            summary->setText(QString("%1 plausible definitions for the working RAW image.").arg(candidates.size()));
        } else if (!proposals.isEmpty()) {
            summary->setText(QString("%1 possible definitions (%2 shown). Review drafts before use.")
                             .arg(result["proposal_matches"].toInt()).arg(proposals.size()));
            results->setCurrentRow(0);
        } else {
            summary->setText(QString("No plausible definitions found for the working RAW image. %1")
                             .arg(result["proposal_note"].toString()).trimmed());
        }
    });
}

void Window::showFilesystemInspector(int slot, QString revision, int allocationBlock) {
    if (busy || session.isEmpty()) return;
    const auto inspectedSession = session;
    QString selectedFile;
    const auto selected = table->selectionModel()->selectedRows();
    if (selected.size() == 1) selectedFile = table->item(selected.first().row(), 0)->data(Qt::UserRole).toString();
    auto *dialog = new FilesystemInspector([this, inspectedSession](QJsonObject fields, auto reply) {
        if (session != inspectedSession) {
            reply({}, "The image session changed. Reopen the inspector.");
            return;
        }
        if (fields["op"] != "filesystem_check") fields["op"] = "filesystem_structure";
        fields["session"] = inspectedSession;
        requestBrokerResult(std::move(fields), std::move(reply));
    }, QFileInfo(image).fileName(), this, slot, std::move(revision), allocationBlock,
        [this, inspectedSession](int block, QString token) {
            if (session != inspectedSession) {
                QMessageBox::warning(this, "Physical Disk Inspector", "The image session changed. Reopen the inspector.");
                return;
            }
            showPhysicalDiskInspector(block, std::move(token));
        }, selectedFile);
    registerWorkbenchDialog(dialog);
    dialog->show();
}

void Window::showFilesystemCheck() {
    if (busy) return;
    const auto checkedSession = session;
    auto *dialog = new FilesystemCheckDialog(
        checkedSession.isEmpty() ? QString() : QFileInfo(image).fileName(), format,
        [this, checkedSession](QJsonObject fields, auto reply) {
            if (fields["op"].toString() == "catalogue") fields["path"] = cataloguePath;
            else if (!fields.contains("image")) {
                if (session.isEmpty() || session != checkedSession) {
                    reply({}, "The image session changed. Reopen the check.");
                    return;
                }
                fields["session"] = checkedSession;
            }
            if (fields["op"] == "edit") {
                if (busy) { reply({}, "Wait for the current image operation to finish."); return; }
                connect(this, &Window::completed, this, [this, reply = std::move(reply)](bool ok) {
                    reply({}, ok ? QString() : status->text());
                }, Qt::SingleShotConnection);
                begin(std::move(fields));
            } else {
                requestBrokerResult(std::move(fields), std::move(reply));
            }
        },
        [this, checkedSession](int slot, QString revision) {
            if (session != checkedSession) return;
            showFilesystemInspector(slot, std::move(revision));
        },
        [this, checkedSession](int block, QString revision) {
            if (session != checkedSession) return;
            showFilesystemInspector(-1, std::move(revision), block);
        }, this, repairReferences ? repairReferences() : QList<ImageComparison::Source>{});
    registerWorkbenchDialog(dialog);
    dialog->show();
}

void Window::showDiskHex(QJsonObject request, const QString &title, QWidget *parent) {
    if (busy || session.isEmpty()) return;
    request["op"] = "inspect_bytes";
    request["session"] = session;
    auto *dialog = new QDialog(parent);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowModality(Qt::ApplicationModal);
    dialog->setWindowTitle(title);
    dialog->setObjectName("diskHexViewer");
    dialog->resize(740, 460);
    auto *layout = new QVBoxLayout(dialog);
    auto *range = new QLabel("Reading working image…", dialog);
    layout->addWidget(range);
    auto *viewer = new QPlainTextEdit(dialog);
    viewer->setReadOnly(true);
    viewer->setLineWrapMode(QPlainTextEdit::NoWrap);
    viewer->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    layout->addWidget(viewer, 1);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, dialog);
    auto *previous = buttons->addButton("Previous Page", QDialogButtonBox::ActionRole);
    auto *next = buttons->addButton("Next Page", QDialogButtonBox::ActionRole);
    layout->addWidget(buttons);
    const auto load = [this, request, guard = QPointer<QDialog>(dialog), range, viewer, previous, next](int offset) {
        if (busy || session != request["session"].toString()) return;
        previous->setEnabled(false);
        next->setEnabled(false);
        auto pageRequest = request;
        pageRequest["offset"] = offset;
        requestBrokerResult(std::move(pageRequest), [guard, range, viewer, previous, next]
                            (const QJsonObject &result, const QString &failure) {
            if (!guard) return;
            if (!failure.isEmpty()) {
                range->setText(failure);
                viewer->clear();
                return;
            }
            const int offset = result["offset"].toInt();
            const int size = result["size"].toInt();
            const auto bytes = QByteArray::fromHex(result["bytes"].toString().toLatin1());
            QStringList rows;
            for (qsizetype index = 0; index < bytes.size(); index += 16)
                rows.append(hexRow(bytes, index, 16, offset));
            viewer->setPlainText(rows.join('\n'));
            range->setText(QString("Working RAW image · Bytes %1–%2 of %3 · RAW offset %4")
                           .arg(offset + 1).arg(offset + bytes.size()).arg(size).arg(result["image_offset"].toInt()));
            viewer->setProperty("pageOffset", offset);
            previous->setEnabled(offset > 0);
            next->setEnabled(offset + bytes.size() < size);
        });
    };
    connect(previous, &QPushButton::clicked, dialog, [load, viewer] { load(viewer->property("pageOffset").toInt() - 4096); });
    connect(next, &QPushButton::clicked, dialog, [load, viewer] { load(viewer->property("pageOffset").toInt() + 4096); });
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
    dialog->show();
    load(0);
}

void Window::showImageDiskInspection(const QJsonObject &inspection, const QString &fingerprint) {
    const auto token = inspection["token"].toString();
    const auto tracks = inspection["tracks"].toArray();
    inspectionStatus = "Read-only IMD inspection · No editable working image created.";
    status->setText(inspectionStatus);
    updateOpeningNotice();
    auto *dialog = new QDialog(this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowModality(Qt::ApplicationModal);
    dialog->setObjectName("imageDiskInspection");
    dialog->setWindowTitle("Read-only ImageDisk Inspection — " + inspection["name"].toString());
    dialog->resize(950, 720);
    auto *layout = new QVBoxLayout(dialog);
    if (session.isEmpty()) {
        setWindowTitle(workbenchWindowTitle() + " — " + inspection["name"].toString());
        emit imageOpened(requestedImage);
    }
    const auto originalPath = sideOriginal.isEmpty() ? requestedImage : sideOriginal;
    const auto availableSides = inspection["exportable_heads"].toArray();
    const bool firstSideOnly = availableSides.size() == 1 && availableSides.first().toObject()["head"].toInt(-1) == 0;
    bool mixedLayout = false;
    QSet<int> physicalHeads;
    for (const auto &track : tracks) physicalHeads.insert(track.toObject()["head"].toInt());
    for (const auto &reason : inspection["reasons"].toArray())
        mixedLayout |= reason.toString().startsWith("Mixed sector sizes");
    const auto explanationText = availableSides.isEmpty()
        ? QString("Workbench cannot safely open this image as a CP/M disk because of its recorded layout or sector data. You can examine the track and sector details below. The original image stays unchanged.")
        : firstSideOnly && mixedLayout && physicalHeads.size() == 2
        ? QString("The two sides use different disk layouts. Workbench will open the first side separately so you can browse its CP/M files. The original image stays unchanged.")
        : QString("This image's recorded layout cannot be opened as one CP/M disk. Workbench can open a supported side separately to look for its files. The original image stays unchanged.");
    const auto issue = inspection["first_sector_issue"].toString();
    auto *openingHelp = new QLabel(issue.isEmpty() ? explanationText : issue + " " + explanationText, dialog);
    openingHelp->setTextFormat(Qt::PlainText);
    openingHelp->setObjectName("imageDiskOpeningHelp"); openingHelp->setWordWrap(true); layout->addWidget(openingHelp);
    auto *details = new QGroupBox("Track and sector details", dialog);
    details->setObjectName("imageDiskDetails");
    auto *detailLayout = new QVBoxLayout(details); layout->addWidget(details, 1);
    QStringList reasons;
    for (const auto &value : inspection["reasons"].toArray()) reasons.append(value.toString());
    auto *notice = new QLabel(QString("%1\n%2\n%3 tracks · %4 sectors\n%5\nSHA-256: %6")
        .arg(inspection["name"].toString(), inspectionStatus).arg(tracks.size())
        .arg(inspection["sector_count"].toInt()).arg(reasons.join('\n'), fingerprint), dialog);
    notice->setTextFormat(Qt::PlainText); notice->setWordWrap(true);
    notice->setTextInteractionFlags(Qt::TextSelectableByMouse); detailLayout->addWidget(notice);
    auto *picker = new QComboBox(dialog); picker->setObjectName("imageDiskTrack");
    for (const auto &value : tracks) {
        const auto t = value.toObject();
        picker->addItem(QString("Cylinder %1, head %2 · %3 sectors × %4 bytes · %5%6")
            .arg(t["cylinder"].toInt()).arg(t["head"].toInt()).arg(t["sector_count"].toInt())
            .arg(t["size"].toInt()).arg(t["mode"].toInt() < 3 ? "FM" : "MFM")
            .arg(t["cylinder_map"].toBool() || t["head_map"].toBool() ? " · recorded address map" : ""));
    }
    detailLayout->addWidget(picker);
    auto *sectors = new QTableWidget(0, 5, dialog); sectors->setObjectName("imageDiskSectors");
    sectors->setHorizontalHeaderLabels({"Scan order", "Sector ID", "Recorded cylinder/head", "Size (bytes)", "Status"});
    sectors->setEditTriggers(QAbstractItemView::NoEditTriggers);
    sectors->setSelectionBehavior(QAbstractItemView::SelectRows);
    sectors->setSelectionMode(QAbstractItemView::SingleSelection); sectors->verticalHeader()->hide();
    sectors->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    sectors->horizontalHeader()->setSectionResizeMode(4, QHeaderView::Stretch); detailLayout->addWidget(sectors, 1);
    auto *hex = new QPlainTextEdit(dialog); hex->setObjectName("imageDiskHex"); hex->setReadOnly(true);
    hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont)); detailLayout->addWidget(hex, 1);
    connect(sectors, &QTableWidget::itemSelectionChanged, dialog, [this, dialog, sectors, picker, hex, token] {
        const int row = sectors->currentRow(); if (row < 0 || busy) return;
        picker->setEnabled(false); sectors->setEnabled(false);
        requestBrokerResult({{"op", "imd_inspection_sector"}, {"inspection", token},
                             {"track", picker->currentIndex()}, {"sector", row}},
            [guard = QPointer<QDialog>(dialog), hex, picker, sectors](const QJsonObject &result, const QString &error) {
                if (!guard) return;
                picker->setEnabled(true); sectors->setEnabled(true);
                if (!error.isEmpty()) { hex->setPlainText(error); return; }
                const auto bytes = QByteArray::fromHex(result["bytes"].toString().toLatin1());
                QStringList rows;
                for (int offset = 0; offset < bytes.size(); offset += 16) rows.append(hexRow(bytes, offset, 16, 0));
                hex->setPlainText(bytes.isEmpty() ? "No payload was recorded. No replacement bytes are supplied." : rows.join('\n'));
            });
    });
    auto load = [this, dialog, picker, sectors, hex, token](int index) {
        if (index < 0) return;
        picker->setEnabled(false); sectors->setRowCount(0); hex->clear();
        requestBrokerResult({{"op", "imd_inspection_track"}, {"inspection", token}, {"track", index}},
            [guard = QPointer<QDialog>(dialog), picker, sectors](const QJsonObject &result, const QString &error) {
                if (!guard) return;
                picker->setEnabled(true);
                if (!error.isEmpty()) return;
                const auto rows = result["sectors"].toArray(); sectors->setRowCount(rows.size());
                for (int i = 0; i < rows.size(); ++i) {
                    const auto s = rows[i].toObject();
                    const QStringList values{QString::number(i + 1), QString::number(s["id"].toInt()),
                        QString("%1/%2").arg(s["cylinder"].toInt()).arg(s["head"].toInt()),
                        QString::number(s["size"].toInt()), s["status"].toString()};
                    for (int c = 0; c < values.size(); ++c) sectors->setItem(i, c, new QTableWidgetItem(values[c]));
                }
                if (!rows.isEmpty()) sectors->selectRow(0);
            });
    };
    connect(picker, &QComboBox::currentIndexChanged, dialog, load);
    auto *heads = new QComboBox(dialog); heads->setObjectName("imageDiskExportHead");
    for (const auto &value : inspection["exportable_heads"].toArray()) {
        const auto h = value.toObject();
        heads->addItem(QString("Side %1 · %2 cylinders · %3 × %4 bytes")
            .arg(h["head"].toInt()).arg(h["cylinders"].toInt())
            .arg(h["sectors_per_track"].toInt()).arg(h["size"].toInt()), h["head"].toInt());
    }
    layout->insertWidget(1, heads);
    if (firstSideOnly) heads->setItemText(0, "First side (side 0)");
    auto *browseButton = new QPushButton("Browse files on selected side…", dialog);
    browseButton->setObjectName("imageDiskBrowseSide"); browseButton->setProperty("sideAvailable", heads->count() > 0); browseButton->setEnabled(heads->count() > 0);
    auto labelBrowse = [heads, browseButton] {
        browseButton->setText(heads->count() ? "Open CP/M files…" : "No supported side available for file browsing");
    };
    connect(heads, &QComboBox::currentIndexChanged, dialog, labelBrowse); labelBrowse();
    layout->insertWidget(2, browseButton);
    auto *explanation = new QLabel(heads->count() ? "Open CP/M files uses a private temporary copy for read-only browsing. There is no disk copy to save first. You may be asked to choose the disk format. Files can be copied out intact. For editing, use File → Convert to Editable Image. A new double-sided image is offered only after verifying the complete filesystem across both sides. Otherwise the original remains read-only." : "No verified CP/M filesystem is available for file browsing. Track and sector inspection remains available below. The original image is unchanged.", dialog);
    explanation->setWordWrap(true); layout->insertWidget(3, explanation);
    connect(browseButton, &QPushButton::clicked, dialog, [this, dialog, heads, browseButton, token, originalPath] {
        if (busy) return;
        auto temporary = std::make_shared<QTemporaryDir>();
        if (!temporary->isValid()) { QMessageBox::warning(dialog, "Cannot browse side", "Cannot prepare a private temporary copy."); return; }
        const auto destination = temporary->filePath("side.raw");
        const int head = heads->currentData().toInt();
        browseButton->setEnabled(false);
        requestBrokerResult({{"op", "imd_prepare_view"}, {"inspection", token}, {"head", head}, {"destination", destination}},
            [this, guard = QPointer<QDialog>(dialog), browseButton, temporary, destination, originalPath, head](const QJsonObject &, const QString &error) {
                if (!guard) return;
                browseButton->setEnabled(true);
                if (!error.isEmpty()) { QMessageBox::warning(guard, "Cannot browse side", error); return; }
                if (workspaceManaged) emit imageDiskSidePicked(destination, originalPath, head);
                else browseImageDiskSide(destination, originalPath, head);
            });
    });
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, dialog); layout->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
    connect(dialog, &QDialog::finished, this, [this] { if (session.isEmpty()) { status->setText(inspectionStatus); emit completed(true); } else updateSelectionStatus(); });
    registerWorkbenchDialog(dialog); dialog->show(); load(0);
}

void Window::showTeleDiskInspection(const QJsonObject &inspection, const QString &fingerprint) {
    const auto token = inspection["token"].toString();
    const auto tracks = inspection["tracks"].toArray();
    inspectionStatus = QString("Read-only TD0 inspection · %1 affected sectors · No editable working image created.")
                           .arg(inspection["affected"].toInt());
    status->setText(inspectionStatus);
    updateOpeningNotice();
    auto *dialog = new QDialog(this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowModality(Qt::ApplicationModal);
    dialog->setObjectName("teleDiskInspection");
    dialog->setWindowTitle("Read-only TeleDisk Inspection — " + inspection["name"].toString());
    dialog->resize(1000, 740);
    auto *layout = new QVBoxLayout(dialog);
    auto *notice = new QLabel(QString("%1\n%2\n%3 sectors recorded. The original archive is unchanged. "
        "Recorded errors describe the original capture; archive checksums check the stored payload. "
        "Hex bytes from affected sectors may be unreliable. Missing payloads are never filled in.\nSHA-256: %4")
        .arg(inspection["name"].toString(), inspectionStatus)
        .arg(inspection["sector_count"].toInt()).arg(fingerprint), dialog);
    notice->setObjectName("teleDiskInspectionNotice");
    notice->setTextFormat(Qt::PlainText);
    notice->setWordWrap(true);
    notice->setTextInteractionFlags(Qt::TextSelectableByMouse);
    layout->addWidget(notice);
    auto *picker = new QComboBox(dialog);
    picker->setObjectName("teleDiskTrack");
    for (const auto &value : tracks) {
        const auto track = value.toObject();
        picker->addItem(QString("Cylinder %1, head %2 · %3 sectors · %4 affected%5")
            .arg(track["cylinder"].toInt()).arg(track["head"].toInt())
            .arg(track["sector_count"].toInt()).arg(track["affected"].toInt())
            .arg(track["findings"].toArray().isEmpty() ? QString() : " · No sectors recorded"));
    }
    layout->addWidget(picker);
    auto *sectors = new QTableWidget(0, 5, dialog);
    sectors->setObjectName("teleDiskSectors");
    sectors->setHorizontalHeaderLabels({"Scan order", "Recorded ID", "Size (bytes)", "Archive checksum", "Recorded findings"});
    sectors->setEditTriggers(QAbstractItemView::NoEditTriggers);
    sectors->setSelectionBehavior(QAbstractItemView::SelectRows);
    sectors->setSelectionMode(QAbstractItemView::SingleSelection);
    sectors->verticalHeader()->hide();
    sectors->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    sectors->horizontalHeader()->setSectionResizeMode(4, QHeaderView::Stretch);
    sectors->setWordWrap(true);
    layout->addWidget(sectors, 2);
    auto *finding = new QLabel("Select a sector to inspect its recorded bytes.", dialog);
    finding->setObjectName("teleDiskFinding");
    finding->setWordWrap(true);
    finding->setTextFormat(Qt::PlainText);
    finding->setTextInteractionFlags(Qt::TextSelectableByMouse);
    layout->addWidget(finding);
    auto *hex = new QPlainTextEdit(dialog);
    hex->setObjectName("teleDiskHex");
    hex->setReadOnly(true);
    hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    layout->addWidget(hex, 2);
    connect(sectors, &QTableWidget::itemSelectionChanged, dialog,
            [this, dialog, sectors, picker, finding, hex, token] {
        const auto rows = sectors->selectionModel()->selectedRows();
        if (rows.size() != 1 || busy) return;
        const int index = sectors->item(rows.first().row(), 0)->data(Qt::UserRole).toInt();
        sectors->setEnabled(false);
        picker->setEnabled(false);
        hex->clear();
        requestBrokerResult({{"op", "td0_inspection_sector"}, {"inspection", token}, {"index", index}},
            [guard = QPointer<QDialog>(dialog), sectors, picker, finding, hex]
            (const QJsonObject &result, const QString &error) {
                if (!guard) return;
                sectors->setEnabled(true);
                picker->setEnabled(true);
                if (!error.isEmpty()) { finding->setText(error); return; }
                const auto row = result["sector"].toObject();
                finding->setText(QString("Read-only · %1 · Flags 0x%2 · %3 of %4 bytes recorded")
                    .arg(row["status"].toString()).arg(row["flags"].toInt(), 2, 16, QChar('0'))
                    .arg(row["payload_bytes"].toInt()).arg(row["size"].toInt()));
                const auto bytes = QByteArray::fromHex(result["bytes"].toString().toLatin1());
                if (bytes.isEmpty()) { hex->setPlainText("No payload was recorded for this sector. No replacement bytes are supplied."); return; }
                QStringList lines;
                for (int offset = 0; offset < bytes.size(); offset += 16)
                    lines.append(hexRow(bytes, offset, 16, 0));
                hex->setPlainText(lines.join('\n'));
            });
    });
    auto load = [this, dialog, sectors, picker, finding, hex, tracks, token](int index) {
        if (index < 0 || index >= tracks.size()) return;
        picker->setEnabled(false);
        sectors->setRowCount(0);
        hex->clear();
        finding->setText("Reading recorded sector findings…");
        const auto track = tracks[index].toObject();
        requestBrokerResult({{"op", "td0_inspection_track"}, {"inspection", token},
                             {"track", QJsonArray{track["cylinder"], track["head"]}}},
            [guard = QPointer<QDialog>(dialog), sectors, picker, finding]
            (const QJsonObject &result, const QString &error) {
                if (!guard) return;
                picker->setEnabled(true);
                if (!error.isEmpty()) { finding->setText(error); return; }
                const auto rows = result["sectors"].toArray();
                sectors->setRowCount(rows.size());
                int firstAffected = -1;
                for (int i = 0; i < rows.size(); ++i) {
                    const auto row = rows[i].toObject();
                    const QStringList values{QString::number(row["order"].toInt()),
                        QString::number(row["id"].toInt()), QString::number(row["size"].toInt()),
                        row["archive_checksum"].toString(), row["status"].toString()};
                    for (int c = 0; c < values.size(); ++c) {
                        auto *item = new QTableWidgetItem(values[c]);
                        item->setToolTip(values[c]);
                        if (c == 0) item->setData(Qt::UserRole, row["index"].toInt());
                        sectors->setItem(i, c, item);
                    }
                    if (firstAffected < 0 && !row["reasons"].toArray().isEmpty()) firstAffected = i;
                }
                sectors->resizeRowsToContents();
                finding->setText("Select a sector to inspect its recorded bytes.");
                if (!rows.isEmpty()) sectors->selectRow(firstAffected < 0 ? 0 : firstAffected);
                else finding->setText("No sectors were recorded on this track. There are no bytes to display.");
            });
    };
    connect(picker, &QComboBox::currentIndexChanged, dialog, load);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, dialog);
    layout->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
    connect(dialog, &QDialog::finished, this, [this] {
        status->setText(inspectionStatus);
        emit completed(true);
    });
    registerWorkbenchDialog(dialog);
    dialog->show();
    load(0);
}

void Window::retainPhysicalImage() {
    image=physicalPath;container=physicalContainer;format.clear();snapshotHash=physicalHash;
    source->setText(QFileInfo(image).fileName()+" · physical inspection only");source->setToolTip(image);
    setWindowTitle(workbenchWindowTitle()+" — "+QFileInfo(image).fileName()+" (physical inspection)");
    formats->setText("Interpret using…");setProperty("physicalInspectionOnly",true);setProperty("imagePath",image);
    status->setText("No filesystem interpretation selected. Original bytes are available in Physical Disk Inspector; choose Interpret using… to try a definition.");
    setBusy(false);emit imageOpened(image);
}
void Window::showOriginalBytes() {
    auto *dialog=new QDialog(this);dialog->setAttribute(Qt::WA_DeleteOnClose);dialog->setObjectName("originalByteInspector");dialog->setWindowTitle("Original image bytes — "+QFileInfo(physicalPath).fileName());dialog->resize(900,650);
    auto *layout=new QVBoxLayout(dialog);auto *notice=new QLabel("Read-only original container bytes. No physical sector geometry is inferred from this byte view. Use Interpret using… to trial a filesystem definition.");notice->setWordWrap(true);layout->addWidget(notice);
    auto *text=new QPlainTextEdit;text->setObjectName("originalSourceBytes");text->setReadOnly(true);text->setLineWrapMode(QPlainTextEdit::NoWrap);text->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));layout->addWidget(text,1);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);auto *previous=buttons->addButton("Previous page",QDialogButtonBox::ActionRole);auto *next=buttons->addButton("Next page",QDialogButtonBox::ActionRole);layout->addWidget(buttons);connect(buttons,&QDialogButtonBox::rejected,dialog,&QDialog::close);
    const auto path=physicalPath,fingerprint=physicalHash;
    const auto load=[this,guard=QPointer<QDialog>(dialog),text,notice,previous,next,path,fingerprint](int offset){
        previous->setEnabled(false);next->setEnabled(false);
        requestBrokerResult({{"op","source_bytes"},{"image",path},{"source_sha256",fingerprint},{"offset",offset}},[guard,text,notice,previous,next](QJsonObject result,QString error){
            if(!guard)return;if(!error.isEmpty()){notice->setText(error);text->clear();return;}
            const int offset=result["offset"].toInt(),size=result["size"].toInt();const auto data=QByteArray::fromHex(result["bytes"].toString().toLatin1());QStringList lines;
            for(int row=0;row<data.size();row+=16){QString hex,ascii;for(int col=0;col<16;++col){if(row+col<data.size()){const auto c=static_cast<unsigned char>(data[row+col]);hex+=QString("%1 ").arg(c,2,16,QLatin1Char('0'));ascii+=c>=32&&c<127?QChar(c):QLatin1Char('.');}else hex+="   ";}lines<<QString("%1  %2 |%3|").arg(offset+row,8,16,QLatin1Char('0')).arg(hex,ascii);}
            text->setPlainText(lines.join('\n'));guard->setProperty("byteOffset",offset);previous->setEnabled(offset>0);next->setEnabled(offset+data.size()<size);
        });
    };
    connect(previous,&QPushButton::clicked,dialog,[dialog,load]{load(qMax(0,dialog->property("byteOffset").toInt()-4096));});connect(next,&QPushButton::clicked,dialog,[dialog,load]{load(dialog->property("byteOffset").toInt()+4096);});registerWorkbenchDialog(dialog);dialog->show();load(0);
}
void Window::showPhysicalDiskInspector(int block, QString revision) {
    if (busy) return;
    if (block < 0 && session.isEmpty() && image == physicalPath && !physicalPath.isEmpty()
            && !hasCaptureInspector(physicalContainer)) { showOriginalBytes(); return; }
    if (block < 0 && (!sideInspection.isEmpty() || (session.isEmpty() && image==physicalPath && !physicalPath.isEmpty()))) {
        const auto original=sideOriginal.isEmpty()?(requestedImage.isEmpty()?image:requestedImage):sideOriginal;
        const QJsonObject base{{"op","capture_inspector"},{"image",session.isEmpty() && !physicalPath.isEmpty()?physicalPath:original},{"source_sha256",session.isEmpty() && !physicalPath.isEmpty()?physicalHash:sideFingerprint}};
        requestBrokerResult(base,[this,base](QJsonObject result,QString error){
            if(!error.isEmpty()){QMessageBox::warning(this,"Physical Disk Inspector",error);return;}
            auto fetch=[this,base](QJsonObject fields,PhysicalDiskInspector::Reply reply){
                for(auto it=base.begin();it!=base.end();++it)fields[it.key()]=it.value();
                auto *ready=new QTimer(this);ready->setInterval(15);connect(ready,&QTimer::timeout,this,[this,ready,fields=std::move(fields),reply=std::move(reply)]() mutable {if(busy)return;ready->stop();ready->deleteLater();requestBrokerResult(std::move(fields),std::move(reply));});ready->start();
            };
            auto *dialog=new PhysicalDiskInspector(result,fetch,{},this);
            if (result.contains("jv3_summary") || result.contains("dmk_summary")) {
                auto *buttons = dialog->findChild<QDialogButtonBox *>();
                auto *originalBytes = buttons->addButton("Original bytes…", QDialogButtonBox::ActionRole);
                connect(originalBytes, &QPushButton::clicked, dialog, [this, dialog] {
                    dialog->close();
                    showOriginalBytes();
                });
            }
            registerWorkbenchDialog(dialog);dialog->show();
        });return;
    }
    if (session.isEmpty()) return;
    const auto inspectedSession = session;
    QJsonObject request{{"op", "source_metadata"}, {"session", inspectedSession}, {"include_raw", true}};
    if (block >= 0) {
        request["block"] = block;
        request["revision"] = revision;
    }
    requestBrokerResult(std::move(request),
                        [this, inspectedSession](const QJsonObject &result, const QString &failure) {
        if (session != inspectedSession || !isVisible()) return;
        if (!failure.isEmpty()) {
            QMessageBox::warning(this, "Physical Disk Inspector", failure);
            return;
        }

        auto *dialog = new PhysicalDiskInspector(result,
            [this, inspectedSession](QJsonObject fields, PhysicalDiskInspector::Reply reply) {
                if(session!=inspectedSession){reply({},"The image session changed. Reopen the inspector.");return;}
                fields["op"]="source_metadata";fields["session"]=inspectedSession;fields["include_raw"]=true;
                auto *ready=new QTimer(this);ready->setInterval(15);
                connect(ready,&QTimer::timeout,this,[this,ready,inspectedSession,fields=std::move(fields),reply=std::move(reply)]() mutable {
                    if(session!=inspectedSession){ready->stop();ready->deleteLater();reply({},"The image session changed. Reopen the inspector.");return;}
                    if(busy)return;ready->stop();ready->deleteLater();requestBrokerResult(std::move(fields),std::move(reply));
                });ready->start();
            }, [this, inspectedSession](QJsonObject fields,QString title,QWidget *parent){
                if (session != inspectedSession) {
                    QMessageBox::warning(parent, "Sector bytes", "The image session changed. Reopen the inspector.");
                    return;
                }
                showDiskHex(std::move(fields),title,parent);
            }, this, !result.contains("mixed_blocks"), false, [this, inspectedSession](int number, QString token) {
                if (session != inspectedSession) {
                    QMessageBox::warning(this, "Filesystem Inspector", "The image session changed. Reopen the inspector.");
                    return;
                }
                showFilesystemInspector(-1, std::move(token), number);
            });
        registerWorkbenchDialog(dialog);
        dialog->show();
    });
}

void Window::showExportReport() {
    QDialog dialog(this);dialog.setWindowTitle("Export report");dialog.resize(750,450);
    auto *layout=new QVBoxLayout(&dialog);
    auto *text=new QTextEdit; text->setReadOnly(true);text->setPlainText(batchReport);layout->addWidget(text);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);layout->addWidget(buttons);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);dialog.exec();
}

void Window::begin(QJsonObject request) {
    error.clear(); output.clear();
    operation = request["op"].toString();
    requestId = QUuid::createUuid().toString(QUuid::WithoutBraces);
    request["v"] = 1; request["id"] = requestId;
    if (process.state() == QProcess::Starting || cancellationDeadline.isActive()) {
        fail("The image reader is restarting. Open the image again."); return;
    }
    setBusy(true);
    status->setText(operation == "filesystem_check" ? "Checking filesystem…" :
        operation.startsWith("comparison_") ? "Comparing images…" :
        operation == "filesystem_structure" ? "Reading filesystem structures…" :
        operation == "source_metadata" ? "Reading source metadata…" :
        brokerResultHandler ? "Checking disk definition…" : operation == "open" ? "Reading image…" : operation == "catalogue" ? "Loading disk definitions…" :
        operation == "inspect" ? "Checking image format…" :
        operation == "preview" ? "Reading file preview…" :
        operation == "save_plan" ? "Preparing save…" : operation == "save" ? "Publishing save…" : batchActive ?
        QString("Exporting %1 of %2: %3").arg(batchIndex+1).arg(batch.items.size()).arg(batch.items[batchIndex].name.mid(2)) : "Exporting selected file…");
    deadline.start(deadlineMs);
    pending = QJsonDocument(request).toJson(QJsonDocument::Compact) + '\n';
    if (process.state() == QProcess::NotRunning) {
        session.clear();
        process.setProgram(python);
        QStringList arguments{"-I", "-B", "-u", root + "/prototype/broker.py", "--root", root, "--helper", helper};
        if (!definitionStore.isEmpty()) arguments << "--definition-store" << definitionStore;
        process.setArguments(arguments);
        process.start();
    } else sendPending();
}
void Window::cancel() {
    if (!busy) return;
    if(batchActive) {
        batchCancelRequested=true;
        if(!batchInFlight) { finishBatch(); return; }
    }
    if (!cancellationDeadline.isActive()) cancellationDeadline.start(graceMs);
    const QJsonObject request{{"v",1}, {"id","cancel"}, {"op","cancel"}, {"target",requestId}};
    process.write(QJsonDocument(request).toJson(QJsonDocument::Compact) + '\n');
    cancelButton->setEnabled(false);
    status->setText("Cancelling…");
}
void Window::fail(const QString &message, const QJsonObject &details) {
    if (brokerResultHandler) {
        deadline.stop(); cancellationDeadline.stop();
        auto reply = std::exchange(brokerResultHandler, {});
        setBusy(false);
        status->setText(message);
        reply(details, message);
        if (!busy && closing) QTimer::singleShot(0, this, std::exchange(closing, {}));
        return;
    }
    if (operation != "change_format") previewDirectory.reset();
    afterSave = {};
    newImagePicker = false;
    deadline.stop(); cancellationDeadline.stop(); error = message;
    if(batchActive) {
        if(batchInFlight && batchIndex<batch.items.size()) batch.items[batchIndex].outcome=
            batchCancelRequested ? "Cancelled: "+message : "Failed: "+message;
        batchInFlight=false; finishBatch(); return;
    }
    setBusy(false);
    const auto attempted = operation == "inspect" ? requestedImage : image;
    const auto attemptedFormat = operation == "inspect" ? requestedFormat : format;
    if (operation == "open" && !retainSource) {
        if(session.isEmpty() && image==physicalPath && !physicalPath.isEmpty())retainPhysicalImage();else resetImage();
    }
    if ((operation == "open" || operation == "inspect") && !attempted.isEmpty()
            && details["code"] != "cancelled" && session.isEmpty()) {
        openingFailure = "Could not open " + QFileInfo(attempted).fileName()
            + (attemptedFormat.isEmpty() ? QString() : " with " + attemptedFormat) + ". " + message;
        openingDiagnostic = details["code"].toString() + "  " + details["detail"].toString();
        openingDiagnostic = openingDiagnostic.trimmed();
        updateOpeningNotice();
    }
    if (operation == "catalogue" || operation == "inspect") requestedImage.clear();
    retainSource = false;
    status->setText(!openingFailure.isEmpty() && (operation == "open" || operation == "inspect")
                    ? "Opening failed. The original image is unchanged." : message);
    if (operation == "change_format") {
        QMessageBox warning(QMessageBox::Warning, "Incompatible disk format",
            "The selected format could not be applied. The current format and all unsaved changes have been kept.",
            QMessageBox::Ok, this);
        warning.setTextFormat(Qt::PlainText);
        warning.setObjectName("incompatibleFormatWarning");
        warning.setInformativeText(message);
        warning.exec();
    }
    emit completed(false);
    if (closing) std::exchange(closing, {})();
}
void Window::readReply() {
    // A killed reader can still deliver queued output after its request failed.
    if (!busy) { process.readAllStandardOutput(); return; }
    output += process.readAllStandardOutput();
    if (output.size() > (brokerResultHandler ? 8 * 1024 * 1024 : operation == "catalogue" ? 2 * 1024 * 1024 : 262144)) {
        stopReader(); fail("The image reader exceeded its response limit."); return;
    }
    if (!output.endsWith('\n')) return;
    QJsonParseError parseError;
    const auto document = QJsonDocument::fromJson(output.trimmed(), &parseError);
    output.clear();
    const auto reply = document.object();
    if (!busy || parseError.error != QJsonParseError::NoError || !document.isObject() ||
        reply["v"].toInt() != 1 || reply["id"].toString() != requestId || !reply["ok"].isBool()) {
        stopReader(); fail("Invalid response from the image reader."); return;
    }
    if (!reply["ok"].toBool()) {
        const auto code = reply["error"].toString();
        QString message;
        if (code == "destination_exists") message = "That destination already exists. Choose a new filename; nothing was overwritten.";
        else if (code == "cancelled") message = "Operation cancelled.";
        else if (code == "source_changed") {
            if (operation == "export") {
                session.clear();
                message = "The source image changed. Open it again before exporting.";
            } else message = reply["message"].toString();
        }
        else if (operation == "open" || operation == "inspect" || operation == "change_format" || operation == "directory_preview")
            message = FormatDiagnostics::openingReason(code, reply["message"].toString());
        else message = "Cannot complete the operation (" + code + "). " + reply["message"].toString();
        if (operation == "open" || operation == "inspect") {
            fail(message, {{"code", code}, {"detail", reply["message"]}});
            return;
        }
        const auto details = operation == "definition_check_image" && reply["evaluation"].isObject()
            ? QJsonObject{{"evaluation", reply["evaluation"]}} : QJsonObject{};
        fail(message, details); return;
    }
    const auto result = reply["result"].toObject();
    const QRegularExpression hash("^[0-9a-f]{64}$");
    auto invalid = [this] { stopReader(); resetImage(); fail("Invalid response schema from the image reader."); };
    if (brokerResultHandler) {
        if (!reply["result"].isObject() || (operation == "catalogue" &&
                (!result["formats"].isArray() || result["catalogue"].toString().isEmpty()))) {
            fail("Invalid response from the image reader.");
            return;
        }
        deadline.stop(); cancellationDeadline.stop();
        auto handler = std::exchange(brokerResultHandler, {});
        setBusy(false);
        status->setText(!inspectionStatus.isEmpty() ? inspectionStatus : dirty ? "Unsaved changes." :
                        (operation == "source_metadata" || operation == "filesystem_structure" || operation == "filesystem_check" || operation == "directory_preview" || operation == "interpretation_choices" ||
                         operation.startsWith("comparison_"))
                        ? "Image ready." : "Disk definitions ready.");
        handler(result, {});
        if (!busy && closing) QTimer::singleShot(0, this, std::exchange(closing, {}));
        return;
    }
    if (!reply["result"].isObject()) { invalid(); return; }
    if (operation == "preview") {
        if (!result["truncated"].isBool()) { fail("Invalid text preview response."); return; }
        deadline.stop();
        cancellationDeadline.stop();
        setBusy(false);
        showFilePreview(result["truncated"].toBool());
        return;
    }
    if (operation == "new_image" || operation == "format_image" || operation == "edit" || operation == "imd_comment" || operation == "discard" || operation.startsWith("systems_")) {
        deadline.stop();
        cancellationDeadline.stop();
        if (operation == "new_image") {
            resetImage();
            unpublished = true;
            image = "Untitled";
            format = newDefinition["id"].toString();
            container = "raw";
            source->setText(image);
            formats->setText(format);
            session = result["session"].toString();
            writeConfirmed = true;
            imageGeometry = result["geometry"].toObject();
        } else if (result["closed"].toBool()) resetImage();
        if (operation != "systems_export") ++imageRevision;
        dirty = result["dirty"].toBool();
        if (result["imd_comment"].isString()) imdComment = result["imd_comment"].toString();
        if (operation == "edit" || operation == "discard" || operation == "systems_import") writeConfirmed = dirty;
        if (result["entries"].isArray()) {
            directoryEntries = result["entries"].toArray();
            updateDiskSpace(result);
            updateUserAreas();
            if (!userAreas->currentItem() && !session.isEmpty()) userAreas->setCurrentRow(1);
            showUserArea();
        }
        setWindowTitle(workbenchWindowTitle() + " — " + QFileInfo(image).fileName() + (dirty ? " *" : ""));
        setBusy(false);
        status->setText(dirty ? "Unsaved changes." : operation == "discard" ? "Changes discarded." : "System tracks exported.");
        if (operation == "discard" && afterSave) QTimer::singleShot(0, this, std::exchange(afterSave, {}));
        emit completed(true);
        return;
    }
    if (operation == "save_plan" || operation == "save") {
        deadline.stop();
        cancellationDeadline.stop();
        setBusy(false);
        if (operation == "save_plan") {
            bool replace = !pendingSave["destination"].toString().isEmpty() && result["expected"].isString();
            if (replace && QMessageBox::question(this, "Replace image", "Replace the existing destination image?",
                    QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes) { afterSave = {}; return; }
            if (result["sidecar_changed"].toBool() && settings->value("warnSaveSidecar", true).toBool() && QMessageBox::question(this, "Confirm Disk Definition",
                    QString("Record the selected interpretation for %1 beside the image?\n%2\nThis records your interpretation and does not verify or convert the filesystem.").arg(format,result["sidecar_path"].toString()),
                    QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes) { afterSave = {}; return; }
            pendingSave["op"] = "save";
            pendingSave["plan"] = result;
            pendingSave["replace"] = replace;
            pendingSave["confirm_sidecar"] = true;
            begin(pendingSave);
        } else {
            dirty = false;
            unpublished = false;
            image = result["destination"].toString();
            settings->setValue("saveDirectory", QFileInfo(image).absolutePath());
            container = result["container"].toString();
            if (result["imd_timestamp"].isString() || container != "imd")
                imdTimestamp = result["imd_timestamp"].toString();
            snapshotHash = result["source_sha256"].toString();
            source->setText(QFileInfo(image).fileName());
            source->setToolTip(image);
            setWindowTitle(workbenchWindowTitle() + " — " + QFileInfo(image).fileName());
            status->setText("Save completed.");
            if (afterSave) QTimer::singleShot(0, this, std::exchange(afterSave, {}));
            emit completed(true);
        }
        return;
    }
    if (operation == "catalogue" || operation == "inspect") {
        deadline.stop(); cancellationDeadline.stop();
        setBusy(false);
        if (operation == "catalogue") {
            if (!result["formats"].isArray() || result["catalogue"].toString().isEmpty()) { invalid(); return; }
            acceptCatalogue(result);
            if (newImagePicker) { chooseFormat({}, false); return; }
            if (!requestedImage.isEmpty()) {
                begin({{"op","inspect"}, {"image",requestedImage}, {"explicit_format",requestedFormat}, {"container",requestedContainer},
                       {"prefer_reviewed",true}});
            } else {
                setBusy(false);
                status->setText(QString("Loaded %1 disk definitions.").arg(catalogueRows.size()));
                emit completed(true);
            }
            return;
        }
        inspectedHash = result["source_sha256"].toString();
        inspectedContainer = result["container"].toString();
        if (!hash.match(inspectedHash).hasMatch() || !result["candidates"].isArray()) { invalid(); return; }
        if(session.isEmpty()){
            physicalPath=requestedImage;physicalHash=inspectedHash;physicalContainer=inspectedContainer;retainPhysicalImage();
        }
        if (result["jv3_inspection"].isObject() || result["dmk_inspection"].isObject()) {
            const auto reason = result[inspectedContainer + "_inspection"].toObject()["reason"].toString();
            if (!session.isEmpty()) { fail(reason); return; }
            inspectionStatus = "Read-only " + inspectedContainer.toUpper() + " inspection — " + reason;
            status->setText(inspectionStatus);
            updateOpeningNotice();
            emit completed(true);
            return;
        }
        if (result["imd_inspection"].isObject()) {
            const auto inspection = result["imd_inspection"].toObject();
            const auto available = inspection["exportable_heads"].toArray();
            QJsonObject selectedSide;
            for (const auto &value : available)
                if (value.toObject()["head"].toInt() == preferredSide) selectedSide = value.toObject();
            if (session.isEmpty()) { sideInspection = inspection; sideFingerprint = inspectedHash; }
            auto browse = [this, inspection](int head, const QString &format = QString()) {
                const auto original = requestedImage;
                auto temporary = std::make_shared<QTemporaryDir>();
                if (!temporary->isValid()) { fail("Cannot prepare this image for file browsing."); return; }
                const auto destination = temporary->filePath("side.raw");
                requestBrokerResult({{"op", "imd_prepare_view"}, {"inspection", inspection["token"]},
                                     {"head", head}, {"format", format}, {"destination", destination}},
                    [this, temporary, destination, original, head, format](const QJsonObject &, const QString &failure) {
                        if (!failure.isEmpty()) { fail(failure); return; }
                        browseImageDiskSide(destination, original, head, format);
                    });
            };
            if (session.isEmpty() && !selectedSide.isEmpty()) {
                browse(selectedSide["head"].toInt());
            } else if (session.isEmpty()) {
                requestBrokerResult({{"op", "imd_detect_filesystems"}, {"inspection", inspection["token"]}},
                    [this, inspection, available, browse](const QJsonObject &result, const QString &failure) {
                        if (!failure.isEmpty()) { fail(failure); return; }
                        const auto filesystems = result["filesystems"].toArray();
                        if (filesystems.size() == 1) {
                            browse(filesystems.first().toObject()["head"].toInt(), filesystems.first().toObject()["format"].toString());
                        } else if (filesystems.isEmpty() && available.size() == 1) {
                            browse(available.first().toObject()["head"].toInt());
                        } else if (!filesystems.isEmpty()) {
                            QStringList choices;
                            for (const auto &value : filesystems) {
                                const auto fs = value.toObject();
                                choices << QString("%1 — %2 files (side %3)").arg(fs["format"].toString()).arg(fs["files"].toInt()).arg(fs["head"].toInt());
                            }
                            bool accepted = false;
                            const auto choice = QInputDialog::getItem(this, "Choose filesystem", "More than one CP/M filesystem was found. Choose the files to browse:", choices, 0, false, &accepted);
                            if (accepted) { const auto fs = filesystems.at(choices.indexOf(choice)).toObject(); browse(fs["head"].toInt(), fs["format"].toString()); }
                        } else {
                            showImageDiskInspection(inspection, inspectedHash);
                        }
                    });
            } else showImageDiskInspection(inspection, inspectedHash);
            return;
        }
        if (result["td0_inspection"].isObject()) {
            sideInspection=result["td0_inspection"].toObject();sideFingerprint=inspectedHash;physicalDiskAction->setEnabled(!busy);
            showTeleDiskInspection(result["td0_inspection"].toObject(), inspectedHash);
            return;
        }
        if (result["raw_layout"].isObject()) { chooseFormat(result,false); return; }
        const auto warning = result["sidecar_warning"].toString();
        if (!warning.isEmpty()) QMessageBox::warning(this, "Invalid image sidecar", warning);
        if (!requestedFormat.isEmpty()) {
            openDefinition({{"id",requestedFormat}}, false, false);
            return;
        }
        if (result["sidecar"].isObject()) {
            openDefinition(result["sidecar"].toObject(), true, false);
            return;
        }
        const auto record = settings->value(associationKey(requestedImage, activeCatalogue)).toStringList();
        bool savedChoiceIsEmpty = false;
        for (const auto &value : result["candidates"].toArray()) {
            const auto candidate = value.toObject();
            if (record.size() == 4 && (candidate["id"].toString() == record[1]
                || !layoutAlias(candidate, record[1]).isEmpty()) &&
                candidate["evaluation"].toObject()["directory"].toObject()["entries"].toInt(-1) == 0)
                savedChoiceIsEmpty = true;
        }
        if (!savedChoiceIsEmpty && record.size() == 4 && record[0] == inspectedHash && record[3] == inspectedContainer) {
            for (const auto &value : catalogueRows) {
                auto row = value.toObject();
                if (row["id"].toString() != record[1]) row = layoutAlias(row, record[1]);
                if (!row.isEmpty() && row["definition_sha256"].toString() == record[2]) {
                    openDefinition(row, false, false);
                    return;
                }
            }
        }
        const auto reviewed = result["reviewed_format"].toString();
        if (!reviewed.isEmpty() && warning.isEmpty() && (sideOriginal.isEmpty() || !session.isEmpty())) {
            for (const auto &value : result["candidates"].toArray()) {
                const auto row = value.toObject();
                if (row["id"].toString() == reviewed && row["evaluation"].toObject()["reviewed_layout"].toBool()) {
                    openDefinition(row, false, false);
                    return;
                }
            }
        }
        if (!sideOriginal.isEmpty() && session.isEmpty()) {
            QJsonObject unique;
            int matches = 0;
            for (const auto &value : result["candidates"].toArray()) {
                const auto candidate = value.toObject();
                const auto evaluation = candidate["evaluation"].toObject();
                const auto layout = evaluation["layout"].toObject();
                if (layout["status"].toString() == "passed" && layout["missing_bytes"].toInt(-1) == 0 &&
                    !layout.contains("trailing_bytes") && evaluation["directory"].toObject()["entries"].toInt() > 0 &&
                    evaluation["consistency"].toObject()["status"].toString() == "clean") {
                    unique = candidate; ++matches;
                }
            }
            if (matches == 1) { openDefinition(unique, false, false); return; }
        }
        chooseFormat(result, false);
        return;
    }
    if (operation == "open" || operation == "change_format") {
        setProperty("physicalInspectionOnly",false);
        if (!result["entries"].isArray() || result["session"].toString().isEmpty()) {
            stopReader(); fail("Incomplete directory response."); return;
        }
        const auto rows = result["entries"].toArray();
        if (rows.size() > 4096 || result["session"].toString().size() > 128 ||
            !hash.match(result["source_sha256"].toString()).hasMatch()) { invalid(); return; }
        QSet<QString> names;
        const QRegularExpression filename(QString::fromLatin1(R"CPM(^([012][0-9]|3[01])[A-Z0-9!#$%&'()@^_`{}~+\[\]/:\\|"-]{1,8}(\.[A-Z0-9!#$%&'()@^_`{}~+\[\]/:\\|"-]{1,3})?$)CPM"));
        // Match the reader's extension-only name policy without broadening import names.
        const QRegularExpression extensionOnly(QString::fromLatin1(R"CPM(^([012][0-9]|3[01])\.[A-Z0-9!#$%&'()@^_`{}~+-]{1,3}$)CPM"));
        for (const auto &row : rows) {
            const auto e = row.toObject(); const auto n = e["name"].toString();
            const double size = e["size"].toDouble(-1), attr = e["attr"].toDouble(-1);
            if (!row.isObject() || (!filename.match(n).hasMatch() && !extensionOnly.match(n).hasMatch()) || names.contains(n) ||
                size < 0 || size > 16777216 || std::floor(size) != size ||
                attr < 0 || attr > 16143 || std::floor(attr) != attr || (int(attr) & ~0x3f0f)) {
                invalid(); return;
            }
            names.insert(n);
        }
        if(operation=="change_format") {
            const auto appliedFormat=result["format"].toString();
            if(appliedFormat.isEmpty() || appliedFormat.size()>200 || !result["dirty"].isBool()){invalid();return;}
            format=appliedFormat;formats->setText(format);dirty=result["dirty"].toBool();++imageRevision;
        }
        session = result["session"].toString();
        directoryEntries = rows;
        updateDiskSpace(result);
        const auto tail = result["unused_tail_filled"];
        if (!tail.isUndefined() && !tail.isBool()) { invalid(); return; }
        imageNote = tail.toBool() ? "Unused image tail filled with E5 in the temporary snapshot; original unchanged." : "None.";
        if (result["interpretation_notice"].isString()) imageNote = result["interpretation_notice"].toString();
        snapshotHash=result["source_sha256"].toString();
        imageGeometry = result["geometry"].toObject();
        imdComment = result["imd_comment"].toString();
        imdTimestamp = result["imd_timestamp"].toString();
        openingFailure.clear(); openingDiagnostic.clear();
        readOnlyView = result["read_only_view"].toObject();
        if(result["read_only_view"].isObject()) {
            sideOriginal=image;sideNumber=-1;
            imageNote=result["interpretation_notice"].toString();
        }
        if (result["suggested_name"].isString()) {
            const auto suggested = result["suggested_name"].toString();
            if (suggested.isEmpty() || suggested != QFileInfo(suggested).fileName() ||
                !suggested.endsWith(".raw")) { invalid(); return; }
            image = suggested;
            unpublished = true;
            dirty = true;
            container = "raw";
            imageNote = result["raw_layout"].isObject() ? "RAW layout hypothesis applied. Save As preserves the original image." : "Decoded from TeleDisk. Save to publish this RAW working image.";
        }
        const auto definitionHash = result["definition_sha256"].toString();
        if (sideOriginal.isEmpty() && !unpublished && (operation != "change_format" || !dirty) && (retainSource || requestedFormat.isEmpty()) && !activeCatalogue.isEmpty() && hash.match(definitionHash).hasMatch()) {
            settings->setValue(associationKey(image, activeCatalogue),
                               QStringList{snapshotHash, format, definitionHash, container});
        }
        const auto displayedName = sideOriginal.isEmpty() ? QFileInfo(image).fileName() :
            QString("%1 (read-only)").arg(QFileInfo(sideOriginal).fileName());
        source->setText(displayedName); source->setToolTip(sideOriginal.isEmpty() ? image : sideOriginal);
        setWindowTitle(workbenchWindowTitle() + " — " + displayedName + (dirty ? " *" : ""));
        updateUserAreas();
        { QSignalBlocker block(userAreas); userAreas->setCurrentItem(userAreas->item(1)); }
        showUserArea();
        if (sideOriginal.isEmpty() && result["reviewed_layout"].toBool())
            status->setText(format + " · " + imageNote);
    } else {
        const double size = result["size"].toDouble(-1);
        if (batchActive) {
            const auto &item = batch.items[batchIndex];
            if (size > item.size || (!item.text && size != item.size)) { invalid(); return; }
        }
        if (size < 0 || size > 16777216 || std::floor(size) != size ||
            !hash.match(result["sha256"].toString()).hasMatch()) { invalid(); return; }
        exportDiagnostics=QString("Last completed export\nBytes: %1\nSHA-256: %2")
            .arg(result["size"].toInteger()).arg(result["sha256"].toString());
        status->setText(QString("Exported %1 bytes.").arg(result["size"].toInteger()));
    }
    deadline.stop(); cancellationDeadline.stop();
    if(batchActive && operation=="export") {
        batch.items[batchIndex].outcome="Exported";
        batchInFlight=false; ++batchIndex;
        progress->setValue(batchIndex); emit exportProgress(batchIndex,batch.items.size());
        QTimer::singleShot(0,this,&Window::nextBatchFile); return;
    }
    setBusy(false);
    if (operation == "open" || operation == "change_format") {
        updateSelectionStatus();
        if (!unpublished) emit imageOpened(sideOriginal.isEmpty() ? image : sideOriginal);
    }
    emit completed(true);
    if (closing) std::exchange(closing, {})();
}
bool Window::closeSession(std::function<void()> retry) {
    closeRetry = std::move(retry);
    const bool accepted = close();
    closeRetry = {};
    return accepted;
}
void Window::closeEvent(QCloseEvent *event) {
    for (auto *console : findChildren<CommandConsole *>()) {
        if (console->running() && !console->close()) { event->ignore(); return; }
    }
    if (canCloseWorkbench && !canCloseWorkbench()) { event->ignore(); return; }
    auto retry = std::exchange(closeRetry, {});
    if (!retry) retry = [this] { close(); };
    if (busy) { closing = std::move(retry); cancel(); event->ignore(); }
    else if (!resolveEdits(std::move(retry))) event->ignore();
    else { process.closeWriteChannel(); event->accept(); emit sessionClosed(); }
}
