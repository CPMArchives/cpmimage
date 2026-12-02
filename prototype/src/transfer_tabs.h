// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QTabWidget>
#include <QTabBar>
#include <QApplication>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QPointer>
#include <QLabel>
#include <functional>

// Keep the gesture within this process. No widget pointers or sessions cross a MIME boundary.
class TransferTabBar : public QTabBar {
public:
    explicit TransferTabBar(QTabWidget *tabs) : QTabBar(tabs), tabs(tabs) { setObjectName("workspaceTabBar"); }
    ~TransferTabBar() override { stopGesture(); }
    std::function<void(QWidget *, QPoint)> drop;
    std::function<void()> finished;
    static bool dragging() { return !activeSource.isNull(); }
protected:
    bool eventFilter(QObject *object, QEvent *event) override {
        if (tearing && event->type() == QEvent::KeyPress && static_cast<QKeyEvent *>(event)->key() == Qt::Key_Escape) {
            stopGesture(); return true;
        }
        if (tearing && event->type() == QEvent::ApplicationDeactivate) stopGesture();
        return QTabBar::eventFilter(object, event);
    }
    void mousePressEvent(QMouseEvent *event) override {
        if (event->button() == Qt::LeftButton) {
            stopGesture();
            pressed = event->position().toPoint();
            pressedPage = tabs->widget(tabAt(pressed));
        }
        QTabBar::mousePressEvent(event);
    }
    void mouseReleaseEvent(QMouseEvent *event) override {
        if (!tearing || event->button() != Qt::LeftButton) {
            pressedPage.clear(); QTabBar::mouseReleaseEvent(event); return;
        }
        const QPointer<QWidget> page = pressedPage;
        const auto position = event->globalPosition().toPoint();
        stopGesture();
        if (page && drop) drop(page, position);
        if (finished) finished();
        event->accept();
    }
    void mouseMoveEvent(QMouseEvent *event) override {
        if (tearing) {
            if (!(event->buttons() & Qt::LeftButton)) { stopGesture(); return; }
            ghost->move(event->globalPosition().toPoint() + QPoint(12, 12));
            event->accept(); return;
        }
        if (!pressedPage || !(event->buttons() & Qt::LeftButton) ||
            rect().adjusted(-16, -16, 16, 16).contains(event->position().toPoint()) ||
            (event->position().toPoint() - pressed).manhattanLength() < QApplication::startDragDistance()) {
            QTabBar::mouseMoveEvent(event); return;
        }
        const auto preview = grab(tabRect(tabs->indexOf(pressedPage)));
        // Finish local reordering before taking ownership of the cross-window gesture.
        QMouseEvent release(QEvent::MouseButtonRelease, event->position(), event->globalPosition(),
                            Qt::LeftButton, Qt::NoButton, event->modifiers());
        QTabBar::mouseReleaseEvent(&release);
        tearing = true; activeSource = this;
        qApp->installEventFilter(this);
        ghost = new QLabel(nullptr, Qt::ToolTip | Qt::FramelessWindowHint | Qt::WindowTransparentForInput);
        ghost->setAttribute(Qt::WA_TransparentForMouseEvents);
        ghost->setAttribute(Qt::WA_ShowWithoutActivating);
        ghost->setPixmap(preview); ghost->adjustSize();
        ghost->move(event->globalPosition().toPoint() + QPoint(12, 12)); ghost->show();
        grabMouse(Qt::ClosedHandCursor);
        event->accept();
    }
private:
    void stopGesture() {
        if (tearing) {
            qApp->removeEventFilter(this);
            if (QWidget::mouseGrabber() == this) releaseMouse();
        }
        delete ghost; ghost = nullptr;
        tearing = false; pressedPage.clear();
        if (activeSource == this) activeSource.clear();
    }
    QTabWidget *tabs;
    QPoint pressed;
    QPointer<QWidget> pressedPage;
    QLabel *ghost = nullptr;
    bool tearing = false;
    inline static QPointer<QObject> activeSource;
};

class TransferTabs : public QTabWidget {
public:
    TransferTabs() { setTabBar(new TransferTabBar(this)); }
    TransferTabBar *transferBar() const { return static_cast<TransferTabBar *>(tabBar()); }
};
