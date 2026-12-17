// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDialog>
#include <QGridLayout>
#include <QStackedWidget>
#include <QTabBar>
#include <QShortcut>
#include <QFrame>
#include <QSignalBlocker>
#include <QFileInfo>
#include <QQueue>
#include <QTimer>
#include <QScrollBar>
#include "physical_disk_inspector.h"
#include <QFontDatabase>
#include <QFontMetricsF>
#include <QStyle>
#include <QEvent>
#include <QCheckBox>
#include <QComboBox>
#include <QFileDialog>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonObject>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QInputDialog>
#include <QPlainTextEdit>
#include <QPointer>
#include <QPushButton>
#include <QTableWidget>
#include <QVBoxLayout>
#include <functional>
#include <algorithm>

class PhysicalComparison : public QDialog {
  public:
    using Reply = std::function<void(QJsonObject, QString)>;
    using Request = std::function<void(QJsonObject, Reply)>;
    PhysicalComparison(Request request, QString original, QWidget *parent)
        : QDialog(parent), transport(std::move(request)) {
        setAttribute(Qt::WA_DeleteOnClose);
        setObjectName("physicalComparison");
        setWindowTitle("Compare Physical Captures");
        resize(1250, 820);
        setMinimumSize(820, 600);
        auto *layout = new QVBoxLayout(this);
        layout->setContentsMargins(18, 14, 18, 14);
        layout->setSpacing(12);
        auto *sources = new QHBoxLayout;
        sources->setSpacing(18);
        for (int side = 0; side < 2; ++side) {
            auto *card = new QFrame;
            card->setObjectName("physicalSourceCard");
            card->setFrameShape(QFrame::StyledPanel);
            auto *row = new QHBoxLayout(card);
            row->setContentsMargins(12, 10, 12, 10);
            paths[side] = new QLineEdit(this);
            paths[side]->hide();
            paths[side]->setObjectName(side ? "physicalRight" : "physicalLeft");
            auto *heading = new QLabel(side ? "Capture B" : "Capture A");
            heading->setObjectName(side ? "physicalCaptureBHeading" : "physicalCaptureAHeading");
            row->addWidget(heading);
            fileNames[side] = new QLabel("No capture selected");
            fileNames[side]->setTextFormat(Qt::PlainText);
            fileNames[side]->setObjectName(side ? "physicalCaptureBFilename" : "physicalCaptureAFilename");
            auto font = fileNames[side]->font(); font.setBold(true); fileNames[side]->setFont(font);
            fileNames[side]->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
            row->addWidget(fileNames[side], 1);
            browseButtons[side] = new QPushButton("Choose…");
            browseButtons[side]->setAccessibleName(side ? "Choose Capture B" : "Choose Capture A");
            row->addWidget(browseButtons[side]);
            sources->addWidget(card, 1);
            connect(browseButtons[side], &QPushButton::clicked, this, [this, side] {
                if (busy) return;
                const auto path = QFileDialog::getOpenFileName(this, "Select original capture", {},
                                                               "Disk captures (*.imd *.IMD *.td0 *.TD0 *.dmk *.DMK *.jv3 *.JV3)");
                if (!path.isEmpty()) paths[side]->setText(path);
            });
        }
        layout->addLayout(sources);
        paths[0]->setText(original);
        fileNames[0]->setText(original.isEmpty() ? "No capture selected" : QFileInfo(original).fileName());

        navigation = new QTabBar;
        navigation->setObjectName("physicalComparisonPages");
        navigation->setAccessibleName("Comparison pages");
        navigation->setExpanding(true);
        navigation->setDrawBase(true);
        for (const auto &name : {"Differences and uncertainty", "All recorded evidence", "Recorded bytes", "Physical disk information"})
            navigation->addTab(name);
        layout->addWidget(navigation);
        auto *headingRow = new QHBoxLayout;
        pageTitle = new QLabel;
        auto titleFont = pageTitle->font(); titleFont.setPointSizeF(titleFont.pointSizeF() * 1.4); titleFont.setBold(true);
        pageTitle->setFont(titleFont);
        headingRow->addWidget(pageTitle, 1);
        compareButton = new QPushButton("Compare"); compareButton->setObjectName("physicalCompareRun");
        exportButton = new QPushButton("Export evidence…");
        headingRow->addWidget(compareButton); headingRow->addWidget(exportButton);
        layout->addLayout(headingRow);
        context = new QLabel("Select a comparison entry on either evidence page.");
        context->setObjectName("physicalComparisonContext"); context->setWordWrap(true);
        layout->addWidget(context);
        stack = new QStackedWidget;
        stack->setObjectName("physicalComparisonContent");
        layout->addWidget(stack, 1);

        auto *evidencePage = new QWidget;
        auto *evidenceLayout = new QVBoxLayout(evidencePage);
        evidenceLayout->setContentsMargins(0, 0, 0, 0); evidenceLayout->setSpacing(10);
        summary = new QLabel("Choose two recordings of the same physical disk (IMD, TD0, DMK or JV3), then compare.");
        summary->setObjectName("physicalComparisonSummary");
        summary->setWordWrap(true); evidenceLayout->addWidget(summary);
        table = new QTableWidget(0, 6);
        table->setObjectName("physicalComparisonRows");
        table->setHorizontalHeaderLabels({"Kind", "Physical track", "Recorded sector ID", "Capture A", "Capture B", "Finding"});
        table->setSelectionBehavior(QAbstractItemView::SelectRows);
        table->setSelectionMode(QAbstractItemView::SingleSelection);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->verticalHeader()->hide();
        table->verticalHeader()->setDefaultSectionSize(32);
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
        table->horizontalHeader()->setStretchLastSection(true);
        evidenceLayout->addWidget(table, 1);
        explanation = new QLabel; explanation->setObjectName("physicalComparisonExplanation");
        explanation->setWordWrap(true); evidenceLayout->addWidget(explanation);
        auto *tools = new QHBoxLayout;
        technical = new QCheckBox("Show technical evidence"); technical->setObjectName("showTechnicalEvidence");
        tools->addWidget(technical); tools->addStretch();
        inspectBytes = new QPushButton("View recorded bytes →"); inspectBytes->setObjectName("physicalCompareBytes");
        inspectDisk = new QPushButton("Physical disk information →"); inspectDisk->setObjectName("physicalCompareDisks");
        tools->addWidget(inspectBytes); tools->addWidget(inspectDisk); evidenceLayout->addLayout(tools);
        details = new QPlainTextEdit; details->setReadOnly(true);
        details->setObjectName("physicalComparisonDetails"); details->setMaximumHeight(130); details->hide();
        connect(technical, &QCheckBox::toggled, details, &QWidget::setVisible);
        evidenceLayout->addWidget(details);
        auto *paging = new QHBoxLayout;
        previous = new QPushButton("Previous entries"); next = new QPushButton("Next entries");
        range = new QLabel; range->setObjectName("physicalEvidenceRange");
        paging->addWidget(previous); paging->addWidget(range); paging->addWidget(next); paging->addStretch();
        evidenceLayout->addLayout(paging); stack->addWidget(evidencePage);

        auto *bytesPage = new QWidget;
        auto *byteLayout = new QVBoxLayout(bytesPage); byteLayout->setContentsMargins(0, 0, 0, 0); byteLayout->setSpacing(10);
        auto *byteControls = new QHBoxLayout;
        fitBytes = new QCheckBox("Fit bytes to pane"); fitBytes->setObjectName("physicalFitBytes"); fitBytes->setChecked(true);
        fitBytes->setToolTip("Scale both byte views together. Large records retain scrollbars at a readable minimum size.");
        linkScroll = new QCheckBox("Link scrolling"); linkScroll->setObjectName("physicalLinkScrolling"); linkScroll->setChecked(true);
        byteControls->addWidget(fitBytes); byteControls->addWidget(linkScroll); byteControls->addStretch();
        byteControls->addWidget(new QLabel("Observations are selected independently"));
        byteLayout->addLayout(byteControls);
        auto *bytePanes = new QHBoxLayout; bytePanes->setSpacing(18);
        auto *diskPage = new QWidget;
        auto *diskLayout = new QHBoxLayout(diskPage); diskLayout->setContentsMargins(0, 0, 0, 0); diskLayout->setSpacing(18);
        for (int side = 0; side < 2; ++side) {
            auto *bytePane = new QWidget;
            bytePane->setObjectName(side ? "physicalRightBytesPane" : "physicalLeftBytesPane");
            byteLayouts[side] = new QVBoxLayout(bytePane); byteLayouts[side]->setContentsMargins(0, 0, 0, 0);
            bytePanes->addWidget(bytePane, 1);
            auto *diskPane = new QWidget;
            diskPane->setObjectName(side ? "physicalRightPane" : "physicalLeftPane");
            diskLayouts[side] = new QVBoxLayout(diskPane); diskLayouts[side]->setContentsMargins(0, 0, 0, 0);
            diskLayout->addWidget(diskPane, 1);
        }
        byteLayout->addLayout(bytePanes, 1); stack->addWidget(bytesPage); stack->addWidget(diskPage);
        clearPanes();
        auto *footer = new QHBoxLayout;
        backPage = new QPushButton("←"); backPage->setAccessibleName("Previous comparison page"); backPage->setObjectName("physicalPreviousPage");
        nextPage = new QPushButton("→"); nextPage->setAccessibleName("Next comparison page"); nextPage->setObjectName("physicalNextPage");
        pageNumber = new QLabel;
        footer->addWidget(backPage); footer->addWidget(pageNumber); footer->addWidget(nextPage);
        footer->addSpacing(10); footer->addWidget(new QLabel("Ctrl + ← / →")); footer->addStretch();
        footer->addWidget(new QLabel("Read-only · Originals unchanged"));
        auto *close = new QPushButton("Close"); footer->addWidget(close); layout->addLayout(footer);
        connect(close, &QPushButton::clicked, this, &QDialog::close);
        connect(backPage, &QPushButton::clicked, this, [this] { cyclePage(-1); });
        connect(nextPage, &QPushButton::clicked, this, [this] { cyclePage(1); });
#ifdef Q_OS_MACOS
        const auto control = Qt::META; // Physical Control key; Qt CTRL maps to Command on macOS.
#else
        const auto control = Qt::CTRL;
#endif
        for (auto pair : {qMakePair(QKeySequence(control | Qt::Key_Left), -1),
                          qMakePair(QKeySequence(control | Qt::Key_Right), 1),
                          qMakePair(QKeySequence(control | Qt::Key_Tab), 1),
                          qMakePair(QKeySequence(control | Qt::SHIFT | Qt::Key_Tab), -1)}) {
            auto *shortcut = new QShortcut(pair.first, this);
            shortcut->setContext(Qt::WidgetWithChildrenShortcut);
            connect(shortcut, &QShortcut::activated, this, [this, step=pair.second] { cyclePage(step); });
        }
        connect(navigation, &QTabBar::currentChanged, this, [this](int index) { showPage(index); });
        connect(inspectBytes, &QPushButton::clicked, this, [this] { navigation->setCurrentIndex(2); });
        connect(inspectDisk, &QPushButton::clicked, this, [this] { navigation->setCurrentIndex(3); });
        connect(fitBytes, &QCheckBox::toggled, this, [this] { scheduleFit(); });
        connect(compareButton, &QPushButton::clicked, this, [this] { run(); });
        connect(previous, &QPushButton::clicked, this, [this] { page(std::max(0, start - 32)); });
        connect(next, &QPushButton::clicked, this, [this] { page(start + rows.size()); });
        connect(table, &QTableWidget::itemSelectionChanged, this, [this] { selection(); });
        connect(table, &QTableWidget::cellDoubleClicked, this, [this](int, int) { if (!activeRow.isEmpty()) navigation->setCurrentIndex(2); });
        connect(exportButton, &QPushButton::clicked, this, [this] { exportReport(); });
        for (auto *path : paths) connect(path, &QLineEdit::textChanged, this, [this] {
            for (int side = 0; side < 2; ++side)
                fileNames[side]->setText(paths[side]->text().isEmpty() ? "No capture selected" : QFileInfo(paths[side]->text()).fileName());
            clearPanes(); activeRow = {}; token.clear(); rows = {}; table->setRowCount(0);
            offsets[0] = offsets[1] = 0; selectedRecords[0] = selectedRecords[1] = -1;
            details->clear(); explanation->clear(); range->clear();
            context->setText("Select a comparison entry on either evidence page.");
            summary->setText("Source changed. Compare again to refresh the evidence."); enable();
        });
        showPage(0); enable();
    }

  private:
    void cyclePage(int step) {
        if (!busy) navigation->setCurrentIndex((navigation->currentIndex() + step + 4) % 4);
    }
    void showPage(int index) {
        pageTitle->setText(navigation->tabText(index));
        pageNumber->setText(QString("Page %1 of 4").arg(index + 1));
        context->setVisible(index >= 2);
        stack->setCurrentIndex(index < 2 ? 0 : index - 1);
        if (index < 2) {
            const bool changed = evidenceMode != index;
            evidenceMode = index;
            table->setColumnHidden(3, index == 0); table->setColumnHidden(4, index == 0);
            if (changed && !token.isEmpty()) page(offsets[index]);
        } else renderPanes();
        scheduleFit();
    }
    void enable() {
        navigation->setEnabled(!busy); backPage->setEnabled(!busy); nextPage->setEnabled(!busy);
        for (int side = 0; side < 2; ++side) { paths[side]->setEnabled(!busy); browseButtons[side]->setEnabled(!busy); }
        compareButton->setEnabled(!busy && !paths[0]->text().isEmpty() && !paths[1]->text().isEmpty());
        table->setEnabled(!busy);
        previous->setEnabled(!busy && !token.isEmpty() && start > 0);
        next->setEnabled(!busy && !token.isEmpty() && start + rows.size() < total);
        exportButton->setEnabled(!busy && !token.isEmpty());
        inspectBytes->setEnabled(!busy && !activeRow.isEmpty());
        inspectDisk->setEnabled(!busy && !activeRow.isEmpty());
    }
    void send(QJsonObject fields, std::function<void(QJsonObject)> accept) {
        busy = true;
        enable();
        const QPointer<PhysicalComparison> guard(this);
        request(std::move(fields), [guard, accept](QJsonObject result, QString error) {
            if (!guard)
                return;
            guard->busy = false;
            if (!error.isEmpty()) {
                guard->summary->setText(error);
                guard->context->setText(error);
                guard->clearPanes();
                guard->token.clear();
                guard->activeRow = {};
                guard->rows = {};
                guard->table->setRowCount(0);
                guard->details->clear();
                guard->explanation->clear();
            } else
                accept(std::move(result));
            if (guard)
                guard->enable();
        });
    }
    void run() {
        clearPanes();
        token.clear(); activeRow = {};
        offsets[0] = offsets[1] = 0; selectedRecords[0] = selectedRecords[1] = -1;
        rows = {};
        table->setRowCount(0);
        details->clear();
        explanation->clear();
        summary->setText("Comparing original capture evidence…");
        send({{"op", "physical_compare"}, {"left", paths[0]->text()}, {"right", paths[1]->text()}},
             [this](QJsonObject result) {
                 token = result["token"].toString();
                 total = result["total"].toInt();
                 counts = result["counts"].toObject();
                 provenance = result;
                 page(0);
             });
    }
    static QString statusName(const QString &value) {
        if (value == "equal")
            return "Matching observations";
        if (value == "different")
            return "Different evidence";
        if (value == "absent")
            return "Absent record";
        if (value == "unavailable")
            return "Payload unavailable";
        if (value == "metadata_unavailable")
            return "Metadata unavailable";
        if (value == "ambiguous")
            return "Ambiguous observations";
        return value;
    }
    static QString captureSummary(const QJsonObject &row, int side) {
        if (row["kind"] == "track") {
            const int count = row["sector_counts"].toArray().at(side).toInt();
            return count ? QString("%1 recorded sectors").arg(count) : "No recorded sectors";
        }
        const auto groups = row["observations"].toArray();
        const auto observations = groups.at(side).toArray();
        const int count = row["observation_counts"].toArray().at(side).toInt();
        if (!count) return "Absent record";
        if (count > 1) return QString("%1 observations").arg(count);
        const auto observation = observations.at(0).toObject();
        if (!observation["available"].toBool()) {
            const auto record = observation.contains("dmk") ? observation["dmk"] : observation["jv3"];
            const int stored = record.toObject()["stored_bytes"].toInt();
            return stored ? QString("Partial · %1 bytes").arg(stored) : "Payload unavailable";
        }
        return QString("%1 bytes%2").arg(observation["size"].toInt()).arg(observation["crc_error"].toBool() ? " · Recorded error" : "");
    }
    static QString address(QJsonArray fields) {
        QStringList parts;
        for (auto value : fields)
            parts << (value.isNull() ? QString("—") : QString::number(value.toInt()));
        return parts.join('/');
    }
    void page(int offset) {
        send({{"op", "physical_compare_page"},
              {"token", token},
              {"start", offset},
              {"differences_only", evidenceMode == 0}},
             [this](QJsonObject result) {
                 start = result["start"].toInt(); offsets[evidenceMode] = start;
                 total = result["total"].toInt();
                 rows = result["rows"].toArray();
                 const QSignalBlocker block(table);
                 table->setRowCount(0);
                 for (auto value : rows) {
                     auto row = value.toObject();
                     int i = table->rowCount();
                     table->insertRow(i);
                     QStringList cells{row["kind"].toString(), address(row["address"].toArray()),
                                       address(row["id"].toArray()),
                                       captureSummary(row, 0), captureSummary(row, 1),
                                       statusName(row["status"].toString())};
                     for (int c = 0; c < 6; ++c)
                         table->setItem(i, c, new QTableWidgetItem(cells[c]));
                 }
                 const int differences = counts["different"].toInt() + counts["absent"].toInt();
                 const int uncertain = counts["unavailable"].toInt() +
                                       counts["metadata_unavailable"].toInt() +
                                       counts["ambiguous"].toInt();
                 const QString finding =
                     differences
                         ? QString("Differences were found in %1 track or sector entries.")
                               .arg(differences)
                         : "No differences were established in the entries that could be compared.";
                 QString message = QString("%1 differences · %2 uncertain entries. Select a row to inspect both captures.").arg(differences).arg(uncertain);
                 const auto sources = provenance["sources"].toArray();
                 for (int side = 0; side < sources.size(); ++side) {
                     const auto notes = sources[side].toObject()["summary"].toObject()["findings"].toArray();
                     if (!notes.isEmpty())
                         message += QString("\nCapture %1 — %2").arg(side ? "B" : "A", notes.first().toString());
                 }
                 summary->setText(message);
                 summary->setToolTip(finding+" Neither recording is automatically preferred.");
                 range->setText(rows.isEmpty() ? "No entries" : QString("%1–%2 of %3 entries").arg(start + 1).arg(start + rows.size()).arg(total));
                 if (!rows.isEmpty()) {
                     int selected = 0;
                     for (int i = 0; i < rows.size(); ++i)
                         if (rows[i].toObject()["index"].toInt() == selectedRecords[evidenceMode]) selected = i;
                     table->selectRow(selected);
                 }
                 selection();
             });
    }
    void selection() {
        int index = table->currentRow();
        if (index >= 0 && index < rows.size()) {
            auto detail = rows[index].toObject();
            selectedRecords[evidenceMode] = detail["index"].toInt();
            if (activeRow["index"] != detail["index"] || activeRow.isEmpty()) { clearPanes(); activeRow = detail; }
            context->setText(QString("%1 · Track %2%3").arg(detail["kind"].toString(), address(detail["address"].toArray()),
                detail["id"].toArray().isEmpty() ? QString() : " · Sector " + address(detail["id"].toArray())));
            detail["sources"] = provenance["sources"];
            details->setPlainText(
                QString::fromUtf8(QJsonDocument(detail).toJson(QJsonDocument::Indented)));
            QStringList findings;
            for (auto value : detail["findings"].toArray())
                findings << value.toString();
            QString next;
            const auto state = detail["status"].toString();
            if (state == "different")
                next = "View the recorded bytes from both captures. A difference alone does "
                       "not tell us which copy is correct.";
            else if (state == "equal")
                next = "The available observations match. This does not prove the original data "
                       "was read correctly.";
            else if (state == "absent")
                next = "An entry was recorded in only one copy. This does not establish why the "
                       "other capture lacks it.";
            else if (state == "metadata_unavailable" && detail["payload_equal"].toBool())
                next = "The missing recording details keep this entry uncertain.";
            else
                next = "There is not enough comparable evidence to decide whether this part of the "
                       "disk matches. No missing bytes or addresses have been guessed.";
            explanation->setText(findings.join(" "));
            explanation->setToolTip(next);
            explanation->setText(findings.join(" ") + (findings.isEmpty() ? QString() : "\n") + next);
        }
        renderPanes();
        enable();
    }
    void prepareHex(QPlainTextEdit *hex){
        hex->viewport()->installEventFilter(this);
        connect(hex,&QPlainTextEdit::textChanged,this,[this]{scheduleFit();});
        scheduleFit();
    }
    bool eventFilter(QObject *watched,QEvent *event) override{
        if(event->type()==QEvent::Resize)scheduleFit();
        return QDialog::eventFilter(watched,event);
    }
    void scheduleFit(){
        if(fitPending)return;
        fitPending=true;QTimer::singleShot(0,this,[this]{fitPending=false;fitHexViews();});
    }
    void fitHexViews(){
        auto font=QFontDatabase::systemFont(QFontDatabase::FixedFont);
        if(fitBytes->isChecked()){
            qreal size=24;
            for(;size>9;size-=0.5){
                font.setPointSizeF(size);bool fits=true;
                for(auto *hex:hexViews)if(hex){
                    QFontMetricsF metrics(font,hex->viewport());
                    int columns=0;const auto lines=hex->toPlainText().split('\n');
                    for(const auto &line:lines)columns=std::max(columns,int(line.size()));
                    const int reserve=hex->style()->pixelMetric(QStyle::PM_ScrollBarExtent)+12;
                    if(metrics.horizontalAdvance(QString(columns,'0'))>hex->contentsRect().width()-reserve ||
                       metrics.lineSpacing()*lines.size()>hex->contentsRect().height()-reserve)fits=false;
                }
                if(fits)break;
            }
            font.setPointSizeF(size);
        }
        for(auto *hex:hexViews)if(hex && hex->font()!=font){hex->setFont(font);hex->document()->setDefaultFont(font);QTextCursor cursor(hex->document());cursor.select(QTextCursor::Document);QTextCharFormat format;format.setFont(font);cursor.mergeCharFormat(format);}
    }
    static void clearLayout(QLayout *layout){
        while(auto *item=layout->takeAt(0)){
            if(item->layout())clearLayout(item->layout());
            delete item->widget();delete item;
        }
    }
    void clearPanes(){
        ++generation; bytesBuilt = disksBuilt = false;
        for(int side=0;side<2;++side){
            clearLayout(byteLayouts[side]); clearLayout(diskLayouts[side]);
            byteLayouts[side]->addWidget(new QLabel("Select an entry on either evidence page to view recorded bytes."));
            byteLayouts[side]->addStretch();
            diskLayouts[side]->addWidget(new QLabel("Select an entry on either evidence page to inspect its original capture."));
            diskLayouts[side]->addStretch();
            hexViews[side]=nullptr; diskHexViews[side]=nullptr;
            payloads[side].clear(); payloadReady[side]=false;
        }
    }
    static QString hexText(const QByteArray &data){
        QString text;
        for(int offset=0;offset<data.size();offset+=16){
            text+=QString("%1  ").arg(offset,8,16,QChar('0'));
            for(int i=offset;i<std::min(offset+16,int(data.size()));++i)text+=QString("%1 ").arg(static_cast<unsigned char>(data[i]),2,16,QChar('0'));
            text+='\n';
        }
        return text;
    }
    void markDifferences(){
        if(!payloadReady[0] || !payloadReady[1])return;
        for(int side=0;side<2;++side){
            if(!hexViews[side])continue;
            QList<QTextEdit::ExtraSelection> highlights;
            for(int i=0;i<payloads[side].size();++i)if(i>=payloads[1-side].size() || payloads[side][i]!=payloads[1-side][i]){
                QTextEdit::ExtraSelection mark;mark.cursor=hexViews[side]->textCursor();
                mark.cursor.setPosition((i/16)*59+10+(i%16)*3);mark.cursor.movePosition(QTextCursor::Right,QTextCursor::KeepAnchor,2);
                mark.format.setBackground(QColor("#8a4b00"));mark.format.setForeground(Qt::white);highlights.append(mark);
            }
            hexViews[side]->setExtraSelections(highlights);
        }
    }
    static QString incompleteText(const QJsonObject &result) {
        if (!result["partial"].toBool()) return "Payload unavailable. No bytes have been filled in.";
        const auto data = QByteArray::fromBase64(result["data"].toString().toLatin1());
        return QString("Partial payload · %1 bytes recorded.\n").arg(data.size()) + hexText(data);
    }
    void loadObservation(int side,int observation,int version,QJsonObject row){
        const QPointer<PhysicalComparison> guard(this);
        const int serial = ++observationSerial[side];
        request({{"op","physical_compare_sector"},{"token",token},{"row",row["index"]},{"side",side},{"observation",observation}},
            [guard,side,version,serial](QJsonObject result,QString error){
                if(!guard || guard->generation!=version || guard->observationSerial[side]!=serial)return;
                auto *hex=guard->hexViews[side];if(!hex)return;
                guard->payloadReady[side]=false;
                if(!error.isEmpty()){hex->setPlainText(error);return;}
                if(!result["available"].toBool()){hex->setPlainText(incompleteText(result));return;}
                guard->payloads[side]=QByteArray::fromBase64(result["data"].toString().toLatin1());
                guard->payloadReady[side]=true;hex->setPlainText(hexText(guard->payloads[side]));guard->markDifferences();
            });
    }
    void renderPanes(){
        const int pageIndex = navigation->currentIndex();
        if (pageIndex < 2 || token.isEmpty() || activeRow.isEmpty()) return;
        const bool diskMode = pageIndex == 3;
        if (diskMode ? disksBuilt : bytesBuilt) return;
        if (diskMode) disksBuilt = true; else bytesBuilt = true;
        const auto row = activeRow; const int version = generation; const auto comparedToken = token;
        for(int side=0;side<2;++side){
            auto *paneLayout = diskMode ? diskLayouts[side] : byteLayouts[side];
            clearLayout(paneLayout);
            auto *title=new QHBoxLayout;title->addWidget(new QLabel(side?"Capture B":"Capture A"));
            auto *name=new QLabel(QFileInfo(paths[side]->text()).fileName());name->setObjectName(side?"physicalCaptureBResult":"physicalCaptureAResult");
            auto nameFont=name->font();nameFont.setBold(true);name->setFont(nameFont);name->setTextFormat(Qt::PlainText);name->setSizePolicy(QSizePolicy::Ignored,QSizePolicy::Preferred);title->addWidget(name,1);paneLayout->addLayout(title);
            if(!diskMode){
                const int count=row[row["kind"]=="track"?"sector_counts":"observation_counts"].toArray()[side].toInt();
                auto *picker=new QComboBox;picker->setObjectName(side?"physicalRightObservation":"physicalLeftObservation");
                const auto type = provenance["sources"].toArray().at(side).toObject()["container"].toString();
                const QString order = type == "dmk" ? "Track offset order" : type == "jv3" ? "Descriptor order" : "Scan order";
                for(int i=0;i<count;++i)picker->addItem(QString("%1 · observation %2%3").arg(order).arg(i+1).arg(count>1?" — unpaired":""));
                paneLayout->addWidget(picker);picker->setEnabled(count>1);
                auto *hex=new QPlainTextEdit;hex->setObjectName(side?"physicalRightBytes":"physicalLeftBytes");hex->setReadOnly(true);hex->setLineWrapMode(QPlainTextEdit::NoWrap);hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));hexViews[side]=hex;prepareHex(hex);paneLayout->addWidget(hex,1);
                if(!count){hex->setPlainText("No recorded observation exists in this capture.");continue;}
                hex->setPlainText("Reading original bytes…");
                connect(picker,&QComboBox::currentIndexChanged,this,[this,side,version,row](int i){for(auto *hex:hexViews)if(hex)hex->setExtraSelections({});payloadReady[side]=false;loadObservation(side,i,version,row);});
                loadObservation(side,0,version,row);
            }else{
                auto *loading=new QLabel("Reading source inventory…");paneLayout->addWidget(loading);
                const QPointer<PhysicalComparison> guard(this);
                request({{"op","physical_compare_inspector"},{"token",comparedToken},{"side",side},{"row",row["index"]}},[guard,side,version,comparedToken,loading](QJsonObject result,QString error){
                    if(!guard || guard->generation!=version)return;
                    if(!error.isEmpty()){loading->setText(error);return;}
                    delete loading;
                    const auto fetch=[guard,side,version,comparedToken](QJsonObject fields,Reply reply){
                        if(!guard || guard->generation!=version)return;
                        fields["op"]="physical_compare_inspector";fields["token"]=comparedToken;fields["side"]=side;guard->request(fields,std::move(reply));
                    };
                    auto *inspector=new PhysicalDiskInspector(result,fetch,[guard,side,version,fetch](QJsonObject fields,QString,QWidget *){
                        fetch(fields,[guard,side,version](QJsonObject result,QString error){
                            if(!guard || guard->generation!=version)return;
                            if(!guard->diskHexViews[side]){auto *hex=new QPlainTextEdit;hex->setReadOnly(true);hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));hex->setLineWrapMode(QPlainTextEdit::NoWrap);guard->diskHexViews[side]=hex;hex->setMaximumHeight(180);guard->diskLayouts[side]->addWidget(hex,1);}
                            guard->diskHexViews[side]->setPlainText(!error.isEmpty()?error:result["available"].toBool()?hexText(QByteArray::fromBase64(result["data"].toString().toLatin1())):incompleteText(result));
                        });
                    },guard->diskLayouts[side]->parentWidget(),false,true);
                    guard->diskLayouts[side]->addWidget(inspector,1);
                });
            }
        }
        if(!diskMode && hexViews[0] && hexViews[1])for(int side=0;side<2;++side)
            connect(hexViews[side]->verticalScrollBar(), &QScrollBar::valueChanged, this, [this, side](int value) {
                if (linkScroll->isChecked() && hexViews[1-side]) hexViews[1-side]->verticalScrollBar()->setValue(value);
            });
    }
    void exportReport() {
        QString selected;
        auto path = QFileDialog::getSaveFileName(
            this, "Export physical comparison evidence", "physical-comparison.json",
            "JSON report (*.json);;Text report (*.txt)", &selected);
        if (path.isEmpty())
            return;
        send({{"op", "physical_compare_report"},
              {"token", token},
              {"destination", path},
              {"format", selected.startsWith("Text") ? "txt" : "json"}},
             [this](QJsonObject result) {
                 summary->setText("Evidence exported to " + result["destination"].toString());
             });
    }
    QVBoxLayout *byteLayouts[2], *diskLayouts[2];
    QPlainTextEdit *diskHexViews[2] = {nullptr, nullptr};
    QTabBar *navigation;
    QStackedWidget *stack;
    QLabel *pageTitle, *pageNumber, *context, *range;
    QPushButton *browseButtons[2], *inspectBytes, *inspectDisk, *backPage, *nextPage;
    QCheckBox *technical, *linkScroll;
    QJsonObject activeRow;
    int evidenceMode = 0;
    int offsets[2] = {0, 0}, selectedRecords[2] = {-1, -1};
    bool bytesBuilt = false, disksBuilt = false;
    QPlainTextEdit *hexViews[2]={nullptr,nullptr};
    QByteArray payloads[2];
    bool payloadReady[2]={false,false};
    int observationSerial[2]={0,0};
    int generation=0;
    bool fitPending=false;
    QCheckBox *fitBytes;
    void request(QJsonObject fields,Reply reply){
        pending.enqueue(qMakePair(std::move(fields),std::move(reply)));pump();
    }
    void pump(){
        if(inFlight || pending.isEmpty())return;
        inFlight=true;auto item=pending.dequeue();const QPointer<PhysicalComparison> guard(this);
        transport(std::move(item.first),[guard,reply=std::move(item.second)](QJsonObject result,QString error){
            if(!guard)return;
            reply(std::move(result),std::move(error));
            if(!guard)return;
            guard->inFlight=false;QTimer::singleShot(0,guard,[guard]{if(guard)guard->pump();});
        });
    }
    QQueue<QPair<QJsonObject,Reply>> pending;
    bool inFlight=false;
    Request transport;
    QLineEdit *paths[2];
    QLabel *fileNames[2];
    QPushButton *compareButton, *previous, *next, *exportButton;
    QLabel *summary, *explanation;
    QTableWidget *table;
    QPlainTextEdit *details;
    QString token;
    QJsonArray rows;
    QJsonObject counts, provenance;
    int start = 0, total = 0;
    bool busy = false;
};
