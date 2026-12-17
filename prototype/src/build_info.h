// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "build_version.h"
#include <QApplication>
#include <QClipboard>
#include <QDialog>
#include <QDialogButtonBox>
#include <QHBoxLayout>
#include <QLabel>
#include <QPixmap>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSysInfo>
#include <QVBoxLayout>

inline QString workbenchWindowTitle() {
    const QString name = "BetterW/B";
    return QStringLiteral(CPMWB_BUILD_CHANNEL) == "Release" ? name :
        name + " — v" + CPMWB_VERSION + " " + CPMWB_BUILD_CHANNEL;
}

inline QString workbenchBuildDetails() {
    return QString("BetterW/B %1%2\n"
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
    dialog.setWindowTitle("About BetterW/B");
    dialog.resize(580, 410);
    auto *layout = new QVBoxLayout(&dialog);
    auto *brand = new QHBoxLayout;
    brand->setContentsMargins(0, 6, 0, 6);
    brand->setSpacing(14);
    auto *icon = new QLabel(&dialog);
    icon->setPixmap(QIcon(":/icons/cpmimage.png").pixmap(QSize(76, 76), dialog.devicePixelRatioF()));
    brand->addWidget(icon);
    auto *name = new QVBoxLayout;
    name->setSpacing(2);
    auto *mark = new QLabel(&dialog);
    mark->setObjectName("aboutWordmark");
    mark->setAccessibleName("BetterW/B");
    const bool dark = dialog.palette().color(QPalette::Window).lightness() < 128;
    mark->setPixmap(QPixmap(dark ? ":/icons/betterwb-dark.png" : ":/icons/betterwb-light.png"));
    mark->setFixedSize(236, 52);
    mark->setScaledContents(true);
    name->addWidget(mark);
    auto *heading = new QLabel("Better Workbench", &dialog);
    auto font = heading->font();
    font.setBold(true);
    heading->setFont(font);
    heading->setIndent(2);
    name->addWidget(heading);
    brand->addLayout(name);
    brand->addStretch();
    layout->addLayout(brand);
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
