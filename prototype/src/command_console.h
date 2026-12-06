// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "runtime_paths.h"
#include <QDialog>
#include <QJsonArray>
#include <QJsonObject>
#include <QProcess>
#include <QLineEdit>
#include <QStringDecoder>
#include <QTemporaryDir>
#include <memory>
class QSettings;
#include <functional>
class QListWidget;
class QPlainTextEdit;
class QLabel;
class QPushButton;
class QCloseEvent;
class QKeyEvent;
class QInputMethodEvent;

class ConsoleLine : public QLineEdit {
    Q_OBJECT
public:
    explicit ConsoleLine(QWidget *parent=nullptr) : QLineEdit(parent) {}
    QString ghost;
    bool composing=false;
protected:
    void paintEvent(QPaintEvent *event) override;
    void inputMethodEvent(QInputMethodEvent *event) override;
};

class CommandConsole : public QDialog {
    Q_OBJECT
public:
    struct Context { QString image, format, catalogue; QJsonArray formats, files; bool dirty=false; QString definitions, settingsFile; };
    CommandConsole(RuntimePaths paths, Context context, std::function<QStringList()> protectedImages, QWidget *parent=nullptr);
    ~CommandConsole() override;
    bool running() const { return process.state()!=QProcess::NotRunning || planning; }
    static QStringList words(const QString &line, bool *complete=nullptr);
    static QString quote(const QString &value);
signals:
    void editedCopyReady(const QString &path);
protected:
    bool eventFilter(QObject *object,QEvent *event) override;
    void closeEvent(QCloseEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;
private:
    void refresh();
    void selectSuggestion(int row);
    void acceptSuggestion();
    void execute();
    void startCommand(QJsonObject spec);
    void finishPlanning(int code, QProcess::ExitStatus status);
    void cancel();
    void append(const QString &text);
    void finished(int code, QProcess::ExitStatus status);
    void history(int direction);
    bool contain();
    RuntimePaths paths;
    Context context;
    std::function<QStringList()> protectedImages;
    QJsonArray commands, libFormats, drivers;
    ConsoleLine *line;
    QLineEdit *directory, *helpSearch;
    QListWidget *suggestions;
    QPlainTextEdit *transcript, *help;
    QLabel *state, *promptLabel;
    QPushButton *runButton,*stopButton,*openCopyButton,*chooseDirectoryButton;
    QProcess process, planner;
    bool planning=false;
    QJsonObject plannedSpec;
    QString enteredCommand, editedCopy;
    QStringDecoder decoder{QStringDecoder::Utf8};
    QList<QPair<QString,QString>> choices;
    QStringList historyLines;
    int historyIndex=0;
    QString historyDraft;
    bool dismissed=false;
    void *job=nullptr;
    QByteArray launch;
    QTemporaryDir catalogueDirectory;
    std::unique_ptr<QSettings> settings;
    bool cancelled=false;
};
