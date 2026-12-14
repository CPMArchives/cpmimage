// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "physical_comparison.h"
#include <QComboBox>
#include <QCheckBox>
#include <QFormLayout>
#include <QGridLayout>
#include <QIntValidator>
#include <QTabBar>
#include <QFileInfo>

class InvestigationDialog : public QDialog {
  public:
    using Review = std::function<void(QString, QString)>;
    InvestigationDialog(PhysicalComparison::Request request, Review review, QString original,
                        QWidget *parent)
        : QDialog(parent), request(std::move(request)), review(std::move(review)) {
        setAttribute(Qt::WA_DeleteOnClose);
        setObjectName("formatInvestigation");
        setWindowTitle("Format Investigation");
        resize(1000, 720);
        auto *layout = new QVBoxLayout(this);
        auto *intro =
            new QLabel("Find a format that can read this image, or create a custom definition. The source stays unchanged.");
        intro->setWordWrap(true);
        layout->addWidget(intro);
        auto *fileRow = new QHBoxLayout;
        path = new QLineEdit(original);
        path->setObjectName("investigationSource");
        auto *choose = new QPushButton("Choose image…");
        fileRow->addWidget(choose);
        auto *sourceName=new QLabel;sourceName->setObjectName("investigationFilename");sourceName->setTextFormat(Qt::PlainText);auto sourceFont=sourceName->font();sourceFont.setBold(true);sourceName->setFont(sourceFont);
        auto updateSource=[path=path,sourceName]{const QFileInfo info(path->text());sourceName->setText(path->text().isEmpty()?"No image selected":info.fileName());sourceName->setToolTip(path->text());};updateSource();connect(path,&QLineEdit::textChanged,this,updateSource);path->setParent(this);path->hide();fileRow->addWidget(sourceName,1);
        layout->addLayout(fileRow);
        connect(choose, &QPushButton::clicked, this, [this] {
            if (busy)
                return;
            auto selected = QFileDialog::getOpenFileName(this, "Select image to investigate");
            if (!selected.isEmpty())
                path->setText(selected);
        });
        auto *knownToggle = new QCheckBox("I know some disk parameters (optional)");
        knownToggle->setObjectName("investigationKnownToggle");
        layout->addWidget(knownToggle);
        auto *knownPanel = new QWidget;
        knownPanel->setObjectName("investigationKnownPanel");
        auto *knownLayout = new QVBoxLayout(knownPanel);
        auto *knownHelp = new QLabel(
            "Enter only values you know. Leave the rest blank; Workbench can start without them.");
        knownHelp->setWordWrap(true);
        knownLayout->addWidget(knownHelp);
        knownPanel->hide();
        connect(knownToggle, &QCheckBox::toggled, knownPanel, &QWidget::setVisible);
        auto *grid = new QGridLayout;
        QStringList labels{"Sector bytes", "Logical tracks",    "Sectors per track",
                           "Block bytes",  "Directory entries", "Reserved sectors",
                           "Skew factor",  "Prefix bytes"};
        keys = {"sector_size",
                "tracks",
                "sectors_per_track",
                "block_size",
                "directory_entries",
                "boot_sectors",
                "skew",
                "offset"};
        for (int i = 0; i < keys.size(); ++i) {
            auto *field = new QLineEdit;
            field->setObjectName("known-" + keys[i]);
            field->setPlaceholderText("Unknown");
            field->setValidator(
                new QIntValidator(0, keys[i] == "offset" ? 134217728 : 131072, field));
            fields.append(field);
            grid->addWidget(new QLabel(labels[i]), i / 4 * 2, i % 4);
            grid->addWidget(field, i / 4 * 2 + 1, i % 4);
            connect(field, &QLineEdit::textChanged, this, [this] { invalidate(); });
        }
        knownLayout->addLayout(grid);
        layout->addWidget(knownPanel);
        auto *bar = new QHBoxLayout;
        analyze = new QPushButton("Look for a disk format");
        analyze->setObjectName("investigateRun");
        view = new QComboBox;
        view->addItem("Possible formats", "candidates");
        view->addItem("Formats that did not work", "rejected");
        view->addItem("Recorded tracks", "tracks");
        previous = new QPushButton("Previous");
        next = new QPushButton("Next");
        exportButton = new QPushButton("Export investigation…");
        bar->addWidget(analyze);
        view->setParent(this);view->hide();
        auto *pages=new QTabBar;pages->setObjectName("investigationPages");pages->setExpanding(false);pages->addTab("Possible formats");pages->addTab("Formats that did not work");pages->addTab("Recorded tracks");
        connect(pages,&QTabBar::currentChanged,view,&QComboBox::setCurrentIndex);
        bar->addStretch();
        bar->addWidget(previous);
        bar->addWidget(next);
        bar->addWidget(exportButton);
        layout->addLayout(bar);
        layout->addWidget(pages);
        summary = new QLabel("Choose an image and click Look for a disk format. Your original "
                             "image stays unchanged.");
        summary->setWordWrap(true);
        summary->setObjectName("investigationSummary");
        layout->addWidget(summary);
        table = new QTableWidget(0, 3);
        table->setObjectName("investigationRows");
        table->setHorizontalHeaderLabels(
            {"Possible format / track", "What Workbench found", "Checks"});
        table->setSelectionBehavior(QAbstractItemView::SelectRows);
        table->setSelectionMode(QAbstractItemView::SingleSelection);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
        table->horizontalHeader()->setStretchLastSection(true);
        layout->addWidget(table, 2);
        explanation = new QLabel;
        explanation->setObjectName("investigationExplanation");
        explanation->setWordWrap(true);
        layout->addWidget(explanation);
        auto *technical = new QCheckBox("Show technical evidence");
        technical->setObjectName("showTechnicalEvidence");
        layout->addWidget(technical);
        details = new QPlainTextEdit;
        details->setReadOnly(true);
        details->hide();
        connect(technical, &QCheckBox::toggled, details, &QWidget::setVisible);
        layout->addWidget(details, 1);
        auto *footer = new QHBoxLayout;
        reviewButton = new QPushButton("Review this format…");
        reviewButton->setObjectName("reviewInvestigationHypothesis");
        auto *close = new QPushButton("Close");
        footer->addWidget(reviewButton);
        customButton=new QPushButton("Create custom format…");customButton->setObjectName("createCustomInvestigationFormat");footer->addWidget(customButton);connect(customButton,&QPushButton::clicked,this,[this]{if(!busy)this->review({},path->text());});
        footer->addStretch();
        footer->addWidget(close);
        layout->addLayout(footer);
        connect(close, &QPushButton::clicked, this, &QDialog::close);
        connect(analyze, &QPushButton::clicked, this, [this] { run(); });
        connect(view, &QComboBox::currentIndexChanged, this, [this] {
            if (!busy && !token.isEmpty())
                page(0);
        });
        connect(previous, &QPushButton::clicked, this, [this] { page(std::max(0, start - 16)); });
        connect(next, &QPushButton::clicked, this, [this] { page(start + rows.size()); });
        connect(table, &QTableWidget::itemSelectionChanged, this, [this] {
            int row = table->currentRow();
            if (row >= 0 && row < rows.size()) {
                const auto item = rows[row].toObject();
                details->setPlainText(
                    QString::fromUtf8(QJsonDocument(item).toJson(QJsonDocument::Indented)));
                if (view->currentData() == "candidates") {
                    explanation->setText(
                        QString("%1 can read a directory containing %2 files. "
                                "This is a possible format, not proof that every file is intact. "
                                "If this is a new format you want to use, choose Review this "
                                "format to check it in the Format Editor. "
                                "If the image already opens, no change is needed.")
                            .arg(item["id"].toString())
                            .arg(item["files"].toInt()));
                    const auto sourceView = item["evaluation"].toObject()["layout"].toObject()["source_view"].toObject();
                    if (sourceView.contains("skip_hypothesis"))
                        explanation->setText(explanation->text() + "\n" +
                                             sourceView["skip_hypothesis"].toObject()["summary"].toString());
                    const auto mapping = item["mapping"].toObject();
                    if (mapping["mode"].toString().startsWith("read_only_")) {
                        QStringList otherHeads;
                        for (const auto &head : mapping["unselected_heads"].toArray())
                            otherHeads << QString::number(head.toInt());
                        explanation->setText(explanation->text() +
                            QString(" Read-only filesystem view of recorded side %1. The original capture retains every side; this view does not establish a complete editable disk mapping.")
                                .arg(mapping["head"].toInt()) +
                            (otherHeads.isEmpty() ? QString() : QString(" Other recorded sides: %1.").arg(otherHeads.join(", "))));
                    }
                } else if (view->currentData() == "rejected") {
                    explanation->setText("This format did not pass the checks: " +
                                         item["detail"].toString());
                } else {
                    explanation->setText("These are the tracks recorded in the image. Their layout "
                                         "can help identify the disk format; it does not establish "
                                         "which filesystem was used.");
                }
            }
            enable();
        });
        connect(reviewButton, &QPushButton::clicked, this, [this] {
            int row = table->currentRow();
            if (row >= 0 && row < rows.size()) {
                const auto draft = rows[row].toObject()["definition"].toString();
                if (!draft.isEmpty())
                    this->review(draft, path->text());
            }
        });
        connect(exportButton, &QPushButton::clicked, this, [this] {
            auto destination =
                QFileDialog::getSaveFileName(this, "Export investigation evidence",
                                             "investigation.json", "JSON report (*.json)");
            if (destination.isEmpty())
                return;
            QJsonObject fields{
                {"op", "investigation_report"}, {"token", token}, {"destination", destination}};
            if (view->currentData() == "candidates" && table->currentRow() >= 0)
                fields["selected"] = rows[table->currentRow()].toObject()["id"];
            send(fields, [this](QJsonObject result) {
                summary->setText("Evidence exported to " + result["destination"].toString());
            });
        });
        connect(path, &QLineEdit::textChanged, this, [this] { invalidate(); });
        enable();
    }

  private:
    void invalidate() {
        token.clear();
        rows = {};
        table->setRowCount(0);
        details->clear();
        explanation->clear();
        summary->setText("Parameters changed. Analyze again to refresh the evidence.");
        enable();
    }
    void enable() {
        analyze->setEnabled(!busy);
        customButton->setEnabled(!busy);
        view->setEnabled(!busy);
        for (auto *field : fields)
            field->setEnabled(!busy);
        path->setEnabled(!busy);
        previous->setEnabled(!busy && !token.isEmpty() && start > 0);
        next->setEnabled(!busy && !token.isEmpty() && start + rows.size() < total);
        exportButton->setEnabled(!busy && !token.isEmpty());
        reviewButton->setEnabled(
            !busy && view->currentData() == "candidates" && table->currentRow() >= 0 &&
            table->currentRow() < rows.size() &&
            !rows[table->currentRow()].toObject()["definition"].toString().isEmpty());
    }
    void send(QJsonObject fields, std::function<void(QJsonObject)> accept) {
        busy = true;
        enable();
        QPointer<InvestigationDialog> guard(this);
        request(fields, [guard, accept](QJsonObject result, QString error) {
            if (!guard)
                return;
            guard->busy = false;
            if (!error.isEmpty()) {
                guard->invalidate();
                guard->summary->setText(error);
            } else
                accept(result);
            if (guard)
                guard->enable();
        });
    }
    void run() {
        QJsonObject known;
        for (int i = 0; i < fields.size(); ++i) {
            const auto text = fields[i]->text().trimmed();
            if (!text.isEmpty()) {
                bool ok;
                int number = text.toInt(&ok);
                if (!ok) {
                    summary->setText("Use whole numbers for known parameters.");
                    return;
                }
                known[keys[i]] = number;
            }
        }
        invalidate();
        summary->setText("Looking for a format that can read the disk directory…");
        send({{"op", "investigate"}, {"image", path->text()}, {"known", known}},
             [this](QJsonObject result) {
                 token = result["token"].toString();
                 const int candidates = result["candidate_count"].toInt();
                 sourceSummary =
                     candidates == 0
                         ? "No usable format was found. You can review why formats failed, examine "
                           "recorded tracks, or export the findings for help."
                     : candidates == 1
                         ? "One possible format was found. Select it below to see what it can read "
                           "and what to do next."
                         : QString("%1 possible formats were found. Select each one to review what "
                                   "it can read before choosing a format.")
                               .arg(candidates);
                 const auto numbering = result["observations"].toObject()["recorded_numbering"].toObject();
                 if (!numbering.isEmpty())
                     sourceSummary += "\n" + numbering["summary"].toString();
                 const auto density = result["observations"].toObject()["mixed_density"].toObject();
                 if (!density.isEmpty())
                     sourceSummary += "\n" + density["summary"].toString();
                 page(0);
             });
    }
    void page(int offset) {
        send({{"op", "investigation_page"},
              {"token", token},
              {"view", view->currentData().toString()},
              {"start", offset}},
             [this](QJsonObject result) {
                 start = result["start"].toInt();
                 total = result["total"].toInt();
                 rows = result["rows"].toArray();
                 table->setRowCount(0);
                 details->clear();
                 explanation->clear();
                 for (auto value : rows) {
                     auto row = value.toObject();
                     int index = table->rowCount();
                     table->insertRow(index);
                     QString name = row["id"].toString();
                     QString evidence = row["detail"].toString();
                     QString status = row["stage"].toString();
                     if (row.contains("evaluation") && !row["evaluation"].isNull()) {
                         auto evaluation = row["evaluation"].toObject();
                         evidence =
                             QString("%1 files in a readable directory").arg(row["files"].toInt());
                         status =
                             evaluation["consistency"].toObject()["status"].toString() == "clean"
                                 ? "No filesystem inconsistencies found"
                                 : "Needs further review";
                         if(row["origin"]=="near_match") {
                             name += " (proposed)"; evidence=row["evidence"].toString();
                             status=row["support"]=="ambiguous" ? "Alternative interpretation — review required" : "Files fully read — review required";
                         }
                     }
                     if (view->currentData() == "tracks") {
                         auto address = row["address"].toArray();
                         name =
                             QString("Track %1/%2").arg(address[0].toInt()).arg(address[1].toInt());
                         evidence =
                             QString("%1 recorded sectors").arg(row["sector_ids_count"].toInt());
                         const auto recorded = row["recorded_address"].toArray();
                         if (recorded.size() == 2)
                             evidence += QString(" · recorded as %1/%2")
                                             .arg(recorded[0].toInt()).arg(recorded[1].toInt());
                         status = row["encoding"].toString("Encoding unavailable");
                     }
                     QStringList cells{name, evidence, status};
                     for (int col = 0; col < 3; ++col)
                         table->setItem(index, col, new QTableWidgetItem(cells[col]));
                 }
                 summary->setText(sourceSummary + QString("\nShowing %1–%2 of %3 in this view.")
                                                      .arg(total ? start + 1 : 0)
                                                      .arg(start + rows.size())
                                                      .arg(total));
                 if (!rows.isEmpty())
                     table->selectRow(0);
             });
    }
    PhysicalComparison::Request request;
    Review review;
    QPushButton *customButton;
    QLineEdit *path;
    QList<QLineEdit *> fields;
    QStringList keys;
    QComboBox *view;
    QPushButton *analyze, *previous, *next, *exportButton, *reviewButton;
    QLabel *summary, *explanation;
    QTableWidget *table;
    QPlainTextEdit *details;
    QString token, sourceSummary;
    QJsonArray rows;
    int start = 0, total = 0;
    bool busy = false;
};
