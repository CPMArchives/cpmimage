# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode the bounded, read-only TD02 inventory emitted by the native reader.

Record positions identify sectors: IDs are evidence and may be missing or repeated.
Payload checksums describe archive integrity, not the original disk's read quality.
"""
from collections import Counter
import struct


def address_notice(c, h, ic, ih):
    return f'Recorded ID address {ic}/{ih} differs from track {c}/{h}'


def decode_inventory(data):
    if data[:4] != b'TD02':
        raise ValueError('Invalid TeleDisk inspection inventory.')
    records, tracks, track_findings = [], {}, {}
    offset, total = 4, 0
    while offset < len(data):
        if offset + 12 > len(data) or len(records) >= 65536:
            raise ValueError('Incomplete or oversized TeleDisk inspection inventory.')
        c, h, ic, ih, sid, size, flags, checksum, track_ok, length = struct.unpack_from('<5BH3BH', data, offset)
        offset += 12
        if size == 0 and length == 0:
            tracks.setdefault((c, h), [])
            track_findings.setdefault((c, h), []).append('No sectors recorded on this track')
            if not track_ok:
                track_findings[c, h].append('Archive track-header checksum mismatch')
            continue
        if (not 128 <= size <= 8192 or size & (size - 1) or length not in (0, size)
                or checksum not in (0, 1, 2) or track_ok not in (0, 1)
                or (length == 0) != bool(flags & 0x30) or offset + length > len(data)):
            raise ValueError('Invalid TeleDisk inspection sector.')
        payload = data[offset:offset + length]
        offset += length
        total += length
        if total > 128 * 1024 * 1024:
            raise ValueError('TeleDisk inspection exceeds the 128 MiB payload limit.')
        reasons = []
        for bit, reason in ((1, 'Duplicate-sector copy recorded'),
                            (2, 'CRC error recorded during capture'),
                            (4, 'Deleted-data address mark recorded'),
                            (0x10, 'Sector skipped; no payload recorded'),
                            (0x20, 'Data missing; no payload recorded'),
                            (0x40, 'Data recorded without a sector ID'),
                            (0x80, 'Unknown TeleDisk sector flag 0x80')):
            if flags & bit:
                reasons.append(reason)
        if checksum == 2:
            reasons.append('Archive payload checksum mismatch')
        if not track_ok:
            reasons.append('Archive track-header checksum mismatch')
            findings = track_findings.setdefault((c, h), [])
            if reasons[-1] not in findings:
                findings.append(reasons[-1])
        if (c, h) != (ic, ih):
            reasons.append(address_notice(c, h, ic, ih))
        row = dict(index=len(records), id=sid, size=size, flags=flags,
                   id_cylinder=ic, id_head=ih, reasons=reasons,
                   payload_bytes=length, archive_checksum={0: 'No payload', 1: 'Pass', 2: 'Mismatch'}[checksum])
        records.append((row, payload))
        tracks.setdefault((c, h), []).append(row)
        if len(tracks[c, h]) > 1024:
            raise ValueError('Too many repeated sector records on one track.')
    if not tracks or len(tracks) > 512:
        raise ValueError('Empty or oversized TeleDisk track inventory.')
    summary = []
    affected = 0
    for (c, h), rows in tracks.items():
        counts = Counter(row['id'] for row in rows)
        for order, row in enumerate(rows, 1):
            row['order'] = order
            if counts[row['id']] > 1:
                row['reasons'].append('Repeated sector ID on this track')
            row['status'] = '; '.join(row['reasons']) or 'No recorded errors'
        count = sum(bool(row['reasons']) for row in rows)
        affected += count
        summary.append(dict(cylinder=c, head=h, sector_count=len(rows), affected=count, findings=track_findings.get((c, h), [])))
    return dict(records=records, tracks=tracks, summary=summary, affected=affected, requires_inspection=bool(affected or track_findings))
