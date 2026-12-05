# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify a fully recorded two-sided, head-zero ID convention without rewriting IDs."""

def head_zero_tracks(tracks):
    if not tracks or len(tracks)>512:return None
    by_address={(t['cylinder'],t['head']):t for t in tracks}
    cylinders=sorted({c for c,h in by_address})
    if len(by_address)!=len(tracks) or cylinders!=list(range(len(cylinders))):return None
    if set(by_address)!={(c,h) for c in cylinders for h in (0,1)}:return None
    first=by_address[0,0]['sectors'];count=len(first)
    if not first or 2*count>256:return None
    base=min(s['id'] for s in first);size=first[0]['size'];result=[]
    for (c,h),track in sorted(by_address.items()):
        sectors=sorted(track['sectors'],key=lambda s:s['id'])
        if [s['id'] for s in sectors]!=list(range(base+h*count,base+(h+1)*count)):return None
        for s in sectors:
            if (s['cylinder'],s['head'])!=(c,0) or s['size']!=size or len(s['payload'])!=size or not s['healthy']:return None
        result.append(dict(cylinder=c,head=h,size=size,ids=tuple(s['id'] for s in sectors),payload=b''.join(s['payload'] for s in sectors)))
    return result


def labelled_head_tracks(tracks):
    """Qualify consistent per-side labels using complete physical track evidence.

    Labels must be distinct and stable across all cylinders. Never treat an
    isolated address mismatch, absent side or unhealthy record as a convention.
    """
    if not tracks or len(tracks)>512:return None
    addresses={(t['cylinder'],t['head']) for t in tracks}
    cylinders=sorted({c for c,h in addresses})
    if (len(addresses)!=len(tracks) or cylinders!=list(range(len(cylinders)))
            or addresses!={(c,h) for c in cylinders for h in (0,1)}):return None
    first=tracks[0]['sectors']
    if not first:return None
    ids=sorted(s['id'] for s in first);size=first[0]['size']
    if ids!=list(range(ids[0],ids[0]+len(ids))):return None
    labels={};result=[]
    for t in sorted(tracks,key=lambda t:(t['cylinder'],t['head'])):
        c,h=t['cylinder'],t['head'];rows=sorted(t['sectors'],key=lambda s:s['id'])
        if ([s['id'] for s in rows]!=ids or any(not s['healthy'] or s['cylinder']!=c
                or s['size']!=size or len(s['payload'])!=size for s in rows)):return None
        observed={s['head'] for s in rows}
        if len(observed)!=1:return None
        label=observed.pop()
        if not 0<=label<=255 or labels.setdefault(h,label)!=label:return None
        result.append(dict(cylinder=c,head=h,size=size,ids=tuple(ids),payload=b''.join(s['payload'] for s in rows)))
    if labels[0]==labels[1] or labels=={0:0,1:1}:return None
    convention=dict(kind='recorded_head_labels',head_labels=labels,
                    description='Physical sides have distinct, consistent recorded head labels.')
    for t in result:t['address_convention']=convention
    return result


def convention_tracks(tracks):
    return head_zero_tracks(tracks) or labelled_head_tracks(tracks)
