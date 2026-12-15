# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence for a complete uniform region followed by unaddressed scan samples.

This selects a read-only interpretation; it never changes or repairs a capture.
"""
import hashlib
from address_convention import head_zero_tracks


def empty_terminal_region(tracks):
    """An independently complete region followed only by zero-sector records."""
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    keys=[(t['cylinder'],t['head']) for t in ordered]
    if len(keys)!=len(set(keys)):return None
    first=next((i for i,t in enumerate(ordered) if not t['sectors']),len(ordered))
    prefix,tail=ordered[:first],ordered[first:]
    if not prefix or not 1<=len(tail)<=2 or any(t['sectors'] for t in tail):return None
    last=max(t['cylinder'] for t in prefix)
    if any(not last<t['cylinder']<=last+2 for t in tail):return None
    region=complete_uniform_region(prefix)
    if not region:return None
    region.update(kind='empty_terminal_scan_records',excluded_tracks=[dict(cylinder=t['cylinder'],head=t['head'],records=0,bytes=0,
        reason='Terminal scan record contains no sectors; all recorded payload bytes are retained') for t in tail])
    return region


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
            or any(t['size']*len(t['ids'])!=size*physical_count
                   or len(t['payload'])!=size*physical_count for t in tracks)):
        return []
    sector_units=sorted({(t['size'],len(t['ids'])) for t in tracks})
    reblocked=any(observed_size!=size for observed_size,observed_count in sector_units)
    result, seen = [], set()
    orders = [('alternating', lambda t: (t['cylinder'], t['head'])),
              ('side_major', lambda t: (t['head'], t['cylinder']))]
    if extent.get('required_order') == 'outback':
        from container_mapping import side_track_orders
        addresses = [(t['cylinder'], t['head']) for t in tracks]
        order = dict(side_track_orders(addresses, include_outback=True)).get('outback')
        if not order:
            return []
        slots = {address: index for index, address in enumerate(order)}
        orders = [('outback', lambda t: slots[t['cylinder'], t['head']])]
    for order, key in orders:
        if extent.get('required_order') and order!=extent['required_order']:continue
        payload = b''.join(t['payload'] for t in sorted(tracks, key=key))
        digest = hashlib.sha256(payload).digest()
        if digest in seen:
            continue
        seen.add(digest)
        result.append(dict(payload=payload, definition=definition, kind='logical_sector_units' if reblocked else extent.get('kind','unaddressed_capture_tail'),
                           order=order, logical_track_grouping=grouping, excluded_tracks=extent['excluded_tracks'],
                           retained_source_bytes=extent['retained_source_bytes'],
                           address_convention=extent['address_convention']))
        if 'head_labels' in extent:
            result[-1].update(head_labels=extent['head_labels'], view_payload_bytes=len(payload))
        if extent.get('logical_extent_notice'):result[-1]['logical_extent_notice']=extent['logical_extent_notice']
        if reblocked:result[-1].update(recorded_sector_units=[dict(bytes=s,sectors_per_track=n) for s,n in sector_units],
                                      filesystem_sector_bytes=size,filesystem_sectors_per_track=count,
                                      unit_notice='Filesystem addressing units differ from recorded sectors; no payload bytes have been added, removed or reordered within a track.')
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
    original=ordered;excluded=[];filtered=[]
    for t in ordered:
        unknown=[s for s in t['sectors'] if not s.get('identified',True)]
        if len(unknown)>2 or any(not s.get('payload_healthy') or len(s['payload'])!=s['size'] for s in unknown):return None
        filtered.append(dict(t,sectors=[s for s in t['sectors'] if s.get('identified',True)]))
        excluded.extend(dict(cylinder=t['cylinder'],head=t['head'],recorded_id=s['id'],bytes=s['size'],
            reason='Recorded without a sector ID; complete identified track payload is checked separately') for s in unknown)
    ordered=filtered
    if excluded and any((s.get('recorded_cylinder',t['cylinder']),s.get('recorded_head',t['head']))!=(t['cylinder'],t['head'])
                        for t in ordered for s in t['sectors']):return None
    shapes=[];record_units=[]
    for t in ordered:
        rows=t['sectors']
        if not rows or any(not s['healthy'] or len(s['payload'])!=s['size'] for s in rows):return None
        sizes={s['size'] for s in rows};ids=sorted(s['id'] for s in rows)
        if len(sizes)!=1:return None
        size=sizes.pop()
        if ids!=list(range(ids[0],ids[0]+len(ids))):
            # Some BIOSes number physical sectors in 128-byte record units.
            # Retain these IDs verbatim; only a tested read-only byte view may
            # use the resulting ascending slot order. No IDs are synthesized.
            step=size//128
            if step<=1 or size%128 or ids[0] not in (0,1) or ids!=[ids[0]+i*step for i in range(len(ids))]:return None
            record_units.append(dict(cylinder=t['cylinder'],head=t['head'],recorded_ids=ids,record_bytes=128,sector_bytes=size))
        shapes.append((size,tuple(ids)))
    tail=shapes[-1];boundary=next((i for i in range(len(shapes)) if all(shape==tail for shape in shapes[i:])),len(shapes))
    if not 1<=boundary<=8 or len(ordered)-boundary<8:return None
    result=dict(shape=(len(ordered),len(tail[1]),tail[0]),prefix_tracks=boundary,
                prefix_bytes=sum(s['size'] for t in ordered[:boundary] for s in t['sectors']),
                prefix_boundaries=[sum(s['size'] for t in ordered[:i] for s in t['sectors']) for i in range(boundary,min(8,len(ordered)-1)+1)])
    if record_units:result['sector_id_units']=dict(kind='128_byte_record_spacing_hypothesis',tracks=record_units,notice='Recorded sector IDs are spaced in 128-byte units; the tested read-only view retains every ID and payload unchanged.')
    if excluded or record_units:result.update(filtered_tracks=ordered,excluded_observations=excluded,
        retained_source_bytes=sum(len(s['payload']) for t in original for s in t['sectors']))
    return result


def complete_uniform_region(tracks, *, require_rectangle=True):
    """Require physical coverage and healthy records before probing DPB bytes."""
    from address_convention import convention_tracks
    if not tracks or len(tracks)>512:return None
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    addresses={(t['cylinder'],t['head']) for t in tracks}
    heads=sorted({h for c,h in addresses});cylinders=sorted({c for c,h in addresses})
    if (heads not in ([0],[0,1]) or len(addresses)!=len(tracks)
            or cylinders!=list(range(len(cylinders)))
            or require_rectangle and addresses!={(c,h) for c in cylinders for h in heads}):return None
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


def _canonical_parameter_region(tracks):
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


def parameter_bounded_region(tracks):
    """Bound complete data by a recorded DPB in either physical track order.

    A side-major filesystem can end partway through the second surface. Its
    selected tracks need not form a cylinder rectangle, but the full capture
    must have unique physical headers and no hole in the selected logical prefix.
    """
    region=_canonical_parameter_region(tracks)
    if region:return region
    from dpb_probe import parameter_tables
    if not tracks or len(tracks)>512:return None
    addresses={(t['cylinder'],t['head']) for t in tracks};cylinders=sorted({c for c,h in addresses})
    if (len(addresses)!=len(tracks) or cylinders!=list(range(len(cylinders)))
            or addresses!={(c,h) for c in cylinders for h in (0,1)}):return None
    ordered=sorted(tracks,key=lambda t:(t['head'],t['cylinder']))
    first=ordered[0]['sectors']
    if not first:return None
    shape=(first[0]['size'],tuple(sorted(r['id'] for r in first)))
    boundary=next((i for i,t in enumerate(ordered) if (not t['sectors'] or len({r['size'] for r in t['sectors']})!=1 or
        (t['sectors'][0]['size'],tuple(sorted(r['id'] for r in t['sectors'])))!=shape)),len(ordered))
    if boundary<8:return None
    payload=b''.join(r['payload'] for t in ordered[:boundary] for r in sorted(t['sectors'],key=lambda r:r['id']))
    tables=[row for row in parameter_tables(payload,boundary,len(shape[1]),shape[0],allow_shorter=True)
            if any(offset+15<=row['parameters']['reserved_tracks']*row['parameters']['logical_records_per_track']*128 for offset in row['offsets'])]
    counts={row['physical_tracks'] for row in tables if 0<len(ordered)-row['physical_tracks']<=min(16,len(ordered)//4)}
    if len(counts)!=1:return None
    count=counts.pop();region=complete_uniform_region(ordered[:count],require_rectangle=False)
    if not region:return None
    region.update(kind='recorded_parameter_region',required_order='side_major',
        logical_extent_notice='Recorded disk parameters bound a complete side-major filesystem prefix; the remaining physical track observations stay in the original capture.',
        retained_source_bytes=sum(len(r['payload']) for t in tracks for r in t['sectors']),
        parameter_tables=[row for row in tables if row['physical_tracks']==count],
        excluded_tracks=[dict(cylinder=t['cylinder'],head=t['head'],records=len(t['sectors']),bytes=sum(len(r['payload']) for r in t['sectors']),affected_records=sum(not r.get('identified',True) or not r.get('payload_healthy') for r in t['sectors']),reason='Outside the DPB-bounded side-major filesystem extent; original records retained') for t in ordered[count:]])
    return region


def labelled_head_region(tracks, cylinders, labels, ids, size):
    """Check physical sides separately from their recorded labels and traversal.

    Allow at most two complete extra cylinders of isolated no-ID samples.
    Their address fields describe the last recorded cylinder, not necessarily
    the side on which the scanner emitted the sample.
    """
    if not tracks or len(tracks) not in (2*cylinders, 2*cylinders+2, 2*cylinders+4):
        return None
    ordered = sorted(tracks, key=lambda t: (t['cylinder'], t['head']))
    if any((t['cylinder'], t['head']) != divmod(i, 2) for i, t in enumerate(ordered)):
        return None
    core, tail = ordered[:2*cylinders], ordered[2*cylinders:]
    if any(s.get('deleted') for t in ordered for s in t['sectors']):
        return None
    region = complete_uniform_region(core)
    if not region:
        return None
    first = region['recorded'][0]
    observed = first.get('address_convention', {}).get('head_labels')
    if observed != labels or first['size'] != size or first['ids'] != tuple(ids):
        return None
    for t in tail:
        if len(t['sectors']) != 1:
            return None
        s = t['sectors'][0]
        if (s['identified'] or not s['payload_healthy'] or s['size'] != size
                or len(s['payload']) != size or s['id'] in ids
                or s['recorded_cylinder'] != cylinders-1 or s['recorded_head'] not in labels.values()):
            return None
        region['excluded_tracks'].append(dict(
            cylinder=t['cylinder'], head=t['head'], records=1, bytes=size,
            identified=False, id=s['id'], recorded_cylinder=s['recorded_cylinder'],
            recorded_head=s['recorded_head'], reason='Terminal sample without a sector ID'))
        region['retained_source_bytes'] += size
    region.update(kind='recorded_head_labels', head_labels=observed,
                  address_convention=f"Side 0 records head 0x{observed[0]:02X} and side 1 records head 0x{observed[1]:02X}. "
                                     f"{len(tail)} trailing no-ID samples remain outside this view.")
    return region


def xer7_region(tracks):
    """22DISK XER7 reading hypothesis. F0/F2 alone does not select OUTBACK."""
    region = labelled_head_region(tracks, 40, {0: 0xF0, 1: 0xF2}, range(1, 10), 512)
    if not region:
        return None
    # XER7 has two reserved tracks, a 64-entry directory and one-byte
    # allocation pointers. cpmtools derives 175 blocks from the geometry,
    # but the historical DSM is only 162. Do not use the extra space.
    directory = region['recorded'][2*2]['payload'][:64*32]
    for offset in range(0, len(directory), 32):
        entry = directory[offset:offset+32]
        if entry[0] != 0xE5 and (entry[0] > 31 or max(entry[16:]) > 162):
            return None
    region.update(required_order='outback', logical_extent_notice=(
        'XER7 assumes OUTBACK and 163 allocation blocks. The geometry allows 175. '
        'Only read-only access is available.'))
    return region


def terminal_sample_region(tracks, geometry):
    """Complete catalogue volume plus bounded, distinguishable terminal records."""
    if geometry.get('offset') or geometry.get('boot_geometry'):return None
    active,empty=_split_unused_head(tracks)
    ordered=sorted(active,key=lambda t:(t['cylinder'],t['head']))
    if not ordered or len(ordered)>512 or len({(t['cylinder'],t['head']) for t in ordered})!=len(ordered):return None
    size,spt=geometry['sector_size'],geometry['sectors_per_track']
    choices=[]
    for grouping in (1,2):
        count=geometry['tracks']*grouping
        heads={t['head'] for t in ordered}
        if spt%grouping or not 0<len(ordered)-count<=max(3,2*len(heads)):continue
        selected,tail=ordered[:count],ordered[count:]
        region=complete_uniform_region(selected)
        if not region or any(t['size']!=size or len(t['ids'])!=spt//grouping for t in region['recorded']):continue
        # Labelled sides with missing IDs require independent traversal
        # evidence. A generic alternating order can pass a directory check
        # while returning unrelated file data.
        if region['recorded'][0].get('address_convention') and any(
                not r['identified'] for t in tail for r in t['sectors']):
            continue
        last=max(t['cylinder'] for t in selected)
        nominal_ids={r['id'] for t in selected for r in t['sectors']}
        labels={r['recorded_head'] for t in selected if t['cylinder']==last for r in t['sectors']}
        def separate(t,r):
            if not r.get('identified',True) or not r.get('payload_healthy'):return True
            if (r['size']==size and r['recorded_cylinder']==last and r['recorded_head'] in labels
                    and r['id'] not in nominal_ids):return True
            return r['size']!=size and r['recorded_cylinder']==t['cylinder'] and r['recorded_head']==t['head']
        if any(not last<t['cylinder']<=last+2 or not 1<=len(t['sectors'])<=2 or
               not all(separate(t,r) for r in t['sectors']) for t in tail):continue
        # A complete normal track with read errors remains a recovery case.
        if any(len(t['sectors'])==spt//grouping and all(r['size']==size for r in t['sectors']) for t in tail):continue
        region.update(kind='recorded_terminal_samples',retained_source_bytes=sum(len(r['payload']) for t in tracks for r in t['sectors']),
            excluded_tracks=[dict(cylinder=t['cylinder'],head=t['head'],records=len(t['sectors']),bytes=sum(len(r['payload']) for r in t['sectors']),affected_records=sum(not r.get('identified',True) or not r.get('payload_healthy') for r in t['sectors']),reason='Short terminal records have different sizes or non-filesystem addresses outside the complete catalogue volume; original retained') for t in tail])
        region['excluded_tracks']+=_empty_head_report(empty)
        choices.append(region)
    return choices[0] if len(choices)==1 else None


def unused_head_region(tracks):
    """A wholly empty recorded head contributes no sectors to a single-sided view."""
    active,empty=_split_unused_head(tracks)
    if not empty:return None
    region=complete_uniform_region(active) or parameter_bounded_region(active) or unaddressed_tail(active)
    if not region:return None
    region['kind']='recorded_unused_head'
    region['excluded_tracks']+=_empty_head_report(empty)
    region['retained_source_bytes']+=sum(len(r['payload']) for t in empty for r in t['sectors'])
    return region


def _split_unused_head(tracks):
    addresses=[(t['cylinder'],t['head']) for t in tracks]
    if len(set(addresses))!=len(tracks) or not 1<=len(tracks)<=512:return tracks,[]
    if {h for c,h in addresses}!={0,1}:return tracks,[]
    active=[t for t in tracks if t['head']==0];empty=[t for t in tracks if t['head']==1]
    if not active or not any(t['sectors'] for t in active):return tracks,[]
    active_ids={r['id'] for t in active for r in t['sectors']}
    active_cylinders={t['cylinder'] for t in active}
    if any(r.get('identified',True) or not r.get('payload_healthy') or r['recorded_head']!=0
           or r['recorded_cylinder'] not in active_cylinders or r['id'] in active_ids
           for t in empty for r in t['sectors']):return tracks,[]
    # Do not use a few empty records as evidence for discarding a populated side.
    cylinders=sorted(t['cylinder'] for t in empty)
    if cylinders!=list(range(len(cylinders))) or len(empty)<len(active)-2:return tracks,[]
    return active,empty


def _empty_head_report(tracks):
    return [dict(cylinder=t['cylinder'],head=t['head'],records=len(t['sectors']),bytes=sum(len(r['payload']) for r in t['sectors']),
                 reason='No identified sectors recorded anywhere on this physical head; original track records and unaddressed observations retained') for t in tracks]


def repeated_terminal_region(tracks):
    """Retain proven repeats and unaddressed samples after a complete region."""
    ordered=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    if not ordered or len(ordered)>512 or len({(t['cylinder'],t['head']) for t in ordered})!=len(ordered):return None
    boundary=next((i for i,t in enumerate(ordered) if any(not r.get('identified',True) or r['recorded_cylinder']!=t['cylinder'] for r in t['sectors'])),len(ordered))
    prefix,tail=ordered[:boundary],ordered[boundary:]
    if not prefix or not 1<=len(tail)<=8:return None
    region=complete_uniform_region(prefix)
    if not region:return None
    last=max(t['cylinder'] for t in prefix);last_rows={t['head']:t['sectors'] for t in prefix if t['cylinder']==last}
    excluded=[];repeat=False
    for t in tail:
        rows=t['sectors'];reference=last_rows.get(t['head'])
        if not reference or not last<t['cylinder']<=last+8//len(last_rows) or not rows:return None
        by_id={r['id']:r for r in reference};labels={(r['recorded_cylinder'],r['recorded_head']) for r in reference}
        if any(not r.get('payload_healthy') or len(r['payload'])!=r['size'] or (r['recorded_cylinder'],r['recorded_head']) not in labels for r in rows):return None
        if (len(rows)==len(reference) and len({r['id'] for r in rows})==len(rows) and
            all(r.get('identified',True) and r['id'] in by_id and r['size']==by_id[r['id']]['size'] and r['payload']==by_id[r['id']]['payload'] for r in rows)):
            reason='Complete byte-identical reread of the nominal terminal track';repeat=True
        elif len(rows)<=2 and all(not r.get('identified',True) and r['id'] not in by_id for r in rows):
            reason='Unaddressed terminal observation; original retained'
        else:return None
        excluded.append(dict(cylinder=t['cylinder'],head=t['head'],records=len(rows),bytes=sum(len(r['payload']) for r in rows),reason=reason))
    if not repeat:return None
    region.update(kind='recorded_terminal_repeat',excluded_tracks=excluded,
                  retained_source_bytes=sum(len(r['payload']) for t in ordered for r in t['sectors']))
    return region
