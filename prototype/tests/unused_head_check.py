# SPDX-License-Identifier: GPL-3.0-or-later
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from capture_extent import unused_head_region,terminal_sample_region
class UnusedHeadCheck(unittest.TestCase):
    def records(self):
        return [dict(cylinder=c,head=h,sectors=[] if h else [dict(id=i,size=512,payload=b'A'*512,recorded_cylinder=c,recorded_head=h,identified=True,payload_healthy=True) for i in range(10)]) for c in range(40) for h in (0,1)]
    def test_complete_single_sided_view_preserves_empty_head_records(self):
        records=self.records();before=copy.deepcopy(records);q=unused_head_region(records)
        self.assertEqual(len(q['recorded']),40);self.assertEqual(len(q['excluded_tracks']),40);self.assertEqual(q['retained_source_bytes'],204800);self.assertEqual(records,before)
        for change in ('partial_head','populated_head','missing_track','bad_sector','missing_empty'):
            bad=copy.deepcopy(records)
            if change=='partial_head':bad[-1]['sectors']=[dict(bad[-2]['sectors'][0],recorded_head=1)]
            elif change=='populated_head':
                for t in bad:
                    if t['head']:t['sectors']=copy.deepcopy(bad[0]['sectors'])
            elif change=='missing_track':bad.pop(10)
            elif change=='bad_sector':bad[0]['sectors'][0]['payload_healthy']=False
            elif change=='missing_empty':bad.pop(9)
            with self.subTest(change=change):self.assertIsNone(unused_head_region(bad))
    def test_unaddressed_unused_head_sample_is_retained_without_becoming_a_sector(self):
        records=self.records();records[1]['sectors']=[dict(id=100,size=512,payload=b'Z'*512,recorded_cylinder=0,recorded_head=0,identified=False,payload_healthy=True)]
        q=unused_head_region(records);self.assertEqual(len(q['recorded']),40);self.assertEqual(q['retained_source_bytes'],205312)
        self.assertEqual(q['excluded_tracks'][0]['bytes'],512)
        records[1]['sectors'][0]['id']=0;self.assertIsNone(unused_head_region(records))

    def test_empty_head_and_short_bad_terminal_sample_combine(self):
        records=self.records();records.append(dict(cylinder=40,head=0,sectors=[dict(id=1,size=128,payload=b'Z'*128,recorded_cylinder=40,recorded_head=0,identified=True,payload_healthy=False)]))
        g=dict(tracks=40,sectors_per_track=10,sector_size=512,offset=0)
        q=terminal_sample_region(records,g);self.assertEqual(len(q['recorded']),40);self.assertEqual(len(q['excluded_tracks']),41)
if __name__=='__main__':unittest.main()
