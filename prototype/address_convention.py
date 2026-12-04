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
