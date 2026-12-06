// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QApplication>
#include <QAbstractSpinBox>
#include <QComboBox>
#include <QKeyEvent>
#include <QKeySequence>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QPointer>
#include <QPushButton>
#include <QTextEdit>

// Route zoom only from this view or its controls, never from sibling panes or editors.
class ZoomShortcuts final : public QObject {
public:
    static void install(QWidget *view, QPushButton *out, QPushButton *reset, QPushButton *in) {
        new ZoomShortcuts(view, out, reset, in);
    }
private:
    ZoomShortcuts(QWidget *view, QPushButton *out, QPushButton *reset, QPushButton *in)
        : QObject(view), roots{view,out,reset,in}, buttons{out,reset,in} {
        const QList<QKeySequence> keys{QKeySequence(Qt::CTRL|Qt::Key_Minus),
            QKeySequence(Qt::CTRL|Qt::Key_Equal),QKeySequence(Qt::CTRL|Qt::Key_Plus)};
        for(int n=0;n<buttons.size();++n) {
            auto *button=buttons[n].data();
            const auto description=button->toolTip().isEmpty()?button->accessibleName():button->toolTip();
            button->setToolTip(description+" ("+keys[n].toString(QKeySequence::NativeText)+")");
        }
        qApp->installEventFilter(this);
    }
    bool eventFilter(QObject *, QEvent *event) override {
        if(event->type()!=QEvent::ShortcutOverride && event->type()!=QEvent::KeyPress)return false;
        auto *key=static_cast<QKeyEvent *>(event);
        const auto modifiers=key->modifiers() & ~Qt::KeypadModifier;
        int command=-1;
        if(modifiers==Qt::ControlModifier) {
            if(key->key()==Qt::Key_Minus)command=0;
            if(key->key()==Qt::Key_Equal)command=1;
            if(key->key()==Qt::Key_Plus)command=2;
        } else if(modifiers==(Qt::ControlModifier|Qt::ShiftModifier) &&
                  (key->key()==Qt::Key_Plus || key->key()==Qt::Key_Equal))command=2;
        if(command<0 || QApplication::activePopupWidget())return false;
        auto *focus=QApplication::focusWidget();
        if(!focus)return false;
        bool belongs=false;
        for(const auto &root:roots)if(root && root->isVisible() && (root==focus || root->isAncestorOf(focus))){belongs=true;break;}
        if(!belongs)return false;
        for(auto *widget=focus;widget;widget=widget->parentWidget()) {
            if(qobject_cast<QLineEdit *>(widget) || qobject_cast<QAbstractSpinBox *>(widget))return false;
            if(auto *text=qobject_cast<QPlainTextEdit *>(widget);text && !text->isReadOnly())return false;
            if(auto *text=qobject_cast<QTextEdit *>(widget);text && !text->isReadOnly())return false;
            if(auto *combo=qobject_cast<QComboBox *>(widget);combo && combo->isEditable())return false;
        }
        event->accept();
        if(event->type()==QEvent::KeyPress && buttons[command] && buttons[command]->isEnabled())buttons[command]->click();
        return true;
    }
    QList<QPointer<QWidget>> roots;
    QList<QPointer<QPushButton>> buttons;
};
