# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from imd_inspection import decode_imd, export_head, description, export_complete_double_sided, ImdError
from container_mapping import inspect_imd, MappingError


def mixed_image():
    out = bytearray(b'IMD 1.18: 02/12/2026 10:00:00\r\nSynthetic mixed layout\x1a')
    for cylinder in range(40):
        out += bytes((2, cylinder, 0, 10, 1)) + bytes(range(1, 11)) + bytes((2, 0xe5)) * 10
        out += bytes((5, cylinder, 0x81, 9, 2)) + bytes((1, 6, 2, 7, 3, 8, 4, 9, 5))
        out += bytes([cylinder * 2]) * 9 + bytes((2, 0xe5)) * 9
    return bytes(out)


class ImdInspectionCheck(unittest.TestCase):
    def test_mixed_geometry_and_recorded_addresses_are_preserved(self):
        decoded = decode_imd(mixed_image())
        self.assertEqual(len(decoded['tracks']), 80)
        self.assertEqual(decoded['sector_count'], 760)
        self.assertEqual(decoded['tracks'][3]['sectors'][0]['cylinder'], 2)
        self.assertEqual(decoded['tracks'][3]['cylinder'], 1)
        self.assertEqual([s['id'] for s in decoded['tracks'][1]['sectors']], [1,6,2,7,3,8,4,9,5])
        self.assertEqual([h['head'] for h in description(decoded)['exportable_heads']], [0])
        self.assertEqual(export_head(decoded, 0), b'\xe5' * 102400)
        with self.assertRaises(ImdError): export_head(decoded, 1)
        with self.assertRaises(MappingError): inspect_imd(mixed_image())

    def test_identity_cylinder_and_head_maps_remain_compatible(self):
        data = b'IMD 1.18: 02/12/2026 10:00:00\x1a' + bytes((5, 0, 0xc0, 1, 0, 1, 0, 0, 2, 0xe5))
        tracks, _ = inspect_imd(data)
        self.assertEqual(tracks[0, 0].sectors, (1,))
        self.assertEqual(export_head(decode_imd(data), 0), b'\xe5' * 128)

    def test_missing_error_deleted_and_duplicate_records_cannot_be_exported(self):
        header = b'IMD 1.18: 02/12/2026 10:00:00\x1a'
        for code in (0, 3, 4, 5, 6, 7, 8):
            with self.subTest(code=code):
                payload = b'' if code == 0 else b'\xe5' * (128 if code % 2 else 1)
                decoded = decode_imd(header + bytes((5,0,0,1,0,1,code)) + payload)
                self.assertEqual(decoded['tracks'][0]['sectors'][0]['payload'], b'' if code == 0 else b'\xe5' * 128)
                with self.assertRaises(ImdError): export_head(decoded, 0)
        data = header + bytes((5,0,0,2,0,1,1,2,0xe5,2,0xe5))
        with self.assertRaises(ImdError): export_head(decode_imd(data), 0)

    def test_complete_conversion_never_selects_only_one_side(self):
        with self.assertRaises(ImdError): export_complete_double_sided(decode_imd(mixed_image()))
        header = b'IMD 1.18: 02/12/2026 10:00:00\r\n\x1a'
        complete = header + bytes((5,0,0,1,0,1,2,65)) + bytes((5,0,1,1,0,1,2,66))
        payload, geometry = export_complete_double_sided(decode_imd(complete))
        self.assertEqual(payload, b'A'*128+b'B'*128)
        self.assertEqual(geometry['tracks'], 2)
        for broken in (complete[:-8], complete+complete[len(header):], complete[:-1],
                       header+bytes((5,0,0,1,0,1,2,65))+bytes((5,0,1,1,0,1,4,66))):
            with self.assertRaises(ImdError): export_complete_double_sided(decode_imd(broken))

    def test_truncation_invalid_status_and_size_are_rejected(self):
        valid = mixed_image()
        for data in (valid[:12], valid[:-1], valid[:valid.index(b'\x1a')+1] + bytes((6,0,0,1,0,1,2,0xe5))):
            with self.assertRaises(ImdError): decode_imd(data)
        with self.assertRaises(ImdError): export_head(decode_imd(valid), True)

    @unittest.skipUnless(os.environ.get('CPMWB_INTGR'), 'external INTGR archive')
    def test_real_intgr_matches_independent_imdu_extraction(self):
        data = Path(os.environ['CPMWB_INTGR']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), 'd354b1fb6ccb9c257af2db035320da7de318a5a69bcb3a0d80a7f64ca9585076')
        decoded = decode_imd(data)
        self.assertEqual((len(decoded['tracks']), decoded['sector_count']), (80,760))
        self.assertEqual(hashlib.sha256(export_head(decoded,0)).hexdigest(), '836996b461175a0c9a0e3670d04dd075e118d498df0a1e40f50939871ac26920')


class ImdBrokerCheck(unittest.TestCase):
    def setUp(self):
        import catalogue_check
        self.client = catalogue_check.CatalogueCheck()
        self.client.setUp()
        self.addCleanup(self.client.doCleanups)
        self.addCleanup(self.client.tearDown)
        self.request = self.client.request
        self.path = self.client.directory / 'mixed.imd'
        self.path.write_bytes(mixed_image())
        opened = self.request('open', image=str(self.client.image), format='ibm-3740', container='raw')
        self.assertTrue(opened['ok'], opened)
        self.session = opened['result']['session']
        self.unsaved = self.client.directory / 'unsaved.bin'
        self.unsaved.write_bytes(b'unsaved work')
        edited = self.request('edit', session=self.session, action='import', name='00UNSAVED.BIN', path=str(self.unsaved), confirmed=True)
        self.assertTrue(edited['ok'], edited)
        reply = self.request('inspect', image=str(self.path), container='imd')
        self.assertTrue(reply['ok'], reply)
        self.token = reply['result']['imd_inspection']['token']

    def test_inspect_export_and_existing_session(self):
        track = self.request('imd_inspection_track', inspection=self.token, track=3)
        self.assertEqual(track['result']['sectors'][0]['cylinder'], 2)
        self.assertNotIn('payload', track['result']['sectors'][0])
        self.assertEqual(self.request('imd_inspection_track', inspection=self.token, track=True)['error'], 'unknown_track')
        self.assertEqual(self.request('imd_inspection_sector', inspection=self.token, track=0, sector=99)['error'], 'unknown_sector')
        self.assertEqual(self.request('imd_inspection_track', inspection='old', track=0)['error'], 'stale_inspection')
        output = self.client.directory / 'head.raw'
        result = self.request('imd_prepare_view', inspection=self.token, head=0, destination=str(output))
        self.assertTrue(result['ok'], result)
        self.assertEqual(output.read_bytes(), b'\xe5' * 102400)
        self.assertFalse(self.request('imd_prepare_view', inspection=self.token, head=1, destination=str(output)+'bad')['ok'])
        self.assertFalse(self.request('imd_prepare_view', inspection=self.token, head=0, destination=str(output))['ok'])
        self.assertEqual(self.request('imd_prepare_view', inspection=self.token, head=0, destination=str(self.path))['error'], 'invalid_destination')
        retained = self.request('export', session=self.session, name='00BINARY.BIN', destination=str(self.client.directory/'retained.bin'))
        self.assertTrue(retained['ok'], retained)
        retained = self.request('export', session=self.session, name='00UNSAVED.BIN', destination=str(self.client.directory/'unsaved-export.bin'))
        self.assertTrue(retained['ok'], retained)
        self.assertTrue((self.client.directory/'unsaved-export.bin').read_bytes().startswith(b'unsaved work'))
        self.assertEqual(self.path.read_bytes(), mixed_image())
        self.path.write_bytes(self.path.read_bytes()+b'changed')
        self.assertEqual(self.request('imd_prepare_view', inspection=self.token, head=0, destination=str(output)+'new')['error'], 'source_changed')

    def test_detection_checks_filesystems_on_every_readable_head(self):
        # Two eligible physical sides; only the second contains a filesystem.
        import catalogue_check
        catalogue = self.client.directory / 'probe.diskdefs'
        catalogue.write_text(catalogue_check.CUSTOM)
        self.assertTrue(self.request('catalogue', path=str(catalogue))['ok'])
        payload = self.client.image.read_bytes()
        header = b'IMD 1.18: Synthetic filesystem detection\x1a'
        data = bytearray(header)
        for c in range(77):
            for head in (0, 1):
                data += bytes((2, c, head, 26, 0)) + bytes(range(1, 27))
                for sector in range(26):
                    chunk = payload[(c*26+sector)*128:(c*26+sector+1)*128] if head else b'\xe5'*128
                    data += bytes((1,)) + chunk
        self.path.write_bytes(data)
        inspected = self.request('inspect', image=str(self.path), container='imd', inspection_only=True)
        token = inspected['result']['imd_inspection']['token']
        result = self.request('imd_detect_filesystems', inspection=token)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['result']['filesystems'], [dict(head=1, format='custom-3740', files=3)])
        # Extra irregular capture tracks do not prevent a complete bounded view.
        extra = bytes((2,77,1,1,0,3,2,0xe5))
        self.path.write_bytes(data + extra)
        inspected = self.request('inspect', image=str(self.path), container='imd', inspection_only=True)
        token = inspected['result']['imd_inspection']['token']
        self.assertEqual(len(inspected['result']['imd_inspection']['tracks']),155)
        result = self.request('imd_detect_filesystems', inspection=token)
        self.assertEqual(result['result']['filesystems'], [dict(head=1,format='custom-3740',files=3)])
        destination = self.client.directory/'bounded.raw'
        self.assertTrue(self.request('imd_prepare_view', inspection=token, head=1, format='custom-3740', destination=str(destination))['ok'])
        self.assertEqual(destination.read_bytes(),payload)
        self.assertEqual(self.path.read_bytes(),data+extra)
        self.assertFalse(self.request('imd_prepare_view', inspection=token, head=1, format='unverified', destination=str(destination)+'bad')['ok'])
        # An uncertain record inside the filesystem cannot be discarded.
        damaged = bytearray(data)
        first_second_head = len(header) + 5 + 26 + 26*129
        damaged[first_second_head+5+26] = 5
        self.path.write_bytes(damaged)
        inspected = self.request('inspect', image=str(self.path), container='imd', inspection_only=True)
        result = self.request('imd_detect_filesystems', inspection=inspected['result']['imd_inspection']['token'])
        self.assertEqual(result['result']['filesystems'],[])
        # Identical populated filesystems are real ambiguity, never silently discarded.
        decoded = decode_imd(data)
        for track in decoded['tracks']:
            if track['head'] == 0:
                c = track['cylinder']
                for sector in track['sectors']:
                    start = (c*26+sector['id']-1)*128
                    sector['payload'] = payload[start:start+128]
        both = bytearray(header)
        for track in decoded['tracks']:
            both += bytes((2,track['cylinder'],track['head'],26,0))+bytes(range(1,27))
            for sector in track['sectors']: both += bytes((1,))+sector['payload']
        self.path.write_bytes(both)
        inspected = self.request('inspect', image=str(self.path), container='imd', inspection_only=True)
        result = self.request('imd_detect_filesystems', inspection=inspected['result']['imd_inspection']['token'])
        self.assertEqual([f['head'] for f in result['result']['filesystems']], [0,1])
        self.assertEqual(self.request('imd_detect_filesystems', inspection='stale')['error'], 'stale_inspection')
        self.assertTrue(self.request('export', session=self.session, name='00UNSAVED.BIN', destination=str(self.client.directory/'retained.bin'))['ok'])

    def test_complete_double_sided_conversion_preserves_spanning_file(self):
        import catalogue_check
        definition = catalogue_check.CUSTOM.replace('custom-3740','complete-double').replace('tracks 77','tracks 78')
        catalogue = self.client.directory/'complete.diskdefs'
        catalogue.write_text(definition)
        self.assertTrue(self.request('catalogue', path=str(catalogue))['ok'])
        raw = self.client.directory/'complete.raw'
        raw.write_bytes(self.client.image.read_bytes()+b'\xe5'*(26*128))
        opened = self.request('open', image=str(raw), format='complete-double', container='raw')
        self.assertTrue(opened['ok'], opened)
        session = opened['result']['session']
        big = self.client.directory/'spanning.bin'
        pattern = b''.join(i.to_bytes(4,'little')*32 for i in range(512))
        big.write_bytes(pattern)
        edited = self.request('edit', session=session, action='import', name='00SPANNING.BIN', path=str(big), confirmed=True)
        self.assertTrue(edited['ok'], edited)
        saved = self.client.directory/'saved.raw'
        options = dict(session=session, destination=str(saved), container='raw')
        plan = self.request('save_plan', **options)
        self.assertTrue(plan['ok'], plan)
        result = self.request('save', plan=plan['result'], confirm_sidecar=True, **options)
        self.assertTrue(result['ok'], result)
        contents = saved.read_bytes()
        archive = bytearray(b'IMD 1.18: 02/12/2026 10:00:00\r\nFull two-sided filesystem\x1a')
        offset = 0
        for cylinder in range(39):
            for head in (0,1):
                archive += bytes((5,cylinder,head,26,0)) + bytes(range(1,27))
                for sector in range(26):
                    archive += b'\x01' + contents[offset:offset+128]
                    offset += 128
        self.assertEqual(offset,len(contents))
        source = self.client.directory/'complete.imd'
        source.write_bytes(archive)
        inspected = self.request('inspect', image=str(source), container='imd', inspection_only=True)
        token = inspected['result']['imd_inspection']['token']
        planned = self.request('imd_conversion_plan', inspection=token)
        self.assertTrue(planned['ok'], planned)
        plan = planned['result']; self.assertTrue(plan['available'], plan)
        self.assertEqual(plan['heads'],2)
        destination = self.client.directory/'converted.raw'
        options = dict(inspection=token, plan=plan['plan'], destination=str(destination))
        self.assertEqual(self.request('imd_convert', **options)['error'],'confirmation_required')
        converted = self.request('imd_convert', approved=True, **options)
        self.assertTrue(converted['ok'],converted)
        self.assertEqual(destination.read_bytes(),contents)
        self.assertFalse(self.request('imd_convert',approved=True,**options)['ok'])
        self.assertEqual(source.read_bytes(),archive)
        opened = self.request('open', image=str(destination),format='complete-double',container='raw')
        self.assertTrue(opened['ok'],opened)
        session = opened['result']['session']
        extracted = self.client.directory/'spanning-export.bin'
        self.assertTrue(self.request('export',session=session,name='00SPANNING.BIN',destination=str(extracted))['ok'])
        self.assertEqual(extracted.read_bytes(),pattern)
        self.assertTrue(self.request('edit',session=session,action='rename',name='00SPANNING.BIN',target='00RENAMED.BIN',confirmed=True)['ok'])
        # The same definition must not be allowed to browse only half the image.
        half = self.client.directory/'one-side.raw'
        half.write_bytes(export_head(decode_imd(bytes(archive)),0))
        rejected = self.request('open',image=str(half),format='complete-double',container='raw',read_only=True)
        self.assertFalse(rejected['ok'],rejected)

    @unittest.skipUnless(os.environ.get('CPMWB_INTGR'), 'external INTGR archive')
    def test_real_intgr_export_open_and_extract(self):
        reply = self.request('inspect', image=os.environ['CPMWB_INTGR'], container='imd')
        token = reply['result']['imd_inspection']['token']
        conversion = self.request('imd_conversion_plan', inspection=token)
        self.assertTrue(conversion['ok'], conversion)
        self.assertFalse(conversion['result']['available'])
        self.assertIn('different layouts', conversion['result']['reason'])
        output = self.client.directory/'INTGR-head0.raw'
        result = self.request('imd_prepare_view', inspection=token, head=0, destination=str(output))
        self.assertTrue(result['ok'], result)
        opened = self.request('open', image=str(output), format='osb1sssd', container='raw')
        self.assertTrue(opened['ok'], opened)
        target = self.client.directory/'INTGR.COM'
        exported = self.request('export', session=opened['result']['session'], name='00INTGR.COM', destination=str(target))
        self.assertTrue(exported['ok'], exported)
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), '0523d26dc64aa443354111af301d3c7ccd7043d5c9d109e19c56cc47675faabc')
        opened = self.request('open', image=str(output), format='osb1sssd', container='raw', read_only=True)
        session = opened['result']['session']
        for op, values in (('edit', dict(action='delete', name='00INTGR.COM', confirmed=True)),
                           ('save_plan', dict(destination=str(self.client.directory/'forbidden.raw'))),
                           ('systems_import', dict(path=str(target))),
                           ('imd_comment', dict(comment='changed'))):
            self.assertEqual(self.request(op, session=session, **values)['error'], 'read_only')
        target.unlink()
        self.assertTrue(self.request('export', session=session, name='00INTGR.COM', destination=str(target))['ok'])
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), '0523d26dc64aa443354111af301d3c7ccd7043d5c9d109e19c56cc47675faabc')


if __name__ == '__main__': unittest.main()
