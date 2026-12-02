// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QAbstractScrollArea>
#include <QJsonArray>
#include <QSet>
#include <QHash>

class AllocationMap : public QAbstractScrollArea {
    Q_OBJECT
public:
    explicit AllocationMap(QWidget *parent = nullptr);
    void setBlocks(const QJsonArray &blocks, const QHash<int, QStringList> &owners);
    void highlight(const QSet<int> &blocks);
    void selectBlock(int block);
    void fitDisk();
    void zoom(int direction);
    int count() const { return states.size(); }
    QSet<int> highlightedBlocks() const { return highlighted; }
    int selectedBlock() const { return selected; }
    bool fitsDisk() const { return zoomLevel == 0; }
    QRectF blockRect(int block) const;
    QString description(int block) const;
signals:
    void blockActivated(int block);
protected:
    void paintEvent(QPaintEvent *) override;
    void resizeEvent(QResizeEvent *) override;
    void mousePressEvent(QMouseEvent *) override;
    void keyPressEvent(QKeyEvent *) override;
    bool viewportEvent(QEvent *) override;
private:
    void arrange();
    int at(const QPoint &point) const;
    QStringList states;
    QHash<int, QStringList> owners;
    QSet<int> highlighted;
    int selected = -1, columns = 1, zoomLevel = 0;
    double cell = 1;
};
