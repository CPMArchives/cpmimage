# SPDX-License-Identifier: GPL-3.0-or-later
"""Recorded parameter tables must match the observed extent before file tests."""
import struct
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dpb_probe import parameter_tables,raw_parameter_tables,variants,parameter_conflicts,agreeing_boot_parameters,with_offset_views
from capture_extent_check import ExtentBrokerCheck
import catalogue_check


def table(spt=32,exm=1,dsm=155):
    return struct.pack('<HBBBHHBBHH',spt,4,15,exm,dsm,63,0x80,0,16,2)


class ParameterEvidenceCheck(unittest.TestCase):
    def test_external_mixed_boot_parameters_bound_data_without_discarding_tail(self):
        import copy
        from dpb_probe import mixed_prefix_tables
        from scoped_view import candidates
        prefix=bytearray(b'B'*6656);p=struct.pack('<HBBBHHBBHH',32,4,15,1,23,63,0x80,0,16,0);prefix[311:326]=p
        rows=[dict(cylinder=c,head=0,size=128,ids=tuple(range(1,27)),payload=bytes(prefix[c*3328:(c+1)*3328])) for c in range(2)]
        rows += [dict(cylinder=c,head=0,size=512,ids=tuple(range(1,9)),payload=bytes([c])*4096) for c in range(2,16)]
        tables=mixed_prefix_tables(bytes(prefix),16,8,512,2,len(prefix));self.assertEqual(len(tables),1);self.assertEqual(tables[0]['physical_tracks'],12)
        g=dict(offset=6656,tracks=12,sector_size=512,sectors_per_track=8,boot_sectors=0,block_size=2048,directory_entries=64,extent_factor=2)
        before=copy.deepcopy(rows);views=candidates(b'', 'td0',g,'definition',rows);self.assertEqual(len(views),1)
        view=views[0];self.assertEqual(view['payload'],b''.join(r['payload'] for r in rows[:14]));self.assertEqual(view['retained_source_bytes'],6656+14*4096)
        self.assertEqual(candidates(b'','raw',g,'definition',rows),views)
        self.assertEqual(candidates(b'','raw',g,'definition'),[])
        self.assertEqual([r['cylinder'] for r in view['excluded_tracks']],[14,15]);self.assertEqual(rows,before)
        reblocked=candidates(b'','td0',dict(g,sector_size=128,sectors_per_track=32),'definition',rows)
        self.assertEqual(len(reblocked),1);self.assertEqual(reblocked[0]['payload'],view['payload']);self.assertIn('unit_notice',reblocked[0])
        broken=copy.deepcopy(rows);broken[9]['payload']=broken[9]['payload'][:-128]
        self.assertEqual(candidates(b'','td0',dict(g,sector_size=128,sectors_per_track=32),'definition',broken),[])
        logical=mixed_prefix_tables(bytes(prefix),16,32,128,2,len(prefix))[0]
        trials,limited=variants([dict(logical,recorded_sector_bytes=512)])
        model=next(r for r in trials if r.get('record_order_hypothesis')==dict(record_bytes=128,recorded_sector_bytes=512,rotation=3,direction=-1))
        self.assertTrue(model['requires_content_confirmation']);self.assertIn('skewtab 3,2,1,0,7,6,5,4',model['definition'])
        self.assertLessEqual(len(trials),11);self.assertFalse(limited)
        for field,value in (('directory_entries',32),('extent_factor',1),('block_size',1024),('tracks',11)):
            with self.subTest(field=field):self.assertEqual(candidates(b'','td0',dict(g,**{field:value}),'definition',rows),[])
        wrong=copy.deepcopy(rows);data=bytearray(wrong[0]['payload']);data[311:326]=b'X'*15;wrong[0]['payload']=bytes(data)
        self.assertEqual(candidates(b'','td0',g,'definition',wrong),[])

    def test_parameter_bounded_side_major_extent_can_end_on_the_second_surface(self):
        import copy
        from capture_extent import parameter_bounded_region,views
        tracks=[]
        for c in range(16):
            for h in (0,1):
                rows=[] if h==1 and c>=13 else [dict(id=i,size=256,payload=b'\xe5'*256,
                    recorded_cylinder=c,recorded_head=h,identified=True,payload_healthy=True) for i in range(1,9)]
                tracks.append(dict(cylinder=c,head=h,sectors=rows))
        p=struct.pack('<HBBBHHBBHH',16,3,7,0,53,31,0x80,0,8,2)
        first=bytearray(tracks[0]['sectors'][1]['payload']);first[55:70]=p;tracks[0]['sectors'][1]['payload']=bytes(first)
        before=copy.deepcopy(tracks);q=parameter_bounded_region(tracks);self.assertIsNotNone(q)
        self.assertEqual(q['required_order'],'side_major');self.assertEqual(len(q['recorded']),29)
        self.assertEqual({(r['cylinder'],r['head']) for r in q['excluded_tracks']},{(13,1),(14,1),(15,1)})
        g=dict(tracks=29,sector_size=256,sectors_per_track=8,offset=0)
        choices=views(q,g,'definition');self.assertEqual(len(choices),1);self.assertEqual(choices[0]['order'],'side_major');self.assertEqual(len(choices[0]['payload']),29*2048)
        self.assertEqual(tracks,before)
        for mutation in ('missing_header','bad_payload','bad_address','missing_sector','file_data_dpb','oversized_dpb'):
            bad=copy.deepcopy(tracks)
            if mutation=='missing_header':bad.pop(7)
            elif mutation=='bad_payload':bad[10]['sectors'][0]['payload_healthy']=False
            elif mutation=='bad_address':bad[10]['sectors'][0]['recorded_head']=1
            elif mutation=='missing_sector':bad[10]['sectors'].pop()
            elif mutation=='file_data_dpb':
                bad[0]['sectors'][1]['payload']=b'\xe5'*256
                changed=bytearray(bad[4]['sectors'][1]['payload']);changed[55:70]=p;bad[4]['sectors'][1]['payload']=bytes(changed)
            else:
                changed=bytearray(bad[0]['sectors'][1]['payload']);changed[60]=57;bad[0]['sectors'][1]['payload']=bytes(changed)
            with self.subTest(mutation=mutation):self.assertIsNone(parameter_bounded_region(bad))

    def test_boot_table_authority_uses_the_selected_track_order(self):
        tracks=[dict(cylinder=c,head=h,payload=bytes(4096)) for c in range(2) for h in range(2)]
        p=dict(reserved_tracks=2,logical_records_per_track=32,max_block=7,block_size=1024,directory_entries=64,extent_mask=0)
        tables=with_offset_views([dict(parameters=p,offsets=[8292])],tracks)
        self.assertEqual(tables[0]['offsets_by_order'],dict(alternating=[8292],side_major=[4196]))
        g=dict(tracks=4,sectors_per_track=32,sector_size=128,block_size=1024,directory_entries=64,boot_sectors=64,extent_factor=1)
        self.assertFalse(agreeing_boot_parameters(g,tables,order='alternating'))
        self.assertEqual(agreeing_boot_parameters(g,tables,order='side_major')[0]['offsets'],[4196])
        changed=dict(g,directory_entries=32)
        self.assertFalse(parameter_conflicts(changed,tables))
        self.assertFalse(parameter_conflicts(changed,tables,order='alternating'))
        self.assertTrue(parameter_conflicts(changed,tables,order='side_major'))
        crossing=with_offset_views([dict(parameters=p,offsets=[8187])],tracks)
        self.assertFalse(crossing[0]['offsets_by_order']['side_major'])

    def test_boot_parameter_conflicts_are_uncertainty_not_file_data_authority(self):
        g=dict(tracks=77,sectors_per_track=26,sector_size=128,block_size=1024,
               directory_entries=32,boot_sectors=52,extent_factor=1)
        p=dict(reserved_tracks=2,logical_records_per_track=26,max_block=242,
               block_size=1024,directory_entries=64,extent_mask=0)
        row=dict(parameters=p,offsets=[100,9000])
        result=parameter_conflicts(g,[row])
        self.assertEqual(result,[dict(offsets=[100],differences=dict(directory_entries=dict(recorded=64,interpretation=32)))])
        self.assertFalse(agreeing_boot_parameters(g,[row]))
        self.assertEqual(agreeing_boot_parameters(dict(g,directory_entries=64),[row])[0]['offsets'],[100])
        self.assertFalse(agreeing_boot_parameters(dict(g,directory_entries=64),[dict(parameters=p,offsets=[9000])]))
        self.assertFalse(parameter_conflicts(g,[dict(parameters=p,offsets=[9000])]))
        other=dict(parameters=dict(p,directory_entries=32),offsets=[200])
        self.assertFalse(parameter_conflicts(g,[row,other]))
        self.assertFalse(parameter_conflicts(g,[dict(parameters=dict(p,max_block=99),offsets=[100])]))

    def test_raw_dpb_constrains_logical_units_without_claiming_physical_geometry(self):
        # An unrelated synthetic shape: 19 logical tracks, 32 records/track,
        # two reserved tracks, 2 KiB blocks and 64 directory entries.
        data=bytearray(b'\xe5'*(19*32*128))
        p=struct.pack('<HBBBHHBBHH',32,4,15,1,33,63,0x80,0,16,2)
        data[311:326]=p
        rows=raw_parameter_tables(data);self.assertEqual(len(rows),1)
        row=rows[0];self.assertEqual(row['offsets'],[311])
        self.assertEqual(row['addressing'],'logical_128_byte_records')
        self.assertEqual(row['logical_tracks'],19)
        self.assertNotIn('physical_tracks',row);self.assertNotIn('grouping',row)
        self.assertIn(' seclen 128\n',row['body'])
        short=raw_parameter_tables(data[:-128]);self.assertEqual(len(short),1)
        self.assertEqual(short[0]['source_extent']['missing_bytes'],128)
        self.assertFalse(raw_parameter_tables(data[:len(data)//2]))
        for offset,value in ((3,14),(5,32),(9,0),(13,1)):
            bad=bytearray(data);bad[311+offset]=value
            with self.subTest(offset=offset):self.assertFalse(raw_parameter_tables(bad))
        self.assertFalse(raw_parameter_tables(b'\xe5'*len(data)))

    def test_dph_can_prove_a_non_scalar_translation(self):
        from dpb_probe import translation_evidence
        data=bytearray(2048);data[512:527]=table()
        order=[0,2,1,3,5,4,6,8,7,9,11,10,12,14,13,15]
        data[400:432]=bytes(slot*2+part+1 for slot in order for part in (0,1))
        data[256:272]=struct.pack('<8H',0xD000+400,0,0,0,0xF000,0xD000+512,0xF100,0xF200)
        row=parameter_tables(data,80,16,256)[0]
        links=translation_evidence(data,row,256)
        self.assertEqual({tuple(v['skew_table']) for v in links},{tuple(order)})
        self.assertTrue(all(v['skew'] is None for v in links))
        choices,_=variants([dict(row,translation_evidence=links)])
        self.assertEqual(len(choices),1)
        self.assertIn('skewtab '+','.join(map(str,order)),choices[0]['definition'])
        data[256:272]=bytes(16)
        self.assertFalse(translation_evidence(data,row,256))

    def test_deblocking_extension_links_a_physical_sector_translation(self):
        from dpb_probe import translation_evidence
        data=bytearray(b'\xe5'*2048)
        data[311:326]=struct.pack('<HBBBHHBBHH',32,4,15,1,33,63,0x80,0,16,2)
        data[326:336]=bytes((3,2,255,1,2,8,42,255,64,0))
        data[500:508]=bytes((1,3,5,7,2,4,6,8))
        data[256:272]=struct.pack('<8H',0xd000+500,0,0,0,0xf000,0xd000+311,0xf100,0xf200)
        table=parameter_tables(data,19,8,512)[0];links=translation_evidence(data,table,512)
        self.assertEqual({r['skew'] for r in links},{2});self.assertEqual(links[0]['translation_units'],'physical_sectors')
        self.assertEqual(links[0]['deblocking_extension']['gap'],42)
        choices,_=variants([dict(table,translation_evidence=links)]);self.assertEqual(len(choices),1)
        for at in (256,266,326,327,328,330,331,500):
            bad=bytearray(data);bad[at]^=1
            with self.subTest(offset=at):self.assertFalse(translation_evidence(bad,table,512))

    def test_competing_logical_and_physical_translation_evidence_stays_ambiguous(self):
        from dpb_probe import translation_evidence
        data=bytearray(b'\xe5'*2048);data[311:326]=struct.pack('<HBBBHHBBHH',40,4,15,1,194,191,0xe0,0,48,2)
        data[326:336]=bytes((7,3,255,3,3,5,53,255,64,0))
        logical_order=[0,2,1,3,4];data[500:540]=bytes(slot*8+part+1 for slot in logical_order for part in range(8))
        data[256:272]=struct.pack('<8H',0xd000+500,0,0,0,0xf000,0xd000+311,0xf100,0xf200)
        table=parameter_tables(data,80,5,1024)[0];links=translation_evidence(data,table,1024)
        self.assertEqual({tuple(r['skew_table']) for r in links},{tuple(logical_order),(0,1,2,3,4)})
        choices,_=variants([dict(table,translation_evidence=links)]);self.assertEqual(len(choices),2)

    def test_short_checksum_vector_does_not_hide_matching_disk_parameters(self):
        p=struct.pack('<HBBBHHBBHH',40,4,15,1,191,127,0xC0,0,16,3)
        rows=parameter_tables(p,80,10,512)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['parameters']['checksum_entries'],16)
        self.assertEqual(rows[0]['parameters']['directory_entries'],128)
        bad=bytearray(p);bad[11:13]=(33).to_bytes(2,'little')
        self.assertFalse(parameter_tables(bad,80,10,512))
        bad=bytearray(p);bad[5:7]=(190).to_bytes(2,'little')
        self.assertFalse(parameter_tables(bad,80,10,512))

    def test_table_matches_volume_and_allocation_and_deduplicates_copies(self):
        data=b'abc'+table()+b'padding'+table()
        rows=parameter_tables(data,80,16,256);self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['offsets'],[3,25]);self.assertEqual(rows[0]['parameters']['max_block'],155)
        candidates,limited=variants(rows);self.assertFalse(limited);self.assertLessEqual(len(candidates),64)
        self.assertTrue(all('logicalextents 2' in row['definition'] for row in candidates))
        for offset,value in ((0,33),(2,8),(3,14),(5,154),(9,0),(11,32),(13,1)):
            broken=bytearray(table());broken[offset]=value
            with self.subTest(offset=offset):self.assertFalse(parameter_tables(broken,80,16,256))
        alternative=bytearray(table());alternative[11:13]=bytes(2)
        evidence=parameter_tables(table()+bytes(alternative),80,16,256);self.assertEqual(len(evidence),2)
        alternatives,_=variants(evidence);self.assertEqual(len(alternatives),len(candidates))
        self.assertTrue(all(len(row['table_observations'])==2 for row in alternatives))
        self.assertFalse(parameter_tables(table()[:-1],80,16,256))
        self.assertFalse(parameter_tables(bytes(65536)+table(),80,16,256))

    def test_recorded_table_bounds_region_without_discarding_tail(self):
        import copy
        from capture_extent import parameter_bounded_region
        records=[]
        for c in range(42):
            for h in (0,1):
                size,count=(256,16) if c<40 else (512,9)
                records.append(dict(cylinder=c,head=h,sectors=[dict(id=i,size=size,payload=b'A'*size,
                    recorded_cylinder=c,recorded_head=h,identified=True,payload_healthy=True) for i in range(count)]))
        records[0]['sectors'][0]['payload']=table()+b'A'*(256-15)
        before=copy.deepcopy(records);q=parameter_bounded_region(records)
        self.assertEqual(len(q['recorded']),80);self.assertEqual(len(q['excluded_tracks']),4)
        self.assertEqual(q['retained_source_bytes'],80*4096+4*4608);self.assertEqual(records,before)
        tail_error=copy.deepcopy(records);tail_error[-1]['sectors'][0]['payload_healthy']=False
        qualified=parameter_bounded_region(tail_error);self.assertEqual(qualified['excluded_tracks'][-1]['affected_records'],1)
        partial=copy.deepcopy(records[:-1]);self.assertIsNotNone(parameter_bounded_region(partial))
        for change in ('no_table','missing','duplicate','bad_payload','bad_address'):
            bad=copy.deepcopy(records)
            if change=='no_table':bad[0]['sectors'][0]['payload']=b'A'*256
            elif change=='missing':bad.pop(2)
            elif change=='duplicate':bad.append(copy.deepcopy(bad[-1]))
            elif change=='bad_payload':bad[0]['sectors'][0]['payload_healthy']=False
            elif change=='bad_address':bad[0]['sectors'][1]['recorded_cylinder']=9
            with self.subTest(change=change):self.assertIsNone(parameter_bounded_region(bad))

    def test_shorter_volume_keeps_unallocatable_tail_bytes(self):
        p=struct.pack('<HBBBHHBBHH',40,4,15,1,81,63,0x80,0,16,2)
        self.assertFalse(parameter_tables(p,42,10,512))
        rows=parameter_tables(p,42,10,512,allow_shorter=True)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['physical_tracks'],35)
        self.assertEqual(rows[0]['parameters']['max_block'],81)
        self.assertEqual(((35-2)*10*512)//2048,82)

    def test_translation_array_requires_matching_dph_and_dpb_pointers(self):
        import copy
        from dpb_probe import translation_evidence
        data=bytearray(b'\xe5'*2048);data[512:527]=table()
        order=[];j=0
        for _ in range(16):
            while j in order:j=(j+1)%16
            order.append(j);j=(j+3)%16
        data[400:432]=bytes(slot*2+part+1 for slot in order for part in (0,1))
        data[256:272]=struct.pack('<8H',0xD000+400,0,0,0,0xF000,0xD000+512,0xF100,0xF200)
        rows=parameter_tables(data,80,16,256);self.assertEqual(len(rows),1)
        evidence=translation_evidence(data,rows[0],256)
        self.assertEqual({r['skew'] for r in evidence},{3})
        self.assertTrue(all(r['xlt_offset']==400 and r['dpb_offset']==512 for r in evidence))
        constrained=dict(rows[0],translation_evidence=evidence)
        candidates,_=variants([constrained]);self.assertEqual({r['skew'] for r in candidates},{3})
        for mode in ('dpb_pointer','array','no_dph','null_pointer'):
            bad=bytearray(data)
            if mode=='dpb_pointer':bad[266]^=1
            elif mode=='array':bad[410]^=1
            elif mode=='no_dph':bad[256:272]=b'\xe5'*16
            else:bad[256:258]=bytes(2)
            with self.subTest(mode=mode):self.assertFalse(translation_evidence(bad,rows[0],256))

    def test_uniform_region_requires_complete_physical_evidence(self):
        import copy
        from capture_extent import complete_uniform_region
        records=[dict(cylinder=c,head=h,sectors=[dict(id=i,size=128,payload=b'A'*128,
            recorded_cylinder=c,recorded_head=h,identified=True,payload_healthy=True) for i in range(1,9)]) for c in range(4) for h in (0,1)]
        q=complete_uniform_region(records);self.assertIsNotNone(q);self.assertEqual(q['kind'],'recorded_parameter_region')
        for change in ('gap','duplicate','payload','unidentified','address','ids'):
            bad=copy.deepcopy(records)
            if change=='gap':bad.pop()
            elif change=='duplicate':bad.append(copy.deepcopy(bad[0]))
            elif change=='payload':bad[0]['sectors'][0]['payload_healthy']=False
            elif change=='unidentified':bad[0]['sectors'][0]['identified']=False
            elif change=='address':bad[0]['sectors'][0]['recorded_cylinder']=7
            else:bad[2]['sectors'][0]['id']=99
            with self.subTest(change=change):self.assertIsNone(complete_uniform_region(bad))

    def test_logical_track_spanning_sides_has_explicit_extent_packing(self):
        rows=parameter_tables(table(72,0,170),80,18,256);self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['grouping'],2)
        self.assertIn('tracks 40',rows[0]['body']);self.assertIn('sectrk 36',rows[0]['body'])
        self.assertIn('logicalextents 1',rows[0]['body'])
        self.assertFalse(parameter_tables(table(72,0,169),80,18,256))


class ParameterBrokerCheck(unittest.TestCase):
    setUp=ExtentBrokerCheck.setUp
    tearDown=ExtentBrokerCheck.tearDown
    request=ExtentBrokerCheck.request
    result=ExtentBrokerCheck.result
    captures=ExtentBrokerCheck.captures
    def test_recorded_table_supplies_multiple_missing_parameters(self):
        raw=bytearray(self.image.read_bytes())
        # 77 x 26 x 128, two reserved tracks, 1 KiB blocks -> 243 blocks.
        dpb=struct.pack('<HBBBHHBBHH',26,3,7,0,242,63,0xC0,0,16,2)
        raw[7:22]=dpb;self.image.write_bytes(raw);source=self.captures()
        # No base with the actual sector geometry: catalogue neighbours alone
        # cannot supply this definition.
        defs=self.directory/'unrelated.defs';defs.write_text(catalogue_check.CUSTOM.replace('sectrk 26','sectrk 25'))
        self.result('catalogue',path=str(defs))
        for ext in ('td0','imd','raw'):
            inspected=self.result('inspect',image=str(source.with_suffix('.'+ext)))
            found=[row for row in inspected['proposed'] if row.get('table')]
            self.assertTrue(found,(ext,inspected))
            self.assertTrue(any(row['skew']==6 for row in found))
            self.assertTrue(all(row['table']['offsets']==[7] for row in found))
            self.assertTrue(all(row['evaluation']['file_verification']['status']=='complete' for row in found))
            self.assertTrue(all(row['evaluation']['layout']['source_view']['kind']=='unaddressed_capture_tail' for row in found))
        # A healthy ordinary IMD supplies observed geometry. Bare RAW can instead
        # supply logical addressing constraints from an exact-volume DPB.
        from imd_inspection import decode_imd
        decoded=decode_imd(source.with_suffix('.imd').read_bytes());normal=bytearray(b'IMD complete ordinary region\x1a')
        for t in decoded['tracks'][:77]:
            rows=sorted(t['sectors'],key=lambda row:row['id']);normal.extend(bytes((2,t['cylinder'],0,len(rows),0))+bytes(row['id'] for row in rows))
            for row in rows:normal.extend(b'\1'+row['payload'])
        plain=self.directory/'ordinary.imd';plain.write_bytes(normal)
        proposed=self.result('inspect',image=str(plain))['proposed']
        self.assertTrue(any(row.get('table') and row['evaluation']['layout']['source_view']['kind']=='recorded_parameter_region' for row in proposed))
        unlinked=self.directory/'unlinked.raw';unlinked.write_bytes(raw)
        proposed=self.result('inspect',image=str(unlinked))['proposed']
        found=[row for row in proposed if row.get('table')]
        self.assertTrue(found)
        self.assertTrue(all(row['table']['addressing']=='logical_128_byte_records' for row in found))
        self.assertTrue(all('physical sector size, cylinders and heads remain unknown' in row['definition'] for row in found))


if __name__=='__main__':unittest.main()
