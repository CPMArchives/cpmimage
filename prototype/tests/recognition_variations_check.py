# SPDX-License-Identifier: GPL-3.0-or-later
"""Structural dialect and short-volume cases, unrelated to downloaded filenames."""
import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from side_order_check import DEFINITION

class RecognitionVariationsCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']
    def test_timestamp_metadata_selects_read_only_plus_dialect_without_changing_definition(self):
        defs=self.directory/'diskdefs';text=DEFINITION.replace('BOOT','2');defs.write_text(text)
        self.result('catalogue',path=str(defs))
        raw=bytearray(b'\xe5'*8192);e=bytearray(32);e[1:12]=b'VARIANT BIN';e[15]=1;e[16]=1;raw[2048:2080]=e;raw[3072:3200]=b'V'*128
        t=bytearray(32);t[0]=33;raw[2144:2176]=t;source=self.directory/'ordinary.img';source.write_bytes(raw)
        r=self.result('inspect',image=str(source));rows=[x for x in r['candidates'] if x['evaluation']['directory']['entries']]
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['evaluation']['layout']['source_view']['kind'],'cpm_plus_directory')
        opened=self.result('open',image=str(source),format='unfamiliar-format',container='raw')
        self.assertEqual(opened['geometry']['os_flags'],7);self.assertIn('read_only_view',opened)
        out=self.directory/'v.bin';self.result('export',session=opened['session'],name='00VARIANT.BIN',destination=str(out));self.assertEqual(out.read_bytes(),b'V'*128)
        self.assertEqual(self.request('systems_import',session=opened['session'])['error'],'read_only')
        self.assertEqual(source.read_bytes(),raw);self.assertEqual(defs.read_text(),text)
        bad=bytearray(raw);bad[2147]=0x25;source.write_bytes(bad)
        r=self.result('inspect',image=str(source),catalogue_only=True)
        self.assertFalse(any(x['evaluation']['directory']['entries'] for x in r['candidates']))
    def test_short_free_tail_is_readable_but_missing_file_bytes_are_not(self):
        defs=self.directory/'unrelated';defs.write_text(catalogue_check.CUSTOM.replace('sectrk 26','sectrk 25'))
        self.result('catalogue',path=str(defs))
        raw=bytearray(b'\xe5'*(19*32*128));raw[311:326]=struct.pack('<HBBBHHBBHH',32,4,15,1,33,63,0x80,0,16,2)
        raw[500:532]=bytes(range(32));raw[256:272]=struct.pack('<8H',0xd000+500,0,0,0,0xf000,0xd000+311,0xf100,0xf200)
        e=bytearray(32);e[1:12]=b'BOUNDARYBIN';e[15]=1;e[16]=32;raw[8192:8224]=e;raw[73728:73856]=b'R'*128
        path=self.directory/'arbitrary.raw';data=bytes(raw[:-128]);path.write_bytes(data)
        inspected=self.result('inspect',image=str(path));rows=inspected['proposed'];self.assertEqual(len(rows),1,inspected)
        row=rows[0];self.assertEqual(row['evaluation']['layout']['source_view']['missing_bytes'],128)
        opened=self.result('open',image=str(path),format=row['id'],container='raw',reading_hypothesis=row['reading_hypothesis'])
        self.assertFalse(opened['unused_tail_filled']);self.assertEqual(opened['read_only_view']['kind'],'short_raw_dpb')
        out=self.directory/'out.bin';self.result('export',session=opened['session'],name='00BOUNDARY.BIN',destination=str(out));self.assertEqual(out.read_bytes(),b'R'*128)
        self.assertEqual(path.read_bytes(),data);self.assertEqual(self.request('systems_import',session=opened['session'])['error'],'read_only')
        path.write_bytes(raw[:73728]);bad=self.result('inspect',image=str(path));self.assertFalse(bad['proposed'])
        empty=bytearray(data);empty[8192:10240]=b'\xe5'*2048;path.write_bytes(empty)
        self.assertFalse(self.result('inspect',image=str(path))['proposed'])

if __name__=='__main__':unittest.main()
