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


class DirectoryQuarantineCheck(unittest.TestCase):
    def test_recovery_cannot_use_a_block_beyond_dsm(self):
        from capture_recovery import RecoveryError
        g = dict(tracks=4, sectors_per_track=2, sector_size=512, block_size=1024,
                 directory_entries=16, boot_sectors=2, extent_factor=1, os_flags=1, skew=1)
        data = bytearray(b'\xe5'*4096)
        data[1024:1056] = b'\0FILE    BIN' + bytes([0,0,0,1,2]) + bytes(15)
        tracks = [dict(cylinder=c, head=0, sectors=[
            dict(id=j+1, size=512, healthy=True, payload=bytes(data[k:k+512]))
            for j,k in enumerate((c*1024,c*1024+512))]) for c in range(4)]
        tracks[-1]['sectors'][-1]['healthy'] = False  # Unrelated missing sector triggers recovery.
        self.assertIn('00FILE.BIN', plan(tracks,g)['exports'])
        with self.assertRaises(RecoveryError):
            plan(tracks,dict(g,allocation_blocks=2))

    def test_identical_empty_records_are_retained_and_their_file_group_withheld(self):
        from directory_recovery import quarantine
        g=dict(tracks=8,sectors_per_track=2,sector_size=512,block_size=1024,directory_entries=16,boot_sectors=2,extent_factor=1,os_flags=1)
        data=bytearray(b'\xe5'*512);marker=bytearray(32);marker[1:12]=b'MARKER  TAG';data[:32]=marker;data[64:96]=marker
        intact=bytearray(32);intact[1:12]=b'INTACT  BIN';intact[15]=1;intact[16]=2;data[32:64]=intact;before=bytes(data)
        result=quarantine(data,g);self.assertEqual(data,before)
        self.assertEqual([r['name'] for r in result['blocked_files']],['00MARKER.TAG']);self.assertEqual(result['blocked_files'][0]['bytes'],0)
        self.assertEqual(result['blocked_files'][0]['allocation_findings'][0]['kind'],'duplicate_directory_record')
        self.assertEqual([r['slot'] for r in result['withheld_directory_records']],[0,2]);self.assertEqual(result['directory'][32:64],before[32:64])
        data[64:96]=b'\xe5'*32;self.assertIsNone(quarantine(data,g))
    def test_reference_details_are_bounded_without_losing_any_affected_owner(self):
        from directory_recovery import quarantine
        g=dict(tracks=20,sectors_per_track=2,sector_size=512,block_size=1024,directory_entries=32,boot_sectors=2,extent_factor=1,os_flags=1)
        data=bytearray(b'\xe5'*1024)
        for slot in range(16):
            e=bytearray(32);e[1:12]=(f'F{slot:07d}'+'BIN').encode();e[15]=1;e[16]=2 if slot<15 else 3;data[slot*32:(slot+1)*32]=e
        r=quarantine(data,g);self.assertEqual(len(r['blocked_files']),15)
        self.assertEqual({f['name'] for f in r['blocked_files']},{'00'+f'F{i:07d}.BIN' for i in range(15)})
        self.assertTrue(all(f['allocation_findings'][0]['reference_count']==15 and len(f['allocation_findings'][0]['references'])==4 for f in r['blocked_files']))

    def test_unknown_nonallocating_record_is_retained_without_inventing_a_file(self):
        from directory_recovery import quarantine
        g=dict(tracks=8,sectors_per_track=2,sector_size=512,block_size=1024,
               directory_entries=16,boot_sectors=2,extent_factor=1,os_flags=1)
        data=bytearray(b'\xe5'*512);entry=bytearray(32);entry[1:12]=b'INTACT  BIN';entry[15]=1;entry[16]=2;data[:32]=entry
        metadata=bytearray(32);metadata[0]=0x92;metadata[1:12]=b'VOLUME X   ';data[32:64]=metadata;before=bytes(data)
        r=quarantine(data,g);self.assertFalse(r['blocked_files']);self.assertEqual(r['directory'][:32],before[:32])
        self.assertEqual(r['directory'][32:64],b'\xe5'*32);self.assertEqual(bytes.fromhex(r['withheld_directory_records'][0]['record']),metadata);self.assertEqual(data,before)
        data[48]=2
        with self.assertRaises(ValueError):quarantine(data,g)

    def test_all_shared_owners_are_withheld_and_original_records_are_retained(self):
        from directory_recovery import quarantine
        g=dict(tracks=8,sectors_per_track=2,sector_size=512,block_size=1024,
               directory_entries=16,boot_sectors=2,extent_factor=1,os_flags=1)
        data=bytearray(b'\xe5'*512)
        for slot,(name,block) in enumerate([(b'FIRST   BIN',2),(b'SECOND  BIN',2),(b'INTACT  BIN',3)]):
            e=bytearray(32);e[1:12]=name;e[15]=1;e[16]=block;data[slot*32:(slot+1)*32]=e
        before=bytes(data);r=quarantine(data,g)
        self.assertEqual(data,before);self.assertEqual({x['name'] for x in r['blocked_files']},{'00FIRST.BIN','00SECOND.BIN'})
        self.assertEqual(r['directory'][64:],before[64:]);self.assertEqual(r['directory'][:64],b'\xe5'*64)
        self.assertEqual(bytes.fromhex(r['withheld_directory_records'][0]['record']),before[:32])
        data[64+16]=2
        with self.assertRaises(ValueError):quarantine(data,g)
        data[:64]=b'\xe5'*64;data[80]=3;self.assertIsNone(quarantine(data,g))
        data[80]=255
        with self.assertRaises(ValueError):quarantine(data,g)


class SparseHeadsCheck(unittest.TestCase):
    def fixture(self):
        g=dict(os_flags=1,offset=0,sector_size=512,sectors_per_track=2,tracks=8,
               block_size=1024,directory_entries=16,boot_sectors=2,extent_factor=1,skew=1)
        data=bytearray(b'\xe5'*(8*2*512));entry=bytearray(32)
        entry[1:12]=b'ONE     BIN';entry[15]=4;entry[16]=1
        data[1024:1056]=entry;data[2048:2560]=b'A'*512
        tracks=[dict(cylinder=i//2,head=i%2,sectors=[dict(id=s+1,size=512,healthy=True,
                    payload=bytes(data[(i*2+s)*512:(i*2+s+1)*512])) for s in range(2)]) for i in range(7)]
        return tracks,g

    def test_missing_track_does_not_prevent_intact_files_and_boot(self):
        import copy
        tracks,g=self.fixture();original=copy.deepcopy(tracks);result=plan(tracks,g)
        self.assertEqual(result['exports'],{'00ONE.BIN':b'A'*512})
        self.assertTrue(result['report']['boot_complete'])
        self.assertEqual(result['report']['order'],'alternating')
        self.assertEqual(result['report']['missing_physical_tracks'],[[3,1]])
        self.assertEqual(result['report']['missing_sectors'],[[3,1,1],[3,1,2]])
        self.assertEqual(tracks,original)

    def test_missing_file_or_directory_bytes_are_never_exported(self):
        from capture_recovery import RecoveryError
        tracks,g=self.fixture();tracks=[t for t in tracks if (t['cylinder'],t['head'])!=(1,0)]
        result=plan(tracks,g);self.assertFalse(result['exports'])
        self.assertEqual(result['report']['blocked_files'][0]['unavailable_sectors'],[[1,0,1]])
        tracks,g=self.fixture();tracks=[t for t in tracks if (t['cylinder'],t['head'])!=(0,1)]
        with self.assertRaises(RecoveryError):plan(tracks,g)

    def test_each_heads_recorded_id_range_is_preserved(self):
        tracks,g=self.fixture()
        for t in tracks:
            if t['head']==1:
                for s in t['sectors']:s['id']+=10
        result=plan(tracks,g)
        self.assertEqual(result['exports'],{'00ONE.BIN':b'A'*512})
        self.assertEqual(result['report']['missing_sectors'],[[3,1,11],[3,1,12]])
        self.assertEqual(result['report']['sector_ids_by_head'],{'0':[1,2],'1':[11,12]})

    def test_head_zero_labels_and_unaddressed_tail_do_not_hide_real_errors(self):
        from capture_recovery import RecoveryError
        tracks,g=self.fixture()
        for t in tracks:
            for s in t['sectors']:
                s.update(recorded_cylinder=t['cylinder'],recorded_head=0,payload_healthy=True,identified=True)
                if t['head']==1:s.update(id=s['id']+10,healthy=False)
        sample=dict(id=100,size=512,payload=b'Z'*512,healthy=False,payload_healthy=True,
                    identified=False,recorded_cylinder=3,recorded_head=0)
        tracks.append(dict(cylinder=4,head=0,sectors=[sample]))
        result=plan(tracks,g)
        self.assertEqual(result['exports'],{'00ONE.BIN':b'A'*512})
        self.assertEqual(result['report']['head_labels'],{'0':0,'1':0})
        self.assertEqual(result['report']['excluded_tracks'][0]['cylinder'],4)
        sample['payload_healthy']=False
        with self.assertRaises(RecoveryError):plan(tracks,g)

    def test_labelled_tail_needs_known_bytes_from_both_sides(self):
        from capture_recovery import RecoveryError
        tracks,g=self.fixture()
        for t in tracks:
            for s in t['sectors']:
                s.update(recorded_head=0xf0+2*t['head'],payload_healthy=True,healthy=False)
        sample=dict(id=100,size=512,payload=b'Z'*512,healthy=False,payload_healthy=True,
                    identified=False,recorded_cylinder=3,recorded_head=0xf0)
        tracks.append(dict(cylinder=4,head=0,sectors=[sample]))
        def signatures(data):
            return {('ONE.BIN',len(data)):{hashlib.sha256(data).hexdigest():['a','b']}}
        # A match confined to one physical side cannot confirm traversal.
        with self.assertRaises(RecoveryError):
            plan(tracks,g,signatures=signatures(b'A'*512))
        entry=bytearray(tracks[1]['sectors'][0]['payload'])
        entry[15:18]=bytes([12,1,2])
        tracks[1]['sectors'][0]['payload']=bytes(entry)
        data=b'A'*512+b'\xe5'*1024
        with self.assertRaises(RecoveryError):plan(tracks,g)
        with self.assertRaises(RecoveryError):plan(tracks,g,signatures=signatures(data[::-1]))
        result=plan(tracks,g,signatures=signatures(data))
        self.assertEqual(result['exports'],{'00ONE.BIN':data})
        self.assertEqual(result['report']['order'],'alternating')
        self.assertTrue(result['report']['read_only'])
        with self.assertRaises(RecoveryError):
            plan(tracks,dict(g,tracks=16),signatures=signatures(data))
        # Same directory on side 0 cannot distinguish OUTOUT from OUTBACK.
        tracks[1]['sectors'],tracks[2]['sectors']=tracks[2]['sectors'],tracks[1]['sectors']
        for t in tracks[1:3]:
            for s in t['sectors']:s['recorded_head']=0xf0+2*t['head']
        with self.assertRaises(RecoveryError):plan(tracks,g,signatures=signatures(data))

    def test_cpm_plus_metadata_is_not_mistaken_for_file_allocation(self):
        tracks,g=self.fixture();g['os_flags']=7
        directory=bytearray(tracks[1]['sectors'][0]['payload'])
        directory[32:64]=bytes([16])+b'\xff'*31
        directory[96:128]=bytes([0x21])+b'\xff'*31
        tracks[1]['sectors'][0]['payload']=bytes(directory)
        self.assertEqual(plan(tracks,g)['exports'],{'00ONE.BIN':b'A'*512})


class CaptureRecoveryCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request

    def test_unlinked_raw_recovery_reports_byte_units_without_physical_claims(self):
        defs=self.directory/'raw.defs';defs.write_text(catalogue_check.CUSTOM);self.assertTrue(self.request('catalogue',path=str(defs))['ok'])
        baseline=self.request('open',image=str(self.image),format='custom-3740',container='raw')['result'];expected=self.directory/'expected'
        self.assertTrue(self.request('export',session=baseline['session'],name='00BINARY.BIN',destination=str(expected))['ok'])
        raw=bytearray(self.image.read_bytes());empty=next(i for i in range(6656,6784,32) if raw[i]==229)
        metadata=bytearray(32);metadata[0]=0x92;metadata[1:12]=b'VOLUME X   ';raw[empty:empty+32]=metadata
        path=self.directory/'unlinked.raw';path.write_bytes(raw)
        rejected=self.request('inspect',image=str(path),catalogue_only=True);self.assertTrue(rejected['ok'],rejected);self.assertFalse(rejected['result']['candidates'])
        raw[100:115]=struct.pack('<HBBBHHBBHH',26,3,7,0,242,63,0xc0,0,16,2);path.write_bytes(raw)
        reply=self.request('open',image=str(path),format='custom-3740',container='raw');self.assertTrue(reply['ok'],reply);opened=reply['result'];view=opened['read_only_view']
        self.assertFalse(view['physical_geometry_confirmed']);self.assertNotIn('sector_ids',view);self.assertNotIn('linked_capture',view);self.assertTrue(view['byte_unit_notice'])
        out=self.directory/'literal';self.assertTrue(self.request('export',session=opened['session'],name='00BINARY.BIN',destination=str(out))['ok'])
        self.assertEqual(out.read_bytes(),expected.read_bytes());self.assertEqual(path.read_bytes(),raw)

    def test_side_major_boot_table_is_not_mistaken_for_file_data(self):
        defs=self.directory/'two-head.defs';defs.write_text(catalogue_check.CUSTOM.replace('tracks 77','tracks 78'))
        self.assertTrue(self.request('catalogue',path=str(defs))['ok'])
        raw=bytearray(self.image.read_bytes()+b'\xe5'*3328)
        raw[3428:3443]=struct.pack('<HBBBHHBBHH',26,3,7,0,246,63,0xc0,0,16,2)
        empty=next(i for i in range(6656,6784,32) if raw[i]==229);metadata=bytearray(32);metadata[0]=0x92;metadata[1:12]=b'VOLUME X   ';raw[empty:empty+32]=metadata
        header=b'TD'+bytes((0,0,21,0,1,0,0,2));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        for c in range(39):
            for h in range(2):
                head=bytes((26,c,h));td.extend(head+bytes((td0_crc(head)&255,)))
                logical=h*39+c
                for sid in range(1,27):
                    payload=raw[(logical*26+sid-1)*128:(logical*26+sid)*128]
                    td.extend(bytes((c,h,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
        td.extend(b'\xff');path=self.directory/'side-major.td0';path.write_bytes(td)
        r=self.request('open',image=str(path),format='custom-3740',container='td0');self.assertTrue(r['ok'],r)
        view=r['result']['read_only_view'];self.assertEqual(view['order'],'side_major');self.assertEqual(len(r['result']['entries']),3)
        evidence=view['recorded_parameter_evidence'][0];self.assertEqual(evidence['offsets'],[3428]);self.assertEqual(evidence['observed_offsets'],[6756]);self.assertEqual(evidence['coordinate_order'],'side_major')
        self.assertEqual(path.read_bytes(),td)

    def test_unknown_nonallocating_record_is_discovered_from_dpb_without_a_catalogue_exception(self):
        defs=self.directory/'unrelated.defs';defs.write_text(catalogue_check.CUSTOM.replace('sectrk 26','sectrk 25'))
        self.assertTrue(self.request('catalogue',path=str(defs))['ok'])
        raw=bytearray(self.image.read_bytes());raw[100:115]=struct.pack('<HBBBHHBBHH',26,3,7,0,242,63,0xc0,0,16,2)
        empty=next(i for i in range(6656,6784,32) if raw[i]==229)
        metadata=bytearray(32);metadata[0]=0x92;metadata[1:12]=b'VOLUME X   ';raw[empty:empty+32]=metadata
        header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        for c in range(77):
            head=bytes((26,c,0));td.extend(head+bytes((td0_crc(head)&255,)))
            for sid in range(1,27):
                payload=raw[(c*26+sid-1)*128:(c*26+sid)*128]
                td.extend(bytes((c,0,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
        td.extend(b'\xff');path=self.directory/'unfamiliar-metadata.td0';path.write_bytes(td)
        r=self.request('inspect',image=str(path));self.assertTrue(r['ok'],r)
        row=next(x for x in r['result']['proposed'] if x['geometry']['skew']==6)
        self.assertEqual(row['support'],'partial_recovery');self.assertTrue(row['reading_hypothesis']);self.assertEqual(row['files'],3)
        r=self.request('open',image=str(path),format=row['id'],container='td0',reading_hypothesis=row['reading_hypothesis']);self.assertTrue(r['ok'],r)
        view=r['result']['read_only_view'];self.assertFalse(view['directory_completeness_confirmed']);self.assertFalse(view['blocked_files'])
        self.assertEqual(bytes.fromhex(view['withheld_directory_records'][0]['record']),metadata);self.assertEqual(path.read_bytes(),td)

    def test_shared_allocation_recovery_requires_recorded_parameters_and_withholds_both_owners(self):
        defs=self.directory/'diskdefs';defs.write_text(catalogue_check.CUSTOM)
        self.assertTrue(self.request('catalogue',path=str(defs))['ok'])
        raw=bytearray(self.image.read_bytes());pos=raw.index(b'BINARY  BIN',6656,9984)-1
        duplicate=bytearray(raw[pos:pos+32]);duplicate[1:12]=b'ALIAS   BIN'
        empty=next(i for i in range(6656,6784,32) if raw[i]==229)
        raw[empty:empty+32]=duplicate
        def source():
            header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)))
            for c in range(77):
                head=bytes((26,c,0));td.extend(head+bytes((td0_crc(head)&255,)))
                for sid in range(1,27):
                    payload=raw[(c*26+sid-1)*128:(c*26+sid)*128]
                    td.extend(bytes((c,0,sid,0,0,td0_crc(payload)&255))+struct.pack('<H',129)+b'\0'+payload)
            td.extend(b'\xff');path=self.directory/'shared.td0';path.write_bytes(td);return path,bytes(td)
        path,before=source();r=self.request('inspect',image=str(path),catalogue_only=True)
        self.assertTrue(r['ok'],r);self.assertFalse(r['result']['candidates'])
        raw[100:115]=struct.pack('<HBBBHHBBHH',26,3,7,0,242,63,0xc0,0,16,2)
        path,before=source();r=self.request('inspect',image=str(path))
        self.assertTrue(r['ok'],r);row=r['result']['candidates'][0];view=row['evaluation']['layout']['source_view']
        self.assertFalse(r['result']['proposed'])
        self.assertEqual({x['name'] for x in view['blocked_files']},{'00BINARY.BIN','00ALIAS.BIN'})
        self.assertFalse(view['directory_completeness_confirmed']);self.assertTrue(view['recorded_parameter_evidence'])
        r=self.request('open',image=str(path),format='custom-3740',container='td0');self.assertTrue(r['ok'],r);opened=r['result']
        self.assertFalse({'00BINARY.BIN','00ALIAS.BIN'}&{e['name'] for e in opened['entries']})
        intact=next(e['name'] for e in opened['entries'] if e['size']>0)
        out=self.directory/'tail';r=self.request('export',session=opened['session'],name=intact,destination=str(out));self.assertTrue(r['ok'],r)
        self.assertTrue(out.stat().st_size);self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.request('systems_import',session=opened['session'])['error'],'read_only')
    request=catalogue_check.CatalogueCheck.request

    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']

    def test_imd_missing_id_evidence_requires_exact_original_and_stays_live(self):
        tracks,g=SparseHeadsCheck.fixture(self)
        sample=dict(id=100,size=512,payload=b'Z'*512,identified=False,recorded_cylinder=3)
        tracks.append(dict(cylinder=4,head=0,sectors=[sample]))
        header=b'TD'+bytes((0,0,21,0,1,0,0,2));td=bytearray(header+struct.pack('<H',td0_crc(header)))
        imd=bytearray(b'IMD sparse two-head regression\x1a')
        for t in tracks:
            c,h=t['cylinder'],t['head'];rows=t['sectors'];n=len(rows)
            th=bytes((n,c,h));td.extend(th+bytes((td0_crc(th)&255,)))
            ids=[s['id']+(10 if h else 0) for s in rows]
            cylinders=[s.get('recorded_cylinder',c) for s in rows]
            imd.extend(bytes((5,c,h|0xc0,n,2))+bytes(ids)+bytes(cylinders)+bytes(n))
            for s,sid,rc in zip(rows,ids,cylinders):
                payload=s['payload'];flags=0 if s.get('identified',True) else 64
                td.extend(bytes((rc,0,sid,2,flags,td0_crc(payload)&255))+struct.pack('<H',513)+b'\0'+payload)
                imd.extend(b'\1'+payload)
        td.extend(b'\xff');source=self.directory/'two-head.imd';source.write_bytes(imd);anchor=source.with_suffix('.td0');anchor.write_bytes(td)
        defs=self.directory/'sparse.diskdefs';defs.write_text('diskdef sparse\n seclen 512\n tracks 8\n sectrk 2\n blocksize 1024\n maxdir 16\n boottrk 1\n skew 1\n os 2.2\nend\n')
        self.result('catalogue',path=str(defs))
        opened=self.result('open',image=str(source),format='sparse',container='imd')
        self.assertEqual(opened['read_only_view']['linked_capture']['path'],str(anchor))
        target=self.directory/'intact.bin';self.result('export',session=opened['session'],name='00ONE.BIN',destination=str(target));self.assertEqual(target.read_bytes(),b'A'*512)
        anchor.write_bytes(b'changed source')
        self.assertEqual(self.request('export',session=opened['session'],name='00ONE.BIN',destination=str(self.directory/'refused'))['error'],'source_changed')
        anchor.write_bytes(td);altered=bytearray(imd);altered[-1]^=1;source.write_bytes(altered)
        self.assertFalse(self.request('open',image=str(source),format='sparse',container='imd')['ok'])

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

    def capture(self,ext,missing=None,conflict=None,duplicate=True,deleted=False,read_error=False):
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
                if ext=='imd':out.extend(bytes((1+(2 if deleted else 0)+(4 if read_error else 0),))+p)
                else:out.extend(bytes((c,0,s['id'],0,(4 if deleted else 0)|(2 if read_error else 0),td0_crc(p)&255))+struct.pack('<H',129)+b'\0'+p)
        if ext=='td0':out.extend(b'\xff')
        return bytes(out)

    def test_deleted_marks_preserve_readable_payload_but_crc_errors_do_not(self):
        self.prepare()
        for ext in ('td0','imd'):
            source=self.directory/('deleted.'+ext);data=self.capture(ext,duplicate=False,deleted=True);source.write_bytes(data)
            opened=self.result('open',image=str(source),format='ibm-3740',container=ext)
            for name,payload in self.expected.items():
                dest=self.directory/(ext+'-deleted-'+name);self.result('export',session=opened['session'],name=name,destination=str(dest));self.assertEqual(dest.read_bytes(),payload)
            boot=self.directory/(ext+'-deleted-boot');self.result('systems_export',session=opened['session'],path=str(boot));self.assertEqual(boot.read_bytes(),self.raw[:6656])
            self.assertEqual(source.read_bytes(),data)
            source.write_bytes(self.capture(ext,duplicate=False,deleted=True,read_error=True))
            self.assertFalse(self.request('open',image=str(source),format='ibm-3740',container=ext)['ok'])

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
