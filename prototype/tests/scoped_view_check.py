# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from scoped_view import candidates

class ScopedViewCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']
    def test_mixed_prefix_and_extra_capture_allow_verified_read_only_files(self):
        original=self.image.read_bytes()
        def image(mixed):
            out=bytearray(b'IMD synthetic scoped view\x1a')
            for c in range(77):
                count=13 if mixed and c<2 else 26
                payload=original[c*3328:c*3328+count*128]
                out.extend(bytes((0,c,0,count,0))+bytes(range(1,count+1)))
                for i in range(count):out.extend(b'\x01'+payload[i*128:(i+1)*128])
            if not mixed:out.extend(bytes((0,77,0,1,0,1,2,90)))
            return bytes(out)
        normal=self.result('open',image=str(self.image),format='ibm-3740',container='raw')
        expected={}
        for e in normal['entries']:
            dest=self.directory/e['name'];self.result('export',session=normal['session'],name=e['name'],destination=str(dest));expected[e['name']]=dest.read_bytes()
        for mixed in (True,False):
            source=self.directory/('mixed.imd' if mixed else 'extra.imd');data=image(mixed);source.write_bytes(data)
            opened=self.result('open',image=str(source),format='ibm-3740',container='imd')
            self.assertEqual(opened['read_only_view']['kind'],'mixed_boot_prefix' if mixed else 'extra_capture_tracks')
            if mixed:self.assertEqual(opened['read_only_view']['prefix_bytes'],3328)
            for e in opened['entries']:
                dest=self.directory/(str(mixed)+'-checked-'+e['name']);self.result('export',session=opened['session'],name=e['name'],destination=str(dest));self.assertEqual(dest.read_bytes(),expected[e['name']])
            imported=self.directory/'new.bin';imported.write_bytes(b'X'*128)
            self.assertEqual(self.request('edit',session=opened['session'],action='import',name='00NEW.BIN',path=str(imported),confirmed=True)['error'],'read_only')
            self.assertEqual(self.request('save_plan',session=opened['session'],destination=str(self.directory/'copy.raw'))['error'],'read_only')
            self.assertEqual(source.read_bytes(),data)
            metadata=self.result('source_metadata',session=opened['session'],include_raw=True)
            self.assertEqual(len(metadata['tracks']),77 if mixed else 78)
        # Broken payloads and missing tracks cannot become usable by scoping.
        source.write_bytes(image(True)[:-128]);self.assertFalse(self.request('open',image=str(source),format='ibm-3740',container='imd')['ok'])
    def test_head_zero_id_convention_is_read_only_and_keeps_original_addresses(self):
        import struct,copy
        from side_order_check import capture,DEFINITION
        from imd_inspection import decode_imd
        from teledisk_check import td0_crc
        from address_convention import head_zero_tracks
        definitions=self.directory/'convention.diskdefs';definitions.write_text(DEFINITION.replace('BOOT','2'))
        self.result('catalogue',path=str(definitions))
        tracks=decode_imd(capture('alternating'))['tracks']
        imd=bytearray(b'IMD synthetic recorded head-zero convention\x1a')
        header=b'TD'+bytes((0,0,21,0,1,0,0,2));td0=bytearray(header+struct.pack('<H',td0_crc(header)))
        qualified=[]
        for track in tracks:
            c,h=track['cylinder'],track['head'];sectors=sorted(track['sectors'],key=lambda row:row['id']);ids=list(range(h*8,(h+1)*8))
            imd.extend(bytes((5,c,h|0x40,8,0))+bytes(ids)+bytes(8))
            head=bytes((8,c,h));td0.extend(head+bytes((td0_crc(head)&255,)))
            checked=[]
            for sid,sector in zip(ids,sectors):
                payload=sector['payload'];imd.extend(b'\x01'+payload)
                td0.extend(bytes((c,0,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
                checked.append(dict(id=sid,size=128,cylinder=c,head=0,payload=payload,healthy=True))
            qualified.append(dict(cylinder=c,head=h,sectors=checked))
        td0.extend(b'\xff')
        self.assertIsNotNone(head_zero_tracks(qualified))
        for kind in ('missing','recorded-cylinder','recorded-head','sector-range','unhealthy','duplicate'):
            broken=copy.deepcopy(qualified)
            if kind=='missing':broken.pop()
            elif kind=='recorded-cylinder':broken[1]['sectors'][0]['cylinder']=9
            elif kind=='recorded-head':broken[1]['sectors'][0]['head']=1
            elif kind=='sector-range':broken[1]['sectors'][0]['id']=0
            elif kind=='unhealthy':broken[1]['sectors'][0]['healthy']=False
            else:broken.append(copy.deepcopy(broken[0]))
            with self.subTest(kind=kind):self.assertIsNone(head_zero_tracks(broken))
        for ext,data in (('imd',bytes(imd)),('td0',bytes(td0))):
            source=self.directory/('head-zero.'+ext);source.write_bytes(data)
            inspected=self.result('inspect',image=str(source));self.assertEqual([row['id'] for row in inspected['candidates']],['unfamiliar-format'])
            opened=self.result('open',image=str(source),format='unfamiliar-format',container=ext)
            self.assertEqual(opened['read_only_view']['kind'],'recorded_head_zero');self.assertEqual(len(opened['entries']),1)
            metadata=self.result('source_metadata',session=opened['session'],track=[0,1])
            self.assertTrue(all(row['recorded_id'][:2]==[0,0] for row in metadata['sectors']))
            if ext=='td0':self.assertIn('td0_inspection',self.result('inspect',image=str(source),inspection_only=True))
            dest=self.directory/('export-'+ext);self.result('export',session=opened['session'],name='00TEST.BIN',destination=str(dest));self.assertEqual(dest.read_bytes(),b'X'*128)
            self.assertEqual(self.request('save_plan',session=opened['session'],destination=str(self.directory/'bad.raw'))['error'],'read_only')
            self.assertEqual(source.read_bytes(),data)
        # A real capture error still takes the physical-inspection path.
        damaged=bytearray(td0);damaged[20]=2
        source.write_bytes(damaged)
        inspected=self.result('inspect',image=str(source));self.assertIn('td0_inspection',inspected)
        self.assertFalse(self.request('open',image=str(source),format='unfamiliar-format',container='td0')['ok'])

    def test_large_excluded_capture_is_not_promoted_to_a_format_match(self):
        geo=dict(tracks=40,sectors_per_track=17,sector_size=256,boot_sectors=51,offset=0)
        definition='diskdef shorter\n seclen 256\n tracks 40\n sectrk 17\n boottrk 3\nend\n'
        recorded=[dict(cylinder=c,head=0,size=256,ids=tuple(range(1,18)),payload=b'P'*4352) for c in range(80)]
        self.assertEqual(candidates(b'', 'imd',geo,definition,recorded),[])
        self.assertEqual(candidates(b'', 'td0',geo,definition,recorded),[])
        # At most two complete extra physical tracks qualify as bounded over-capture.
        self.assertTrue(candidates(b'', 'imd',geo,definition,recorded[:42]))
        self.assertFalse(candidates(b'', 'imd',geo,definition,recorded[:43]))

    def test_unknown_raw_boundaries_are_labelled_hypotheses_not_physical_tracks(self):
        geo=dict(tracks=8,sectors_per_track=8,sector_size=128,boot_sectors=16,offset=0)
        rows=candidates(bytes(8192-512),'raw',geo,'diskdef x\n tracks 8\n boottrk 2\nend\n')
        self.assertEqual(rows[0]['kind'],'reserved_prefix_hypothesis')
        self.assertNotIn('unmapped_tracks',rows[0])
        self.assertEqual(candidates(bytes(8191),'raw',geo,'diskdef x\nend\n'),[])

if __name__=='__main__':unittest.main()
