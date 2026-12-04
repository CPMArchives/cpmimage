# SPDX-License-Identifier: GPL-3.0-or-later
"""Recorded parameter tables must match the observed extent before file tests."""
import struct
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dpb_probe import parameter_tables,variants
from capture_extent_check import ExtentBrokerCheck
import catalogue_check


def table(spt=32,exm=1,dsm=155):
    return struct.pack('<HBBBHHBBHH',spt,4,15,exm,dsm,63,0x80,0,16,2)


class ParameterEvidenceCheck(unittest.TestCase):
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


if __name__=='__main__':unittest.main()
