# SPDX-License-Identifier: GPL-3.0-or-later
"""No source records may disappear when qualifying a read-only disk region."""
import copy
import hashlib
import struct
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capture_extent import unaddressed_tail, views
import catalogue_check
from teledisk_check import td0_crc


class ExtentEvidenceCheck(unittest.TestCase):
    def test_short_terminal_samples_do_not_hide_normal_extra_tracks(self):
        from capture_extent import terminal_sample_region
        source=self.records()[:4];g=dict(tracks=4,sector_size=128,sectors_per_track=2,offset=0)
        for c in (2,3):
            for h in (0,1):source.append(dict(cylinder=c,head=h,sectors=[dict(id=100,size=128,payload=b'Z'*128,identified=True,payload_healthy=True,recorded_cylinder=1,recorded_head=0)]))
        before=copy.deepcopy(source);region=terminal_sample_region(source,g)
        self.assertIsNotNone(region);self.assertEqual(len(region['excluded_tracks']),4)
        self.assertEqual(source,before)
        for edit in ('normal_address','wrong_backpointer','normal_track_with_error','missing_prefix'):
            bad=copy.deepcopy(source)
            if edit=='normal_address':bad[-1]['sectors'][0]['recorded_cylinder']=3
            elif edit=='wrong_backpointer':bad[-1]['sectors'][0]['recorded_cylinder']=0
            elif edit=='normal_track_with_error':
                bad[-1]['sectors']=[dict(copy.deepcopy(bad[-1]['sectors'][0]),id=i,payload_healthy=False) for i in (0,1)]
            else:bad.pop(0)
            with self.subTest(edit=edit):self.assertIsNone(terminal_sample_region(bad,g))
        short=copy.deepcopy(source[:4]);short.append(dict(cylinder=2,head=0,sectors=[dict(id=1,size=256,payload=b'Q'*256,identified=True,payload_healthy=True,recorded_cylinder=2,recorded_head=0)]))
        self.assertIsNotNone(terminal_sample_region(short,g))

    def test_xer7_source_constraints_and_order(self):
        from capture_extent import xer7_region
        tracks = []
        for c in range(42):
            for h in (0, 1):
                sectors = []
                for sid in ([100] if c >= 40 else [1, 8, 6, 4, 2, 9, 7, 5, 3]):
                    payload = bytes([c, h, sid]).ljust(512, b'Z')
                    if (c, h) == (2, 0) and sid <= 4:
                        payload = bytes([229])*512
                    sectors.append(dict(id=sid, size=512, identified=c < 40, payload=payload,
                                        payload_healthy=True, recorded_cylinder=min(c, 39),
                                        recorded_head=242 if c >= 40 else 240 + h*2))
                tracks.append(dict(cylinder=c, head=h, sectors=sectors))
        original = copy.deepcopy(tracks)
        region = xer7_region(tracks)
        view, = views(region, dict(tracks=80, sector_size=512, sectors_per_track=9), 'test')
        self.assertEqual(view['order'], 'outback')
        self.assertEqual(view['payload'][40*4608:40*4608+3], bytes([39, 1, 1]))
        self.assertEqual(view['payload'][-512:-509], bytes([0, 1, 9]))
        self.assertEqual(original, tracks)
        for index, patch in [(7, dict(payload_healthy=False)), (1, dict(recorded_head=240)),
                             (5, dict(deleted=True)), (0, dict(id=2)), (2, dict(recorded_cylinder=0)),
                             (80, dict(identified=True)), (81, dict(id=1)), (82, dict(payload=b'')),
                             (83, dict(recorded_head=1)), (80, dict(recorded_cylinder=37)),
                             (4, dict(payload=bytes(16)+bytes([163])+bytes(495)))]:
            changed = copy.deepcopy(tracks)
            changed[index]['sectors'][0].update(patch)
            with self.subTest(index=index, fields=list(patch)):
                self.assertIsNone(xer7_region(changed))
        self.assertIsNone(xer7_region(tracks[:-1]))
        self.assertIsNone(xer7_region(tracks[2:]))

    def test_sector_units_change_only_with_equal_track_byte_coverage(self):
        source=self.records();qualified=unaddressed_tail(source)
        g=dict(tracks=4,sector_size=256,sectors_per_track=1,offset=0)
        choices=views(qualified,g,'definition')
        self.assertTrue(choices);self.assertEqual(choices[0]['kind'],'logical_sector_units')
        self.assertEqual(choices[0]['recorded_sector_units'],[dict(bytes=128,sectors_per_track=2)])
        self.assertEqual(len(choices[0]['payload']),1024)
        self.assertFalse(views(qualified,dict(g,sectors_per_track=2),'definition'))

    def records(self):
        tracks=[]
        for c in range(2):
            for h in (0,1):
                tracks.append(dict(cylinder=c,head=h,sectors=[dict(id=h*2+i,size=128,payload=bytes([c*4+h*2+i])*128,identified=True,payload_healthy=True,recorded_cylinder=c,recorded_head=0) for i in range(2)]))
        for h in (0,1):tracks.append(dict(cylinder=2,head=h,sectors=[dict(id=100,size=128,payload=b'Z'*128,identified=False,payload_healthy=True,recorded_cylinder=1,recorded_head=0)]))
        return tracks

    def test_complete_head_zero_region_is_selected_without_rewriting_records(self):
        source=self.records();before=copy.deepcopy(source);qualified=unaddressed_tail(source)
        self.assertIsNotNone(qualified);self.assertEqual(len(qualified['excluded_tracks']),2)
        g=dict(tracks=4,sector_size=128,sectors_per_track=2,offset=0)
        choices=views(qualified,g,'definition');self.assertEqual(len(choices),2)
        self.assertTrue(all(len(v['payload'])==1024 for v in choices));self.assertEqual(source,before)
        self.assertEqual(views(qualified,dict(g,tracks=5),'definition'),[])
        grouped=views(qualified,dict(g,tracks=2,sectors_per_track=4),'definition')
        self.assertTrue(grouped);self.assertTrue(all(row['logical_track_grouping']==2 and len(row['payload'])==1024 for row in grouped))

    def test_internal_errors_and_unproved_tail_records_are_rejected(self):
        for edit in ('payload','identified_tail','wrong_tail_address','gap','conflicting_id','too_many'):
            with self.subTest(edit=edit):
                tracks=self.records()
                if edit=='payload':tracks[0]['sectors'][0]['payload_healthy']=False
                if edit=='identified_tail':tracks[-1]['sectors'][0]['identified']=True
                if edit=='wrong_tail_address':tracks[-1]['sectors'][0]['recorded_cylinder']=0
                if edit=='gap':tracks.pop(1)
                if edit=='conflicting_id':tracks[1]['sectors'][1]['id']=tracks[1]['sectors'][0]['id']
                if edit=='too_many':
                    for c in range(3,7):
                        for h in (0,1):tracks.append(dict(copy.deepcopy(tracks[-1]),cylinder=c,head=h))
                self.assertIsNone(unaddressed_tail(tracks))


class ExtentBrokerCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request

    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']

    def test_xer7_last_block_and_free_space(self):
        # OUTBACK track 74 is physical 5/1. Block 162 starts at sector 1.
        header = b'TD' + bytes([0, 0, 21, 0, 1, 0, 0, 2])
        td = bytearray(header + struct.pack('<H', td0_crc(header)))
        empty = b'\xe5' * 512
        entry = b'\0LAST    BIN' + bytes([0, 0, 0, 16, 162]) + bytes(15)
        for cylinder in range(42):
            for head in (0, 1):
                tail = cylinder >= 40
                track = bytes([1 if tail else 9, cylinder, head])
                td.extend(track + bytes([td0_crc(track) & 255]))
                for sid in ([100] if tail else range(1, 10)):
                    payload = empty
                    if (cylinder, head, sid) == (2, 0, 1):
                        payload = entry + empty[32:]
                    if (cylinder, head) == (5, 1):
                        payload = bytes([sid]) * 512
                    td.extend([min(cylinder, 39), 240 + head*2, sid, 2, 64 if tail else 0,
                               td0_crc(payload) & 255])
                    td.extend(struct.pack('<HB', 513, 0) + payload)
        td.extend(b'\xff\0\0\0')
        image = self.directory / 'last.td0'
        image.write_bytes(td)
        row, = self.result('inspect', image=str(image))['proposed']
        self.assertEqual(row['id'], 'xer7-outback')
        opened = self.result('open', image=str(image), container='td0', format=row['id'],
                             reading_hypothesis=row['reading_hypothesis'],
                             definition_sha256=row['definition_sha256'])
        self.assertEqual(opened['total_bytes'], 163 * 2048)
        self.assertEqual(opened['free_bytes'], 161 * 2048)
        page = self.result('filesystem_structure', session=opened['session'], view='blocks', start=162)
        self.assertEqual(page['block_count'], 163)
        self.assertEqual([r['block'] for r in page['rows']], [162])
        out = self.directory / 'last.bin'
        self.result('export', session=opened['session'], name='00LAST.BIN', destination=str(out))
        self.assertEqual(out.read_bytes(), b''.join(bytes([i])*512 for i in range(1, 5)))
        self.assertEqual(image.read_bytes(), td)

    def test_grouped_physical_records_preserve_files_and_boot_bytes(self):
        definitions=self.directory/'only.diskdefs';definitions.write_text(catalogue_check.CUSTOM.replace('custom-3740','ibm-3740'))
        self.result('catalogue',path=str(definitions))
        original=self.image.read_bytes();normal=self.result('open',image=str(self.image),format='ibm-3740',container='raw')
        expected={}
        for e in normal['entries']:
            out=self.directory/('original-'+e['name']);self.result('export',session=normal['session'],name=e['name'],destination=str(out));expected[e['name']]=out.read_bytes()
        data=bytearray(b'IMD grouped records\x1a')
        for c in range(77):
            data.extend(bytes((5,c,0,13,1))+bytes(range(1,14)))
            for sid in range(13):data.extend(b'\1'+original[c*3328+sid*256:c*3328+(sid+1)*256])
        source=self.directory/'grouped.imd';source.write_bytes(data)
        opened=self.result('open',image=str(source),format='ibm-3740',container='imd')
        self.assertEqual(opened['read_only_view']['kind'],'logical_sector_units')
        for name,payload in expected.items():
            out=self.directory/('grouped-'+name);self.result('export',session=opened['session'],name=name,destination=str(out));self.assertEqual(out.read_bytes(),payload)
        boot=self.directory/'grouped-boot';self.result('systems_export',session=opened['session'],path=str(boot));self.assertEqual(boot.read_bytes(),original[:6656])
        self.assertEqual(source.read_bytes(),data)
        self.assertEqual(self.request('save_plan',session=opened['session'],destination=str(self.directory/'unsafe.raw'))['error'],'read_only')

    def captures(self):
        raw=self.image.read_bytes();header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)));imd=bytearray(b'IMD tail sample regression\x1a')
        for c in range(79):
            rows=[(sid,c,raw[c*3328+(sid-1)*128:c*3328+sid*128],0) for sid in range(1,27)] if c<77 else [(100,76,b'Z'*128,64)]
            track=bytes((len(rows),c,0));td.extend(track+bytes((td0_crc(track)&255,)))
            imd.extend(bytes((2,c,0x80 if c>=77 else 0,len(rows),0))+bytes(r[0] for r in rows))
            if c>=77:imd.extend(bytes(r[1] for r in rows))
            for sid,ic,payload,flags in rows:
                td.extend(bytes((ic,0,sid,0,flags,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload);imd.extend(b'\1'+payload)
        td.extend(b'\xff');source=self.directory/'samples.td0';source.write_bytes(td);source.with_suffix('.imd').write_bytes(imd);source.with_suffix('.raw').write_bytes(raw+b'Z'*256)
        return source

    def test_all_three_views_export_original_files_and_preserve_source_inspection(self):
        definitions=self.directory/'only.diskdefs';definitions.write_text(catalogue_check.CUSTOM.replace('custom-3740','ibm-3740'));self.result('catalogue',path=str(definitions))
        base=self.result('open',image=str(self.image),format='ibm-3740',container='raw');expected={}
        for entry in base['entries']:
            out=self.directory/('expected-'+entry['name']);self.result('export',session=base['session'],name=entry['name'],destination=str(out));expected[entry['name']]=out.read_bytes()
        source=self.captures();original={ext:source.with_suffix('.'+ext).read_bytes() for ext in ('td0','imd','raw')}
        for ext in original:
            with self.subTest(ext=ext):
                path=source.with_suffix('.'+ext);inspected=self.result('inspect',image=str(path));self.assertEqual([r['id'] for r in inspected['candidates']],['ibm-3740'])
                opened=self.result('open',image=str(path),format='ibm-3740',container=ext);view=opened['read_only_view'];self.assertEqual(view['kind'],'unaddressed_capture_tail');self.assertEqual(len(view['excluded_tracks']),2)
                for name,data in expected.items():
                    out=self.directory/(ext+'-'+name);self.result('export',session=opened['session'],name=name,destination=str(out));self.assertEqual(out.read_bytes(),data)
                boot=self.directory/(ext+'-boot');self.result('systems_export',session=opened['session'],path=str(boot));self.assertEqual(boot.read_bytes(),self.image.read_bytes()[:6656])
                metadata=self.result('source_metadata',session=opened['session'],track=[78,0]);self.assertEqual(metadata['sectors'][0]['id'],100)
                self.assertEqual(self.request('save_plan',session=opened['session'],destination=str(self.directory/'unsafe.raw'))['error'],'read_only')
                self.assertEqual(path.read_bytes(),original[ext])
                if ext!='td0':
                    source.write_bytes(b'changed linked archive');out=self.directory/(ext+'-refused');reply=self.request('export',session=opened['session'],name='00BINARY.BIN',destination=str(out));self.assertEqual(reply['error'],'source_changed');self.assertFalse(out.exists());source.write_bytes(original['td0'])
        # Matching filenames cannot authorize altered recorded addresses.
        altered=bytearray(original['imd']);altered[-1]^=1;source.with_suffix('.imd').write_bytes(altered)
        result=self.result('inspect',image=str(source.with_suffix('.imd')))
        self.assertFalse(any(r['evaluation']['layout'].get('source_view',{}).get('kind')=='unaddressed_capture_tail' for r in result['candidates']))


    def test_complete_region_supports_neighbouring_definition_search(self):
        definitions=self.directory/'wrong-boot.diskdefs'
        definitions.write_text(catalogue_check.CUSTOM.replace('bootsec 52','bootsec 78'))
        self.result('catalogue',path=str(definitions))
        source=self.captures()
        for ext in ('td0','imd','raw'):
            path=source.with_suffix('.'+ext);before=path.read_bytes()
            inspected=self.result('inspect',image=str(path))
            proposals=[row for row in inspected['proposed'] if row.get('change')==dict(field='boot_sectors',before=78,after=52)]
            self.assertEqual(len(proposals),1,(ext,inspected))
            row=proposals[0];view=row['evaluation']['layout']['source_view']
            self.assertEqual(view['kind'],'unaddressed_capture_tail');self.assertEqual(len(view['excluded_tracks']),2)
            self.assertEqual(row['evaluation']['file_verification']['status'],'complete')
            self.assertIn('read-only interpretation',row['definition'])
            self.assertEqual(path.read_bytes(),before)


if __name__=='__main__':unittest.main()
