# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded CP/M 2.2 recovery; unavailable bytes never become export evidence."""
from collections import defaultdict
import hashlib

from content_evidence import manifest_matches


class RecoveryError(ValueError):
    pass


def plan(tracks, geometry, *, directory_findings=False, signatures=None):
    """Recover covered bytes; a missing track is never evidence of zeroes."""
    heads=sorted({t['head'] for t in tracks})
    if heads==[0]:return _single_head_plan(tracks,geometry,directory_findings=directory_findings)
    if heads!=[0,1] or geometry['tracks']%2:
        raise RecoveryError('Recovery requires an established one- or two-head layout.')
    count=geometry['tracks']//2;spt=geometry['sectors_per_track'];size=geometry['sector_size']
    by_address={(t['cylinder'],t['head']):t for t in tracks}
    if len(by_address)!=len(tracks) or any(c<0 for c,h in by_address):
        raise RecoveryError('Recovery requires unique physical track addresses.')
    extras=[t for t in tracks if t['cylinder']>=count]
    nominal=[t for t in tracks if t['cylinder']<count];labels={}
    for head in heads:
        observed={s.get('recorded_head',head) for t in nominal if t['head']==head for s in t['sectors']
                  if s.get('identified',True) and s.get('payload_healthy',s['healthy'])
                  and s.get('recorded_cylinder',t['cylinder'])==t['cylinder']}
        if len(observed)!=1:raise RecoveryError('Recorded head labels are inconsistent.')
        labels[head]=next(iter(observed))
    by_address={(t['cylinder'],t['head']):dict(t,sectors=[dict(s,healthy=
        s.get('payload_healthy',s['healthy']) and s.get('identified',True)
        and s.get('recorded_cylinder',t['cylinder'])==t['cylinder']
        and s.get('recorded_head',t['head'])==labels[t['head']]) for s in t['sectors']]) for t in nominal}
    nominal=list(by_address.values())
    conventions=[]
    for head in heads:
        observed={tuple(sorted(s['id'] for s in t['sectors'])) for t in nominal if t['head']==head
                  and len(t['sectors'])==spt and all(s['healthy'] and s['size']==size for s in t['sectors'])}
        if len(observed)!=1:raise RecoveryError('Each physical head needs one unambiguous healthy sector-ID convention.')
        conventions.append(next(iter(observed)))
    if any(ids!=tuple(range(ids[0],ids[0]+spt)) for ids in conventions):
        raise RecoveryError('Recovery requires contiguous recorded sector IDs on each head.')
    if labels[0]==labels[1] and set(conventions[0])&set(conventions[1]):
        raise RecoveryError('Shared recorded head labels require disjoint sector-ID ranges.')
    labelled = labels[0] != labels[1] and labels != {0: 0, 1: 1}
    # A larger definition must not bypass the terminal-sample check by
    # treating unaddressed trailing records as ordinary missing sectors.
    if labelled:
        last_id = max(t['cylinder'] for t in nominal
                      if any(s.get('identified', True) for s in t['sectors']))
        if any(t['cylinder'] > last_id and t['sectors'] for t in nominal):
            raise RecoveryError('The selected layout extends beyond the last addressed cylinder.')
    labelled_tail = bool(extras and labelled)
    extra_report=[]
    all_ids=set(conventions[0])|set(conventions[1])
    for t in extras:
        rows=t['sectors']
        if (len(extras)>8 or not count<=t['cylinder']<count+4 or not 1<=len(rows)<=2
                or any(s.get('identified',True) or not s.get('payload_healthy',False)
                       or s['id'] in all_ids or s.get('recorded_cylinder')!=count-1
                       or s.get('recorded_head') not in labels.values() for s in rows)):
            raise RecoveryError('Trailing observations do not establish an unaddressed scan tail.')
        extra_report.append(dict(cylinder=t['cylinder'],head=t['head'],records=len(rows),
                                 reason='Unaddressed terminal scan samples; original records retained'))
    accepted=[]
    for order,addresses in (('alternating',[(c,h) for c in range(count) for h in heads]),
                            ('side_major',[(c,h) for h in heads for c in range(count)])):
        mapped=[dict(cylinder=i,head=0,sectors=[dict(s,id=s['id']-conventions[a[1]][0])
                    for s in by_address.get(a,{}).get('sectors',[])])
                for i,a in enumerate(addresses)]
        file_tracks = {} if labelled_tail and order == 'alternating' else None
        try:recovery=_single_head_plan(mapped,geometry,allow_complete=bool(extra_report),
                                       directory_findings=directory_findings, file_tracks=file_tracks)
        except (RecoveryError,UnicodeError):continue
        def physical(a):
            c,h=addresses[a[0]]
            return [c,h,a[2]+conventions[h][0]]
        report=recovery['report']
        for key in ('missing_sectors','identical_duplicates','boot_missing_sectors'):
            report[key]=[physical(a) for a in report[key]]
        for item in report['blocked_files']:
            item['unavailable_sectors']=[physical(a) for a in item['unavailable_sectors']]
        for item in report['excluded_records']:item['address']=physical(item['address'])
        report.update(order=order,physical_heads=2,
                      head_labels={str(h):labels[h] for h in heads},excluded_tracks=extra_report,
                      address_convention='Physical heads retain their stable recorded head labels and sector-ID ranges.',
                      sector_ids=list(conventions[0]),sector_ids_by_head={str(h):list(conventions[h]) for h in heads},
                      missing_physical_tracks=[list(a) for a in addresses if a not in by_address])
        accepted.append((recovery,file_tracks))
    if len(accepted)!=1:
        raise RecoveryError('Workbench could not verify a single side order for reading the two sides. Check the format and track order.')
    recovery, file_tracks = accepted[0]
    if labelled_tail:
        # F0/F2 plus a scan tail occurs on both Xerox OUTBACK and sparse
        # alternating disks. A side-major directory cannot resolve the
        # direction on side 1. Only accept a unique alternating reading
        # corroborated by a known complete file that uses both sides.
        matches = manifest_matches([
            dict(name=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            for name,data in recovery['exports'].items()
            if file_tracks and {track % 2 for track in file_tracks[name]} == {0,1}
        ], signatures or {})
        if not matches['matched_files']:
            raise RecoveryError('Labelled sides with terminal samples require independent traversal evidence.')
        recovery['report']['traversal_evidence'] = matches
    return recovery


def _single_head_plan(tracks, geometry, *, allow_complete=False,directory_findings=False,file_tracks=None):
    """Require one complete, unambiguous single-head sector-ID convention.

    Only classic CP/M allocation is covered initially. The private probe uses
    zeroes for unavailable slots solely to ask cpmtools about known directory
    bytes. File data and boot exports must pass the independent coverage map.
    """
    g=geometry
    if g.get('offset') or g.get('boot_geometry') or g.get('os_flags') not in (1,7):
        raise RecoveryError('Recovery requires a classic CP/M or CP/M Plus layout without an offset.')
    size,spt,count=g['sector_size'],g['sectors_per_track'],g['tracks']
    block,dirs,boot,factor=g['block_size'],g['directory_entries'],g['boot_sectors'],g['extent_factor']
    if not (128<=size<=8192 and size&(size-1)==0 and 1<=spt<=256 and 1<=count<=256 and
            1024<=block<=16384 and block%size==0 and 1<=dirs<=4096 and 1<=factor<=32):
        raise RecoveryError('Unsupported recovery geometry.')
    if count*spt*size>16*1024*1024 or not 0<=boot<count*spt:
        raise RecoveryError('Unsupported recovery extent.')
    by_address={(t['cylinder'],t['head']):t for t in tracks}
    if len(by_address)!=len(tracks) or any(h!=0 for c,h in by_address):
        raise RecoveryError('Recovery requires unique physical tracks and one head.')
    nominal=[by_address.get((c,0)) for c in range(count)]
    if any(t is None for t in nominal):raise RecoveryError('Recovery requires every nominal physical track.')
    extras=[t for t in tracks if t['cylinder']>=count]
    if extras and (len(extras)>3 or sorted(t['cylinder'] for t in extras)!=list(range(count,count+len(extras)))):
        raise RecoveryError('Excluded capture tracks are not a bounded terminal over-capture.')
    tracks=nominal
    conventions=set()
    for t in tracks:
        ids=sorted(s['id'] for s in t['sectors'])
        if len(ids)==spt and ids==list(range(ids[0],ids[0]+spt)) and all(s['healthy'] and s['size']==size for s in t['sectors']):
            conventions.add(tuple(ids))
    if len(conventions)!=1:raise RecoveryError('The sector-ID convention is unavailable or ambiguous.')
    ids=next(iter(conventions));extra_report=[]
    if extras:
        # Do not infer new addresses. A complete terminal repeat must match
        # every healthy byte of the nominal last track; other trailing reads
        # can only be unaddressed samples pointing to that same last track.
        last_groups=defaultdict(list)
        for row in tracks[-1]['sectors']:last_groups[row['id']].append(row)
        if set(last_groups)!=set(ids) or any(not all(r['healthy'] and r['size']==size for r in rows) or len({r['payload'] for r in rows})!=1 for rows in last_groups.values()):
            raise RecoveryError('The nominal terminal track is not completely and unambiguously available.')
        last={sid:rows[0] for sid,rows in last_groups.items()}
        repeat=False
        for t in extras:
            rows=t['sectors']
            if not rows or any(r.get('recorded_cylinder')!=count-1 or r.get('recorded_head')!=0 or not r.get('payload_healthy') for r in rows):
                raise RecoveryError('Trailing observations do not establish a terminal read repeat.')
            if sorted(r['id'] for r in rows)==list(ids) and all(r.get('identified',True) and r['size']==size and r['payload']==last[r['id']]['payload'] for r in rows):
                repeat=True;reason='Complete byte-identical read of the nominal terminal track'
            elif len(rows)<=2 and all(r['id'] not in ids for r in rows):reason='Non-filesystem terminal read samples'
            else:raise RecoveryError('Trailing track bytes conflict or require an unsupported interpretation.')
            extra_report.append(dict(cylinder=t['cylinder'],head=0,records=len(rows),reason=reason))
        if not repeat:raise RecoveryError('No complete byte-identical terminal repeat establishes the excluded extent.')
    observed=defaultdict(list)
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
    if not missing and not duplicates and not excluded and not extra_report and not allow_complete and not directory_findings:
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
        if payload is None:
            c, h, sid = address(lba)
            raise RecoveryError(f"Directory sector {sid} on cylinder {c}, head {h} is unavailable. "
                                "Workbench cannot reliably match filenames to their data.")
        directory.append(payload)
    raw_directory=b''.join(directory)[:dirs*32]
    quarantined=None
    if directory_findings:
        from directory_recovery import quarantine
        try:quarantined=quarantine(raw_directory,g)
        except ValueError as error:raise RecoveryError(str(error)) from error
        if not quarantined:raise RecoveryError('No allocation findings require directory recovery')
        raw_directory=quarantined['directory']
    groups=defaultdict(list)
    for off in range(0,len(raw_directory),32):
        e=raw_directory[off:off+32]
        if e[0]==229:continue
        if g['os_flags']==7 and (e[0] in (0x20,0x21) or 16<=e[0]<=31):continue
        if e[0]>31 or e[15]>128 or e[12]>31 or e[14]>63:
            raise RecoveryError('Unsupported or invalid directory record.')
        stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip()
        suffix=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip()
        name=f'{e[0]:02d}'+stem+('.'+suffix if suffix else '')
        groups[name].append(e)
    total_blocks=g.get('allocation_blocks', ((count*spt-boot)*size)//block)
    width=1 if total_blocks<=256 else 2
    exports={};blocked=list(quarantined['blocked_files']) if quarantined else [];lengths={}
    for name,extents in groups.items():
        if file_tracks is not None:file_tracks[name]=set()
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
                    if file_tracks is not None:file_tracks[name].add(lba//spt)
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
    probe=bytearray(b''.join(known.get((c,0,sid),bytes(size)) for c in range(count) for sid in ids))
    if quarantined:
        for record in quarantined['withheld_directory_records']:
            offset=record['slot']*32;c,h,sid=address(boot+offset//size)
            physical=(c*spt+ids.index(sid))*size+offset%size
            probe[physical:physical+32]=b'\xe5'*32
    report=dict(kind='intact_file_recovery',missing_sectors=missing,identical_duplicates=duplicates,excluded_tracks=extra_report,
                excluded_records=excluded,blocked_files=blocked,files=len(exports),
                boot_complete=not boot_missing,boot_missing_sectors=boot_missing,
                boot_bytes=boot*size,sector_ids=list(ids),read_only=True)
    if quarantined:report.update(directory_completeness_confirmed=False,
        directory_interpretation='Unresolved directory records or allocation references; original entries retained without judging whether the pattern was intentional.',
        withheld_directory_records=quarantined['withheld_directory_records'])
    return dict(probe=bytes(probe),exports=exports,lengths=lengths,report=report)


def recovery_notice(report, tracks):
    """Explain the first affected file or sector. Keep the full lists in the report."""
    count = report['files']
    blocked = report['blocked_files']
    parts = [f"Read-only recovery: {count} intact file{'s' if count != 1 else ''} available for export."]
    address = None
    if blocked:
        first = blocked[0]
        name = first['name']
        if name[:2].isdigit():
            name = f"{name[2:]} (user {int(name[:2])})"
        if len(blocked) > 1:
            parts.append(f"{len(blocked)} files withheld.")
        if first.get('unavailable_sectors'):
            address = first['unavailable_sectors'][0]
            parts.append(f"{name} is withheld because some file data is unavailable.")
        else:
            parts.append(f"{name} is withheld because its disk allocation is unresolved.")
    if not report['boot_complete']:
        parts.append('Boot export is blocked because reserved bytes are unavailable.')
        address = address or report['boot_missing_sectors'][0]
    if report.get('withheld_directory_records'):
        parts.append('Some directory records could not be verified.')
    if report['missing_sectors'] and report.get('physical_geometry_confirmed') is not False:
        c, h, sid = address or report['missing_sectors'][0]
        codes = [s.get('code') for t in tracks if (t['cylinder'], t['head']) == (c, h)
                 for s in t['sectors'] if s['id'] == sid]
        issue = ('has a recorded read error' if any(code in (5, 6, 7, 8) for code in codes)
                 else 'has no recorded data' if not codes or codes == [0]
                 else 'could not be verified')
        parts.append(f"Sector {sid} on cylinder {c}, head {h} {issue}.")
    elif report.get('identical_duplicates'):
        parts.append('The image contains repeated sector records.')
    elif report.get('excluded_records') or report.get('excluded_tracks'):
        parts.append('Some recorded data falls outside the selected layout.')
    if report['boot_complete'] and report['boot_bytes']:
        parts.append('Reserved boot bytes are present and exportable.')
    return ' '.join(parts)
