// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QApplication>
#include <QComboBox>
#include <QKeyEvent>
#include <QLineEdit>
#include <QMainWindow>
#include <QMenuBar>
#include <QMenu>
#include <QMap>
#include <QSet>
#include <QPlainTextEdit>
#include <QTextEdit>
#include <QTimer>
#include "macos_menu.h"

inline QString menuActionName(const QAction *action) {
    const auto name=action->property("menuAccessTitle").toString();
    return name.isEmpty() ? action->text() : name;
}

inline QString menuAccessName(const QMenu *menu) {
    const auto name = menu->property("menuAccessName").toString();
    return name.isEmpty() ? QString(menu->title()).remove('&') : name;
}

inline void configureMenuCommands(QMenu *menu,const QString &name) {
    QSet<QChar> used;
    const QMap<QString,QChar> fileKeys{{"Open Image…",'O'},{"New Image…",'N'},
        {"Recent Images",'R'},{"Pinned Images",'P'},{"Format Image…",'F'},
        {"Save",'S'},{"Convert to Editable Image…",'C'},{"Save As…",'A'},
        {"Discard unsaved changes…",'D'},{"Export…",'X'},{"Image information…",'I'},
        {"Load diskdefs catalogue…",'L'},{"Use bundled diskdefs",'U'},
        {"Disk Format Editor…",'E'},{"Pin Current Image",'T'},{"Unpin Current Image",'T'}};
    const QMap<QString,QChar> editKeys{{"Copy Files",'C'},{"Cut Files",'X'},{"Paste Files",'V'},
        {"Rename…",'R'},{"Import files…",'I'},{"Export files…",'E'},{"Delete…",'D'},{"Move to user area…",'U'},
        {"Attributes…",'A'},{"System Tracks",'S'},{"Edit IMD comment…",'M'}};
    const QMap<QString,QChar> systemKeys{{"Export system tracks…",'E'},{"Replace system tracks…",'R'},{"View Reserved System Tracks…",'V'}};
    const QMap<QString,QChar> viewKeys{{"View File…",'V'},{"Toolbar",'O'},
        {"Workbench Toolbar",'B'},{"Show All User Areas",'U'},{"New Tab",'T'},
        {"Close Tab",'W'},{"Move Tab to New Window",'M'},{"Full Screen",'F'}};
    const QMap<QString,QChar> workbenchKeys{{"Disk Analysis…",'D'},{"Physical Disk Inspector…",'P'},
        {"Filesystem Structure Inspector…",'F'},{"Compare Images…",'C'},
        {"Filesystem Check…",'K'},{"Investigate Unknown Format…",'I'},{"Compare Physical Captures…",'O'},{"Command Console…",'M'}};
    const QMap<QString,QChar> settingsKeys{{"Filename translations…",'F'},{"Keep automatic save backups",'K'},
        {"Save disk definitions beside images",'S'},{"Show routine disk-definition save warnings",'H'},
        {"Convert single-file exports to text",'O'},{"Format favorites…",'M'}};
    const QMap<QString,QChar> helpKeys{{"About CP/M Image Workbench",'A'},{"CP/M Image Workbench Help",'H'},{"Online Help",'O'},{"License notices…",'L'}};
    const auto explicitKeys=name=="File" ? fileKeys : name=="Edit" ? editKeys : name=="System Tracks" ? systemKeys : name=="View" ? viewKeys : name=="Workbench" ? workbenchKeys : name=="Settings" ? settingsKeys : name=="Help" ? helpKeys : QMap<QString,QChar>{};
    // Reserve explicit keys before choosing any remaining access keys.
    for(auto *entry:menu->actions())if(explicitKeys.contains(menuActionName(entry)))used.insert(explicitKeys[menuActionName(entry)]);
    for(auto *entry:menu->actions()) {
        if(entry->isSeparator())continue;
        const auto title=menuActionName(entry);
        QChar key=explicitKeys.value(title);
        if(key.isNull())for(const auto letter:title.toUpper())if(letter.isLetterOrNumber() && !used.contains(letter)){key=letter;break;}
        if(key.isNull())continue;
        used.insert(key);entry->setProperty("menuAccessTitle",title);entry->setProperty("menuAccessKey",QString(key));
#ifdef Q_OS_MACOS
        registerMacMenuCommand(name.toUtf8().constData(),title.toUtf8().constData(),key.toLatin1());
#else
        QString label;bool marked=false;
        for(const auto character:title) {
            if(!marked && character.toUpper()==key){label+='&';marked=true;}
            label+=character=='&' ? QString("&&") : QString(character);
        }
        if(!marked)label+=" (&"+QString(key)+")";
        entry->setText(label);
#endif
        if(auto *sub=entry->menu();sub && title=="System Tracks") {
            sub->setProperty("menuAccessName",title);configureMenuCommands(sub,title);
        }
    }
}

class MenuAccess : public QObject {
public:
    explicit MenuAccess(QMenuBar *bar) : QObject(bar), bar(bar) {
        qApp->installEventFilter(this);
        refresh();
    }
    void refresh() {
        for (auto *action : bar->actions()) {
            auto *menu = action->menu();
            if (!menu) continue;
            const auto name = menuAccessName(menu);
            if (!QStringList{"File","Edit","View","Workbench","Settings","Help"}.contains(name)) continue;
            menu->setProperty("menuAccessName",name);
#ifdef Q_OS_MACOS
            menu->setTitle(name);
#else
            menu->setTitle("&" + name);
#endif
            action->setToolTip(QString("%1+%2 opens %3").arg(
#ifdef Q_OS_MACOS
                "Option",
#else
                "Alt",
#endif
                name.left(1),name));
            configureMenuCommands(menu,name);
        }
    }
    static bool textEntryHasFocus() {
        for (auto *widget=QApplication::focusWidget();widget;widget=widget->parentWidget()) {
            if (auto *edit=qobject_cast<QLineEdit *>(widget);edit && !edit->isReadOnly()) return true;
            if (auto *edit=qobject_cast<QTextEdit *>(widget);edit && !edit->isReadOnly()) return true;
            if (auto *edit=qobject_cast<QPlainTextEdit *>(widget);edit && !edit->isReadOnly()) return true;
            if (auto *combo=qobject_cast<QComboBox *>(widget);combo && combo->isEditable()) return true;
            if (widget->testAttribute(Qt::WA_InputMethodEnabled)) return true;
        }
        return false;
    }
protected:
    bool eventFilter(QObject *, QEvent *event) override {
        if(event->type()==QEvent::KeyPress) {
            auto *key=static_cast<QKeyEvent *>(event);
            auto *popup=qobject_cast<QMenu *>(QApplication::activePopupWidget());
            if(popup && popup->property("menuAccessName").isValid() &&
               (key->modifiers()==Qt::NoModifier || key->modifiers()==Qt::ShiftModifier)) {
                for(auto *action:popup->actions())if(action->property("menuAccessKey").toString()==QString(QChar(key->key())) && action->isEnabled() && action->isVisible()) {
                    if(auto *submenu=action->menu()) {
                        popup->setActiveAction(action);
                        submenu->popup(popup->mapToGlobal(popup->actionGeometry(action).topRight()));
                    } else {
                        for(auto *closing=popup;closing;closing=qobject_cast<QMenu *>(closing->parentWidget()))closing->close();
                        action->trigger();
                    }
                    return true;
                }
            }
        }
#ifdef Q_OS_MACOS
        if (event->type()==QEvent::ApplicationDeactivate || event->type()==QEvent::WindowDeactivate) {
            indicators(false);return false;
        }
        if (event->type()==QEvent::KeyRelease) {
            auto *key=static_cast<QKeyEvent *>(event);
            if (key->key()==Qt::Key_Alt) indicators(false);
        }
        if (QApplication::activeWindow()!=bar->window() || QApplication::activeModalWidget() ||
            (!bar->isVisible() && !bar->isNativeMenuBar())) return false;
        if (event->type()!=QEvent::KeyPress && event->type()!=QEvent::ShortcutOverride) return false;
        auto *key=static_cast<QKeyEvent *>(event);
        if (event->type()==QEvent::KeyPress && key->key()==Qt::Key_Alt) indicators(!textEntryHasFocus());
        // Option is a character/dead-key modifier on macOS. Never claim it
        // from text controls, input methods, modal dialogs, or AltGr chords.
        if (key->modifiers()!=Qt::AltModifier || textEntryHasFocus()) return false;
        for (auto *action:bar->actions()) {
            auto *menu=action->menu();if(!menu)continue;
            const auto name=menu->property("menuAccessName").toString();
            if (name.isEmpty() || key->key()!=name.front().unicode() || !action->isEnabled()) continue;
            key->accept();
            if (event->type()==QEvent::KeyPress && !key->isAutoRepeat()) {
                if(bar->isNativeMenuBar()) {
                    // Never attach a QWidget popup to a hidden native menu bar:
                    // Qt's sibling-arrow navigation assumes QWidget geometry.
                    const QByteArray title=name.toUtf8();
                    QTimer::singleShot(0,bar,[title]{openMacMenu(title.constData());});
                } else {
                    bar->setActiveAction(action);
                    menu->popup(bar->mapToGlobal(bar->actionGeometry(action).bottomLeft()));
                    menu->setActiveAction(nullptr);
                }
            }
            return true;
        }
#else
        Q_UNUSED(event);
#endif
        return false;
    }
private:
    void indicators(bool show) {
#ifdef Q_OS_MACOS
        for(auto *action:bar->actions())if(auto *menu=action->menu()) {
            const auto name=menu->property("menuAccessName").toString();
            if(!name.isEmpty()) {
                action->setProperty("menuAccessIndicatorActive",show);
            }
        }
#else
        Q_UNUSED(show);
#endif
    }
    QMenuBar *bar;
};

inline void configureMenuAccess(QMenuBar *bar) {
    for(auto *child:bar->children())if(auto *access=dynamic_cast<MenuAccess *>(child)) {access->refresh();return;}
    new MenuAccess(bar);
}
