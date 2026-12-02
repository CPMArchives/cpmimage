# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only physical evidence comparison. Never guesses joins for duplicate IDs."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from imd_inspection import decode_imd
from teledisk_inspection import decode_inventory

LIMIT = 128 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def td0_modes(data):
    """Read only ordinary TD0 track headers; native reader validates the archive."""
    if data[:2] != b'TD':
        return {}
    rate = {0: 250, 1: 300, 2: 500, 3: 1000}.get(data[5] & 127)
    offset = 12
    if data[7] & 128:
        offset += 10 + int.from_bytes(data[14:16], 'little')
    tracks = defaultdict(list)
    while offset + 4 <= len(data):
        count, cylinder, head = data[offset:offset+3]
        offset += 4
        if count == 255:
            break
        tracks[cylinder, head & 127].append(dict(encoding='FM' if (data[5] | head) & 128 else 'MFM', rate_kbps=rate))
        for _ in range(count):
            if offset + 6 > len(data):
                raise ValueError('Truncated TD0 track metadata.')
            flags = data[offset+4]
            offset += 6
            if not flags & 0x30:
                length = int.from_bytes(data[offset:offset+2], 'little')
                offset += 2 + length
                if offset > len(data):
                    raise ValueError('Truncated TD0 sector metadata.')
    return tracks


def inventory(data, container, directory, native):
    tracks = []
    if container == 'imd':
        for track in decode_imd(data)['tracks']:
            rows = []
            for order, sector in enumerate(track['sectors']):
                code = sector['code']
                rows.append(dict(id=[sector['cylinder'], sector['head'], sector['id']], size=sector['size'],
                                 payload=sector['payload'], available=code != 0, crc_error=code >= 5,
                                 deleted=code in (3,4,7,8), missing_id=False, duplicate_copy=False, order=order,
                                 findings=[sector['status']] if code not in (1,2) else []))
            mode = track['mode']
            tracks.append(dict(address=[track['cylinder'], track['head']], sectors=rows,
                               encoding='FM' if mode < 3 else 'MFM', rate_kbps=(500,300,250)[mode % 3], findings=[]))
    elif container == 'td0':
        source, records = directory/'input.td0', directory/'inventory.bin'
        source.write_bytes(data)
        native(directory, 'teledisk-inspect', source, records)
        decoded = decode_inventory(records.read_bytes())
        if len(decoded['records'])>65536:
            raise ValueError('Physical comparison exceeds the 65,536-record limit.')
        modes = td0_modes(data)
        for summary in decoded['summary']:
            address = summary['cylinder'], summary['head']
            rows = []
            for row in decoded['tracks'][address]:
                payload = decoded['records'][row['index']][1]
                rows.append(dict(id=[row['id_cylinder'], row['id_head'], row['id']], size=row['size'],
                                 payload=payload, available=bool(payload), crc_error=bool(row['flags'] & 2),
                                 deleted=bool(row['flags'] & 4), missing_id=bool(row['flags'] & 0x40),
                                 duplicate_copy=bool(row['flags'] & 1),td0_flags=row['flags'],
                                 order=row['order']-1, findings=row['reasons'], archive_checksum=row['archive_checksum']))
            observed = modes.get(address, [])
            metadata = observed[0] if len(observed) == 1 else dict(encoding=None, rate_kbps=None)
            tracks.append(dict(address=list(address), sectors=rows, findings=summary['findings'],
                               ambiguous_track=len(observed)>1 or data[:2]==b'td', **metadata))
    else:
        raise ValueError('Physical comparison currently supports IMD and TD0 captures.')
    return tracks


def sector_summary(row):
    if row is None:
        return None
    return {key: value for key, value in row.items() if key != 'payload'} | {'sha256': sha(row['payload']) if row['available'] else None}


def compare(left, right):
    results = []
    indexes = []
    for tracks in (left, right):
        index = defaultdict(list)
        for track in tracks:
            index[tuple(track['address'])].append(track)
        indexes.append(index)
    for address in sorted(indexes[0].keys() | indexes[1].keys()):
        pair = [index.get(address, []) for index in indexes]
        if any(len(tracks) > 1 or any(track.get('ambiguous_track') for track in tracks) for tracks in pair):
            results.append(dict(kind='track', address=list(address), status='ambiguous',
                                findings=['Repeated or unavailable physical track boundaries; tracks are not paired.'], observations=pair))
            continue
        a, b = [tracks[0] if tracks else None for tracks in pair]
        track_findings = [];known_difference=False;metadata_unknown=False
        if a is None or b is None:
            track_findings.append('Track absent from ' + ('left' if a is None else 'right') + ' capture.')
        else:
            for field in ('encoding', 'rate_kbps'):
                if a[field] is None or b[field] is None:
                    track_findings.append(field + ': metadata unavailable in at least one capture.')
                    metadata_unknown=True
                elif a[field] != b[field]:
                    track_findings.append(field + ': differs.')
                    known_difference=True
            if [r['id'] for r in a['sectors']] != [r['id'] for r in b['sectors']]:
                track_findings.append('Recorded sector order differs.')
                known_difference=True
            if a['findings'] or b['findings']:
                track_findings.append('Recorded track findings exist; inspect both source observations.')
        metadata = [{k:v for k,v in track.items() if k != 'sectors'} if track else None for track in (a,b)]
        track_status=('absent' if a is None or b is None else 'different' if known_difference else 'metadata_unavailable' if metadata_unknown else 'equal')
        results.append(dict(kind='track', address=list(address), status=track_status,
                            findings=track_findings, metadata=metadata, sector_counts=[len(track['sectors']) if track else 0 for track in (a,b)]))
        sectors = []
        for track in (a,b):
            groups = defaultdict(list)
            if track:
                for row in track['sectors']:
                    groups[tuple(row['id'])].append(row)
            sectors.append(groups)
        for identity in sorted(sectors[0].keys() | sectors[1].keys()):
            rows = [groups.get(identity, []) for groups in sectors]
            evidence = [list(map(sector_summary, group)) for group in rows]
            entry = dict(kind='sector', address=list(address), id=list(identity), observations=evidence)
            if any(len(group)>1 or any(row['missing_id'] or row.get('duplicate_copy') for row in group) for group in rows):
                results.append(dict(entry, status='ambiguous', findings=['Duplicate or absent sector IDs; observations are not paired.']))
                continue
            x,y = [group[0] if group else None for group in rows]
            if x is None or y is None:
                findings = ['Sector record absent from ' + ('left' if x is None else 'right') + ' capture.']
                status = 'absent'
            else:
                findings = [];known_difference=False;metadata_unknown=False
                for key in ('size','available','crc_error','deleted'):
                    if x[key]!=y[key]:
                        findings.append(key+': differs.');known_difference=True
                for key in ('archive_checksum','td0_flags'):
                    if (key in x)!=(key in y):
                        findings.append(key+': metadata unavailable in one container.');metadata_unknown=True
                    elif x.get(key)!=y.get(key):
                        findings.append(key+': differs.');known_difference=True
                if not x['available'] or not y['available']:
                    findings.append('Payload unavailable; byte equality cannot be established.')
                    status = 'unavailable'
                else:
                    if x['payload'] != y['payload']:
                        findings.append('Payload bytes differ.');known_difference=True
                    status = 'different' if known_difference else 'metadata_unavailable' if metadata_unknown else 'equal'
                if x['findings'] or y['findings']:
                    findings.append('Recorded findings exist; byte equality does not establish reliable contents.')
            results.append(dict(entry,status=status,findings=findings))
    return results


def public_row(row, compact=False):
    if row['kind']!='track' or 'observations' not in row:
        return row
    groups=row['observations']
    rendered=[]
    for group in groups:
        tracks=[]
        for track in group[:8] if compact else group:
            item={key:value for key,value in track.items() if key!='sectors'}
            sectors=track['sectors'][:8] if compact else track['sectors']
            item['sectors']=list(map(sector_summary,sectors))
            item['sector_count']=len(track['sectors'])
            tracks.append(item)
        rendered.append(tracks)
    return {key:value for key,value in row.items() if key!='observations'} | {
        'track_counts':list(map(len,groups)),
        'sector_counts':[sum(len(track['sectors']) for track in group) for group in groups],
        'recorded_tracks':rendered}


def report(sources, results):
    return dict(schema='cpmwb.physical-comparison.v1', sources=sources,
                coverage='Original IMD/TD0 capture observations only. Unsaved working-image changes are not included.',
                limitations=['No repair, merge, or write is performed.',
                             'Missing payloads are never filled. Duplicate or absent IDs are not paired.',
                             'Compressed TD0 track boundaries and encoding/rate metadata are unavailable in this inventory; tracks are not paired or guessed.',
                             'Equal available bytes do not establish capture integrity or filesystem equality.'],
                counts=dict(Counter(row['status'] for row in results)), results=[public_row(row) for row in results])
