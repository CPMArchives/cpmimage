# SPDX-License-Identifier: GPL-3.0-or-later
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from extent_evidence import extent_gaps
class ExtentEvidenceCheck(unittest.TestCase):
    def test_packing_factor_disambiguates_readable_listing(self):
        g=dict(os_flags=1,sector_size=128,sectors_per_track=8,skew=1,boot_sectors=8,directory_entries=4,extent_factor=1)
        data=bytearray(b'\xe5'*2048);entry=bytearray(32);entry[1:12]=b'EXAMPLE COM';entry[12]=1;entry[15]=16
        data[1024:1056]=entry
        self.assertEqual(extent_gaps(data,g)[0]['observed'],16384)
        self.assertFalse(extent_gaps(data,dict(g,extent_factor=2)))
    def test_later_extent_requires_complete_predecessor(self):
        g=dict(os_flags=1,sector_size=128,sectors_per_track=8,skew=1,boot_sectors=0,directory_entries=4,extent_factor=1)
        data=bytearray(b'\xe5'*1024);a=bytearray(32);a[1:12]=b'EXAMPLE COM';a[15]=128;b=bytearray(a);b[12]=1;b[15]=4
        data[:32]=a;data[32:64]=b;self.assertFalse(extent_gaps(data,g))
        data[15]=127;self.assertTrue(extent_gaps(data,g))
if __name__=='__main__':unittest.main()
