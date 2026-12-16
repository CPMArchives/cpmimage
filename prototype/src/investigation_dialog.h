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
        pages=new QTabBar;pages->setObjectName("investigationPages");pages->setExpanding(false);pages->addTab("Possible formats");pages->addTab("Formats that did not work");pages->addTab("Recorded tracks");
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
        explanation->setTextFormat(Qt::PlainText);
        explanation->setObjectName("investigationExplanation");
        explanation->setWordWrap(true);
        layout->addWidget(explanation);
        complement = new QCheckBox("Try complemented bytes (invert every data bit)");
        complement->setObjectName("complementInvestigationOrders");
        complement->setToolTip("Invert sector data in private comparison copies only. The original image and headers stay unchanged.");
        layout->addWidget(complement);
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
        compare = new QPushButton("Compare side orders…");
        compare->setObjectName("compareInvestigationOrders");
        compare->setToolTip("Read files using ALT, OUTOUT and OUTBACK without changing the image or applying a layout.");
        footer->addWidget(compare);
        connect(compare, &QPushButton::clicked, this, [this] {
            if (table->currentRow() < 0 || table->currentRow() >= rows.size())
                return;
            const auto key = rows.at(table->currentRow()).toObject()["comparison_id"].toString();
            summary->setText("Reading files in three side orders…");
            send({{"op", "investigation_compare_orders"}, {"token", token}, {"comparison_id", key},
                  {"complement_data", complement->isVisible() && complement->isChecked()}},
                 [this](QJsonObject result) {
                     summary->setText("Side comparison added to the investigation report. The image is unchanged.");
                     showComparison(result);
                 }, true);
        });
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
            complement->setChecked(false);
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
                if (item.contains("skip_comparison")) {
                    const auto plan = item["skip_comparison"].toObject();
                    const QString reservation = plan["fm_in_boot"].toBool()
                        ? "The reserved tracks include FM track 0/0."
                        : "FM track 0/0 precedes the logical volume.";
                    explanation->setText(explanation->text() + "\n" + reservation +
                        QString(" Compare side orders to see which physical track contains the directory at byte %1.")
                            .arg(plan["directory_offset"].toInt()));
                } else if (item.contains("recorded_numbering")) {
                    const auto geo = item["geometry"].toObject();
                    const QString translation = geo["skew_table"].toArray().isEmpty()
                        ? QString("skew %1").arg(geo["skew"].toInt()) : QString("a sector translation table");
                    explanation->setText(
                        QString("%1 headers match the observed pattern. Compare side orders using physical track "
                                "positions. This trial uses %2-byte blocks, %3 directory "
                                "entries, %4 reserved sectors and %5. The format remains unconfirmed.")
                            .arg(item["recorded_numbering"].toString()).arg(geo["block_size"].toInt())
                            .arg(geo["directory_entries"].toInt()).arg(geo["boot_sectors"].toInt())
                            .arg(translation));
                } else if (item.contains("comparison_id"))
                    explanation->setText(explanation->text() +
                        "\nCompare side orders to check whether reading side 1 in reverse changes the files.");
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
    enum { ReferenceTarget = Qt::UserRole + 1, ReferenceResult };

    static QString orderName(const QString &order) {
        return order == "alternating" ? "ALT" : order == "side_major" ? "OUTOUT" : "OUTBACK";
    }

    static QString referenceOverview(const QJsonObject &summary) {
        if (summary.isEmpty())
            return "Check files or boot bytes against independent copies to compare the orders.";
        auto names = [](const QJsonArray &orders) {
            QStringList labels;
            for (const auto &order : orders)
                labels << orderName(order.toString());
            return labels.join(", ");
        };
        const auto status = summary["status"].toString();
        const auto count = summary["check_count"].toInt();
        const auto conflicts = summary["conflicting_targets"].toArray();
        if (!conflicts.isEmpty()) {
            QStringList targets;
            for (const auto &value : conflicts) {
                const auto name = value.toString();
                targets << (name == "boot" ? QString("the boot region") : name.left(2) + " / " + name.mid(2));
            }
            return QString("Conflicting copies for %1. No order can match all versions.").arg(targets.join(", "));
        }
        if (status == "conflicting_orders")
            return "The references agree with different orders. No order matches them all.";
        if (status == "no_match")
            return "No order matches all the supplied bytes. Check the copies and disk version.";
        const auto pending = names(summary["unresolved_orders"].toArray());
        if (status == "incomplete")
            return QString("No complete match yet. Checks are incomplete for %1.").arg(pending);
        const auto matched = names(summary["matching_orders"].toArray());
        QString message = count == 1 ? QString("This copy matches %1.").arg(matched)
                                     : QString("All %1 checks match %2.").arg(count).arg(matched);
        if (!pending.isEmpty())
            message += QString(" Checks are incomplete for %1.").arg(pending);
        return message;
    }

    static QString referenceSummary(const QJsonObject &record) {
        const auto outcomes = record["outcomes"].toObject();
        const auto ref = record["reference"].toObject();
        auto outcome = [&](const QString &key) {
            const auto value = outcomes[key].toString();
            return value == "match" ? "matches" : value == "different" ? "differs"
                 : value == "absent" ? "absent" : "unavailable";
        };
        return QString("Reference %1… (%2 bytes)  ·  ALT %3  ·  OUTOUT %4  ·  OUTBACK %5")
            .arg(ref["sha256"].toString().left(12)).arg(ref["bytes"].toInteger())
            .arg(outcome("alternating"), outcome("side_major"), outcome("outback"));
    }

    void addReferenceCheck(QDialog *dialog, QVBoxLayout *layout, QTableWidget *grid,
                           const QJsonObject &result) {
        auto *status = new QLabel;
        status->setObjectName("orderReferenceStatus");
        status->setTextFormat(Qt::PlainText);
        status->setWordWrap(true);
        auto *check = new QPushButton("Check against known copy…");
        check->setObjectName("orderReferenceCheck");
        auto *row = new QHBoxLayout;
        row->addWidget(status, 1);
        row->addWidget(check);
        layout->addLayout(row);
        auto *overview = new QLabel(referenceOverview(result["reference_summary"].toObject()));
        overview->setObjectName("orderReferenceOverview");
        overview->setTextFormat(Qt::PlainText);
        overview->setWordWrap(true);
        layout->addWidget(overview);
        // Show the most recent check for the selected row. The report retains earlier checks.
        for (const auto &value : result["reference_checks"].toArray()) {
            const auto record = value.toObject();
            for (int i = 0; i < grid->rowCount(); ++i) {
                auto *item = grid->item(i, 0);
                if (item->data(ReferenceTarget).toString() == record["target"].toString())
                    item->setData(ReferenceResult, referenceSummary(record));
            }
        }
        auto refresh = [grid, status, check] {
            auto *item = grid->item(grid->currentRow(), 0);
            check->setEnabled(item != nullptr);
            const auto last = item ? item->data(ReferenceResult).toString() : QString();
            status->setText(!last.isEmpty() ? last : item ? "Choose a binary copy for the selected row."
                                                        : "Select a row to check against a known copy.");
        };
        connect(grid, &QTableWidget::currentItemChanged, dialog, refresh);
        refresh();
        const auto key = result["definition_sha256"].toString();
        const bool inverted = result["complement_data"].toBool();
        connect(check, &QPushButton::clicked, dialog, [=] {
            auto *item = grid->item(grid->currentRow(), 0);
            if (!item)
                return;
            auto *chooser = new QFileDialog(dialog, "Choose a binary reference for " + item->text());
            chooser->setObjectName("orderReferenceChooser");
            chooser->setFileMode(QFileDialog::ExistingFile);
            chooser->setAttribute(Qt::WA_DeleteOnClose);
            connect(chooser, &QFileDialog::fileSelected, dialog, [=](const QString &file) {
                grid->setEnabled(false);
                check->setEnabled(false);
                status->setText("Checking the reference…");
                QPointer<QDialog> guard(dialog);
                request({{"op", "investigation_check_reference"}, {"token", token}, {"comparison_id", key},
                         {"include_summary", true},
                         {"complement_data", inverted}, {"target", item->data(ReferenceTarget).toString()},
                         {"reference", file}}, [=](QJsonObject record, QString error) {
                    if (!guard)
                        return;
                    grid->setEnabled(true);
                    check->setEnabled(true);
                    if (!error.isEmpty()) {
                        status->setText(error);
                        return;
                    }
                    item->setData(ReferenceResult, referenceSummary(record));
                    overview->setText(referenceOverview(record["reference_summary"].toObject()));
                    refresh();
                });
            });
            chooser->open();
        });
    }

    void showComparison(const QJsonObject &result) {
        auto *dialog = new QDialog(this);
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setObjectName("investigationOrderComparison");
        dialog->setWindowTitle("Compare side orders — " + result["id"].toString());
        dialog->resize(860, 480);
        auto *layout = new QVBoxLayout(dialog);
        auto *notice = new QLabel(result["summary"].toString() +
            "\nALT alternates sides. OUTOUT reads both sides inward. OUTBACK reverses side 1.");
        notice->setWordWrap(true);
        layout->addWidget(notice);
        const auto trials = result["trials"].toArray();
        auto *grid = new QTableWidget(0, 2 + trials.size());
        grid->setObjectName("orderComparisonFiles");
        grid->setEditTriggers(QAbstractItemView::NoEditTriggers);
        grid->setSelectionBehavior(QAbstractItemView::SelectRows);
        grid->setSelectionMode(QAbstractItemView::SingleSelection);
        grid->verticalHeader()->hide();
        QStringList headers{"User / file", "Comparison"}, names;
        QMap<QString, QString> differences;
        for (const auto &item : result["differences"].toArray()) {
            const auto row = item.toObject();
            differences.insert(row["name"].toString(), row["reason"].toString());
        }
        for (const auto &value : trials) {
            const auto trial = value.toObject();
            const auto order = trial["order"].toString();
            const QString title = orderName(order);
            const auto status = trial["status"].toString();
            const auto files = trial["files"].toObject();
            names.append(files.keys());
            const QString outcome = status == "complete" ? QString("%1 files").arg(files.size())
                                  : status == "empty" ? "Empty directory"
                                  : status == "findings" ? "Check failed"
                                  : status == "limit" ? "Limit reached" : "Unavailable";
            const auto address = trial["directory_track"].toArray();
            const auto position = address.size() == 2
                ? QString("\nDirectory at %1/%2").arg(address.at(0).toInt()).arg(address.at(1).toInt())
                : QString();
            headers << title + position + "\n" + outcome;
        }
        grid->setHorizontalHeaderLabels(headers);
        names.removeDuplicates();
        names.sort();
        for (const auto &name : differences.keys())
            names.removeAll(name);
        names = differences.keys() + names;
        if (result.contains("skip_hypothesis"))
            names.append("boot");
        for (const auto &name : names) {
            int row = grid->rowCount();
            grid->insertRow(row);
            const bool boot = name == "boot";
            auto *title = new QTableWidgetItem(boot ? "Boot region" : name.left(2) + " / " + name.mid(2));
            title->setData(ReferenceTarget, name);
            grid->setItem(row, 0, title);
            int count = 0;
            QString firstHash;
            bool differs = false;
            for (int i = 0; i < trials.size(); ++i) {
                const auto trial = trials[i].toObject();
                const auto file = trial["files"].toObject()[name].toObject();
                const auto hash = boot ? trial["boot_sha256"].toString() : file["sha256"].toString();
                auto *cell = new QTableWidgetItem;
                if (!hash.isEmpty()) {
                    if (!count)
                        firstHash = hash;
                    differs |= firstHash != hash;
                    ++count;
                    cell->setText(hash.left(12));
                    cell->setData(Qt::UserRole, hash);
                    const auto size = boot ? result["skip_hypothesis"].toObject()["directory_offset"] : file["bytes"];
                    cell->setToolTip(QString("%1 bytes\nSHA-256 %2").arg(size.toInteger()).arg(hash));
                } else {
                    cell->setText(trial["status"] == "complete" || trial["status"] == "empty" ? "Absent" : "—");
                }
                grid->setItem(row, i + 2, cell);
            }
            const QString label = differences.value(name) == "different_directory" ? "Presence differs"
                                : differs ? "Bytes differ"
                                : count > 1 ? "Same bytes" : "Only one read";
            grid->setItem(row, 1, new QTableWidgetItem(label));
        }
        grid->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        grid->horizontalHeader()->setSectionResizeMode(0, QHeaderView::ResizeToContents);
        layout->addWidget(grid);
        auto *hash = new QLineEdit;
        hash->setReadOnly(true);
        hash->setObjectName("comparisonHash");
        hash->setPlaceholderText("Select a hash to copy its full SHA-256 value.");
        connect(grid, &QTableWidget::currentItemChanged, hash, [hash](QTableWidgetItem *item) {
            hash->setText(item ? item->data(Qt::UserRole).toString() : QString());
            hash->selectAll();
        });
        layout->addWidget(hash);
        addReferenceCheck(dialog, layout, grid, result);
        auto *help = new QLabel("Matches cover only the checked bytes. No order is applied. "
                                "The report keeps all checks without local reference paths.");
        help->setWordWrap(true);
        layout->addWidget(help);
        auto *close = new QPushButton("Close");
        connect(close, &QPushButton::clicked, dialog, &QDialog::close);
        layout->addWidget(close, 0, Qt::AlignRight);
        dialog->open();
    }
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
        pages->setEnabled(!busy);
        table->setEnabled(!busy);
        for (auto *field : fields)
            field->setEnabled(!busy);
        path->setEnabled(!busy);
        previous->setEnabled(!busy && !token.isEmpty() && start > 0);
        next->setEnabled(!busy && !token.isEmpty() && start + rows.size() < total);
        exportButton->setEnabled(!busy && !token.isEmpty());
        const int row = table->currentRow();
        const auto selected = row >= 0 && row < rows.size() ? rows.at(row).toObject() : QJsonObject();
        compare->setVisible(selected.contains("comparison_id"));
        compare->setEnabled(!busy);
        const bool canComplement = selected.contains("comparison_id") &&
                                   selected["recorded_numbering"].toString() == "COLUMBIA";
        if (!canComplement)
            complement->setChecked(false);
        complement->setVisible(canComplement);
        complement->setEnabled(!busy);
        reviewButton->setEnabled(
            !busy && view->currentData() == "candidates" && table->currentRow() >= 0 &&
            table->currentRow() < rows.size() &&
            !rows[table->currentRow()].toObject()["definition"].toString().isEmpty());
    }
    void send(QJsonObject fields, std::function<void(QJsonObject)> accept, bool retainReportOnError = false) {
        busy = true;
        enable();
        QPointer<InvestigationDialog> guard(this);
        request(fields, [guard, accept, retainReportOnError](QJsonObject result, QString error) {
            if (!guard)
                return;
            guard->busy = false;
            if (!error.isEmpty()) {
                if (!retainReportOnError)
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
                 if (result["observations"].toObject()["numbered_comparison_count"].toInt() > 0)
                     sourceSummary += " See Formats that did not work to compare side orders.";
                 const auto density = result["observations"].toObject()["mixed_density"].toObject();
                 if (!density.isEmpty())
                     sourceSummary += "\n" + density["summary"].toString();
                 if (result["observations"].toObject()["skip_rejected_comparisons"].toInt() > 0)
                     sourceSummary += " See Formats that did not work for SKIP comparisons.";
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
                     if (view->currentData() == "candidates" && !row["evaluation"].toObject().isEmpty()) {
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
                     if (view->currentData() == "rejected" && row.contains("comparison_id")) {
                         if (row.contains("skip_comparison"))
                             evidence = "SKIP trial with the FM boot track retained";
                         else evidence = row.contains("recorded_numbering")
                             ? row["recorded_numbering"].toString() + " headers · geometry fits"
                             : "Side order unresolved";
                         status = "Compare side orders";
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
    QTabBar *pages;
    QPushButton *analyze, *previous, *next, *exportButton, *reviewButton, *compare;
    QCheckBox *complement;
    QLabel *summary, *explanation;
    QTableWidget *table;
    QPlainTextEdit *details;
    QString token, sourceSummary;
    QJsonArray rows;
    int start = 0, total = 0;
    bool busy = false;
};
