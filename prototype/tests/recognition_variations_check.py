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
    def test_readable_smaller_directory_does_not_override_recorded_boot_parameters(self):
        defs=self.directory/'conflicting.defs';text=catalogue_check.CUSTOM.replace('maxdir 64','maxdir 32');defs.write_text(text)
        self.result('catalogue',path=str(defs));raw=bytearray(self.image.read_bytes())
        raw[100:115]=struct.pack('<HBBBHHBBHH',26,3,7,0,242,63,0xc0,0,16,2)
        self.image.write_bytes(raw)
        inspected=self.result('inspect',image=str(self.image),catalogue_only=True)
        row=inspected['candidates'][0]
        self.assertEqual(row['evaluation']['recorded_parameter_conflicts'][0]['differences']['directory_entries']['recorded'],64)
        opened=self.result('open',image=str(self.image),format='custom-3740',container='raw')
        view=opened['read_only_view'];self.assertFalse(view['directory_completeness_confirmed'])
        self.assertTrue(view['recorded_parameter_conflicts']);self.assertEqual(len(opened['entries']),3)
        out=self.directory/'recovered.bin';self.result('export',session=opened['session'],name='00BINARY.BIN',destination=str(out))
        self.assertTrue(out.stat().st_size);self.assertEqual(self.image.read_bytes(),raw)
        self.assertEqual(self.request('systems_import',session=opened['session'])['error'],'read_only')
        self.assertEqual(defs.read_text(),text)
    def test_multi_parameter_geometry_search_works_for_imd_linked_raw_and_td0(self):
        from teledisk_check import td0_crc
        defs=self.directory/'distant.defs';defs.write_text(catalogue_check.CUSTOM.replace('blocksize 1024','blocksize 4096').replace('maxdir 64','maxdir 256').replace('bootsec 52','boottrk 4').replace('skew 6','skew 2'))
        self.result('catalogue',path=str(defs));raw=self.image.read_bytes();imd=bytearray(b'IMD independently generated geometry search\x1a')
        header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        for c in range(77):
            imd.extend(bytes((0,c,0,26,0))+bytes(range(1,27)));head=bytes((26,c,0));td.extend(head+bytes((td0_crc(head)&255,)))
            for sid in range(1,27):
                payload=raw[(c*26+sid-1)*128:(c*26+sid)*128];imd.extend(b'\1'+payload)
                td.extend(bytes((c,0,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
        td.extend(b'\xff')
        for ext,data in (('imd',bytes(imd)),('raw',raw),('td0',bytes(td))):
            source=self.directory/('unfamiliar-structure.'+ext);source.write_bytes(data)
            inspected=self.result('inspect',image=str(source));rows=[r for r in inspected['proposed'] if r.get('origin')=='geometry_search']
            self.assertTrue(rows,(ext,inspected));row=next(r for r in rows if r['geometry']['directory_entries']==64 and r['geometry']['boot_sectors']==52 and r['geometry']['block_size']==1024 and r['geometry']['skew']==6)
            self.assertEqual(row['evaluation']['file_verification']['status'],'complete');self.assertTrue(row['reading_hypothesis'])
            opened=self.result('open',image=str(source),format=row['id'],container=ext,reading_hypothesis=row['reading_hypothesis'])
            self.assertIn('read_only_view',opened);self.assertEqual(len(opened['entries']),3);self.assertEqual(source.read_bytes(),data)
    def test_geometry_search_uses_data_tracks_instead_of_mixed_td0_boot_track(self):
        from mixed_boot_check import capture
        from imd_inspection import decode_imd
        from teledisk_check import td0_crc
        defs=self.directory/'unrelated-mixed.defs';defs.write_text(catalogue_check.CUSTOM.replace('sectrk 26','sectrk 25'))
        self.result('catalogue',path=str(defs));original=self.image.read_bytes();raw=original[:6656]+b'\xe5'*6656+original[6656:-6656]
        header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        for t in decode_imd(capture(raw,boot_tracks=4))['tracks']:
            c=t['cylinder'];rows=t['sectors'];head=bytes((len(rows),c,0));td.extend(head+bytes((td0_crc(head)&255,)))
            for r in rows:
                payload=r['payload'];code=(len(payload)//128).bit_length()-1
                td.extend(bytes((c,0,r['id'],code,0,td0_crc(payload)&255))+struct.pack('<H',len(payload)+1)+b'\0'+payload)
        td.extend(b'\xff');source=self.directory/'different-boot-sectors.td0';source.write_bytes(td)
        inspected=self.result('inspect',image=str(source));rows=[r for r in inspected['proposed'] if r.get('origin')=='geometry_search']
        self.assertTrue(rows,inspected)
        row=next(r for r in rows if r['geometry']['sector_size']==128 and r['geometry']['directory_entries']==64 and r['geometry']['block_size']==1024 and r['geometry']['skew']==6)
        opened=self.result('open',image=str(source),format=row['id'],container='td0',reading_hypothesis=row['reading_hypothesis'])
        self.assertEqual(len(opened['entries']),3);self.assertIn('read_only_view',opened)
        boot=self.directory/'boot';self.result('systems_export',session=opened['session'],path=str(boot));self.assertEqual(boot.read_bytes(),raw[:13312])
        self.assertEqual(source.read_bytes(),td)
    def test_geometry_search_uses_complete_two_head_recorded_layout(self):
        from teledisk_check import td0_crc
        defs=self.directory/'distant-two-head.defs';defs.write_text(catalogue_check.CUSTOM.replace('tracks 77','tracks 78').replace('blocksize 1024','blocksize 4096').replace('maxdir 64','maxdir 256').replace('bootsec 52','boottrk 4').replace('skew 6','skew 2'))
        self.result('catalogue',path=str(defs));raw=self.image.read_bytes()+b'\xe5'*3328
        header=b'TD'+bytes((0,0,21,0,1,0,0,2));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        for track in range(78):
            c,h=divmod(track,2);head=bytes((26,c,h));td.extend(head+bytes((td0_crc(head)&255,)))
            for sid in range(1,27):
                payload=raw[(track*26+sid-1)*128:(track*26+sid)*128]
                td.extend(bytes((c,h,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
        td.extend(b'\xff');source=self.directory/'unfamiliar-two-head.td0';source.write_bytes(td)
        inspected=self.result('inspect',image=str(source));rows=[r for r in inspected['proposed'] if r.get('origin')=='geometry_search']
        row=next(r for r in rows if r['geometry']['directory_entries']==64 and r['geometry']['boot_sectors']==52 and r['geometry']['block_size']==1024 and r['geometry']['skew']==6)
        opened=self.result('open',image=str(source),format=row['id'],container='td0',reading_hypothesis=row['reading_hypothesis'])
        self.assertEqual(len(opened['entries']),3);self.assertIn('read_only_view',opened);self.assertEqual(source.read_bytes(),td)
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
