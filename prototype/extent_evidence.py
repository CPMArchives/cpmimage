# SPDX-License-Identifier: GPL-3.0-or-later
"""Directory extent continuity, independent of a successful file listing."""

def extent_gaps(data, geometry):
    # Other directory dialects require their own interpretation.
    g=geometry
    if g.get('os_flags')!=1 or g.get('boot_geometry'):return []
    size,spt=g['sector_size'],g['sectors_per_track']
    table=g.get('skew_table') or []
    if not table:
        j=0
        for _ in range(spt):
            while j in table:j=(j+1)%spt
            table.append(j);j=(j+g['skew'])%spt
    if sorted(table)!=list(range(spt)):return []
    directory=bytearray()
    for lba in range(g['boot_sectors'],g['boot_sectors']+(g['directory_entries']*32+size-1)//size):
        track,slot=divmod(lba,spt);start=g.get('offset',0)+(track*spt+table[slot])*size
        if start+size>len(data):return [] # The native coverage check reports this.
        directory.extend(data[start:start+size])
    files={};factor=g['extent_factor']
    for off in range(0,g['directory_entries']*32,32):
        e=directory[off:off+32]
        if e[0]>31:continue
        name=bytes([e[0]])+bytes(v&127 for v in e[1:12])
        extent=e[12]+32*e[14]
        start=(extent//factor)*factor*16384
        length=((extent%factor)*128+e[15])*128
        files.setdefault(name,[]).append((start,length))
    findings=[]
    for name,parts in files.items():
        cursor=0
        for start,length in sorted(parts):
            if start!=cursor:
                findings.append(dict(code='extent_discontinuity',name=name[1:].decode('ascii',errors='replace'),expected=cursor,observed=start))
                break
            cursor+=length
    return findings
