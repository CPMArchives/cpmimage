# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded CP/M 2.2 recovery; unavailable bytes never become export evidence."""
from collections import defaultdict


class RecoveryError(ValueError):
    pass


def plan(tracks, geometry):
    """Require one complete, unambiguous single-head sector-ID convention.

    Only classic CP/M allocation is covered initially. The private probe uses
    zeroes for unavailable slots solely to ask cpmtools about known directory
    bytes. File data and boot exports must pass the independent coverage map.
    """
    g=geometry
    if g.get('offset') or g.get('boot_geometry') or g.get('os_flags')!=1:
        raise RecoveryError('Recovery currently requires a CP/M 2.2 single-head layout without an offset.')
    size,spt,count=g['sector_size'],g['sectors_per_track'],g['tracks']
    block,dirs,boot,factor=g['block_size'],g['directory_entries'],g['boot_sectors'],g['extent_factor']
    if not (128<=size<=8192 and size&(size-1)==0 and 1<=spt<=256 and 1<=count<=256 and
            1024<=block<=16384 and block%size==0 and 1<=dirs<=4096 and 1<=factor<=32):
        raise RecoveryError('Unsupported recovery geometry.')
    if count*spt*size>16*1024*1024 or not 0<=boot<count*spt:
        raise RecoveryError('Unsupported recovery extent.')
    if len(tracks)!=count or {(t['cylinder'],t['head']) for t in tracks}!={(c,0) for c in range(count)}:
        raise RecoveryError('Recovery requires every physical track and one head.')
    conventions=set()
    for t in tracks:
        ids=sorted(s['id'] for s in t['sectors'])
        if len(ids)==spt and ids==list(range(ids[0],ids[0]+spt)) and all(s['healthy'] and s['size']==size for s in t['sectors']):
            conventions.add(tuple(ids))
    if len(conventions)!=1:raise RecoveryError('The sector-ID convention is unavailable or ambiguous.')
    ids=next(iter(conventions));observed=defaultdict(list)
    for t in tracks:
        for s in t['sectors']:
            observed[t['cylinder'],t['head'],s['id']].append(s)
    known={};missing=[];duplicates=[];excluded=[]
    for c in range(count):
        for sid in ids:
            address=(c,0,sid);rows=observed.get(address,[])
            if rows and all(s['healthy'] and s['size']==size and len(s['payload'])==size for s in rows) and len({s['payload'] for s in rows})==1:
                known[address]=rows[0]['payload']
                if len(rows)>1:duplicates.append(list(address))
            else:missing.append(list(address))
    for a,rows in observed.items():
        if a[2] not in ids:excluded.append(dict(address=list(a),records=len(rows)))
    if not missing and not duplicates and not excluded:
        raise RecoveryError('This capture does not require sparse recovery.')
    table=g.get('skew_table')
    if not table:
        table=[];j=0
        for _ in range(spt):
            while j in table:j=(j+1)%spt
            table.append(j);j=(j+g['skew'])%spt
    if sorted(table)!=list(range(spt)):raise RecoveryError('Invalid skew table.')
    def address(lba):
        c,s=divmod(lba,spt)
        return (c,0,ids[table[s]])
    def read(lba):return known.get(address(lba))
    directory=[]
    for lba in range(boot,boot+(dirs*32+size-1)//size):
        payload=read(lba)
        if payload is None:raise RecoveryError('Directory bytes are unavailable; use sector inspection.')
        directory.append(payload)
    raw_directory=b''.join(directory)[:dirs*32]
    groups=defaultdict(list)
    for off in range(0,len(raw_directory),32):
        e=raw_directory[off:off+32]
        if e[0]==229:continue
        if e[0]>31 or e[15]>128 or e[12]>31 or e[14]>63:
            raise RecoveryError('Unsupported or invalid directory record.')
        stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip()
        suffix=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip()
        name=f'{e[0]:02d}'+stem+('.'+suffix if suffix else '')
        groups[name].append(e)
    total_blocks=((count*spt-boot)*size)//block
    width=1 if total_blocks<=256 else 2
    exports={};blocked=[];lengths={}
    for name,extents in groups.items():
        pieces={};used_groups=set();gaps=[];end=0
        for e in extents:
            ex=e[12]+32*e[14];group=ex//factor
            if group in used_groups:raise RecoveryError('Duplicate file extents require inspection.')
            used_groups.add(group)
            length=((ex%factor)*128+e[15])*128;start=group*factor*16384;end=max(end,start+length)
            blocks=[int.from_bytes(e[i:i+width],'little') for i in range(16,32,width)]
            if length>len(blocks)*block:raise RecoveryError('Extent length exceeds its allocation.')
            remaining=length;payload=bytearray()
            for b in blocks:
                if not remaining:break
                if not b or b>=total_blocks:raise RecoveryError('Invalid or missing allocation block.')
                for slot in range(block//size):
                    if not remaining:break
                    n=min(size,remaining);lba=boot+b*(block//size)+slot;p=read(lba)
                    if p is None:gaps.append(list(address(lba)))
                    else:payload.extend(p[:n])
                    remaining-=n
            if remaining:raise RecoveryError('Incomplete allocation references.')
            pieces[start]=(length,bytes(payload))
        cursor=0;data=bytearray()
        for start,(length,payload) in sorted(pieces.items()):
            if start!=cursor:raise RecoveryError('Missing file extent; use sector inspection.')
            cursor+=length;data.extend(payload)
        lengths[name]=end
        if gaps:blocked.append(dict(name=name,bytes=end,unavailable_sectors=gaps))
        else:exports[name]=bytes(data)
    boot_missing=[list((c,0,ids[s])) for lba in range(boot) for c,s in [divmod(lba,spt)] if (c,0,ids[s]) not in known]
    probe=b''.join(known.get((c,0,sid),bytes(size)) for c in range(count) for sid in ids)
    report=dict(kind='intact_file_recovery',missing_sectors=missing,identical_duplicates=duplicates,
                excluded_records=excluded,blocked_files=blocked,files=len(exports),
                boot_complete=not boot_missing,boot_missing_sectors=boot_missing,
                boot_bytes=boot*size,sector_ids=list(ids),read_only=True)
    return dict(probe=probe,exports=exports,lengths=lengths,report=report)
