# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only filesystem regions; original capture bytes remain authoritative."""
import hashlib


def definition_for_view(text, tracks, offset):
    lines=[]
    for line in text.splitlines():
        words=line.split('#',1)[0].split(';',1)[0].split()
        if not words or words[0] in ('tracks','boottrk','bootsec','offset'):continue
        if words[0]=='end':
            lines += [f' tracks {tracks}',f' offset {offset}',' boottrk 0']
        lines.append(' '.join(words))
    return '\n'.join(lines)+'\n'


def candidates(data,container,geometry,definition,recorded=None,head_zero=False,observed_mixed=False):
    if geometry.get('boot_geometry'):return []
    if geometry.get('offset'):
        # A cpmtools RAW definition may locate a fully recorded mixed boot
        # prefix with an exact byte offset rather than nominal boot tracks.
        if container=='raw' or not recorded or geometry.get('boot_sectors'):return []
        size,spt=geometry['sector_size'],geometry['sectors_per_track']
        addresses=[(t['cylinder'],t['head']) for t in recorded]
        heads=sorted({h for c,h in addresses});cylinders=sorted({c for c,h in addresses})
        if heads not in ([0],[0,1]) or len(set(addresses))!=len(addresses) or cylinders!=list(range(len(cylinders))) or set(addresses)!={(c,h) for c in cylinders for h in heads}:return []
        orders=[('alternating',sorted(recorded,key=lambda t:(t['cylinder'],t['head'])))]
        if heads==[0,1]:orders.append(('side_major',sorted(recorded,key=lambda t:(t['head'],t['cylinder']))))
        views=[]
        for order,tracks in orders:
            for index in range(1,min(9,len(tracks))):
                prefix,tail=tracks[:index],tracks[index:]
                if sum(len(t['payload']) for t in prefix)!=geometry['offset'] or len(tail)!=geometry['tracks']:continue
                ids=tail[0]['ids']
                if len(ids)!=spt or any(t['size']!=size or t['ids']!=ids or len(t['payload'])!=size*spt for t in tail):continue
                views.append(dict(payload=b''.join(t['payload'] for t in tracks),definition=definition,kind='mixed_boot_prefix',prefix_bytes=geometry['offset'],retained_source_bytes=sum(len(t['payload']) for t in tracks),order=order))
        unique={}
        for view in views:unique.setdefault(hashlib.sha256(view['payload']).digest(),view)
        return list(unique.values())
    size,spt=geometry['sector_size'],geometry['sectors_per_track']
    expected=geometry['tracks']*spt*size;boot_bytes=geometry['boot_sectors']*size
    data_bytes=expected-boot_bytes
    result=[]
    if container=='raw' and not head_zero:
        # Catalogue-based filesystem boundaries, not inferred physical geometry.
        if expected<len(data)<=expected+spt*size:
            result.append(dict(payload=data[:expected],definition=definition,kind='extra_capture_tail',
                retained_source_bytes=len(data),unmapped_tail_bytes=len(data)-expected,order='as_stored'))
        prefix=len(data)-data_bytes
        observed=bool(isinstance(observed_mixed,dict) and prefix in observed_mixed['prefix_boundaries']
                      and prefix<=65536 and size==observed_mixed['shape'][2] and spt%observed_mixed['shape'][1]==0)
        if 0<=prefix and (prefix<boot_bytes or observed) and (prefix%size==0 or observed) and data_bytes%(spt*size)==0:
            result.append(dict(payload=data,definition=definition_for_view(definition,data_bytes//(spt*size),prefix),
                kind='mixed_boot_prefix' if observed else 'reserved_prefix_hypothesis',prefix_bytes=prefix,retained_source_bytes=len(data),order='as_stored'))
        return result
    if not recorded:return []
    if head_zero:
        grouping=2 if len(recorded)==2*geometry['tracks'] and spt%2==0 else 1
        if (len(recorded)!=grouping*geometry['tracks']
                or grouping==2 and {t['head'] for t in recorded}!={0,1}
                or any(t['size']!=size or len(t['ids'])!=spt//grouping for t in recorded)):return []
        convention=recorded[0].get('address_convention',{})
        return [dict(payload=b''.join(t['payload'] for t in sorted(recorded,key=key)),definition=definition,
                     kind=convention.get('kind','recorded_head_zero'),retained_source_bytes=expected,order=order,logical_track_grouping=grouping,
                     address_convention=convention.get('description','Physical heads select tracks; recorded head IDs remain zero; sector ID ranges distinguish sides.'),
                     **({'head_labels':convention['head_labels']} if convention else {}))
                for order,key in (('alternating',lambda t:(t['cylinder'],t['head'])),('side_major',lambda t:(t['head'],t['cylinder']))) ]
    addresses=[(t['cylinder'],t['head']) for t in recorded]
    if len(set(addresses))!=len(addresses):return []
    heads=sorted({h for c,h in addresses});cylinders=sorted({c for c,h in addresses})
    if heads not in ([0],[0,1]) or cylinders!=list(range(len(cylinders))):return []
    # Extra captured tracks can lie beyond a complete, bounded filesystem region.
    orders=[('alternating',sorted(recorded,key=lambda t:(t['cylinder'],t['head'])))]
    if heads==[0,1]:orders.append(('side_major',sorted(recorded,key=lambda t:(t['head'],t['cylinder']))))
    for order,tracks in orders:
        first=tracks[0];count=len(first['ids'])
        if first['size']==size and count and expected%(size*count)==0:
            needed=expected//(size*count);selected=tracks[:needed];extra=tracks[needed:]
            # Small over-captures are bounded; a large excluded region is not a format match.
            if 0<len(extra)<=2 and len(selected)==needed and all(t['size']==size and len(t['ids'])==count and t['ids']==first['ids'] for t in selected):
                # Never skip a track inside the bounded prefix or include another side implicitly.
                keys=[(t['cylinder'],t['head']) for t in selected]
                if heads==[0]:complete=keys==[(c,0) for c in range(needed)]
                else:
                    extent=needed//2
                    complete=needed%2==0 and set(keys)=={(c,h) for c in range(extent) for h in (0,1)}
                if complete:
                    result.append(dict(payload=b''.join(t['payload'] for t in selected),definition=definition,
                        kind='extra_capture_tracks',unmapped_tracks=[dict(cylinder=t['cylinder'],head=t['head'],bytes=len(t['payload'])) for t in extra],
                        retained_source_bytes=sum(len(t['payload']) for t in tracks),order=order))
        # Skip a fully observed nonuniform boot prefix through a byte offset, without padding.
        if not boot_bytes or data_bytes%(spt*size):continue
        for index in range(1,min(9,len(tracks))):
            tail=tracks[index:];prefix=tracks[:index]
            if not tail:continue
            ids=tail[0]['ids'];count=len(ids)
            if any(t['size']!=size or t['ids']!=ids for t in tail):continue
            if sum(len(t['payload']) for t in tail)!=data_bytes:continue
            if all(t['size']==size and len(t['ids'])==count for t in prefix):continue
            prefix_bytes=sum(len(t['payload']) for t in prefix)
            if prefix_bytes>65536:continue # Bounded observed prefix; its sector sizes may differ substantially.
            if heads==[0,1] and set(addresses)!={(c,h) for c in cylinders for h in heads}:continue
            result.append(dict(payload=b''.join(t['payload'] for t in tracks),
                definition=definition_for_view(definition,data_bytes//(spt*size),prefix_bytes),
                kind='mixed_boot_prefix',prefix_bytes=prefix_bytes,retained_source_bytes=sum(len(t['payload']) for t in tracks),order=order))
    # One identical byte interpretation needs no artificial side-order ambiguity.
    unique={}
    for row in result:
        key=(hashlib.sha256(row['payload']).digest(),row['definition'])
        if key not in unique:unique[key]=row
    return list(unique.values())
