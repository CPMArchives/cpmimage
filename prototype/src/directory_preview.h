// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QWidget>
#include <QLabel>
#include <QTableWidget>
#include <QHeaderView>
#include <QVBoxLayout>
#include <QJsonArray>
#include <QJsonObject>
#include <QPointer>
#include <QTimer>
#include <functional>
#include <utility>
#include <QVariant>
#include <QStringList>

class DirectoryPreview final : public QWidget {
public:
    using Reply=std::function<void(QJsonObject,QString)>;
    using Request=std::function<void(QJsonObject,Reply)>;
    DirectoryPreview(Request request,QJsonObject context,QWidget *parent):QWidget(parent),request(std::move(request)),context(std::move(context)) {
        setObjectName("formatDirectoryPreview");
        auto *layout=new QVBoxLayout(this);layout->setContentsMargins(0,0,0,0);
        status=new QLabel("Select a definition to preview its directory.");status->setObjectName("formatPreviewStatus");status->setTextFormat(Qt::PlainText);status->setWordWrap(true);layout->addWidget(status);
        table=new QTableWidget(0,4);table->setObjectName("formatPreviewFiles");table->setAccessibleName("Directory preview; file contents have not been verified");
        table->setHorizontalHeaderLabels({"User","Filename","Bytes","Attributes"});table->setEditTriggers(QAbstractItemView::NoEditTriggers);table->setSelectionBehavior(QAbstractItemView::SelectRows);table->horizontalHeader()->setSectionResizeMode(1,QHeaderView::Stretch);table->setMinimumHeight(120);layout->addWidget(table);
        debounce.setSingleShot(true);debounce.setInterval(100);connect(&debounce,&QTimer::timeout,this,[this]{dispatch();});
    }
    void selected(const QJsonObject &row) {
        selection=row;++generation;table->setRowCount(0);setProperty("previewFormat",QVariant());
        if(row["executable"]==QJsonValue(false)){debounce.stop();selection={};status->setText("Research entry. Review the findings in the Disk Format Editor before testing a copy.");}
        else if(row["id"].toString().isEmpty()){debounce.stop();status->setText("Select a definition to preview its directory.");}
        else{status->setText("Reading directory only… Apply runs the normal image checks.");debounce.start();}
        if(changed)changed();
    }
    bool pending() const {return inFlight || debounce.isActive();}
    std::function<void()> changed;
private:
    void dispatch() {
        if(inFlight || selection["id"].toString().isEmpty())return;
        inFlight=true;if(changed)changed();
        const auto issued=generation;auto fields=context;fields["op"]="directory_preview";fields["format"]=selection["id"];
        if(selection.contains("definition_sha256"))fields["definition_sha256"]=selection["definition_sha256"];
        const QPointer<DirectoryPreview> guard(this);
        request(fields,[guard,issued](QJsonObject result,QString error) {
            if(!guard)return;
            auto *pane=guard.data();pane->inFlight=false;
            if(issued!=pane->generation){if(!pane->selection["id"].toString().isEmpty())pane->debounce.start(0);if(pane->changed)pane->changed();return;}
            if(!error.isEmpty())pane->status->setText("Directory preview unavailable: "+error+"\nThe current image and interpretation are unchanged.");
            else {
                pane->setProperty("previewFormat",result["format"].toString());
                const auto entries=result["entries"].toArray();pane->table->setRowCount(entries.size());
                for(int row=0;row<entries.size();++row){const auto entry=entries[row].toObject();const auto name=entry["name"].toString();
                    QStringList attributes;const int flags=entry["attr"].toInt();
                    for(const auto &flag:QList<QPair<int,QString>>{{0x100,"Read-only"},{0x200,"System"},{0x400,"Archive"},{1,"F1"},{2,"F2"},{4,"F3"},{8,"F4"}})if(flags&flag.first)attributes<<flag.second;
                    const QStringList values{QString::number(name.left(2).toInt()),name.mid(2),QString::number(entry["size"].toInteger()),attributes.isEmpty()?QString::fromUtf8("—"):attributes.join(", ")};
                    for(int column=0;column<values.size();++column)pane->table->setItem(row,column,new QTableWidgetItem(values[column]));}
                pane->status->setText(QString("%1 · %2 files · directory only; file contents are not verified.\n%3").arg(result["scope"].toString()).arg(entries.size()).arg(result["compatibility"].toObject()["reason"].toString()));
            }
            if(pane->changed)pane->changed();
        });
    }
    Request request;QJsonObject context,selection;QTimer debounce;QLabel *status;QTableWidget *table;
    quint64 generation=0;bool inFlight=false;
};
