# SPDX-License-Identifier: GPL-3.0-or-later
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from extent_evidence import extent_gaps,cpm_plus_timestamps,sector_order,directory_bytes
class ExtentEvidenceCheck(unittest.TestCase):
    def test_dsm_selects_pointer_width_and_excludes_tail(self):
        from directory_recovery import quarantine
        g = dict(os_flags=1, sector_size=128, sectors_per_track=64, skew=1, boot_sectors=0,
                 directory_entries=4, extent_factor=1, tracks=40, block_size=1024,
                 directory_blocks=1, allocation_blocks=255)
        data = bytearray(b'\xe5'*(320*1024))
        data[:32] = b'\0FILE    BIN' + bytes([0,0,0,9,1,254]) + bytes(14)
        self.assertFalse(extent_gaps(data,g))
        self.assertIsNone(quarantine(data[:128],g))
        data[17] = 255
        self.assertEqual(extent_gaps(data,g)[0]['code'],'incomplete_allocation')
        with self.assertRaises(ValueError):
            quarantine(data[:128],g)

    def test_large_sequential_tracks_and_skew_collisions(self):
        for step in (0, 1):
            g = dict(sectors_per_track=32768, skew=step)
            self.assertEqual(sector_order(g), range(32768))
        g = dict(sectors_per_track=10, skew=4, boot_sectors=9, sector_size=128, directory_entries=8)
        self.assertEqual(sector_order(g), [0,4,8,2,6,1,5,9,3,7])
        data = b''.join(bytes([i])*128 for i in range(20))
        self.assertEqual(directory_bytes(data, g), bytes([7])*128+bytes([10])*128)
        g['skew_table'] = list(reversed(range(10)))
        self.assertEqual(directory_bytes(data, g), bytes(128)+bytes([19])*128)
        g['skew_table'][0] = 0
        self.assertIsNone(directory_bytes(data, g))

    def test_timestamp_dialect_needs_slot_and_active_bcd_time_evidence(self):
        g=dict(sector_size=128,sectors_per_track=8,skew=0,boot_sectors=0,directory_entries=8)
        data=bytearray(b'\xe5'*1024);e=bytearray(32);e[1:12]=b'EXAMPLE COM';data[:32]=e
        stamp=bytearray(32);stamp[0]=33;stamp[3:5]=bytes((0x23,0x59));data[96:128]=stamp
        self.assertTrue(cpm_plus_timestamps(data,g))
        bad=bytearray(data);bad[99]=0x24;self.assertFalse(cpm_plus_timestamps(bad,g))
        bad=bytearray(data);bad[100]=0x6a;self.assertFalse(cpm_plus_timestamps(bad,g))
        bad=bytearray(data);bad[64:96]=stamp;bad[96:128]=b'\xe5'*32;self.assertFalse(cpm_plus_timestamps(bad,g))
        self.assertFalse(cpm_plus_timestamps(data[:100],g))

    def test_missing_file_payload_is_not_treated_as_zero_filled_data(self):
        g=dict(os_flags=1,sector_size=128,sectors_per_track=8,skew=0,boot_sectors=0,
               directory_entries=4,extent_factor=1,tracks=8,block_size=1024,directory_blocks=1)
        data=bytearray(b'\xe5'*8192);e=bytearray(32);e[1:12]=b'EXAMPLE COM';e[15]=1;e[16]=7;data[:32]=e
        self.assertFalse(extent_gaps(data[:7296],g))
        self.assertEqual(extent_gaps(data[:7168],g)[0]['code'],'unavailable_file_payload')

    def test_declared_file_bytes_require_allocation_pointers(self):
        g=dict(os_flags=1,sector_size=128,sectors_per_track=8,skew=1,boot_sectors=0,
               directory_entries=4,extent_factor=1,tracks=40,block_size=1024,directory_blocks=1)
        data=bytearray(b'\xe5'*40960);entry=bytearray(32);entry[1:12]=b'EXAMPLE COM'
        entry[15]=9;entry[16]=1;data[:32]=entry
        self.assertEqual(extent_gaps(data,g)[0]['code'],'incomplete_allocation')
        data[17]=2;self.assertFalse(extent_gaps(data,g))
        data[17]=40;self.assertEqual(extent_gaps(data,g)[0]['code'],'incomplete_allocation')
        data[15]=8;data[17]=0;self.assertFalse(extent_gaps(data,g))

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
