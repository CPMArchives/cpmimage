# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded neighbouring definitions; native cpmtools remains authoritative."""
import hashlib

MAX_TRIALS = 96
MAX_RESULTS = 8


def compatible(geometry, *, shape=None, raw_bytes=None):
    if geometry.get('offset') or geometry.get('boot_geometry'):
        return False
    tracks, sectors, size = (geometry[k] for k in ('tracks','sectors_per_track','sector_size'))
    if shape:
        count, observed_sectors, observed_size = shape
        return size == observed_size and ((tracks == count and sectors == observed_sectors)
             or (2*tracks == count and sectors == 2*observed_sectors))
    return raw_bytes is not None and tracks*sectors*size == raw_bytes


def variants(bases, *, shape=None, raw_bytes=None):
    """Change one field; retain OS/extent/preset semantics from each base."""
    groups=[]
    for name,text,geo in sorted(bases,key=lambda b:b[0]):
        if not compatible(geo,shape=shape,raw_bytes=raw_bytes):continue
        total=geo['tracks']*geo['sectors_per_track'];spt=geo['sectors_per_track']
        options=[('boot_sectors',v) for v in dict.fromkeys((geo['boot_sectors']-spt,geo['boot_sectors']+spt,0,spt,2*spt)) if 0<=v<min(total,8*spt+1) and v!=geo['boot_sectors']]
        options += [('block_size',v) for v in (geo['block_size']//2,geo['block_size']*2) if 1024<=v<=16384 and v>=geo['sector_size']]
        options += [('directory_entries',v) for v in (geo['directory_entries']//2,geo['directory_entries']*2) if 16<=v<=8192]
        if not geo.get('skew_table'):
            options += [('skew',v) for v in (0,2,6) if v!=geo['skew'] and not (v==0 and geo['skew']==1)]
        groups.append((name,text,geo,options))
    base_limited=len(groups)>32
    groups=groups[:32]
    # Round-robin bases prevents one catalogue name from exhausting the budget.
    rows={}
    for index in range(max((len(g[3]) for g in groups),default=0)):
        for name,text,geo,options in groups:
            if index>=len(options):continue
            key,value=options[index]
            directives={'boot_sectors':('boottrk','bootsec'),'block_size':('blocksize',),
                        'directory_entries':('maxdir',),'skew':('skew','skewtab')}
            output={'boot_sectors':'bootsec','block_size':'blocksize','directory_entries':'maxdir','skew':'skew'}
            # Comments about the base's historical capture do not describe this image.
            body=[]
            for line in text.splitlines():
                words=line.split('#',1)[0].split(';',1)[0].split()
                if not words or words[0] in ('diskdef','end',*directives[key]):continue
                body.append(' '+' '.join(words))
            body.append((f' boottrk {value//spt}' if value%spt==0 else f' boottrk 0\n bootsec {value}') if key=='boot_sectors' else f' {output[key]} {value}');body.append('end')
            content='\n'.join(body)+'\n'
            if len(content.encode('ascii'))>8192:
                base_limited=True;continue
            identifier='near-'+hashlib.sha256(content.encode('ascii')).hexdigest()[:12]
            if identifier in rows:
                if name not in rows[identifier]['based_on']:rows[identifier]['based_on'].append(name)
                continue
            rows[identifier]=dict(id=identifier,definition='diskdef '+identifier+'\n'+content,
                based_on=[name],change=dict(field=key,before=geo[key],after=value))
    return list(rows.values())[:MAX_TRIALS],base_limited or len(rows)>MAX_TRIALS


def layout_comments(*, tracks=None, raw_hypothesis=None, side_order=None, preset='',source_sha256=''):
    """Record observations or labelled hypotheses; never infer RAW physical facts."""
    notes=[]
    if tracks:
        cylinders=sorted({t.cylinder for t in tracks});heads=sorted({t.head for t in tracks})
        shapes={(t.size,len(t.sectors),tuple(sorted(t.sectors))) for t in tracks}
        if len(shapes)==1:
            size,count,ids=next(iter(shapes))
            notes.append(f'# LibDsk observed capture: {len(cylinders)} cylinders, {len(heads)} heads, {count} sectors/track, {size} bytes/sector.')
            if ids and ids==tuple(range(ids[0],ids[0]+len(ids))):notes.append(f'# Recorded sector IDs: {ids[0]}..{ids[-1]}.')
        modes=sorted({t.mode for t in tracks})
        if len(modes)==1 and type(modes[0]) is int and modes[0] in range(6):
            mode=modes[0];notes.append(f'# Recorded mode: {"MFM" if mode>=3 else "FM"}, {(500,300,250)[mode%3]} kbps.')
    elif raw_hypothesis:
        h=raw_hypothesis
        notes.append(f'# RAW geometry hypothesis (not observed): {h["cylinders"]} cylinders, {h["heads"]} heads, {h["sectors_per_track"]} sectors/track, {h["sector_size"]} bytes/sector.')
        notes.append('# RAW source order hypothesis: '+h['source_order']+'.')
    else:notes.append('# Catalogue geometry is a filesystem hypothesis; physical geometry is not established from RAW length.')
    if side_order in ('alternating','side_major','outback'):
        name={'alternating':'SIDES_ALT','side_major':'SIDES_OUTOUT','outback':'SIDES_OUTBACK'}[side_order]
        notes.append(f'# Tested logical track order: {name} ({side_order}); sector slots use ascending recorded IDs.')
        notes.append('# Filesystem skew is applied separately; these comments do not reorder image bytes.')
    if preset:
        notes.append('# LibDsk base preset: '+preset+'.')
        notes.append('# Recorded evidence and the tested order take precedence over preset defaults.')
    if source_sha256:notes.append('# Source SHA-256: '+source_sha256)
    return '\n'.join(notes)+'\n'
