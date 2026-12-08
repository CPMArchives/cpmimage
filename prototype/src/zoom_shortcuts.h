// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QApplication>
#include <QKeyEvent>
#include <QKeySequence>
#include <QPointer>
#include <QPushButton>
#include <QWidget>

// Route the shared bindings to the focused zoomable pane, retaining that pane
// when focus moves to its controls. Hidden page controls never receive zoom.
class ZoomShortcuts : public QObject {
public:
    explicit ZoomShortcuts(QWidget *scope,QObject *owner=nullptr):QObject(owner?owner:scope),scope(scope){qApp->installEventFilter(this);}
    void add(QWidget *pane,QPushButton *out,QPushButton *reset,QPushButton *in){
        targets.append({pane,out,reset,in});
        for(const auto &entry:QList<QPair<QPushButton *,QString>>{{out,"Ctrl+-"},{reset,"Ctrl+0"},{in,"Ctrl++"}}){
            const auto key=QKeySequence(entry.second).toString(QKeySequence::NativeText);
            entry.first->setToolTip(entry.first->toolTip().isEmpty()?key:entry.first->toolTip()+" ("+key+")");
        }
    }
protected:
    bool eventFilter(QObject *object,QEvent *event) override {
        auto *widget=qobject_cast<QWidget *>(object);
        if(!widget || !(widget==scope || scope->isAncestorOf(widget)))return false;
        if(event->type()==QEvent::FocusIn){
            for(int i=0;i<targets.size();++i)if(contains(targets[i],widget))active=i;
            return false;
        }
        if(event->type()!=QEvent::ShortcutOverride && event->type()!=QEvent::KeyPress)return false;
        auto *key=static_cast<QKeyEvent *>(event);
        const auto mods=key->modifiers() & ~Qt::KeypadModifier;
        if(!(mods & Qt::ControlModifier) || (mods & (Qt::AltModifier|Qt::MetaModifier)))return false;
        int action=-1;
        if(key->key()==Qt::Key_Plus || key->key()==Qt::Key_Equal)action=2;
        else if(key->key()==Qt::Key_Minus && !(mods & Qt::ShiftModifier))action=0;
        else if(key->key()==Qt::Key_0 && !(mods & Qt::ShiftModifier))action=1;
        if(action<0)return false;
        int selected=-1;
        for(int i=0;i<targets.size();++i)if(available(targets[i])){
            if(selected<0 || i==active)selected=i;
            if(contains(targets[i],QApplication::focusWidget())){selected=i;break;}
        }
        if(selected<0)return false;
        if(event->type()==QEvent::KeyPress){active=selected;auto &target=targets[selected];(action==0?target.out:action==1?target.reset:target.in)->click();}
        event->accept();return true;
    }
private:
    struct Target {QPointer<QWidget> pane;QPointer<QPushButton> out,reset,in;};
    static bool contains(const Target &t,QWidget *w){return w && t.pane && (w==t.pane || t.pane->isAncestorOf(w) || w==t.out || w==t.reset || w==t.in);}
    static bool available(const Target &t){return t.pane && t.pane->isVisible() && t.out && t.reset && t.in && t.reset->isVisible();}
    QWidget *scope;QList<Target> targets;int active=0;
};
