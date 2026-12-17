# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded ImageDisk decoding that preserves physical and recorded addresses."""


ADDRESS_MISMATCH = 'Recorded sector addresses differ from their physical track addresses.'


class ImdError(ValueError):
    pass


def decode_imd(data):
    end = data.find(b'\x1a', 0, 65536)
    if not data.startswith(b'IMD ') or end < 0:
        raise ImdError('Missing or oversized IMD header.')
    header, separator, comment = data[:end].partition(b'\n')
    if b'\0' in header or b'\0' in comment:
        raise ImdError('IMD header or comment contains a NUL byte.')
    position, total, record_count = end + 1, 0, 0
    tracks, addresses, reasons = [], set(), set()

    def take(size):
        nonlocal position
        if position + size > len(data):
            raise ImdError('Truncated IMD record or sector payload.')
        result = data[position:position + size]
        position += size
        return result

    while position < len(data):
        mode, cylinder, flags, count, shift = take(5)
        head = flags & 0x3f
        if mode > 5 or head not in (0, 1) or shift > 6:
            raise ImdError('Unsupported IMD mode, head address or sector-size code.')
        if len(tracks) >= 512:
            raise ImdError('IMD track inventory exceeds the inspection limit.')
        ids = take(count)
        cylinders = take(count) if flags & 0x80 else bytes([cylinder]) * count
        heads = take(count) if flags & 0x40 else bytes([head]) * count
        if (cylinder, head) in addresses or len(set(ids)) != count:
            reasons.add('Repeated physical track addresses or sector IDs require read-only inspection.')
        addresses.add((cylinder, head))
        if not count:
            reasons.add('An empty track requires read-only inspection.')
        sectors = []
        for index, sector_id in enumerate(ids):
            status = take(1)[0]
            if status > 8:
                raise ImdError('Invalid IMD sector status code.')
            size = 128 << shift
            payload = take(size) if status % 2 else take(1) * size if status else b''
            total += len(payload)
            record_count += 1
            if total > 128 * 1024 * 1024 or record_count > 65536:
                raise ImdError('IMD decoded inventory exceeds the inspection limit.')
            if status not in (1, 2):
                reasons.add('Missing, deleted or error-marked sectors require read-only inspection.')
            if (cylinders[index], heads[index]) != (cylinder, head):
                reasons.add(ADDRESS_MISMATCH)
            label = ('unavailable', 'normal', 'compressed', 'deleted data mark',
                     'compressed, deleted data mark', 'data error', 'compressed, data error',
                     'deleted data mark, data error', 'compressed, deleted data mark, data error')[status]
            sectors.append(dict(id=sector_id, cylinder=cylinders[index], head=heads[index],
                                size=size, code=status, status=label, payload=payload))
        tracks.append(dict(cylinder=cylinder, head=head, mode=mode, size=128 << shift,
                           cylinder_map=bool(flags & 0x80), head_map=bool(flags & 0x40), sectors=sectors))
    if not tracks:
        raise ImdError('IMD contains no tracks.')
    if len({(track['size'], len(track['sectors'])) for track in tracks}) > 1:
        reasons.add('Mixed sector sizes or track lengths do not form one uniform working image.')
    return dict(tracks=tracks, comment=comment if separator else b'', reasons=sorted(reasons),
                sector_count=record_count)


def export_head(inventory, head):
    if type(head) is not int or head not in (0, 1):
        raise ImdError('Select a recorded physical head.')
    tracks = sorted((t for t in inventory['tracks'] if t['head'] == head), key=lambda t: t['cylinder'])
    if not tracks or [t['cylinder'] for t in tracks] != list(range(len(tracks))):
        raise ImdError('This head has missing or repeated physical cylinders.')
    first = tracks[0]
    ids = sorted(s['id'] for s in first['sectors'])
    if not ids or ids != list(range(1, len(ids) + 1)):
        raise ImdError('This head does not have an unambiguous sector-ID sequence starting at 1.')
    result = []
    for track in tracks:
        if (track['size'], track['mode']) != (first['size'], first['mode']) or sorted(s['id'] for s in track['sectors']) != ids:
            raise ImdError('This head does not have a uniform, unambiguous RAW layout.')
        for sector in sorted(track['sectors'], key=lambda s: s['id']):
            if sector['code'] not in (1, 2) or (sector['cylinder'], sector['head']) != (track['cylinder'], head):
                raise ImdError('This head has uncertain data or recorded addresses that differ from its physical tracks.')
            result.append(sector['payload'])
    return b''.join(result)


def description(inventory):
    heads = []
    for head in sorted({t['head'] for t in inventory['tracks']}):
        try:
            payload = export_head(inventory, head)
        except ImdError:
            continue
        selected = [t for t in inventory['tracks'] if t['head'] == head]
        heads.append(dict(head=head, cylinders=len(selected), size=selected[0]['size'],
                          sectors_per_track=len(selected[0]['sectors']), bytes=len(payload)))
    issue = next((f"Sector {s['id']} on cylinder {t['cylinder']}, head {t['head']} has "
                  + ('no recorded data.' if not s['code'] else 'a recorded read error.' if s['code'] >= 5
                     else 'a deleted data mark. This flag does not mean a CP/M file was deleted.')
                  for t in inventory['tracks'] for s in t['sectors'] if s['code'] not in (1, 2)), '')
    return dict(first_sector_issue=issue, tracks=[{k: v for k, v in t.items() if k != 'sectors'} |
                       dict(sector_count=len(t['sectors'])) for t in inventory['tracks']],
                sector_count=inventory['sector_count'], reasons=inventory['reasons'], exportable_heads=heads)


def export_complete_double_sided(inventory):
    """Preserve every recorded payload, never a selected head or file subset."""
    tracks = inventory['tracks']
    cylinders = sorted({t['cylinder'] for t in tracks})
    keys = [(t['cylinder'], t['head']) for t in tracks]
    expected = [(c, h) for c in range(len(cylinders)) for h in (0, 1)]
    if cylinders != list(range(len(cylinders))) or sorted(keys) != expected:
        raise ImdError('A complete conversion requires both heads at every cylinder, without missing or repeated tracks.')
    first = tracks[0]
    ids = sorted(s['id'] for s in first['sectors'])
    if not ids or ids != list(range(1, len(ids)+1)):
        raise ImdError('The complete image does not have a verified uniform sector sequence.')
    output = []
    for track in sorted(tracks, key=lambda t: (t['cylinder'], t['head'])):
        if track['size'] != first['size'] or sorted(s['id'] for s in track['sectors']) != ids:
            raise ImdError('The two sides have different layouts. No complete editable conversion is verified; the image remains read-only.')
        for sector in sorted(track['sectors'], key=lambda s: s['id']):
            if sector['code'] not in (1,2) or (sector['cylinder'],sector['head']) != (track['cylinder'],track['head']):
                raise ImdError('Recorded addresses or sector errors prevent a verified complete conversion. The image remains read-only.')
            output.append(sector['payload'])
    return b''.join(output), dict(tracks=len(expected), sector_size=first['size'], sectors_per_track=len(ids))

def export_filesystem_head_view(inventory, head, geometry):
    """Read-only view of one complete head; never infer an editable whole disk."""
    selected = [track for track in inventory['tracks'] if track['head'] == head]
    if (not geometry.get('offset') and not geometry.get('boot_geometry')
            and len(selected) == geometry['tracks'] and selected
            and all(track['size'] == geometry['sector_size']
                    and len(track['sectors']) == geometry['sectors_per_track'] for track in selected)):
        return export_head(inventory, head), 'read_only_head_view'
    return export_mixed_boot_view(inventory, head, geometry), 'read_only_mixed_boot_view'


def export_mixed_boot_view(inventory, head, geometry):
    """Qualified read-only layouts; retain every source byte without padding.

    Either complete reserved tracks have equal byte capacities, or a separately
    declared offset accounts exactly for a nonuniform prefix of physical tracks.
    cpmtools interprets only the uniform logical geometry after that prefix.
    """
    if geometry.get('boot_geometry') or type(head) is not int or head not in (0,1):
        raise ImdError('Unsupported mixed boot-track view.')
    size,count=geometry['sector_size'],geometry['sectors_per_track']
    offset=geometry.get('offset',0)
    boot=geometry['boot_sectors']
    if boot % count or (not offset and not boot):
        raise ImdError('Mixed boot geometry requires whole reserved tracks or a declared prefix.')
    selected=sorted((track for track in inventory['tracks'] if track['head']==head),key=lambda track:track['cylinder'])
    if [track['cylinder'] for track in selected]!=list(range(len(selected))):
        raise ImdError('The selected side must have consecutive unique physical tracks.')
    prefix=len(selected)-geometry['tracks'] if offset else 0
    if (offset and prefix<=0) or (not offset and len(selected)!=geometry['tracks']):
        raise ImdError('Physical and logical track coverage does not match the declared prefix.')
    output=[];mixed=False;prefix_bytes=0
    for index,track in enumerate(selected):
        sectors=sorted(track['sectors'],key=lambda sector:sector['id'])
        if not sectors or [sector['id'] for sector in sectors]!=list(range(1,len(sectors)+1)):
            raise ImdError('Only unique sector IDs starting at one have a qualified boot-track view.')
        for sector in sectors:
            if (sector['code'] not in (1,2) or sector['cylinder']!=track['cylinder'] or sector['head']!=head):
                raise ImdError('Uncertain recorded sectors cannot form a boot-track view.')
        exact=track['size']==size and len(sectors)==count
        payload=b''.join(sector['payload'] for sector in sectors)
        if index<prefix:
            prefix_bytes+=len(payload)
        else:
            logical=index-prefix
            if (offset or logical>=boot//count) and not exact:
                raise ImdError('A data track differs from the selected CP/M geometry.')
            if len(payload)!=size*count:
                raise ImdError('Track byte capacity differs; no padding or omission is allowed.')
        mixed|=not exact
        output.append(payload)
    if prefix_bytes!=offset:
        raise ImdError('The declared byte offset does not match the complete physical prefix.')
    if not mixed:
        raise ImdError('No mixed boot-track layout is present.')
    return b''.join(output)
