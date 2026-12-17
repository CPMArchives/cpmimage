// SPDX-License-Identifier: GPL-3.0-or-later
#include "filesystem_check.h"

#include <QComboBox>
#include <QDialogButtonBox>
#include <QFileDialog>
#include <QFormLayout>
#include <QHeaderView>
#include <QLabel>
#include <QLineEdit>
#include <QMap>
#include <QMessageBox>
#include <QPointer>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSet>
#include <QTableWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <utility>

namespace {
constexpr int workingMode = 0;
constexpr int externalMode = 1;

QString findingLabel(const QString &code) {
    static const QMap<QString, QString> labels{
        {"invalid_status", "Invalid directory status"},
        {"invalid_name_character", "Invalid filename character"},
        {"invalid_extent_low", "Invalid low extent byte"},
        {"invalid_extent_high", "Invalid high extent byte"},
        {"invalid_record_count", "Invalid record count"},
        {"invalid_last_record_count", "Invalid last-record byte count"},
        {"reserved_block", "Reference to a directory-reserved block"},
        {"block_out_of_range", "Block reference out of range"},
        {"shared_block", "Shared allocation block"},
        {"missing_allocated_sectors", "Missing allocated sectors"},
        {"duplicate_extent", "Duplicate file extent"},
        {"duplicate_label", "Duplicate disk label"},
        {"misplaced_timestamp", "Misplaced timestamp entry"},
    };
    return labels.value(code, code);
}

QString hexByte(int value) {
    return "0x" + QString("%1").arg(value, 2, 16, QChar('0')).toUpper();
}

QString extentProposal(const QJsonObject &finding) {
    const auto code = finding["code"].toString();
    if (code != "invalid_extent_low" && code != "invalid_extent_high") return {};
    const auto change = finding["extent_change"].toObject();
    const auto field = change["field"].toString();
    const int offset = change["slot_offset"].toInt(-1);
    const int before = finding["observed"].toInt(-1);
    const int after = change["after"].toInt(-1);
    const int mask = change["keep_mask"].toInt(-1);
    const bool low = code == "invalid_extent_low";
    if (field != (low ? "EX" : "S2") || offset != (low ? 12 : 14) || mask != (low ? 0x1f : 0x3f) ||
        finding["slot"].toInt(-1) < 0 || before <= mask || before > 255 || (before & mask) != after)
        return {};
    return QString("%1 at byte +%2 within the directory slot · %3 → %4 (%5 → %6) · Keep mask %7")
        .arg(field).arg(offset).arg(hexByte(before), hexByte(after)).arg(before).arg(after).arg(hexByte(mask));
}

QString reviewOnlyReason(const QJsonObject &report) {
    if (report["mode"] != "working") return "External checks leave the source untouched. Open the image and check its working copy to review edits.";
    if (report["read_only"].toBool()) return "This image is open read-only.";
    if (!report["repair_layout"].toBool()) return "This layout has no verified directory byte mapping.";
    const auto rows = report["findings"].toArray();
    if (rows.isEmpty() || report["omitted"].toInt(-1) != 0 || report["finding_count"].toInt(-1) != rows.size())
        return "A complete list of findings is required.";
    if (report["revision"].toString().isEmpty() || report["definition_sha256"].toString().isEmpty())
        return "The checked revision or disk definition is unavailable.";
    for (const auto &row : rows)
        if (extentProposal(row.toObject()).isEmpty())
            return "Every finding must have a valid extent-byte correction before you can apply this plan.";
    return {};
}

QString repairAdvice(const QJsonObject &finding) {
    const auto code = finding["code"].toString();
    const auto proposal = extentProposal(finding);
    if (!proposal.isEmpty())
        return proposal + "\nClear only the out-of-range bits, preserving the extent number. Verify the disk "
                          "definition and check for duplicate or overlapping extents before applying.";
    if (code == "missing_allocated_sectors")
        return "Recover the missing sector data from a verified copy of this image. Missing bytes cannot be reconstructed from this finding.";
    if (code == "shared_block" || code == "duplicate_extent")
        return "Compare both directory entries with a known-good copy to establish ownership. Keep both references until ownership is verified.";
    if (code == "reserved_block" || code == "block_out_of_range")
        return "Verify the selected disk definition, then compare the pointer with a known-good directory. The correct block cannot be inferred.";
    return "Compare this directory entry with a known-good copy. This finding alone does not establish a replacement value.";
}

QString phaseLabel(const QString &phase) {
    if (phase == "open") return "opening the image";
    if (phase == "container") return "reading the container";
    if (phase == "definition") return "reading the disk definition";
    if (phase == "geometry") return "applying the disk geometry";
    if (phase == "directory") return "reading the directory";
    return "checking the filesystem";
}

QString number(const QJsonValue &value, int base = 0) {
    return value.isDouble() ? QString::number(value.toInteger() + base) : QString();
}
}

FilesystemCheckDialog::FilesystemCheckDialog(QString activeImage, QString activeFormat, Request request,
                                             OpenLocation openFindingSlot, OpenLocation openFindingBlock, QWidget *parent,
                                             QList<ImageComparison::Source> referenceImages)
    : QDialog(parent), request(std::move(request)), openSlot(std::move(openFindingSlot)),
      openBlock(std::move(openFindingBlock)), references(std::move(referenceImages)) {
    setAttribute(Qt::WA_DeleteOnClose);
    setWindowModality(Qt::ApplicationModal);
    setWindowTitle("Filesystem Check");
    setObjectName("filesystemCheckDialog");
    resize(860, 470);

    auto *layout = new QVBoxLayout(this);
    auto *source = new QFormLayout;
    mode = new QComboBox(this);
    mode->setObjectName("filesystemCheckMode");
    mode->addItem(activeImage.isEmpty() ? "External image" :
                  QString("Active tab · %1 · %2").arg(activeImage, activeFormat),
                  activeImage.isEmpty() ? externalMode : workingMode);
    if (!activeImage.isEmpty()) mode->addItem("External image", externalMode);
    source->addRow("Check", mode);
    layout->addLayout(source);

    external = new QWidget(this);
    auto *fields = new QFormLayout(external);
    fields->setContentsMargins(0, 0, 0, 0);
    auto *file = new QHBoxLayout;
    path = new QLineEdit(external);
    path->setObjectName("filesystemCheckPath");
    file->addWidget(path, 1);
    auto *browse = new QPushButton("Browse…", external);
    browse->setAutoDefault(false);
    file->addWidget(browse);
    connect(browse, &QPushButton::clicked, this, [this] {
        const auto selected = QFileDialog::getOpenFileName(this, "Choose a disk image to check", path->text(),
            "Disk images (*.raw *.img *.dsk *.imd *.jv3 *.dmk *.td0 *.TD0);;All files (*)");
        if (!selected.isEmpty()) path->setText(selected);
    });
    fields->addRow("Image file", file);
    formats = new QComboBox(external);
    formats->setObjectName("filesystemCheckFormat");
    formats->addItem("Choose a disk definition");
    fields->addRow("Disk definition", formats);
    layout->addWidget(external);

    identity = new QLabel(this);
    identity->setObjectName("filesystemCheckIdentity");
    identity->setTextFormat(Qt::PlainText);
    identity->setTextInteractionFlags(Qt::TextSelectableByMouse);
    identity->setWordWrap(true);
    layout->addWidget(identity);
    status = new QLabel(this);
    status->setObjectName("filesystemCheckStatus");
    status->setTextFormat(Qt::PlainText);
    status->setWordWrap(true);
    layout->addWidget(status);

    table = new QTableWidget(0, 8, this);
    table->setObjectName("filesystemCheckFindings");
    table->setAccessibleName("Filesystem findings");
    table->setHorizontalHeaderLabels({"Finding", "Slot", "Block", "Pointer", "Related slot",
                                      "Related pointer", "Observed", "Expected"});
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->verticalHeader()->hide();
    table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    table->horizontalHeader()->setStretchLastSection(true);
    layout->addWidget(table, 1);

    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, this);
    run = buttons->addButton("Run Check", QDialogButtonBox::ActionRole);
    run->setObjectName("filesystemCheckRun");
    run->setDefault(true);
    goToSlot = buttons->addButton("Go to Directory Slot", QDialogButtonBox::ActionRole);
    goToSlot->setObjectName("filesystemCheckGoToSlot");
    goToSlot->setAutoDefault(false);
    goToBlock = buttons->addButton("Go to Allocation Block", QDialogButtonBox::ActionRole);
    goToBlock->setObjectName("filesystemCheckGoToBlock");
    goToBlock->setAutoDefault(false);
    connect(goToBlock, &QPushButton::clicked, this, [this] {
        if (goToBlock->isEnabled())
            openBlock(findings.at(table->currentRow()).toObject()["block"].toInt(), checkedRevision);
    });
    reviewPlan = buttons->addButton("Review Repair Plan…", QDialogButtonBox::ActionRole);
    reviewPlan->setObjectName("filesystemCheckReviewPlan");
    reviewPlan->setAutoDefault(false);
    connect(reviewPlan, &QPushButton::clicked, this, &FilesystemCheckDialog::showRepairPlan);
    layout->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
    connect(run, &QPushButton::clicked, this, &FilesystemCheckDialog::check);
    connect(goToSlot, &QPushButton::clicked, this, [this] {
        const int row = table->currentRow();
        if (row >= 0 && row < findings.size() && !checkedRevision.isEmpty())
            openSlot(findings.at(row).toObject()["slot"].toInt(), checkedRevision);
    });
    connect(table, &QTableWidget::itemSelectionChanged, this, &FilesystemCheckDialog::updateControls);
    connect(mode, &QComboBox::currentIndexChanged, this, &FilesystemCheckDialog::updateSource);
    connect(path, &QLineEdit::textChanged, this, [this] { clearReport(); });
    connect(formats, &QComboBox::currentIndexChanged, this, [this] { clearReport(); });
    external->setVisible(mode->currentData().toInt() == externalMode);
    updateControls();
    QTimer::singleShot(0, this, [this] { if (isVisible()) updateSource(); });
}

void FilesystemCheckDialog::updateControls() {
    const bool fileMode = mode->currentData().toInt() == externalMode;
    reviewPlan->setEnabled(!busy && !findings.isEmpty());
    mode->setEnabled(!busy);
    external->setEnabled(!busy);
    run->setEnabled(!busy && (!fileMode || (catalogueLoaded && !path->text().trimmed().isEmpty()
                                           && formats->currentData().isValid())));
    goToSlot->setVisible(!checkedRevision.isEmpty());
    const auto row = table->currentRow();
    const auto finding = row >= 0 && row < findings.size() ? findings.at(row).toObject() : QJsonObject{};
    const int block = finding["block"].toInt(-1);
    goToSlot->setEnabled(!busy && finding["slot"].toInt(-1) >= 0);
    goToBlock->setVisible(!checkedRevision.isEmpty());
    goToBlock->setEnabled(!busy && block >= 0 && block < checkedBlockCount);
}

void FilesystemCheckDialog::clearReport() {
    checkedRevision.clear();
    checkedDefinition.clear();
    checkedBlockCount = 0;
    findings = {};
    omittedFindings = 0;
    repairRestriction.clear();
    baseFingerprint.clear();
    checkedDirty = false;
    table->setRowCount(0);
    identity->clear();
    status->clear();
    updateControls();
}

void FilesystemCheckDialog::updateSource() {
    clearReport();
    const bool fileMode = mode->currentData().toInt() == externalMode;
    external->setVisible(fileMode);
    if (!fileMode || catalogueLoaded) return;
    busy = true;
    updateControls();
    status->setText("Loading disk definitions…");
    request({{"op", "catalogue"}}, [guard = QPointer<FilesystemCheckDialog>(this)]
            (const QJsonObject &result, const QString &error) {
        if (!guard || !guard->isVisible()) return;
        guard->busy = false;
        if (!error.isEmpty() || !result["formats"].isArray()) {
            guard->status->setText(error.isEmpty() ? "Disk definitions could not be loaded." : error);
        } else {
            QMap<QString, QString> entries;
            for (const auto &value : result["formats"].toArray()) {
                const auto row = value.toObject();
                const auto id = row["id"].toString();
                if (!id.isEmpty()) entries.insert(id, row["display_name"].toString(id));
            }
            for (auto it = entries.cbegin(); it != entries.cend(); ++it) {
                const auto label = it.key() == it.value() ? it.key() : it.key() + " · " + it.value();
                guard->formats->addItem(label, it.key());
            }
            guard->catalogueLoaded = true;
            guard->status->clear();
        }
        guard->updateControls();
    });
}

void FilesystemCheckDialog::check() {
    QJsonObject fields{{"op", "filesystem_check"}};
    if (mode->currentData().toInt() == externalMode) {
        fields["image"] = path->text();
        fields["format"] = formats->currentData().toString();
    }
    clearReport();
    busy = true;
    updateControls();
    status->setText("Checking filesystem…");
    request(fields, [guard = QPointer<FilesystemCheckDialog>(this)]
            (const QJsonObject &result, const QString &error) {
        if (!guard || !guard->isVisible()) return;
        guard->busy = false;
        if (error.isEmpty()) guard->showReport(result);
        else guard->status->setText(error);
        guard->updateControls();
    });
}

void FilesystemCheckDialog::showReport(const QJsonObject &report) {
    const auto outcome = report["status"].toString();
    if ((outcome != "clean" && outcome != "findings" && outcome != "incomplete") || !report["findings"].isArray()) {
        status->setText("The image reader returned an incomplete report.");
        return;
    }
    const bool working = report["mode"].toString() == "working";
    const auto format = report["format"].toString();
    if (working) {
        checkedDirty = report["dirty"].toBool();
        identity->setText(QString("Working image · %1%2").arg(format,
            checkedDirty ? " · Unsaved changes included" : ""));
    } else {
        identity->setText(QString("Source %1 · %2 · Definition %3\nSHA-256 %4")
            .arg(report["source_name"].toString(), report["container"].toString().toUpper(), format,
                 report["source_sha256"].toString()));
    }
    if (outcome == "incomplete") {
        status->setText(QString("Check incomplete while %1. %2")
                        .arg(phaseLabel(report["phase"].toString()), report["message"].toString()));
        return;
    }
    if (outcome == "clean") {
        status->setText("No inconsistencies found in the checked directory entries, extents, and allocation references.");
        return;
    }
    const int count = report["finding_count"].toInt();
    const int omitted = report["omitted"].toInt();
    omittedFindings = omitted;
    status->setText(omitted ? QString("%1 findings · %2 omitted from this report").arg(count).arg(omitted) :
                    QString(count == 1 ? "%1 finding" : "%1 findings").arg(count));
    if (working) checkedRevision = report["revision"].toString();
    checkedDefinition = report["definition_sha256"].toString();
    repairRestriction = reviewOnlyReason(report);
    baseFingerprint = report["base_sha256"].toString();
    checkedBlockCount = report["block_count"].toInt();
    findings = report["findings"].toArray();
    table->setRowCount(findings.size());
    for (int row = 0; row < findings.size(); ++row) {
        const auto item = findings.at(row).toObject();
        const QStringList values{findingLabel(item["code"].toString()), number(item["slot"]),
                                 number(item["block"]), number(item["pointer"], 1), number(item["related_slot"]),
                                 number(item["related_pointer"], 1), number(item["observed"]),
                                 item["expected"].toString()};
        for (int col = 0; col < values.size(); ++col)
            table->setItem(row, col, new QTableWidgetItem(values.at(col)));
    }
    if (!findings.isEmpty()) table->selectRow(0);
}


void FilesystemCheckDialog::showRepairPlan() {
    QDialog plan(this);
    plan.setWindowTitle("Filesystem Repair Plan");
    plan.resize(680, 480);
    auto *layout = new QVBoxLayout(&plan);
    auto *details = new QPlainTextEdit(&plan);
    details->setObjectName("filesystemRepairPlan");
    details->setReadOnly(true);
    QStringList lines{identity->text()};
    if (!checkedRevision.isEmpty()) lines[0] = mode->currentText() + (checkedDirty ? " · Unsaved changes included" : "");
    lines << "Reviewing this plan does not change the image.";
    const bool canApply = repairRestriction.isEmpty() && !findings.isEmpty();
    if (canApply)
        lines << (findings.size() == 1 ? QString("Proposed change to 1 directory byte.") :
                  QString("Proposed changes to %1 directory bytes.").arg(findings.size()));
    else
        lines << "Review only. " + repairRestriction;
    if (omittedFindings)
        lines << QString("Partial plan. %1 findings were omitted.").arg(omittedFindings);
    for (const auto &value : findings) {
        const auto finding = value.toObject();
        QStringList evidence{findingLabel(finding["code"].toString())};
        for (const auto &[key, label] : {std::pair{"slot", "Slot"}, {"block", "Block"},
                                         {"pointer", "Pointer"}, {"related_slot", "Related slot"},
                                         {"related_pointer", "Related pointer"}, {"observed", "Observed"}}) {
            const auto detail = number(finding[key], QString(key).endsWith("pointer") ? 1 : 0);
            if (!detail.isEmpty()) evidence << QString("%1 %2").arg(label, detail);
        }
        if (!finding["expected"].toString().isEmpty())
            evidence << finding["expected"].toString();
        lines << "" << evidence.join(" · ") << repairAdvice(finding);
    }
    lines << "";
    if (!baseFingerprint.isEmpty()) lines << "Source SHA-256 " + baseFingerprint;
    if (!checkedRevision.isEmpty()) lines << "Working revision " + checkedRevision;
    if (!checkedDefinition.isEmpty()) lines << "Disk definition SHA-256 " + checkedDefinition;
    details->setPlainText(lines.join('\n'));
    layout->addWidget(details);
    if (!references.isEmpty()) {
        auto *fields = new QFormLayout;
        auto *reference = new QComboBox(&plan);
        reference->setObjectName("filesystemRepairReference");
        reference->addItem("Choose an open image");
        for (const auto &source : references) reference->addItem(source.label);
        auto *slot = new QComboBox(&plan);
        slot->setObjectName("filesystemRepairReferenceSlot");
        QSet<int> seen;
        for (const auto &value : findings) {
            const auto finding = value.toObject();
            for (const auto *key : {"slot", "related_slot"}) {
                const int index = finding[key].toInt(-1);
                if (index < 0 || seen.contains(index)) continue;
                seen.insert(index);
                slot->addItem(QString("Directory slot %1").arg(index), index);
            }
        }
        fields->addRow("Reference image", reference);
        fields->addRow("Compare", slot);
        layout->addLayout(fields);

        auto *evidence = new QPlainTextEdit(&plan);
        evidence->setObjectName("filesystemRepairReferenceEvidence");
        evidence->setReadOnly(true);
        evidence->setPlainText("Choose a known-good copy. Compare the same slot only if the entries correspond.");
        layout->addWidget(evidence);
        auto compare = [this, reference, slot, evidence] {
            const int index = reference->currentIndex() - 1;
            if (index < 0 || slot->currentIndex() < 0) {
                evidence->setPlainText("Choose a reference image and a directory slot.");
                return;
            }
            const int directorySlot = slot->currentData().toInt();
            QStringList damagedEvidence;
            for (const auto &value : findings) {
                const auto finding = value.toObject();
                if (finding["slot"].toInt(-1) != directorySlot &&
                    finding["related_slot"].toInt(-1) != directorySlot) continue;
                auto description = findingLabel(finding["code"].toString());
                if (finding["block"].isDouble()) description += " · Block " + number(finding["block"]);
                if (finding["observed"].isDouble()) description += " · Observed " + number(finding["observed"]);
                damagedEvidence << description;
            }
            reference->setEnabled(false);
            slot->setEnabled(false);
            evidence->setPlainText("Reading reference directory…");
            references.at(index).request({{"op", "filesystem_structure"}, {"view", "directory"},
                                          {"start", directorySlot}, {"limit", 1}},
                [reference = QPointer(reference), slot, evidence, directorySlot, damagedEvidence, definition = checkedDefinition]
                (const QJsonObject &result, const QString &error) {
                    if (!reference) return;
                    reference->setEnabled(true);
                    slot->setEnabled(true);
                    if (!error.isEmpty()) {
                        evidence->setPlainText(error);
                        return;
                    }
                    if (definition.isEmpty() || result["definition_sha256"].toString() != definition) {
                        evidence->setPlainText("The reference uses a different disk definition. Choose a copy opened with the checked definition.");
                        return;
                    }
                    const auto rows = result["rows"].toArray();
                    if (rows.size() != 1 || rows.first().toObject()["slot"].toInt(-1) != directorySlot) {
                        evidence->setPlainText("That directory slot is unavailable in the reference.");
                        return;
                    }
                    const auto row = rows.first().toObject();
                    QStringList lines{QString("Checked slot %1").arg(directorySlot)};
                    lines << damagedEvidence << ""
                          << QString("Reference slot %1 · %2").arg(directorySlot).arg(row["kind"].toString());
                    const auto revision = result["revision"].toString();
                    if (result["dirty"].toBool()) lines << "The reference includes unsaved changes.";
                    if (row["kind"] == "file") {
                        const auto extension = row["extension"].toString();
                        const auto name = row["name"].toString() + (extension.isEmpty() ? QString() : "." + extension);
                        lines << QString("User %1 · %2 · Extent %3 · %4 records")
                                     .arg(row["user"].toInt()).arg(name).arg(row["extent"].toInt())
                                     .arg(row["record_count"].toInt());
                        QStringList pointers;
                        const auto blocks = row["pointers"].toArray();
                        for (int i = 0; i < blocks.size(); ++i)
                            if (blocks.at(i).isDouble())
                                pointers << QString("Pointer %1 → block %2").arg(i + 1).arg(blocks.at(i).toInt());
                        lines << (pointers.isEmpty() ? "No allocated blocks." : pointers.join(" · "));
                    }
                    lines << "Verify that the reference entry corresponds to the damaged entry. Slot numbers alone do not establish ownership.";
                    if (!revision.isEmpty()) lines << "Reference revision " + revision;
                    evidence->setPlainText(lines.join('\n'));
                });
        };
        connect(reference, &QComboBox::currentIndexChanged, &plan, compare);
        connect(slot, &QComboBox::currentIndexChanged, &plan, compare);
    }
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, &plan);
    if (canApply) {
        auto *apply = buttons->addButton("Apply to Working Image…", QDialogButtonBox::ActionRole);
        apply->setObjectName("filesystemRepairApply");
        apply->setAutoDefault(false);
        connect(apply, &QPushButton::clicked, &plan, [this, &plan] {
            if (QMessageBox::question(&plan, "Approve Filesystem Repair",
                "Clear the out-of-range extent bits shown in this plan? The selected disk definition determines "
                "where these bytes are written. Changes stay in the private working image until you Save.",
                QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Yes) return;
            plan.accept();
        });
    }
    connect(buttons, &QDialogButtonBox::rejected, &plan, &QDialog::reject);
    layout->addWidget(buttons);
    if (plan.exec() != QDialog::Accepted || !canApply) return;
    const auto revision = checkedRevision;
    busy = true;
    updateControls();
    request({{"op", "edit"}, {"action", "repair_extent_flags"}, {"revision", revision}, {"confirmed", true}},
            [guard = QPointer<FilesystemCheckDialog>(this)](const QJsonObject &, const QString &error) {
        if (!guard) return;
        guard->busy = false;
        if (error.isEmpty()) {
            guard->clearReport();
            guard->status->setText("Repair applied to the working image. Save or Discard from the image tab.");
        } else {
            guard->status->setText(error);
            guard->updateControls();
        }
    });
}
