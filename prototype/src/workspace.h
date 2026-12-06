// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "window.h"
#include "menu_access.h"
#include "build_info.h"
#include "image_comparison.h"
#include "disk_format_editor.h"
#include <QMessageBox>
#include <QPushButton>
#include <QPointer>
#include "runtime_paths.h"
#include <QTabWidget>
#include "transfer_tabs.h"
#include <QScreen>
#include <QTabBar>
#include <QColor>
#include <QToolButton>
#include <QMenuBar>
#include <QMenu>
#include <QCloseEvent>
#include <QDragEnterEvent>
#include <QMimeData>
#include <QFileInfo>
#include <QSettings>
#include <QScopedValueRollback>
#include <QSignalBlocker>
#include <QWindowStateChangeEvent>
#include <utility>
#include <memory>

class Workspace : public QMainWindow {
public:
    explicit Workspace(RuntimePaths paths, const QString &settingsFile = {})
        : runtime(std::move(paths)),
          settingsFileOverride(settingsFile),
          settings(settingsFile.isEmpty() ? std::make_unique<QSettings>("CPMArchives", "cpmimage")
                                          : std::make_unique<QSettings>(settingsFile, QSettings::IniFormat)) {
        setCentralWidget(tabs);
        setAcceptDrops(true);
        tabs->setTabsClosable(true);
        tabs->setMovable(true);
        tabs->setObjectName("workspaceTabs");
        auto *bar = tabs->transferBar();
        bar->drop = [this](QWidget *page, QPoint position) {
            auto *under = QApplication::widgetAt(position);
            auto *target = ownerOf(under);
            if (target) {
                auto *targetBar = target->tabs->tabBar();
                const QPoint local = targetBar->mapFromGlobal(position);
                const bool onBar = targetBar->rect().contains(local);
                if (target != this || onBar) {
                    int index = onBar ? targetBar->tabAt(local) : -1;
                    if (index >= 0 && local.x() > targetBar->tabRect(index).center().x()) ++index;
                    moveSessionTo(static_cast<Window *>(page), *target, index);
                    return;
                }
            }
            detachSession(static_cast<Window *>(page), position);
        };
        bar->finished = [this] { closeIfEmpty(); };
#ifdef Q_OS_MACOS
        auto palette = tabs->tabBar()->palette();
        const auto base = palette.color(QPalette::Button);
        const auto ink = palette.color(QPalette::ButtonText);
        const QColor selected((base.red() * 4 + ink.red()) / 5,
                              (base.green() * 4 + ink.green()) / 5,
                              (base.blue() * 4 + ink.blue()) / 5);
        palette.setColor(QPalette::Highlight, selected);
        palette.setColor(QPalette::HighlightedText, ink);
        tabs->tabBar()->setPalette(palette);
        tabs->tabBar()->setStyleSheet(
            "QTabBar::tab { padding: 4px 9px; background: palette(button); color: palette(button-text); }"
            "QTabBar::tab:selected { background: palette(highlight); color: palette(highlighted-text); }");
#endif

        compareAction = new QAction("Compare Images…", this);
        compareAction->setObjectName("compareImagesAction");
        compareAction->setEnabled(false);
        connect(compareAction, &QAction::triggered, this, [this] { compareImages(); });
        newTabAction = new QAction("New Tab", this);
        auto *create = newTabAction;
        create->setShortcut(QKeySequence(Qt::CTRL | Qt::Key_T));
        connect(create, &QAction::triggered, this, [this] { addSession(); });
        auto *newTab = new QToolButton(tabs);
        newTab->setText("+");
        auto newTabFont = newTab->font();
        newTabFont.setPixelSize(22);
        newTab->setFont(newTabFont);
        newTab->setMinimumSize(30, 26);
        newTab->setToolTip("New Tab");
        newTab->setAccessibleName("New Tab");
        newTab->setAutoRaise(true);
        tabs->setCornerWidget(newTab, Qt::TopRightCorner);
        connect(newTab, &QToolButton::clicked, create, &QAction::trigger);
        closeTabAction = new QAction("Close Tab", this);
        auto *closeTab = closeTabAction;
        closeTab->setShortcut(QKeySequence::Close);
        connect(closeTab, &QAction::triggered, this, [this] {
            if (auto *page = tabs->currentWidget()) page->close();
        });
        detachTabAction = new QAction("Move Tab to New Window", this);
        detachTabAction->setObjectName("detachTabAction");
        connect(detachTabAction, &QAction::triggered, this, [this] {
            if (auto *page = qobject_cast<Window *>(tabs->currentWidget())) detachSession(page, pos() + QPoint(50, 50));
        });
        fullScreenAction=new QAction("Full Screen",this);
        fullScreenAction->setObjectName("fullScreenAction");fullScreenAction->setCheckable(true);
        connect(fullScreenAction,&QAction::toggled,this,[this](bool full) {
            if(full)showFullScreen();else if(fullScreenWasMaximized)showMaximized();else showNormal();
        });
        auto *recent = new QMenu("Recent Images", this);
        auto *pinned = new QMenu("Pinned Images", this);
        recentImages = recent;
        pinnedImages = pinned;
        connect(recent, &QMenu::aboutToShow, this, [this, recent] { populateImages(recent, "recentImages"); });
        connect(pinned, &QMenu::aboutToShow, this, [this, pinned] { populateImages(pinned, "pinnedImages"); });
        pinAction = new QAction("Pin Current Image", this);
        connect(pinAction, &QAction::triggered, this, [this] {
            const auto path = tabs->currentWidget()->property("imagePath").toString();
            auto paths = settings->value("pinnedImages").toStringList();
            if (!paths.removeAll(path)) paths.prepend(path);
            settings->setValue("pinnedImages", paths);
            updatePin();
        });
        connect(tabs, &QTabWidget::currentChanged, this, [this] { updateMenus(); });
        connect(tabs, &QTabWidget::tabCloseRequested, this, [this](int index) {
            tabs->widget(index)->close();
        });
        resize(620, 640);
        setWindowTitle(workbenchWindowTitle());
    }

    ~Workspace() override {
        disconnect(tabs, nullptr, this, nullptr);
        for (auto *action : menuBar()->actions()) menuBar()->removeAction(action);
        for (auto *page : tabs->findChildren<Window *>())
            disconnect(page, nullptr, this, nullptr);
        delete takeCentralWidget();
    }

    Window &addSession() {
        auto *page = new Window(runtime.root, runtime.python, runtime.helper, 30000, 2000, runtime.notices);
        page->workspaceManaged = true;
        page->menuBar()->setNativeMenuBar(false);
        page->menuBar()->hide();
        page->findChild<QWidget *>("imageName")->hide();
        adoptSession(page);
        if (!catalogue.isEmpty()) page->setCataloguePath(catalogue);
        return *page;
    }
    // Transfer the actual session widget: its broker, private image and ownership stay alive.
    bool moveSessionTo(Window *page, Workspace &target, int index = -1) {
        const int oldIndex = tabs->indexOf(page);
        if (oldIndex < 0 || closingWorkspace || target.closingWorkspace) return false;
        if (&target == this) {
            const int destination = index < 0 ? tabs->count() - 1 : std::clamp(index > oldIndex ? index - 1 : index, 0, tabs->count() - 1);
            tabs->tabBar()->moveTab(oldIndex, destination); tabs->setCurrentWidget(page); return true;
        }
        struct DialogState { QPointer<QDialog> dialog; QRect geometry; };
        QList<DialogState> dialogs;
        for (auto *dialog : page->findChildren<QDialog *>())
            if (dialog->isVisible()) dialogs.append({dialog, dialog->geometry()});
        releaseSession(page);
        target.adoptSession(page, index);
        page->show();
        for (const auto &state : dialogs) if (state.dialog) {
            state.dialog->setGeometry(state.geometry); state.dialog->show();
        }
        target.show(); target.raise(); target.activateWindow();
        if (!TransferTabBar::dragging()) QTimer::singleShot(0, this, [this] { closeIfEmpty(); });
        return true;
    }

    Workspace *detachSession(Window *page, QPoint position) {
        if (tabs->indexOf(page) < 0 || closingWorkspace) return nullptr;
        auto *target = new Workspace(runtime, settingsFileOverride);
        target->setAttribute(Qt::WA_DeleteOnClose);
        target->catalogue = catalogue;
        target->resize(size());
        if (auto *screen = QGuiApplication::screenAt(position)) {
            const QRect bounds = screen->availableGeometry();
            position.setX(std::clamp(position.x() - 40, bounds.left(), std::max(bounds.left(), bounds.right() - target->width())));
            position.setY(std::clamp(position.y() - 15, bounds.top(), std::max(bounds.top(), bounds.bottom() - target->height())));
        }
        target->move(position); target->show();
        if (!moveSessionTo(page, *target)) { target->close(); return nullptr; }
        return target;
    }

    QString catalogue;

protected:
    void changeEvent(QEvent *event) override {
        QMainWindow::changeEvent(event);
        if(event->type()==QEvent::WindowStateChange && fullScreenAction) {
            const auto old=static_cast<QWindowStateChangeEvent *>(event)->oldState();
            if(isFullScreen() && !(old & Qt::WindowFullScreen))fullScreenWasMaximized=old & Qt::WindowMaximized;
            QSignalBlocker block(fullScreenAction);fullScreenAction->setChecked(isFullScreen());
        }
    }
    void dragEnterEvent(QDragEnterEvent *event) override {
        if (event->mimeData()->hasUrls()) event->acceptProposedAction();
    }
    void dropEvent(QDropEvent *event) override {
        // Window-wide and tab-strip drops use the same import/image routing as
        // file-list drops. In particular, exported CP/M files are not images.
        const auto position = event->position().toPoint();
        const int index = tabs->tabBar()->tabAt(tabs->tabBar()->mapFrom(this, position));
        if (index >= 0) tabs->setCurrentIndex(index);
        if (auto *page = static_cast<Window *>(tabs->currentWidget())) {
            if (page->routeFileDrop(event)) return;
        }
        event->ignore();
    }
    void closeEvent(QCloseEvent *event) override {
        if (!canCloseWithWorkbenchDraft(this)) { event->ignore(); return; }
        QScopedValueRollback<bool> closing(closingWorkspace, true);
        while (tabs->count()) {
            auto *page = static_cast<Window *>(tabs->currentWidget());
            if (!page->closeSession([this] { close(); })) { event->ignore(); return; }
        }
        event->accept();
    }

private:
    static Workspace *ownerOf(QWidget *widget) {
        for (auto *current = widget; current; current = current->parentWidget())
            if (auto *owner = dynamic_cast<Workspace *>(current)) return owner;
        return nullptr;
    }

    void closeIfEmpty() {
        if (!tabs->count() && isVisible() && !TransferTabBar::dragging()) close();
    }

    void releaseSession(Window *page) {
        disconnect(page, nullptr, this, nullptr);
        for (auto *action : page->menuBar()->actions()) {
            auto *menu = action->menu(); if (!menu) continue;
            for (auto *owned : {static_cast<QAction *>(recentImages->menuAction()), pinnedImages->menuAction(), pinAction, newTabAction, closeTabAction, detachTabAction, fullScreenAction, compareAction})
                menu->removeAction(owned);
            for (auto *entry : menu->actions()) if (entry->objectName() == "workspaceNavigationSeparator") {
                menu->removeAction(entry); entry->deleteLater();
            }
        }
        tabs->removeTab(tabs->indexOf(page));
        // QTabWidget::removeTab intentionally does not delete its page.
        updateMenus();
    }

    void adoptSession(Window *page, int index = -1) {
        page->canCloseWorkbench = [this, page] { return canCloseWithWorkbenchDraft(page); };
        page->bindWorkbenchAction("compare-images", compareAction);
        page->repairReferences = [this, page] {
            QList<ImageComparison::Source> references;
            for (auto *target : comparisonTargets(page)) references.append(comparisonSource(target));
            return references;
        };
        const int added = tabs->insertTab(index < 0 ? tabs->count() : std::min(index, tabs->count()), page, "Untitled");
        const auto prefix = workbenchWindowTitle() + " — ";
        tabs->setTabText(added, page->windowTitle().startsWith(prefix) ? page->windowTitle().mid(prefix.size()) : QString("Untitled"));
        tabs->setCurrentWidget(page);

        connect(page, &QWidget::windowTitleChanged, this, [this, page](const QString &title) {
            const auto prefix = workbenchWindowTitle() + " — ";
            tabs->setTabText(tabs->indexOf(page), title.startsWith(prefix) ?
                            title.mid(prefix.size()) : QString("Untitled"));
        });
        connect(page, &Window::comparisonAvailabilityChanged, this, [this] { updateCompareAction(); });
        connect(page, &Window::sessionClosed, this, [this, page] {
            const int index = tabs->indexOf(page);
            if (index < 0) return;
            tabs->removeTab(index);
            updateCompareAction();
            page->deleteLater();
            if (!closingWorkspace && !tabs->count()) QTimer::singleShot(0, this, [this] {
                if (!tabs->count() && isVisible()) addSession();
            });
        });
        connect(page, &Window::newImageRequested, this, [this] { addSession().createImage(); });
        connect(page, &Window::imagePicked, this, [this](const QString &path) { openPath(path); });
        connect(page, &Window::imageDiskSidePicked, this, [this](const QString &, const QString &original, int head) {
            auto &target = addSession(); target.preferredSide = head; target.inspectImage(original, {}, "imd");
        });
        connect(page, &Window::imageOpened, this, [this, page](const QString &path) {
            page->setProperty("imagePath", path);
            auto paths = settings->value("recentImages").toStringList();
            paths.removeAll(path);
            paths.prepend(path);
            settings->setValue("recentImages", paths.mid(0, 12));
            updatePin();
        });
        updateMenus();
    }

    bool canCloseWithWorkbenchDraft(QWidget *scope) {
        for (auto *dialog : scope->findChildren<QDialog *>()) {
            auto *editor = dynamic_cast<DiskFormatEditor *>(dialog);
            if (!editor || !editor->isVisible() || !editor->hasUnsavedWork()) continue;
            QMessageBox warning(QMessageBox::Warning, "Unsaved Workbench Changes",
                "The Disk Format Editor has an unsaved draft.", QMessageBox::NoButton, this);
            auto *cancel = warning.addButton("Cancel and Return", QMessageBox::RejectRole);
            auto *enable = warning.addButton("Review Draft", QMessageBox::ActionRole);
            warning.setDefaultButton(cancel);
            warning.setEscapeButton(cancel);
            warning.exec();
            if (warning.clickedButton() == enable) { editor->raise(); editor->activateWindow(); }
            return false;
        }
        return true;
    }

    void openPath(const QString &path) { addSession().inspectImage(path); }

    void populateImages(QMenu *menu, const QString &key) {
        menu->clear();
        for (const auto &path : settings->value(key).toStringList()) {
            auto *action = menu->addAction(path);
            action->setEnabled(QFileInfo(path).isFile());
            connect(action, &QAction::triggered, this, [this, path] { openPath(path); });
        }
    }

    void updatePin() {
        const auto *page = tabs->currentWidget();
        const auto path = page ? page->property("imagePath").toString() : QString();
        pinAction->setEnabled(!path.isEmpty());
        const QString title=settings->value("pinnedImages").toStringList().contains(path)
                           ? "Unpin Current Image" : "Pin Current Image";
        pinAction->setProperty("menuAccessTitle",title);pinAction->setText(title);
        for(auto *action:menuBar()->actions())if(auto *menu=action->menu();menu && menuAccessName(menu)=="File")configureMenuCommands(menu,"File");
    }

    QList<Window *> comparisonTargets(const Window *active) const {
        QList<Window *> available;
        if (!active || active->busy) return available;
        for (int index = 0; index < tabs->count(); ++index) {
            auto *page = qobject_cast<Window *>(tabs->widget(index));
            if (page && page != active && !page->busy && !page->session.isEmpty()) available.append(page);
        }
        return available;
    }

    void updateCompareAction() {
        const auto *active = qobject_cast<Window *>(tabs->currentWidget());
        compareAction->setEnabled(active && !active->session.isEmpty() && !comparisonTargets(active).isEmpty());
    }

    ImageComparison::Source comparisonSource(Window *page) const {
        const auto token = page->session;
        const QPointer<Window> guard(page);
        const int index = tabs->indexOf(page);
        return {
            QString("Tab %1 · %2").arg(index + 1).arg(tabs->tabText(index)),
            [guard, token](QJsonObject fields, auto reply) {
                if (!guard || guard->session != token) {
                    reply({}, "An image session changed. Reopen the comparison.");
                    return;
                }
                fields["session"] = token;
                guard->requestBrokerResult(std::move(fields), std::move(reply));
            },
            [guard, token] {
                if (guard && guard->session == token && guard->busy &&
                    (guard->operation.startsWith("comparison_") || guard->operation == "filesystem_structure" || guard->operation == "edit"))
                    guard->cancel();
            },
            [guard](QByteArray bytes, QString title, bool truncated, QWidget *returnTo) {
                if (guard) guard->showPreview(std::move(bytes), {}, {}, title, guard.data(), truncated,
                                              returnTo, returnTo->window());
            },
            [guard,token](QJsonArray items,QString revision,ImageComparison::Reply reply){
                if(!guard || guard->session!=token || !guard->sideOriginal.isEmpty()){reply({},"The destination session changed or is read-only.");return;}
                guard->requestBrokerResult({{"op","edit"},{"action","import"},{"items",items},{"session",token},{"revision",revision},{"confirmed",true}},
                    [guard,reply=std::move(reply)](QJsonObject result,QString error){
                        if(guard && error.isEmpty()){
                            guard->dirty=result["dirty"].toBool();guard->writeConfirmed=guard->dirty;++guard->imageRevision;
                            guard->directoryEntries=result["entries"].toArray();guard->updateDiskSpace(result);guard->updateUserAreas();guard->showUserArea();
                            guard->setWindowTitle(workbenchWindowTitle()+" — "+QFileInfo(guard->image).fileName()+" *");guard->setBusy(false);guard->status->setText("Recovered files imported into the private working image. Save publishes changes; Discard reverses them.");
                        }
                        reply(std::move(result),std::move(error));
                    });
            },
            !page->sideOriginal.isEmpty()?false:!page->session.isEmpty()
        };
    }

    void compareImages() {
        auto *active = qobject_cast<Window *>(tabs->currentWidget());
        if (!active || active->session.isEmpty()) return;
        const auto available = comparisonTargets(active);
        if (available.isEmpty()) return;
        QList<ImageComparison::Source> targets;
        for (auto *page : available) targets.append(comparisonSource(page));
        auto *dialog = new ImageComparison(comparisonSource(active),
                                           std::move(targets), *active->settings, this);
        active->registerWorkbenchDialog(dialog);
        dialog->show();
    }

    void updateMenus() {
        for (auto *action : menuBar()->actions()) menuBar()->removeAction(action);
        if (auto *page = qobject_cast<Window *>(tabs->currentWidget())) {
            const auto actions = page->menuBar()->actions();
            for (const auto &title : {"File", "Edit", "View", "Workbench", "Settings", "Help"}) {
                for (auto *action : actions) {
                    auto *menu = action->menu();
                    if (!menu || menuAccessName(menu) != QLatin1String(title)) continue;
                    if (QLatin1String(title) == "File" && !menu->actions().contains(pinAction)) {
                        QAction *afterNew = nullptr;
                        const auto entries = menu->actions();
                        for (int index = 0; index + 1 < entries.size(); ++index)
                            if (menuActionName(entries[index]) == "New Image…") { afterNew = entries[index + 1]; break; }
                        menu->insertMenu(afterNew, recentImages);
                        menu->insertMenu(afterNew, pinnedImages);
                        menu->addAction(pinAction);
                    }
                    if (QLatin1String(title) == "View" && !menu->actions().contains(newTabAction)) {
                        if (!menu->actions().isEmpty()) menu->addSeparator()->setObjectName("workspaceNavigationSeparator");
                        menu->addAction(newTabAction);
                        menu->addAction(closeTabAction);
                        menu->addAction(detachTabAction);
                        menu->addAction(fullScreenAction);
                    }
                    if (QLatin1String(title) == "Workbench" && !menu->actions().contains(compareAction))
                        menu->insertAction(page->filesystemCheckAction, compareAction);
                    menuBar()->addAction(action);
                    break;
                }
            }
        }
        configureMenuAccess(menuBar());
        updatePin();
        updateCompareAction();
    }
    RuntimePaths runtime;
    TransferTabs *tabs = new TransferTabs;
    QString settingsFileOverride;
    bool closingWorkspace = false;
    QAction *compareAction = nullptr;
    QAction *newTabAction = nullptr;
    QAction *closeTabAction = nullptr;
    QAction *detachTabAction = nullptr;
    QAction *fullScreenAction = nullptr;
    bool fullScreenWasMaximized = false;
    QMenu *recentImages = nullptr;
    QMenu *pinnedImages = nullptr;
    QAction *pinAction = nullptr;
    std::unique_ptr<QSettings> settings;
};
