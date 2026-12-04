# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence for a complete uniform region followed by unaddressed scan samples.

This selects a read-only interpretation; it never changes or repairs a capture.
"""
import hashlib
from address_convention import head_zero_tracks


def unaddressed_tail(tracks):
    ordered = sorted(tracks, key=lambda t: (t['cylinder'], t['head']))
    if not ordered or len(ordered) > 512:
        return None
    keys = [(t['cylinder'], t['head']) for t in ordered]
    if len(set(keys)) != len(keys):
        return None
    boundary = next((i for i, t in enumerate(ordered)
                     if any(not s.get('identified', True) for s in t['sectors'])), len(ordered))
    prefix, tail = ordered[:boundary], ordered[boundary:]
    if not prefix or not 1 <= len(tail) <= 8:
        return None
    heads = sorted({t['head'] for t in prefix})
    cylinders = sorted({t['cylinder'] for t in prefix})
    if (heads not in ([0], [0, 1]) or cylinders != list(range(len(cylinders)))
            or {(t['cylinder'], t['head']) for t in prefix}
            != {(c, h) for c in cylinders for h in heads}):
        return None
    first = prefix[0]['sectors']
    if not first:
        return None
    size, count = first[0]['size'], len(first)
    evidence = []
    for t in prefix:
        rows = t['sectors']
        if (len(rows) != count or len({s['id'] for s in rows}) != count
                or any(not s.get('identified', True) or not s.get('payload_healthy')
                       or s['size'] != size or len(s['payload']) != size for s in rows)):
            return None
        evidence.append(dict(cylinder=t['cylinder'], head=t['head'], sectors=[
            dict(s, cylinder=s['recorded_cylinder'], head=s['recorded_head'], healthy=True)
            for s in rows]))
    head_zero = head_zero_tracks(evidence)
    if head_zero is not None:
        recorded = head_zero
        convention = 'Recorded head IDs remain zero; disjoint sector-ID ranges distinguish physical sides.'
    else:
        ids = sorted(s['id'] for s in first)
        if ids != list(range(ids[0], ids[0] + count)):
            return None
        recorded = []
        for t in evidence:
            rows = sorted(t['sectors'], key=lambda s: s['id'])
            if (list(s['id'] for s in rows) != ids
                    or any((s['cylinder'], s['head']) != (t['cylinder'], t['head']) for s in rows)):
                return None
            recorded.append(dict(cylinder=t['cylinder'], head=t['head'], size=size,
                                 ids=tuple(ids), payload=b''.join(s['payload'] for s in rows)))
        convention = 'Recorded addresses match the complete physical track region.'
    all_ids = {s['id'] for t in prefix for s in t['sectors']}
    last = cylinders[-1]
    excluded = []
    for t in tail:
        rows = t['sectors']
        if (not last < t['cylinder'] <= last + 8 // len(heads) or t['head'] not in heads
                or not 1 <= len(rows) <= 2
                or any(s.get('identified', True) or not s.get('payload_healthy')
                       or len(s['payload']) != s['size'] or s['id'] in all_ids
                       or s['recorded_cylinder'] != last or s['recorded_head'] not in heads for s in rows)):
            return None
        excluded.append(dict(cylinder=t['cylinder'], head=t['head'], records=len(rows),
                             bytes=sum(len(s['payload']) for s in rows),
                             reason='Unaddressed scan sample referring to the final recorded cylinder'))
    return dict(recorded=recorded, excluded_tracks=excluded, address_convention=convention,
                retained_source_bytes=sum(len(s['payload']) for t in tracks for s in t['sectors']))


def views(extent, geometry, definition):
    if not extent or geometry.get('offset') or geometry.get('boot_geometry'):
        return []
    tracks = extent['recorded']
    size, count = geometry['sector_size'], geometry['sectors_per_track']
    grouping=2 if len(tracks)==2*geometry['tracks'] and count%2==0 else 1
    physical_count=count//grouping
    if (len(tracks)!=grouping*geometry['tracks']
            or grouping==2 and {t['head'] for t in tracks}!={0,1}
            or any(t['size']!=size or len(t['ids'])!=physical_count
                   or len(t['payload'])!=size*physical_count for t in tracks)):
        return []
    result, seen = [], set()
    for order, key in (('alternating', lambda t: (t['cylinder'], t['head'])),
                       ('side_major', lambda t: (t['head'], t['cylinder']))):
        payload = b''.join(t['payload'] for t in sorted(tracks, key=key))
        digest = hashlib.sha256(payload).digest()
        if digest in seen:
            continue
        seen.add(digest)
        result.append(dict(payload=payload, definition=definition, kind='unaddressed_capture_tail',
                           order=order, logical_track_grouping=grouping, excluded_tracks=extent['excluded_tracks'],
                           retained_source_bytes=extent['retained_source_bytes'],
                           address_convention=extent['address_convention']))
    return result


def mixed_boot_shape(tracks):
    """Bounded observed boot prefix followed by a uniform, fully recorded body.

    Returns a search constraint, never a filesystem definition or repaired image.
    """
    if not tracks or len(tracks)>512:return None
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    addresses={(t['cylinder'],t['head']) for t in ordered}
    heads=sorted({h for c,h in addresses});cylinders=sorted({c for c,h in addresses})
    if (heads not in ([0],[0,1]) or cylinders!=list(range(len(cylinders)))
            or len(addresses)!=len(tracks) or addresses!={(c,h) for c in cylinders for h in heads}):return None
    shapes=[]
    for t in ordered:
        rows=t['sectors']
        if not rows or any(not s['healthy'] or len(s['payload'])!=s['size'] for s in rows):return None
        sizes={s['size'] for s in rows};ids=sorted(s['id'] for s in rows)
        if len(sizes)!=1 or ids!=list(range(ids[0],ids[0]+len(ids))):return None
        shapes.append((sizes.pop(),tuple(ids)))
    tail=shapes[-1];boundary=next((i for i in range(len(shapes)) if all(shape==tail for shape in shapes[i:])),len(shapes))
    if not 1<=boundary<=8 or len(ordered)-boundary<8:return None
    return dict(shape=(len(ordered),len(tail[1]),tail[0]),prefix_tracks=boundary,
                prefix_bytes=sum(s['size'] for t in ordered[:boundary] for s in t['sectors']),
                prefix_boundaries=[sum(s['size'] for t in ordered[:i] for s in t['sectors']) for i in range(boundary,min(8,len(ordered)-1)+1)])
