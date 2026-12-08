// SPDX-License-Identifier: GPL-3.0-or-later
#include "image_comparison.h"
#include "filename_policy.h"

#include <QDir>
#include <QCheckBox>
#include <QCloseEvent>
#include <QLineEdit>
#include <QCryptographicHash>
#include <QTimer>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QSettings>
#include <QStandardPaths>
#include <QTemporaryDir>
#include <memory>

#include <QComboBox>
#include <QDialogButtonBox>
#include <QHeaderView>
#include <QJsonDocument>
#include <QLabel>
#include <QPlainTextEdit>
#include <QPointer>
#include <QPushButton>
#include <QSet>
#include <QTabWidget>
#include <QTableWidget>
#include <QVBoxLayout>
#include <algorithm>
#include <utility>

namespace {
QString comparisonStatus(const QJsonObject &row) {
    const auto status = row["status"].toString();
    if (status == "added") return "Added";
    if (status == "removed") return "Removed";
    if (status == "unavailable")
        return row["attributes_changed"].toBool() ? "Content unavailable, attributes changed" : "Could not compare";
    if (status == "identical") return "Identical";
    if (row["content_changed"].toBool())
        return row["attributes_changed"].toBool() ? "Content and attributes changed" : "Content changed";
    return "Attributes changed";
}

QString attributes(const QJsonObject &file) {
    const int flags = file["attr"].toInt();
    if (!flags) return "None";
    QStringList names;
    for (int bit = 0; bit < 4; ++bit)
        if (flags & (1 << bit)) names << QString("F%1").arg(bit + 1);
    if (flags & 256) names << "RO";
    if (flags & 512) names << "SYS";
    if (flags & 1024) names << "ARC";
    if (flags & 0x3800) names << "Password protection";
    return names.isEmpty() ? QString::number(flags) : names.join(", ");
}

QString blocks(const QJsonObject &extent) {
    QStringList pointers;
    for (const auto &pointer : extent["pointers"].toArray())
        pointers << (pointer.isNull() ? QString("–") : QString::number(pointer.toInt()));
    return pointers.join(", ");
}

QString slotText(const QJsonObject &slot) {
    if (slot.isEmpty()) return "Unused or absent";
    const auto kind = slot["kind"].toString();
    if (kind == "label") return "Disk label";
    if (kind == "timestamp") return "Timestamp";
    if (kind == "password") return "Password metadata";
    if (kind == "unknown") return "Unknown entry";
    const auto extension = slot["extension"].toString();
    return QString("User %1 · %2%3 · extent %4")
        .arg(slot["user"].toInt()).arg(slot["name"].toString(), extension.isEmpty() ? QString() : "." + extension)
        .arg(slot["extent"].toInt());
}

QTableWidget *makeTable(QWidget *parent, const QStringList &columns, const char *name) {
    auto *table = new QTableWidget(0, columns.size(), parent);
    table->setObjectName(name);
    table->setHorizontalHeaderLabels(columns);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->verticalHeader()->hide();
    table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    table->horizontalHeader()->setStretchLastSection(true);
    return table;
}

QPlainTextEdit *makeDetails(QWidget *parent, const char *name) {
    auto *field = new QPlainTextEdit(parent);
    field->setObjectName(name);
    field->setReadOnly(true);
    field->setMaximumHeight(145);
    return field;
}

void appendRow(QTableWidget *table, const QStringList &values) {
    const int row = table->rowCount();
    table->insertRow(row);
    for (int col = 0; col < values.size(); ++col)
        table->setItem(row, col, new QTableWidgetItem(values.at(col)));
}
}

ImageComparison::ImageComparison(Source left, QList<Source> targets, QSettings &settings, QWidget *parent)
    : QDialog(parent), settings(settings), left(std::move(left)), targets(std::move(targets)) {
    setAttribute(Qt::WA_DeleteOnClose);
    setWindowModality(Qt::ApplicationModal);
    setObjectName("imageComparison");
    setWindowTitle("Compare Images");
    resize(900, 600);

    auto *layout = new QVBoxLayout(this);
    auto *selection = new QHBoxLayout;
    auto *leftLabel = new QLabel("Left: " + this->left.label, this);
    leftLabel->setTextFormat(Qt::PlainText);
    selection->addWidget(leftLabel, 1);
    auto *rightLabel = new QLabel("Right", this);
    selection->addWidget(rightLabel);
    targetPicker = new QComboBox(this);
    targetPicker->setObjectName("imageComparisonTarget");
    rightLabel->setBuddy(targetPicker);
    targetPicker->setAccessibleName("Right image tab");
    for (const auto &choice : this->targets) targetPicker->addItem(choice.label);
    selection->addWidget(targetPicker, 1);
    compare = new QPushButton("Compare", this);
    compare->setObjectName("imageComparisonRun");
    compare->setDefault(true);
    selection->addWidget(compare);
    layout->addLayout(selection);
    status = new QLabel(this);
    status->setObjectName("imageComparisonStatus");
    status->setTextFormat(Qt::PlainText);
    status->setWordWrap(true);
    layout->addWidget(status);
    summary = new QLabel(this);
    summary->setObjectName("imageComparisonSummary");
    summary->setTextFormat(Qt::PlainText);
    summary->setWordWrap(true);
    layout->addWidget(summary);

    results = new QTabWidget(this);
    results->hide();
    auto *files = new QWidget(results);
    auto *fileLayout = new QVBoxLayout(files);
    auto *filters = new QHBoxLayout;
    areas = new QComboBox(files);
    areas->setObjectName("imageComparisonArea");
    areas->setAccessibleName("User area");
    filter = new QComboBox(files);
    filter->setObjectName("imageComparisonFilter");
    filter->setAccessibleName("File result filter");
    filter->addItems({"All results", "Differences", "Identical files", "Could not compare"});
    filters->addWidget(areas);
    filters->addWidget(filter);
    filters->addStretch();
    fileLayout->addLayout(filters);
    fileTable = makeTable(files, {"User", "File", "Result", "Directory structure"}, "imageComparisonFiles");
    fileLayout->addWidget(fileTable, 1);
    fileDetails = makeDetails(files, "imageComparisonFileDetails");
    fileLayout->addWidget(fileDetails);
    auto *recovery = new QHBoxLayout;
    for (int side = 0; side < 2; ++side) {
        const QString label = side == 0 ? "Left" : "Right";
        viewCopy[side] = new QPushButton("View " + label + "…", files);
        exportCopy[side] = new QPushButton("Export " + label + "…", files);
        viewCopy[side]->setObjectName("comparisonView" + label);
        exportCopy[side]->setObjectName("comparisonExport" + label);
        recovery->addWidget(viewCopy[side]);
        recovery->addWidget(exportCopy[side]);
        connect(viewCopy[side], &QPushButton::clicked, this, [this, side] { recover(side, true); });
        connect(exportCopy[side], &QPushButton::clicked, this, [this, side] { recover(side, false); });
    }
    auto *batch=new QPushButton("Review recovery batch…",files);batch->setObjectName("comparisonReviewBatch");
    recovery->addWidget(batch);connect(batch,&QPushButton::clicked,this,&ImageComparison::reviewBatch);
    fileTable->setSelectionMode(QAbstractItemView::ExtendedSelection);
    recovery->addStretch();
    fileLayout->addLayout(recovery);
    results->addTab(files, "Files");

    auto *directory = new QWidget(results);
    auto *slotLayout = new QVBoxLayout(directory);
    slotTable = makeTable(directory, {"Slot", "Left entry", "Right entry", "Result"}, "imageComparisonDirectory");
    slotLayout->addWidget(slotTable, 1);
    slotDetails = makeDetails(directory, "imageComparisonSlotDetails");
    slotLayout->addWidget(slotDetails);
    results->addTab(directory, "Directory Differences");
    layout->addWidget(results, 1);
    auto *close = new QDialogButtonBox(QDialogButtonBox::Close, this);
    layout->addWidget(close);

    connect(compare, &QPushButton::clicked, this, &ImageComparison::beginComparison);
    connect(close, &QDialogButtonBox::rejected, this, &QDialog::reject);
    connect(this, &QDialog::finished, this, [this] {
        if (pendingSide >= 0) source(pendingSide).cancel();
    });
    connect(targetPicker, &QComboBox::currentIndexChanged, this, [this] {
        results->hide();
        summary->clear();
        status->clear();
    });
    connect(areas, &QComboBox::currentIndexChanged, this, &ImageComparison::renderFiles);
    connect(filter, &QComboBox::currentIndexChanged, this, &ImageComparison::renderFiles);
    connect(fileTable, &QTableWidget::itemSelectionChanged, this, &ImageComparison::showFileDetails);
    connect(slotTable, &QTableWidget::itemSelectionChanged, this, &ImageComparison::showSlotDetails);
}

const ImageComparison::Source &ImageComparison::source(int side) const {
    return side == 0 ? left : targets.at(target);
}

void ImageComparison::beginComparison() {
    target = targetPicker->currentIndex();
    if (target < 0) return;
    compare->setEnabled(false);
    targetPicker->setEnabled(false);
    results->hide();
    summary->clear();
    sides[0] = {};
    sides[1] = {};
    contentNames.clear();
    fileKeys.clear();
    slotKeys.clear();
    fileResults = {};
    directoryResults = {};
    collect(0, false);
}

void ImageComparison::send(int side, QJsonObject fields, std::function<void(QJsonObject)> accept) {
    pendingSide = side;
    source(side).request(std::move(fields), [guard = QPointer<ImageComparison>(this), accept = std::move(accept)]
                         (QJsonObject result, const QString &error) {
        if (!guard || !guard->isVisible()) return;
        guard->pendingSide = -1;
        if (error.isEmpty()) accept(std::move(result));
        else guard->fail(error);
    });
}

void ImageComparison::collect(int side, bool directory, int offset) {
    status->setText(directory ? "Reading directory structures…" : "Reading file lists…");
    auto &data = sides[side];
    QJsonObject fields{{"op", directory ? "filesystem_structure" : "comparison_manifest"},
                       {"start", offset}, {"limit", 128}};
    if (directory) fields["view"] = "directory";
    if (!data.manifest.isEmpty()) fields["revision"] = data.manifest["revision"];
    send(side, fields, [this, side, directory, offset](const QJsonObject &result) {
        auto &data = sides[side];
        const auto revision = result["revision"].toString();
        if (!result["rows"].isArray() || revision.isEmpty() ||
            (!data.manifest.isEmpty() && revision != data.manifest["revision"].toString())) {
            fail("The image reader returned an incomplete comparison page.");
            return;
        }
        if (!directory && offset == 0) {
            data.manifest = result;
            data.manifest.remove("rows");
        }
        if (directory) {
            data.directorySlots = result["directory_slots"].toInt();
            data.directoryBlocks = result["directory_blocks"].toInt();
            data.blockSize = result["block_size"].toInt();
        }
        for (const auto &value : result["rows"].toArray()) {
            const auto row = value.toObject();
            if (!directory) {
                data.files.insert(row["name"].toString(), row);
            } else if (row["kind"].toString() != "unused") {
                data.directory.insert(row["slot"].toInt(), row);
                if (row["kind"].toString() == "file") {
                    const auto extension = row["extension"].toString();
                    const auto name = QString("%1").arg(row["user"].toInt(), 2, 10, QLatin1Char('0'))
                        + row["name"].toString().toUpper() + (extension.isEmpty() ? QString() : "." + extension.toUpper());
                    data.extents[name].append(row);
                }
            }
        }
        const int next = result["next_start"].toInt(-1);
        if (next > offset) { collect(side, directory, next); return; }
        if (!directory) { collect(side, true); return; }
        if (side == 0) { collect(1, false); return; }

        for (auto it = sides[0].files.cbegin(); it != sides[0].files.cend(); ++it) {
            fileKeys << it.key();
            const auto other = sides[1].files.value(it.key());
            if (!other.isEmpty() && it.value()["size"] == other["size"]) contentNames << it.key();
        }
        for (const auto &name : sides[1].files.keys())
            if (!sides[0].files.contains(name)) fileKeys << name;
        std::sort(fileKeys.begin(), fileKeys.end());
        slotKeys = sides[0].directory.keys();
        for (const auto slot : sides[1].directory.keys())
            if (!sides[0].directory.contains(slot)) slotKeys << slot;
        std::sort(slotKeys.begin(), slotKeys.end());
        fingerprint(0, 0);
    });
}

void ImageComparison::fingerprint(int side, int offset) {
    if (offset >= contentNames.size()) {
        if (side == 0) fingerprint(1, 0);
        else classify(false);
        return;
    }
    status->setText(QString("Reading file contents · %1 of %2 files on %3")
                    .arg(offset + 1).arg(contentNames.size()).arg(side == 0 ? "left" : "right"));
    QJsonArray names;
    for (int index = offset; index < contentNames.size() && names.size() < 8; ++index)
        names.append(contentNames.at(index));
    send(side, {{"op", "comparison_fingerprints"}, {"names", names},
                {"revision", sides[side].manifest["revision"]}}, [this, side, offset, names](const QJsonObject &result) {
        const auto hashes = result["rows"].toArray();
        if (result["revision"] != sides[side].manifest["revision"] || hashes.size() != names.size()) {
            fail("The image reader returned incomplete file fingerprints.");
            return;
        }
        for (const auto &value : hashes) {
            const auto row = value.toObject();
            auto &file = sides[side].files[row["name"].toString()];
            if (row["sha256"].isString()) file["sha256"] = row["sha256"];
            if (row["error"].isString()) file["read_error"] = row["error"];
        }
        fingerprint(side, offset + names.size());
    });
}

void ImageComparison::classify(bool directory, int offset) {
    const int count = directory ? slotKeys.size() : fileKeys.size();
    if (offset >= count) {
        if (directory) verifyRevision(0);
        else classify(true);
        return;
    }
    status->setText(directory ? "Comparing directory slots…" : "Comparing files…");
    QJsonArray pairs;
    qsizetype bytes = 0;
    for (int index = offset; index < count && pairs.size() < 64; ++index) {
        QJsonObject pair;
        for (int side = 0; side < 2; ++side) {
            QJsonObject row;
            if (directory) {
                row = sides[side].directory.value(slotKeys.at(index));
            } else {
                const auto name = fileKeys.at(index);
                row = sides[side].files.value(name);
                if (!row.isEmpty()) row["extents"] = sides[side].extents.value(name);
            }
            if (!row.isEmpty()) pair[side == 0 ? "left" : "right"] = row;
        }
        // Leave room for the request envelope and the broker's 2 MiB input limit.
        const auto size = QJsonDocument(pair).toJson(QJsonDocument::Compact).size();
        if (size > 1500000) {
            fail("The directory structure for one file is too large to compare.");
            return;
        }
        if (bytes + size > 1500000) break;
        bytes += size;
        pairs.append(pair);
    }
    send(0, {{"op", "comparison_classify"}, {"view", directory ? "directory" : "files"},
             {"left_definition", sides[0].manifest["definition_sha256"]},
             {"right_definition", sides[1].manifest["definition_sha256"]}, {"pairs", pairs}},
         [this, directory, offset, count = pairs.size()](const QJsonObject &result) {
        const auto rows = result["rows"].toArray();
        if (rows.size() != count) {
            fail("The image reader returned incomplete comparison results.");
            return;
        }
        auto &destination = directory ? directoryResults : fileResults;
        for (const auto &value : rows) destination.append(value);
        classify(directory, offset + count);
    });
}

void ImageComparison::verifyRevision(int side) {
    send(side, {{"op", "comparison_manifest"}, {"limit", 1}, {"revision", sides[side].manifest["revision"]}},
         [this, side](const QJsonObject &result) {
        if (result["revision"] != sides[side].manifest["revision"]) {
            fail("A working image changed. Compare the tabs again.");
        } else if (side == 0) {
            verifyRevision(1);
        } else {
            render();
        }
    });
}

void ImageComparison::fail(const QString &message) {
    status->setText(message);
    compare->setEnabled(true);
    targetPicker->setEnabled(true);
}

void ImageComparison::render() {
    QStringList description;
    for (int side = 0; side < 2; ++side) {
        const auto &data = sides[side];
        description << QString("%1: %2 · %3 · %4 directory slots%5")
                       .arg(side == 0 ? "Left" : "Right", source(side).label, data.manifest["format"].toString())
                       .arg(data.directorySlots)
                       .arg(data.manifest["dirty"].toBool() ? " · Unsaved changes included" : "");
        const auto total = data.manifest["total_bytes"].toInteger(-1);
        const auto free = data.manifest["free_bytes"].toInteger(-1);
        if (data.blockSize > 0 && free >= 0 && total >= free) {
            const auto allocated = (total - free) / data.blockSize - data.directoryBlocks;
            description.last() += QString(" · %1 directory blocks, %2 allocated, %3 free")
                                  .arg(data.directoryBlocks).arg(allocated).arg(free / data.blockSize);
        }
    }
    if (sides[0].manifest["definition_sha256"] != sides[1].manifest["definition_sha256"])
        description << "Disk definitions differ. Allocation block numbers are local to each side.";
    summary->setText(description.join('\n'));
    QSet<int> users;
    for (const auto &row : fileResults) users.insert(row.toObject()["user"].toInt());
    auto orderedUsers = users.values();
    std::sort(orderedUsers.begin(), orderedUsers.end());
    areas->clear();
    areas->addItem("All user areas", -1);
    for (const int user : orderedUsers) areas->addItem(QString("User %1").arg(user), user);

    slotTable->setRowCount(0);
    visibleSlots.clear();
    for (const auto &value : directoryResults) {
        const auto row = value.toObject();
        const auto result = row["status"].toString();
        if (result == "identical") continue;
        const int slot = row["slot"].toInt();
        visibleSlots << slot;
        appendRow(slotTable, {QString::number(slot), slotText(sides[0].directory.value(slot)),
                             slotText(sides[1].directory.value(slot)),
                             result == "unavailable" ? "Blocks incomparable" :
                             result == "added" ? "Added" : result == "removed" ? "Removed" : "Changed"});
    }
    results->show();
    renderFiles();
    if (slotTable->rowCount()) slotTable->selectRow(0);
    showSlotDetails();
    status->setText(QString("%1 file identities · %2 directory slots with differences or incomplete comparisons")
                    .arg(fileResults.size()).arg(visibleSlots.size()));
    compare->setEnabled(true);
    targetPicker->setEnabled(true);
}

void ImageComparison::renderFiles() {
    fileTable->setRowCount(0);
    visibleFiles.clear();
    const int user = areas->currentData().toInt();
    for (const auto &value : fileResults) {
        const auto row = value.toObject();
        const int area = row["user"].toInt();
        const auto status = row["status"].toString();
        const auto structure = row["structure"].toObject();
        QStringList flags;
        if (structure["slots_changed"].toBool()) flags << "Slots";
        if (structure["extents_changed"].toBool()) flags << "Extents";
        if (structure["allocation_changed"].toBool()) flags << "Allocation";
        if (user >= 0 && area != user) continue;
        if ((filter->currentIndex() == 1 && (status == "identical" || status == "unavailable")
             && flags.isEmpty() && !row["attributes_changed"].toBool()) ||
            (filter->currentIndex() == 2 && status != "identical") ||
            (filter->currentIndex() == 3 && status != "unavailable")) continue;
        if (!structure.isEmpty() && structure["allocation_changed"].isNull()) flags << "Blocks incomparable";
        visibleFiles << row["name"].toString();
        appendRow(fileTable, {QString::number(area), row["filename"].toString(), comparisonStatus(row), flags.join(", ")});
    }
    if (fileTable->rowCount()) fileTable->selectRow(0);
    showFileDetails();
}

void ImageComparison::showFileDetails() {
    const auto selected = fileTable->selectionModel()->selectedRows();
    const int row = selected.isEmpty() ? -1 : selected.first().row();
    for (int side = 0; side < 2; ++side) {
        const auto file = row >= 0 && row < visibleFiles.size()
            ? sides[side].files.value(visibleFiles.at(row)) : QJsonObject{};
        const bool available = pendingSide < 0 && !file.isEmpty() && !file["read_error"].isString();
        viewCopy[side]->setEnabled(available);
        exportCopy[side]->setEnabled(available);
    }
    if (row < 0 || row >= visibleFiles.size()) {
        fileDetails->setPlainText("No files match these filters.");
        return;
    }
    const auto name = visibleFiles.at(row);
    QStringList lines;
    for (int side = 0; side < 2; ++side) {
        const auto file = sides[side].files.value(name);
        const auto label = source(side).label;
        if (file.isEmpty()) {
            lines << label + ": Absent";
            continue;
        }
        lines << QString("%1 · User %2: %3 logical bytes · Attributes %4").arg(label).arg(name.left(2).toInt()).arg(file["size"].toInteger()).arg(attributes(file));
        if (file["read_error"].isString()) lines << "Content read failed (" + file["read_error"].toString() + ").";
        else lines << ((file["sha256"].isString() || file["verified_read"].toBool()) ? "Complete content read." : "Complete content read not yet verified.");
        for (const auto &value : sides[side].extents.value(name)) {
            const auto extent = value.toObject();
            lines << QString("  Slot %1 · extent %2 · blocks %3")
                     .arg(extent["slot"].toInt()).arg(extent["extent"].toInt()).arg(blocks(extent));
        }
    }
    fileDetails->setPlainText(lines.join('\n'));
}

void ImageComparison::recover(int side, bool preview) {
    const auto selected = fileTable->selectionModel()->selectedRows();
    const int row = selected.isEmpty() ? -1 : selected.first().row();
    if (pendingSide >= 0 || row < 0 || row >= visibleFiles.size()) return;
    const auto name = visibleFiles.at(row);
    if (!sides[side].files.contains(name)) return;
    const auto filename = fileTable->item(row, 1)->text();
    QString destination;
    std::shared_ptr<QTemporaryDir> temporary;
    if (preview) {
        temporary = std::make_shared<QTemporaryDir>();
        if (!temporary->isValid()) {
            status->setText("Cannot create a private file preview.");
            return;
        }
        destination = temporary->filePath("preview");
    } else {
        FilenamePolicy policy;
        policy.load(settings);
        const auto suggested = policy.translate(filename);
        const auto problem = FilenamePolicy::validateHostName(suggested);
        if (!problem.isEmpty()) {
            status->setText(problem);
            return;
        }
        auto folder = settings.value("exports/directory",
            QStandardPaths::writableLocation(QStandardPaths::DownloadLocation)).toString();
        if (!QDir(folder).exists()) folder = QDir::homePath();
        destination = QFileDialog::getSaveFileName(this, "Export compared file",
            QDir(folder).filePath(suggested), "All files (*)", nullptr, QFileDialog::DontConfirmOverwrite);
        if (destination.isEmpty()) return;
        const auto invalid = FilenamePolicy::validateHostName(QFileInfo(destination).fileName());
        if (!invalid.isEmpty()) {
            status->setText(invalid);
            return;
        }
        settings.setValue("exports/directory", QFileInfo(destination).absolutePath());
    }
    compare->setEnabled(false);
    targetPicker->setEnabled(false);
    pendingSide = side;
    showFileDetails();
    status->setText(preview ? "Reading selected copy…" : "Exporting selected copy…");
    source(side).request({{"op", "comparison_recover"}, {"name", name}, {"destination", destination},
                          {"revision", sides[side].manifest["revision"]}, {"preview", preview}},
        [guard = QPointer<ImageComparison>(this), side, name, filename, temporary, destination]
        (const QJsonObject &result, const QString &error) {
            if (!guard || !guard->isVisible()) return;
            guard->pendingSide = -1;
            guard->compare->setEnabled(true);
            guard->targetPicker->setEnabled(true);
            if (!error.isEmpty()) {
                guard->showFileDetails();
                guard->status->setText(error);
                return;
            }
            auto file = guard->sides[side].files.value(name);
            file["verified_read"] = true;
            guard->sides[side].files[name] = file;
            guard->showFileDetails();
            if (!temporary) {
                guard->status->setText("Exported to " + destination);
                return;
            }
            QFile fileData(destination);
            if (!fileData.open(QIODevice::ReadOnly)) {
                guard->status->setText("Cannot read the private preview.");
                return;
            }
            guard->status->setText("Read " + filename + " from " + guard->source(side).label);
            guard->source(side).view(fileData.readAll(),
                filename + " · " + guard->source(side).label, result["truncated"].toBool(), guard->fileTable);
        });
}

void ImageComparison::showSlotDetails() {
    const int row = slotTable->currentRow();
    if (row < 0 || row >= visibleSlots.size()) {
        slotDetails->setPlainText("No directory slot differences found.");
        return;
    }
    const int slot = visibleSlots.at(row);
    QStringList lines;
    for (int side = 0; side < 2; ++side) {
        const auto record = sides[side].directory.value(slot);
        lines << QString("%1: %2").arg(side == 0 ? "Left" : "Right", slotText(record));
        if (record["kind"].toString() == "file") {
            lines << QString("  Records %1 · Attributes %2 · Blocks %3")
                     .arg(record["record_count"].toInt())
                     .arg(attributes(QJsonObject{{"attr", record["attributes"]}}), blocks(record));
        }
    }
    slotDetails->setPlainText(lines.join('\n'));
}

namespace {
class RecoveryReview : public QDialog {
public:
    using QDialog::QDialog;
    bool running=false;
    std::function<void()> cancelBatch;
    void reject() override {if(running){if(cancelBatch)cancelBatch();}else QDialog::reject();}
protected:
    void closeEvent(QCloseEvent *event) override {if(running){if(cancelBatch)cancelBatch();event->ignore();}else QDialog::closeEvent(event);}
};
}

void ImageComparison::reviewBatch() {
    if(pendingSide>=0 || !results->isVisible())return;
    const auto selected=fileTable->selectionModel()->selectedRows();
    QStringList names;
    for(const auto &row:selected)if(row.row()<visibleFiles.size())names<<visibleFiles[row.row()];
    if(names.isEmpty()){status->setText("Select files to review; Shift or Cmd/Ctrl selects several rows.");return;}
    if(names.size()>256){status->setText("Review at most 256 files per batch.");return;}
    auto *dialog=new RecoveryReview(this);dialog->setAttribute(Qt::WA_DeleteOnClose);dialog->setWindowModality(Qt::ApplicationModal);dialog->setObjectName("reviewedBatchRecovery");dialog->setWindowTitle("Review file recovery");dialog->resize(1150,680);
    auto *layout=new QVBoxLayout(dialog);
    auto *notice=new QLabel("Choose each source explicitly. Complete reads and fingerprints are checked before recovering each copy. Exports preserve stored bytes; imports change only the destination's private working image until Save. Unsupported attribute bits are shown but not transferred.");notice->setWordWrap(true);layout->addWidget(notice);
    auto *mode=new QComboBox;mode->setObjectName("recoveryBatchDestination");mode->addItem("Export to a folder",-1);
    for(int side=0;side<2;++side)if(source(side).importFiles && source(side).writable)mode->addItem("Import into "+source(side).label,side);
    layout->addWidget(mode);
    auto *folder=new QLineEdit(settings.value("exports/directory",QDir::homePath()).toString());folder->setObjectName("recoveryBatchFolder");auto *folderRow=new QHBoxLayout;folderRow->addWidget(new QLabel("Export folder:"));folderRow->addWidget(folder,1);auto *choose=new QPushButton("Choose…");choose->setAutoDefault(false);folderRow->addWidget(choose);layout->addLayout(folderRow);
    connect(choose,&QPushButton::clicked,dialog,[=]{const auto path=QFileDialog::getExistingDirectory(dialog,"Recovery export folder",folder->text());if(!path.isEmpty())folder->setText(path);});
    auto *table=new QTableWidget(names.size(),8);table->setObjectName("recoveryBatchReview");table->setHorizontalHeaderLabels({"User / file","Left copy","Right copy","Recover from","Export filename","Import CP/M name","Replace in image","Outcome"});table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);table->horizontalHeader()->setStretchLastSection(true);layout->addWidget(table,1);
    FilenamePolicy policy;policy.load(settings);
    const auto description=[&](int side,const QString &name){const auto file=sides[side].files.value(name);return file.isEmpty()?QString("Absent"):QString("%1 bytes · %2\n%3").arg(file["size"].toInteger()).arg(attributes(file),file["sha256"].isString()?"Complete · SHA-256 "+file["sha256"].toString():file.contains("read_error")?"Unavailable / incomplete: "+file["read_error"].toString():QString("Complete read not checked yet"));};
    for(int row=0;row<names.size();++row){
        const auto name=names[row];auto *identity=new QTableWidgetItem(QString("User %1 · %2").arg(name.left(2).toInt()).arg(name.mid(2)));identity->setFlags(identity->flags()&~Qt::ItemIsEditable);table->setItem(row,0,identity);
        for(int side=0;side<2;++side){auto *item=new QTableWidgetItem(source(side).label+"\n"+description(side,name));item->setFlags(item->flags()&~Qt::ItemIsEditable);table->setItem(row,side+1,item);}
        auto *pick=new QComboBox;pick->addItem("Skip",-1);
        for(int side=0;side<2;++side){const auto f=sides[side].files.value(name);if(!f.isEmpty() && !f.contains("read_error"))pick->addItem(source(side).label,side);}
        table->setCellWidget(row,3,pick);
        table->setItem(row,4,new QTableWidgetItem("U"+name.left(2)+"_"+policy.translate(name.mid(2))));table->setItem(row,5,new QTableWidgetItem(name));
        auto *replace=new QCheckBox;replace->setAccessibleName("Replace an existing file in the destination image only");table->setCellWidget(row,6,replace);auto *outcome=new QTableWidgetItem("Not selected");outcome->setFlags(outcome->flags()&~Qt::ItemIsEditable);table->setItem(row,7,outcome);
    }
    auto *report=new QLabel("No source copies selected.");report->setObjectName("recoveryBatchStatus");report->setWordWrap(true);layout->addWidget(report);
    auto *controls=new QDialogButtonBox(QDialogButtonBox::Close);auto *run=controls->addButton("Recover reviewed files",QDialogButtonBox::ActionRole);run->setObjectName("recoveryBatchRun");run->setAutoDefault(false);layout->addWidget(controls);connect(controls,&QDialogButtonBox::rejected,dialog,&QDialog::reject);
    struct Item {int row,side;QString name,destination,hash;int attributes;bool replace;};
    struct Job {QList<Item> items;int index=0,completed=0,pending=-1,target=-1;bool cancelled=false;QJsonArray imports;std::shared_ptr<QTemporaryDir> temporary;QString destinationRevision;};
    auto job=std::make_shared<Job>();const auto sources=QList<Source>{source(0),source(1)};const auto snapshots=QList<Side>{sides[0],sides[1]};
    connect(dialog,&QObject::destroyed,[job,sources]{job->cancelled=true;if(job->pending>=0)sources[job->pending].cancel();});
    dialog->cancelBatch=[job,sources,report]{job->cancelled=true;if(job->pending>=0)sources[job->pending].cancel();report->setText("Cancelling; already completed exports will be retained.");};
    connect(run,&QPushButton::clicked,dialog,[=]{
        if(dialog->running)return;
        job->items.clear();job->imports={};job->index=0;job->completed=0;job->cancelled=false;job->target=mode->currentData().toInt();
        job->temporary=std::make_shared<QTemporaryDir>();if(!job->temporary->isValid()){report->setText("Cannot prepare private recovery files.");return;}
        QSet<QString> destinations;
        for(int row=0;row<names.size();++row){
            auto *pick=qobject_cast<QComboBox *>(table->cellWidget(row,3));const int side=pick->currentData().toInt();if(side<0)continue;
            const auto name=names[row];const auto file=snapshots[side].files.value(name);QString destination=table->item(row,job->target<0?4:5)->text();
            const bool replace=qobject_cast<QCheckBox *>(table->cellWidget(row,6))->isChecked();
            QString error;
            if(job->target<0){error=FilenamePolicy::validateHostName(destination);if(!QDir(folder->text()).exists())error="Choose an existing export folder.";if(QFileInfo::exists(QDir(folder->text()).filePath(destination)))error="Export destination already exists; choose a new name or skip this row.";}
            else{destination=destination.toUpper();table->item(row,5)->setText(destination);if(destination.size()<3)error="Enter a user-prefixed CP/M name, such as 00FILE.TXT.";if(snapshots[job->target].files.contains(destination)&&!replace)error="Destination file exists; explicitly enable Replace in image, rename it or skip.";}
            const auto key=destination.toCaseFolded();if(destinations.contains(key))error="Two selected rows have the same destination.";
            if(!error.isEmpty()){table->item(row,7)->setText(error);report->setText("Resolve the highlighted destination before running. No files were recovered by this attempt.");return;}
            destinations.insert(key);job->items.append({row,side,name,destination,file["sha256"].toString(),file["attr"].toInt()&0x70f,replace});
        }
        if(job->items.isEmpty()){report->setText("Select a source copy for at least one row.");return;}
        if(job->target>=0)job->destinationRevision=snapshots[job->target].manifest["revision"].toString();
        dialog->running=true;run->setEnabled(false);table->setEnabled(false);mode->setEnabled(false);folder->setEnabled(false);choose->setEnabled(false);
        const auto finish=[=](QString message){
            dialog->running=false;job->pending=-1;run->setEnabled(true);table->setEnabled(true);mode->setEnabled(true);folder->setEnabled(true);choose->setEnabled(true);
            for(int i=job->index;i<job->items.size();++i)table->item(job->items[i].row,7)->setText(job->cancelled?"Cancelled; not recovered":"Not recovered");
            if(job->target>=0 && !job->completed)for(const auto &item:job->items)if(table->item(item.row,7)->text().startsWith("Complete copy prepared"))table->item(item.row,7)->setText("Prepared only; not imported");
            report->setText(message+QString(" · %1 files completed.").arg(job->completed));
        };
        auto step=std::make_shared<std::function<void()>>();const std::weak_ptr<std::function<void()>> weakStep=step;
        *step=[=]{
            if(job->cancelled){finish("Cancelled; completed exports remain on disk. Prepared imports were not applied.");return;}
            if(job->index==job->items.size()){
                if(job->target<0){finish("Recovery exports complete. Source images are unchanged.");return;}
                job->pending=job->target;
                sources[job->target].importFiles(job->imports,job->destinationRevision,[guard=QPointer<RecoveryReview>(dialog),job,table,finish](QJsonObject,QString error){
                    if(!guard)return;
                    if(!error.isEmpty()){for(const auto &item:job->items)table->item(item.row,7)->setText("Not imported: "+error);job->completed=0;finish("Import was not applied: "+error);return;}
                    job->completed=job->items.size();for(const auto &item:job->items)table->item(item.row,7)->setText("Imported into private image; Save or Discard");finish("Reviewed files imported. Save publishes changes; Discard reverses them.");
                });return;
            }
            const auto item=job->items[job->index];
            if(item.hash.isEmpty()){
                job->pending=item.side;table->item(item.row,7)->setText("Verifying complete source bytes…");const auto keep=weakStep.lock();
                sources[item.side].request({{"op","comparison_fingerprints"},{"names",QJsonArray{item.name}},{"revision",snapshots[item.side].manifest["revision"]}},
                    [guard=QPointer<RecoveryReview>(dialog),job,table,item,finish,keep](QJsonObject result,QString error){
                        if(!guard)return;job->pending=-1;const auto rows=result["rows"].toArray();const auto row=rows.size()==1?rows[0].toObject():QJsonObject{};
                        if(!error.isEmpty() || !row["sha256"].isString()){table->item(item.row,7)->setText("Incomplete or unavailable; not recovered");++job->index;finish(error.isEmpty()?"Complete source bytes could not be verified.":error);return;}
                        job->items[job->index].hash=row["sha256"].toString();if(keep)QTimer::singleShot(0,guard,[keep]{(*keep)();});
                    });return;
            }
            const auto destination=job->target<0?QDir(folder->text()).filePath(item.destination):job->temporary->filePath(QString::number(job->index));
            job->pending=item.side;table->item(item.row,7)->setText("Reading reviewed copy…");
            const auto keep=weakStep.lock();
            sources[item.side].request({{"op","comparison_recover"},{"name",item.name},{"destination",destination},{"revision",snapshots[item.side].manifest["revision"]},{"expected_sha256",item.hash}},
                [guard=QPointer<RecoveryReview>(dialog),job,table,item,destination,finish,keep](QJsonObject,QString error){
                    if(!guard)return;job->pending=-1;
                    if(!error.isEmpty()){table->item(item.row,7)->setText("Failed: "+error);++job->index;finish("Recovery stopped: "+error);return;}
                    if(job->target>=0){job->imports.append(QJsonObject{{"name",item.destination},{"path",destination},{"text",false},{"replace",item.replace},{"attributes",item.attributes}});table->item(item.row,7)->setText("Complete copy prepared; not yet imported");}
                    else{++job->completed;table->item(item.row,7)->setText("Exported: "+destination);}
                    ++job->index;if(keep)QTimer::singleShot(0,guard,[keep]{(*keep)();});
                });
        };
        (*step)();
    });
    dialog->show();
}
