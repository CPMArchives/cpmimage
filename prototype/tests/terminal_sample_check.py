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
        # A different-sized record at its own physical address is distinguishable
        # even when healthy. It must stay in the original capture.
        healthy=copy.deepcopy(records)
        healthy[-1]['sectors'][0]['payload_healthy']=True
        before=copy.deepcopy(healthy)
        q=terminal_sample_region(healthy,g)
        self.assertEqual(q['excluded_tracks'][0]['affected_records'],0)
        self.assertEqual(q['excluded_tracks'][0]['bytes'],128)
        self.assertEqual(q['retained_source_bytes'],80*10*512+128)
        self.assertEqual(healthy,before)
        for change in ('internal_error','missing','duplicate','healthy_nominal_size','wrong_address','normal_track'):
            bad=copy.deepcopy(records)
            if change=='internal_error':bad[3]['sectors'][0]['payload_healthy']=False
            elif change=='missing':bad.pop(3)
            elif change=='duplicate':bad[2]=copy.deepcopy(bad[1])
            elif change=='healthy_nominal_size':bad[-1]['sectors'][0].update(payload_healthy=True,size=512,payload=b'Z'*512)
            elif change=='wrong_address':bad[-1]['sectors'][0].update(payload_healthy=True,recorded_head=1)
            elif change=='normal_track':bad[-1]['sectors']=copy.deepcopy(bad[-2]['sectors'])
            with self.subTest(change=change):self.assertIsNone(terminal_sample_region(bad,g))
class RepeatedTerminalCheck(unittest.TestCase):
    def test_only_byte_proven_repeats_and_unaddressed_tail_are_excluded(self):
        from capture_extent import repeated_terminal_region
        records=[dict(cylinder=c,head=0,sectors=[dict(id=i,size=128,payload=bytes([c*8+i])*128,recorded_cylinder=c,recorded_head=0,identified=True,payload_healthy=True) for i in range(8)]) for c in range(4)]
        sample=dict(cylinder=4,head=0,sectors=[dict(id=100,size=128,payload=b'Z'*128,recorded_cylinder=3,recorded_head=0,identified=False,payload_healthy=True)])
        repeat=dict(cylinder=5,head=0,sectors=copy.deepcopy(records[-1]['sectors']))
        original=copy.deepcopy(records);records += [sample,repeat];q=repeated_terminal_region(records)
        self.assertEqual(len(q['recorded']),4);self.assertEqual(len(q['excluded_tracks']),2);self.assertEqual(records[:4],original)
        for change in ('conflict','identified','address','bad','gap'):
            bad=copy.deepcopy(records)
            if change=='conflict':bad[-1]['sectors'][0]['payload']=b'B'*128
            elif change=='identified':bad[-2]['sectors'][0]['identified']=True
            elif change=='address':bad[-1]['sectors'][0]['recorded_cylinder']=2
            elif change=='bad':bad[-1]['sectors'][0]['payload_healthy']=False
            elif change=='gap':bad.pop(1)
            with self.subTest(change=change):self.assertIsNone(repeated_terminal_region(bad))

if __name__=='__main__':unittest.main()
