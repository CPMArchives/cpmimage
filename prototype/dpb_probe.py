# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded CP/M 2 disk-parameter evidence; tables do not prove a filesystem."""
import hashlib


def parameter_tables(data, track_count, sectors_per_track, sector_size):
    if (not 1<=track_count<=512 or not 1<=sectors_per_track<=256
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
        if not 16<=entries<=8192 or entries%16 or cks not in (0,entries//4):continue
        directory_blocks=(entries*32+block-1)//block
        if not 1<=directory_blocks<=16:continue
        if int.from_bytes(p[9:11],'big')!=((1<<directory_blocks)-1)<<(16-directory_blocks):continue
        pointers=16 if dsm<256 else 8
        if exm+1>block*pointers//16384:continue
        for grouping in (1,2):
            if track_count%grouping or spt!=grouping*sectors_per_track*sector_size//128:continue
            tracks=track_count//grouping;sectors=sectors_per_track*grouping
            if not 0<=reserved<=8 or reserved>=tracks:continue
            if dsm+1!=(tracks-reserved)*sectors*sector_size//block:continue
            body=(f' seclen {sector_size}\n tracks {tracks}\n sectrk {sectors}\n'
                  f' blocksize {block}\n maxdir {entries}\n boottrk {reserved}\n'
                  f' logicalextents {exm+1}\n os 2.2\n')
            key=hashlib.sha256(body.encode('ascii')+bytes(p)).hexdigest()[:12]
            row=result.setdefault(key,dict(id='dpb-'+key,body=body,offsets=[],parameters=dict(
                logical_records_per_track=spt,block_size=block,directory_entries=entries,
                max_block=dsm,extent_mask=exm,directory_allocation=int.from_bytes(p[9:11],'big'),
                checksum_entries=cks,reserved_tracks=reserved),grouping=grouping))
            row['offsets'].append(start)
    return list(result.values())


def variants(tables):
    rows={};limited=len(tables)>4
    for table in tables[:4]:
        sectors=int(next(line.split()[1] for line in table['body'].splitlines() if line.strip().startswith('sectrk ')))
        limited=limited or sectors>64
        for skew in range(min(sectors,64)):
            if skew==1:continue # Identical translation to skew zero.
            body=table['body']+f' skew {skew}\nend\n'
            identifier='dpb-'+hashlib.sha256(body.encode('ascii')).hexdigest()[:12]
            row=rows.setdefault(identifier,dict(id=identifier,definition='diskdef '+identifier+'\n'+body,
                             based_on=['recorded CP/M parameter table'],table=table,table_observations=[],skew=skew,
                             change=dict(field='recorded_dpb',before=None,after=table['parameters'])))
            row['table_observations'].append(table)
    return list(rows.values())[:64],limited or len(rows)>64
