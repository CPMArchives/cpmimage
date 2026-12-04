# SPDX-License-Identifier: GPL-3.0-or-later
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from td0_legacy import crc16,expand,source_view

def header():
    h=b'td'+bytes((0,0,11,1,2,0,0,1))
    return h+crc16(h).to_bytes(2,'little')

def chunks(rows):
    bits=[]
    for codes in rows:
        for val,width in [(len(codes)*3,16)]+[(c,12) for c in codes]:bits.extend((val>>i)&1 for i in range(width))
    return bytes(sum(bit<<j for j,bit in enumerate(bits[i:i+8])) for i in range(0,len(bits),8))

class LegacyCheck(unittest.TestCase):
    def test_independent_published_teledisk_lzw_vector(self):
        # retrocompressor src/lzw.rs compression_works_td_mode, MIT.
        v=bytes.fromhex('36 00 54 F0 04 42 50 04 4F 20 05 4E F0 04 54 00 10 02 41 10 09 31 10 05 71 10 23 A0 00')
        decoded=expand(header()+v);self.assertEqual(decoded[12:],b'TOBEORNOTTOBEORTOBEORNOT#\n');self.assertEqual(decoded[:2],b'TD');self.assertEqual(crc16(decoded[:10]),int.from_bytes(decoded[10:12],'little'))
    def test_dictionary_special_case_and_unaligned_chunk_reset(self):
        self.assertEqual(expand(header()+chunks([[65,256],[66]]))[12:],b'AAAB')
    def test_corrupt_truncated_or_excessive_stream_is_refused(self):
        valid=header()+chunks([[65,66,67]])
        for bad in (valid[:-1],header()+chunks([[256]]),header()+b'\x01\0',header()+b'\0\0',valid[:10]+bytes(2)+valid[12:]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):expand(bad)
        with self.assertRaises(ValueError):expand(valid,limit=13)
        with self.assertRaises(InterruptedError):expand(valid,cancelled=lambda:True)
    def test_oversized_input_is_refused_before_reading_the_body(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'oversized.td0';source.write_bytes(header()+chunks([[65,66,67]]))
            with patch('td0_legacy.LIMIT',16):
                with self.assertRaises(ValueError):
                    with source_view(source,Path(d)):pass

    def test_private_expansion_is_removed_and_original_preserved(self):
        original=header()+chunks([[65,66,67]])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/'original.td0';source.write_bytes(original)
            with source_view(source,p) as staged:
                self.assertNotEqual(staged,source);self.assertEqual(staged.read_bytes()[12:],b'ABC')
            self.assertFalse(staged.exists());self.assertEqual(source.read_bytes(),original);self.assertEqual(list(p.iterdir()),[source])
if __name__=='__main__':unittest.main()
