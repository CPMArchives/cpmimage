# SPDX-License-Identifier: GPL-3.0-or-later
"""Directory extent continuity, independent of a successful file listing."""

def sector_order(g):
    spt = g['sectors_per_track']
    table = g.get('skew_table')
    if table:
        return table if sorted(table) == list(range(spt)) else None
    # Some hard-disk definitions have tens of thousands of sectors per track.
    # For step zero the next free slot is always the next sequential sector.
    step = g['skew']
    if step in (0, 1):
        return range(spt)
    order = []
    used = bytearray(spt)
    j = 0
    for _ in range(spt):
        while used[j]:
            j = (j + 1) % spt
        used[j] = 1
        order.append(j)
        j = (j + step) % spt
    return order


def directory_bytes(data, geometry):
    if geometry.get('boot_geometry'):return None
    return _directory_bytes(data, geometry, sector_order(geometry))


def _directory_bytes(data, g, table):
    if table is None:return None
    size,spt=g['sector_size'],g['sectors_per_track']
    directory=bytearray()
    for lba in range(g['boot_sectors'],g['boot_sectors']+(g['directory_entries']*32+size-1)//size):
        track,slot=divmod(lba,spt);start=g.get('offset',0)+(track*spt+table[slot])*size
        if start+size>len(data):return None
        directory.extend(data[start:start+size])
    return bytes(directory[:g['directory_entries']*32])


def cpm_plus_timestamps(data, geometry):
    """Recognize timestamp records by slot and BCD fields, never by filenames."""
    directory=directory_bytes(data,geometry)
    if directory is None:return False
    stamps=0;files=0
    def bcd(v,limit):return v&15<10 and v>>4<10 and (v>>4)*10+(v&15)<=limit
    for slot in range(len(directory)//32):
        e=directory[slot*32:(slot+1)*32]
        if e[0]==0x21:
            if slot%4!=3:return False
            active=0
            for index,base in enumerate((1,11,21)):
                previous=directory[(slot-3+index)*32]
                if previous not in (*range(16),0x20):continue
                active+=1
                for off in (base,base+4):
                    if not bcd(e[off+2],23) or not bcd(e[off+3],59):return False
            stamps+=bool(active)
        elif e[0]<16:files+=1
        elif e[0] not in (*range(16,33),229):return False
    return bool(stamps and files)


def extent_gaps(data, geometry):
    # Other directory dialects require their own interpretation.
    g=geometry
    if g.get('os_flags') not in (1,7) or g.get('boot_geometry'):return []
    order=sector_order(g)
    directory=_directory_bytes(data,g,order)
    if directory is None:return [] # Native coverage checks report unavailable bytes.
    size,spt=g['sector_size'],g['sectors_per_track']
    files={};factor=g['extent_factor'];findings=[]
    for off in range(0,g['directory_entries']*32,32):
        e=directory[off:off+32]
        if g['os_flags']==7 and (e[0] in (0x20,0x21) or 16<=e[0]<=31):continue
        if e[0]>31:continue
        name=bytes([e[0]])+bytes(v&127 for v in e[1:12])
        extent=e[12]+32*e[14]
        start=(extent//factor)*factor*16384
        length=((extent%factor)*128+e[15])*128
        files.setdefault(name,[]).append((start,length))
        # A readable listing does not prove that its declared bytes have blocks.
        # Some readers return zeroes after an early zero allocation pointer.
        if all(key in g for key in ('tracks','block_size','directory_blocks')):
            blocks=g.get('allocation_blocks', ((g['tracks']*spt-g['boot_sectors'])*size)//g['block_size'])
            width=1 if blocks<=256 else 2
            needed=(length+g['block_size']-1)//g['block_size']
            pointers=[int.from_bytes(e[i:i+width],'little') for i in range(16,32,width)]
            if needed>len(pointers) or any(not g['directory_blocks']<=b<blocks for b in pointers[:needed]):
                findings.append(dict(code='incomplete_allocation',name=name[1:].decode('ascii',errors='replace'),
                                     required_blocks=needed,allocation=pointers[:needed]))
            else:
                remaining=length
                for block in pointers[:needed]:
                    count=min(remaining,g['block_size'])
                    for part in range((count+size-1)//size):
                        lba=g['boot_sectors']+block*(g['block_size']//size)+part
                        track,slot=divmod(lba,spt);physical=g.get('offset',0)+(track*spt+order[slot])*size
                        if physical+min(size,count-part*size)>len(data):
                            findings.append(dict(code='unavailable_file_payload',name=name[1:].decode('ascii',errors='replace'),offset=physical))
                            break
                    remaining-=count
    for name,parts in files.items():
        cursor=0
        for start,length in sorted(parts):
            if start!=cursor:
                findings.append(dict(code='extent_discontinuity',name=name[1:].decode('ascii',errors='replace'),expected=cursor,observed=start))
                break
            cursor+=length
    return findings
