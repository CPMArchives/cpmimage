// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDialog>
#include <QGridLayout>
#include <QSplitter>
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
        resize(1250, 850);
        auto *layout = new QVBoxLayout(this);
        layout->setContentsMargins(10,10,10,10);layout->setSpacing(4);
        auto *notice =
            new QLabel("Choose two IMD or TD0 recordings of the same physical disk. "
                       "Workbench shows where their tracks and recorded sector bytes differ. "
                       "This helps investigate conflicting copies; it does not choose a good copy "
                       "or repair either one. "
                       "To compare files on different disks, use Compare Images instead.");
        notice->setToolTip(notice->text());
        notice->setText("Compare original IMD / TD0 recordings of the same disk. Sources stay unchanged.");
        notice->setWordWrap(true);
        layout->addWidget(notice);
        auto *sources = new QHBoxLayout;
        for (int side = 0; side < 2; ++side) {
            auto *column = new QVBoxLayout;
            column->setContentsMargins(0,0,0,0);column->setSpacing(4);
            auto *row = new QHBoxLayout;
            paths[side] = new QLineEdit(this);paths[side]->hide();
            paths[side]->setObjectName(side ? "physicalRight" : "physicalLeft");
            auto *heading=new QLabel(side ? "Capture B" : "Capture A");
            heading->setObjectName(side ? "physicalCaptureBHeading" : "physicalCaptureAHeading");

            row->addWidget(heading);
            auto *browse = new QPushButton("Choose…");
            browse->setAccessibleName(side ? "Choose Capture B" : "Choose Capture A");
            row->addWidget(browse);
            fileNames[side]=new QLabel("No capture selected");fileNames[side]->setTextFormat(Qt::PlainText);
            fileNames[side]->setObjectName(side?"physicalCaptureBFilename":"physicalCaptureAFilename");
            auto filenameFont=fileNames[side]->font();filenameFont.setBold(true);fileNames[side]->setFont(filenameFont);
            fileNames[side]->setSizePolicy(QSizePolicy::Ignored,QSizePolicy::Preferred);row->addWidget(fileNames[side],1);
            column->addLayout(row);
            sources->addLayout(column,1);
            connect(browse, &QPushButton::clicked, this, [this, side] {
                if (busy)
                    return;
                auto path = QFileDialog::getOpenFileName(this, "Select original capture", {},
                                                         "Disk captures (*.imd *.IMD *.td0 *.TD0)");
                if (!path.isEmpty())
                    paths[side]->setText(path);
            });
        }
        layout->addLayout(sources);
        paths[0]->setText(original);
        fileNames[0]->setText(original.isEmpty()?"No capture selected":original.section('/',-1));
        for (auto *path : paths)
            connect(path, &QLineEdit::textChanged, this, [this] {
                for(int side=0;side<2;++side)fileNames[side]->setText(paths[side]->text().isEmpty()?"No capture selected":paths[side]->text().section('/',-1));
                clearPanes();
                token.clear();
                rows = {};
                table->setRowCount(0);
                details->clear();
                explanation->clear();
                summary->setText("Source changed. Compare again to refresh the evidence.");
                enable();
            });
        auto *controls = new QHBoxLayout;
        compareButton = new QPushButton("Compare captures");
        compareButton->setObjectName("physicalCompareRun");
        previous = new QPushButton("Previous");
        next = new QPushButton("Next");
        exportButton = new QPushButton("Export evidence…");
        filter = new QComboBox;
        filter->setObjectName("physicalEvidenceFilter");
        filter->addItem("Differences and uncertainty", true);
        filter->addItem("All recorded evidence", false);
        controls->addWidget(compareButton);
        controls->addWidget(filter);
        controls->addStretch();
        controls->addWidget(previous);
        controls->addWidget(next);
        controls->addWidget(exportButton);
        layout->addLayout(controls);
        summary = new QLabel(
            "Choose two captures to compare their track layouts and recorded sector data.");
        summary->setWordWrap(true);
        layout->addWidget(summary);
        table = new QTableWidget(0, 4);
        table->setObjectName("physicalComparisonRows");
        table->setHorizontalHeaderLabels(
            {"Record", "Physical track", "Recorded sector ID", "Finding"});
        table->setSelectionBehavior(QAbstractItemView::SelectRows);
        table->setSelectionMode(QAbstractItemView::SingleSelection);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
        table->horizontalHeader()->setStretchLastSection(true);
        auto *splitter=new QSplitter(Qt::Vertical);splitter->setObjectName("physicalComparisonSplitter");splitter->setChildrenCollapsible(false);
        table->setMinimumHeight(85);splitter->addWidget(table);
        auto *inspection=new QWidget;auto *inspectionLayout=new QVBoxLayout(inspection);inspectionLayout->setContentsMargins(0,0,0,0);inspectionLayout->setSpacing(4);
        splitter->addWidget(inspection);splitter->setStretchFactor(0,0);splitter->setStretchFactor(1,1);splitter->setSizes({110,550});
        layout->addWidget(splitter,1);
        explanation = new QLabel;
        explanation->setObjectName("physicalComparisonExplanation");
        explanation->setWordWrap(true);
        inspectionLayout->addWidget(explanation);
        auto *technical = new QCheckBox("Show technical evidence");
        technical->setObjectName("showTechnicalEvidence");

        details = new QPlainTextEdit;
        details->setReadOnly(true);
        details->setObjectName("physicalComparisonDetails");
        details->hide();
        connect(technical, &QCheckBox::toggled, details, &QWidget::setVisible);
        details->setMaximumHeight(95);
        inspectionLayout->addWidget(details);
        auto *views = new QHBoxLayout;
        bytesButton=new QPushButton("Recorded bytes");bytesButton->setObjectName("physicalCompareBytes");
        diskButton=new QPushButton("Physical disk information");diskButton->setObjectName("physicalCompareDisks");
        for(auto *button:{bytesButton,diskButton}){button->setCheckable(true);views->addWidget(button);}
        bytesButton->setChecked(true);
        connect(bytesButton,&QPushButton::clicked,this,[this]{diskMode=false;selection();});
        connect(diskButton,&QPushButton::clicked,this,[this]{diskMode=true;selection();});
        fitBytes=new QCheckBox("Fit bytes to pane");fitBytes->setObjectName("physicalFitBytes");fitBytes->setChecked(true);
        fitBytes->setToolTip("Scale both byte views together. Large records retain scrollbars at a readable minimum size.");
        connect(fitBytes,&QCheckBox::toggled,this,[this]{scheduleFit();});
        views->addWidget(fitBytes);views->addStretch();views->addWidget(technical);
        inspectionLayout->addLayout(views);
        auto *panes=new QHBoxLayout;
        for(int side=0;side<2;++side){
            auto *pane=new QWidget;pane->setObjectName(side?"physicalRightPane":"physicalLeftPane");
            paneLayouts[side]=new QVBoxLayout(pane);paneLayouts[side]->setContentsMargins(0,0,0,0);paneLayouts[side]->setSpacing(4);
            panes->addWidget(pane,1);
        }
        inspectionLayout->addLayout(panes,1);
        auto *close=new QPushButton("Close");auto *footer=new QHBoxLayout;footer->addStretch();footer->addWidget(close);layout->addLayout(footer);
        connect(close,&QPushButton::clicked,this,&QDialog::close);
        connect(compareButton, &QPushButton::clicked, this, [this] { run(); });
        connect(filter, &QComboBox::currentIndexChanged, this, [this] {
            if (!busy && !token.isEmpty())
                page(0);
        });
        connect(previous, &QPushButton::clicked, this, [this] { page(std::max(0, start - 32)); });
        connect(next, &QPushButton::clicked, this, [this] { page(start + rows.size()); });
        connect(table, &QTableWidget::itemSelectionChanged, this, [this] { selection(); });
        connect(exportButton, &QPushButton::clicked, this, [this] { exportReport(); });
        enable();
    }

  private:
    void enable() {
        filter->setEnabled(!busy);
        for (auto *path : paths)
            path->setEnabled(!busy);
        compareButton->setEnabled(!busy);
        previous->setEnabled(!busy && !token.isEmpty() && start > 0);
        next->setEnabled(!busy && !token.isEmpty() && start + rows.size() < total);
        exportButton->setEnabled(!busy && !token.isEmpty());
        for(auto *button:{bytesButton,diskButton})button->setEnabled(!busy && !token.isEmpty() && table->currentRow()>=0 && table->currentRow()<rows.size());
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
                guard->clearPanes();
                guard->token.clear();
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
        token.clear();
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
    static QString address(QJsonArray fields) {
        QStringList parts;
        for (auto value : fields)
            parts << QString::number(value.toInt());
        return parts.join('/');
    }
    void page(int offset) {
        send({{"op", "physical_compare_page"},
              {"token", token},
              {"start", offset},
              {"differences_only", filter->currentData().toBool()}},
             [this](QJsonObject result) {
                 start = result["start"].toInt();
                 total = result["total"].toInt();
                 rows = result["rows"].toArray();
                 table->setRowCount(0);
                 for (auto value : rows) {
                     auto row = value.toObject();
                     int i = table->rowCount();
                     table->insertRow(i);
                     QStringList cells{row["kind"].toString(), address(row["address"].toArray()),
                                       address(row["id"].toArray()),
                                       statusName(row["status"].toString())};
                     for (int c = 0; c < 4; ++c)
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
                 summary->setText(QString("%1 differences · %2 uncertain entries. Select a row to inspect both captures.").arg(differences).arg(uncertain));
                 summary->setToolTip(finding+" Neither recording is automatically preferred.");
                 if (!rows.isEmpty())
                     table->selectRow(0);
             });
    }
    void selection() {
        int index = table->currentRow();
        if (index >= 0 && index < rows.size()) {
            auto detail = rows[index].toObject();
            detail["sources"] = provenance["sources"];
            details->setPlainText(
                QString::fromUtf8(QJsonDocument(detail).toJson(QJsonDocument::Indented)));
            QStringList findings;
            for (auto value : detail["findings"].toArray())
                findings << value.toString();
            QString next;
            const auto state = detail["status"].toString();
            if (state == "different")
                next = "View the recorded bytes from either copy below. A difference alone does "
                       "not tell us which copy is correct.";
            else if (state == "equal")
                next = "The available observations match. This does not prove the original data "
                       "was read correctly.";
            else if (state == "absent")
                next = "An entry was recorded in only one copy. This does not establish why the "
                       "other capture lacks it.";
            else
                next = "There is not enough comparable evidence to decide whether this part of the "
                       "disk matches. No missing bytes or addresses have been guessed.";
            explanation->setText(findings.join(" "));
            explanation->setToolTip(next);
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
        ++generation;
        for(int side=0;side<2;++side){
            clearLayout(paneLayouts[side]);
            hexViews[side]=nullptr;payloads[side].clear();payloadReady[side]=false;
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
    void loadObservation(int side,int observation,int version,QJsonObject row){
        const QPointer<PhysicalComparison> guard(this);
        request({{"op","physical_compare_sector"},{"token",token},{"row",row["index"]},{"side",side},{"observation",observation}},
            [guard,side,version](QJsonObject result,QString error){
                if(!guard || guard->generation!=version)return;
                auto *hex=guard->hexViews[side];if(!hex)return;
                guard->payloadReady[side]=false;
                if(!error.isEmpty()){hex->setPlainText(error);return;}
                if(!result["available"].toBool()){hex->setPlainText("Payload unavailable; no bytes have been filled in.");return;}
                guard->payloads[side]=QByteArray::fromBase64(result["data"].toString().toLatin1());
                guard->payloadReady[side]=true;hex->setPlainText(hexText(guard->payloads[side]));guard->markDifferences();
            });
    }
    void renderPanes(){
        clearPanes();bytesButton->setChecked(!diskMode);diskButton->setChecked(diskMode);
        const int selected=table->currentRow();if(token.isEmpty() || selected<0 || selected>=rows.size())return;
        const auto row=rows[selected].toObject();const int version=generation;const auto comparedToken=token;
        for(int side=0;side<2;++side){
            auto *title=new QHBoxLayout;title->addWidget(new QLabel(side?"Capture B":"Capture A"));
            auto *name=new QLabel(paths[side]->text().section('/',-1));name->setObjectName(side?"physicalCaptureBResult":"physicalCaptureAResult");
            auto nameFont=name->font();nameFont.setBold(true);name->setFont(nameFont);name->setTextFormat(Qt::PlainText);name->setSizePolicy(QSizePolicy::Ignored,QSizePolicy::Preferred);title->addWidget(name,1);paneLayouts[side]->addLayout(title);
            if(!diskMode){
                const int count=row[row["kind"]=="track"?"sector_counts":"observation_counts"].toArray()[side].toInt();
                auto *picker=new QComboBox;picker->setObjectName(side?"physicalRightObservation":"physicalLeftObservation");
                for(int i=0;i<count;++i)picker->addItem(QString("Recorded observation %1%2").arg(i+1).arg(count>1?" — scan order; records are not paired":""));
                paneLayouts[side]->addWidget(picker);picker->setEnabled(count>1);
                auto *hex=new QPlainTextEdit;hex->setObjectName(side?"physicalRightBytes":"physicalLeftBytes");hex->setReadOnly(true);hex->setLineWrapMode(QPlainTextEdit::NoWrap);hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));hexViews[side]=hex;prepareHex(hex);paneLayouts[side]->addWidget(hex,1);
                if(!count){hex->setPlainText("No recorded observation exists in this capture.");continue;}
                hex->setPlainText("Reading original bytes…");
                connect(picker,&QComboBox::currentIndexChanged,this,[this,side,version,row](int i){for(auto *hex:hexViews)if(hex)hex->setExtraSelections({});payloadReady[side]=false;loadObservation(side,i,version,row);});
                loadObservation(side,0,version,row);
            }else{
                auto *loading=new QLabel("Reading source inventory…");paneLayouts[side]->addWidget(loading);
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
                            if(!guard->hexViews[side]){auto *hex=new QPlainTextEdit;hex->setReadOnly(true);hex->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));hex->setLineWrapMode(QPlainTextEdit::NoWrap);guard->hexViews[side]=hex;guard->prepareHex(hex);guard->paneLayouts[side]->addWidget(hex,1);}
                            guard->hexViews[side]->setPlainText(!error.isEmpty()?error:result["available"].toBool()?hexText(QByteArray::fromBase64(result["data"].toString().toLatin1())):"Payload unavailable; no bytes have been filled in.");
                        });
                    },guard->paneLayouts[side]->parentWidget(),false,true);
                    guard->paneLayouts[side]->addWidget(inspector,1);
                });
            }
        }
        if(hexViews[0] && hexViews[1])for(int side=0;side<2;++side)connect(hexViews[side]->verticalScrollBar(),&QScrollBar::valueChanged,hexViews[1-side]->verticalScrollBar(),&QScrollBar::setValue);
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
    QVBoxLayout *paneLayouts[2];
    QPlainTextEdit *hexViews[2]={nullptr,nullptr};
    QByteArray payloads[2];
    bool payloadReady[2]={false,false};
    int generation=0;
    bool diskMode=false;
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
    QComboBox *filter;
    QLineEdit *paths[2];
    QLabel *fileNames[2];
    QPushButton *compareButton, *previous, *next, *exportButton, *bytesButton, *diskButton;
    QLabel *summary, *explanation;
    QTableWidget *table;
    QPlainTextEdit *details;
    QString token;
    QJsonArray rows;
    QJsonObject counts, provenance;
    int start = 0, total = 0;
    bool busy = false;
};
