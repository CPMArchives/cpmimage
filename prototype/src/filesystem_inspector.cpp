// SPDX-License-Identifier: GPL-3.0-or-later
#include "filesystem_inspector.h"
#include "allocation_map.h"

#include <QComboBox>
#include <QCheckBox>
#include <QLineEdit>
#include <QSplitter>
#include <QStackedWidget>
#include <QTabBar>
#include <QShortcut>
#include <QPlainTextEdit>
#include <QJsonDocument>
#include <QDialogButtonBox>
#include <QHeaderView>

#include <QSignalBlocker>
#include <QLabel>
#include <QPointer>
#include <QPushButton>
#include <QTableWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <algorithm>
#include <utility>

namespace {
constexpr int pageSize = 64;

QString filename(const QJsonObject &row) {
    const auto extension = row["extension"].toString();
    return row["name"].toString() + (extension.isEmpty() ? QString() : "." + extension);
}

QString entryType(const QString &kind) {
    if (kind == "file") return "File extent";
    if (kind == "unused") return "Unused slot";
    if (kind == "label") return "Disk label";
    if (kind == "timestamp") return "Timestamp";
    if (kind == "password") return "Password metadata";
    return "Unknown entry type";
}
}

FilesystemInspector::FilesystemInspector(Request request, const QString &imageName, QWidget *parent,
                                         int slot, QString initialRevision, int allocationBlock,
                                         std::function<void(int, QString)> openSectors, QString initialFile)
    : QDialog(parent), request(std::move(request)), revision(std::move(initialRevision)), initialFile(std::move(initialFile)) {
    setAttribute(Qt::WA_DeleteOnClose);
    setWindowModality(Qt::ApplicationModal);
    setWindowTitle("Filesystem Structure Inspector");
    setObjectName("filesystemStructureInspector");
    resize(1200, 850);
    setMinimumSize(850, 650);
    auto *layout = new QVBoxLayout(this); layout->setContentsMargins(16, 12, 16, 12); layout->setSpacing(10);
    auto *header = new QHBoxLayout;
    auto *image = new QLabel(imageName, this); image->setTextFormat(Qt::PlainText);
    auto font = image->font(); font.setBold(true); font.setPointSizeF(font.pointSizeF() * 1.25); image->setFont(font);
    header->addWidget(image, 1);
    auto *imageDetails = new QCheckBox("Image details"); header->addWidget(imageDetails); layout->addLayout(header);
    summary = new QLabel(this); summary->setObjectName("filesystemStructureSummary");
    summary->setTextFormat(Qt::PlainText); summary->setWordWrap(true); summary->hide(); layout->addWidget(summary);
    connect(imageDetails, &QCheckBox::toggled, summary, &QWidget::setVisible);
    snapshotInfo = new QLabel; snapshotInfo->setObjectName("filesystemSnapshot"); snapshotInfo->setWordWrap(true); layout->addWidget(snapshotInfo);
    controls = new QWidget(this); layout->addWidget(controls, 1);
    auto *body = new QVBoxLayout(controls); body->setContentsMargins(0, 0, 0, 0); body->setSpacing(10);
    auto *mainTools = new QHBoxLayout;
    mainPages = new QTabBar; mainPages->setObjectName("filesystemMainPages"); mainPages->addTab("Structure"); mainPages->addTab("Findings");
    mainTools->addWidget(mainPages); mainTools->addStretch();
    auto addButton = [this](QHBoxLayout *row, const QString &text, const QString &name, auto clicked) {
        auto *button = new QPushButton(text, controls); button->setObjectName(name); button->setAutoDefault(false);
        row->addWidget(button); connect(button, &QPushButton::clicked, this, clicked); return button;
    };
    addButton(mainTools, "Reload", "filesystemReload", [this] {
        this->initialFile = selectedFile; revision.clear(); clearMap(); findingsRevision.clear(); load(View::Directory);
    });
    body->addLayout(mainTools);
    mainStack = new QStackedWidget; body->addWidget(mainStack, 1);
    auto *structure = new QWidget; auto *structureLayout = new QVBoxLayout(structure); structureLayout->setContentsMargins(0, 0, 0, 0);
    mainStack->addWidget(structure);
    auto *splitter = new QSplitter(Qt::Vertical); splitter->setObjectName("filesystemVerticalSplit"); splitter->setChildrenCollapsible(false);
    structureLayout->addWidget(splitter);
    mapPanel = new QWidget; mapPanel->setObjectName("filesystemMapPanel");
    auto *mapLayout = new QVBoxLayout(mapPanel); mapLayout->setContentsMargins(0, 0, 0, 0); mapLayout->setSpacing(6);
    auto *mapTools = new QHBoxLayout; auto *mapTitle = new QLabel("Allocation map");
    auto headingFont = mapTitle->font(); headingFont.setBold(true); mapTitle->setFont(headingFont);
    mapTools->addWidget(mapTitle); mapTools->addStretch();
    // Retained as the shared selection model for file highlighting; the visible file table drives it.
    mapFiles = new QComboBox(this); mapFiles->setObjectName("filesystemMapFiles"); mapFiles->hide();
    allocationMap = new AllocationMap(mapPanel);
    addButton(mapTools, "−", "filesystemMapZoomOut", [this] { allocationMap->zoom(-1); })->setAccessibleName("Zoom out allocation map");
    addButton(mapTools, "+", "filesystemMapZoomIn", [this] { allocationMap->zoom(1); })->setAccessibleName("Zoom in allocation map");
    addButton(mapTools, "Fit whole disk", "filesystemMapFit", [this] { allocationMap->fitDisk(); });
    mapLayout->addLayout(mapTools); mapLayout->addWidget(allocationMap, 1);
    mapStatus = new QLabel; mapStatus->setObjectName("filesystemMapStatus"); mapStatus->setTextFormat(Qt::PlainText); mapStatus->setWordWrap(true);
    mapLayout->addWidget(mapStatus);
    auto *legend = new QLabel("<span style=\"color:#F4C478\">■</span> Directory · <span style=\"color:#8DC46E\">■</span> Allocated · Unallocated (dark) · Unknown (gray) · Conflicting references (purple)<br>Outlined bright blocks belong to the selected file. Reserved system tracks are outside this map.");
    legend->setObjectName("filesystemAllocationLegend"); legend->setWordWrap(true); mapLayout->addWidget(legend);
    splitter->addWidget(mapPanel); mapPanel->hide();
    connect(mapFiles, &QComboBox::currentIndexChanged, this, [this] { highlightFile(mapFiles->currentData().toString()); });
    connect(allocationMap, &AllocationMap::blockActivated, this, [this](int number) {
        mapStatus->setText(allocationMap->description(number));
        load(View::Blocks, number / pageSize * pageSize, -1, number);
    });
    auto *lower = new QSplitter(Qt::Horizontal); lower->setObjectName("filesystemHorizontalSplit"); lower->setChildrenCollapsible(false);
    splitter->addWidget(lower); splitter->setStretchFactor(0, 1); splitter->setStretchFactor(1, 1); splitter->setSizes({350, 350});
    auto *filePanel = new QWidget; filePanel->setMinimumWidth(235);
    auto *fileLayout = new QVBoxLayout(filePanel); fileLayout->setContentsMargins(0, 0, 8, 0);
    auto *fileTools = new QHBoxLayout; auto *fileHeading = new QLabel("Files"); fileHeading->setFont(headingFont); fileTools->addWidget(fileHeading);
    fileFilter = new QLineEdit; fileFilter->setObjectName("filesystemFileFilter"); fileFilter->setPlaceholderText("Filter files…"); fileTools->addWidget(fileFilter, 1); fileLayout->addLayout(fileTools);
    fileTable = new QTableWidget(0, 3); fileTable->setObjectName("filesystemFiles"); fileTable->setAccessibleName("Files and their allocation blocks");
    fileTable->setHorizontalHeaderLabels({"Filename", "User", "Records"}); fileTable->verticalHeader()->hide();
    fileTable->setSelectionBehavior(QAbstractItemView::SelectRows); fileTable->setSelectionMode(QAbstractItemView::SingleSelection); fileTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    fileTable->horizontalHeader()->setSectionResizeMode(0, QHeaderView::Stretch); fileTable->horizontalHeader()->setSectionResizeMode(1, QHeaderView::ResizeToContents); fileTable->horizontalHeader()->setSectionResizeMode(2, QHeaderView::ResizeToContents);
    fileTable->setMinimumHeight(120); fileLayout->addWidget(fileTable, 1);
    auto *fileHint = new QLabel("Select a file to highlight all its referenced blocks."); fileHint->setWordWrap(true); fileLayout->addWidget(fileHint); lower->addWidget(filePanel);
    auto *detailPanel = new QWidget; detailPanel->setMinimumWidth(420); auto *detailLayout = new QVBoxLayout(detailPanel); detailLayout->setContentsMargins(8, 0, 0, 0); detailLayout->setSpacing(6); lower->addWidget(detailPanel); lower->setSizes({360, 720});
    detailTitle = new QLabel("Directory records"); detailTitle->setObjectName("filesystemDetailTitle"); detailTitle->setTextFormat(Qt::PlainText); detailTitle->setFont(headingFont); detailLayout->addWidget(detailTitle);
    auto *views = new QHBoxLayout;
    addButton(views, "Directory", "filesystemDirectory", [this] { showFileDetails(View::Directory); });
    addButton(views, "Extents", "filesystemExtents", [this] { showFileDetails(View::Extents); });
    addButton(views, "Blocks", "filesystemBlocks", [this] { showFileDetails(View::Blocks); });
    views->addStretch(); detailLayout->addLayout(views);
    allSlots = new QCheckBox("Show all directory slots"); allSlots->setObjectName("filesystemAllDirectorySlots"); allSlots->setChecked(true); detailLayout->addWidget(allSlots);
    connect(allSlots, &QCheckBox::toggled, this, [this](bool checked) { if (checked) load(View::Directory); else showFileDetails(View::Directory); });
    page = new QLabel; page->setObjectName("filesystemStructurePage"); page->setTextFormat(Qt::PlainText); detailLayout->addWidget(page);
    table = new QTableWidget(0, 0); table->setObjectName("filesystemStructureRows"); table->setAccessibleName("Filesystem structure rows");
    table->setEditTriggers(QAbstractItemView::NoEditTriggers); table->setSelectionBehavior(QAbstractItemView::SelectRows); table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->verticalHeader()->hide(); table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents); table->horizontalHeader()->setStretchLastSection(true); table->setMinimumHeight(120);
    detailLayout->addWidget(table, 1);
    connect(fileFilter, &QLineEdit::textChanged, this, [this](const QString &text) {
        for (int i = 0; i < fileTable->rowCount(); ++i) fileTable->setRowHidden(i, !fileTable->item(i, 0)->text().contains(text, Qt::CaseInsensitive));
    });
    const auto chooseFile = [this] {
        if (syncingFiles || fileTable->currentRow() < 0) return;
        const auto key = fileTable->item(fileTable->currentRow(), 0)->data(Qt::UserRole).toString();
        mapFiles->setCurrentIndex(mapFiles->findData(key)); selectedFile = key; fileScope = true;
        const QSignalBlocker blocker(allSlots); allSlots->setChecked(false);
        showFileDetails(view == View::References ? View::Directory : view);
    };
    connect(fileTable, &QTableWidget::itemSelectionChanged, this, chooseFile);
    connect(fileTable, &QTableWidget::cellClicked, this, [chooseFile](int, int) { chooseFile(); });
    connect(fileTable, &QTableWidget::cellActivated, this, [chooseFile](int, int) { chooseFile(); });
    auto *links = new QHBoxLayout;
    pointers = new QComboBox(controls);
    pointers->setObjectName("filesystemExtentPointers");
    pointers->setAccessibleName("Selected extent's block pointers");
    links->addWidget(pointers, 1);
    openBlock = addButton(links, "Go to Block", "filesystemGoToBlock", [this] {
        const int selected = pointers->currentData().toInt();
        load(View::Blocks, selected / pageSize * pageSize, -1, selected);
    });
    openExtent = addButton(links, "Go to Extent", "filesystemGoToExtent", [this] {
        const auto row = selectedRow();
        const int index = row["extent_index"].toInt();
        load(View::Extents, index / pageSize * pageSize, -1, row["slot"].toInt());
    });
    openSlot = addButton(links, "Go to Directory Slot", "filesystemGoToSlot", [this] {
        const int slot = selectedRow()["slot"].toInt();
        load(View::Directory, slot / pageSize * pageSize, -1, slot);
    });
    references = addButton(links, "Show References", "filesystemShowReferences", [this] {
        load(View::References, 0, selectedRow()["block"].toInt());
    });
    physicalSectors = addButton(links, "Go to Physical Sectors", "filesystemGoToPhysicalSectors",
        [this, openSectors = std::move(openSectors)] {
            if (openSectors) openSectors(selectedRow()["block"].toInt(), revision);
        });
    detailLayout->addLayout(links);
    connect(table, &QTableWidget::itemSelectionChanged, this, &FilesystemInspector::updateLinks);
    connect(pointers, &QComboBox::currentIndexChanged, this, [this] {
        openBlock->setEnabled(pointers->currentData().isValid());
    });

    auto *footer = new QHBoxLayout;
    previous = addButton(footer, "Previous table rows", "filesystemPrevious", [this] {
        load(view, std::max(0, start - pageSize), block);
    });
    following = addButton(footer, "Next table rows", "filesystemNext", [this] { load(view, next, block); });
    footer->addStretch();
    detailLayout->addLayout(footer);
    blockDetails = new QLabel("Select a block to inspect its references."); blockDetails->setObjectName("filesystemBlockDetails"); blockDetails->setWordWrap(true); detailLayout->addWidget(blockDetails);
    auto *technical = new QCheckBox("Technical evidence"); detailLayout->addWidget(technical);
    structureEvidence = new QPlainTextEdit; structureEvidence->setReadOnly(true); structureEvidence->setMaximumHeight(110); structureEvidence->hide(); detailLayout->addWidget(structureEvidence);
    connect(technical, &QCheckBox::toggled, structureEvidence, &QWidget::setVisible);
    auto *findingsPage = new QWidget; auto *findingLayout = new QVBoxLayout(findingsPage); findingLayout->setContentsMargins(0, 0, 0, 0);
    findingsStatus = new QLabel("Open Findings to check the current working-image revision."); findingsStatus->setObjectName("filesystemFindingsStatus"); findingsStatus->setWordWrap(true); findingLayout->addWidget(findingsStatus);
    findingsTable = new QTableWidget(0, 3); findingsTable->setObjectName("filesystemInlineFindings"); findingsTable->setHorizontalHeaderLabels({"Finding", "Directory slot", "Block"}); findingsTable->verticalHeader()->hide();
    findingsTable->setEditTriggers(QAbstractItemView::NoEditTriggers); findingsTable->setSelectionBehavior(QAbstractItemView::SelectRows); findingsTable->setSelectionMode(QAbstractItemView::SingleSelection); findingsTable->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents); findingsTable->horizontalHeader()->setStretchLastSection(true); findingLayout->addWidget(findingsTable, 1);
    findingEvidence = new QPlainTextEdit; findingEvidence->setReadOnly(true); findingEvidence->setMaximumHeight(160); findingLayout->addWidget(findingEvidence);
    auto *findingLinks = new QHBoxLayout;
    findingBlock = addButton(findingLinks, "Show block on map", "filesystemFindingBlock", [this] {
        const auto row = findingRows.at(findingsTable->currentRow()).toObject(); mainPages->setCurrentIndex(0);
        const int number = row["block"].toInt(); load(View::Blocks, number / pageSize * pageSize, -1, number);
    });
    findingSlot = addButton(findingLinks, "View directory slot", "filesystemFindingSlot", [this] {
        const int slot = findingRows.at(findingsTable->currentRow()).toObject()["slot"].toInt(); mainPages->setCurrentIndex(0); load(View::Directory, slot / pageSize * pageSize, -1, slot);
    });
    findingLinks->addStretch(); findingLayout->addLayout(findingLinks); mainStack->addWidget(findingsPage);
    connect(findingsTable, &QTableWidget::itemSelectionChanged, this, [this] {
        const int index = findingsTable->currentRow(); const auto row = index >= 0 && index < findingRows.size() ? findingRows[index].toObject() : QJsonObject{};
        findingEvidence->setPlainText(QString::fromUtf8(QJsonDocument(row).toJson(QJsonDocument::Indented)));
        const int number = row["block"].toInt(-1); findingBlock->setEnabled(number >= 0 && number < blockCount); findingSlot->setEnabled(row["slot"].isDouble());
    });
    findingBlock->setEnabled(false); findingSlot->setEnabled(false);
    connect(mainPages, &QTabBar::currentChanged, this, [this](int index) { mainStack->setCurrentIndex(index); if (index == 1 && findingsRevision != revision) loadFindings(); });
#ifdef Q_OS_MACOS
    const auto modifier = Qt::META;
#else
    const auto modifier = Qt::CTRL;
#endif
    for (const auto &key : {QKeySequence(modifier | Qt::Key_Left), QKeySequence(modifier | Qt::Key_Right), QKeySequence(modifier | Qt::Key_Tab), QKeySequence(modifier | Qt::SHIFT | Qt::Key_Tab)}) {
        auto *shortcut = new QShortcut(key, this); shortcut->setContext(Qt::WidgetWithChildrenShortcut);
        connect(shortcut, &QShortcut::activated, this, [this] { if (controls->isEnabled()) mainPages->setCurrentIndex(1 - mainPages->currentIndex()); });
    }
    auto *close = new QDialogButtonBox(QDialogButtonBox::Close, this);
    layout->addWidget(close);
    connect(close, &QDialogButtonBox::rejected, this, &QDialog::reject);
    updateLinks();
    QTimer::singleShot(0, this, [this, slot, allocationBlock] {
        if (!isVisible()) return;
        if (allocationBlock >= 0)
            load(View::Blocks, allocationBlock / pageSize * pageSize, -1, allocationBlock);
        else
            load(View::Directory, std::max(0, slot) / pageSize * pageSize, -1, slot);
    });
}

void FilesystemInspector::load(View target, int offset, int targetBlock, int selected) {
    const QStringList names{"directory", "extents", "blocks", "references"};
    QJsonObject fields{{"view", names.at(static_cast<int>(target))}, {"start", offset}, {"limit", pageSize}};
    if (!revision.isEmpty()) fields["revision"] = revision;
    if (target == View::References) fields["block"] = targetBlock;
    controls->setEnabled(false);
    page->setText("Reading filesystem structures…");
    request(fields, [guard = QPointer<FilesystemInspector>(this), target, offset, targetBlock, selected]
                    (const QJsonObject &result, const QString &error) {
        if (!guard || !guard->isVisible()) return;
        guard->controls->setEnabled(true);
        if (!error.isEmpty() || !result["rows"].isArray() || result["revision"].toString().isEmpty()) {
            guard->page->setText(error.isEmpty() ? "The image reader returned incomplete filesystem data." : error);
            guard->clearMap();
            guard->rows = {};
            guard->table->setRowCount(0);
            guard->previous->setEnabled(false);
            guard->following->setEnabled(false);
            guard->updateLinks();
            return;
        }
        guard->view = target;
        guard->start = offset;
        guard->block = targetBlock;
        guard->render(result, selected);
    });
}

void FilesystemInspector::render(const QJsonObject &result, int selected) {
    revision = result["revision"].toString();
    lastMetadata = result;
    allSlots->setVisible(view == View::Directory);
    for (auto pair : {qMakePair("filesystemDirectory", View::Directory), qMakePair("filesystemExtents", View::Extents), qMakePair("filesystemBlocks", View::Blocks)}) {
        auto *button = findChild<QPushButton *>(pair.first); button->setCheckable(true);
        button->setChecked(view == pair.second || (pair.second == View::Blocks && view == View::References));
    }
    physicalLinks = result["physical_links"].toBool();
    next = result["next_start"].toInt(-1);
    rows = result["rows"].toArray();
    blockCount = result["block_count"].toInt();
    snapshotInfo->setText(QString("%1 bytes per block · %2").arg(result["block_size"].toInt()).arg(result["dirty"].toBool() ? "Unsaved working-image changes included" : "No unsaved working-image changes"));
    summary->setText(QString("Disk definition %1 · %2 bytes per block · %3 directory blocks · %4 logical extents per physical extent\n%5")
                     .arg(result["format"].toString()).arg(result["block_size"].toInt())
                     .arg(result["directory_blocks"].toInt()).arg(result["extent_factor"].toInt())
                     .arg(result["dirty"].toBool() ? "Working image includes unsaved changes." : "Working image has no unsaved changes."));
    QString title;
    QStringList columns;
    if (view == View::Blocks) {
        title = "Allocation blocks";
        columns = {"Block", "State"};
    } else if (view == View::References) {
        title = QString("References to block %1").arg(block);
        columns = {"Directory slot", "Pointer position"};
    } else {
        title = view == View::Directory ? "Directory entries" : "File extents";
        columns = {"Slot", "Entry type", "User", "File", "Extent", "Physical extent", "Records", "Attributes"};
    }
    const int total = result["total"].toInt();
    page->setText(rows.isEmpty() ? title + " · No entries" :
                  QString("%1 · %2–%3 of %4").arg(title).arg(start + 1).arg(start + rows.size()).arg(total));
    previous->setEnabled(start > 0);
    following->setEnabled(next >= 0);
    const QSignalBlocker tableBlocker(table);
    table->clear();
    table->setColumnCount(columns.size());
    table->setHorizontalHeaderLabels(columns);
    table->setRowCount(rows.size());
    int selectedRowIndex = 0; bool matchedFile = false;
    for (int r = 0; r < rows.size(); ++r) {
        const auto row = rows.at(r).toObject();
        QStringList values;
        if (view == View::Blocks) {
            const int number = row["block"].toInt();
            const auto state = row["state"].toString();
            values = {QString::number(number), state == "directory" ? "Reserved for directory" :
                                               state == "allocated" ? "Allocated" : state == "free" ? "Unallocated" : "Unknown"};
            if (number == selected) selectedRowIndex = r;
        } else {
            const int slot = row["slot"].toInt();
            values = {QString::number(slot)};
            if (slot == selected) selectedRowIndex = r;
            if (selected < 0 && fileScope && !matchedFile && row["kind"] == "file" &&
                QString("%1").arg(row["user"].toInt(), 2, 10, QLatin1Char('0')) + filename(row) == selectedFile) {
                selectedRowIndex = r; matchedFile = true;
            }
            if (view == View::References) {
                values << QString::number(row["pointer"].toInt() + 1);
            } else {
                const auto kind = row["kind"].toString();
                values << entryType(kind);
                if (kind == "file") {
                    values << QString::number(row["user"].toInt()) << filename(row)
                           << QString::number(row["extent"].toInt()) << QString::number(row["physical_extent"].toInt())
                           << QString::number(row["record_count"].toInt());
                    const int flags = row["attributes"].toInt();
                    QStringList attributes;
                    for (int bit = 0; bit < 4; ++bit)
                        if (flags & (1 << bit)) attributes << QString("F%1").arg(bit + 1);
                    if (flags & 256) attributes << "RO";
                    if (flags & 512) attributes << "SYS";
                    if (flags & 1024) attributes << "ARC";
                    values << attributes.join(' ');
                }
            }
        }
        for (int c = 0; c < values.size(); ++c) table->setItem(r, c, new QTableWidgetItem(values.at(c)));
    }
    if (!rows.isEmpty()) { table->selectRow(selectedRowIndex); table->scrollToItem(table->item(selectedRowIndex, 0), QAbstractItemView::PositionAtCenter); }
    updateLinks();
    if (mapRevision != revision) {
        clearMap();
        controls->setEnabled(false);
        mapRevision = revision;
        loadMap();
    }
}

QJsonObject FilesystemInspector::selectedRow() const {
    const int index = table->currentRow();
    return index >= 0 && index < rows.size() ? rows.at(index).toObject() : QJsonObject{};
}

void FilesystemInspector::updateLinks() {
    const auto row = selectedRow();
    structureEvidence->setPlainText(QString::fromUtf8(QJsonDocument(row).toJson(QJsonDocument::Indented)));
    if (view == View::Blocks) blockDetails->setText(allocationMap->description(row["block"].toInt(-1)));
    if (view == View::Blocks) allocationMap->selectBlock(row["block"].toInt(-1));
    if (row["kind"].toString() == "file") {
        const QString key = QString("%1").arg(row["user"].toInt(), 2, 10, QLatin1Char('0')) + filename(row);
        const int index = mapFiles->findData(key);
        if (index >= 0) mapFiles->setCurrentIndex(index);
    }
    const auto blocks = row["pointers"].toArray();
    pointers->clear();
    for (int index = 0; index < blocks.size(); ++index) {
        const auto value = blocks.at(index);
        if (!value.isDouble()) {
            pointers->addItem(QString("Pointer %1 · unused").arg(index + 1));
        } else {
            const int number = value.toInt();
            const bool valid = number > 0 && number < blockCount;
            pointers->addItem(QString("Pointer %1 · block %2%3").arg(index + 1).arg(number)
                              .arg(valid ? QString() : " (out of range)"),
                              valid ? QVariant(number) : QVariant{});
        }
    }
    pointers->setVisible(!blocks.isEmpty());
    openBlock->setVisible(!blocks.isEmpty());
    openBlock->setEnabled(pointers->currentData().isValid());
    openExtent->setVisible(view == View::Directory && row["extent_index"].isDouble());
    openSlot->setVisible(!row.isEmpty() && (view == View::Extents || view == View::References));
    references->setVisible(!row.isEmpty() && view == View::Blocks);
    physicalSectors->setVisible(!row.isEmpty() && view == View::Blocks && physicalLinks);
}

void FilesystemInspector::clearMap() {
    mapRevision.clear(); mapBlocks = {}; fileBlocks.clear(); blockOwners.clear(); fileRecords.clear();
    blockDetails->setText("Select a block to inspect its references."); structureEvidence->clear();
    fileTable->setRowCount(0); findingsRevision.clear(); findingRows = {}; findingsTable->setRowCount(0); findingEvidence->clear(); findingBlock->setEnabled(false); findingSlot->setEnabled(false);
    allocationMap->setBlocks({}, {});
    mapFiles->clear(); mapPanel->hide();
}

void FilesystemInspector::loadMap(const QString &kind, int offset) {
    if (!isVisible() || mapRevision.isEmpty()) return;
    QJsonObject fields{{"view", kind}, {"start", offset}, {"limit", 128}, {"revision", mapRevision}};
    request(fields, [guard = QPointer<FilesystemInspector>(this), kind, offset, token = mapRevision]
                    (const QJsonObject &result, const QString &error) {
        if (!guard || !guard->isVisible() || guard->mapRevision != token) return;
        const auto fail = [guard](const QString &message) {
            guard->clearMap(); guard->controls->setEnabled(true);
            guard->page->setText(message);
            guard->table->setRowCount(0); guard->rows = {};
            guard->previous->setEnabled(false); guard->following->setEnabled(false); guard->updateLinks();
        };
        const auto rows = result["rows"].toArray();
        const int total = result["total"].toInt(-1);
        if (!error.isEmpty() || result["revision"].toString() != token || !result["rows"].isArray()
            || total < 0 || total > 1048576 || (offset < total && rows.isEmpty())) {
            fail(error.isEmpty() ? "The whole-disk map could not be verified. Reload the inspection." : error);
            return;
        }
        int recordIndex = offset;
        for (const auto &value : rows) {
            const int currentIndex = recordIndex++;
            const auto row = value.toObject();
            if (kind == "blocks") {
                guard->mapMetadata = result;
                if (row["block"].toInt(-1) != guard->mapBlocks.size()) {
                    fail("Allocation block coverage is incomplete. Reload the inspection."); return;
                }
                guard->mapBlocks.append(value);
            } else if (row["kind"].toString() == "file") {
                const QString key = QString("%1").arg(row["user"].toInt(), 2, 10, QLatin1Char('0')) + filename(row);
                auto record = row;
                if (!record["extent_index"].isDouble()) record["extent_index"] = currentIndex;
                guard->fileRecords[key].append(record);
                auto &blocks = guard->fileBlocks[key];
                for (const auto &pointer : row["pointers"].toArray()) {
                    const int number = pointer.toInt(-1);
                    if (pointer.isDouble() && number > 0 && number < guard->mapBlocks.size()) blocks.insert(number);
                }
            }
        }
        const int next = result["next_start"].toInt(-1);
        if (next >= 0) {
            if (next != offset + rows.size() || next <= offset || next >= total) {
                fail("Allocation pagination is inconsistent. Reload the inspection."); return;
            }
            QTimer::singleShot(0, guard, [guard, kind, next] { if (guard) guard->loadMap(kind, next); });
        } else if (offset + rows.size() != total) {
            fail("Allocation coverage is incomplete. Reload the inspection.");
        } else if (kind == "blocks") {
            QTimer::singleShot(0, guard, [guard] { if (guard) guard->loadMap("extents"); });
        } else guard->finishMap();
    });
}

void FilesystemInspector::finishMap() {
    const QSignalBlocker blocker(mapFiles);
    mapFiles->clear(); mapFiles->addItem("All files — no highlight", QString());
    for (auto it = fileBlocks.cbegin(); it != fileBlocks.cend(); ++it) {
        mapFiles->addItem(QString("User %1 · %2").arg(it.key().left(2).toInt()).arg(it.key().mid(2)), it.key());
        for (const int number : it.value()) blockOwners[number].append(QString("User %1: %2").arg(it.key().left(2).toInt()).arg(it.key().mid(2)));
    }
    { const QSignalBlocker fileBlocker(fileTable); fileTable->setRowCount(0);
      for (auto it = fileBlocks.cbegin(); it != fileBlocks.cend(); ++it) {
          const int row = fileTable->rowCount(); fileTable->insertRow(row);
          auto *name = new QTableWidgetItem(it.key().mid(2)); name->setData(Qt::UserRole, it.key()); fileTable->setItem(row, 0, name);
          fileTable->setItem(row, 1, new QTableWidgetItem(QString::number(it.key().left(2).toInt())));
          int records = 0; for (const auto &entry : fileRecords.value(it.key())) records += entry.toObject()["record_count"].toInt();
          auto *size = new QTableWidgetItem(QString::number(records)); size->setToolTip("Sum of recorded extent record counts; not an inferred byte length."); fileTable->setItem(row, 2, size);
      }
    }
    for (int i = 0; i < fileTable->rowCount(); ++i) fileTable->setRowHidden(i, !fileTable->item(i, 0)->text().contains(fileFilter->text(), Qt::CaseInsensitive));
    allocationMap->setBlocks(mapBlocks, blockOwners);
    mapPanel->show(); controls->setEnabled(true);
    mapStatus->setText(QString("Whole allocation space · %1 blocks. Select a file to highlight all its extents; select a block to inspect it.").arg(mapBlocks.size()));
    updateLinks();
    const int index = mapFiles->findData(initialFile);
    if (index >= 0) mapFiles->setCurrentIndex(index);
    initialFile.clear();
    highlightFile(mapFiles->currentData().toString());
    if (mainPages->currentIndex() == 1) loadFindings();
}

void FilesystemInspector::highlightFile(const QString &key) {
    selectedFile = key;
    allocationMap->highlight(fileBlocks.value(key));
    detailTitle->setText(key.isEmpty() ? "Directory records" : QString("%1 · User %2").arg(key.mid(2)).arg(key.left(2).toInt()));
    syncingFiles = true;
    for (int i = 0; i < fileTable->rowCount(); ++i) if (fileTable->item(i, 0)->data(Qt::UserRole).toString() == key) fileTable->selectRow(i);
    syncingFiles = false;
    if (!key.isEmpty()) mapStatus->setText(QString("User %1 · %2 · %3 blocks across all extents highlighted. Allocation is not a guarantee of content integrity.")
        .arg(key.left(2).toInt()).arg(key.mid(2)).arg(fileBlocks.value(key).size()));
    else mapStatus->setText(QString("Whole allocation space · %1 blocks · No file highlighted.").arg(mapBlocks.size()));
}

void FilesystemInspector::showFileDetails(View target) {
    if (!fileScope || selectedFile.isEmpty() || (target == View::Directory && allSlots->isChecked())) { load(target); return; }
    QJsonObject result = target == View::Blocks ? mapMetadata : lastMetadata;
    QJsonArray selected;
    if (target == View::Blocks) {
        auto numbers = fileBlocks.value(selectedFile).values(); std::sort(numbers.begin(), numbers.end());
        for (int number : numbers) selected.append(mapBlocks.at(number));
    } else selected = fileRecords.value(selectedFile);
    view = target; start = 0; block = -1;
    result["revision"] = revision; result["rows"] = selected; result["total"] = selected.size(); result["next_start"] = QJsonValue::Null;
    render(result, -1);
}

void FilesystemInspector::loadFindings() {
    if (revision.isEmpty()) { findingsStatus->setText("Reload Structure before checking findings."); return; }
    controls->setEnabled(false); findingsStatus->setText("Checking this working-image revision…");
    const auto token = revision;
    request({{"op", "filesystem_check"}, {"revision", token}}, [guard=QPointer<FilesystemInspector>(this), token](QJsonObject result, QString error) {
        if (!guard) return;
        guard->controls->setEnabled(true);
        if (!error.isEmpty() || result["revision"].toString() != token || !result["findings"].isArray() || !QStringList{"clean", "findings", "incomplete"}.contains(result["status"].toString())) {
            guard->findingsStatus->setText(error.isEmpty() ? "The filesystem check returned incomplete or stale evidence. Reload Structure." : error);
            guard->clearMap(); guard->rows = {}; guard->table->setRowCount(0); guard->updateLinks(); return;
        }
        guard->findingsRevision = token; guard->findingRows = result["findings"].toArray();
        const auto outcome = result["status"].toString();
        guard->findingsStatus->setText(outcome == "clean" ? "No inconsistencies found in the checked directory entries, extents and allocation references. This does not establish content integrity." : outcome == "incomplete" ? "Check incomplete. " + result["message"].toString() : QString("%1 findings · %2 omitted from report").arg(result["finding_count"].toInt()).arg(result["omitted"].toInt()));
        guard->findingsTable->setRowCount(0);
        for (const auto &value : guard->findingRows) {
            const auto row = value.toObject(); const int i = guard->findingsTable->rowCount(); guard->findingsTable->insertRow(i);
            QString code = row["code"].toString(); code.replace('_', ' ');
            const QStringList text{code, row["slot"].isDouble() ? QString::number(row["slot"].toInt()) : "", row["block"].isDouble() ? QString::number(row["block"].toInt()) : ""};
            for (int c = 0; c < text.size(); ++c) guard->findingsTable->setItem(i, c, new QTableWidgetItem(text[c]));
        }
        if (!guard->findingRows.isEmpty()) guard->findingsTable->selectRow(0);
    });
}
