# SPDX-License-Identifier: GPL-3.0-or-later
"""Review individual 22DISK and annotated diskdefs blocks in the editor.

Never used for automatic catalogue or image-sidecar discovery. The original
selected block travels with the draft in the existing import_source field.
"""
import re
from uuid import uuid4

from catalogue import (CatalogueError, DefinitionImport, ImportDiagnostic,
                       MAX_CATALOGUE_BYTES, import_definition)
from container_mapping import side_track_orders

HEADERS = {'BEGIN': '22DISK', 'SYSTEM': '22DISK', 'DISKDEF': 'diskdefs'}
EXTENSIONS = {'SIDES', 'DATARATE', 'FM', 'SECBASE', 'SKIP', 'HEADS', 'CYLINDERS'}
HISTORICAL_KEYS = EXTENSIONS | {'BEGIN', 'SYSTEM'}
ORDERS = {'ALT': 'alternating', 'SIDES': 'alternating',
          'OUTOUT': 'side_major', 'EAGLE': 'side_major',
          'OUTBACK': 'outback', 'CYLINDERS': 'outback'}
MODES = {500: 0, 300: 1, 250: 2}
# LibDsk rate tokens and 22DISK controller clocks are different vocabularies.
RATES = {'SD': 250, 'DD': 300, 'HD': 500, 'ED': 1000}
SKIP_REASON = ('SKIP needs a capture. Inspect track 0/0 and the directory start '
               'before counting any additional reserved space.')


class ReviewOnly(CatalogueError):
    """A physical assertion cannot be safely represented as an active draft."""


def _syntax(line):
    return re.split('[;#]', line, maxsplit=1)[0].strip()


def index_blocks(text):
    """Index by position, never by identifier (reused across export sections)."""
    if not isinstance(text, str) or '\0' in text or len(text.encode()) > MAX_CATALOGUE_BYTES:
        raise CatalogueError('Choose a text definition file up to 2 MiB.')
    blocks = []
    active = None
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        words = _syntax(line).split(None, 2)
        if not words:
            continue
        key = words[0].upper()
        if key in HEADERS:
            if len(blocks) >= 4096:
                raise CatalogueError('More than 4096 definitions. Choose a smaller section.')
            active = dict(kind=HEADERS[key], line=n, end=None,
                          name=words[1][:160] if len(words) > 1 else '',
                          title=words[2][:160] if len(words) > 2 else '')
            blocks.append(active)
        elif active and key == 'END':
            active['end'] = n
            active = None
    return blocks


def _number(token, limit=65535):
    value = token.upper()
    if not re.fullmatch(r'(?:[0-9]+|[0-9A-F]+H|[01]+B)', value) or len(value) > 20:
        raise ReviewOnly(f'Invalid 22DISK number {token[:32]}.')
    base = {'H': 16, 'B': 2}.get(value[-1], 10)
    result = int(value if base == 10 else value[:-1], base)
    if result > limit:
        raise ReviewOnly(f'{token} exceeds the supported maximum of {limit}.')
    return result


def _profile(cylinders, heads, size, ids, order, rate, fm, complement=False):
    if not 1 <= cylinders <= 256 or heads not in (1, 2):
        raise ReviewOnly('Check cylinder and head counts. The editor supports 1–256 cylinders and one or two heads.')
    if rate not in MODES:
        raise ReviewOnly(f'The editor cannot represent a recording rate of {rate} kbps.')
    if order not in ORDERS:
        raise ReviewOnly(f'ORDER {order} needs a separately established traversal and recorded addresses.')
    if heads == 1 and ORDERS[order] != 'alternating':
        raise ReviewOnly('The requested side traversal requires two heads.')
    addresses = [(c, h) for c in range(cylinders) for h in range(heads)]
    if heads == 2 and cylinders > 1:
        addresses = dict(side_track_orders(addresses, include_outback=True))[ORDERS[order]]
    profile = dict(track_order=[list(pair) for pair in addresses],
                   default=dict(mode=MODES[rate] + (0 if fm else 3), size=size, sectors=ids))
    if complement:
        profile['complement_data'] = True
    return profile


def _draft(record, source, profile, notes):
    version = 3 if profile.get('complement_data') else 2
    if 'allocation_blocks' in record['definition']:
        version = 4
    if 'recorded_heads' in profile:
        version = 5
    record.update(layout=profile, schema_version=version,
                  import_source=dict(diskdefs_text=source))
    return DefinitionImport(record, tuple(ImportDiagnostic(1, 'layout_note', note) for note in notes))


def _annotated(source):
    values, lines = {}, []
    for n, line in enumerate(source.splitlines(keepends=True), 1):
        words = _syntax(line).split(None, 1)
        key = words[0].upper() if words else ''
        if key not in EXTENSIONS:
            lines.append(line)
            continue
        if key in values:
            raise ReviewOnly(f'Line {n} repeats {key}.')
        value = words[1].removeprefix('=').strip().upper() if len(words) == 2 else ''
        values[key] = value
        lines.append('\n')
    if not values:
        return import_definition(source)
    if values.get('SKIP') not in (None, 'NO', '0') or values.get('SIDES') == 'SKIP':
        raise ReviewOnly(SKIP_REASON)
    parsed = import_definition(''.join(lines))
    for finding in parsed.diagnostics:
        if finding.code != 'noncanonical_offset':
            raise ReviewOnly(f'Line {finding.line} — {finding.message}')
    record = parsed.record
    fields = record['definition']
    if fields['offset']['value'] or fields['libdsk_format']:
        raise ReviewOnly('An explicit physical layout conflicts with a RAW offset or LibDsk preset. Review them separately.')
    count, width = fields['tracks'], fields['sectrk']
    if not 1 <= width <= 256 or not 1 <= count <= 512:
        raise ReviewOnly('Logical track or sector count exceeds the physical profile limits.')
    order = values.get('SIDES', 'ALT')
    assumptions = []
    if 'HEADS' in values:
        heads = _number(values['HEADS'], 2)
    elif 'CYLINDERS' in values:
        cylinders = _number(values['CYLINDERS'], 256)
        if not cylinders or count % cylinders:
            raise ReviewOnly('Logical tracks must equal cylinders times heads.')
        heads = count // cylinders
    else:
        heads = 2 if 'SIDES' in values else 1
        assumptions.append(f'{heads} head(s)')
    if not heads or count % heads or ('CYLINDERS' in values and
                                      count != heads * _number(values['CYLINDERS'], 256)):
        raise ReviewOnly('Logical tracks must equal cylinders times heads.')
    if order not in ORDERS:
        raise ReviewOnly(f'Unknown or unsupported side order {order}. Review the recorded addresses separately.')
    if 'SIDES' not in values and heads == 2:
        assumptions.append('alternating heads')
    base = _number(values.get('SECBASE', '1'), 255)
    if base + width > 256:
        raise ReviewOnly('Sector IDs must fit in a byte.')
    if 'SECBASE' not in values:
        assumptions.append('first sector ID 1')
    rate = RATES.get(values.get('DATARATE', 'SD'))
    if rate not in MODES and rate is not None:
        raise ReviewOnly(f'Data rate {values["DATARATE"]} ({rate} kbps) is outside the editor recording modes.')
    if not rate or values.get('FM', 'NO') not in ('YES', 'NO'):
        raise ReviewOnly('Use datarate SD, DD, HD or ED and fm YES or NO.')
    if 'DATARATE' not in values:
        assumptions.append('250 kbps')
    if 'FM' not in values:
        assumptions.append('MFM')
    profile = _profile(count // heads, heads, fields['seclen'], list(range(base, base + width)),
                       order, rate, values.get('FM') == 'YES')
    notes = [f'Annotated diskdefs · {order} · {rate} kbps. Check the physical profile against the image.']
    if assumptions:
        notes.append('Review assumed values before use — ' + ', '.join(assumptions) + '.')
    return _draft(record, source, profile, notes)


def _parameters(lines):
    """Read labelled fields, including wrapped SIDE lists and split DPBs."""
    widths = dict(DENSITY=2, CYLINDERS=1, SIDES=1, SECTORS=2, SKEW=1, ORDER=1,
                  COMPLEMENT=0, SKIP=0, BSH=1, BLM=1, EXM=1, DSM=1, DRM=1,
                  AL0=1, AL1=1, OFS=1, SOFS=1)
    tokens = []
    for n, line in enumerate(lines, 2):
        words = _syntax(line).replace(',', ' ').upper().split()
        if words and words[0] != 'NOTE':
            tokens.extend((word, n) for word in words)
    p = {}
    i = 0
    while i < len(tokens):
        key, line = tokens[i]
        i += 1
        if key in p:
            raise ReviewOnly(f'Line {line} repeats {key}.')
        if key in ('SIDE1', 'SIDE2'):
            if 'SECTORS' not in p:
                raise ReviewOnly('Specify SECTORS before the SIDE lists.')
            width = 1 + _number(p['SECTORS'][0], 256)
        elif key in widths:
            width = widths[key]
        else:
            raise ReviewOnly(f'Line {line} has unsupported or extra field {key[:40]}.')
        if i + width > len(tokens):
            raise ReviewOnly(f'Line {line} has incomplete {key} values.')
        p[key] = [word for word, _ in tokens[i:i+width]]
        i += width
        if key == 'ORDER' and i < len(tokens) and tokens[i][0] == 'EVEN-ODD':
            p[key].append('EVEN-ODD')
            i += 1
    missing = sorted({'DENSITY', 'CYLINDERS', 'SIDES', 'SECTORS', 'SIDE1', 'BSH',
                      'BLM', 'EXM', 'DSM', 'DRM', 'AL0', 'AL1'} - p.keys())
    if missing:
        raise ReviewOnly('Missing fields — ' + ', '.join(missing) + '.')
    if ('OFS' in p) == ('SOFS' in p):
        raise ReviewOnly('Supply exactly one reservation, OFS in tracks or SOFS in sectors.')
    return p


def _skip_review(d, cylinders, heads, track_bytes, block, encoding, order):
    """Compare two reservation counts without assuming a size for track 0/0."""
    if 'OFS' not in d or not 0 < d['OFS'] < cylinders * heads:
        return SKIP_REASON
    ofs = d['OFS']
    remaining = cylinders * heads - ofs
    included = remaining * track_bytes // block
    extra = (remaining - 1) * track_bytes // block
    needed = d['DSM'] + 1
    summary = (f'SKIP · DSM requires {needed} blocks. With track 0/0 inside OFS {ofs}, '
               f'{included} fit. Counting it separately leaves {extra}. ')
    if needed > included:
        summary += 'Neither count fits. Check geometry, reservation and DSM. '
    elif needed > extra:
        summary += 'Only counting it inside OFS fits. '
    else:
        summary += 'Both counts fit. '
    if heads == 2 and order == 'EAGLE' and ofs == cylinders:
        return summary + 'OFS spans one side in EAGLE order. Check both head labels and the start of side two.'
    if encoding == 'FM':
        return summary + 'The data tracks also specify FM. Inspect track 0/0 and locate the directory.'
    if needed > included:
        return summary + 'Locate the directory on a capture before changing the definition.'
    offsets = f'{(ofs - 1) * track_bytes:,}'
    if needed <= extra:
        offsets += f' or {ofs * track_bytes:,}'
    return summary + f'Look for the directory {offsets} bytes past the end of track 0/0 on a capture.'


def _numbering_review(order, cylinders, labels, complement, total, available, block, tail):
    """Give a testable header prediction without selecting a CP/M traversal."""
    if labels != [0, 1] or not 2 <= cylinders <= 128:
        return (f'ORDER {order} needs a separate address check. The inspector compares '
                '2–128 cylinders with recorded heads 0 and 1.')
    recorded = cylinders + 1 if order == 'COLUMBIA' else 3
    detail = (f'ORDER {order}. In Physical Disk Inspector, check physical track 1/1 '
              f'for recorded cylinder/head {recorded}/1 on an IMD or TD0 capture. '
              'RAW lacks sector headers. Check CP/M traversal separately with a known file across both sides.')
    if complement:
        detail += ' Verify complemented data against known bytes.'
    if total > available:
        detail += (f' DSM requires {total} blocks, but {available} fit. '
                   f'The disk is short by {(total-available)*block-tail:,} bytes.')
    elif total < available:
        detail += f' DSM uses {total} of {available} complete blocks. Verify the limit on a system disk.'
    return detail


def _directory_extents(d, block, total, size):
    """Report independent DPB conflicts together. Never infer a replacement mask."""
    problems = []
    entries = d['DRM'] + 1
    mask = (d['AL0'] << 8) | d['AL1']
    directory = mask.bit_count()
    if max(d['AL0'], d['AL1']) > 255:
        problems.append('AL0/AL1 must each fit in one byte.')
    elif mask != 65536 - (65536 >> directory):
        problems.append(f'AL0/AL1 {mask:04X} must reserve consecutive blocks starting at block 0.')
    elif directory >= total:
        problems.append(f'AL0/AL1 {mask:04X} reserves {directory} of {total} blocks, leaving no file space.')
    elif directory * block < entries * 32:
        problems.append(f'AL0/AL1 {mask:04X} reserves {directory * block:,} bytes. '
                        f'{entries} directory entries need {entries * 32:,} bytes.')

    # Each directory entry has 16 bytes for block numbers. A smaller valid
    # extent mask can leave some pointers unused.
    pointers = 8 if total > 256 else 16
    capacity = block * pointers // 16384
    factor = d['EXM'] + 1
    if factor & (factor - 1):
        problems.append(f'EXM {d["EXM"]} gives {factor} logical extents per entry. '
                        'EXM + 1 must be a power of two.')
    if factor > capacity:
        problems.append(f'EXM {d["EXM"]} needs {factor * 16384:,} bytes per entry. '
                        f'{pointers} block pointers cover only {pointers * block:,} bytes.')
    if block < size:
        problems.append(f'The {block:,}-byte allocation block is smaller than a {size:,}-byte sector.')
    if problems:
        raise ReviewOnly(' '.join(problems) + ' Check the disk parameter block on a system disk.')
    return directory, factor, capacity


def _twentytwo(source):
    lines = source.splitlines()
    header = _syntax(lines[0]).split(None, 2)
    if len(header) < 2 or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', header[1]):
        raise ReviewOnly('Invalid 22DISK identifier.')
    if _syntax(lines[-1]).upper() != 'END':
        raise ReviewOnly('Expected END on its own line.')
    p = _parameters(lines[1:-1])
    encoding, clock = p['DENSITY']
    if encoding not in ('FM', 'MFM') or clock not in ('LOW', 'HIGH'):
        raise ReviewOnly('Expected FM or MFM with a HIGH or LOW clock.')
    cylinders = _number(p['CYLINDERS'][0], 256)
    heads = _number(p['SIDES'][0], 2)
    width, size = map(_number, p['SECTORS'])
    if not cylinders or not heads or not 1 <= width <= 256 or size not in (128,256,512,1024,2048,4096,8192,16384):
        raise ReviewOnly('Unsupported 22DISK geometry.')
    if (heads == 2) != ('SIDE2' in p):
        raise ReviewOnly('The SIDE lists disagree with SIDES.')
    # 22DISK's documented default for double-sided media is ORDER SIDES.
    order = ' '.join(p.get('ORDER', ['SIDES']))
    by_head = []
    labels = []
    permutations = []
    for h in range(heads):
        key = f'SIDE{h+1}'
        head, *sectors = [_number(v, 255) for v in p[key]]
        labels.append(head)
        if len(set(sectors)) != width:
            raise ReviewOnly(f'{key} requires unique sector IDs.')
        # RAW slots count recorded sectors, including when the IDs have gaps.
        ids = sorted(sectors)
        by_head.append(ids)
        rank = {sector: i for i, sector in enumerate(ids)}
        permutations.append([rank[v] for v in sectors])
    # cpmtools repeats one table per logical track. With alternating heads,
    # a whole cylinder repeats, so each half can have its own permutation.
    # Keep physical track slots in ascending ID order for both RAW and IMD.
    combined = heads == 2 and permutations[0] != permutations[1]
    if combined and ORDERS.get(order) != 'alternating':
        raise ReviewOnly('Different SIDE orders require alternating physical heads (ORDER SIDES).')
    slots = permutations[0]
    if combined:
        slots = slots + [width + i for i in permutations[1]]
    d = {k: _number(p[k][0]) for k in ('BSH','BLM','EXM','DSM','DRM','AL0','AL1','OFS','SOFS') if k in p}
    if not 3 <= d['BSH'] <= 7 or d['BLM'] != (1 << d['BSH']) - 1:
        raise ReviewOnly('BSH and BLM must agree on a 1–16 KiB allocation block.')
    block = 128 << d['BSH']
    if 'SKIP' in p:
        raise ReviewOnly(_skip_review(d, cylinders, heads, width * size, block, encoding, order))
    entries = d['DRM'] + 1
    reserved = d['OFS'] * width if 'OFS' in d else d['SOFS']
    sectors = cylinders * heads * width
    if reserved >= sectors:
        raise ReviewOnly(f'The boot reservation uses {reserved} sectors out of {sectors}. '
                         'Check OFS (tracks), SOFS (sectors) and geometry. No space remains for CP/M.')
    available, tail = divmod((sectors - reserved) * size, block)
    total = d['DSM'] + 1
    if order in ('COLUMBIA', 'SIDES EVEN-ODD', 'EVEN-ODD'):
        raise ReviewOnly(_numbering_review(order, cylinders, labels, 'COMPLEMENT' in p,
                                           total, available, block, tail))
    profile = _profile(cylinders, heads, size, by_head[0], order, 500 if clock == 'HIGH' else 250,
                       encoding == 'FM', 'COMPLEMENT' in p)
    # Bind both orders and head labels to the version-5 source, including
    # ordinary labels when a combined skew table depends on that pairing.
    if combined or labels != list(range(heads)):
        profile['recorded_heads'] = labels
    if heads == 2 and by_head[1] != by_head[0]:
        profile['tracks'] = {f'{c}/1': dict(sectors=by_head[1]) for c in range(cylinders)}
    if total > available:
        # Keep the source DSM. Even a one-block difference could be caused by
        # the reservation, and changing DSM can change the width of pointers.
        detail = (f'DSM describes {total} blocks. Geometry and reservation give {available}. '
                  f'After reserving {reserved} sectors, the disk is short by '
                  f'{(total - available) * block - tail} bytes.')
        if tail:
            detail += f' The last {tail} bytes cannot form a {block}-byte block.'
        if total * block > sectors * size:
            detail += ' Even the whole disk is too small. Check geometry, block size and DSM.'
        else:
            detail += ' Check the boot reservation and DSM (last block number, starting at zero).'
        if available <= 256 < total:
            detail += ' Reducing DSM to fit would change the width of file block pointers.'
        raise ReviewOnly(detail)
    directory, factor, capacity = _directory_extents(d, block, total, size)
    # OFS counts individual sides. Keep the exact sector count when a
    # reservation would end partway through a combined logical track.
    logical_width = len(slots)
    if 'OFS' in d and reserved % logical_width == 0:
        boot = dict(unit='tracks', count=reserved // logical_width)
    else:
        boot = dict(unit='sectors', count=reserved)
    fields = dict(seclen=size, tracks=sectors // logical_width, sectrk=logical_width, blocksize=block,
                  maxdir=entries, dirblks=directory, logicalextents=factor, os='2.2',
                  boot=boot,
                  skew=dict(mode='table', slots=slots), offset=dict(value=0,unit='bytes'),
                  libdsk_format=None)
    record = dict(record_id=str(uuid4()), identifier=header[1].lower(), definition=fields)
    if len(header) == 3:
        record['display_name'] = header[2]
    notes = [f'22DISK {header[1]} · {order}. Review the CP/M 2.2 default and check against an image.']
    if combined:
        notes.append(f'Each logical track combines {width} sectors on head 0 and {width} on head 1. '
                     f'The two halves of the skew table preserve their separate orders. '
                     f'The boot reservation covers {reserved} sectors.')
    if 'recorded_heads' in profile:
        pairs = ', '.join(f'{h} → {label}' for h, label in enumerate(labels))
        notes.append(f'Physical head → recorded label: {pairs}. IMD must match every header. '
                     'RAW has no labels and assumes the declared track order. Keep the interpretation sidecar.')
        if profile.get('complement_data'):
            notes.append('Use IMD only for this complemented interpretation.')
    if total < available:
        fields['allocation_blocks'] = total
        notes.append(f'DSM {total-1} limits allocation to {total} of {available} complete blocks. '
                     'Check the reservation and geometry against an image. Keep this layout together '
                     'or use New for a different interpretation.')
    if heads == 2 and 'ORDER' not in p:
        notes.append('ORDER omitted. Using the 22DISK default of alternating sides.')
    if factor < capacity:
        notes.append(f'EXM {d["EXM"]} limits each directory entry to {factor} logical extent(s) '
                     f'instead of the maximum {capacity}. Verify a file spanning two entries.')
    if 'tracks' in profile or any(ids[-1] - ids[0] + 1 != width for ids in by_head):
        notes.append('Explicit sector IDs retained. Check the IDs on each head against a capture. '
                     'RAW input must store each track in ascending ID order with no gap padding.')
    if clock == 'LOW':
        notes.append('LOW is mapped to 250 kbps. Check for a 300 kbps drive.')
    if 'SOFS' in p:
        notes.append('SOFS reserves sectors. Check the directory start against the image.')
    if 'SKEW' in p:
        interleave = _number(p['SKEW'][0])
        notes.append(f'Physical SKEW {interleave} retained in source. SIDE lists set CP/M order once.')
    return _draft(record, source, profile, notes)


def convert(source, *, check_record=None):
    if len(source.encode()) > 65536 or '\0' in source:
        raise ReviewOnly('Choose a text block up to 64 KiB.')
    if not source.strip():
        raise CatalogueError('Select a complete definition.')
    if source.split(None, 1)[0].upper() not in ('BEGIN', 'SYSTEM'):
        return _annotated(source)
    parsed = _twentytwo(source)
    if check_record is not None:
        # The editor's first-ID field can only regenerate consecutive IDs.
        # Never let that regeneration silently replace a more detailed map.
        original = parsed.record['layout']
        ids = original['default']['sectors']
        if 'tracks' in original or ids[-1] - ids[0] + 1 != len(ids):
            layout = check_record.get('layout', {})
            if (layout.get('default', {}).get('sectors') != ids
                    or layout.get('tracks', {}) != original.get('tracks', {})
                    or layout.get('track_order') != original['track_order']):
                raise ReviewOnly('Keep the imported sector IDs and track order. '
                                 'Use New to define a different physical layout.')
    return parsed


def is_historical(source):
    for line in source.splitlines():
        words = _syntax(line).split(None, 1)
        if words and words[0].upper() in HISTORICAL_KEYS:
            return True
    return False


def select(text, index=None):
    """Return a choice list or the exact selected text. No import by default."""
    blocks = index_blocks(text)
    if index is None and len(blocks) > 1:
        return blocks
    if index is None and (not blocks or blocks[0]['kind'] == 'diskdefs'):
        return text
    if index is None:
        index = 0
    if type(index) is not int or not 0 <= index < len(blocks):
        raise CatalogueError('Select a definition in this file.')
    block = blocks[index]
    if not block['end']:
        raise CatalogueError(f'Line {block["line"]} has no complete {block["kind"]} block. Check the companion sections separately.')
    return ''.join(text.splitlines(keepends=True)[block['line']-1:block['end']])
