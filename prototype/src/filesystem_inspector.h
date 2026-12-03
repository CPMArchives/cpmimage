// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDialog>
#include <QJsonArray>
#include <QJsonObject>
#include <QMap>
#include <QSet>
#include <QHash>
#include <functional>

class QComboBox;
class QCheckBox;
class QLineEdit;
class QTabBar;
class QStackedWidget;
class QPlainTextEdit;
class QLabel;
class AllocationMap;
class QPushButton;
class QTableWidget;

class FilesystemInspector : public QDialog {
public:
    using Reply = std::function<void(QJsonObject, QString)>;
    using Request = std::function<void(QJsonObject, Reply)>;
    FilesystemInspector(Request request, const QString &imageName, QWidget *parent,
                        int slot = -1, QString revision = {}, int allocationBlock = -1,
                        std::function<void(int, QString)> openSectors = {}, QString initialFile = {});

private:
    enum class View { Directory, Extents, Blocks, References };
    void load(View view, int start = 0, int block = -1, int selected = -1);
    void render(const QJsonObject &result, int selected);
    void updateLinks();
    void selectBlock(int number);
    void updateBlockDetails();
    void showFileDetails(View view);
    void loadFindings();
    QTableWidget *fileTable, *findingsTable;
    QLineEdit *fileFilter;
    QCheckBox *allSlots;
    QTabBar *mainPages;
    QStackedWidget *mainStack;
    QLabel *detailTitle, *blockDetails, *findingsStatus, *snapshotInfo;
    QPlainTextEdit *structureEvidence, *findingEvidence;
    QPushButton *findingBlock, *findingSlot;
    QJsonObject lastMetadata, mapMetadata;
    QMap<QString, QJsonArray> fileRecords;
    QJsonArray findingRows;
    QString selectedFile, findingsRevision;
    bool syncingFiles = false, fileScope = false;
    void loadMap(const QString &kind = "blocks", int offset = 0);
    void finishMap();
    void highlightFile(const QString &key);
    void clearMap();
    QJsonObject selectedRow() const;

    Request request;
    View view = View::Directory;
    QString revision;
    int start = 0;
    int next = -1;
    int block = -1;
    int blockCount = 0;
    bool physicalLinks = false;
    QJsonArray rows;
    QWidget *controls;
    QLabel *summary, *page;
    QTableWidget *table;
    AllocationMap *allocationMap;
    QWidget *mapPanel;
    QComboBox *mapFiles;
    QLabel *mapStatus;
    QString mapRevision, initialFile;
    QJsonArray mapBlocks;
    QMap<QString, QSet<int>> fileBlocks;
    QHash<int, QStringList> blockOwners;
    QWidget *blockStrip;
    QTableWidget *referenceTable;
    QLabel *referenceStatus;
    QJsonArray referenceRows;
    int referenceStart = 0, referenceNextStart = -1, pendingBlock = -1;
    bool canOpenSectors = false;
    QPushButton *referencePrevious, *referenceNext;
    QPushButton *previous, *following, *references, *physicalSectors;
};
