// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDialog>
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
        : QDialog(parent), request(std::move(request)) {
        setAttribute(Qt::WA_DeleteOnClose);
        setObjectName("physicalComparison");
        setWindowTitle("Compare Physical Captures");
        resize(1050, 760);
        auto *layout = new QVBoxLayout(this);
        auto *notice =
            new QLabel("Choose two IMD or TD0 recordings of the same physical disk. "
                       "Workbench shows where their tracks and recorded sector bytes differ. "
                       "This helps investigate conflicting copies; it does not choose a good copy "
                       "or repair either one. "
                       "To compare files on different disks, use Compare Images instead.");
        notice->setWordWrap(true);
        layout->addWidget(notice);
        for (int side = 0; side < 2; ++side) {
            auto *row = new QHBoxLayout;
            paths[side] = new QLineEdit;
            paths[side]->setObjectName(side ? "physicalRight" : "physicalLeft");
            auto *browse = new QPushButton(side ? "Second recording…" : "First recording…");
            row->addWidget(browse);
            row->addWidget(paths[side]);
            layout->addLayout(row);
            connect(browse, &QPushButton::clicked, this, [this, side] {
                if (busy)
                    return;
                auto path = QFileDialog::getOpenFileName(this, "Select original capture", {},
                                                         "Disk captures (*.imd *.IMD *.td0 *.TD0)");
                if (!path.isEmpty())
                    paths[side]->setText(path);
            });
        }
        paths[0]->setText(original);
        for (auto *path : paths)
            connect(path, &QLineEdit::textChanged, this, [this] {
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
        layout->addWidget(table, 2);
        explanation = new QLabel;
        explanation->setObjectName("physicalComparisonExplanation");
        explanation->setWordWrap(true);
        layout->addWidget(explanation);
        auto *technical = new QCheckBox("Show technical evidence");
        technical->setObjectName("showTechnicalEvidence");
        layout->addWidget(technical);
        details = new QPlainTextEdit;
        details->setReadOnly(true);
        details->setObjectName("physicalComparisonDetails");
        details->hide();
        connect(technical, &QCheckBox::toggled, details, &QWidget::setVisible);
        layout->addWidget(details, 1);
        auto *views = new QHBoxLayout;
        for (int side = 0; side < 2; ++side) {
            auto *button =
                new QPushButton(side ? "Inspect right capture…" : "Inspect left capture…");
            sectorButtons[side] = button;
            views->addWidget(button);
            connect(button, &QPushButton::clicked, this, [this, side] { viewSector(side); });
        }
        auto *close = new QPushButton("Close");
        views->addStretch();
        views->addWidget(close);
        connect(close, &QPushButton::clicked, this, &QDialog::close);
        layout->addLayout(views);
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
        for (auto *button : sectorButtons)
            button->setEnabled(!busy && !token.isEmpty() && table->currentRow() >= 0 &&
                               table->currentRow() < rows.size());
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
                 summary->setText(
                     finding +
                     (uncertain ? QString(" %1 entries could not be fully compared.").arg(uncertain)
                                : QString()) +
                     " Select a row below to see why. Neither recording is automatically "
                     "preferred.");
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
            explanation->setText(findings.join(" ") + "\n" + next);
        }
        enable();
    }
    void viewSector(int side) {
        int index = table->currentRow();
        if (index < 0 || index >= rows.size())
            return;
        const auto row = rows[index].toObject();
        const int count = row["kind"] == "track"
                              ? row["sector_counts"].toArray()[side].toInt()
                              : row["observation_counts"].toArray()[side].toInt();
        if (!count) {
            summary->setText(
                "No recorded sector observation exists on that side of the comparison.");
            return;
        }
        int observation = 0;
        if (count > 1) {
            bool ok = false;
            observation =
                QInputDialog::getInt(this, "Choose recorded observation",
                                     "Recorded sample (scan order; duplicates remain separate)", 1,
                                     1, count, 1, &ok) -
                1;
            if (!ok)
                return;
        }
        // Inspect a particular sample without using it to guess a sector join.
        send({{"op", "physical_compare_sector"},
              {"token", token},
              {"row", row["index"].toInt()},
              {"side", side},
              {"observation", observation}},
             [this, side, row, observation](QJsonObject result) {
                 auto *dialog = new QDialog(this);
                 dialog->setObjectName("physicalObservationInspector");
                 dialog->setAttribute(Qt::WA_DeleteOnClose);
                 dialog->setWindowTitle(
                     QString("%1 capture · track %2 · sector %3 · observation %4")
                         .arg(side ? "Right" : "Left", address(result["address"].toArray()),
                              address(result["id"].toArray()))
                         .arg(observation + 1));
                 dialog->resize(860, 560);
                 auto *layout = new QVBoxLayout(dialog);
                 auto *explanation =
                     new QLabel(result["available"].toBool()
                                    ? "Read-only original-capture bytes. Recorded errors may make "
                                      "these bytes unreliable."
                                    : "No payload was recorded. No bytes have been filled in.");
                 explanation->setWordWrap(true);
                 layout->addWidget(explanation);
                 auto *text = new QPlainTextEdit;
                 text->setReadOnly(true);
                 QByteArray data = QByteArray::fromBase64(result["data"].toString().toLatin1());
                 QString hex;
                 for (int offset = 0; offset < data.size(); offset += 16) {
                     hex += QString("%1  ").arg(offset, 8, 16, QLatin1Char('0'));
                     for (int i = offset; i < std::min(offset + 16, int(data.size())); ++i)
                         hex += QString("%1 ").arg(static_cast<unsigned char>(data[i]), 2, 16,
                                                   QLatin1Char('0'));
                     hex += '\n';
                 }
                 text->setPlainText(hex);
                 layout->addWidget(text);
                 dialog->show();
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
    Request request;
    QComboBox *filter;
    QLineEdit *paths[2];
    QPushButton *compareButton, *previous, *next, *exportButton, *sectorButtons[2];
    QLabel *summary, *explanation;
    QTableWidget *table;
    QPlainTextEdit *details;
    QString token;
    QJsonArray rows;
    QJsonObject counts, provenance;
    int start = 0, total = 0;
    bool busy = false;
};
