// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QByteArray>
#include <QString>
class QWidget;
QString wordStarPagesRenderer();
void showWordStarPages(const QByteArray &bytes, const QString &title, QWidget *parent);

QWidget *createWordStarPages(const QByteArray &bytes, QWidget *parent);
bool recognizesWordStarPages(const QByteArray &bytes);
