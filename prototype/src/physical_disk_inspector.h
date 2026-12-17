// SPDX-License-Identifier: GPL-3.0-or-later
#include "zoom_shortcuts.h"
#pragma once
#include <QDialog>
#include <QCheckBox>
#include <QDialogButtonBox>
#include <QComboBox>
#include <QHeaderView>
#include <QJsonObject>
#include <QJsonArray>
#include <QLabel>
#include <QLocale>
#include <QPointer>
#include <QPushButton>
#include <QTableWidget>
#include <QVBoxLayout>
#include <functional>
#include <QFileInfo>
#include <QFontDatabase>
#include <QFontMetricsF>
#include <QResizeEvent>
#include <QPlainTextEdit>
#include <QScrollBar>
#include <QScrollArea>
#include <QSplitter>
#include <QTimer>
#include <QJsonDocument>
#include <QSignalBlocker>
#include <QSet>
#include <QTextEdit>
#include <QTextCursor>
#include <QTextBlock>
#include <QPainter>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QtMath>
#include <algorithm>

class PhysicalInventoryMap : public QWidget {
public:
    PhysicalInventoryMap(QTableWidget *model,QWidget *parent):QWidget(parent),model(model){setObjectName("physicalDiskMapCanvas");setAccessibleName("Physical sector map; use arrows to navigate and Enter to inspect");setFocusPolicy(Qt::StrongFocus);setMouseTracking(true);setMinimumHeight(150);setMaximumHeight(250);connect(model,&QTableWidget::currentCellChanged,this,[this]{revealSelection();update();});}
    void attachViewport(QScrollArea *area) {
        scroll=area;setMinimumHeight(0);setMaximumHeight(QWIDGETSIZE_MAX);
        area->viewport()->installEventFilter(this);connect(area->verticalScrollBar(),&QScrollBar::valueChanged,this,[this]{update();});refreshGeometry();
    }
    void zoomBy(int direction) {
        const auto rows=visibleRows();
        const qreal fitted=rows.isEmpty()?24:cell(0,0,rows.size()).height();
        rowPixels=direction>0 ? qMin(96.0,qMax(24.0,(rowPixels>0?rowPixels:fitted)*1.5))
                              : qMax(6.0,(rowPixels>0?rowPixels:fitted)/1.5);
        refreshGeometry();revealSelection();
    }
    void fitMap() {rowPixels=0;refreshGeometry();revealSelection();}
    void filterChanged() {refreshGeometry();revealSelection();}
    bool fitted() const {return rowPixels==0;}
    qreal rowHeight() const {const auto rows=visibleRows();return rows.isEmpty()?0:cell(0,0,rows.size()).height();}
    QList<QPair<int,QRectF>> axisLabels() const {
        QList<QPair<int,QRectF>> labels;
        const auto rows=visibleRows();if(rows.isEmpty())return labels;
        const qreal height=fontMetrics().height();
        const auto bounds=[&](int visible){const auto row=cell(visible,0,rows.size());const qreal y=qBound(24.0,row.center().y()-height/2.0,qMax(24.0,this->height()-height));return QRectF(3,y,94,height);};
        const int selected=rows.indexOf(model->currentRow());
        if(selected>=0)labels.append({model->currentRow(),bounds(selected)});
        const int stride=qMax(1,qCeil((height+3)/cell(0,0,rows.size()).height()));
        for(int visible=0;visible<rows.size();visible+=stride){
            const auto rect=bounds(visible);bool overlaps=false;
            for(const auto &label:labels)if(label.second.adjusted(0,-1,0,1).intersects(rect)){overlaps=true;break;}
            if(!overlaps)labels.append({rows[visible],rect});
        }
        return labels;
    }
protected:
    bool eventFilter(QObject *watched,QEvent *event) override {
        if(scroll && watched==scroll->viewport() && event->type()==QEvent::Resize)refreshGeometry();
        return QWidget::eventFilter(watched,event);
    }
    QList<int> visibleRows() const {QList<int> rows;for(int i=0;i<model->rowCount();++i)if(!model->isRowHidden(i))rows<<i;return rows;}
    QRectF cell(int visible,int column,int count) const {const qreal width=qMax(1.0,(this->width()-100.0)/qMax(1,model->columnCount())),height=qMax(0.01,(this->height()-24.0-fontMetrics().height())/qMax(1,count));return {100+column*width,24+visible*height,width,height};}
    void paintEvent(QPaintEvent *) override {QPainter painter(this);painter.fillRect(rect(),palette().base());auto rows=visibleRows();if(rows.isEmpty())return;
        const auto first=cell(0,0,rows.size());painter.setPen(palette().text().color());
        for(const auto &label:axisLabels())painter.drawText(label.second,Qt::AlignVCenter|Qt::AlignLeft,model->verticalHeaderItem(label.first)->text());
        for(int v=0;v<rows.size();++v){const int r=rows[v];
            for(int c=0;c<model->columnCount();++c){const auto *item=model->item(r,c);if(!item)continue;const auto base=cell(v,c,rows.size());const auto rect=base.adjusted(qMin(1.0,base.width()/5),qMin(.5,base.height()/5),-qMin(1.0,base.width()/5),-qMin(.5,base.height()/5));painter.fillRect(rect,item->background());if(r==model->currentRow()&&c==model->currentColumn()){painter.setPen(QPen(palette().highlight().color(),2));painter.drawRect(rect);}}}
        // Keep scan-position headings visible while rows scroll beneath them.
        const int headerY=scroll?scroll->verticalScrollBar()->value():0;
        painter.fillRect(QRect(0,headerY,width(),24),palette().base());painter.setPen(palette().text().color());
        for(int c=0;c<model->columnCount();++c)if(first.width()>fontMetrics().horizontalAdvance(QString::number(c+1))+5)
            painter.drawText(QRectF(100+c*first.width(),headerY,first.width(),22),Qt::AlignCenter,QString::number(c+1));
    }
    void mousePressEvent(QMouseEvent *event) override {activate(event->position());}
    void mouseMoveEvent(QMouseEvent *event) override {const auto rows=visibleRows();if(rows.isEmpty()||event->position().x()<100||event->position().y()<24)return;const auto first=cell(0,0,rows.size());const int r=int((event->position().y()-24)/first.height()),c=int((event->position().x()-100)/first.width());if(r>=0&&r<rows.size()&&c>=0&&c<model->columnCount()&&model->item(rows[r],c))setToolTip(model->item(rows[r],c)->toolTip());}
    void keyPressEvent(QKeyEvent *event) override {
        const auto rows=visibleRows();if(rows.isEmpty())return;
        int r=qMax(0,rows.indexOf(model->currentRow())),c=qMax(0,model->currentColumn());
        const bool control=event->modifiers()==Qt::ControlModifier;
        if(event->modifiers()!=Qt::NoModifier && !(control && (event->key()==Qt::Key_Home || event->key()==Qt::Key_End))) {
            QWidget::keyPressEvent(event);return;
        }
        const int page=scroll?qMax(1,int((scroll->viewport()->height()-24)/qMax(1.0,rowHeight()))):10;
        switch(event->key()) {
        case Qt::Key_Down:r=qMin(r+1,int(rows.size())-1);break;
        case Qt::Key_Up:r=qMax(0,r-1);break;
        case Qt::Key_Right:c=qMin(c+1,model->columnCount()-1);break;
        case Qt::Key_Left:c=qMax(0,c-1);break;
        case Qt::Key_PageDown:r=qMin(r+page,int(rows.size())-1);break;
        case Qt::Key_PageUp:r=qMax(0,r-page);break;
        case Qt::Key_Home:if(control)r=0;c=0;break;
        case Qt::Key_End:if(control)r=rows.size()-1;c=model->columnCount()-1;break;
        case Qt::Key_Return:case Qt::Key_Enter:break;
        default:QWidget::keyPressEvent(event);return;
        }
        // Moving to a shorter track must not strand focus in a missing cell.
        while(c>0 && !model->item(rows[r],c))--c;
        if(model->item(rows[r],c)){model->setCurrentCell(rows[r],c);emit model->cellClicked(rows[r],c);}
        update();
    }

private:
    void activate(QPointF point){auto rows=visibleRows();if(rows.isEmpty()||point.x()<100||point.y()<(scroll?scroll->verticalScrollBar()->value():0)+24)return;const auto first=cell(0,0,rows.size());const int r=int((point.y()-24)/first.height()),c=int((point.x()-100)/first.width());if(r>=0&&r<rows.size()&&c>=0&&c<model->columnCount()&&model->item(rows[r],c)){model->setCurrentCell(rows[r],c);emit model->cellClicked(rows[r],c);update();}}
    void refreshGeometry() {
        if(!scroll)return;
        const int count=visibleRows().size();
        setFixedHeight(rowPixels>0 ? qMax(scroll->viewport()->height(),qCeil(24+fontMetrics().height()+count*rowPixels))
                                   : scroll->viewport()->height());
        update();
    }
    void revealSelection() {
        if(!scroll)return;
        const auto rows=visibleRows();const int selected=rows.indexOf(model->currentRow());
        if(selected<0)return;
        const auto selectedCell=cell(selected,qMax(0,model->currentColumn()),rows.size());
        scroll->ensureVisible(qRound(selectedCell.center().x()),qRound(selectedCell.center().y()),0,24+qCeil(selectedCell.height()/2));
    }
    QTableWidget *model;
    QPointer<QScrollArea> scroll;
    qreal rowPixels=0;
};

// Keep the familiar 16-byte rows readable as the inspector grows.
class PhysicalSectorBytes : public QPlainTextEdit {
public:
    PhysicalSectorBytes() {
        fixed = QFontDatabase::systemFont(QFontDatabase::FixedFont);
        fixed.setStyleHint(QFont::TypeWriter); fixed.setFixedPitch(true);
        setFont(fixed);
        setVerticalScrollBarPolicy(Qt::ScrollBarAlwaysOn);
        connect(this, &QPlainTextEdit::textChanged, this, [this]{ fitContents(); });
    }
    void zoomBy(qreal factor) { zoom = qBound(0.5, zoom * factor, 4.0); fitContents(); }
    void resetZoom() { zoom = 1.0; fitContents(); }
protected:
    void resizeEvent(QResizeEvent *event) override {
        QPlainTextEdit::resizeEvent(event);
        fitContents();
    }
private:
    void fitContents() {
        auto fitted = fixed; fitted.setPointSizeF(12.0);
        const QFontMetricsF metrics(fitted);
        const qreal margin = 2 * document()->documentMargin() + 8.0;
        const qreal widthScale = qMax(1.0, viewport()->width() - margin) /
            metrics.horizontalAdvance(QString(77, QLatin1Char('0')));
        // Fit one 256-byte page (16 rows), even when a sector is larger.
        const int rows = 16;
        const qreal heightScale = qMax(1.0, viewport()->height() - margin) / (rows * metrics.lineSpacing());
        fitted.setPointSizeF(qBound(6.0, 12.0 * qMin(widthScale, heightScale) * zoom, 48.0));
        if (qAbs(font().pointSizeF() - fitted.pointSizeF()) > 0.1) setFont(fitted);
    }
    QFont fixed;
    qreal zoom = 1.0;
};

// Shared full source inventory, used by image sessions and capture comparison.
class PhysicalDiskInspector : public QDialog {
public:
    using Reply=std::function<void(QJsonObject,QString)>;
    using Request=std::function<void(QJsonObject,Reply)>;
    using OpenHex=std::function<void(QJsonObject,QString,QWidget *)>;
    using OpenBlock=std::function<void(int,QString)>;
    PhysicalDiskInspector(const QJsonObject &result, Request request, OpenHex openHex, QWidget *parent, bool modal=true, bool embedded=false, OpenBlock openBlock={}):QDialog(parent){
        if(embedded)setWindowFlags(Qt::Widget);
        auto *dialog = this;
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setWindowModality(modal ? Qt::ApplicationModal : Qt::NonModal);
        dialog->setObjectName("physicalDiskInspector");
        dialog->setWindowTitle("Physical Disk Inspector");
        dialog->resize(1000, 740);
        auto *layout = new QVBoxLayout(dialog);
        if(embedded){layout->setContentsMargins(0,0,0,0);layout->setSpacing(4);}
        auto *metadata=new QWidget;metadata->setObjectName("physicalDiskMetadata");
        auto *metadataLayout=new QVBoxLayout(metadata);metadataLayout->setContentsMargins(0,0,0,0);metadataLayout->setSpacing(4);
        const auto numbering = result["recorded_numbering"].toObject();
        const auto density = result["mixed_density"].toObject();
        auto *toggle = new QCheckBox("Source details");
        toggle->setObjectName("physicalDiskMetadataToggle");
        if (!numbering.isEmpty() || !density.isEmpty()) {
            auto *bar = new QHBoxLayout;
            bar->addWidget(toggle);
            auto *pattern = new QLabel(density.isEmpty() ? numbering["pattern"].toString() + " numbering"
                                                         : QString("FM → MFM · possible 22DISK SKIP"));
            pattern->setObjectName(density.isEmpty() ? "physicalDiskNumbering" : "physicalDiskDensity");
            pattern->setToolTip((density.isEmpty() ? numbering : density)["summary"].toString());
            bar->addWidget(pattern);
            bar->addStretch();
            layout->addLayout(bar);
        } else {
            layout->addWidget(toggle);
        }
        metadata->hide();
        connect(toggle, &QCheckBox::toggled, metadata, &QWidget::setVisible);
        layout->addWidget(metadata);
        const auto provenance = result["source"].toObject();
        const auto jv3 = result["jv3_summary"].toObject();
        const auto dmk = result["dmk_summary"].toObject();
        const auto summary = dmk.isEmpty() ? jv3 : dmk;
        if (!summary.isEmpty()) {
            QStringList notes;
            if (summary["write_protected"].toBool())
                notes << QString("Write-protected %1.").arg(provenance["container"].toString().toUpper());
            for (const auto &note : summary["findings"].toArray()) notes << note.toString();
            if (!notes.isEmpty()) {
                auto *warning = new QLabel(notes.join(" "), dialog);
                warning->setWordWrap(true);
                layout->addWidget(warning);
            }
        }
        if (!embedded) {
            auto *name = new QLabel(provenance["name"].toString("Working image"));
            name->setTextFormat(Qt::PlainText); auto font = name->font(); font.setBold(true); font.setPointSize(font.pointSize()+2); name->setFont(font);
            layout->insertWidget(0, name);
        }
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
        if(result.contains("payload_interpretation"))origin->setText(origin->text()+"\n"+result["payload_interpretation"].toString());
        if (dmk.contains("track_bytes"))
            origin->setText(origin->text() + QString("\nDMK header · %1 cylinders · %2 heads · %3 bytes per track · flags 0x%4")
                .arg(dmk["cylinders"].toInt()).arg(dmk["heads"].toInt()).arg(dmk["track_bytes"].toInt())
                .arg(dmk["flags"].toInt(), 2, 16, QLatin1Char('0')));
        for (const auto &entry : jv3["blocks"].toArray()) {
            const auto block = entry.toObject();
            origin->setText(origin->text() + QString("\nJV3 header at byte %1 · %2 free slots · %3 stored bytes in free slots")
                .arg(block["header_offset"].toInt()).arg(block["free_slots"].toInt()).arg(block["stored_free_bytes"].toInt()));
        }
        if (!numbering.isEmpty()) origin->setText(origin->text() + "\n" + numbering["summary"].toString());
        if (!density.isEmpty()) origin->setText(origin->text() + "\n" + density["summary"].toString());
        if (result.contains("skip_hypothesis"))
            origin->setText(origin->text() + "\n" + result["skip_hypothesis"].toObject()["summary"].toString());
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
        const bool mapped = result["mixed_blocks"].toInt() > 0;
        QComboBox *blockPicker = nullptr;
        if (mapped && !blockSectors.isEmpty()) {
            blockPicker = new QComboBox;
            blockPicker->setObjectName("physicalBlockSectors");
            blockPicker->setAccessibleName("Original sectors in CP/M block order");
            blockPicker->setPlaceholderText(QString("Return to block %1").arg(result["block"].toInt()));
            for (const auto &entry : blockSectors) {
                const auto sector = entry.toObject();
                blockPicker->addItem(QString("Block %1 · sector %2 of %3 in CP/M order · %4/%5 · ID %6")
                    .arg(result["block"].toInt()).arg(blockPicker->count()+1).arg(blockSectors.size())
                    .arg(sector["cylinder"].toInt()).arg(sector["head"].toInt()).arg(sector["id"].toInt()));
            }
            layout->addWidget(blockPicker);
        } else if (!blockSectors.isEmpty()) {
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
        if (!result["mapping_notice"].toString().isEmpty()) {
            auto *notice = new QLabel(result["mapping_notice"].toString());
            notice->setObjectName("physicalMappingNotice");
            notice->setWordWrap(true);
            layout->addWidget(notice);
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

            auto *map = new QTableWidget(dialog); map->setObjectName("physicalDiskMap");
            map->setEditTriggers(QAbstractItemView::NoEditTriggers); map->setSelectionMode(QAbstractItemView::SingleSelection);
            const QString position = !dmk.isEmpty() ? "track entry" : !jv3.isEmpty() ? "descriptor position" : "scan position";
            map->setAccessibleName("Physical track map by " + position);
            int maximum = 1; for (const auto &value : tracks) maximum = qMax(maximum, value.toObject()["sector_count"].toInt());
            map->setRowCount(tracks.size()); map->setColumnCount(maximum); map->setMaximumHeight(embedded?140:230); map->setMinimumHeight(130);
            map->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch); map->verticalHeader()->setDefaultSectionSize(18);
            QStringList scanLabels; for(int i=0;i<maximum;++i)scanLabels<<QString::number(i+1); map->setHorizontalHeaderLabels(scanLabels);
            QStringList trackLabels;
            for(int i=0;i<tracks.size();++i){const auto t=tracks[i].toObject();trackLabels<<QString("%1/%2 [%3]").arg(t["cylinder"].toInt()).arg(t["head"].toInt()).arg(i+1);
                const auto states=t["map_states"].toArray();
                for(int j=0;j<t["sector_count"].toInt();++j){auto *cell=new QTableWidgetItem;const int state=j<states.size()?states[j].toInt():0;
                    cell->setBackground(state==1?QColor(64,130,99):state==2?QColor(190,65,65):state==4?QColor(190,145,40):palette().alternateBase());
                    cell->setToolTip(QString("Physical track %1/%2 · %3 %4 · %5").arg(t["cylinder"].toInt()).arg(t["head"].toInt()).arg(position).arg(j+1).arg(state==0?"Details not loaded":state==3?"Incomplete or unavailable":state==2?"Recorded error":state==4?"Deleted data mark":"Recorded payload"));map->setItem(i,j,cell);}}
            map->setVerticalHeaderLabels(trackLabels);
            auto *mapBar=new QHBoxLayout;mapBar->addWidget(new QLabel(dmk.isEmpty() ? "Cylinder / head · recorded " + position + "s"
                                                                                  : QString("Cylinder / head · entries by track offset")));mapBar->addStretch();
            auto *heads=new QComboBox;heads->setObjectName("physicalDiskHead");heads->addItem("All heads",-1);QSet<int> headNumbers;for(const auto &value:tracks)headNumbers.insert(value.toObject()["head"].toInt());auto sorted=headNumbers.values();std::sort(sorted.begin(),sorted.end());for(int h:sorted)heads->addItem(QString("Head %1").arg(h),h);mapBar->addWidget(heads);
            connect(heads,&QComboBox::currentIndexChanged,dialog,[heads,map,tracks]{for(int i=0;i<tracks.size();++i)map->setRowHidden(i,heads->currentData().toInt()>=0&&tracks[i].toObject()["head"].toInt()!=heads->currentData().toInt());});
            auto *mapOut=new QPushButton("−"),*mapFit=new QPushButton("Fit"),*mapIn=new QPushButton("+");
            mapOut->setObjectName("physicalMapZoomOut");mapFit->setObjectName("physicalMapFit");mapIn->setObjectName("physicalMapZoomIn");
            mapOut->setAccessibleName("Zoom out track map");mapFit->setAccessibleName("Fit whole track map");mapIn->setAccessibleName("Zoom in track map");
            mapOut->setToolTip("Reduce track row height");mapFit->setToolTip("Fit all tracks for the selected head filter");mapIn->setToolTip("Enlarge tracks into selectable cells");
            for(auto *button:{mapOut,mapFit,mapIn}){button->setAutoDefault(false);mapBar->addWidget(button);}
            layout->addLayout(mapBar);map->hide();
            auto *mapScroll=new QScrollArea(dialog);mapScroll->setObjectName("physicalMapScroll");mapScroll->setWidgetResizable(true);
            mapScroll->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);mapScroll->setVerticalScrollBarPolicy(Qt::ScrollBarAlwaysOn);mapScroll->setMinimumHeight(150);mapScroll->setMaximumHeight(embedded?180:250);
            auto *canvas=new PhysicalInventoryMap(map,mapScroll);mapScroll->setWidget(canvas);canvas->attachViewport(mapScroll);layout->addWidget(mapScroll);
            connect(heads,&QComboBox::currentIndexChanged,canvas,[canvas]{canvas->filterChanged();});
            connect(mapOut,&QPushButton::clicked,canvas,[canvas]{canvas->zoomBy(-1);});
            connect(mapFit,&QPushButton::clicked,canvas,[canvas]{canvas->fitMap();});
            connect(mapIn,&QPushButton::clicked,canvas,[canvas]{canvas->zoomBy(1);});
            auto *legend=new QLabel("Green: payload · Red: recorded error · Amber: deleted data mark · Neutral: incomplete, unavailable or not loaded. Select a cell for exact status.");legend->setWordWrap(true);layout->addWidget(legend);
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
            const auto directory = result["directory_location"].toObject();
            const int directoryTrack = directory["track_index"].toInt(-1);
            const int directorySector = directory["sector_index"].toInt(-1);
            QPushButton *goToDirectory = nullptr;
            if (directoryTrack >= 0 && directoryTrack < tracks.size() && directorySector >= 0 &&
                directorySector < tracks[directoryTrack].toObject()["sector_count"].toInt()) {
                auto *bar = new QHBoxLayout;
                bar->addWidget(trackPicker, 1);
                const QLocale numbers(QLocale::English);
                auto *location = new QLabel(QString("Directory · %1/%2 · ID %3 · view byte %4")
                    .arg(directory["cylinder"].toInt()).arg(directory["head"].toInt())
                    .arg(directory["sector_id"].toInt()).arg(numbers.toString(directory["payload_offset"].toInt())));
                location->setObjectName("physicalDiskDirectoryLocation");
                location->setToolTip(QString("Decoded view: %1 prefix bytes + %2 CP/M reserved bytes. "
                                             "After sector translation the first directory sector starts at byte %3.")
                    .arg(numbers.toString(directory["prefix_bytes"].toInt()),
                         numbers.toString(directory["reserved_bytes"].toInt()),
                         numbers.toString(directory["payload_offset"].toInt())));
                bar->addWidget(location);
                goToDirectory = new QPushButton("Go to directory");
                goToDirectory->setObjectName("physicalDiskDirectory");
                goToDirectory->setToolTip("Show the first directory sector in the original capture.");
                bar->addWidget(goToDirectory);
                layout->addLayout(bar);
            } else {
                layout->addWidget(trackPicker);
            }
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
            sectors->setSelectionMode(QAbstractItemView::ExtendedSelection);
            sectors->verticalHeader()->hide();
            sectors->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
            sectors->setMinimumHeight(75); sectors->setMaximumHeight(125);
            layout->addWidget(sectors, 1);

            auto *bytesStatus=new QLabel("Select a sector to read its available bytes.");bytesStatus->setObjectName("physicalDiskByteStatus");bytesStatus->setWordWrap(true);
            auto *bytes=new PhysicalSectorBytes;bytes->setObjectName("physicalDiskBytes");bytes->setReadOnly(true);bytes->setLineWrapMode(QPlainTextEdit::NoWrap);
            connect(bytes,&QPlainTextEdit::cursorPositionChanged,dialog,[bytes]{const auto cursor=bytes->textCursor();const int column=cursor.positionInBlock();int index=-1;if(column>=10&&column<58)index=(column-10)/3;else if(column>=60&&column<76)index=column-60;
                QList<QTextEdit::ExtraSelection> selections;const auto text=cursor.block().text();if(index>=0&&text.size()>60+index&&text.mid(10+index*3,2).trimmed().size()==2){for(const auto &span:QList<QPair<int,int>>{{10+index*3,2},{60+index,1}}){QTextEdit::ExtraSelection selection;selection.cursor=QTextCursor(cursor.block());selection.cursor.setPosition(cursor.block().position()+span.first);selection.cursor.setPosition(cursor.block().position()+span.first+span.second,QTextCursor::KeepAnchor);selection.format.setBackground(bytes->palette().highlight());selection.format.setForeground(bytes->palette().highlightedText());selections.append(selection);}}bytes->setExtraSelections(selections);});
            auto *evidenceToggle=new QCheckBox("Technical evidence");evidenceToggle->setObjectName("physicalDiskEvidenceToggle");auto *evidence=new QPlainTextEdit;evidence->setObjectName("physicalDiskEvidence");evidence->setReadOnly(true);evidence->setMaximumHeight(100);evidence->hide();connect(evidenceToggle,&QCheckBox::toggled,evidence,&QWidget::setVisible);
            auto *byteControls=new QHBoxLayout;byteControls->addWidget(bytesStatus,1);
            auto *zoomOut=new QPushButton(QString::fromUtf8("−"));zoomOut->setObjectName("physicalDiskZoomOut");zoomOut->setAccessibleName("Zoom out sector bytes");zoomOut->setMaximumWidth(40);
            auto *zoomFit=new QPushButton("Fit");zoomFit->setObjectName("physicalDiskZoomFit");zoomFit->setToolTip("Fit 16 rows (256 bytes) to the available width and height");zoomFit->setMaximumWidth(55);
            auto *zoomIn=new QPushButton("+");zoomIn->setObjectName("physicalDiskZoomIn");zoomIn->setAccessibleName("Zoom in sector bytes");zoomIn->setMaximumWidth(40);
            byteControls->addWidget(zoomOut);byteControls->addWidget(zoomFit);byteControls->addWidget(zoomIn);
            connect(zoomOut,&QPushButton::clicked,bytes,[bytes]{bytes->zoomBy(1.0/1.2);});
            connect(zoomFit,&QPushButton::clicked,bytes,[bytes]{bytes->resetZoom();});
            connect(zoomIn,&QPushButton::clicked,bytes,[bytes]{bytes->zoomBy(1.2);});
            auto *zoomKeys=new ZoomShortcuts(dialog);zoomKeys->add(canvas,mapOut,mapFit,mapIn);zoomKeys->add(bytes,zoomOut,zoomFit,zoomIn);
            layout->addLayout(byteControls);layout->addWidget(bytes,2);
            QLabel *region = nullptr;
            QPushButton *inspectBlock = nullptr;
            if (mapped) {
                auto *bar = new QHBoxLayout;
                bar->addWidget(evidenceToggle);
                region = new QLabel;
                region->setObjectName("physicalSectorRegion");
                region->setWordWrap(true);
                bar->addWidget(region, 1);
                inspectBlock = new QPushButton("Inspect block…");
                inspectBlock->setObjectName("physicalInspectBlock");
                inspectBlock->setToolTip("Show the selected sector's allocation block and file references.");
                inspectBlock->setEnabled(false);
                bar->addWidget(inspectBlock);
                layout->addLayout(bar);
                connect(inspectBlock, &QPushButton::clicked, dialog, [inspectBlock, openBlock] {
                    if (openBlock) openBlock(inspectBlock->property("block").toInt(), inspectBlock->property("revision").toString());
                });
                connect(trackPicker, &QComboBox::currentIndexChanged, dialog, [region, inspectBlock] {
                    region->clear();
                    inspectBlock->setEnabled(false);
                });
            } else layout->addWidget(evidenceToggle);
            layout->addWidget(evidence);
            connect(evidenceToggle,&QCheckBox::toggled,sectors,[sectors](bool checked){sectors->setVisible(!checked);});
            auto loadTrack = [request, dialog, tracks, blockSectors, focus, trackPicker, trackStatus, sectors, embedded, map, bytes,bytesStatus,evidence](int index) {
                if (index < 0 || index >= tracks.size()) return;
                const int trackGeneration=sectors->property("trackGeneration").toInt()+1;sectors->setProperty("trackGeneration",trackGeneration);
                const auto track = tracks.at(index).toObject();
                const QJsonArray address{track["cylinder"], track["head"]};
                bytes->clear();evidence->clear();bytes->setProperty("generation",bytes->property("generation").toInt()+1);bytesStatus->setText("Reading track…");
                trackPicker->setEnabled(false);
                sectors->setRowCount(0);
                trackStatus->setText("Reading track…");
                request({{"track", address}, {"track_index", index}},
                                    [guard = QPointer<QDialog>(dialog), address, count = track["sector_count"].toInt(),
                                     trackPicker, trackStatus, sectors, blockSectors, focus, index, embedded, map, evidence, trackGeneration]
                                    (const QJsonObject &details, const QString &error) {
                    if (!guard || (!embedded && !guard->isVisible()) || sectors->property("trackGeneration").toInt()!=trackGeneration) return;
                    trackPicker->setEnabled(true);
                    const int desired = map->property("pendingSector").toInt();
                    map->setProperty("pendingSector", -1);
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
                    const QSignalBlocker selectionBlock(sectors);
                    evidence->setPlainText(QString::fromUtf8(QJsonDocument(details).toJson(QJsonDocument::Indented)));
                    sectors->setProperty("trackLoaded",index);
                    sectors->setRowCount(rows.size());
                    for (int i = 0; i < rows.size(); ++i) {
                        const auto sector = rows.at(i).toObject();
                        const QStringList columns{QString::number(i + 1), sector["id"].isNull() ? QString("—") : QString::number(sector["id"].toInt()),
                                                  sector["size"].isNull() ? QString("—") : QString::number(sector["size"].toInt()),
                                                  sector["density"].toString("Unavailable"),
                                                  sector["status"].toString("Recording status not reported")};
                        for (int column = 0; column < columns.size(); ++column)
                        {
                            auto *item = new QTableWidgetItem(columns.at(column));
                            item->setToolTip(columns.at(column)); sectors->setItem(i, column, item);
                        }
                        const auto recorded = sector["recorded_id"].toArray();
                        QString recordedLabel;
                        if (sector["missing_id"].toBool())
                            recordedLabel = "No recorded sector ID";
                        else if (recorded.size() == 3 && (recorded[0] != address[0] || recorded[1] != address[1]))
                            recordedLabel = QString("Recorded %1/%2 · sector ID %3")
                                .arg(recorded[0].toInt()).arg(recorded[1].toInt()).arg(recorded[2].toInt());
                        if (!recordedLabel.isEmpty()) {
                            sectors->item(i, 1)->setData(Qt::UserRole, recordedLabel);
                            sectors->item(i, 1)->setToolTip(recordedLabel);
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
                    if (desired >= 0 && desired < rows.size())
                        sectors->setCurrentCell(desired, 0, QItemSelectionModel::ClearAndSelect | QItemSelectionModel::Rows);
                    else if (selected.isEmpty() && !rows.isEmpty()) sectors->setCurrentCell(0, 0);
                    QTimer::singleShot(0,sectors,[sectors]{emit sectors->itemSelectionChanged();});
                });
            };
            map->setProperty("pendingSector",blockPicker ? blockSectors.first().toObject()["sector_index"].toInt() : -1);
            const auto selectObservation = [map,trackPicker,sectors,loadTrack](int row, int column) {
                if (!map->item(row, column)) return;
                map->setProperty("pendingSector", column);
                if (trackPicker->currentIndex() != row) {
                    trackPicker->setCurrentIndex(row);
                } else if (sectors->property("trackLoaded").toInt() == row && column < sectors->rowCount()) {
                    map->setProperty("pendingSector", -1);
                    sectors->setCurrentCell(column, 0, QItemSelectionModel::ClearAndSelect | QItemSelectionModel::Rows);
                } else {
                    loadTrack(row);
                }
            };
            connect(map, &QTableWidget::cellClicked, dialog, selectObservation);
            if (blockPicker) {
                connect(blockPicker, &QComboBox::activated, dialog, [=](int i) {
                    const auto target = blockSectors.at(i).toObject();
                    const int row = target["track_index"].toInt();
                    if (map->isRowHidden(row)) heads->setCurrentIndex(0);
                    selectObservation(row, target["sector_index"].toInt());
                });
                connect(map, &QTableWidget::currentCellChanged, dialog, [=](int row, int col) {
                    int selected = -1;
                    for (int i = 0; i < blockSectors.size(); ++i) {
                        const auto entry = blockSectors[i].toObject();
                        if (entry["track_index"].toInt() == row && entry["sector_index"].toInt() == col) selected = i;
                    }
                    blockPicker->setCurrentIndex(selected);
                });
            }
            if (goToDirectory) {
                connect(goToDirectory, &QPushButton::clicked, dialog, [=] {
                    if (map->isRowHidden(directoryTrack)) heads->setCurrentIndex(0);
                    selectObservation(directoryTrack, directorySector);
                });
            }
            connect(sectors,&QTableWidget::itemSelectionChanged,dialog,[request,dialog,trackPicker,tracks,sectors,bytes,bytesStatus,evidence,map,position,region,inspectBlock]{
                if (region) { region->clear(); inspectBlock->setEnabled(false); }
                const auto selected=sectors->selectionModel()->selectedRows();const int row=selected.size()==1?selected.first().row():-1,index=trackPicker->currentIndex();
                const int generation=bytes->property("generation").toInt()+1;bytes->setProperty("generation",generation);bytes->clear();
                if(row<0||index<0){bytesStatus->setText("Select one recorded observation to inspect its bytes.");return;}
                evidence->clear();
                const auto track=tracks[index].toObject();const QJsonArray address{track["cylinder"],track["head"]};
                const auto *id = sectors->item(row, 1);
                auto label = id->data(Qt::UserRole).toString();
                if (label.isEmpty()) label = "sector ID " + id->text();
                bytesStatus->setText(QString("Track %1/%2 · %3 %4 · %5 · %6")
                    .arg(track["cylinder"].toInt()).arg(track["head"].toInt()).arg(position).arg(row+1)
                    .arg(label, sectors->item(row,4)->text()));
                map->setCurrentCell(index,row);
                request({{"track",address},{"track_index",index},{"sector_index",row}},[guard=QPointer<QDialog>(dialog),bytes,bytesStatus,evidence,generation,region,inspectBlock](QJsonObject result,QString error){
                    if(!guard||bytes->property("generation").toInt()!=generation)return;
                    if(!error.isEmpty()){bytes->clear();bytesStatus->setText(error);return;}
                    evidence->setPlainText(QString::fromUtf8(QJsonDocument(result).toJson(QJsonDocument::Indented)));
                    if(!result["available"].toBool() && !result["partial"].toBool()){bytes->setPlainText("Payload unavailable. No bytes or ASCII characters have been substituted.");return;}
                    const auto fs = result["filesystem"].toObject();
                    if (region && !fs.isEmpty()) {
                        const auto kind = fs["region"].toString();
                        QString label;
                        if (kind == "prefix") label = "Retained boot prefix";
                        else if (kind == "reserved") label = "CP/M reserved space";
                        else if (kind == "tail") label = "Outside allocation space";
                        else if (kind == "directory_padding") label = "Directory padding";
                        else if (kind == "directory") label = QString("Directory slots %1–%2")
                            .arg(fs["first_slot"].toInt()).arg(fs["last_slot"].toInt());
                        else label = "Data area";
                        if (fs.contains("block")) {
                            label += QString(" · block %1 + %2 bytes").arg(fs["block"].toInt()).arg(fs["block_offset"].toInt());
                            inspectBlock->setProperty("block", fs["block"].toInt());
                            inspectBlock->setProperty("revision", result["revision"].toString());
                            inspectBlock->setEnabled(true);
                        }
                        region->setText(label + " · view byte " + QLocale(QLocale::English).toString(fs["payload_offset"].toInt()));
                    }
                    const auto data=QByteArray::fromBase64(result["data"].toString().toLatin1());QStringList lines;
                    for(int offset=0;offset<data.size();offset+=16){QString hex,ascii;for(int i=0;i<16;++i){if(offset+i<data.size()){const auto value=static_cast<unsigned char>(data[offset+i]);hex+=QString("%1 ").arg(value,2,16,QLatin1Char('0'));ascii+=value>=32&&value<=126?QChar(value):QLatin1Char('.');}else hex+="   ";}lines<<QString("%1  %2 |%3|").arg(offset,8,16,QLatin1Char('0')).arg(hex,ascii);}bytes->setPlainText(lines.join('\n'));
                    if(!result["byte_origin"].toString().isEmpty())bytesStatus->setText(bytesStatus->text()+" · "+result["byte_origin"].toString());
                });
            });
            auto *viewSector = new QPushButton("Open separate byte viewer…", dialog);
            viewSector->setObjectName("viewSectorHex");
            viewSector->setEnabled(false);
            connect(bytes,&QPlainTextEdit::textChanged,dialog,[bytes,sectors,viewSector]{viewSector->setEnabled(!bytes->toPlainText().isEmpty()&&sectors->selectionModel()->selectedRows().size()==1);});
            layout->addWidget(viewSector);
            if(!embedded||!openHex){viewSector->hide();if(openHex)connect(evidenceToggle,&QCheckBox::toggled,viewSector,&QWidget::setVisible);}
            connect(sectors, &QTableWidget::itemSelectionChanged, dialog, [sectors, viewSector] {
                viewSector->setEnabled(sectors->selectionModel()->selectedRows().size() == 1);
            });
            const auto openSector = [openHex, dialog, tracks, trackPicker, sectors, rawSlots](int row) {
                if (!openHex || row < 0 || trackPicker->currentIndex() < 0 || !sectors->item(row, 1)) return;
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
        // The owning window configures modality before the first native show.
        if(embedded){dialog->show();if(loadFirstTrack)loadFirstTrack();}
        else if(loadFirstTrack)QTimer::singleShot(0,dialog,std::move(loadFirstTrack));
    }
};
