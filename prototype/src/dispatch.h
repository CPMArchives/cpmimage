// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "runtime_paths.h"
#include <QCoreApplication>
#include <QFile>
#include <QFileInfo>
#include <QProcess>
#include <QProcessEnvironment>
#include <cstdio>
#include <algorithm>
#include <optional>

#ifdef Q_OS_WIN
#include <windows.h>
#include <shellapi.h>
#else
#include <unistd.h>
#endif

inline std::optional<int> dispatchUtility(int &argc, char **argv) {
    const QStringList cpmtools{"cpmls", "cpmrm", "cpmcp", "cpmchmod",
                                "cpmchattr", "mkfs.cpm", "fsck.cpm", "fsed.cpm"};
    const QStringList libdsk{"dsktrans", "dskform", "dskid", "dskdump", "dskscan", "dskutil", "md3serial", "apriboot"};
    const QStringList imagedisk{"imda", "imdchk", "imdu", "imdcmp", "bin2imd", "imdv"};
    const auto isSelector = [&](const QString &arg) {
        const auto name = arg.mid(1);
        return arg.startsWith('/') && (cpmtools.contains(name) || libdsk.contains(name) || imagedisk.contains(name) || name == "td02imd");
    };
    QStringList arguments;
#ifdef Q_OS_WIN
    int count = 0;
    if (auto *original = CommandLineToArgvW(GetCommandLineW(), &count)) {
        for (int i = 1; i < count; ++i) arguments.append(QString::fromWCharArray(original[i]));
        LocalFree(original);
    }
#else
    for (int i = 1; i < argc; ++i) arguments.append(QFile::decodeName(argv[i]));
#endif
    if (std::none_of(arguments.cbegin(), arguments.cend(), isSelector)) return std::nullopt;

    const auto error = [](const QString &message, int status = 2) {
        std::fprintf(stderr, "cpmimage: %s\n", qPrintable(message));
        return status;
    };
    QString utility, catalogue;
    QStringList forwarded;
    for (qsizetype i = 0; i < arguments.size(); ++i) {
        const auto arg = arguments.at(i);
        if (isSelector(arg)) {
            if (!utility.isEmpty()) return error("Choose exactly one bundled utility.");
            utility = arg.mid(1);
        } else if (arg == "--diskdefs" || arg.startsWith("--diskdefs=") || arg.startsWith("/diskdefs=")) {
            const auto value = arg == "--diskdefs"
                ? (i + 1 < arguments.size() && !isSelector(arguments.at(i + 1)) ? arguments.at(++i) : QString())
                : arg.mid(arg.indexOf('=') + 1);
            if (value.isEmpty()) return error("Missing diskdefs path.");
            const auto absolute = QFileInfo(value).absoluteFilePath();
            if (!catalogue.isEmpty() && catalogue != absolute) return error("Conflicting diskdefs paths.");
            catalogue = absolute;
        } else if (arg.startsWith("/img=") || arg.startsWith("/f=") ||
                   QStringList{"--image", "--format", "--container", "--root", "--python",
                               "--helper", "--diagnostics"}.contains(arg.section('=', 0, 0))) {
            return error("GUI options cannot be combined with a bundled utility.");
        } else {
            forwarded.append(arg);
        }
    }

    QCoreApplication core(argc, argv);
    const bool needsCatalogue = cpmtools.contains(utility);
    if (!needsCatalogue && !catalogue.isEmpty()) return error("Diskdefs applies only to cpmtools utilities.");
    const bool td02imd = utility == "td02imd";
    const auto directory = QDir(core.applicationDirPath()).filePath(
        needsCatalogue ? "cpmtools" : libdsk.contains(utility) ? "libdsk" : "imagedisk");
#ifdef Q_OS_WIN
    auto executable = QDir(directory).filePath(utility + ".exe");
#else
    auto executable = QDir(directory).filePath(utility);
#endif
    if (td02imd) {
        const auto runtime = packagedRuntime(core.applicationDirPath());
        executable = runtime.python;
        const auto script = QDir(runtime.root).filePath("prototype/td02imd_cli.py");
        if (!QFileInfo(script).isFile() || !QFileInfo(runtime.helper).isExecutable())
            return error("TD02IMD runtime is incomplete.", 127);
        forwarded = QStringList{"-I", "-B", script, "--helper", runtime.helper} + forwarded;
    }
    if (!QFileInfo(executable).isExecutable()) return error("Bundled utility missing: " + utility, 127);
    if (needsCatalogue) {
        const auto runtime = packagedRuntime(core.applicationDirPath());
        if (catalogue.isEmpty()) catalogue = QDir(runtime.root).filePath("fixtures/diskdefs");
        QFile definitions(catalogue);
        if (!QFileInfo(catalogue).isFile() || !definitions.open(QIODevice::ReadOnly))
            return error("Cannot read diskdefs: " + catalogue);
    }
#ifdef Q_OS_WIN
    auto environment = QProcessEnvironment::systemEnvironment();
    if (needsCatalogue) environment.insert("CPMTOOLS_DISKDEFS", catalogue);
    QProcess child;
    child.setProcessEnvironment(environment);
    child.setProcessChannelMode(QProcess::ForwardedChannels);
    child.setInputChannelMode(QProcess::ForwardedInputChannel);
    child.start(executable, forwarded);
    if (!child.waitForStarted()) return error(child.errorString(), 126);
    if (!child.waitForFinished(-1)) return error(child.errorString(), 126);
    return child.exitStatus() == QProcess::NormalExit ? child.exitCode() : 126;
#else
    if (needsCatalogue && setenv("CPMTOOLS_DISKDEFS", QFile::encodeName(catalogue).constData(), 1))
        return error("Cannot set the diskdefs path.", 126);
    QList<QByteArray> encoded{QFile::encodeName(executable)};
    for (const auto &arg : forwarded) encoded.append(QFile::encodeName(arg));
    QList<char *> childArguments;
    for (auto &arg : encoded) childArguments.append(arg.data());
    childArguments.append(nullptr);
    execv(encoded.first().constData(), childArguments.data());
    return error("Cannot start bundled utility: " + utility, 126);
#endif
}
