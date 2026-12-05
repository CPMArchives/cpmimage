// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QJsonObject>
#include <QJsonArray>
#include <QStringList>

namespace FormatDiagnostics {
inline QString rejection(const QString &stage, const QString &code) {
    if (code == "mapping_profile_required") return "A sector mapping profile is required.";
    if (code == "physical_mapping") return "The sector mapping could not be verified.";
    if (code == "image_size") return "The RAW image size disagrees with the definition.";
    if (stage == "directory") return QString("The CP/M directory check failed (%1).").arg(code);
    return QString("The layout check failed (%1).").arg(code);
}

inline QString describe(const QJsonObject &evaluation) {
    if (evaluation.isEmpty()) return {};
    const auto layout = evaluation["layout"].toObject();
    const auto directory = evaluation["directory"].toObject();
    const auto expected = layout["expected"].toObject();
    const auto observed = layout["observed"].toObject();
    QStringList lines;
    if(layout["interpretation"].toObject()["complement_data"].toBool())lines << "Explicit complemented-data view. Physical slots are mapped before payload complementation and filesystem skew; Save reverses complementation.";
    const auto conflicts=evaluation["recorded_parameter_conflicts"].toArray();
    if(!conflicts.isEmpty()) {
        lines<<"Recorded boot parameters conflict with this reading layout. Directory completeness is unconfirmed; open read-only for recovery.";
        const auto differences=conflicts.first().toObject()["differences"].toObject();
        for(auto it=differences.begin();it!=differences.end();++it) {
            QString label=it.key();label.replace('_',' ');const auto pair=it.value().toObject();
            lines<<QString("%1: recorded %2, selected layout %3.").arg(label).arg(pair["recorded"].toInteger()).arg(pair["interpretation"].toInteger());
        }
    }
    if (layout["status"].toString() == "failed") {
        lines << rejection("layout", layout["code"].toString());
        const auto detail = layout["message"].toString();
        if (!detail.isEmpty()) lines << detail;
    } else if (layout["kind"].toString() == "raw_extent") {
        lines << "RAW extent checked.";
    } else if (layout["source_view"].toObject().contains("byte_unit_notice")) {
        lines << "Filesystem byte ranges checked.";
    } else {
        const auto mapping = layout["mapping_source"].toString();
        lines << (mapping.isEmpty() ? QString("Physical layout checked.") :
                  QString("Physical layout matches the %1 RAW-slot mapping.").arg(mapping));
    }
    if (layout["kind"] == "raw_layout_hypothesis") {
        const auto h = layout["hypothesis"].toObject();
        lines << QString("RAW hypothesis: %1 cylinders, %2 heads, %3 sectors per track, %4 bytes per sector.")
            .arg(h["cylinders"].toInt()).arg(h["heads"].toInt()).arg(h["sectors_per_track"].toInt()).arg(h["sector_size"].toInt());
        lines << QString("Source order: %1. Logical order: %2. Original unchanged; Save As required.")
            .arg(h["source_order"].toString(),layout["side_order"].toString());
    }
    if(layout["kind"]=="read_only_filesystem_view") {
        const auto view=layout["source_view"].toObject();
        if(view["kind"]=="intact_file_recovery") {
            lines << "Read-only recovery. Only fully recorded files without unresolved allocation references can be exported; original unchanged.";
            lines << QString("Unavailable sectors: %1; files withheld: %2.").arg(view["missing_sectors"].toArray().size()).arg(view["blocked_files"].toArray().size());
            if(view.contains("withheld_directory_records"))
                lines << "Recorded boot parameters support this layout. Some directory records or allocation references need review; their intent is unknown. Original records are preserved, and affected files are withheld.";
            lines << (view["boot_complete"].toBool() ? "Reserved boot bytes are fully recorded and exportable." : "Boot export blocked: reserved bytes are unavailable.");
        } else lines << "Read-only filesystem view verified. The complete original capture is unchanged.";
        if(view.contains("address_convention")) lines << view["address_convention"].toString();
        if(view.contains("byte_unit_notice")) lines << view["byte_unit_notice"].toString();
        if(view.contains("logical_extent_notice")) lines << view["logical_extent_notice"].toString();
        if(view.contains("unit_notice")) lines << view["unit_notice"].toString();
        if(view.contains("sector_id_units")) lines << view["sector_id_units"].toObject()["notice"].toString();
        if(view.contains("prefix_bytes")) lines << QString("Recorded prefix retained: %1 bytes; filesystem addressed after this prefix.").arg(view["prefix_bytes"].toInteger());
        if(view.contains("unmapped_tracks")) lines << "Additional captured tracks remain in the original; they are outside this filesystem view.";
        if(view.contains("unmapped_tail_bytes")) lines << QString("%1 trailing bytes retained in the original, outside this filesystem view.").arg(view["unmapped_tail_bytes"].toInteger());
    }
    if (expected.contains("bytes") && observed.contains("bytes"))
        lines << QString("RAW bytes observed %1, expected %2.")
                 .arg(observed["bytes"].toInteger()).arg(expected["bytes"].toInteger());
    if (layout["missing_bytes"].toInteger() > 0)
        lines << QString("%1 bytes short of the expected extent.").arg(layout["missing_bytes"].toInteger());
    if (layout["trailing_bytes"].toInteger() > 0)
        lines << QString("%1 bytes beyond the expected extent.").arg(layout["trailing_bytes"].toInteger());
    if (expected.contains("tracks")) {
        lines << QString("Candidate expects %1 tracks, %2 sectors per track, %3 bytes per sector, offset %4 bytes.")
                 .arg(expected["tracks"].toInteger()).arg(expected["sectors_per_track"].toInteger())
                 .arg(expected["sector_size"].toInteger()).arg(expected["offset"].toInteger());
        if (observed.contains("tracks"))
            lines << QString("Source reports %1 tracks.").arg(observed["tracks"].toInteger());
    }
    const auto directoryStatus = directory["status"].toString();
    if (directoryStatus == "passed") {
        const auto count = directory["entries"].toInteger();
        lines << (count == 0 ? QString("Weak match: empty directory. This does not identify the format or prove the disk is empty.") :
                  QString("CP/M directory readable. %1 file(s) listed.").arg(count));
    } else if (directoryStatus == "failed") {
        lines << rejection("directory", directory["code"].toString());
        const auto detail = directory["message"].toString();
        if (!detail.isEmpty()) lines << detail;
    } else {
        lines << "CP/M directory was not checked.";
    }
    const auto content=evaluation["content_evidence"].toObject();
    if(content["matched_files"].toInt()>0) {
        QStringList names;
        for(const auto &value:content["matches"].toArray())names<<value.toObject()["name"].toString().mid(2);
        lines<<QString("%1 file contents match independently verified copies (%2). This supports the interpretation; machine identity remains unconfirmed.")
                   .arg(content["matched_files"].toInt()).arg(names.join(", "));
    }
    return lines.join('\n');
}
}
