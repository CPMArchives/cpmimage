# SPDX-License-Identifier: GPL-3.0-or-later
import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from physical_comparison import compare, inventory
from teledisk_inspection_check import fixture
from dmk_inspection_check import image, track, record


def jv3(descriptors, payload):
    return bytes.fromhex(descriptors).ljust(8703, b'\xff') + b'\0' + payload


def dmk(payload, **options):
    return image(track((0x8080, record([0,0,1,0], payload, **options))), protected=True)


def imd(ids=(1,2), fills=(65,66), mode=5, codes=None):
    output=b'IMD 1.18: synthetic physical comparison\r\n\x1a'+bytes((mode,0,0,len(ids),0))+bytes(ids)
    for index,fill in enumerate(fills):
        code=(codes or [2]*len(ids))[index]
        output+=bytes((code,))
        if code: output+=bytes((fill,)) if not code%2 else bytes((fill,))*128
    return output


class PhysicalComparisonCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request

    def result(self,op,**fields):
        reply=self.request(op,**fields);self.assertTrue(reply['ok'],reply);return reply['result']

    def run_comparison(self,left,right,extensions=('IMD','IMD')):
        self.left=self.directory/('left.'+extensions[0]);self.right=self.directory/('right.'+extensions[1])
        self.left.write_bytes(left);self.right.write_bytes(right)
        info=self.result('physical_compare',left=str(self.left),right=str(self.right))
        page=self.result('physical_compare_page',token=info['token'])
        return info,page['rows']

    def test_dmk_crc_mark_and_payload_evidence(self):
        data = b'A'*128
        for other, status, reason in (
                (dmk(data), 'equal', ''),
                (dmk(data, bad_id=True), 'ambiguous', 'ID CRC mismatch'),
                (dmk(data, bad_data=True), 'different', 'Data CRC differs'),
                (dmk(data, mark=0xf9), 'different', 'Data mark differs'),
                (dmk(b'B'*128), 'different', 'Payload bytes differ')):
            with self.subTest(status=status, reason=reason):
                info, rows = self.run_comparison(dmk(data), other, ('DMK','dmk'))
                self.assertEqual(rows[1]['status'], status)
                self.assertIn(reason, ' '.join(rows[1]['findings']))
                self.assertTrue(info['sources'][0]['summary']['write_protected'])
                self.assertIsNone(rows[0]['metadata'][0]['rate_kbps'])

    def test_bad_pointer_and_duplicate_descriptors_are_never_joined(self):
        raw = record([0,0,1,0], b'A'*128)
        left = image(track((1,b''),(0x8080,raw),(0x8200,raw)))
        right = jv3('000181 000181', b'A'*128 + b'B'*128)
        info, rows = self.run_comparison(left, right, ('dmk','JV3'))
        self.assertEqual(rows[1]['id'], [None]*3)
        self.assertEqual(rows[1]['status'], 'ambiguous')
        self.assertEqual(rows[2]['observation_counts'], [2,2])
        self.assertEqual(rows[2]['status'], 'ambiguous')
        self.assertEqual(rows[2]['observations'][0][1]['dmk']['track_offset'], 512)
        self.assertEqual(rows[2]['observations'][1][1]['jv3']['descriptor_offset'], 3)
        for side, order in enumerate(('track_offset','descriptor')):
            source = self.result('physical_compare_inspector', token=info['token'], side=side, row=2)
            self.assertEqual(source['source']['sector_order'], order)
            self.assertIn(('dmk_summary','jv3_summary')[side], source)
        sector = self.result('physical_compare_sector', token=info['token'], side=1, row=2, observation=1)
        self.assertEqual(base64.b64decode(sector['data']), b'B'*128)

    def test_partial_jv3_bytes_export_and_source_invalidation(self):
        left = dmk(b'A'*128)
        right = jv3('000181', b'XYZ')
        info, rows = self.run_comparison(left, right, ('dmk','jv3'))
        self.assertEqual(rows[1]['status'], 'unavailable')
        self.assertNotIn('payload_equal', rows[1])
        self.assertIsNone(rows[1]['observations'][1][0]['sha256'])
        args = dict(token=info['token'], side=1)
        for item in (self.result('physical_compare_sector', row=1, **args),
                     self.result('physical_compare_inspector', track_index=0, sector_index=0, **args)):
            self.assertFalse(item['available'])
            self.assertTrue(item['partial'])
            self.assertEqual(base64.b64decode(item['data']), b'XYZ')
        target = self.directory/'record.json'
        self.result('physical_compare_report',token=info['token'], destination=str(target))
        exported = json.loads(target.read_bytes())
        self.assertEqual(exported['results'][1]['observations'][1][0]['jv3']['stored_bytes'], 3)
        self.assertEqual(exported['sources'][0]['sha256'], hashlib.sha256(left).hexdigest())
        self.assertEqual((self.left.read_bytes(), self.right.read_bytes()), (left, right))
        self.right.write_bytes(right[:-1] + b'!')
        for op in ('physical_compare_sector', 'physical_compare_inspector'):
            self.assertEqual(self.request(op, row=1, **args)['error'], 'source_changed')

    def test_jv3_marks_and_encoding_are_compared_per_record(self):
        payload = b'A'*256
        left = jv3('000121 000281', payload)
        right = jv3('000141 000201', payload)
        _, rows = self.run_comparison(left, right, ('jv3','jv3'))
        self.assertEqual(rows[0]['metadata'][0]['encoding'], 'Mixed')
        self.assertIn('Data mark differs.', rows[1]['findings'])
        self.assertIn('Sector encoding differs.', rows[2]['findings'])
        _, rows = self.run_comparison(left, jv3('000281 000121', payload), ('jv3','jv3'))
        self.assertIn('JV3 descriptor order differs.', rows[0]['findings'])
        self.assertEqual([r['status'] for r in rows[1:]], ['equal','equal'])
        _, rows = self.run_comparison(left, imd(fills=(65,65)), ('jv3','imd'))
        self.assertIn('Sector encoding differs.', rows[1]['findings'])
        self.assertNotIn('Sector encoding differs.', rows[2]['findings'])

    def test_cross_container_bytes_and_unknown_recording_order(self):
        a = b'A'*128
        pairs = [('dmk', dmk(a)), ('jv3', jv3('000181', a)),
                 ('imd', imd(ids=(1,),fills=(65,))), ('td0', fixture([(1,0,a,0)]))]
        for i, (kind, data) in enumerate(pairs[:2]):
            for other, capture in pairs[i+1:]:
                with self.subTest(left=kind, right=other):
                    _, rows = self.run_comparison(data, capture, (kind,other))
                    self.assertEqual(rows[1]['status'], 'metadata_unavailable')
                    self.assertTrue(rows[1]['payload_equal'])
                    self.assertIn('The recorded payload bytes match.', rows[1]['findings'])
                    self.assertEqual([group[0]['sha256'] for group in rows[1]['observations']],
                                     [hashlib.sha256(a).hexdigest()]*2)
                    if 'jv3' in (kind, other):
                        self.assertIn('cannot establish physical sector order', ' '.join(rows[0]['findings']))

    def test_explicit_extensions_required_and_unreadable_headers_refused(self):
        valid = dmk(b'A'*128)
        self.left = self.directory/'valid.DMK'
        self.left.write_bytes(valid)
        for suffix, data in [('dsk', valid), ('jv3', b'short'), ('dmk', valid[:12]+b'fake'+valid[16:])]:
            self.right = self.directory/('bad.'+suffix)
            self.right.write_bytes(data)
            self.assertFalse(self.request('physical_compare',left=str(self.left),right=str(self.right))['ok'])
            self.assertEqual(self.right.read_bytes(), data)

    def test_equal_payload_different_compression_and_reordered_records(self):
        info,rows=self.run_comparison(imd(),imd(codes=[1,1]))
        self.assertEqual(info['counts'],{'equal':3})
        info,rows=self.run_comparison(imd(),imd(ids=(2,1),fills=(66,65)))
        self.assertIn('Recorded sector order differs.',rows[0]['findings'])
        self.assertTrue(all(row['status']=='equal' for row in rows[1:]))

    def test_changed_bytes_missing_payload_absent_record_and_modes(self):
        _,rows=self.run_comparison(imd(),imd(fills=(88,66),mode=2,codes=[2,0]))
        self.assertIn('encoding: differs.',rows[0]['findings'])
        self.assertIn('Payload bytes differ.',rows[1]['findings'])
        self.assertEqual(rows[2]['status'],'unavailable')
        _,rows=self.run_comparison(imd(),imd(ids=(1,),fills=(65,)))
        self.assertEqual(rows[-1]['status'],'absent')
        self.assertIsNone(rows[-1]['observations'][1][0] if rows[-1]['observations'][1] else None)

    def test_difference_filter_retains_original_record_indexes(self):
        info,_=self.run_comparison(imd(),imd(fills=(65,90)))
        page=self.result('physical_compare_page',token=info['token'],differences_only=True)
        self.assertEqual(page['total'],1)
        self.assertEqual(page['rows'][0]['index'],2)
        observed=self.result('physical_compare_sector',token=info['token'],row=2,side=1)
        import base64
        self.assertEqual(base64.b64decode(observed['data']),b'Z'*128)

    def test_duplicates_never_guessed_and_bytes_are_bounded(self):
        info,rows=self.run_comparison(imd(ids=(1,1),fills=(65,66)),imd(ids=(1,),fills=(65,)))
        self.assertEqual(rows[1]['status'],'ambiguous')
        self.assertEqual(rows[1]['observation_counts'],[2,1])
        sector=self.result('physical_compare_sector',token=info['token'],row=1,side=0,observation=1)
        import base64
        self.assertEqual(base64.b64decode(sector['data']),b'B'*128)
        repeated=imd()+imd()[imd().index(b'\x1a')+1:]
        _,rows=self.run_comparison(repeated,imd())
        self.assertEqual(rows[0]['status'],'ambiguous')
        self.assertEqual(rows[0]['track_counts'],[2,1])

    def test_td0_capture_errors_remain_evidence_not_archive_corruption(self):
        source=fixture([(1,2,b'A'*128,0),(2,0x20,b'',0),(3,0x40,b'C'*128,0)])
        info,rows=self.run_comparison(source,source)
        self.assertEqual(info['sources'][0]['container'],'td0')
        self.assertEqual(rows[0]['metadata'][0]['encoding'],'MFM')
        self.assertEqual(rows[0]['metadata'][0]['rate_kbps'],250)
        self.assertEqual(rows[1]['observations'][0][0]['archive_checksum'],'Pass')
        self.assertTrue(rows[1]['observations'][0][0]['crc_error'])
        self.assertEqual(rows[2]['status'],'unavailable')
        self.assertEqual(rows[3]['status'],'ambiguous')

    def test_cross_container_missing_metadata_is_not_a_byte_difference(self):
        source=fixture([(1,2,b'A'*128,0)])
        info,rows=self.run_comparison(source,imd(ids=(1,),fills=(65,),mode=3,codes=[6]))
        sector=rows[1]
        self.assertEqual(sector['status'],'metadata_unavailable')
        self.assertEqual(sector['observations'][0][0]['sha256'],sector['observations'][1][0]['sha256'])
        self.assertNotIn('Payload bytes differ.',sector['findings'])
        _,rows=self.run_comparison(fixture([(1,1,b'A'*128,0)]),imd(ids=(1,),fills=(65,)))
        self.assertEqual(rows[1]['status'],'ambiguous')

    def test_full_inspectors_follow_each_source_and_preserve_record_identity(self):
        import base64
        first=imd();tail=bytearray(imd(fills=(67,68)).split(b'\x1a',1)[1]);tail[1]=1
        left=first+tail;right=first+tail[:-1]+b'Z'
        info,rows=self.run_comparison(left,right)
        target=next(i for i,r in enumerate(rows) if r['kind']=='sector' and r['address']==[1,0] and r['id']==[1,0,2])
        def inspect(side,**fields):return self.result('physical_compare_inspector',token=info['token'],side=side,**fields)
        a=inspect(0,row=target);b=inspect(1,row=target)
        self.assertEqual(len(a['tracks']),2);self.assertEqual(a['focus']['track_index'],1)
        self.assertEqual(b['focus']['id'],[1,0,2]);self.assertEqual(a['source']['sha256'],hashlib.sha256(left).hexdigest())
        self.assertEqual(b['source']['sha256'],hashlib.sha256(right).hexdigest())
        self.assertEqual(inspect(0,track_index=1,track=[1,0])['sectors'][1]['recorded_id'],[1,0,2])
        self.assertEqual(base64.b64decode(inspect(1,track_index=1,sector_index=1)['data']),b'Z'*128)
        self.assertEqual(base64.b64decode(inspect(0,track_index=1,sector_index=1)['data']),b'D'*128)
        for fields in (dict(side=True),dict(side=2),dict(side=0,track_index=-1),dict(side=0,track_index=1,track=[0,0]),dict(side=0,track_index=0,sector_index=99)):
            self.assertFalse(self.request('physical_compare_inspector',token=info['token'],**fields)['ok'])
        self.assertEqual(self.left.read_bytes(),left);self.assertEqual(self.right.read_bytes(),right)
        self.left.write_bytes(left+b'changed')
        self.assertEqual(self.request('physical_compare_inspector',token=info['token'],side=0)['error'],'source_changed')

    def test_inspector_ambiguity_missing_tracks_and_unavailable_payload(self):
        import base64
        duplicate=imd(ids=(1,1),fills=(65,66))
        info,rows=self.run_comparison(duplicate,duplicate)
        focus=self.result('physical_compare_inspector',token=info['token'],side=0,row=1)
        self.assertEqual(focus['focus']['id'],[0,0,1])
        records=self.result('physical_compare_inspector',token=info['token'],side=0,track_index=0)['sectors']
        self.assertEqual([r['id'] for r in records],[1,1])
        second=self.result('physical_compare_inspector',token=info['token'],side=0,track_index=0,sector_index=1)
        self.assertEqual(base64.b64decode(second['data']),b'B'*128)
        repeated=imd()+imd().split(b'\x1a',1)[1]
        info,rows=self.run_comparison(repeated,imd())
        focus=self.result('physical_compare_inspector',token=info['token'],side=0,row=0)['focus']
        self.assertEqual(focus['track_index'],-1);self.assertIn('explicitly',focus['note'])
        other=bytearray(imd().split(b'\x1a',1)[1]);other[1]=1
        info,rows=self.run_comparison(imd()+other,imd())
        target=next(i for i,r in enumerate(rows) if r['address']==[1,0])
        missing=self.result('physical_compare_inspector',token=info['token'],side=1,row=target)
        self.assertEqual(missing['focus']['track_index'],-1);self.assertEqual(len(missing['tracks']),1)
        info,rows=self.run_comparison(imd(ids=(1,),fills=(0,),codes=[0]),imd())
        empty=self.result('physical_compare_inspector',token=info['token'],side=0,track_index=0,sector_index=0)
        self.assertFalse(empty['available']);self.assertEqual(empty['data'],'')
        old=info['token'];self.run_comparison(imd(),imd())
        self.assertEqual(self.request('physical_compare_inspector',token=old,side=0)['error'],'stale_comparison')
        info,rows=self.run_comparison(fixture([(1,2,b'A'*128,0)]),imd(ids=(1,),fills=(65,)))
        td0=self.result('physical_compare_inspector',token=info['token'],side=0,track_index=0)
        self.assertEqual(td0['source']['container'],'td0');self.assertEqual(td0['sectors'][0]['size'],128)

    def test_report_protects_inputs_aliases_and_stale_sources(self):
        info,rows=self.run_comparison(imd(),imd(fills=(65,90)))
        before=self.left.read_bytes(),self.right.read_bytes()
        target=self.directory/'evidence.json'
        for fmt in ('json', 'txt'):
            with self.subTest(fmt=fmt):
                path = target.with_suffix('.'+fmt)
                result = self.result('physical_compare_report', token=info['token'],
                                     destination=str(path), format=fmt)
                self.assertEqual(result['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
                if fmt == 'txt':
                    self.assertTrue(path.read_text(encoding='utf-8').startswith('BetterW/B —'))
        report=json.loads(target.read_text(encoding='utf-8'));self.assertEqual(len(report['results']),3)
        self.assertEqual(report['sources'][0]['sha256'],hashlib.sha256(before[0]).hexdigest())
        self.assertIn('Unsaved working-image changes',report['coverage'])
        rejected=self.request('physical_compare_report',token=info['token'],destination=str(self.left))
        self.assertFalse(rejected['ok'])
        alias=self.directory/'alias'
        import os
        os.link(self.right,alias)
        self.assertFalse(self.request('physical_compare_report',token=info['token'],destination=str(alias))['ok'])
        self.assertEqual((self.left.read_bytes(),self.right.read_bytes()),before)
        self.left.write_bytes(imd(fills=(88,88)))
        self.assertFalse(self.request('physical_compare_report',token=info['token'],destination=str(target))['ok'])
        self.assertFalse(self.request('physical_compare_page',token='stale')['ok'])

    def test_independent_imdcmp_agrees_with_qualified_cases(self):
        import os,subprocess
        executable=os.environ.get('CPMWB_IMDCMP')
        if not executable:self.skipTest('Set CPMWB_IMDCMP for independent ImageDisk comparison')
        for right,expected in ((imd(codes=[1,1]),0),(imd(fills=(65,90)),1),(imd(mode=2),1)):
            self.run_comparison(imd(),right)
            result=subprocess.run([executable,'-C',str(self.left),str(self.right)],capture_output=True)
            self.assertEqual(result.returncode,expected,result.stdout+result.stderr)

    def test_malformed_inputs_and_bad_pages_fail_without_writes(self):
        info,_=self.run_comparison(imd(),imd())
        self.assertFalse(self.request('physical_compare_page',token=info['token'],start=-1)['ok'])
        self.assertFalse(self.request('physical_compare_sector',token=info['token'],row=1,side=7)['ok'])
        self.right.write_bytes(imd()[:-1]);before=self.right.read_bytes()
        self.assertFalse(self.request('physical_compare',left=str(self.left),right=str(self.right))['ok'])
        self.assertEqual(self.right.read_bytes(),before)
        self.assertFalse(self.request('physical_compare_page',token=info['token'])['ok'])


if __name__=='__main__': unittest.main()
