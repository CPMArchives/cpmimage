// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "build_version.h"
#include <QApplication>
#include <QClipboard>
#include <QDialog>
#include <QDialogButtonBox>
#include <QLabel>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSysInfo>
#include <QVBoxLayout>

inline QString workbenchWindowTitle() {
    const QString name = "CP/M Image Workbench";
    return QStringLiteral(CPMWB_BUILD_CHANNEL) == "Release" ? name :
        name + " — v" + CPMWB_VERSION + " " + CPMWB_BUILD_CHANNEL;
}

inline QString workbenchBuildDetails() {
    return QString("CP/M Image Workbench %1%2\n"
                   "Build date (UTC): %3\nGit commit: %4\n"
                   "Platform: %5\nBuild architecture: %6\nRuntime architecture: %7\n"
                   "Qt: %8\n\nBundled dependencies\n"
                   "cpmtools: 2.23 (Workbench patches)\n"
                   "LibDsk: 1.5.22 (Workbench patches)\n"
                   "ImageDisk tools: 0.1.1 (hharte/imd-utils, 294e9af; imdchk fix)\n"
                   "libimd: dbbe5d0")
        .arg(CPMWB_VERSION, QStringLiteral(CPMWB_BUILD_CHANNEL) == "Release" ? QString() :
             " " + QStringLiteral(CPMWB_BUILD_CHANNEL), CPMWB_BUILD_DATE, CPMWB_BUILD_COMMIT,
             QSysInfo::prettyProductName(), QSysInfo::buildCpuArchitecture(),
             QSysInfo::currentCpuArchitecture(), qVersion());
}

inline void showWorkbenchAbout(QWidget *parent) {
    QDialog dialog(parent);
    dialog.setObjectName("aboutWorkbenchDialog");
    dialog.setWindowTitle("About CP/M Image Workbench");
    dialog.resize(580, 410);
    auto *layout = new QVBoxLayout(&dialog);
    auto *heading = new QLabel(workbenchWindowTitle(), &dialog);
    auto font = heading->font(); font.setBold(true); heading->setFont(font);
    layout->addWidget(heading);
    auto *details = new QPlainTextEdit(workbenchBuildDetails(), &dialog);
    details->setObjectName("aboutBuildDetails");
    details->setReadOnly(true);
    layout->addWidget(details);
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, &dialog);
    auto *copy = buttons->addButton("Copy Details", QDialogButtonBox::ActionRole);
    copy->setObjectName("copyBuildDetails");
    QObject::connect(copy, &QPushButton::clicked, &dialog, [details] {
        QApplication::clipboard()->setText(details->toPlainText());
    });
    QObject::connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
    layout->addWidget(buttons);
    dialog.exec();
}
