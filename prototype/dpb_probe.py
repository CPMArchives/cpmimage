# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded CP/M 2 disk-parameter evidence; tables do not prove a filesystem."""
import hashlib


def with_offset_views(tables,tracks):
    """Keep boot-table byte offsets tied to physical track ordering.

    A table in the second boot track may lie beyond the boot byte count in an
    alternating-head capture. Only remap tables wholly inside a recorded track.
    """
    if {t['head'] for t in tracks}!={0,1}:return tables
    canonical=sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
    side=sorted(tracks,key=lambda t:(t['head'],t['cylinder']))
    positions={};cursor=0
    for t in side:positions[t['cylinder'],t['head']]=cursor;cursor+=len(t['payload'])
    spans=[];cursor=0
    for t in canonical:
        spans.append((cursor,cursor+len(t['payload']),positions[t['cylinder'],t['head']]))
        cursor+=len(t['payload'])
    result=[]
    for table in tables:
        alternate=list(table['offsets']);side_offsets=[]
        for offset in alternate:
            for start,end,target in spans:
                if start<=offset and offset+15<=end:side_offsets.append(target+offset-start);break
        result.append(dict(table,offsets_by_order=dict(alternating=alternate,side_major=side_offsets)))
    return result


def _boot_offsets(table,boot,order=None):
    views=table.get('offsets_by_order')
    if views:
        if order is None:return [] # A physical order must be selected before asserting a conflict.
        values=views.get(order,[])
    else:values=table['offsets']
    return [o for o in values if o+15<=boot]


def parameter_conflicts(geometry,tables,*,order=None):
    """Flag same-volume boot tables that disagree; do not declare damage.

    A BIOS may describe other drives. Agreement with any matching boot table is
    enough. Tables embedded only in file data are not current-volume authority.
    """
    g=geometry
    if g.get('offset') or g.get('boot_geometry'):return []
    capacity=g['tracks']*g['sectors_per_track']*g['sector_size']
    conflicts=[]
    for table in tables:
        p=table['parameters'];boot=p['reserved_tracks']*p['logical_records_per_track']*128
        minimum=(p['max_block']+1)*p['block_size']+boot
        if not (minimum<=capacity<minimum+p['block_size']):continue
        offsets=_boot_offsets(table,boot,order)
        if not offsets:continue
        pairs={'block_bytes':(p['block_size'],g['block_size']),
               'directory_entries':(p['directory_entries'],g['directory_entries']),
               'reserved_bytes':(boot,g['boot_sectors']*g['sector_size']),
               'extent_packing':(p['extent_mask']+1,g['extent_factor'])}
        differences={k:dict(recorded=a,interpretation=b) for k,(a,b) in pairs.items() if a!=b}
        if not differences:return []
        conflicts.append(dict(offsets=offsets[:8],differences=differences))
    return conflicts[:4]


def agreeing_boot_parameters(g,tables,*,order=None):
    """Require positive boot-table agreement before directory quarantine."""
    if g.get('offset') or g.get('boot_geometry'):return []
    capacity=g['tracks']*g['sectors_per_track']*g['sector_size'];matches=[]
    for table in tables:
        p=table['parameters'];boot=p['reserved_tracks']*p['logical_records_per_track']*128
        minimum=(p['max_block']+1)*p['block_size']+boot
        if not minimum<=capacity<minimum+p['block_size']:continue
        views=table.get('offsets_by_order')
        offsets=sorted({o for values in views.values() for o in values if o+15<=boot}) if views and order is None else _boot_offsets(table,boot,order)
        if not offsets:continue
        if (p['block_size'],p['directory_entries'],boot,p['extent_mask']+1)!=(g['block_size'],g['directory_entries'],g['boot_sectors']*g['sector_size'],g['extent_factor']):continue
        row=dict(offsets=offsets,parameters=p)
        if views:row.update(observed_offsets=table['offsets'],coordinate_order=order or 'possible track orders')
        matches.append(row)
    return matches


def raw_parameter_tables(data):
    """Find DPBs using logical records, including bounded short RAW volumes.

    RAW has no physical sector or head information. A DPB can nevertheless
    constrain logical records per track, reserved bytes and allocation capacity.
    Reuse all the table checks before any directory/extraction trials.
    """
    if len(data)%128:return []
    shapes=set()
    for start in range(max(0,min(len(data),65536)-14)):
        p=data[start:start+15]
        spt=int.from_bytes(p[:2],'little');bsh=p[2]
        if not 1<=spt<=256 or not 3<=bsh<=7 or p[3]!=(1<<bsh)-1:continue
        track_bytes=spt*128
        block=128<<bsh;dsm=int.from_bytes(p[5:7],'little');reserved=int.from_bytes(p[13:15],'little')
        volume=(dsm+1)*block+reserved*track_bytes
        tracks=(volume+track_bytes-1)//track_bytes;nominal=tracks*track_bytes
        if 1<=tracks<=4096 and 0<=nominal-len(data)<=max(block,2*track_bytes):shapes.add((tracks,spt))
    rows={}
    for tracks,spt in sorted(shapes):
        for row in parameter_tables(data,tracks,spt,128,logical_records=True):
            if row['grouping']!=1:continue # These already are logical record tracks.
            key=(row['body'],tuple(sorted(row['parameters'].items())))
            if key in rows:continue
            row['addressing']='logical_128_byte_records'
            row['logical_tracks']=row.pop('physical_tracks')//row.pop('grouping')
            nominal=row['logical_tracks']*row['parameters']['logical_records_per_track']*128
            row['source_extent']=dict(nominal_bytes=nominal,available_bytes=len(data),missing_bytes=nominal-len(data))
            rows[key]=row
    return list(rows.values())


def parameter_tables(data, track_count, sectors_per_track, sector_size, *, allow_shorter=False,logical_records=False):
    if (not 1<=track_count<=(4096 if logical_records else 512) or not 1<=sectors_per_track<=256
            or sector_size not in (128,256,512,1024,2048,4096,8192)):
        return []
    result={}
    limit=min(len(data),65536,8*sectors_per_track*sector_size)
    for start in range(max(0,limit-14)):
        p=data[start:start+15]
        spt=int.from_bytes(p[:2],'little');bsh,blm,exm=p[2:5]
        if not 3<=bsh<=7 or blm!=(1<<bsh)-1 or exm not in (0,1,3,7,15):continue
        block=128<<bsh;dsm=int.from_bytes(p[5:7],'little');entries=int.from_bytes(p[7:9],'little')+1
        reserved=int.from_bytes(p[13:15],'little');cks=int.from_bytes(p[11:13],'little')
        # Recorded BIOSes can use a shorter checksum vector than DRM/4.
        # CKS does not determine file addressing; keep the strict allocation,
        # record-size and exact volume-capacity checks below.
        if not 16<=entries<=8192 or entries%16 or cks>entries//4:continue
        directory_blocks=(entries*32+block-1)//block
        if not 1<=directory_blocks<=16:continue
        if int.from_bytes(p[9:11],'big')!=((1<<directory_blocks)-1)<<(16-directory_blocks):continue
        pointers=16 if dsm<256 else 8
        if exm+1>block*pointers//16384:continue
        for grouping in (1,2):
            if track_count%grouping or spt!=grouping*sectors_per_track*sector_size//128:continue
            sectors=sectors_per_track*grouping
            nominal=[track_count//grouping]
            if allow_shorter:
                # DSM counts whole allocation blocks. The physical disk may
                # retain a final partial block that cannot be allocated.
                volume_bytes=(dsm+1)*block;track_bytes=sectors*sector_size
                low=(volume_bytes+track_bytes-1)//track_bytes+reserved
                high=(volume_bytes+block-1)//track_bytes+reserved
                nominal=range(max(1,low),min(track_count//grouping,high)+1)
            for tracks in nominal:
                if not 0<=reserved<=8 or reserved>=tracks:continue
                if dsm+1!=(tracks-reserved)*sectors*sector_size//block:continue
                body=(f' seclen {sector_size}\n tracks {tracks}\n sectrk {sectors}\n'
                      f' blocksize {block}\n maxdir {entries}\n boottrk {reserved}\n'
                      f' logicalextents {exm+1}\n os 2.2\n')
                key=hashlib.sha256(body.encode('ascii')+bytes(p)).hexdigest()[:12]
                row=result.setdefault(key,dict(id='dpb-'+key,body=body,offsets=[],parameters=dict(
                    logical_records_per_track=spt,block_size=block,directory_entries=entries,
                    max_block=dsm,extent_mask=exm,directory_allocation=int.from_bytes(p[9:11],'big'),
                    checksum_entries=cks,reserved_tracks=reserved),grouping=grouping,physical_tracks=tracks*grouping))
                row['offsets'].append(start)
    return list(result.values())


def mixed_prefix_tables(data, track_count, sectors_per_track, sector_size, prefix_tracks, prefix_bytes):
    """DPBs in a fully recorded external boot prefix may declare a smaller data volume.

    OFF=0 belongs to the data volume; the observed boot bytes precede it.
    Tail observations remain original records, never implied filesystem bytes.
    """
    if not 1<=prefix_tracks<=8 or not 0<prefix_bytes<=65536:return []
    count=track_count-prefix_tracks
    result=[]
    for row in parameter_tables(data,count,sectors_per_track,sector_size,allow_shorter=True):
        if (row['parameters']['reserved_tracks'] or not any(o+15<=prefix_bytes for o in row['offsets'])
                or not 0<=count-row['physical_tracks']<=min(8,count//4)):continue
        row=dict(row,body=row['body']+f' offset {prefix_bytes}\n',external_boot_prefix=prefix_bytes)
        result.append(row)
    return result


def variants(tables):
    rows={};limited=len(tables)>4
    for table in tables[:4]:
        sectors=int(next(line.split()[1] for line in table['body'].splitlines() if line.strip().startswith('sectrk ')))
        limited=limited or sectors>64
        linked=table.get('translation_evidence',[])
        orders={tuple(row['skew_table']):row.get('skew') for row in linked if row.get('skew_table')}
        recorded=sorted({row['skew'] for row in linked if row.get('skew') is not None})
        trials=[(scalar,list(order)) for order,scalar in sorted(orders.items())] if orders else [(skew,None) for skew in (recorded or range(min(sectors,64))) if skew!=1]
        factor=table.get('recorded_sector_bytes',128)//128
        suborders={}
        if not orders and 2<=factor<=16 and sectors%factor==0:
            # Bounded deblocking models: cyclic or reversed record order inside
            # each recorded sector. These require independent content matches.
            for direction in (-1,1):
                for rotation in range(factor):
                    order=tuple(group*factor+(rotation+direction*part)%factor for group in range(sectors//factor) for part in range(factor))
                    if order!=tuple(range(sectors)):suborders[order]=dict(record_bytes=128,recorded_sector_bytes=factor*128,rotation=rotation,direction=direction)
            trials=[(None,list(order)) for order in suborders]+[(skew,None) for skew in (0,2,6)]
        for skew,order in trials:
            directive=('skewtab '+','.join(map(str,order))) if order else f'skew {skew}'
            body=table['body']+' '+directive+'\nend\n'
            identifier='dpb-'+hashlib.sha256(body.encode('ascii')).hexdigest()[:12]
            row=rows.setdefault(identifier,dict(id=identifier,definition='diskdef '+identifier+'\n'+body,
                             based_on=['recorded CP/M parameter table'],table=table,table_observations=[],skew=skew,
                             change=dict(field='recorded_dpb',before=None,after=table['parameters'])))
            row['table_observations'].append(table)
            if order and tuple(order) in suborders:row.update(record_order_hypothesis=suborders[tuple(order)],requires_content_confirmation=True)
    return list(rows.values())[:64],limited or len(rows)>64


def translation_evidence(data, table, sector_size, scan_limit=65536):
    """Follow a DPH's DPB/XLT pointers, including non-scalar translations.

    A standalone permutation is not evidence: the DPH pointer relationship must
    establish the load bias and table location. Grouped 128-byte records must
    remain contiguous within each recorded physical sector.
    """
    data=data[:min(scan_limit,65536)]
    count=table['parameters']['logical_records_per_track'];factor=sector_size//128
    if not factor or factor&(factor-1) or sector_size%128 or not count or count>255 or count%factor:return []
    physical=count//factor;results=[];seen=set()
    scalar_orders={}
    for skew in range(min(physical,64)):
        if skew==1:continue
        order=[];j=0
        for _ in range(physical):
            while j in order:j=(j+1)%physical
            order.append(j);j=(j+skew)%physical
        scalar_orders.setdefault(tuple(order),skew)
    for offset in range(max(0,len(data)-15)):
        dph=data[offset:offset+16]
        if dph[2:8]!=bytes(6):continue
        xlt=int.from_bytes(dph[:2],'little');dpb=int.from_bytes(dph[10:12],'little')
        if not xlt or not dpb or int.from_bytes(dph[8:10],'little')<256 or int.from_bytes(dph[14:16],'little')<256:continue
        if table['parameters']['checksum_entries'] and int.from_bytes(dph[12:14],'little')<256:continue
        for dpb_offset in table['offsets']:
            bias=(dpb-dpb_offset)&65535;xlt_offset=(xlt-bias)&65535
            readings=[]
            values=data[xlt_offset:xlt_offset+count]
            if len(values)==count:
                base=min(values)
                if base in (0,1) and sorted(values)==list(range(base,base+count)):
                    logical=[v-base for v in values];order=[]
                    for i in range(0,count,factor):
                        group=logical[i:i+factor]
                        if group[0]%factor or group!=list(range(group[0],group[0]+factor)):break
                        order.append(group[0]//factor)
                    if len(order)==physical:readings.append((order,base,None))
            # Some deblocking BIOSes extend the DPB with a record mask/shift,
            # physical size and controller fields, then use one XLT byte per
            # physical sector. Require the entire size relationship and DPH
            # pointer linkage; a short permutation alone is never authority.
            ext=data[dpb_offset+15:dpb_offset+25];values=data[xlt_offset:xlt_offset+physical]
            shift=factor.bit_length()-1
            if (factor>1 and len(ext)==10 and len(values)==physical and
                    ext[0]==factor-1 and ext[1]==shift and
                    int.from_bytes(ext[2:4],'little')==sector_size-1 and ext[4]==shift):
                base=min(values)
                if (base in (0,1) and sorted(values)==list(range(base,base+physical)) and ext[5]==base+physical-1):
                    extension=dict(offset=dpb_offset+15,record_mask=ext[0],record_shift=ext[1],sector_bytes=sector_size,
                        size_code=ext[4],last_sector_id=ext[5],gap=ext[6],data_length=ext[7],density_flags=ext[8],skip_flags=ext[9])
                    readings.append(([v-base for v in values],base,extension))
            for order,base,extension in readings:
                key=(offset,dpb_offset,xlt_offset,tuple(order))
                if key in seen:continue
                seen.add(key);row=dict(dph_offset=offset,dpb_offset=dpb_offset,xlt_offset=xlt_offset,
                    load_bias=bias,skew=scalar_orders.get(tuple(order)),skew_table=order,record_base=base)
                if extension:row.update(translation_units='physical_sectors',deblocking_extension=extension)
                results.append(row)
                if len(results)>=128:return results
    return results
