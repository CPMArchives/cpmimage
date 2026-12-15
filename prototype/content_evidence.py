# SPDX-License-Identifier: GPL-3.0-or-later
"""Positive file-content corroboration, never historical machine identification."""
import json


def load_signatures(path):
    if not path.is_file():return {}
    records=json.loads(path.read_text())
    if records.get('schema_version')!=1:raise ValueError('Unsupported content-signature catalogue')
    result={}
    for row in records['signatures']:
        result.setdefault((row['name'].upper(),row['bytes']),{})[row['sha256']]=row['qualified_sources']
    return result


def basename(name):
    return (name[2:] if len(name)>2 and name[:2].isdigit() else name).upper()


def shortlist(entries,signatures,limit=3):
    rows=[];seen=set()
    for e in sorted(entries,key=lambda r:(r['size'],r['name'])):
        name=basename(e['name'])
        if name in seen or (name,e['size']) not in signatures or e['size']>65536:continue
        seen.add(name);rows.append(e)
        if len(rows)==limit:break
    return rows


def manifest_matches(manifest,signatures):
    matches=[];seen=set()
    for row in manifest:
        name=basename(row['name']);sources=signatures.get((name,row['bytes']),{}).get(row['sha256'])
        key=(name,row['bytes'],row['sha256'])
        if not sources or key in seen:continue
        seen.add(key);matches.append(dict(name=row['name'],bytes=row['bytes'],sha256=row['sha256'],
                                         qualified_source_count=len(sources),reference_sources=sources[:2]))
    return dict(checked_files=len(manifest),matches=matches[:3],matched_files=len(matches),
                matched_bytes=sum(r['bytes'] for r in matches),positive_evidence_only=True,
                historical_identity_confirmed=False)


def geometry_key(g):
    """Normalize equivalent cpmtools byte-addressing units for hash reuse."""
    n=g['sectors_per_track'];size=g['sector_size'];table=list(g.get('skew_table') or [])
    if not table:
        j=0
        for _ in range(n):
            while j in table:j=(j+1)%n
            table.append(j);j=(j+g.get('skew',1))%n
    factor=size//128;pattern=[slot*factor+p for slot in table for p in range(factor)]
    for period in range(1,len(pattern)+1):
        if len(pattern)%period==0 and all(pattern[i]==(i//period)*period+pattern[i%period] for i in range(len(pattern))):
            pattern=pattern[:period];break
    return (g.get('offset',0),g['tracks']*n*size,g['boot_sectors']*size,g['block_size'],
            g['directory_entries'],g['directory_blocks'],g['extent_factor'],g['os_flags'],g.get('allocation_blocks'),tuple(pattern))
