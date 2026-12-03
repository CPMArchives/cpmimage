// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDialog>
#include <QCheckBox>
#include <QDialogButtonBox>
#include <QComboBox>
#include <QHeaderView>
#include <QJsonObject>
#include <QJsonArray>
#include <QLabel>
#include <QPointer>
#include <QPushButton>
#include <QTableWidget>
#include <QVBoxLayout>
#include <functional>

// Shared full source inventory, used by image sessions and capture comparison.
class PhysicalDiskInspector : public QDialog {
public:
    using Reply=std::function<void(QJsonObject,QString)>;
    using Request=std::function<void(QJsonObject,Reply)>;
    using OpenHex=std::function<void(QJsonObject,QString,QWidget *)>;
    PhysicalDiskInspector(const QJsonObject &result, Request request, OpenHex openHex, QWidget *parent, bool modal=true, bool embedded=false):QDialog(parent){
        if(embedded)setWindowFlags(Qt::Widget);
        auto *dialog = this;
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setWindowModality(modal ? Qt::ApplicationModal : Qt::NonModal);
        dialog->setObjectName("physicalDiskInspector");
        dialog->setWindowTitle("Physical Disk Inspector");
        dialog->resize(620, 460);
        auto *layout = new QVBoxLayout(dialog);
        if(embedded){layout->setContentsMargins(0,0,0,0);layout->setSpacing(4);}
        auto *metadata=new QWidget;metadata->setObjectName("physicalDiskMetadata");
        auto *metadataLayout=new QVBoxLayout(metadata);metadataLayout->setContentsMargins(0,0,0,0);metadataLayout->setSpacing(4);
        if(embedded){
            auto *toggle=new QCheckBox("Source details");toggle->setObjectName("physicalDiskMetadataToggle");layout->addWidget(toggle);
            metadata->hide();connect(toggle,&QCheckBox::toggled,metadata,&QWidget::setVisible);
        }
        layout->addWidget(metadata);
        const auto provenance = result["source"].toObject();
        auto *origin = new QLabel(dialog);
        origin->setObjectName("physicalDiskSource");
        origin->setTextFormat(Qt::PlainText);
        origin->setTextInteractionFlags(Qt::TextSelectableByMouse);
        origin->setWordWrap(true);
        if (provenance.isEmpty()) {
            origin->setText("This image session has no original source.");
        } else {
            origin->setText(QString("Original source: %1\nContainer: %2\nSHA-256: %3")
                            .arg(provenance["name"].toString(), provenance["container"].toString().toUpper(),
                                 provenance["sha256"].toString()));
        }
        if(!embedded && !provenance["path"].toString().isEmpty())origin->setText(origin->text()+"\n"+provenance["path"].toString());
        metadataLayout->addWidget(origin);

        const auto imd = result["imd_summary"].toObject();
        if (!imd.isEmpty()) {
            QStringList rates;
            for (const auto &rate : imd["data_rates_kbps"].toArray())
                rates.append(QString::number(rate.toInt()));
            QStringList modes;
            for (const auto &mode : imd["modes"].toArray()) {
                const int value = mode.toInt();
                modes.append(QString("%1 (%2)").arg(value).arg(value < 3 ? "FM" : "MFM"));
            }
            auto *summary = new QLabel(
                QString("ImageDisk summary\nRequired cylinders: %1 · Required heads: %2\n"
                        "Recorded modes: %3\nData rates: %4 kbps\nEstimated maximum track length: %5 bytes")
                    .arg(imd["cylinders"].toInt()).arg(imd["heads"].toInt())
                    .arg(modes.join(", "), rates.join(", "))
                    .arg(imd["estimated_max_track_bytes"].toInt()), dialog);
            summary->setObjectName("imageDiskSummary");
            summary->setWordWrap(true);
            summary->setTextInteractionFlags(Qt::TextSelectableByMouse);
            metadataLayout->addWidget(summary);
            if (embedded) {
                auto *compact = new QLabel(QString("IMD · %1 cylinders · %2 heads · %3 kbps")
                    .arg(imd["cylinders"].toInt()).arg(imd["heads"].toInt()).arg(rates.join(", ")));
                compact->setWordWrap(true); layout->addWidget(compact);
            }
        }

        const bool rawSlots = result["raw_slots"].toBool();
        const auto tracks = result["tracks"].toArray();
        const auto blockSectors = result["block_sectors"].toArray();
        if (!blockSectors.isEmpty()) {
            QStringList addresses;
            for (const auto &entry : blockSectors) {
                const auto sector = entry.toObject();
                addresses.append(QString("%1/%2/%3").arg(sector["cylinder"].toInt())
                                 .arg(sector["head"].toInt()).arg(sector["id"].toInt()));
            }
            auto *summary = new QLabel(QString("Block %1 · original source sectors (cylinder/head/ID): %2")
                                       .arg(result["block"].toInt()).arg(addresses.join(", ")), dialog);
            summary->setWordWrap(true);
            layout->addWidget(summary);
        }
        const auto focus=result["focus"].toObject();
        if(!focus["note"].toString().isEmpty()){auto *note=new QLabel(focus["note"].toString());note->setObjectName("physicalDiskFocusNote");note->setWordWrap(true);layout->addWidget(note);}
        std::function<void()> loadFirstTrack;
        if (tracks.isEmpty()) {
            layout->addWidget(new QLabel("No physical track or sector data is available for this source.", dialog));
            layout->addStretch();
        } else {
            const auto order = provenance["sector_order"].toString();
            QString orderLabel = "Reported order";
            if (order == "scan") orderLabel = "Scan order";
            else if (order == "sector_map") orderLabel = "Sector map order";
            else if (order == "track_offset") orderLabel = "Track offset order";
            else if (order == "descriptor") orderLabel = "Descriptor order";

            auto *trackPicker = new QComboBox(dialog);
            trackPicker->setObjectName("physicalDiskTrack");
            trackPicker->setAccessibleName(rawSlots ? "RAW track" : "Source track and head");
            for (const auto &value : tracks) {
                const auto track = value.toObject();
                if (rawSlots) {
                    trackPicker->addItem(QString("RAW track %1 (%2 sector slots)")
                                         .arg(track["cylinder"].toInt()).arg(track["sector_count"].toInt()));
                    continue;
                }
                trackPicker->addItem(QString("Cylinder %1, head %2 (%3 sectors)")
                                     .arg(track["cylinder"].toInt()).arg(track["head"].toInt())
                                     .arg(track["sector_count"].toInt()));
            }
            if (!blockSectors.isEmpty()) {
                const auto first = blockSectors.first().toObject();
                for (int i = 0; i < tracks.size(); ++i) {
                    const auto track = tracks[i].toObject();
                    if (track["cylinder"] == first["cylinder"] && track["head"] == first["head"]) {
                        trackPicker->setCurrentIndex(i);
                        break;
                    }
                }
            }
            if(focus.contains("track_index")){trackPicker->setPlaceholderText("Choose a recorded track");trackPicker->setCurrentIndex(focus["track_index"].toInt(-1));}
            layout->addWidget(trackPicker);
            auto *trackStatus = new QLabel(dialog);
            trackStatus->setObjectName("physicalDiskTrackStatus");
            trackStatus->setTextFormat(Qt::PlainText);
            trackStatus->setWordWrap(true);
            layout->addWidget(trackStatus);
            auto *sectors = new QTableWidget(0, 5, dialog);
            sectors->setObjectName("physicalDiskSectors");
            sectors->setAccessibleName("Source sector details");
            sectors->setHorizontalHeaderLabels({orderLabel, rawSlots ? "RAW slot" : "Sector ID", "Size (bytes)", "Density", "Status"});
            sectors->setEditTriggers(QAbstractItemView::NoEditTriggers);
            sectors->setSelectionBehavior(QAbstractItemView::SelectRows);
            sectors->setSelectionMode(QAbstractItemView::MultiSelection);
            sectors->verticalHeader()->hide();
            sectors->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
            sectors->setMinimumHeight(150);
            layout->addWidget(sectors, 1);

            auto loadTrack = [request, dialog, tracks, blockSectors, focus, trackPicker, trackStatus, sectors, embedded](int index) {
                if (index < 0 || index >= tracks.size()) return;
                const auto track = tracks.at(index).toObject();
                const QJsonArray address{track["cylinder"], track["head"]};
                trackPicker->setEnabled(false);
                sectors->setRowCount(0);
                trackStatus->setText("Reading track…");
                request({{"track", address}, {"track_index", index}},
                                    [guard = QPointer<QDialog>(dialog), address, count = track["sector_count"].toInt(),
                                     trackPicker, trackStatus, sectors, blockSectors, focus, index, embedded]
                                    (const QJsonObject &details, const QString &error) {
                    if (!guard || (!embedded && !guard->isVisible())) return;
                    trackPicker->setEnabled(true);
                    if (!error.isEmpty()) {
                        trackStatus->setText(error);
                        return;
                    }
                    const auto rows = details["sectors"].toArray();
                    if (details["track"].toArray() != address || rows.size() != count) {
                        trackStatus->setText("The image reader returned incomplete sector details.");
                        return;
                    }
                    const auto mode = details["mode"];
                    QStringList notes;
                    if(mode.isDouble()) notes.append(QString("IMD mode: %1").arg(mode.toInt()));
                    for(const auto &note:details["track_findings"].toArray())notes.append(note.toString());
                    trackStatus->setText(notes.join(" · "));
                    sectors->setRowCount(rows.size());
                    for (int i = 0; i < rows.size(); ++i) {
                        const auto sector = rows.at(i).toObject();
                        const QStringList columns{QString::number(i + 1), QString::number(sector["id"].toInt()),
                                                  QString::number(sector["size"].toInt()),
                                                  sector["density"].toString("Unavailable"),
                                                  sector["status"].toString("Unavailable")};
                        for (int column = 0; column < columns.size(); ++column)
                        {
                            auto *item = new QTableWidgetItem(columns.at(column));
                            item->setToolTip(columns.at(column)); sectors->setItem(i, column, item);
                        }
                        for (const auto &entry : blockSectors) {
                            const auto linked = entry.toObject();
                            if (linked["cylinder"] == address[0] && linked["head"] == address[1] &&
                                linked["id"] == sector["id"]) {
                                sectors->selectionModel()->select(sectors->model()->index(i, 0),
                                    QItemSelectionModel::Select | QItemSelectionModel::Rows);
                                break;
                            }
                        }
                    }
                    if(focus["track_index"].toInt(-1)==index){
                        const auto identity=focus["id"].toArray();
                        if(!identity.isEmpty())for(int i=0;i<rows.size();++i){
                            const auto sector=rows[i].toObject();
                            if(sector["recorded_id"].toArray()==identity)sectors->selectionModel()->select(sectors->model()->index(i,0),QItemSelectionModel::Select|QItemSelectionModel::Rows);
                        }
                    }
                    const auto selected=sectors->selectionModel()->selectedRows();
                    if(!selected.isEmpty())sectors->scrollTo(selected.first(),QAbstractItemView::PositionAtCenter);
                });
            };
            auto *viewSector = new QPushButton("View Sector Hex…", dialog);
            viewSector->setObjectName("viewSectorHex");
            viewSector->setEnabled(false);
            layout->addWidget(viewSector);
            connect(sectors, &QTableWidget::itemSelectionChanged, dialog, [sectors, viewSector] {
                viewSector->setEnabled(sectors->selectionModel()->selectedRows().size() == 1);
            });
            const auto openSector = [openHex, dialog, tracks, trackPicker, sectors, rawSlots](int row) {
                if (row < 0 || trackPicker->currentIndex() < 0 || !sectors->item(row, 1)) return;
                const auto track = tracks.at(trackPicker->currentIndex()).toObject();
                const int id = sectors->item(row, 1)->text().toInt();
                const auto title = rawSlots
                    ? QString("RAW Track %1 · Slot %2").arg(track["cylinder"].toInt()).arg(id)
                    : QString("Cylinder %1 · Head %2 · Sector %3").arg(track["cylinder"].toInt())
                          .arg(track["head"].toInt()).arg(id);
                openHex({{"sector", QJsonArray{track["cylinder"], track["head"], id}}, {"raw_slots", rawSlots}, {"track_index",trackPicker->currentIndex()}, {"sector_index",row}},
                            title, dialog);
            };
            connect(viewSector, &QPushButton::clicked, dialog, [sectors, openSector] {
                const auto selected = sectors->selectionModel()->selectedRows();
                if (selected.size() == 1) openSector(selected.first().row());
            });
            connect(sectors, &QTableWidget::cellDoubleClicked, dialog, [openSector](int row, int) { openSector(row); });
            connect(trackPicker, &QComboBox::currentIndexChanged, dialog, loadTrack);
            loadFirstTrack = [loadTrack, trackPicker] { loadTrack(trackPicker->currentIndex()); };
        }

        if(!embedded){
        auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, dialog);
        layout->addWidget(buttons);
        connect(buttons, &QDialogButtonBox::rejected, dialog, &QDialog::reject);
        }
        dialog->show();
        if (loadFirstTrack) loadFirstTrack();
    }
};
