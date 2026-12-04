# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from capture_recovery import plan
from teledisk_check import td0_crc


class CaptureRecoveryCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request

    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']

    def prepare(self):
        defs=self.directory/'one.diskdefs';defs.write_text(catalogue_check.CUSTOM.replace('custom-3740','ibm-3740'))
        self.result('catalogue',path=str(defs))
        self.raw=self.image.read_bytes()
        normal=self.result('open',image=str(self.image),format='ibm-3740',container='raw')
        self.expected={}
        for row in normal['entries']:
            dest=self.directory/('reference-'+row['name']);self.result('export',session=normal['session'],name=row['name'],destination=str(dest));self.expected[row['name']]=dest.read_bytes()
        self.skew=[];j=0
        for _ in range(26):
            while j in self.skew:j=(j+1)%26
            self.skew.append(j);j=(j+6)%26
        self.tracks=[dict(cylinder=c,head=0,sectors=[dict(id=s+1,size=128,payload=self.raw[(c*26+s)*128:(c*26+s+1)*128],healthy=True) for s in range(26)]) for c in range(77)]
        # Find BINARY.BIN's first allocated physical sector through real directory bytes.
        directory=b''.join(self.raw[(52+self.skew[s])*128:(53+self.skew[s])*128] for s in range(16))
        record=next(directory[i:i+32] for i in range(0,2048,32) if directory[i+1:i+9]==b'BINARY  ')
        lba=52+record[16]*8;c,s=divmod(lba,26);self.file_address=(c,self.skew[s]+1)

    def capture(self,ext,missing=None,conflict=None,duplicate=True):
        if ext=='imd':out=bytearray(b'IMD recovery test\x1a')
        else:
            h=b'TD'+bytes((0,0,21,0,1,0,0,1));out=bytearray(h+struct.pack('<H',td0_crc(h)))
        for t in self.tracks:
            c=t['cylinder'];rows=[s.copy() for s in t['sectors'] if (c,s['id'])!=missing]
            if duplicate and c==0:rows.insert(1,rows[0].copy())
            if conflict and c==conflict[0]:
                copied=next(s.copy() for s in rows if s['id']==conflict[1]);copied['payload']=b'Z'*128;rows.append(copied)
            if ext=='imd':out.extend(bytes((2,c,0,len(rows),0))+bytes(s['id'] for s in rows))
            else:
                h=bytes((len(rows),c,0));out.extend(h+bytes((td0_crc(h)&255,)))
            for s in rows:
                p=s['payload']
                if ext=='imd':out.extend(b'\1'+p)
                else:out.extend(bytes((c,0,s['id'],0,0,td0_crc(p)&255))+struct.pack('<H',129)+b'\0'+p)
        if ext=='td0':out.extend(b'\xff')
        return bytes(out)

    def terminal_capture(self,ext,conflict=False,extra=3):
        data=self.capture(ext,missing=(0,2));out=bytearray(data[:-1] if ext=='td0' else data)
        for i in range(extra):
            c=77+i;repeat=i==extra-1
            rows=[dict(r) for r in self.tracks[-1]['sectors']] if repeat else [dict(id=100,payload=b'Q'*128)]
            if conflict and repeat:rows[0]['payload']=b'Z'*128
            if ext=='imd':out.extend(bytes((2,c,0x80,len(rows),0))+bytes(r['id'] for r in rows)+bytes([76])*len(rows))
            else:
                head=bytes((len(rows),c,0));out.extend(head+bytes((td0_crc(head)&255,)))
            for row in rows:
                payload=row['payload']
                if ext=='imd':out.extend(b'\1'+payload)
                else:out.extend(bytes((76,0,row['id'],0,0 if repeat else 0x40,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
        if ext=='td0':out.extend(b'\xff')
        return bytes(out)

    def test_terminal_read_repeats_are_bounded_and_preserve_missing_boot(self):
        self.prepare()
        for ext in ('td0','imd'):
            source=self.directory/('terminal.'+ext);data=self.terminal_capture(ext);source.write_bytes(data)
            opened=self.result('open',image=str(source),format='ibm-3740',container=ext)
            self.assertEqual(len(opened['read_only_view']['excluded_tracks']),3);self.assertFalse(opened['read_only_view']['boot_complete'])
            dest=self.directory/(ext+'-terminal.bin');self.result('export',session=opened['session'],name='00BINARY.BIN',destination=str(dest));self.assertEqual(dest.read_bytes(),self.expected['00BINARY.BIN'])
            self.assertEqual(source.read_bytes(),data)
            for options in (dict(conflict=True),dict(extra=4)):
                source.write_bytes(self.terminal_capture(ext,**options));inspected=self.result('inspect',image=str(source));self.assertIn(ext+'_inspection',inspected)
                self.assertFalse(self.request('open',image=str(source),format='ibm-3740',container=ext)['ok'])

    def test_raw_recovery_requires_exact_sibling_payload_match(self):
        from imd_inspection import decode_imd
        self.prepare();source=self.directory/'linked.imd';source.write_bytes(self.terminal_capture('imd'))
        decoded=decode_imd(source.read_bytes());data=b''.join(r['payload'] for t in sorted(decoded['tracks'],key=lambda t:(t['cylinder'],t['head'])) for r in sorted(t['sectors'],key=lambda r:r['id']))
        raw=source.with_suffix('.raw');raw.write_bytes(data)
        opened=self.result('open',image=str(raw),format='ibm-3740',container='raw');session=opened['session']
        self.assertEqual(opened['read_only_view']['linked_capture']['path'],str(source));self.assertFalse(opened['read_only_view']['boot_complete'])
        dest=self.directory/'linked-export';self.result('export',session=session,name='00BINARY.BIN',destination=str(dest));self.assertEqual(dest.read_bytes(),self.expected['00BINARY.BIN'])
        metadata=self.result('source_metadata',session=session,track=[79,0]);self.assertEqual(metadata['source']['container'],'imd');self.assertEqual(len(metadata['sectors']),26)
        altered=bytearray(data);altered[-1]^=1;raw.write_bytes(altered)
        rejected=self.request('open',image=str(raw),format='ibm-3740',container='raw');self.assertFalse(rejected['ok'])
        raw.write_bytes(data);opened=self.result('open',image=str(raw),format='ibm-3740',container='raw');source.write_bytes(b'changed capture')
        refused=self.directory/'refused-export';reply=self.request('export',session=opened['session'],name='00BINARY.BIN',destination=str(refused));self.assertEqual(reply['error'],'source_changed');self.assertFalse(refused.exists())
        self.assertEqual(raw.read_bytes(),data)

    def test_intact_exports_boot_export_and_original_metadata(self):
        self.prepare()
        for ext in ('td0','imd'):
            source=self.directory/('recover.'+ext);data=self.capture(ext,missing=(76,26));source.write_bytes(data)
            inspected=self.result('inspect',image=str(source));candidate=next(row for row in inspected['candidates'] if row['id']=='ibm-3740');self.assertIn('Read-only recovery',candidate['evidence'])
            opened=self.result('open',image=str(source),format='ibm-3740',container=ext);session=opened['session']
            self.assertEqual(opened['read_only_view']['kind'],'intact_file_recovery');self.assertEqual({e['name'] for e in opened['entries']},set(self.expected))
            for name,payload in self.expected.items():
                dest=self.directory/(ext+'-'+name);self.result('export',session=session,name=name,destination=str(dest));self.assertEqual(dest.read_bytes(),payload)
            boot=self.directory/(ext+'-boot');self.result('systems_export',session=session,path=str(boot));self.assertEqual(boot.read_bytes(),self.raw[:6656])
            self.assertEqual(self.request('save_plan',session=session,destination=str(self.directory/'unsafe.raw'))['error'],'read_only')
            self.assertEqual(self.request('inspect_bytes',session=session,region='system')['error'],'read_only')
            metadata=self.result('source_metadata',session=session,track=[0,0]);self.assertEqual(len(metadata['sectors']),27)
            self.assertEqual(source.read_bytes(),data)

    def test_files_with_gaps_or_conflicting_copies_are_withheld(self):
        self.prepare()
        for ext in ('td0','imd'):
            for kind in ('missing','conflicting'):
                source=self.directory/(kind+'.'+ext);data=self.capture(ext,**({'missing':self.file_address} if kind=='missing' else {'conflict':self.file_address}));source.write_bytes(data)
                opened=self.result('open',image=str(source),format='ibm-3740',container=ext);session=opened['session']
                self.assertNotIn('00BINARY.BIN',{e['name'] for e in opened['entries']});self.assertIn('00BINARY.BIN',{r['name'] for r in opened['read_only_view']['blocked_files']})
                for op in ('export','preview'):
                    dest=self.directory/(kind+'-'+ext+'-'+op);reply=self.request(op,session=session,name='00BINARY.BIN',destination=str(dest));self.assertEqual(reply['error'],'unavailable_file');self.assertFalse(dest.exists())
                self.assertEqual(source.read_bytes(),data)

    def test_missing_boot_is_blocked_and_missing_directory_remains_inspection(self):
        self.prepare()
        for ext in ('td0','imd'):
            source=self.directory/('boot-gap.'+ext);source.write_bytes(self.capture(ext,missing=(0,2)))
            opened=self.result('open',image=str(source),format='ibm-3740',container=ext);dest=self.directory/(ext+'-unavailable-boot')
            self.assertFalse(opened['read_only_view']['boot_complete']);reply=self.request('systems_export',session=opened['session'],path=str(dest));self.assertEqual(reply['error'],'unavailable_boot');self.assertFalse(dest.exists())
            source.write_bytes(self.capture(ext,missing=(2,1)));inspected=self.result('inspect',image=str(source));self.assertIn(ext+'_inspection',inspected)
            self.assertFalse(self.request('open',image=str(source),format='ibm-3740',container=ext)['ok'])

if __name__=='__main__':unittest.main()
