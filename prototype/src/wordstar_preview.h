// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QByteArray>
#include <QString>
#include <QList>
#include <QHash>
#include <QRegularExpression>

// Classic, headerless CP/M WordStar reading view. No printer commands or files
// are executed. Original bytes remain owned by the ordinary Text/Hex viewer.
namespace WordStarPreview {
enum Style { Bold = 1, DoubleStrike = 2, Underline = 4, Italic = 8,
             Strikeout = 16, Superscript = 32, Subscript = 64 };
struct Span { int start; int length; int style; int width120 = 12; };
struct Document { QString text; QList<Span> spans; bool unsupported = false; bool formattingLimited = false; QHash<int,int> softIndents; };

inline bool styleCode(int value) {
    return value == 2 || value == 4 || value == 0x13 || value == 0x14 ||
           value == 0x16 || value == 0x18 || value == 0x19;
}

inline bool recognizes(const QByteArray &bytes) {
    int printable = 0, letters = 0, softReturns = 0, softSpaces = 0, wordEnds = 0, styles = 0, markedPrintable = 0, hardReturns = 0;
    for (qsizetype i = 0; i < bytes.size(); ++i) {
        const auto raw = static_cast<unsigned char>(bytes[i]);
        if (raw == 0x1a) break;
        const int value = raw & 0x7f;
        if (value == 0 || value == 0x7f || value == 0x1b || value == 0x1c || value == 0x1d)
            return false; // Binary/extended structures are not identified by this reader.
        if (raw >= 128 && value < 32 && value != 9 && value != 10 && value != 13 && !styleCode(value))
            return false;
        if (value >= 32) {
            ++printable;
            if ((value >= 'A' && value <= 'Z') || (value >= 'a' && value <= 'z')) ++letters;
            if (raw > 0xa0) ++markedPrintable;
            if (raw == 0xa0) ++softSpaces;
            if (raw > 0xa0 && i + 1 < bytes.size() && (bytes[i + 1] & 0x7f) <= 32) ++wordEnds;
        }
        if (raw == 0x8d && i + 1 < bytes.size() && (bytes[i + 1] & 0x7f) == 10) ++softReturns;
        if (raw == 13 && i + 1 < bytes.size() && bytes[i + 1] == 10) ++hardReturns;
        if (styleCode(value)) ++styles;
    }
    // Stored tables may use hard returns and marked endings without soft spaces.
    // Sparse parity-marked letters in a long source file are not enough evidence.
    const bool markedWords = hardReturns >= 4 && wordEnds >= 8 && wordEnds * 5 >= markedPrintable * 4 && wordEnds * 100 >= letters;
    return printable >= 64 && letters >= 32 && (markedWords || (softSpaces >= 2 &&
           (softReturns >= 2 || (softReturns >= 1 && styles >= 2 && wordEnds >= 2))));
}

inline Document decode(const QByteArray &bytes) {
    Document result;
    int style = 0;
    int normalWidth = 12, alternateWidth = 10;
    bool alternate = false, continuousUnderline = false;
    const auto append = [&](const QString &text) {
        const int position = result.text.size();
        result.text += text;
        const int width = alternate ? alternateWidth : normalWidth;
        const int displayStyle = !continuousUnderline && text.size() == 1 && text[0].isSpace() ? style & ~Underline : style;
        if ((!displayStyle && width == 12) || text.isEmpty()) return;
        if (!result.spans.isEmpty() && result.spans.last().style == displayStyle && result.spans.last().width120 == width &&
            result.spans.last().start + result.spans.last().length == position)
            result.spans.last().length += text.size();
        else if (result.spans.size() < 4096) result.spans.append({position, int(text.size()), displayStyle, width});
        else result.formattingLimited = true;
    };
    const auto escaped = [&](unsigned char value) {
        result.unsupported = true;
        append("\\x" + QString::number(value, 16).rightJustified(2, QLatin1Char('0')).toUpper());
    };
    for (qsizetype i = 0; i < bytes.size(); ++i) {
        const auto raw = static_cast<unsigned char>(bytes[i]);
        if (raw == 0x1a) break;
        const int value = raw & 0x7f;
        if (raw == 0xa0 && (i == 0 || (bytes[i - 1] & 0x7f) == 10 || (bytes[i - 1] & 0x7f) == 13)) {
            int count = 0; while (i + count < bytes.size() && static_cast<unsigned char>(bytes[i + count]) == 0xa0) ++count;
            result.softIndents.insert(result.text.size(), count);
        }
        // Dot commands are recognized only at the start of a stored line.
        // A bounded literal .CW value changes the selected pitch; no macros,
        // expressions, file inserts or other document commands are executed.
        if (value == '.' && (i == 0 || (bytes[i - 1] & 0x7f) == 10 || (bytes[i - 1] & 0x7f) == 13)) {
            qsizetype end = i;
            QByteArray line;
            while (end < bytes.size() && (bytes[end] & 0x7f) != 10 && (bytes[end] & 0x7f) != 13 && bytes[end] != char(0x1a)) {
                line += char(bytes[end] & 0x7f); ++end;
            }
            static const QRegularExpression command(QStringLiteral("^\\.cw[ \\t]*([0-9]{1,3})[ \\t]*$"), QRegularExpression::CaseInsensitiveOption);
            const auto match = command.match(QString::fromLatin1(line));
            bool interpreted = false;
            if (match.hasMatch()) {
                const int width = match.captured(1).toInt();
                if (width >= 1 && width <= 480) {
                    (alternate ? alternateWidth : normalWidth) = width;
                    interpreted = true;
                }
            }
            static const QRegularExpression underlineCommand(QStringLiteral("^\\.ul[ \\t]+(on|off)[ \\t]*$"), QRegularExpression::CaseInsensitiveOption);
            const auto underlineMatch = underlineCommand.match(QString::fromLatin1(line));
            if (underlineMatch.hasMatch()) {
                continuousUnderline = underlineMatch.captured(1).compare("on", Qt::CaseInsensitive) == 0;
                interpreted = true;
            }
            if (interpreted) {
                if (end < bytes.size() && (bytes[end] & 0x7f) == 13) ++end;
                if (end < bytes.size() && (bytes[end] & 0x7f) == 10) ++end;
                i = end - 1;
                continue;
            }
        }
        if (raw >= 128 && value < 32 && value != 9 && value != 10 && value != 13 && !styleCode(value)) {
            escaped(raw); continue;
        }
        switch (value) {
        case 0x01: alternate = true; break;
        case 0x0e: alternate = false; break;
        case 0x02: style ^= Bold; break;
        case 0x04: style ^= DoubleStrike; break;
        case 0x13: style ^= Underline; break;
        case 0x19: style ^= Italic; break;
        case 0x18: style ^= Strikeout; break;
        case 0x14: style ^= Superscript; if (style & Superscript) style &= ~Subscript; break;
        case 0x16: style ^= Subscript; if (style & Subscript) style &= ~Superscript; break;
        case 0x09: append("\t"); break;
        case 0x0a: append("\n"); break;
        case 0x0d:
            if (i + 1 < bytes.size() && (bytes[i + 1] & 0x7f) == 10) ++i;
            append("\n"); break;
        case 0x0c: append("\n[Page break]\n"); break;
        case 0x0f: append(QString(QChar(0x00a0))); break;
        case 0x1e: break; // Inactive optional hyphen has no printed character.
        case 0x1f: append("-"); break;
        default:
            if (value >= 32 && value < 127) append(QString(QChar(value)));
            else escaped(raw); // Keep unsupported controls and structures visible.
        }
    }
    return result;
}
}
