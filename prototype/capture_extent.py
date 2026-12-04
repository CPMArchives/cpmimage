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
        result.append(dict(payload=payload, definition=definition, kind=extent.get('kind','unaddressed_capture_tail'),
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


def complete_uniform_region(tracks):
    """Require physical coverage and healthy records before probing DPB bytes."""
    from address_convention import convention_tracks
    if not tracks or len(tracks)>512:return None
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    addresses={(t['cylinder'],t['head']) for t in tracks}
    heads=sorted({h for c,h in addresses});cylinders=sorted({c for c,h in addresses})
    if (heads not in ([0],[0,1]) or len(addresses)!=len(tracks)
            or cylinders!=list(range(len(cylinders)))
            or addresses!={(c,h) for c in cylinders for h in heads}):return None
    evidence=[dict(cylinder=t['cylinder'],head=t['head'],sectors=[
        dict(s,cylinder=s['recorded_cylinder'],head=s['recorded_head'],healthy=s['identified'] and s['payload_healthy'])
        for s in t['sectors']]) for t in ordered]
    recorded=convention_tracks(evidence)
    convention='Consistent recorded head convention; original address labels retained.'
    if not recorded:
        first=ordered[0]['sectors']
        if not first:return None
        count,size=len(first),first[0]['size'];ids_by_head={};recorded=[]
        for t in ordered:
            rows=sorted(t['sectors'],key=lambda s:s['id']);ids=tuple(s['id'] for s in rows)
            if (len(rows)!=count or ids!=tuple(range(ids[0],ids[0]+count))
                    or ids_by_head.setdefault(t['head'],ids)!=ids
                    or any(not s['identified'] or not s['payload_healthy'] or len(s['payload'])!=size
                           or s['size']!=size or (s['recorded_cylinder'],s['recorded_head'])!=(t['cylinder'],t['head']) for s in rows)):
                return None
            recorded.append(dict(cylinder=t['cylinder'],head=t['head'],size=size,ids=ids,payload=b''.join(s['payload'] for s in rows)))
        convention='Recorded addresses match every physical track; all sector payloads are present.'
    return dict(recorded=recorded,excluded_tracks=[],kind='recorded_parameter_region',
                address_convention=convention,retained_source_bytes=sum(len(t['payload']) for t in recorded))


def parameter_bounded_region(tracks):
    """Use an on-disk DPB to bound a complete prefix, retaining every tail record."""
    from dpb_probe import parameter_tables
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    if not ordered or len(ordered)>512:return None
    heads=sorted({t['head'] for t in ordered})
    cylinders=sorted({t['cylinder'] for t in ordered})
    addresses=[(t['cylinder'],t['head']) for t in ordered]
    if (heads not in ([0],[0,1]) or cylinders!=list(range(len(cylinders))) or
        len(set(addresses))!=len(ordered)):return None
    # The selected filesystem must be complete and healthy. Excluded terminal
    # observations can retain capture errors without tainting unrelated bytes.
    first=ordered[0]['sectors']
    if not first:return None
    shape=(first[0]['size'],tuple(sorted(r['id'] for r in first)))
    boundary=next((i for i,t in enumerate(ordered) if (not t['sectors'] or len({r['size'] for r in t['sectors']})!=1 or
        (t['sectors'][0]['size'],tuple(sorted(r['id'] for r in t['sectors'])))!=shape)),len(ordered))
    if boundary<8:return None
    payload=b''.join(r['payload'] for t in ordered[:boundary] for r in sorted(t['sectors'],key=lambda r:r['id']))
    tables=parameter_tables(payload,boundary,len(shape[1]),shape[0],allow_shorter=True)
    counts={r['physical_tracks'] for r in tables if r['physical_tracks']%len(heads)==0 and
            0<len(ordered)-r['physical_tracks']<=min(16,len(ordered)//4)}
    if len(counts)!=1:return None
    count=counts.pop();region=complete_uniform_region(ordered[:count])
    if not region:return None
    region.update(kind='recorded_parameter_region',retained_source_bytes=sum(len(r['payload']) for t in ordered for r in t['sectors']),
        parameter_tables=[t for t in tables if t['physical_tracks']==count],
        excluded_tracks=[dict(cylinder=t['cylinder'],head=t['head'],records=len(t['sectors']),bytes=sum(len(r['payload']) for r in t['sectors']),affected_records=sum(not r.get('identified',True) or not r.get('payload_healthy') for r in t['sectors']),reason='Outside the recorded DPB filesystem extent; original records retained') for t in ordered[count:]])
    return region


def terminal_sample_region(tracks, geometry):
    """Catalogue-sized complete prefix followed by at most three short bad reads."""
    if geometry.get('offset') or geometry.get('boot_geometry'):return None
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    if not ordered or len(ordered)>512 or len({(t['cylinder'],t['head']) for t in ordered})!=len(ordered):return None
    size,spt=geometry['sector_size'],geometry['sectors_per_track']
    choices=[]
    for grouping in (1,2):
        count=geometry['tracks']*grouping
        if spt%grouping or not 0<len(ordered)-count<=3:continue
        selected,tail=ordered[:count],ordered[count:]
        region=complete_uniform_region(selected)
        if not region or any(t['size']!=size or len(t['ids'])!=spt//grouping for t in region['recorded']):continue
        last=max(t['cylinder'] for t in selected)
        if any(not last<t['cylinder']<=last+2 or not 1<=len(t['sectors'])<=2 or
               all(r.get('identified',True) and r.get('payload_healthy') for r in t['sectors']) for t in tail):continue
        # A complete normal track with read errors remains a recovery case.
        if any(len(t['sectors'])==spt//grouping and all(r['size']==size for r in t['sectors']) for t in tail):continue
        region.update(kind='recorded_terminal_samples',retained_source_bytes=sum(len(r['payload']) for t in ordered for r in t['sectors']),
            excluded_tracks=[dict(cylinder=t['cylinder'],head=t['head'],records=len(t['sectors']),bytes=sum(len(r['payload']) for r in t['sectors']),affected_records=sum(not r.get('identified',True) or not r.get('payload_healthy') for r in t['sectors']),reason='Short erroneous terminal read outside the complete catalogue-sized filesystem; original retained') for t in tail])
        choices.append(region)
    return choices[0] if len(choices)==1 else None
