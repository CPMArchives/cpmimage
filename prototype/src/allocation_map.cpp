// SPDX-License-Identifier: GPL-3.0-or-later
#include "allocation_map.h"
#include <QPainter>
#include <QJsonObject>
#include <QScrollBar>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QHelpEvent>
#include <QToolTip>
#include <cmath>
#include <algorithm>

AllocationMap::AllocationMap(QWidget *parent) : QAbstractScrollArea(parent) {
    setObjectName("filesystemAllocationMap");
    setAccessibleName("Whole-disk allocation map. Use arrow keys to select blocks and Enter to inspect.");
    setFocusPolicy(Qt::StrongFocus);
    setMinimumHeight(160);
    connect(horizontalScrollBar(), &QScrollBar::valueChanged, viewport(), qOverload<>(&QWidget::update));
    connect(verticalScrollBar(), &QScrollBar::valueChanged, viewport(), qOverload<>(&QWidget::update));
}
void AllocationMap::setBlocks(const QJsonArray &blocks, const QHash<int, QStringList> &newOwners) {
    states.clear();
    for (const auto &value : blocks) states.append(value.toObject()["state"].toString());
    owners = newOwners;
    highlighted.clear(); selected = -1;
    arrange();
}
void AllocationMap::highlight(const QSet<int> &blocks) { highlighted = blocks; viewport()->update(); }
void AllocationMap::selectBlock(int block) { selected = block >= 0 && block < count() ? block : -1; viewport()->update(); }
void AllocationMap::fitDisk() { zoomLevel = 0; arrange(); }
void AllocationMap::zoom(int direction) { zoomLevel = std::clamp(zoomLevel + direction, 0, 6); arrange(); }
void AllocationMap::arrange() {
    const double w = std::max(1, viewport()->width() - 8), h = std::max(1, viewport()->height() - 8);
    if (!zoomLevel) {
        columns = std::max(1, int(std::ceil(std::sqrt(std::max(1, count()) * w / h))));
        const int rows = std::max(1, (count() + columns - 1) / columns);
        cell = std::min(w / columns, h / rows);
    } else {
        cell = 24 + (zoomLevel - 1) * 12;
        columns = std::max(1, int(w / cell));
    }
    horizontalScrollBar()->setRange(0, std::max(0, int(std::ceil(columns * cell + 8)) - viewport()->width()));
    verticalScrollBar()->setRange(0, std::max(0, int(std::ceil(((count() + columns - 1) / columns) * cell + 8)) - viewport()->height()));
    verticalScrollBar()->setPageStep(viewport()->height());
    viewport()->update();
}
QRectF AllocationMap::blockRect(int block) const {
    const double gap = std::min(4.0, cell * .12);
    return QRectF(4 + (block % columns) * cell - horizontalScrollBar()->value(),
                  4 + (block / columns) * cell - verticalScrollBar()->value(), cell - gap, cell - gap);
}
QString AllocationMap::description(int block) const {
    if (block < 0 || block >= count()) return {};
    const auto state = states.at(block);
    const auto label = state == "directory" ? "Reserved for directory" : state == "allocated" ? "Allocated" : state == "free" ? "Unallocated" : "Unknown";
    QString text = QString("Block %1 · %2").arg(block).arg(label);
    if (!owners.value(block).isEmpty()) text += " · " + owners.value(block).join(", ");
    if (owners.value(block).size() > 1) text += " · Conflicting file references";
    return text;
}
void AllocationMap::paintEvent(QPaintEvent *) {
    QPainter p(viewport()); p.setRenderHint(QPainter::Antialiasing);
    p.fillRect(viewport()->rect(), palette().base());
    const int firstRow = std::max(0, (verticalScrollBar()->value() - 4) / std::max(1, int(cell)) - 1);
    const int first = zoomLevel ? firstRow * columns : 0;
    for (int i = first; i < count(); ++i) {
        const auto rect = blockRect(i);
        if (rect.top() > viewport()->height()) break;
        if (!rect.intersects(viewport()->rect())) continue;
        const auto state = states.at(i);
        QColor color(state == "directory" ? "#F4C478" : state == "allocated" ? "#8DC46E" : state == "free" ? "#263529" : "#606060");
        if (owners.value(i).size() > 1) color = QColor("#BD88C9");
        if (highlighted.contains(i)) color = QColor("#C5FF8C");
        p.setPen(Qt::NoPen); p.setBrush(color);
        p.drawRoundedRect(rect, std::min(3.0, rect.width() * .12), std::min(3.0, rect.height() * .12));
        if (highlighted.contains(i)) {
            p.setPen(QPen(QColor("#172815"), std::min(2.0, cell * .08))); p.setBrush(Qt::NoBrush);
            const double inset = std::min(2.0, rect.width() * .15);
            p.drawRect(rect.adjusted(inset, inset, -inset, -inset));
        }
        if (i == selected) {
            p.setPen(QPen(palette().text().color(), std::min(2.0, cell * .08), Qt::DashLine)); p.setBrush(Qt::NoBrush);
            const double inset = std::min(1.0, rect.width() * .1);
            p.drawRect(rect.adjusted(inset, inset, -inset, -inset));
        }
        if (cell >= 28) {
            p.setPen(color.lightness() > 130 ? QColor("#101810") : QColor("#FFFFFF"));
            p.drawText(rect, Qt::AlignCenter, QString::number(i));
        }
    }
}
void AllocationMap::resizeEvent(QResizeEvent *event) { QAbstractScrollArea::resizeEvent(event); arrange(); }
int AllocationMap::at(const QPoint &point) const {
    const int col = int((point.x() + horizontalScrollBar()->value() - 4) / cell);
    const int row = int((point.y() + verticalScrollBar()->value() - 4) / cell);
    const int index = row * columns + col;
    return col >= 0 && col < columns && row >= 0 && index < count() && blockRect(index).contains(point) ? index : -1;
}
void AllocationMap::mousePressEvent(QMouseEvent *event) {
    if (event->button() == Qt::LeftButton) {
        const int index = at(event->position().toPoint());
        if (index >= 0) { selectBlock(index); emit blockActivated(index); }
    }
    QAbstractScrollArea::mousePressEvent(event);
}
void AllocationMap::keyPressEvent(QKeyEvent *event) {
    int target = std::max(0, selected);
    switch (event->key()) {
    case Qt::Key_Left: --target; break;
    case Qt::Key_Right: ++target; break;
    case Qt::Key_Up: target -= columns; break;
    case Qt::Key_Down: target += columns; break;
    case Qt::Key_Home: target = 0; break;
    case Qt::Key_End: target = count() - 1; break;
    case Qt::Key_Return: case Qt::Key_Enter: case Qt::Key_Space: break;
    default: QAbstractScrollArea::keyPressEvent(event); return;
    }
    if (!count()) return;
    target = std::clamp(target, 0, count() - 1); selectBlock(target);
    const auto rect = blockRect(target);
    if (rect.top() < 0) verticalScrollBar()->setValue(verticalScrollBar()->value() + int(rect.top()) - 4);
    else if (rect.bottom() > viewport()->height()) verticalScrollBar()->setValue(verticalScrollBar()->value() + int(rect.bottom()) - viewport()->height() + 4);
    emit blockActivated(target); event->accept();
}
bool AllocationMap::viewportEvent(QEvent *event) {
    if (event->type() == QEvent::ToolTip) {
        auto *help = static_cast<QHelpEvent *>(event);
        const int index = at(help->pos());
        if (index >= 0) QToolTip::showText(help->globalPos(), description(index), viewport());
        else QToolTip::hideText();
        return true;
    }
    return QAbstractScrollArea::viewportEvent(event);
}
