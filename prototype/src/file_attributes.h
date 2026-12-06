// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDialog>
#include <QCheckBox>
#include <QDialogButtonBox>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QVBoxLayout>
#include <QToolButton>

class FileAttributesDialog : public QDialog {
public:
    FileAttributesDialog(const QJsonArray &entries,QWidget *parent):QDialog(parent) {
        setObjectName("fileAttributesDialog");
        setWindowTitle(entries.size()==1 ? "Attributes — "+entries.first().toObject()["name"].toString().mid(2)
                                         : QString("Attributes — %1 files").arg(entries.size()));
        auto *layout=new QVBoxLayout(this);
        // Let the layout resize the dialog in both directions as Advanced is
        // shown/hidden, rather than retaining an expanded user-resizable shell.
        layout->setSizeConstraint(QLayout::SetFixedSize);
        auto *help=new QLabel("Only changed attributes are applied. Mixed values and other recorded bits are preserved unless explicitly changed.");
        help->setWordWrap(true);layout->addWidget(help);
        auto *advanced=new QWidget;auto *advancedLayout=new QVBoxLayout(advanced);advancedLayout->setContentsMargins(12,0,0,0);
        const QList<QPair<int,QString>> fields{{256,"Read-only"},{512,"System"},{1024,"Archive"},
                                              {1,"F1 — user-defined"},{2,"F2 — user-defined"},{4,"F3 — user-defined"},{8,"F4 — user-defined"}};
        for(const auto &field:fields) {
            int set=0;for(const auto &value:entries)if(value.toObject()["attr"].toInt()&field.first)++set;
            const auto initial=set==0?Qt::Unchecked:set==entries.size()?Qt::Checked:Qt::PartiallyChecked;
            auto *check=new QCheckBox(field.second);check->setObjectName(QString("fileAttribute%1").arg(field.first));
            check->setTristate(initial==Qt::PartiallyChecked);check->setCheckState(initial);
            checks.append({field.first,check,initial});
            (field.first>=256?layout:advancedLayout)->addWidget(check);
        }
        auto *toggle=new QToolButton;toggle->setText("Advanced attributes");
        toggle->setObjectName("advancedAttributesToggle");toggle->setAutoRaise(true);
        toggle->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);toggle->setArrowType(Qt::RightArrow);
        toggle->setAccessibleName("Advanced attributes");layout->addWidget(toggle,0,Qt::AlignLeft);
        toggle->setAccessibleDescription("Expand advanced attributes");
        connect(toggle,&QToolButton::clicked,this,[toggle,advanced]{
            const bool expanded=!advanced->isVisible();advanced->setVisible(expanded);
            toggle->setArrowType(expanded?Qt::DownArrow:Qt::RightArrow);
            toggle->setAccessibleDescription(expanded?"Collapse advanced attributes":"Expand advanced attributes");
        });
        auto *meaning=new QLabel("F1–F4 meanings depend on the operating system and utilities. F5–F8 are not offered as ordinary file attributes.");
        meaning->setWordWrap(true);advancedLayout->addWidget(meaning);
        int other=0,metadata=0;bool available=true;
        for(const auto &value:entries){const auto entry=value.toObject();available&=entry.contains("recorded_name_bits");other|=entry["recorded_name_bits"].toInt()&0xf0;metadata|=entry["attr"].toInt()&~0x70f;}
        auto *recorded=new QLabel(available ? QString("Other name bits recorded on one or more extents: 0x%1 (preserved; read-only)").arg(other,2,16,QLatin1Char('0'))
                                           : "Additional recorded name-bit details are unavailable from this helper. Unedited bits are preserved.");
        if(metadata)recorded->setText(recorded->text()+QString("\nOther attribute metadata: 0x%1 (preserved; read-only)").arg(metadata,0,16));
        recorded->setWordWrap(true);recorded->setObjectName("otherRecordedAttributes");advancedLayout->addWidget(recorded);
        advanced->hide();layout->addWidget(advanced);
        auto *buttons=new QDialogButtonBox(QDialogButtonBox::Ok|QDialogButtonBox::Cancel);layout->addWidget(buttons);
        connect(buttons,&QDialogButtonBox::accepted,this,&QDialog::accept);connect(buttons,&QDialogButtonBox::rejected,this,&QDialog::reject);
    }
    int changeMask() const {int result=0;for(const auto &field:checks)if(field.check->checkState()!=field.initial && field.check->checkState()!=Qt::PartiallyChecked)result|=field.bit;return result;}
    int changedValues() const {int result=0;for(const auto &field:checks)if(field.check->checkState()==Qt::Checked)result|=field.bit;return result&changeMask();}
private:
    struct Field {int bit;QCheckBox *check;Qt::CheckState initial;};
    QList<Field> checks;
};
