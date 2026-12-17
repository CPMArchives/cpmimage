# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only DMK observations. Never used to choose a filesystem or write bytes."""
from binascii import crc_hqx
from collections import Counter
import re

HEADER = 16
TABLE = 128
SYNC = b'\xa1' * 3
MFM_MARK = re.compile(SYNC + b'[\xf8-\xfb]')
MARKS = (0xf8, 0xf9, 0xfa, 0xfb)


def _record(window, address, entry, base, length, flags):
    """Window ends at the next ID pointer, or earlier if the track is short."""
    index, pointer = entry
    offset = pointer & 0x3fff
    mfm = bool(pointer & 0x8000)
    step = 1 if mfm or flags & 0xc0 else 2
    evidence = dict(pointer_index=index, pointer=pointer, track_offset=offset,
                    track_start=base, encoding='MFM' if mfm else 'FM', byte_stride=step,
                    id_crc='Unavailable', data_crc='Unavailable')
    notes = []
    row = dict(id=[None, None, None], missing_id=True, size=None, payload=b'',
               available=False, crc_error=False, deleted=False, findings=notes, dmk=evidence)
    if pointer & 0x4000:
        notes.append('Reserved pointer bit set')
    if not TABLE <= offset < length:
        notes.append('ID pointer outside track data')
        return row
    if window is None:
        notes.append('Repeated ID pointer, no independent sector')
        return row

    def position(i):
        return base + TABLE + (offset - TABLE + i * step) % (length - TABLE)

    def pairs_match(start, end):
        return step == 1 or window[start*2:end*2:2] == window[start*2+1:end*2:2]

    def check_crc(name, record):
        prefix = SYNC if mfm else b''
        bad = crc_hqx(prefix + record, 0xffff) != 0
        evidence[name + '_crc_stored'] = record[-2:].hex()
        evidence[name + '_crc'] = 'Mismatch' if bad else 'Valid'
        if bad:
            notes.append(('ID' if name == 'id' else 'Data') + ' CRC mismatch')
            row['crc_error'] = True

    evidence['id_offset'] = position(0)
    if len(window) < 7 * step:
        notes.append('Incomplete sector ID')
        return row
    if window[0] != 0xfe:
        notes.append('Pointer does not reference an FE ID mark')
        return row
    if not pairs_match(0, 7):
        notes.append('Doubled FM bytes disagree in sector ID')
        return row
    # Decode only complete pairs. A final unmatched byte is never a substitute.
    logical = window[:len(window) // step * step:step]
    row.update(id=list(logical[1:4]), missing_id=False)
    evidence['size_code'] = logical[4]
    check_crc('id', logical[:7])
    if row['id'][:2] != address:
        notes.append('Recorded cylinder or head differs from track')
    if logical[4] > 6:
        notes.append('Unsupported sector size code')
        return row
    size = row['size'] = 128 << logical[4]
    # MFM has a sync prefix. FM lacks one, so limit the search to the ID gap.
    if mfm:
        match = MFM_MARK.search(logical, 7)
        mark = match.end() - 1 if match else -1
    else:
        mark = next((i for i in range(7, min(len(logical), 7 + 64)) if logical[i] in MARKS), -1)
    if mark < 0:
        notes.append('No data mark found before the search limit')
        return row
    start = mark + 1
    end = start + size
    if not pairs_match(mark, min(end + 2, len(logical))):
        notes.append('Doubled FM bytes disagree in data record')
        return row
    value = logical[mark]
    row['deleted'] = value == 0xf8
    if row['deleted']:
        notes.append('Deleted data mark')
    elif value != 0xfb:
        notes.append(f'Nonstandard data mark 0x{value:02X}')
    payload = logical[start:end]
    row.update(payload=payload, available=len(payload) == size)
    evidence.update(data_mark=value, mark_offset=position(mark), stored_bytes=len(payload),
                    data_offset=position(start) if payload else None,
                    wraps=offset + min(len(logical), end + 2) * step > length)
    if len(payload) != size:
        notes.append(f'Incomplete payload ({len(payload)} of {size} bytes)')
    elif len(logical) < end + 2:
        notes.append('Incomplete data CRC')
    else:
        check_crc('data', logical[mark:end+2])
    if evidence['wraps']:
        notes.append('Record wraps within this track')
    return row


def _track(data, address, base, length, flags):
    notes, rows = [], []
    track = dict(address=address, sectors=rows, findings=notes)
    if len(data) < length:
        notes.append(f'Incomplete track ({len(data)} of {length} bytes)')
    if len(data) < TABLE:
        notes.append('ID pointer table unavailable or incomplete')
        return track
    entries = []
    for i in range(0, TABLE, 2):
        pointer = int.from_bytes(data[i:i+2], 'little')
        if not pointer:
            if any(data[i+2:TABLE]):
                notes.append('Nonzero entries after the pointer table terminator were ignored')
            break
        entries.append((i // 2, pointer))
    if not entries:
        notes.append('No sector IDs recorded')
        return track
    offsets = [p & 0x3fff for _, p in entries]
    if offsets != sorted(offsets):
        notes.append('ID pointers out of order. Showing track offsets in ascending order.')
    # Physical boundaries are independent of table order. A repeated offset
    # cannot supply another copy, but keep its pointer visible.
    valid = sorted({o for o in offsets if TABLE <= o < length})
    windows = {}
    for i, offset in enumerate(valid):
        if i + 1 < len(valid):
            window = data[offset:valid[i+1]]
        else:
            window = data[offset:]
            if len(data) == length:
                window += data[TABLE:valid[0]]
        windows[offset] = window
    for entry in sorted(entries, key=lambda e: e[1] & 0x3fff):
        window = windows.pop(entry[1] & 0x3fff, None)
        rows.append(_record(window, address, entry, base, length, flags))
    ids = Counter(tuple(row['id']) for row in rows if not row['missing_id'])
    for row in rows:
        if ids[tuple(row['id'])] > 1:
            row['findings'].append('Duplicate sector ID')
    return track


def dmk_inventory(data):
    """Inspect declared tracks only. No physical-drive or extended-format access."""
    notes = []
    summary = dict(findings=notes)
    if len(data) < HEADER:
        notes.append('Incomplete DMK header.')
        return [], summary
    length = int.from_bytes(data[2:4], 'little')
    cylinders, flags = data[1], data[4]
    heads = 1 if flags & 0x10 else 2
    summary.update(cylinders=cylinders, heads=heads, track_bytes=length, flags=flags,
                   write_protected=data[0] == 255 if data[0] in (0, 255) else None)
    if data[0] not in (0, 255):
        notes.append('Unknown write protection flag.')
    if any(data[12:16]) or flags & 0x2f or any(data[5:12]):
        notes.append('Unsupported DMK header extension. Only original bytes are available.')
        return [], summary
    if not cylinders or not TABLE < length <= 0x4000:
        notes.append('Invalid DMK cylinder count or track length.')
        return [], summary
    expected = HEADER + cylinders * heads * length
    if len(data) != expected:
        notes.append(f'DMK header implies {expected} bytes. The file contains {len(data)} bytes.')
    tracks = []
    for n in range(cylinders * heads):
        base = HEADER + n * length
        address = list(divmod(n, heads))
        tracks.append(_track(data[base:base+length], address, base, length, flags))
    return tracks, summary


def inspection_reason(tracks, summary):
    """Give the opening notice a concrete example without inferring a layout."""
    if summary['findings']:
        return summary['findings'][0]
    for track in tracks:
        c, h = track['address']
        if track['findings']:
            return f"Track {c}/{h} — {track['findings'][0]}."
        for row in track['sectors']:
            if row['findings']:
                return f"Track {c}/{h} — {row['findings'][0]}."
            if row['dmk']['encoding'] == 'FM':
                return f'Track {c}/{h} contains FM sectors. DMK file access requires MFM.'
    return 'No verified CP/M layout was found.'
