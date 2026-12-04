# SPDX-License-Identifier: GPL-3.0-or-later
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from capture_extent import terminal_sample_region
class TerminalSampleCheck(unittest.TestCase):
    def records(self):
        return [dict(cylinder=c,head=h,sectors=[dict(id=h*10+i,size=512,payload=b'A'*512,recorded_cylinder=c,recorded_head=0,identified=True,payload_healthy=True) for i in range(10)]) for c in range(40) for h in (0,1)]+[dict(cylinder=40,head=0,sectors=[dict(id=1,size=128,payload=b'Z'*128,recorded_cylinder=40,recorded_head=0,identified=True,payload_healthy=False)])]
    def test_only_complete_region_can_exclude_short_terminal_read(self):
        g=dict(tracks=40,sectors_per_track=20,sector_size=512,offset=0)
        records=self.records();before=copy.deepcopy(records);q=terminal_sample_region(records,g)
        self.assertIsNotNone(q);self.assertEqual(len(q['recorded']),80);self.assertEqual(q['excluded_tracks'][0]['affected_records'],1);self.assertEqual(records,before)
        for change in ('internal_error','missing','duplicate','healthy_tail','normal_track'):
            bad=copy.deepcopy(records)
            if change=='internal_error':bad[3]['sectors'][0]['payload_healthy']=False
            elif change=='missing':bad.pop(3)
            elif change=='duplicate':bad[2]=copy.deepcopy(bad[1])
            elif change=='healthy_tail':bad[-1]['sectors'][0]['payload_healthy']=True
            elif change=='normal_track':bad[-1]['sectors']=copy.deepcopy(bad[-2]['sectors'])
            with self.subTest(change=change):self.assertIsNone(terminal_sample_region(bad,g))
if __name__=='__main__':unittest.main()
