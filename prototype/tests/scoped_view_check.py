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
    def test_unknown_raw_boundaries_are_labelled_hypotheses_not_physical_tracks(self):
        geo=dict(tracks=8,sectors_per_track=8,sector_size=128,boot_sectors=16,offset=0)
        rows=candidates(bytes(8192-512),'raw',geo,'diskdef x\n tracks 8\n boottrk 2\nend\n')
        self.assertEqual(rows[0]['kind'],'reserved_prefix_hypothesis')
        self.assertNotIn('unmapped_tracks',rows[0])
        self.assertEqual(candidates(bytes(8191),'raw',geo,'diskdef x\nend\n'),[])

if __name__=='__main__':unittest.main()
