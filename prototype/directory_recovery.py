# SPDX-License-Identifier: GPL-3.0-or-later
"""Quarantine whole files with allocation conflicts in a private directory copy.

This does not select geometry or diagnose historical damage. Callers must have
independent recorded parameter evidence for the proposed reading layout.
"""
from collections import defaultdict


def quarantine(directory, geometry):
    g=geometry;block=g['block_size']
    blocks=g.get('allocation_blocks', ((g['tracks']*g['sectors_per_track']-g['boot_sectors'])*g['sector_size'])//block)
    reserved=(g['directory_entries']*32+block-1)//block
    width=1 if blocks<=256 else 2
    max_user=31 if g['os_flags']&1 and not g['os_flags']&4 else 15
    owners=defaultdict(list);groups=defaultdict(list);reasons=defaultdict(list);opaque=[];identical_records={}
    for slot in range(g['directory_entries']):
        e=directory[slot*32:(slot+1)*32]
        if len(e)!=32:raise ValueError('Incomplete directory bytes')
        if e[0]==229 or (g['os_flags']==7 and 16<=e[0]<=33):continue
        label=bytes(v&127 for v in e[1:12])
        if e[0]>31 and e[12:]==bytes(20) and label.strip() and all(32<=v<127 for v in label):
            opaque.append(dict(slot=slot,status=e[0],record=e.hex(),reason='Unrecognized nonallocating directory record; original bytes retained, interpretation unresolved'))
            continue
        if e[0]>max_user or e[12]>31 or e[14]>63 or e[15]>128:
            raise ValueError('Unsupported directory record')
        stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip()
        ext=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip()
        if not stem and not ext:raise ValueError('Blank filename')
        name=f'{e[0]:02d}'+stem.upper()+('.'+ext.upper() if ext else '')
        key=bytes(e)
        if key in identical_records:
            if len(reasons[name])<8:reasons[name].append(dict(kind='duplicate_directory_record',slot=slot,other_slot=identical_records[key],record=e.hex()))
        else:identical_records[key]=slot
        ex=e[12]+32*e[14]
        groups[name].append((slot,ex*16384+e[15]*128))
        for pointer,i in enumerate(range(16,32,width)):
            b=int.from_bytes(e[i:i+width],'little')
            if not b:continue
            owners[b].append(dict(name=name,slot=slot,pointer=pointer))
            if b<reserved or b>=blocks:
                if len(reasons[name])<8:reasons[name].append(dict(kind='allocation_outside_file_area',slot=slot,pointer=pointer,block=b))
    for b,refs in owners.items():
        if len(refs)<2:continue
        # Every owner is withheld, even when the displayed reference details
        # are capped. A heavily cross-linked directory must not expand quadratically.
        for name in sorted({ref['name'] for ref in refs}):
            if len(reasons[name])<8:
                reasons[name].append(dict(kind='shared_allocation',block=b,references=refs[:4],
                    reference_count=len(refs),omitted_references=max(0,len(refs)-4)))
    if not reasons and not opaque:return None
    if not set(groups)-set(reasons):raise ValueError('No unaffected file groups')
    if len(reasons)>64 or len(opaque)+sum(len(groups[n]) for n in reasons)>256:
        raise ValueError('Directory findings exceed the bounded recovery budget')
    filtered=bytearray(directory);withheld=[];records=list(opaque)
    for record in opaque:filtered[record['slot']*32:(record['slot']+1)*32]=b'\xe5'*32
    for name,findings in reasons.items():
        withheld.append(dict(name=name,bytes=max(end for slot,end in groups[name]),unavailable_sectors=[],allocation_findings=findings))
        for slot,end in groups[name]:
            records.append(dict(slot=slot,name=name,record=directory[slot*32:(slot+1)*32].hex()))
            filtered[slot*32:(slot+1)*32]=b'\xe5'*32
    records.sort(key=lambda record:record['slot'])
    return dict(directory=bytes(filtered),blocked_files=withheld,withheld_directory_records=records)
