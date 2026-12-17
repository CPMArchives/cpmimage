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
    from td0_legacy import is_legacy,expand
    if is_legacy(data):data=expand(data)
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


def inspection_inventory(data, container, directory, native):
    """Original observations for inspection and comparison, never filesystem mapping."""
    if container == 'dmk':
        from dmk_inspection import dmk_inventory
        return dmk_inventory(data)
    if container == 'jv3':
        return jv3_inventory(data)
    return inventory(data, container, directory, native), {}


def comparison_inventory(data, path, directory, native):
    """Keep extension-only formats out of filesystem and layout trials."""
    suffix = path.suffix.lower()
    if suffix in ('.dmk', '.jv3'):
        container = suffix[1:]
    elif data.startswith(b'IMD '):
        container = 'imd'
    elif data[:2] in (b'TD', b'td'):
        container = 'td0'
    else:
        raise ValueError('Choose an IMD, TD0, JV3 or DMK capture. JV3 and DMK require explicit file extensions.')
    tracks, summary = inspection_inventory(data, container, directory, native)
    if not tracks:
        findings = summary.get('findings', [])
        raise ValueError(findings[0] if findings else f'No recorded tracks in {path.name}.')
    if container in ('dmk', 'jv3'):
        for track in tracks:
            # A track can contain both FM and MFM. Never infer a data rate.
            modes = {row[container]['encoding'] for row in track['sectors'] if not row['missing_id']}
            track.update(encoding='Mixed' if len(modes) > 1 else next(iter(modes), None),
                         rate_kbps=None, order_basis='descriptor' if container == 'jv3' else 'track_offset')
    return container, tracks, summary


def jv3_inventory(data):
    """Decode at most two JV3 descriptor blocks in file order (Tim Mann, dskspec)."""
    tracks = {}
    counts = Counter()
    blocks, issues = [], []
    summary = dict(blocks=blocks, findings=issues, write_protected=None)
    position = 0
    for number in (1, 2):
        start = position
        if start + 8704 > len(data):
            issues.append(f'Truncated JV3 header {number} at byte {start}.')
            break
        flag = data[start + 8703]
        block = dict(header_offset=start, flag=flag, stored_free_bytes=0, free_slots=0)
        blocks.append(block)
        if number == 1 and flag in (0, 255):
            summary['write_protected'] = flag == 0
        elif flag != 255:
            issues.append(f'Unexpected JV3 header {number} flag 0x{flag:02X}.')
        position += 8704
        # Free slots before later data consume storage. Trailing free slots
        # can be omitted at EOF. Never search payloads for another header.
        for offset in range(start, start + 8703, 3):
            cylinder, sid, flags = data[offset:offset + 3]
            if cylinder == 255:
                if sid != 255 or flags & 0xfc != 0xfc:
                    issues.append(f'Invalid free descriptor at byte {offset}. Later offsets are uncertain.')
                    break
                size = (512, 1024, 128, 256)[flags & 3]
                stored = max(0, min(size, len(data) - position))
                block['free_slots'] += 1
                block['stored_free_bytes'] += stored
                if 0 < stored < size:
                    issues.append(f'Truncated free slot at byte {position}.')
                position += size
                continue

            head = (flags >> 4) & 1
            mfm = bool(flags & 0x80)
            encoding = 'MFM' if mfm else 'FM'
            marks = (0xfb, 0xf8, None, None) if mfm else (0xfb, 0xfa, 0xf9, 0xf8)
            mark = marks[(flags >> 5) & 3]
            size = (256, 128, 1024, 512)[flags & 3]
            payload = data[position:position + size]
            notes = []
            if mark is None:
                notes.append('Invalid MFM data mark')
            elif mark == 0xf8:
                notes.append('Deleted data mark')
            elif mark != 0xfb:
                notes.append(f'User-defined data mark 0x{mark:02X}')
            if flags & 8:
                notes.append('Recorded CRC error')
            if flags & 4:
                notes.append('Non-IBM flag, stored bytes only')
            if len(payload) != size:
                notes.append(f'Truncated payload ({len(payload)} of {size} bytes)')
            track = tracks.setdefault((cylinder, head), dict(address=[cylinder, head], sectors=[], findings=[]))
            counts[cylinder, head, sid] += 1
            evidence = dict(block=number, descriptor_offset=offset, data_offset=position,
                            flags=flags, data_mark=mark, encoding=encoding, stored_bytes=len(payload),
                            declared_bytes=size)
            track['sectors'].append(dict(id=[cylinder, head, sid], size=size, payload=payload,
                                         available=len(payload) == size, crc_error=bool(flags & 8),
                                         deleted=mark == 0xf8, missing_id=False, findings=notes, jv3=evidence))
            position += size
        else:
            if position >= len(data):
                break
            if number == 2:
                issues.append(f'Uninterpreted bytes after two JV3 blocks at byte {position}.')
            continue
        break  # Malformed free descriptor

    for track in tracks.values():
        for row in track['sectors']:
            if counts[tuple(row['id'])] > 1:
                row['findings'].append('Duplicate sector ID')
    return list(tracks.values()), summary


def sector_summary(row):
    if row is None:
        return None
    return {key: value for key, value in row.items() if key != 'payload'} | {'sha256': sha(row['payload']) if row['available'] else None}


def _sector_metadata(row):
    """Compare record properties, excluding container offsets and pointer locations."""
    if 'dmk' in row:
        info = row['dmk']
        return {'Sector encoding': info['encoding'], 'Data mark': info.get('data_mark'),
                'ID CRC': info['id_crc'], 'Data CRC': info['data_crc']}
    if 'jv3' in row:
        info = row['jv3']
        return {'Sector encoding': info['encoding'], 'Data mark': info['data_mark'],
                'Non-IBM flag': bool(info['flags'] & 4)}
    return {}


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
            track_findings.append('Track absent from Capture ' + ('A' if a is None else 'B') + '.')
        else:
            for field in ('encoding', 'rate_kbps'):
                if a[field] is None or b[field] is None:
                    track_findings.append(field + ': metadata unavailable in at least one capture.')
                    metadata_unknown=True
                elif a[field] != b[field]:
                    track_findings.append(field + ': differs.')
                    known_difference=True
            descriptors = [t.get('order_basis') == 'descriptor' for t in (a, b)]
            if descriptors[0] != descriptors[1]:
                track_findings.append('JV3 descriptor order cannot establish physical sector order.')
                metadata_unknown = True
            elif [r['id'] for r in a['sectors']] != [r['id'] for r in b['sectors']]:
                track_findings.append('JV3 descriptor order differs.' if descriptors[0] else 'Recorded sector order differs.')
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
        for identity in sorted(sectors[0].keys() | sectors[1].keys(),
                               key=lambda ids: tuple(-1 if n is None else n for n in ids)):
            rows = [groups.get(identity, []) for groups in sectors]
            evidence = [list(map(sector_summary, group)) for group in rows]
            entry = dict(kind='sector', address=list(address), id=list(identity), observations=evidence)
            if any(len(group)>1 or any(row['missing_id'] or row.get('duplicate_copy') for row in group) for group in rows):
                results.append(dict(entry, status='ambiguous', findings=['Duplicate or absent sector IDs; observations are not paired.']))
                continue
            if any(row.get('dmk', {}).get('id_crc') == 'Mismatch' for group in rows for row in group):
                results.append(dict(entry, status='ambiguous', findings=['DMK ID CRC mismatch. The address is uncertain and observations remain unpaired.']))
                continue
            x,y = [group[0] if group else None for group in rows]
            if x is None or y is None:
                findings = ['Sector record absent from Capture ' + ('A' if x is None else 'B') + '.']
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
                left_fields, right_fields = _sector_metadata(x), _sector_metadata(y)
                # IMD and ordinary TD0 supply encoding for the entire track.
                # Compare it to the individual DMK or JV3 record on a mixed track.
                if left_fields or right_fields:
                    left_fields.setdefault('Sector encoding', a['encoding'])
                    right_fields.setdefault('Sector encoding', b['encoding'])
                unknown = []
                for key in sorted(left_fields.keys() | right_fields.keys()):
                    values = left_fields.get(key), right_fields.get(key)
                    if None in values or 'Unavailable' in values:
                        unknown.append(key)
                    elif values[0] != values[1]:
                        findings.append(f'{key} differs.')
                        known_difference = True
                if unknown:
                    findings.append('Unavailable in one or both recordings — ' + ', '.join(unknown) + '.')
                    metadata_unknown = True
                if not x['available'] or not y['available']:
                    findings.append('Payload unavailable; byte equality cannot be established.')
                    status = 'unavailable'
                else:
                    entry['payload_equal'] = x['payload'] == y['payload']
                    if not entry['payload_equal']:
                        findings.append('Payload bytes differ.');known_difference=True
                    elif known_difference or metadata_unknown:
                        findings.append('The recorded payload bytes match.')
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
                coverage='Original capture observations only. Unsaved working-image changes are not included.',
                limitations=['No repair, merge, or write is performed.',
                             'Missing payloads are never filled. Duplicate or absent IDs are not paired.',
                             'JV3 descriptor order does not establish physical order. DMK records with a bad ID CRC remain unpaired.',
                             'Compressed TD0 track boundaries and encoding/rate metadata are unavailable in this inventory; tracks are not paired or guessed.',
                             'Equal available bytes do not establish capture integrity or filesystem equality.'],
                counts=dict(Counter(row['status'] for row in results)), results=[public_row(row) for row in results])


def _intact(sector):
    return (sector['available'] and len(sector['payload']) == sector['size']
            and not (sector['crc_error'] or sector['deleted'] or sector['missing_id']
                     or sector['duplicate_copy'] or sector.get('td0_flags'))
            and sector.get('archive_checksum', 'Pass') == 'Pass')


def mixed_mapping_notice(view, tracks):
    if view.get('recorded_parameter_conflicts') or view.get('directory_completeness_confirmed') is False:
        return 'Block links unavailable. Recorded disk parameters conflict with this interpretation.'
    if view.get('excluded_tracks') or view.get('excluded_observations') or view.get('unmapped_tracks'):
        return 'Block links unavailable. This filesystem view excludes some original observations.'
    if view.get('sector_id_units') or view.get('recorded_sector_units'):
        return 'Block links unavailable. CP/M sector units differ from the recorded sectors.'
    if any(track.get('ambiguous_track') for track in tracks):
        return 'Block links unavailable. The original track boundaries are ambiguous.'
    return 'Block links unavailable. The captured sectors cannot be uniquely matched to every CP/M block.'


class MixedPhysicalMap:
    """Translate allocation blocks both ways without changing archive scan order."""

    def __init__(self, sequence, first, order, geometry, unique):
        self.body = sequence[first:]
        self.order = order
        self.inverse = {slot: logical for logical, slot in enumerate(order)}
        self.by_index = {}
        start = 0
        for n, (index, rows, base, size) in enumerate(sequence):
            self.by_index[index] = (n - first, start, base, size)
            start += len(rows) * size
        self.size = geometry['sector_size']
        self.boot = geometry['boot_sectors']
        self.prefix = geometry['offset']
        self.block_size = geometry.get('block_size', 0)
        self.directory_blocks = geometry.get('directory_blocks', 0)
        self.entries = geometry.get('directory_entries', 0)
        self.block_count = 0
        if unique and self.block_size > 0 and self.block_size % self.size == 0:
            capacity = (len(self.body) * len(order) - self.boot) * self.size // self.block_size
            count = geometry.get('allocation_blocks', capacity)
            if (0 < self.directory_blocks <= count <= capacity
                    and 0 < self.entries * 32 <= self.directory_blocks * self.block_size):
                self.block_count = count

    def _link(self, logical):
        track, offset = divmod(logical, len(self.order))
        index, rows, _, _ = self.body[track]
        slot = self.order[offset]
        scan, sector = rows[slot]
        c, h, sid = sector['id']
        return dict(track_index=index, sector_index=scan, cylinder=c, head=h, id=sid,
                    payload_offset=self.prefix + (track * len(self.order) + slot) * self.size)

    def directory(self):
        location = self._link(self.boot)
        location.update(sector_id=location.pop('id'), prefix_bytes=self.prefix,
                        reserved_bytes=self.boot * self.size,
                        directory_offset=self.prefix + self.boot * self.size)
        return location

    def block(self, number):
        if not 0 <= number < self.block_count:
            return None
        count = self.block_size // self.size
        first = self.boot + number * count
        return [self._link(first + i) for i in range(count)]

    def describe(self, index, sid):
        """Called only for a validated observation from the original inventory."""
        track, start, base, size = self.by_index[index]
        slot = sid - base
        result = dict(payload_offset=start + slot * size, size=size)
        if track < 0:
            return dict(result, region='prefix')
        logical = track * len(self.order) + self.inverse[slot]
        result.update(logical_sector=logical)
        if logical < self.boot:
            return dict(result, region='reserved')
        relative = (logical - self.boot) * size
        block, offset = divmod(relative, self.block_size)
        if block >= self.block_count:
            return dict(result, region='tail')
        result.update(block=block, block_offset=offset)
        if block >= self.directory_blocks:
            return dict(result, region='data')
        if relative >= self.entries * 32:
            return dict(result, region='directory_padding')
        return dict(result, region='directory', first_slot=relative // 32,
                    last_slot=min(self.entries, (relative + size) // 32) - 1)


def mixed_physical_map(tracks, view, geometry, raw):
    """Prove the whole translation against the private decoded byte stream."""
    from extent_evidence import sector_order
    if (not tracks or view.get('kind') != 'mixed_boot_prefix'
            or view.get('order') not in ('alternating', 'side_major')
            or view.get('directory_completeness_confirmed') is False
            or any(view.get(key) for key in ('excluded_tracks', 'excluded_observations',
                     'recorded_parameter_conflicts', 'linked_capture', 'recorded_sector_units',
                     'sector_id_units', 'unmapped_tracks'))):
        return None
    size, spt = geometry['sector_size'], geometry['sectors_per_track']
    boot, prefix = geometry['boot_sectors'], geometry['offset']
    first = len(tracks) - geometry['tracks']
    if (not 0 < first < len(tracks) or prefix <= 0 or prefix != view['prefix_bytes']
            or not 0 <= boot < geometry['tracks'] * spt or boot % spt
            or len(raw) != prefix + geometry['tracks'] * size * spt):
        return None
    heads = 1 + max(t['address'][1] for t in tracks)
    if heads not in (1, 2) or len(tracks) % heads:
        return None
    indexed = []
    for i, track in sorted(enumerate(tracks), key=lambda pair: pair[1]['address']):
        if (track['address'] != list(divmod(len(indexed), heads)) or not track['sectors']
                or track.get('ambiguous_track') or track['findings']):
            return None
        rows = sorted(enumerate(track['sectors']), key=lambda pair: pair[1]['id'][2])
        base = rows[0][1]['id'][2]
        width = rows[0][1]['size']
        for slot, (_, sector) in enumerate(rows):
            if (sector['id'] != track['address'] + [base + slot]
                    or sector['size'] != width or not _intact(sector)):
                return None
        indexed.append((i, rows, base, width))

    def matches(sequence):
        position = 0
        for n, (_, rows, base, width) in enumerate(sequence):
            if n == first and position != prefix:
                return None
            if n >= first and (len(rows) != spt or width != size or base != sequence[first][2]):
                return None
            for _, sector in rows:
                if not raw.startswith(sector['payload'], position):
                    return None
                position += sector['size']
        return position == len(raw)

    alternate = indexed[::2] + indexed[1::2] if heads == 2 else indexed
    if view['order'] == 'side_major':
        indexed, alternate = alternate, indexed
    if not matches(indexed):
        return None
    order = sector_order(geometry)
    if not order:
        return None
    # Identical byte streams can share the directory address yet differ elsewhere.
    ambiguous = heads == 2 and len(indexed) > 2 and matches(alternate)
    directory_track = first + boot // spt
    if ambiguous and indexed[directory_track][0] != alternate[directory_track][0]:
        return None
    return MixedPhysicalMap(indexed, first, order, geometry, not ambiguous)


def mixed_density_prefix(tracks):
    """One recorded FM track at 0/0, followed by a uniform MFM region.

    Test physical addresses, independent of archive order. No inferred tracks,
    side traversal, nominal track lengths or CP/M reservation counts.
    """
    if not tracks or len(tracks) < 3:
        return None
    ordered = sorted(tracks, key=lambda t: t['address'])
    heads = 1 + max(t['address'][1] for t in ordered)
    if heads not in (1, 2) or len(ordered) % heads:
        return None
    for index, track in enumerate(ordered):
        sectors = track['sectors']
        if (track['address'] != list(divmod(index, heads)) or not sectors
                or track.get('ambiguous_track') or track['findings'] or not track.get('rate_kbps')
                or track.get('encoding') != ('FM' if index == 0 else 'MFM')):
            return None
        size = sectors[0]['size']
        ids = sorted(s['id'][2] for s in sectors)
        if ids != list(range(ids[0], ids[0]+len(ids))):
            return None
        if any(s['id'][:2] != track['address'] or s['size'] != size or not _intact(s) for s in sectors):
            return None
        shape = dict(sector_size=size, sectors_per_track=len(ids), first_id=ids[0],
                     rate_kbps=track['rate_kbps'], track_bytes=size*len(ids))
        if index == 0:
            fm = shape
        elif index == 1:
            mfm = shape
        elif shape != mfm:
            return None
    return dict(fm=fm, mfm=mfm, body_tracks=len(ordered)-1, heads=heads,
                summary=f"Track 0/0 uses FM ({fm['sectors_per_track']} × {fm['sector_size']} = "
                        f"{fm['track_bytes']:,} bytes). The other {len(ordered)-1} tracks use MFM "
                        f"({mfm['sectors_per_track']} × {mfm['sector_size']} bytes per track). "
                        "22DISK SKIP is a hypothesis. CP/M may reserve more space.")


def recorded_numbering(tracks):
    """Describe observed cylinder labels only. Never produce a filesystem mapping."""
    if not tracks or len(tracks) % 2:
        return None
    count = len(tracks) // 2
    # A single cylinder cannot distinguish the two patterns. IDs are bytes.
    if not 2 <= count <= 128:
        return None
    addresses = {tuple(track['address']) for track in tracks}
    if addresses != {(c, h) for c in range(count) for h in (0, 1)}:
        return None
    first = tracks[0]['sectors']
    if not first:
        return None
    base = min(s['id'][2] for s in first)
    ids = set(range(base, base + len(first)))
    size = first[0]['size']
    mode = tracks[0]['encoding'], tracks[0]['rate_kbps']
    columbia = even_odd = True
    for track in tracks:
        c, h = track['address']
        sectors = track['sectors']
        if (track.get('ambiguous_track') or track['findings']
                or (track['encoding'], track['rate_kbps']) != mode
                or len(sectors) != len(ids) or {s['id'][2] for s in sectors} != ids):
            return None
        for sector in sectors:
            recorded_c, recorded_h, _ = sector['id']
            if recorded_h != h or sector['size'] != size or not _intact(sector):
                return None
            columbia &= recorded_c == c + h * count
            even_odd &= recorded_c == 2 * c + h
            if not (columbia or even_odd):
                return None
    if columbia:
        pattern = 'COLUMBIA'
        ranges = f'head 0 records 0–{count-1} and head 1 records {count}–{2*count-1}'
    else:
        pattern = 'EVEN-ODD'
        ranges = f'head 0 records even numbers 0–{2*count-2} and head 1 records odd numbers 1–{2*count-1}'
    headers = len(tracks) * len(first)
    return dict(pattern=pattern, observed_cylinders=count, sector_headers=headers,
                summary=f'{pattern} numbering across {headers} sector headers. On the observed cylinders, '
                        f'{ranges}. CP/M traversal remains undetermined.')


def inspector_view(tracks, source, request, differences, *, summary=None):
    """Full original-source inventory with positional record identities, not guessed joins."""
    import base64
    container = source['container']
    order = {'jv3': 'descriptor', 'dmk': 'track_offset'}.get(container, 'scan')
    origin=dict(source,name=Path(source['path']).name,sector_order=order)
    if 'track_index' not in request:
        rows=[dict(cylinder=t['address'][0],head=t['address'][1],sector_count=len(t['sectors']),map_states=[3 if not s['available'] else 2 if s.get('crc_error') else 4 if s.get('deleted') else 1 for s in t['sectors']]) for t in tracks]
        focus={}
        if 'row' in request:
            index=request['row']
            if type(index) is not int or not 0<=index<len(differences):raise ValueError('Select a comparison difference.')
            difference=differences[index]
            matches=[i for i,t in enumerate(tracks) if t['address']==difference['address']]
            focus=dict(track_index=matches[0] if len(matches)==1 else -1,id=difference.get('id',[]))
            if not matches:focus['note']='This track was not recorded in this capture. The complete source inventory is still available.'
            elif len(matches)>1:focus['note']='Several recorded tracks share this address. Choose a track explicitly; observations are not paired.'
            elif tracks[matches[0]].get('ambiguous_track'):focus['note']='Original track boundaries are ambiguous in this inventory. Recorded observations remain separate.'
        result=dict(source=origin,tracks=rows,focus=focus)
        if summary:
            result[container + '_summary'] = summary
            return result
        numbering = recorded_numbering(tracks)
        if numbering:
            result['recorded_numbering'] = numbering
        density = mixed_density_prefix(tracks)
        if density:
            result['mixed_density'] = density
        if source['container']=='imd' and tracks:
            modes=sorted({(0 if t['encoding']=='FM' else 3)+(500,300,250).index(t['rate_kbps']) for t in tracks})
            result['imd_summary']=dict(cylinders=max(t['address'][0] for t in tracks)+1,heads=max(t['address'][1] for t in tracks)+1,
                                       modes=modes,data_rates_kbps=sorted({t['rate_kbps'] for t in tracks}),
                                       estimated_max_track_bytes=max(sum(s['size']+85 for s in t['sectors'])+85 for t in tracks))
        return result
    index=request['track_index']
    if type(index) is not int or not 0<=index<len(tracks):raise ValueError('Choose a recorded track.')
    track=tracks[index]
    if 'track' in request and request['track']!=track['address']:raise ValueError('The track identity does not match the selected record.')
    if 'sector_index' in request:
        sector_index=request['sector_index']
        if type(sector_index) is not int or not 0<=sector_index<len(track['sectors']):raise ValueError('Choose a recorded sector observation.')
        sector=track['sectors'][sector_index]
        result = dict(data=base64.b64encode(sector['payload']).decode('ascii'), available=sector['available'],
                      id=sector['id'], address=track['address'], findings=sector['findings'], source=origin)
        if summary:
            result[container] = sector[container]
            result.update(read_only=True, partial=bool(sector['payload']) and not sector['available'])
        return result
    sectors=[]
    for sector in track['sectors']:
        notes=list(sector['findings'])
        if sector.get('archive_checksum')=='Mismatch':notes.append('Archive checksum mismatch')
        sectors.append(dict(id=sector['id'][2],recorded_id=sector['id'],missing_id=sector['missing_id'],size=sector['size'],
                            density=sector[container]['encoding'] if summary else track.get('encoding') or 'Unavailable',
                            status='; '.join(notes) or ('Recorded payload' if sector['available'] else 'Payload unavailable')))
    findings=list(track['findings'])
    if track.get('rate_kbps') is not None:findings.insert(0,str(track['rate_kbps'])+' kbps')
    if track.get('ambiguous_track'):findings.append('Original track boundaries are ambiguous; no observations have been joined.')
    result=dict(source=origin,track=track['address'],sectors=sectors,track_findings=findings)
    if source['container']=='imd' and track.get('rate_kbps') in (500,300,250):
        result['mode']=(0 if track['encoding']=='FM' else 3)+(500,300,250).index(track['rate_kbps'])
    return result
