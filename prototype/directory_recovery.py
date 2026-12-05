# SPDX-License-Identifier: GPL-3.0-or-later
"""Quarantine whole files with allocation conflicts in a private directory copy.

This does not select geometry or diagnose historical damage. Callers must have
independent recorded parameter evidence for the proposed reading layout.
"""
from collections import defaultdict


def quarantine(directory, geometry):
    g=geometry;block=g['block_size']
    blocks=((g['tracks']*g['sectors_per_track']-g['boot_sectors'])*g['sector_size'])//block
    reserved=(g['directory_entries']*32+block-1)//block
    width=1 if blocks<=256 else 2
    owners=defaultdict(list);groups=defaultdict(list);reasons=defaultdict(list)
    for slot in range(g['directory_entries']):
        e=directory[slot*32:(slot+1)*32]
        if len(e)!=32:raise ValueError('Incomplete directory bytes')
        if e[0]==229 or (g['os_flags']==7 and 16<=e[0]<=33):continue
        if e[0]>15 or e[12]>31 or e[14]>63 or e[15]>128:
            raise ValueError('Unsupported directory record')
        stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip()
        ext=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip()
        if not stem and not ext:raise ValueError('Blank filename')
        name=f'{e[0]:02d}'+stem.upper()+('.'+ext.upper() if ext else '')
        ex=e[12]+32*e[14]
        groups[name].append((slot,ex*16384+e[15]*128))
        for pointer,i in enumerate(range(16,32,width)):
            b=int.from_bytes(e[i:i+width],'little')
            if not b:continue
            owners[b].append(dict(name=name,slot=slot,pointer=pointer))
            if b<reserved or b>=blocks:
                reasons[name].append(dict(kind='allocation_outside_file_area',slot=slot,pointer=pointer,block=b))
    for b,refs in owners.items():
        if len(refs)<2:continue
        for ref in refs:
            reasons[ref['name']].append(dict(kind='shared_allocation',block=b,references=refs))
    if not reasons:return None
    if not set(groups)-set(reasons):raise ValueError('No unaffected file groups')
    filtered=bytearray(directory);withheld=[];records=[]
    for name,findings in reasons.items():
        withheld.append(dict(name=name,bytes=max(end for slot,end in groups[name]),unavailable_sectors=[],allocation_findings=findings))
        for slot,end in groups[name]:
            records.append(dict(slot=slot,name=name,record=directory[slot*32:(slot+1)*32].hex()))
            filtered[slot*32:(slot+1)*32]=b'\xe5'*32
    return dict(directory=bytes(filtered),blocked_files=withheld,withheld_directory_records=records)
