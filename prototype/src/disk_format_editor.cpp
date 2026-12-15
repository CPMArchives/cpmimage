// SPDX-License-Identifier: GPL-3.0-or-later
#include "disk_format_editor.h"
#include "format_diagnostics.h"

#include <QComboBox>
#include <QDialogButtonBox>
#include <QFile>
#include <QFileDialog>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QPointer>
#include <QPushButton>
#include <QSaveFile>
#include <QScrollArea>
#include <QSet>
#include <QVector>
#include <QSpinBox>
#include <QUuid>
#include <QVBoxLayout>
#include <QGridLayout>
#include <QCheckBox>
#include <QPlainTextEdit>
#include <QFontDatabase>
#include <QTableWidget>
#include <QHeaderView>
#include <QFileInfo>
#include <QRegularExpression>
#include <QSignalBlocker>
#include <limits>
#include <utility>

namespace {
constexpr int maxInteger = std::numeric_limits<int>::max();
constexpr qint64 workingLimit = 128 * 1024 * 1024;
constexpr qint64 importLimit = 2 * 1024 * 1024;

QJsonValue automatic(int value) {
    return value ? QJsonValue(value) : QJsonValue(QJsonValue::Null);
}

const QStringList offsetUnits{"bytes", "kib", "mib", "sectors", "tracks"};
}

DiskFormatEditor::DiskFormatEditor(Request request, const QJsonArray &catalogue,
                                   const QString &imagePath, const QString &selectedFormat, QWidget *parent)
    : QDialog(parent), request(std::move(request)), catalogue(catalogue) {
    setObjectName("diskFormatEditor");
    setWindowTitle("Format Editor");
    resize(1150, 760);
    auto *outer = new QVBoxLayout(this);
    form = new QWidget;
    auto *body = new QVBoxLayout(form);
    auto *scroll = new QScrollArea;
    scroll->setWidgetResizable(true);
    scroll->setWidget(form);
    outer->addWidget(scroll);
    auto fieldGroup = [&](const QString &title) {
        auto *group = new QGroupBox(title);
        body->addWidget(group);
        return new QFormLayout(group);
    };
    auto button = [&](QLayout *layout, const QString &text, const QString &name, auto action) {
        auto *control = new QPushButton(text);
        control->setObjectName(name);
        control->setAutoDefault(false);
        layout->addWidget(control);
        connect(control, &QPushButton::clicked, this, action);
        return control;
    };
    auto *picker = new QHBoxLayout;
    body->addLayout(picker);
    selection = new QComboBox;
    selection->setObjectName("diskFormatRecords");
    picker->addWidget(selection, 1);
    button(picker, "New", "diskFormatNew", [this] { load({}); });
    button(picker, "Duplicate", "diskFormatDuplicate", [this] { duplicateSelected(); });
    button(picker, "Import format…", "diskFormatImport", [this] {
        auto *dialog = new QFileDialog(this, "Import format");
        dialog->setObjectName("diskFormatImportDialog");
        dialog->setFileMode(QFileDialog::ExistingFile);
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        connect(dialog, &QFileDialog::fileSelected, this, [this](const QString &path) {
            QFile file(path);
            if (!file.open(QIODevice::ReadOnly)) { showError(file.errorString()); return; }
            const auto bytes = file.read(importLimit + 1);
            if (bytes.size() > importLimit || bytes.contains('\0')) {
                showError("Choose a UTF-8 format file no larger than 2 MiB."); return;
            }
            const auto text = QString::fromUtf8(bytes);
            if (text.toUtf8() != bytes && !(bytes.startsWith("\xef\xbb\xbf") && text.toUtf8() == bytes.mid(3))) {
                showError("The definition file must be UTF-8."); return;
            }
            importText(text);
        });
        dialog->open();
    });

    findChild<QPushButton *>("diskFormatImport")->setToolTip(
        "Review diskdefs, 22DISK text or a Workbench interpretation. Choose one entry from a collection.");
    button(picker, "View source…", "diskFormatSource", [this] {
        showSource(current["import_source"].toObject()["diskdefs_text"].toString());
    });

    auto *identity = fieldGroup("Identity");
    auto line = [&](QFormLayout *layout, const QString &label, const QString &name) {
        auto *control = new QLineEdit;
        control->setObjectName(name);
        layout->addRow(label, control);
        connect(control, &QLineEdit::textChanged, this, [this] { updateDerived(); });
        return control;
    };
    auto number = [&](QFormLayout *layout, const QString &label, const QString &name,
                      const QString &empty = QString()) {
        auto *control = new QSpinBox;
        control->setObjectName(name);
        // Preserve imported values so validation can report them without clamping.
        control->setRange(0, maxInteger);
        control->setSpecialValueText(empty);
        layout->addRow(label, control);
        connect(control, &QSpinBox::valueChanged, this, [this] { updateDerived(); });
        return control;
    };
    auto combo = [&](QFormLayout *layout, const QString &label, const QStringList &options, const QString &name) {
        auto *control = new QComboBox;
        control->setObjectName(name);
        control->addItems(options);
        layout->addRow(label, control);
        connect(control, &QComboBox::currentIndexChanged, this, [this] { updateDerived(); });
        return control;
    };
    identifier = line(identity, "Format identifier", "diskFormatIdentifier");
    displayName = line(identity, "Display name", "diskFormatDisplayName");

    auto *geometry = fieldGroup("Sector layout");
    sectorSize = number(geometry, "Bytes per sector", "diskFormatSectorSize", "Required");
    tracks = number(geometry, "Track groups", "diskFormatTracks", "Required");
    sectors = number(geometry, "Sectors per track", "diskFormatSectors", "Required");

    auto *filesystem = fieldGroup("Filesystem");
    blockSize = number(filesystem, "Allocation block bytes", "diskFormatBlockSize", "Required");
    entries = number(filesystem, "Directory entries", "diskFormatEntries", "Required");
    directoryBlocks = number(filesystem, "Reserved directory blocks", "diskFormatDirectoryBlocks", "Automatic");
    os = combo(filesystem, "OS", {"Default (CP/M 2.2)", "CP/M 2.2", "CP/M 3", "ISX", "P2DOS", "Z-System"}, "diskFormatOs");

    auto *boot = fieldGroup("Boot reservation");
    bootUnit = combo(boot, "Units", {"Tracks", "Sectors"}, "diskFormatBootUnit");
    bootCount = number(boot, "Count", "diskFormatBootCount");

    auto *advanced = fieldGroup("Advanced");
    skewMode = combo(advanced, "Sector ordering", {"Default (sequential)", "Skew step", "Explicit table"}, "diskFormatSkewMode");
    skewStep = number(advanced, "Skew step", "diskFormatSkewStep");
    slotOrder = line(advanced, "RAW slots (comma separated)", "diskFormatSlots");
    offsetUnit = combo(advanced, "Offset units", {"Bytes", "KiB", "MiB", "Sectors", "Tracks"}, "diskFormatOffsetUnit");
    offset = number(advanced, "Image offset", "diskFormatOffset");
    extents = number(advanced, "Logical extent factor", "diskFormatExtents", "Automatic");
    libdsk = line(advanced, "LibDsk standard geometry", "diskFormatLibDsk");
    connect(skewMode, &QComboBox::currentIndexChanged, this, [this](int index) {
        if (loading || index != 2 || !slotOrder->text().isEmpty() || sectors->value() > 1024) return;
        const int width = sectors->value();
        const int step = previousSkewStep;
        QStringList order;
        QVector<bool> used(width, false);
        for (int i = 0, slot = 0; i < width; ++i, slot = (slot + qint64(step)) % width) {
            while (used[slot]) slot = (slot + 1) % width;
            used[slot] = true;
            order.append(QString::number(slot));
        }
        slotOrder->setText(order.join(','));
    });

    auto *check = fieldGroup("Image check");
    auto *file = new QHBoxLayout;
    image = new QLineEdit(imagePath);
    image->setObjectName("diskFormatCheckPath");
    file->addWidget(image);
    button(file, "Browse…", "diskFormatBrowse", [this] {
        const auto path = QFileDialog::getOpenFileName(this, "Choose an image to check", image->text());
        if (!path.isEmpty()) image->setText(path);
    });
    check->addRow("Image", file);
    auto *actions = new QHBoxLayout;
    check->addRow(actions);
    button(actions, "Check against image", "diskFormatCheck", [this] { runDefinition("definition_check_image"); });
    applyMapping = button(actions, "Use mapped sector layout", "diskFormatUseMapping", [this] {
        if (checkedGeometry.isEmpty()) return;
        const auto geometry = checkedGeometry;
        loading = true;
        sectorSize->setValue(geometry["sector_size"].toInt());
        tracks->setValue(geometry["tracks"].toInt());
        sectors->setValue(geometry["sectors_per_track"].toInt());
        loading = false;
        updateDerived();
    });
    button(actions, "Preview mapping conversion…", "diskFormatPreviewMapping", [this] { runDefinition("mapping_preview"); });
    connect(image, &QLineEdit::textChanged, this, [this] { invalidateImageCheck(); });

    auto *results = fieldGroup("Results");
    results->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    auto label = [&](const QString &title, const QString &name) {
        auto *control = new QLabel;
        control->setObjectName(name);
        control->setTextFormat(Qt::PlainText);
        control->setWordWrap(true);
        control->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Minimum);
        results->addRow(title, control);
        return control;
    };
    derived = label("Calculated layout", "diskFormatDerived");
    definitionStatus = label("Definition", "diskFormatValidation");
    imageStatus = label("Image compatibility", "diskFormatCompatibility");
    operationStatus = label("Operations", "diskFormatOperations");
    diagnostics = label("Import diagnostics", "diskFormatDiagnostics");
    auto *footer = new QHBoxLayout;
    outer->addLayout(footer);
    button(footer, "Validate", "diskFormatValidate", [this] { runDefinition("definition_validate"); });
    button(footer, "Save definition", "diskFormatSave", [this] { runDefinition("definition_save"); });
    button(footer, "Export diskdefs…", "diskFormatExport", [this] { runDefinition("definition_export"); });
    footer->addStretch();
    button(footer, "Close", "diskFormatClose", [this] { reject(); });
    connect(selection, &QComboBox::activated, this, [this](int index) {
        if (index == 0) { load({}); return; }
        const auto id = selection->itemData(index).toString();
        for (const auto &value : records) {
            const auto item = value.toObject();
            if (item["identifier"].toString() == id) { load(item); return; }
        }
        send({{"op", "definition_import"}, {"catalogue_identifier", id}}, [this](auto reply, auto error) {
            if (!error.isEmpty()) { showError(error); return; }
            load(reply["record"].toObject());
            showImportDiagnostics(reply["diagnostics"].toArray());
            bundledSelection = true;
            formFieldsEnabled(false);
            const auto provenance=reply["catalogue_status"].toObject();
            QStringList sourceNotes;
            for(const auto &note:provenance["source_notes"].toArray()) sourceNotes << note.toString();
            for(const auto &issue:provenance["capability_findings"].toArray()) sourceNotes << issue.toString();
            for(const auto &evidence:provenance["evidence"].toArray()) {
                const auto item=evidence.toObject();
                sourceNotes << item["collection_path"].toString() << item["verification_path"].toString();
            }
            definitionStatus->setToolTip(sourceNotes.join('\n'));

            definitionStatus->setText("Catalogue entry. Duplicate it to make an editable copy.\n"
                + provenance["summary"].toString() + "\n" + provenance["origin"].toString());
        });
    });
    buildApprovedLayout();
    load({});
    preferredSelection = selectedFormat;
}

void DiskFormatEditor::reject() {
    if (pending || promptingClose) return;
    if (!hasUnsavedWork()) { QDialog::reject(); return; }
    promptingClose = true;
    QMessageBox prompt(QMessageBox::Warning, "Unsaved format definition",
        "Save changes to this format definition before closing?",
        QMessageBox::Save | QMessageBox::Discard | QMessageBox::Cancel, this);
    prompt.setObjectName("diskFormatUnsavedPrompt");
    prompt.setDefaultButton(QMessageBox::Cancel);
    prompt.setEscapeButton(QMessageBox::Cancel);
    const auto choice = prompt.exec();
    promptingClose = false;
    if (choice == QMessageBox::Discard) QDialog::reject();
    else if (choice == QMessageBox::Save) {
        closeAfterSave = true;
        runDefinition("definition_save");
        if (!pending) closeAfterSave = false;
    }
}

void DiskFormatEditor::send(QJsonObject message, Reply reply) {
    if (pending) return;
    pending = true;
    form->setEnabled(false);
    for (auto *action : findChildren<QPushButton *>(QString(), Qt::FindDirectChildrenOnly))
        if (action->objectName() != "diskFormatClose") action->setEnabled(false);
    QPointer<DiskFormatEditor> guard(this);
    request(std::move(message), [guard, reply = std::move(reply)](auto result, auto error) {
        if (!guard) return;
        guard->pending = false;
        guard->form->setEnabled(true);
        for(auto *action:guard->findChildren<QPushButton *>(QString(),Qt::FindDirectChildrenOnly))action->setEnabled(true);
        guard->updateDerived();
        reply(std::move(result), std::move(error));
    });
}

void DiskFormatEditor::refreshRecords() {
    send({{"op", "definition_list"}}, [this](auto result, auto error) {
        if (!error.isEmpty()) { showError(error); return; }
        records = result["records"].toArray();
        matchingRecords = result["catalogue_records"].toArray(); for(const auto &value:records)matchingRecords.append(value);
        updateMatches();
        const auto active = current["identifier"].toString();
        selection->clear();
        selection->addItem("New definition");
        QSet<QString> identifiers;
        for (const auto &value : records) {
            const auto item = value.toObject();
            const auto id = item["identifier"].toString();
            identifiers.insert(id);
            selection->addItem(item["display_name"].toString(id), id);
        }
        for (const auto &value : catalogue) {
            const auto id = value.toObject()["id"].toString();
            if (id != "amstrad" && !identifiers.contains(id)) selection->addItem(id, id);
        }
        if (!result["unsupported"].toArray().isEmpty())
            diagnostics->setText("Definitions from unsupported schema versions were preserved.");
        const int index = selection->findData(preferredSelection.isEmpty() ? active : preferredSelection);
        if (index > 0) {
            selection->setCurrentIndex(index);
            if (!preferredSelection.isEmpty()) emit selection->activated(index);
        }
        preferredSelection.clear();
        if (saved && !hasUnsavedWork()) definitionStatus->setText("Definition saved.");
    });
}

void DiskFormatEditor::formFieldsEnabled(bool enabled) {
    identifier->setEnabled(enabled);
    displayName->setEnabled(enabled);
    for (const auto *name : {"diskFormatSave", "diskFormatExport", "diskFormatValidate"})
        findChild<QPushButton *>(name)->setEnabled(enabled && !pending);
    if (current["schema_version"].toInt() == 4) enabled = false;
    for (auto *control : QList<QWidget *>{sectorSize, tracks, sectors,
            blockSize, entries, directoryBlocks, os, bootUnit, bootCount, skewMode, offsetUnit,
            offset, extents, libdsk})
        control->setEnabled(enabled);
    if(customMapping)customMapping->setEnabled(enabled);
    if(complementData)complementData->setEnabled(enabled && customMapping->isChecked());
    skewStep->setEnabled(enabled && skewMode->currentIndex() == 1);
    slotOrder->setEnabled(enabled && skewMode->currentIndex() == 2);
}

void DiskFormatEditor::load(const QJsonObject &item) {
    loading = true;
    bundledSelection = false;
    unresolved = false;
    if(customMapping)customMapping->setChecked(false);
    current = item;
    findChild<QPushButton *>("diskFormatSource")->setVisible(item.contains("import_source"));
    layoutEdited = false;
    if (current.isEmpty())
        current = {{"schema_version", 1}, {"record_id", QUuid::createUuid().toString(QUuid::WithoutBraces)}};
    if (item.isEmpty()) selection->setCurrentIndex(0);
    const auto fields = item["definition"].toObject();
    identifier->setText(item["identifier"].toString());
    displayName->setText(item["display_name"].toString());
    sectorSize->setValue(fields["seclen"].toInt());
    tracks->setValue(fields["tracks"].toInt());
    sectors->setValue(fields["sectrk"].toInt());
    blockSize->setValue(fields["blocksize"].toInt());
    entries->setValue(fields["maxdir"].toInt());
    directoryBlocks->setValue(fields["dirblks"].toInt());
    extents->setValue(fields["logicalextents"].toInt());
    libdsk->setText(fields["libdsk_format"].toString());
    const QStringList systems{"", "2.2", "3", "isx", "p2dos", "zsys"};
    os->setCurrentIndex(qMax<qsizetype>(0, systems.indexOf(fields["os"].toString())));
    const auto boot = fields["boot"].toObject();
    bootCount->setValue(boot["count"].toInt());
    bootUnit->setCurrentIndex(boot["unit"].toString() == "sectors" ? 1 : 0);
    const auto skew = fields["skew"].toObject();
    const auto mode = skew["mode"].toString();
    skewMode->setCurrentIndex(mode == "table" ? 2 : mode == "step" ? 1 : 0);
    skewStep->setValue(skew["step"].toInt(1));
    previousSkewStep = mode == "step" ? skewStep->value() : 1;
    QStringList values;
    for (const auto &slot : skew["slots"].toArray()) values.append(QString::number(slot.toInt()));
    slotOrder->setText(values.join(','));
    const auto start = fields["offset"].toObject();
    offset->setValue(start["value"].toInt());
    offsetUnit->setCurrentIndex(qMax<qsizetype>(0, offsetUnits.indexOf(start["unit"].toString())));
    diagnostics->clear();
    invalidateImageCheck();
    if(customMapping && item["layout"].isObject()) {
        const auto profile=item["layout"].toObject();const auto order=profile["track_order"].toArray();const auto defaults=profile["default"].toObject();
        int maxC=-1,maxH=-1;for(const auto &value:order){const auto address=value.toArray();maxC=qMax(maxC,address[0].toInt());maxH=qMax(maxH,address[1].toInt());}
        cylinders->setValue(maxC+1);heads->setValue(maxH+1);firstSector->setValue(defaults["sectors"].toArray().isEmpty()?1:defaults["sectors"].toArray().first().toInt());recordingMode->setCurrentIndex(defaults["mode"].toInt());
        QJsonArray outback;
        for(int c=0;c<=maxC;++c)outback.append(QJsonArray{c,0});
        for(int c=maxC;c>=0;--c)outback.append(QJsonArray{c,1});
        const bool alternating = maxH == 0 || (order.size() > 1 && order[1].toArray()[0].toInt() == 0);
        sideOrder->setCurrentIndex(alternating ? 0 : order == outback ? 2 : 1);
        customMapping->setChecked(true);
        complementData->setChecked(profile["complement_data"].toBool());
    }
    loading = false;
    updateDerived();
    baseline = record();
}

QJsonObject DiskFormatEditor::record() const {
    auto result = current;
    result["identifier"] = identifier->text();
    if (displayName->text().isEmpty()) result.remove("display_name");
    else result["display_name"] = displayName->text();
    // A capped interpretation binds the original DSM to the entire layout.
    if (current["schema_version"].toInt() == 4) return result;
    QJsonObject skew{{"mode", "default"}};
    if (skewMode->currentIndex() == 1) skew = {{"mode", "step"}, {"step", skewStep->value()}};
    if (skewMode->currentIndex() == 2) {
        QJsonArray order;
        for (const auto &value : slotOrder->text().split(',')) {
            bool valid;
            const int index = value.trimmed().toInt(&valid);
            order.append(valid ? QJsonValue(index) : QJsonValue(value));
        }
        skew = {{"mode", "table"}, {"slots", order}};
    }
    const QStringList systems{"", "2.2", "3", "isx", "p2dos", "zsys"};
    result["definition"] = QJsonObject{
        {"seclen", sectorSize->value()}, {"tracks", tracks->value()}, {"sectrk", sectors->value()},
        {"blocksize", blockSize->value()}, {"maxdir", entries->value()},
        {"dirblks", automatic(directoryBlocks->value())}, {"logicalextents", automatic(extents->value())},
        {"boot", QJsonObject{{"unit", bootUnit->currentIndex() ? "sectors" : "tracks"}, {"count", bootCount->value()}}},
        {"skew", skew}, {"os", os->currentIndex() ? QJsonValue(systems.at(os->currentIndex())) : QJsonValue(QJsonValue::Null)},
        {"offset", QJsonObject{{"unit", offsetUnits.at(offsetUnit->currentIndex())}, {"value", offset->value()}}},
        {"libdsk_format", libdsk->text().isEmpty() ? QJsonValue(QJsonValue::Null) : QJsonValue(libdsk->text())}
    };
    if(customMapping && customMapping->isChecked()){result["layout"] = layoutProfile();result["schema_version"]=complementData->isChecked()?3:2;}else {result.remove("layout");result["schema_version"]=1;}
    return result;
}

void DiskFormatEditor::invalidateImageCheck() {
    checkedMapping = {};
    checkedGeometry = {};
    applyMapping->setEnabled(false);
    imageStatus->setText(image->text().isEmpty() ? "No image selected." : "Image unchecked.");
}

void DiskFormatEditor::updateDerived() {
    if (loading) return;
    checkedMapping = {};
    updatePreviews(); updateMatches();
    formFieldsEnabled(!bundledSelection);
    if (skewMode->currentIndex() != 2)
        previousSkewStep = skewMode->currentIndex() == 1 ? skewStep->value() : 1;
    applyMapping->setEnabled(current["schema_version"].toInt() != 4 && !bundledSelection && !checkedGeometry.isEmpty() && !complementData->isChecked());
    imageStatus->setText(image->text().isEmpty() ? "No image selected." : "Image unchecked.");
    definitionStatus->setText("Definition unchecked.");
    operationStatus->setText("Validate the definition to check operation availability.");
    const qint64 sector = sectorSize->value(), width = sectors->value();
    const qint64 trackCount = tracks->value(), block = blockSize->value(), maxDir = entries->value();
    if (!sector || !trackCount || !width || !block || !maxDir) {
        derived->setText("Complete the sector and filesystem fields.");
        findChild<QPushButton *>("diskFormatSave")->setEnabled(false);findChild<QPushButton *>("diskFormatExport")->setEnabled(false);
        return;
    }
    if (sector > 16384 || width > 65536 || block > 16384 || maxDir > 65536) {
        derived->setText("Check the sector and filesystem field limits.");
        findChild<QPushButton *>("diskFormatSave")->setEnabled(false);findChild<QPushButton *>("diskFormatExport")->setEnabled(false);
        return;
    }
    const qint64 multiplier[] = {1, 1024, 1048576, sector, sector * width};
    const qint64 start = offset->value() * multiplier[offsetUnit->currentIndex()];
    const qint64 reserved = bootCount->value() * (bootUnit->currentIndex() ? 1 : width);
    const qint64 count = trackCount * width;
    if (count > maxInteger / sector || start > maxInteger || reserved >= count || block % sector || sector % 128) {
        derived->setText("Check sector size, allocation block size, capacity, offset, and boot reservation.");
        findChild<QPushButton *>("diskFormatSave")->setEnabled(false);findChild<QPushButton *>("diskFormatExport")->setEnabled(false);
        return;
    }
    const qint64 minimumDir = (maxDir * 32 + block - 1) / block;
    const qint64 physicalBlocks = (count - reserved) * sector / block;
    const qint64 total = current["definition"].toObject()["allocation_blocks"].toInteger(physicalBlocks);
    const qint64 dir = directoryBlocks->value() ? directoryBlocks->value() : minimumDir;
    const qint64 factor = extents->value() ? extents->value() : qMax<qint64>(1, ((total > 256 ? 8 : 16) * block) / 16384);
    const bool valid=layoutValid && total<=physicalBlocks && dir>=minimumDir && dir<total && block>=sector && (block & (block-1))==0 && !identifier->text().isEmpty() && !identifier->text().contains(QRegularExpression("[\\s#;]"));
    findChild<QPushButton *>("diskFormatSave")->setEnabled(valid&&!pending&&!bundledSelection);
    findChild<QPushButton *>("diskFormatExport")->setEnabled(valid&&!pending&&!bundledSelection);
    if(!valid)definitionStatus->setText("Resolve the format name, mapping or directory/allocation conflicts before saving.");
    const auto limit = total < physicalBlocks
        ? QString(" (DSM %1, %2 complete blocks excluded)").arg(total - 1).arg(physicalBlocks - total)
        : QString();
    derived->setText(QString("RAW size %1 bytes, offset %2 bytes\n"
                            "Boot reservation %3 sectors (%4 bytes)\n"
                            "%5 filesystem blocks, %6 directory blocks, extent factor %7\n"
                            "Initial file-data capacity %8 bytes%9")
                     .arg(start + count * sector).arg(start).arg(reserved).arg(reserved * sector)
                     .arg(total).arg(dir).arg(factor).arg(qMax<qint64>(0, total - dir) * block).arg(limit));
}

void DiskFormatEditor::showError(const QString &message) {
    definitionStatus->setText(message);
}

void DiskFormatEditor::importText(const QString &text) {
    importBlock(text, -1);
}

void DiskFormatEditor::importBlock(const QString &text, int index) {
    QJsonObject message{{"op", "definition_import"}, {"text", text}};
    if (index >= 0) message["block_index"] = index;
    // Include JSON quoting and room for the request ID and protocol envelope.
    if (QJsonDocument(message).toJson(QJsonDocument::Compact).size() > importLimit - 128) {
        showError("The encoded import is too large. Choose a smaller section of the file.");
        return;
    }
    send(message, [this, text](auto result, auto error) {
        if (!error.isEmpty()) { showError(error); return; }
        if (result.contains("choices")) {
            chooseImport(text, result["choices"].toArray());
            return;
        }
        if (result.contains("review_only")) {
            showSource(result["source"].toString(), result["review_only"].toString());
            return;
        }
        selection->setCurrentIndex(0);
        load(result["record"].toObject());
        baseline = {};
        showImportDiagnostics(result["diagnostics"].toArray());
        if (matchingRecords.isEmpty()) refreshRecords();
    });
}

void DiskFormatEditor::chooseImport(const QString &text, const QJsonArray &items) {
    auto *dialog = new QDialog(this);
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setObjectName("diskFormatImportChoices");
    dialog->setWindowTitle("Choose a definition to review");
    dialog->resize(740, 520);
    auto *box = new QVBoxLayout(dialog);
    auto *hint = new QLabel("Choose a 22DISK entry to convert its physical layout. A companion diskdefs entry is a separate interpretation and may omit physical details.");
    hint->setWordWrap(true);
    bool hasPhysical = false, hasDiskdefs = false;
    for (const auto &item : items) {
        if (item.toObject()["kind"] == "22DISK") hasPhysical = true;
        else hasDiskdefs = true;
    }
    box->addWidget(hint);
    hint->setVisible(hasPhysical && hasDiskdefs);
    auto *filter = new QLineEdit;
    filter->setPlaceholderText("Search by name, description or syntax");
    filter->setAccessibleName("Search definitions");
    filter->setObjectName("diskFormatImportSearch");
    box->addWidget(filter);
    auto *rows = new QTableWidget(items.size(), 4);
    rows->setObjectName("diskFormatImportRows");
    rows->setHorizontalHeaderLabels({"Line", "Syntax", "Name", "Description"});
    rows->setSelectionBehavior(QAbstractItemView::SelectRows);
    rows->setSelectionMode(QAbstractItemView::SingleSelection);
    rows->setEditTriggers(QAbstractItemView::NoEditTriggers);
    rows->verticalHeader()->hide();
    rows->horizontalHeader()->setStretchLastSection(true);
    for (int i = 0; i < items.size(); ++i) {
        const auto entry = items[i].toObject();
        const QStringList cells{QString::number(entry["line"].toInt()), entry["kind"].toString(),
            entry["name"].toString(), entry["end"].isNull() ? QString("Incomplete block — missing END") : entry["title"].toString()};
        for (int j = 0; j < cells.size(); ++j)
            rows->setItem(i, j, new QTableWidgetItem(cells[j]));
    }
    rows->resizeColumnsToContents();
    box->addWidget(rows, 2);
    auto *source = new QPlainTextEdit;
    source->setReadOnly(true);
    source->setAccessibleName("Selected source block");
    source->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    box->addWidget(source, 1);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Cancel);
    auto *use = buttons->addButton("Review definition", QDialogButtonBox::AcceptRole);
    use->setObjectName("diskFormatImportReview");
    use->setDefault(true);
    box->addWidget(buttons);
    const auto lines = text.split(QRegularExpression("\\r\\n|[\\r\\n]"));
    connect(rows, &QTableWidget::currentCellChanged, dialog, [=](int row) {
        if (row < 0) {
            use->setEnabled(false);
            source->clear();
            return;
        }
        const auto entry = items.at(row).toObject();
        const int first = entry["line"].toInt() - 1;
        const int last = entry["end"].toInt(first + 1);
        use->setEnabled(entry["end"].isDouble());
        source->setPlainText(lines.mid(first, last - first).join('\n'));
    });
    connect(filter, &QLineEdit::textChanged, dialog, [rows](const QString &term) {
        int first = -1;
        for (int i = 0; i < rows->rowCount(); ++i) {
            bool match = false;
            for (int j = 0; j < rows->columnCount(); ++j)
                match |= rows->item(i, j)->text().contains(term.trimmed(), Qt::CaseInsensitive);
            rows->setRowHidden(i, !match);
            if (match && first < 0) first = i;
        }
        rows->setCurrentCell(first, 0);
    });
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
    connect(buttons, &QDialogButtonBox::accepted, dialog, &QDialog::accept);
    connect(rows, &QTableWidget::cellDoubleClicked, dialog, [use] { use->click(); });
    connect(dialog, &QDialog::accepted, this, [this, text, rows] {
        if (rows->currentRow() >= 0) importBlock(text, rows->currentRow());
    });
    rows->setCurrentCell(0, 0);
    dialog->open();
}

void DiskFormatEditor::showSource(const QString &text, const QString &reason) {
    auto *dialog = new QDialog(this);
    dialog->setObjectName("diskFormatSourceDialog");
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setWindowTitle(reason.isEmpty() ? "Original definition" : "Definition for review only");
    dialog->resize(660, 330);
    auto *box = new QVBoxLayout(dialog);
    if (!reason.isEmpty()) {
        auto *issue = new QLabel;
        issue->setTextFormat(Qt::PlainText);
        issue->setWordWrap(true);
        issue->setText(reason + "\nThe current draft and saved definitions are unchanged.");
        box->addWidget(issue);
    }
    auto *source = new QPlainTextEdit(text);
    source->setReadOnly(true);
    source->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    box->addWidget(source);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
    box->addWidget(buttons);
    dialog->open();
}

void DiskFormatEditor::showImportDiagnostics(const QJsonArray &items) {
    QStringList messages;
    for (const auto &value : items) {
        const auto item = value.toObject();
        if (item["code"] == "layout_note") {
            messages.append(item["message"].toString());
            continue;
        }
        messages.append(QString("Line %1 — %2").arg(item["line"].toInt()).arg(item["message"].toString()));
        unresolved |= item["code"].toString() != "noncanonical_offset";
    }
    diagnostics->setText(messages.join('\n'));
}

void DiskFormatEditor::duplicateSelected() {
    if (selection->currentData().toString() == "amstrad") return;
    auto copy = record();
    copy["record_id"] = QUuid::createUuid().toString(QUuid::WithoutBraces);
    copy["identifier"] = QString();
    const bool review = unresolved;
    const auto messages = diagnostics->text();
    selection->setCurrentIndex(0);
    load(copy);
    baseline = {};
    unresolved = review;
    diagnostics->setText(messages);
    identifier->setFocus();
}

void DiskFormatEditor::runDefinition(const QString &operation) {
    const bool checking = operation == "definition_check_image" || operation == "mapping_preview";
    if (checking && image->text().trimmed().isEmpty()) {
        imageStatus->setText("Choose an image to check.");
        return;
    }
    QJsonObject message{{"op", operation}, {"record", record()}};
    if (operation == "definition_export" && exportInterpretation())
        message["representation"] = "record";
    if (checking) message["image"] = image->text();
    if (unresolved && (operation == "definition_save" || operation == "definition_export")) {
        if (QMessageBox::question(this, "Resolve imported directives",
                "Use the fields shown in the editor to produce canonical diskdefs? The original block is preserved in the record.")
            != QMessageBox::Yes) return;
        message["resolved_import"] = true;
    }
    send(message, [this, operation, message, checking](auto result, auto error) {
        if (checking && (message["image"].toString() != image->text() ||
                         message["record"].toObject() != record())) return;
        if (!error.isEmpty()) {
            if (checking && !error.contains("(invalid_definition)")) {
                invalidateImageCheck();
                const auto findings = FormatDiagnostics::describe(result["evaluation"].toObject());
                imageStatus->setText(findings.isEmpty() ? error : findings);
            }
            else showError(error);
            closeAfterSave = false;
            return;
        }
        definitionStatus->setText("Definition accepted by cpmtools.");
        const auto geometry = result["geometry"].toObject();
        const qint64 bytes = geometry["offset"].toInteger() + geometry["tracks"].toInteger()
            * geometry["sectors_per_track"].toInteger() * geometry["sector_size"].toInteger();
        operationStatus->setText(complementData->isChecked()?"Complemented interpretation: existing IMD/JV3/DMK captures only. Save retains the original container type.":bytes <= workingLimit
            ? "RAW initialization available within the working-image limit. Structured writes require a compatible mapping."
            : "Initialization unavailable. The image exceeds the 128 MiB working-image limit.");
        if (operation == "definition_save") {
            current = message["record"].toObject();
            saved = true;
            baseline = record();
            definitionStatus->setText("Definition saved.");
            if (closeAfterSave) {
                closeAfterSave = false;
                QDialog::reject();
                return;
            }
            refreshRecords();
        } else if (operation == "definition_export") {
            const bool interpreted=result.contains("record_json");
            const auto path = QFileDialog::getSaveFileName(this, interpreted?"Export interpretation":"Export diskdefs",
                identifier->text()+(interpreted?".cpmformat.json":".FDF"),interpreted?"Workbench interpretations (*.json);;All files (*)":"Disk definitions (*.FDF);;All files (*)");
            if (path.isEmpty()) return;
            const auto text = result[interpreted?"record_json":"diskdefs"].toString().toUtf8();
            QSaveFile destination(path);
            if (!destination.open(QIODevice::WriteOnly) || destination.write(text) != text.size() || !destination.commit())
                showError(destination.errorString());
            else definitionStatus->setText("Disk definition exported.");
        } else if (operation == "definition_check_image") {
            checkedMapping = result["mapping"].toObject();
            updatePreviews();
            checkedGeometry = checkedMapping.isEmpty() ? QJsonObject{} : geometry;
            applyMapping->setEnabled(current["schema_version"].toInt() != 4 && !checkedGeometry.isEmpty() && !bundledSelection && !complementData->isChecked());
            const auto findings = FormatDiagnostics::describe(result["evaluation"].toObject());
            QString report = QString("%1 image readable. Mounted free space %2 bytes.")
                             .arg(result["container"].toString().toUpper()).arg(result["free_bytes"].toInteger());
            if (!findings.isEmpty()) report += '\n' + findings;
            if (!checkedMapping.isEmpty())
                report += '\n' + QString::fromUtf8(QJsonDocument(checkedMapping).toJson(QJsonDocument::Compact));
            imageStatus->setText(report);
        } else if (operation == "mapping_preview") {
            QMessageBox preview(QMessageBox::Question, "Replace mapping sidecar",
                                "Write the proposed strict mapping sidecar?", QMessageBox::Yes | QMessageBox::Cancel, this);
            preview.setDefaultButton(QMessageBox::Cancel);
            preview.setDetailedText(QString("Existing mapping\n%1\nProposed mapping\n%2")
                .arg(result["previous_profile"].isNull() ? QString("No sidecar") :
                     QString::fromUtf8(QJsonDocument(result["previous_profile"].toObject()).toJson()))
                .arg(QString::fromUtf8(QJsonDocument(result["profile"].toObject()).toJson())));
            if (preview.exec() != QMessageBox::Yes) return;
            auto writing = message;
            writing["op"] = "mapping_write";
            writing["profile"] = result["profile"];
            writing["mapping_sha256"] = result["mapping_sha256"];
            writing["confirmed"] = true;
            send(writing, [this](auto, auto failure) {
                imageStatus->setText(failure.isEmpty() ? "Mapping sidecar saved." : failure);
            });
        }
    });
}

void DiskFormatEditor::buildApprovedLayout() {
    auto *body=qobject_cast<QVBoxLayout *>(form->layout());
    const auto groups=form->findChildren<QGroupBox *>(QString(),Qt::FindDirectChildrenOnly);
    auto *workspace=new QWidget;workspace->setObjectName("diskFormatApprovedLayout");auto *columns=new QHBoxLayout(workspace);columns->setContentsMargins(0,0,0,0);columns->setSpacing(16);
    auto *filesystem=new QGroupBox("Filesystem — cpmtools");auto *physical=new QGroupBox("Disk layout — LibDsk");columns->addWidget(filesystem,1);columns->addWidget(physical,1);
    auto section=[&](QGroupBox *group,QPlainTextEdit **preview,const QString &name){auto *row=new QHBoxLayout(group);auto *fields=new QWidget;auto *grid=new QGridLayout(fields);grid->setContentsMargins(0,0,0,0);grid->setAlignment(Qt::AlignTop);grid->setVerticalSpacing(8);grid->setHorizontalSpacing(10);row->addWidget(fields,3);*preview=new QPlainTextEdit;(*preview)->setObjectName(name);(*preview)->setReadOnly(true);(*preview)->setLineWrapMode(QPlainTextEdit::NoWrap);(*preview)->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));(*preview)->setMinimumWidth(175);(*preview)->setMaximumWidth(245);row->addWidget(*preview,2);return grid;};
    auto *cpm=section(filesystem,&diskdefsPreview,"diskFormatGeneratedDiskdefs");auto *lib=section(physical,&layoutPreview,"diskFormatGeneratedLayout");
    filesystem->setObjectName("diskFormatFilesystemGroup");physical->setObjectName("diskFormatPhysicalGroup");
    for(auto *group:{filesystem,physical}){group->setCheckable(true);group->setChecked(true);connect(group,&QGroupBox::toggled,this,[group](bool open){for(int i=0;i<group->layout()->count();++i)if(auto *widget=group->layout()->itemAt(i)->widget())widget->setVisible(open);group->setMaximumHeight(open?QWIDGETSIZE_MAX:group->fontMetrics().height()+24);});}
    auto add=[&](QGridLayout *grid,int index,const QString &label,QWidget *control){auto *cell=new QWidget;auto *box=new QVBoxLayout(cell);box->setContentsMargins(0,0,0,0);box->setSpacing(3);box->setAlignment(Qt::AlignTop);cell->setSizePolicy(QSizePolicy::Preferred,QSizePolicy::Maximum);auto *caption=new QLabel(label);caption->setBuddy(control);control->setAccessibleName(label);caption->setWordWrap(true);box->addWidget(caption);box->addWidget(control);control->setMaximumWidth(qobject_cast<QComboBox *>(control)?130:110);grid->addWidget(cell,index/2,index%2);};
    add(cpm,0,"Format name",identifier);add(cpm,1,"Block bytes",blockSize);add(cpm,2,"Directory entries",entries);add(cpm,3,"Reserved count",bootCount);add(cpm,4,"Reservation units",bootUnit);add(cpm,5,"OS",os);add(cpm,6,"Skew ordering",skewMode);add(cpm,7,"Skew step",skewStep);add(cpm,8,"Prefix offset",offset);add(cpm,9,"Offset units",offsetUnit);
    add(lib,0,"LibDsk preset",libdsk);add(lib,1,"Logical tracks",tracks);add(lib,2,"Sector bytes",sectorSize);add(lib,3,"Sectors / track",sectors);
    cylinders=new QSpinBox;cylinders->setObjectName("diskFormatCylinders");cylinders->setRange(0,256);cylinders->setSpecialValueText("Unspecified");heads=new QSpinBox;heads->setObjectName("diskFormatHeads");heads->setRange(0,2);heads->setSpecialValueText("Unspecified");firstSector=new QSpinBox;firstSector->setObjectName("diskFormatFirstSector");firstSector->setRange(0,255);firstSector->setValue(1);
    sideOrder=new QComboBox;sideOrder->setObjectName("diskFormatSideOrder");sideOrder->addItems({"Alternating heads (ALT)","Side by side (OUTOUT)","Side 0 ascending, side 1 descending (OUTBACK)"});recordingMode=new QComboBox;recordingMode->setObjectName("diskFormatRecordingMode");recordingMode->addItems({"FM · 500 kbps","FM · 300 kbps","FM · 250 kbps","MFM · 500 kbps","MFM · 300 kbps","MFM · 250 kbps"});recordingMode->setCurrentIndex(5);
    add(lib,4,"Cylinders",cylinders);add(lib,5,"Heads",heads);add(lib,6,"First sector ID",firstSector);add(lib,7,"Side order",sideOrder);add(lib,8,"Recording mode",recordingMode);
    customMapping=new QCheckBox("Use explicit physical layout");customMapping->setObjectName("diskFormatCustomLayout");lib->addWidget(customMapping,5,0,1,2);
    complementData=new QCheckBox("Complement data bytes");complementData->setObjectName("diskFormatComplementData");complementData->setToolTip("Explicit IMD/JV3/DMK interpretation: map physical slots, complement payload bytes, then apply filesystem skew. Save reverses the payload transform; source headers remain unchanged.");lib->addWidget(complementData,6,0,1,2);connect(complementData,&QCheckBox::toggled,this,[this]{if(!loading)updateDerived();});
    auto *note=new QLabel("Explicit profile saved separately from diskdefs.");note->setToolTip("Test against the structured source before use. Mapping-sidecar publication requires confirmation. RAW files do not record density or sector IDs.");note->setWordWrap(true);note->setObjectName("diskFormatLayoutHelp");lib->addWidget(note,7,0,1,2);
    connect(customMapping,&QCheckBox::toggled,this,[this]{if(!customMapping->isChecked())complementData->setChecked(false);if(!loading){layoutEdited=true;updateDerived();}});
    for(auto *spin:{cylinders,heads,firstSector})connect(spin,&QSpinBox::valueChanged,this,[this]{if(!loading){layoutEdited=true;updateDerived();}});
    for(auto *combo:{sideOrder,recordingMode})connect(combo,&QComboBox::currentIndexChanged,this,[this]{if(!loading){layoutEdited=true;updateDerived();}});
    layoutPreview->setLineWrapMode(QPlainTextEdit::WidgetWidth);
    body->insertWidget(1,workspace);
    auto *advancedToggle=new QCheckBox("Advanced fields and image checks");advancedToggle->setObjectName("diskFormatAdvancedToggle");auto *advancedPanel=new QWidget;auto *advancedLayout=new QVBoxLayout(advancedPanel);advancedLayout->setContentsMargins(0,0,0,0);auto *advanced=new QFormLayout;advanced->addRow("Display name",displayName);advanced->addRow("Directory blocks",directoryBlocks);advanced->addRow("Logical extent factor",extents);advanced->addRow("Explicit RAW slots",slotOrder);advancedLayout->addLayout(advanced);
    body->insertWidget(2,advancedToggle);body->insertWidget(3,advancedPanel);advancedPanel->hide();connect(advancedToggle,&QCheckBox::toggled,advancedPanel,&QWidget::setVisible);
    for(auto *group:groups){if(group->title()=="Image check"){body->removeWidget(group);advancedLayout->addWidget(group);}else group->hide();}
    auto *statusPanel=new QWidget;auto *statusLayout=new QVBoxLayout(statusPanel);statusLayout->setContentsMargins(0,0,0,0);for(auto *label:{derived,definitionStatus,imageStatus,operationStatus,diagnostics})statusLayout->addWidget(label);body->insertWidget(4,statusPanel);operationStatus->hide();
    auto *matchingToggle=new QCheckBox("Matching existing formats");matchingToggle->setObjectName("diskFormatMatchesToggle");body->insertWidget(5,matchingToggle);
    matchSummary=new QLabel;matchSummary->setObjectName("diskFormatMatchesSummary");body->insertWidget(6,matchSummary);
    auto *matchingPanel=new QWidget;auto *matchingLayout=new QVBoxLayout(matchingPanel);matchingLayout->setContentsMargins(0,0,0,0);matches=new QTableWidget(0,3);matches->setObjectName("diskFormatMatches");matches->setHorizontalHeaderLabels({"Existing format","Match","Differences"});matches->setSelectionBehavior(QAbstractItemView::SelectRows);matches->setSelectionMode(QAbstractItemView::SingleSelection);matches->setEditTriggers(QAbstractItemView::NoEditTriggers);matches->horizontalHeader()->setStretchLastSection(true);matches->setMaximumHeight(125);matchingLayout->addWidget(matches);
    auto *use=new QPushButton("Use this definition");use->setObjectName("diskFormatUseMatch");use->setEnabled(false);matchingLayout->addWidget(use);connect(matches,&QTableWidget::itemSelectionChanged,this,[this,use]{use->setEnabled(matches->currentRow()>=0);});
    connect(use,&QPushButton::clicked,this,[this]{const int row=matches->currentRow();if(row<0)return;const int index=matches->item(row,0)->data(Qt::UserRole).toInt();if(index<0||index>=matchingRecords.size())return;auto item=matchingRecords[index].toObject();item["record_id"]=QUuid::createUuid().toString(QUuid::WithoutBraces);item["identifier"]=item["identifier"].toString()+"-custom";load(item);baseline={};});
    body->insertWidget(7,matchingPanel);matchingPanel->hide();connect(matchingToggle,&QCheckBox::toggled,matchingPanel,&QWidget::setVisible);
    for(auto *name:{"diskFormatNew"})if(auto *button=findChild<QPushButton *>(name))button->hide();
    findChild<QPushButton *>("diskFormatSave")->setText("Save format…");findChild<QPushButton *>("diskFormatCheck")->setText("Test against image");
    auto *outer=qobject_cast<QVBoxLayout *>(layout());if(auto *footer=qobject_cast<QHBoxLayout *>(outer->itemAt(outer->count()-1)->layout()))footer->insertWidget(0,findChild<QPushButton *>("diskFormatCheck"));
}

QJsonObject DiskFormatEditor::layoutProfile() const {
    const auto existing=current["layout"].toObject();
    // Imported nonuniform mappings are retained exactly; editing them uses the mapping workflow.
    if(!existing.isEmpty()&&!layoutEdited){auto kept=existing;kept.remove("complement_data");if(complementData->isChecked())kept["complement_data"]=true;return kept;}
    QJsonArray order,ids;
    const int count=cylinders->value(),sides=heads->value(),width=sectors->value();
    if(!count||!sides||count*sides>512||width>256||firstSector->value()+width>256)return {};
    for(int i=0;i<count*sides;++i) {
        const int head=i/qMax(1,count),cylinder=i%qMax(1,count);
        order.append(sideOrder->currentIndex()==0?QJsonArray{i/sides,i%sides}:
                     QJsonArray{sideOrder->currentIndex()==2&&head==1?count-1-cylinder:cylinder,head});
    }
    for(int i=0;i<width;++i)ids.append(firstSector->value()+i);
    QJsonObject profile{{"track_order",order},{"default",QJsonObject{{"mode",recordingMode->currentIndex()},{"size",sectorSize->value()},{"sectors",ids}}}};if(complementData->isChecked())profile["complement_data"]=true;return profile;
}

bool DiskFormatEditor::exportInterpretation() const {
    return customMapping->isChecked() && (complementData->isChecked() || sideOrder->currentIndex() == 2
        || (current.contains("import_source") && current.contains("layout")));
}

void DiskFormatEditor::updatePreviews() {
    if(!diskdefsPreview)return;
    const bool explicitLayout=customMapping->isChecked();
    complementData->setEnabled(explicitLayout&&!bundledSelection);
    findChild<QPushButton *>("diskFormatExport")->setText(
        exportInterpretation() ? "Export interpretation…" : "Export diskdefs…");
    for (auto *control : QList<QWidget *>{cylinders,heads,firstSector,sideOrder,recordingMode})
        control->setEnabled(explicitLayout && !bundledSelection && current["schema_version"].toInt() != 4);
    if(explicitLayout&&(current["layout"].toObject().isEmpty()||layoutEdited)){const QSignalBlocker blocker(tracks);tracks->setValue(cylinders->value()*heads->value());}

    tracks->setReadOnly(explicitLayout);layoutValid=!explicitLayout||(!layoutProfile().isEmpty()&&libdsk->text().isEmpty()&&offset->value()==0);
    const auto fields=record()["definition"].toObject();QStringList lines{"diskdef "+(identifier->text().isEmpty()?QString("CUSTOM-NAME"):identifier->text())};
    const auto emitLine=[&](QString key,QJsonValue value){if(!value.isNull()&&!value.isUndefined())lines<<"  "+key+" "+(value.isDouble()?QString::number(value.toInteger()):value.toString());};
    for(const auto &key:{"seclen","tracks","sectrk","blocksize","maxdir","dirblks"})emitLine(key,fields[key]);
    emitLine(bootUnit->currentIndex()?"bootsec":"boottrk",bootCount->value());
    if(skewMode->currentIndex()==1)emitLine("skew",skewStep->value());else if(skewMode->currentIndex()==2)emitLine("skewtab",slotOrder->text());
    const qint64 multiplier[]={1,1024,1048576,sectorSize->value(),qint64(sectorSize->value())*sectors->value()};if(offset->value())emitLine("offset",double(qint64(offset->value())*multiplier[offsetUnit->currentIndex()]));
    emitLine("os",fields["os"]);emitLine("logicalextents",fields["logicalextents"]);emitLine("libdsk:format",fields["libdsk_format"]);
    if (fields.contains("allocation_blocks"))
        lines << QString("  workbench:blocks=%1").arg(fields["allocation_blocks"].toInt());
    lines << "end";
    diskdefsPreview->setPlainText(lines.join('\n'));
    QString layoutText;
    if (explicitLayout) {
        layoutText = "Explicit physical profile\n\n" + QString::fromUtf8(QJsonDocument(layoutProfile()).toJson(QJsonDocument::Indented));
    } else if (!checkedMapping.isEmpty()) {
        layoutText = "Verified image mapping\n\n" + QString::fromUtf8(QJsonDocument(checkedMapping).toJson(QJsonDocument::Indented));
    } else {
        layoutText = "Disk layout — LibDsk\n\n";
        layoutText += "preset: " + (libdsk->text().isEmpty() ? QString("unspecified") : libdsk->text()) + '\n';
        layoutText += QString("logical_tracks: %1\nsector_bytes: %2\nsectors_per_track: %3\n")
            .arg(tracks->value()).arg(sectorSize->value()).arg(sectors->value());
        layoutText += "\nPhysical geometry: not yet resolved\n";
        layoutText += "Cylinders, heads, sector IDs, side order and recording mode require a preset, an explicit profile or a verified image mapping.\n\nCheck against image to resolve its mapping. Filesystem values above do not establish physical geometry.";
    }
    layoutPreview->setPlainText(layoutText);
}

void DiskFormatEditor::updateMatches() {
    if(!matches)return;
    const auto fields=record()["definition"].toObject();matches->setRowCount(0);int exact=0,possible=0,similar=0;
    for(int i=0;i<matchingRecords.size();++i){const auto candidate=matchingRecords[i].toObject(),other=candidate["definition"].toObject();QStringList differences;bool incomplete=false;
        const auto normalized=[](const QJsonObject &source,const QString &key)->QJsonValue{
            const auto value=source[key];
            if(key=="os")return value.isNull()?QJsonValue("2.2"):value;
            if(key=="skew"&&value.toObject()["mode"]=="default")return QJsonObject{{"mode","step"},{"step",1}};
            if(key=="boot"){const auto boot=value.toObject();return double(boot["count"].toInteger()*(boot["unit"]=="tracks"?source["sectrk"].toInteger():1));}
            if(key=="offset"){const auto offset=value.toObject();const auto unit=offset["unit"].toString();qint64 multiplier=unit=="kib"?1024:unit=="mib"?1048576:unit=="sectors"?source["seclen"].toInteger():unit=="tracks"?source["seclen"].toInteger()*source["sectrk"].toInteger():1;return double(offset["value"].toInteger()*multiplier);}
            if(key=="dirblks"&&value.isNull()&&source["blocksize"].toInt()>0)return (source["maxdir"].toInt()*32+source["blocksize"].toInt()-1)/source["blocksize"].toInt();
            return value;
        };
        for(auto it=fields.begin();it!=fields.end();++it){if(it.value().isDouble()&&it.value().toInt()==0&&QStringList{"seclen","tracks","sectrk","blocksize","maxdir"}.contains(it.key())){incomplete=true;continue;}const auto a=normalized(fields,it.key()),b=normalized(other,it.key());if(a!=b)differences<<it.key()+": "+QString::fromUtf8(QJsonDocument(QJsonArray{a,b}).toJson(QJsonDocument::Compact));}
        if (!fields.contains("allocation_blocks") && other.contains("allocation_blocks"))
            differences << "allocation limit differs";
        if(record()["layout"].toObject()!=candidate["layout"].toObject())differences<<"explicit physical layout differs";
        if(differences.size()>2)continue;
        const QString kind=differences.isEmpty()?(incomplete?"Possible":"Exact settings"):"Similar";if(kind=="Possible")++possible;else if(kind=="Exact settings")++exact;else ++similar;
        const int row=matches->rowCount();matches->insertRow(row);auto *name=new QTableWidgetItem(candidate["identifier"].toString());name->setData(Qt::UserRole,i);matches->setItem(row,0,name);matches->setItem(row,1,new QTableWidgetItem(kind));matches->setItem(row,2,new QTableWidgetItem(differences.join("; ")));
    }
    matchSummary->setText(QString("%1 exact · %2 possible · %3 similar. Settings matches do not establish source readability.").arg(exact).arg(possible).arg(similar));
}
