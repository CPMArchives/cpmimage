# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical sector inventory and mapping checks for structured images."""
from dataclasses import dataclass
import re


_COMPLEMENT_TABLE = bytes(range(255, -1, -1))


def complement_payload(payload):
    """Invert every bit of the decoded sector data, leaving headers alone."""
    return payload.translate(_COMPLEMENT_TABLE)


class MappingError(ValueError):
    pass


class MappingProfileRequired(MappingError):
    pass


@dataclass(frozen=True)
class Track:
    cylinder: int
    head: int
    mode: int
    size: int
    sectors: tuple


def imd_header_timestamp(data):
    """Return the recorded date and time verbatim when the header has both."""
    header = data[:256].split(b'\x1a', 1)[0].split(b'\n', 1)[0].rstrip(b'\r')
    match = re.fullmatch(
        rb'IMD (?:LibDsk )?[0-9.]+:[ \t]*(\d{1,2}/ *\d{1,2}/\d{4} +\d{1,2}:\d{2}:\d{2})[ \t]*',
        header,
    )
    return match[1].decode('ascii') if match else ''


def imd_summary(tracks):
    """Summarize validated IMD track headers using IMDA's track-size estimate."""
    modes = sorted({track.mode for track in tracks.values()})
    # IMDA allows 85 bytes per sector and another 85 per track for overhead.
    return dict(
        cylinders=max(track.cylinder for track in tracks.values()) + 1,
        heads=max(track.head for track in tracks.values()) + 1,
        modes=modes,
        data_rates_kbps=sorted({(500, 300, 250)[mode % 3] for mode in modes}),
        estimated_max_track_bytes=max(
            (track.size + 85) * len(track.sectors) + 85 for track in tracks.values()),
    )


@dataclass(frozen=True)
class PhysicalMapping:
    """Tracks and sector IDs in independently verified RAW slot order."""

    tracks: tuple
    complement_data: bool = False
    recorded_heads: tuple = ()

    def interpret_payload(self, payload):
        """Complement payload bytes only; ordering is established by the mapping."""
        return complement_payload(payload) if self.complement_data else payload

    @classmethod
    def from_profile(cls, profile, geometry):
        """Expand explicit RAW track order and optional per-track overrides."""
        try:
            order = profile['track_order']
            defaults = profile['default']
            overrides = profile.get('tracks', {})
            if len(order) not in (geometry['tracks'], 2*geometry['tracks']):
                raise MappingError('Profile does not cover every RAW track.')
            tracks = []
            used = set()
            for cylinder, head in order:
                key = f'{cylinder}/{head}'
                fields = {**defaults, **overrides.get(key, {})}
                used.add(key)
                tracks.append(Track(cylinder, head, fields['mode'],
                                    fields['size'], tuple(fields['sectors'])))
            if set(overrides) - used:
                raise MappingError('Profile contains an override for an unmapped track.')
            mapping = cls(tuple(tracks), profile.get('complement_data', False),
                          tuple(profile.get('recorded_heads', ())))
            mapping.verify(geometry)
            return mapping
        except (KeyError, TypeError, ValueError) as error:
            if isinstance(error, MappingError):
                raise
            raise MappingError('Invalid physical mapping profile.') from error

    def verify_inventory(self, inventory):
        """Confirm a source has precisely the addresses and properties expected."""
        if len(inventory) != len(self.tracks):
            raise MappingError('Container track inventory differs from the mapping.')
        for track in self.tracks:
            observed = inventory.get((track.cylinder, track.head))
            if (not observed or observed.size != track.size or observed.mode != track.mode
                    or set(observed.sectors) != set(track.sectors)):
                raise MappingError(f'Container sectors differ on track {track.cylinder}/{track.head}.')

    def verify(self, geometry):
        if type(self.complement_data) is not bool:raise MappingError('Complement-data flag must be boolean.')
        if self.recorded_heads:
            if (len(self.recorded_heads) not in (1, 2)
                    or any(type(h) is not int or h not in range(256) for h in self.recorded_heads)
                    or {t.head for t in self.tracks} != set(range(len(self.recorded_heads)))):
                raise MappingError('Expected one recorded label per physical head.')
        count = geometry['sectors_per_track']
        combined = len(self.tracks) == 2*geometry['tracks'] and count % 2 == 0
        if combined:
            # Some diskdefs count one cylinder (both heads) as one logical track.
            # Require complete recorded two-head coverage, never infer missing tracks.
            expected = {(c,h) for c in range(geometry['tracks']) for h in (0,1)}
            if {(t.cylinder,t.head) for t in self.tracks} != expected:
                raise MappingError('Combined logical tracks require complete two-head coverage.')
            count //= 2
        elif len(self.tracks) != geometry['tracks']:
            raise MappingError('Physical track count or RAW offset is unsupported.')
        if geometry['offset']:
            raise MappingError('Physical track count or RAW offset is unsupported.')
        addresses = set()
        for track in self.tracks:
            address = track.cylinder, track.head
            if address in addresses or not 0 <= track.cylinder <= 255 or track.head not in (0, 1):
                raise MappingError('Ambiguous or unsupported physical track address.')
            addresses.add(address)
            if (track.size != geometry['sector_size']
                    or len(track.sectors) != count
                    or len(set(track.sectors)) != len(track.sectors)
                    or any(not 0 <= sector <= 255 for sector in track.sectors)
                    or track.mode not in range(6)):
                raise MappingError('Physical sectors do not match the selected RAW geometry.')


def inspect_imd(data, *, statuses=None, mapping=None, raw=None):
    """Reject uncertain sector addresses before handing payload reads to LibDsk."""
    from imd_inspection import ADDRESS_MISMATCH, decode_imd, ImdError
    try:
        decoded = decode_imd(data)
    except ImdError as error:
        raise MappingError(str(error)) from error
    unsafe = [reason for reason in decoded['reasons'] if not reason.startswith('Mixed sector sizes')]
    labels = mapping.recorded_heads if mapping else ()
    if labels:
        # The physical IMD track selects a side even when both sides carry
        # identical C/H/R labels. Never index the payload by recorded head.
        for track in decoded['tracks']:
            h = track['head']
            if h >= len(labels) or any((s['cylinder'], s['head']) != (track['cylinder'], labels[h])
                                       for s in track['sectors']):
                raise MappingError('IMD recorded cylinder or head differs from the imported SIDE labels.')
        unsafe = [reason for reason in unsafe if reason != ADDRESS_MISMATCH]
    if unsafe:
        raise MappingError(' '.join(unsafe))
    tracks = {}
    for track in decoded['tracks']:
        cylinder, head = track['cylinder'], track['head']
        sectors = tuple(s['id'] for s in track['sectors'])
        tracks[cylinder, head] = Track(cylinder, head, track['mode'], track['size'], sectors)
        if statuses is not None:
            for sector in track['sectors']:
                statuses[cylinder, head, sector['id']] = sector['status']
    if mapping:
        mapping.verify_inventory(tracks)
    if raw is not None:
        # LibDsk addresses by CHS. Use physical track keys for labelled
        # captures, after verifying the complete inventory and all statuses.
        payloads = {(t['cylinder'], t['head'], s['id']): s['payload']
                    for t in decoded['tracks'] for s in t['sectors']}
        with raw.open('wb') as stream:
            for t in mapping.tracks:
                for sid in t.sectors:
                    stream.write(mapping.interpret_payload(payloads[t.cylinder, t.head, sid]))
    return tracks, decoded['comment']


def transfer_dmk(data, mapping, raw=None, *, observe=None):
    """Read or update ordinary MFM DMK sectors using a verified track mapping.

    Writes retain the source track representation and update only payload CRCs.
    """
    from binascii import crc_hqx

    if raw is not None:raw=mapping.interpret_payload(raw)
    if len(data) < 16 or data[0] not in (0, 255):
        raise MappingError('Invalid DMK header.')
    cylinders = data[1]
    length = int.from_bytes(data[2:4], 'little')
    heads = 1 if data[4] & 16 else 2
    if (not cylinders or length <= 128 or len(data) != 16 + cylinders * heads * length
            or len(mapping.tracks) != cylinders * heads or data[4] & ~16 or any(data[5:16])):
        raise MappingError('Unsupported DMK geometry or header options.')
    if raw is not None and data[0]:
        raise MappingError('DMK source is write protected.')
    output = bytearray(data) if raw is not None else bytearray()
    cursor = 0
    for track in mapping.tracks:
        if track.cylinder >= cylinders or track.head >= heads or track.mode < 3:
            raise MappingError('DMK requires a verified MFM track mapping.')
        base = 16 + (track.cylinder * heads + track.head) * length
        limit = base + length
        pointers = []
        for index in range(base, base + 128, 2):
            value = int.from_bytes(data[index:index + 2], 'little')
            if not value:
                break
            offset = value & 0x3fff
            if value & 0xc000 != 0x8000 or not 128 <= offset < length:
                raise MappingError('Unsupported DMK density or ID pointer.')
            pointers.append(base + offset)
        if len(pointers) != len(track.sectors) or pointers != sorted(set(pointers)):
            raise MappingError('Missing or ambiguous DMK ID pointers.')
        slots = {}
        for position, end in zip(pointers, pointers[1:] + [limit]):
            if position + 7 > end or data[position:position + 3] != bytes((0xfe, track.cylinder, track.head)):
                raise MappingError('DMK sector address differs from the mapping.')
            _, _, _, sector, shift = data[position:position + 5]
            if (sector in slots or shift > 6 or 128 << shift != track.size
                    or crc_hqx(b'\xa1' * 3 + data[position:position + 7], 0xffff)):
                raise MappingError('Ambiguous or damaged DMK sector ID.')
            mark = data.find(b'\xa1\xa1\xa1\xfb', position + 7, end)
            deleted = data.find(b'\xa1\xa1\xa1\xf8', position + 7, end)
            if mark < 0 or 0 <= deleted < mark or mark + 6 + track.size > end:
                raise MappingError('Missing or unsupported DMK data mark.')
            start = mark + 4
            finish = start + track.size
            if crc_hqx(data[mark:finish + 2], 0xffff):
                raise MappingError('Damaged DMK data CRC.')
            slots[sector] = (start, finish)
        if set(slots) != set(track.sectors):
            raise MappingError('DMK sector IDs differ from the mapping.')
        if observe is not None:
            observe(track.cylinder, track.head, tuple((sector, track.size) for sector in slots))
        for sector in track.sectors:
            start, finish = slots[sector]
            if raw is None:
                output.extend(data[start:finish])
            else:
                chunk = raw[cursor:cursor + track.size]
                if len(chunk) != track.size:
                    raise MappingError('RAW payload is shorter than the DMK mapping.')
                output[start:finish] = chunk
                output[finish:finish + 2] = crc_hqx(output[start - 4:finish], 0xffff).to_bytes(2, 'big')
                cursor += track.size
    if raw is not None and cursor != len(raw):
        raise MappingError('RAW payload is larger than the DMK mapping.')
    return mapping.interpret_payload(bytes(output)) if raw is None else bytes(output)


def dmk_template(mapping):
    """Build ordinary 250 kbps MFM tracks from an explicit physical mapping."""
    from binascii import crc_hqx

    cylinders = max(t.cylinder for t in mapping.tracks) + 1
    heads = max(t.head for t in mapping.tracks) + 1
    if cylinders > 255 or len(mapping.tracks) != cylinders * heads:
        raise MappingError('DMK requires complete cylinder and head coverage.')
    length = 0x1900
    header = bytes((0, cylinders)) + length.to_bytes(2, 'little') + bytes((16 if heads == 1 else 0,)) + bytes(11)
    output = bytearray(header)
    for track in sorted(mapping.tracks, key=lambda row: (row.cylinder, row.head)):
        if track.mode != 5 or len(track.sectors) > 64 or track.size not in (128, 256, 512, 1024):
            raise MappingError('New DMK tracks require ordinary 250 kbps MFM geometry.')
        body = bytearray(128)
        body.extend(b'\x4e' * 80)
        for index, sector in enumerate(track.sectors):
            body.extend(b'\0' * 12 + b'\xa1' * 3)
            body[index * 2:index * 2 + 2] = (0x8000 | len(body)).to_bytes(2, 'little')
            ident = bytes((0xfe, track.cylinder, track.head, sector, track.size.bit_length() - 8))
            body.extend(ident + crc_hqx(b'\xa1' * 3 + ident, 0xffff).to_bytes(2, 'big'))
            body.extend(b'\x4e' * 22 + b'\0' * 12)
            record = b'\xa1\xa1\xa1\xfb' + b'\xe5' * track.size
            body.extend(record + crc_hqx(record, 0xffff).to_bytes(2, 'big') + b'\x4e' * 24)
        if len(body) > length:
            raise MappingError('Sector map exceeds the supported DMK track capacity.')
        output.extend(body.ljust(length, b'\x4e'))
    return bytes(output)


def replace_imd_comment(data, comment, *, mapping=None):
    if b'\0' in comment or b'\x1a' in comment or len(comment) > 60000:
        raise MappingError('Invalid or oversized IMD comment.')
    inspect_imd(data, mapping=mapping)
    end = data.index(b'\x1a')
    header = data[:end].split(b'\n', 1)[0].rstrip(b'\r')
    return header + b'\r\n' + comment + data[end:]


def inspect_jv3(data):
    """Check the complete JV3 descriptor inventory before LibDsk reads it."""
    header_size = 8704
    sizes = (256, 128, 1024, 512)
    observed = {}
    position = 0
    while position < len(data):
        header = data[position:position + header_size]
        if len(header) != header_size:
            raise MappingError('Truncated JV3 descriptor block.')
        if header[-1] != 255:
            raise MappingError('Unsupported JV3 write protection or header flag.')
        position += header_size
        unused_tail = False
        for index in range(0, header_size - 1, 3):
            cylinder, sector, flags = header[index:index + 3]
            if cylinder == sector == 255:
                if flags & 0xfc != 0xfc:
                    raise MappingError('Invalid JV3 unused descriptor.')
                if position == len(data):
                    unused_tail = True
                elif not unused_tail:
                    position += (512, 1024, 128, 256)[flags & 3]
                    if position > len(data):
                        raise MappingError('Truncated JV3 unused sector.')
                continue
            address = cylinder, int(bool(flags & 16)), sector
            if address in observed:
                raise MappingError(f'Duplicate JV3 sector {address}.')
            if flags & 0x6c:
                raise MappingError(f'JV3 sector {address} is damaged, deleted, or uses an unsupported data mark.')
            size = sizes[flags & 3]
            if unused_tail or position + size > len(data):
                raise MappingError(f'Truncated JV3 sector {address}.')
            observed[address] = size, bool(flags & 128)
            position += size
    return observed


def verify_jv3(data, mapping):
    observed = inspect_jv3(data)
    expected = {(t.cylinder, t.head, sector): (t.size, t.mode >= 3)
                for t in mapping.tracks for sector in t.sectors}
    for address, properties in observed.items():
        if expected.get(address) != properties:
            raise MappingError(f'JV3 sector {address} differs from the physical mapping.')
    if observed.keys() != expected.keys():
        raise MappingError('JV3 inventory is missing mapped sectors.')
    return observed


def derive_mapping(container, data, geometry):
    """Derive complete single-sided layouts without side-order trials."""
    if container == 'imd':
        tracks = list(inspect_imd(data)[0].values())
        # IMD records physical scan interleave, not logical filesystem slots.
        # Recorded IDs establish slots; filesystem skew is applied downstream.
        tracks = [Track(t.cylinder, t.head, t.mode, t.size, tuple(sorted(t.sectors)))
                  for t in tracks]
    elif container == 'jv3':
        grouped = {}
        for (cylinder, head, sector), (size, mfm) in inspect_jv3(data).items():
            # JV3 stores density but not a data rate. LibDsk JV3 uses the
            # FM/MFM distinction for sector lookup.
            grouped.setdefault((cylinder, head, size, mfm), []).append(sector)
        tracks = [Track(c, h, 5 if mfm else 2, size, tuple(ids))
                  for (c, h, size, mfm), ids in grouped.items()]
    else:
        if len(data) < 16:
            raise MappingError('Truncated DMK header.')
        if data[4] != 16:
            raise MappingProfileRequired('An explicit profile is required for this DMK geometry.')
        length = int.from_bytes(data[2:4], 'little')
        if length <= 128 or len(data) != 16 + data[1] * length:
            raise MappingError('Invalid DMK track length.')
        tracks = []
        for cylinder in range(data[1]):
            base = 16 + cylinder * length
            ids = []
            for index in range(base, base + 128, 2):
                pointer = int.from_bytes(data[index:index + 2], 'little')
                if not pointer:
                    break
                offset = pointer & 0x3fff
                if pointer & 0xc000 != 0x8000 or not 128 <= offset <= length - 7:
                    raise MappingError('Unsupported DMK density or ID pointer.')
                ids.append(data[base + offset + 3])
            tracks.append(Track(cylinder, 0, 5, geometry['sector_size'], tuple(ids)))
    tracks.sort(key=lambda track: track.cylinder)
    count = geometry['sectors_per_track']
    canonical = (tuple(range(count)), tuple(range(1, count + 1)))
    if container == 'imd' and tracks and tracks[0].sectors:
        base = tracks[0].sectors[0]
        canonical = (tuple(range(base, base + count)),)
    if (not tracks or [t.cylinder for t in tracks] != list(range(len(tracks)))
            or any(t.head or t.sectors != tracks[0].sectors or t.mode != tracks[0].mode for t in tracks)
            or tracks[0].sectors not in canonical):
        raise MappingProfileRequired('An explicit profile is required for noncanonical track or sector order.')
    mapping = PhysicalMapping(tuple(tracks))
    mapping.verify(geometry)
    return mapping


def is_outback_order(addresses):
    addresses=list(addresses)
    cylinders=sorted({c for c,h in addresses})
    return (len(cylinders)>1 and cylinders==list(range(len(cylinders))) and
            addresses==[(c,0) for c in cylinders]+[(c,1) for c in reversed(cylinders)])


def side_track_orders(addresses, *, include_outback=False):
    """Return complete two-head traversals; OUTBACK trials require opt-in.

    Stored/physical addresses remain unchanged. Only logical traversal differs.
    Automatic legacy inference retains its qualified ALT/OUTOUT search set.
    """
    addresses = list(addresses)
    cylinders = sorted({c for c,h in addresses})
    expected = [(c,h) for c in range(len(cylinders)) for h in (0,1)]
    if cylinders != list(range(len(cylinders))) or sorted(addresses) != expected:
        raise MappingProfileRequired('Side-order trials require both heads at every consecutive cylinder.')
    orders = [('alternating', expected),
              ('side_major', [(c,h) for h in (0,1) for c in range(len(cylinders))])]
    if include_outback:
        orders.append(('outback', [(c,0) for c in range(len(cylinders))]
                      + [(c,1) for c in reversed(range(len(cylinders)))]))
    return [(label,order) for index,(label,order) in enumerate(orders)
            if order not in [previous for _,previous in orders[:index]]]


def side_order_candidates(data, geometry, *, include_outback=False):
    """Enumerate complete uniform two-head IMD mappings, without selecting one.

    Sector IDs establish slots; scan interleave is retained in the source.
    Filesystem skew remains in cpmtools, and is not applied here.
    """
    inventory, _ = inspect_imd(data)
    tracks = list(inventory.values())
    if geometry.get('offset') or geometry.get('boot_geometry') or not tracks:
        raise MappingProfileRequired('Side-order trials require complete fixed geometry without a prefix.')
    orders = side_track_orders(inventory, include_outback=include_outback)
    first = tracks[0]
    ids = tuple(sorted(first.sectors))
    if (not ids or ids != tuple(range(ids[0], ids[0]+len(ids)))
            or any(t.mode != first.mode or t.size != first.size or tuple(sorted(t.sectors)) != ids for t in tracks)):
        raise MappingProfileRequired('Side-order trials require uniform sizes, recording modes and contiguous sector IDs.')
    results = []
    seen = set()
    for label, addresses in orders:
        if tuple(addresses) in seen: continue
        seen.add(tuple(addresses))
        mapping = PhysicalMapping(tuple(Track(c,h,first.mode,first.size,ids) for c,h in addresses))
        mapping.verify(geometry)
        results.append((label,mapping))
    return results


def strict_profile(mapping):
    """Represent an expanded mapping as strict defaults and changed fields."""
    def fields(track):
        return {'mode': int(track.mode), 'size': int(track.size),
                'sectors': [int(sector) for sector in track.sectors]}

    defaults = fields(mapping.tracks[0])
    profile = {'track_order': [], 'default': defaults}
    overrides = {}
    for track in mapping.tracks:
        address = [int(track.cylinder), int(track.head)]
        profile['track_order'].append(address)
        changes = {key: value for key, value in fields(track).items() if value != defaults[key]}
        if changes:
            overrides[f'{address[0]}/{address[1]}'] = changes
    if overrides:
        profile['tracks'] = overrides
    if mapping.recorded_heads:profile['recorded_heads']=list(mapping.recorded_heads)
    if mapping.complement_data:profile['complement_data']=True
    return profile


def update_imd_payloads(template, mapping, raw):
    """Update normal sector payloads while retaining original capture structure."""
    inspect_imd(template, mapping=mapping)
    expected = sum(track.size * len(track.sectors) for track in mapping.tracks)
    if len(raw) != expected:
        raise MappingError('RAW bytes do not cover the complete IMD mapping.')
    raw=mapping.interpret_payload(raw)
    chunks = {}
    cursor = 0
    for track in mapping.tracks:
        for sector in track.sectors:
            chunks[track.cylinder, track.head, sector] = raw[cursor:cursor + track.size]
            cursor += track.size
    position = template.index(b'\x1a') + 1
    output = bytearray(template[:position])
    while position < len(template):
        start = position
        mode, cylinder, flags, count, shift = template[position:position + 5]
        position += 5
        ids = template[position:position + count]
        position += count * (1 + bool(flags & 0x80) + bool(flags & 0x40))
        output.extend(template[start:position])
        size = 128 << shift
        for sector in ids:
            start = position
            code = template[position]
            position += 1
            if code not in (1, 2):
                raise MappingError('Uncertain IMD sectors cannot be rewritten.')
            position += size if code == 1 else 1
            chunk = chunks[cylinder, flags & 0x3f, sector]
            old = template[start + 1:position]
            if chunk == (old if code == 1 else old * size):
                output.extend(template[start:position])
            elif code == 2 and chunk == chunk[:1] * size:
                output.extend(bytes((2,)) + chunk[:1])
            else:
                output.extend(bytes((1,)) + chunk)
    return bytes(output)
