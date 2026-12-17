# SPDX-License-Identifier: GPL-3.0-or-later
"""Original source bytes remain distinct from private working-image edits."""
import base64
import hashlib
import json
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check


def numbered_capture(container, pattern, cylinders, ids, shift, *, sector_bytes=None):
    """Store side 1 first, in descending cylinder order, irrespective of labels."""
    from teledisk_check import td0_crc
    if container == 'imd':
        result = bytearray(b'IMD 1.18: synthetic numbering\r\n\x1a')
    else:
        result = bytearray(b'TD' + bytes([0, 0, 21, 0, 1, 0, 0, 2]))
        result.extend(td0_crc(result).to_bytes(2, 'little'))
    for h in (1, 0):
        for c in reversed(range(cylinders)):
            label = c + h*cylinders if pattern == 'COLUMBIA' else 2*c + h
            if container == 'imd':
                result.extend([5, c, 0x80 | h, len(ids), shift])
                result.extend(ids)
                result.extend([label]*len(ids))
            else:
                track = bytes([len(ids), c, h])
                result.extend(track + bytes([td0_crc(track) & 255]))
            for sid in ids:
                payload = (sector_bytes(c, h, sid) if sector_bytes else
                           bytes([c, h, sid, label]) * (32 << shift))
                if container == 'imd':
                    result.append(1)
                else:
                    result.extend([label, h, sid, shift, 0, td0_crc(payload) & 255])
                    result.extend((len(payload)+1).to_bytes(2, 'little') + b'\0')
                result.extend(payload)
    if container == 'td0':
        result.extend(b'\xff\0\0\0')
    return bytes(result)


class SourceInspectorCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**fields):
        value=self.request(op,**fields);self.assertTrue(value['ok'],value);return value['result']

    def jv3_source(self, data):
        source = self.directory / 'observations.JV3'
        source.write_bytes(data)
        return dict(image=str(source), source_sha256=hashlib.sha256(data).hexdigest())

    def test_jv3_protected_duplicate_and_partial_bytes(self):
        header = bytes.fromhex('028121 009111 0281a9 028201').ljust(8703, b'\xff') + b'\0'
        data = header + b'A'*128 + b'B'*128 + b'xyz'
        fields = self.jv3_source(data)
        inspected = self.result('inspect', image=fields['image'])
        self.assertEqual(inspected['candidates'], [])
        self.assertIn('write-protected', inspected['jv3_inspection']['reason'])
        self.assertEqual(inspected['source_sha256'], fields['source_sha256'])
        self.assertEqual(self.request('open', image=fields['image'], format='ibm-3740',
                                      container='jv3')['error'], 'physical_mapping')
        summary = self.result('capture_inspector', **fields)
        self.assertTrue(summary['jv3_summary']['write_protected'])
        self.assertEqual(summary['source']['sector_order'], 'descriptor')
        self.assertEqual([(t['cylinder'], t['head'], t['map_states']) for t in summary['tracks']],
                         [(2, 0, [1, 3, 3]), (0, 1, [1])])
        self.assertNotIn('mixed_density', summary)
        self.assertNotIn('recorded_numbering', summary)
        rows = self.result('capture_inspector', track_index=0, **fields)['sectors']
        self.assertEqual([r['id'] for r in rows], [129, 129, 130])
        self.assertEqual([r['density'] for r in rows], ['FM', 'MFM', 'FM'])
        for row in rows[:2]:
            self.assertIn('Duplicate', row['status'])
        for i, expected in enumerate([b'A'*128, b'xyz', b'']):
            sector = self.result('capture_inspector', track_index=0, sector_index=i, **fields)
            self.assertEqual(base64.b64decode(sector['data']), expected)
            self.assertEqual(sector['available'], i == 0)
            self.assertEqual(sector['partial'], i == 1)
            self.assertEqual(sector['jv3']['descriptor_offset'], [0, 6, 9][i])
            self.assertTrue(sector['read_only'])
        self.assertEqual(Path(fields['image']).read_bytes(), data)
        Path(fields['image']).write_bytes(data + b'!')
        self.assertEqual(self.request('capture_inspector', **fields)['error'], 'source_changed')

    def test_jv3_marks_sizes_and_offsets(self):
        # All four mark codes in each density, including the two reserved MFM values.
        flags = [0x00, 0x21, 0x42, 0x63, 0x88, 0xa0, 0xc0, 0xe4]
        header = b''.join(bytes([7, i, f]) for i, f in enumerate(flags)).ljust(8704, b'\xff')
        sizes = [256, 128, 1024, 512, 256, 256, 256, 256]
        payloads = [bytes([i])*size for i, size in enumerate(sizes)]
        fields = self.jv3_source(header + b''.join(payloads))
        summary = self.result('capture_inspector', **fields)
        self.assertFalse(summary['jv3_summary']['write_protected'])
        self.assertEqual(summary['tracks'][0]['map_states'], [1, 1, 1, 4, 2, 4, 1, 1])
        for i, mark in enumerate([0xfb, 0xfa, 0xf9, 0xf8, 0xfb, 0xf8, None, None]):
            sector = self.result('capture_inspector', track_index=0, sector_index=i, **fields)
            self.assertEqual(sector['jv3']['data_mark'], mark)
            self.assertEqual(sector['jv3']['flags'], flags[i])
            self.assertEqual(sector['jv3']['data_offset'], 8704 + sum(sizes[:i]))
            self.assertEqual(base64.b64decode(sector['data']), payloads[i])
            if mark is None:
                self.assertIn('Invalid MFM data mark', sector['findings'])
        self.assertIn('Non-IBM', ' '.join(sector['findings']))

    def test_jv3_free_storage_second_header_and_bounds(self):
        first = bytes.fromhex('fffffc fffffd fffffe ffffff 010201').ljust(8704, b'\xff')
        free_bytes = 512 + 1024 + 128 + 256
        prefix = first + b'F'*free_bytes + b'X'*128 + b'Z'*(2896*256)
        second = bytes.fromhex('010201').ljust(8704, b'\xff')
        fields = self.jv3_source(prefix + second + b'Y'*128)
        summary = self.result('capture_inspector', **fields)['jv3_summary']
        self.assertEqual(summary['findings'], [])
        self.assertEqual(summary['blocks'][0]['stored_free_bytes'], free_bytes + 2896*256)
        self.assertEqual(summary['blocks'][1]['header_offset'], len(prefix))
        self.assertEqual(summary['blocks'][1]['stored_free_bytes'], 0)
        for i, payload in enumerate([b'X'*128, b'Y'*128]):
            sector = self.result('capture_inspector', track_index=0, sector_index=i, **fields)
            self.assertEqual(sector['jv3']['block'], i+1)
            self.assertIn('Duplicate sector ID', sector['findings'])
            self.assertEqual(base64.b64decode(sector['data']), payload)
        for data, note, count in [
                (first[:-1], 'Truncated JV3 header 1', 0),
                (first + b'F', 'Truncated free slot', 1),
                (prefix + second[:-1], 'Truncated JV3 header 2', 1),
                (prefix + prefix + first, 'after two JV3 blocks', 1),
                (bytes.fromhex('010201 ffff00 010301').ljust(8704, b'\xff') + b'X'*128, 'Invalid free', 1)]:
            result = self.result('capture_inspector', **self.jv3_source(data))
            self.assertIn(note, ' '.join(result['jv3_summary']['findings']))
            self.assertEqual(len(result['tracks']), count)

    def test_recorded_numbering_preserves_storage_scan_and_physical_addresses(self):
        # Source dimensions from COLA, COLB and ARC2. The bytes are synthetic.
        for pattern, cylinders, ids, shift in (
                ('COLUMBIA', 40, range(1, 11), 2),
                ('COLUMBIA', 80, range(1, 11), 2),
                ('EVEN-ODD', 80, [1, 4, 2, 5, 3], 3)):
            for container in ('imd', 'td0'):
                with self.subTest(pattern=pattern, cylinders=cylinders, container=container):
                    data = numbered_capture(container, pattern, cylinders, ids, shift)
                    source = self.directory / ('anonymous.' + container)
                    source.write_bytes(data)
                    fields = dict(image=str(source), source_sha256=hashlib.sha256(data).hexdigest())
                    summary = self.result('capture_inspector', **fields)
                    numbering = summary['recorded_numbering']
                    self.assertEqual(numbering['pattern'], pattern)
                    self.assertEqual(numbering['observed_cylinders'], cylinders)
                    self.assertEqual(numbering['sector_headers'], 2*cylinders*len(ids))
                    self.assertNotIn('session', summary)
                    # Physical 1/1 is at index N-2 even when the cylinder label differs.
                    index = cylinders - 2
                    fields.update(track_index=index, track=[1, 1])
                    rows = self.result('capture_inspector', **fields)['sectors']
                    label = cylinders + 1 if pattern == 'COLUMBIA' else 3
                    self.assertEqual([r['recorded_id'] for r in rows], [[label, 1, sid] for sid in ids])
                    sample = self.result('capture_inspector', sector_index=1, **fields)
                    self.assertEqual(sample['address'], [1, 1])
                    self.assertEqual(sample['id'], [label, 1, ids[1]])
                    self.assertEqual(base64.b64decode(sample['data']), bytes([1, 1, ids[1], label]) * (32 << shift))
                    self.assertEqual(source.read_bytes(), data)

    def test_numbering_requires_consistent_capture_evidence(self):
        from copy import deepcopy
        from physical_comparison import inventory, recorded_numbering
        for pattern in ('COLUMBIA', 'EVEN-ODD'):
            tracks = inventory(numbered_capture('imd', pattern, 4, [2, 1], 0), 'imd', self.directory, None)
            self.assertEqual(recorded_numbering(tracks)['pattern'], pattern)
            for broken in (tracks[1:], tracks[2:], tracks[:4], tracks[1:] + [tracks[1]], tracks[3:4]+tracks[-1:]):
                self.assertIsNone(recorded_numbering(broken))
            for change in (dict(ambiguous_track=True), dict(encoding='FM'), dict(sectors=[]),
                           dict(sectors=tracks[0]['sectors'][:1]), dict(findings=['bad track'])):
                self.assertIsNone(recorded_numbering([dict(tracks[0], **change)] + tracks[1:]))
            for change in (dict(id=[7, 1, 1]), dict(id=[7, 0, 2]), dict(id=[6, 1, 2]),
                           dict(available=False), dict(crc_error=True), dict(deleted=True),
                           dict(missing_id=True), dict(duplicate_copy=True), dict(payload=b''),
                           dict(archive_checksum='Mismatch'), dict(td0_flags=128)):
                broken = deepcopy(tracks)
                broken[0]['sectors'][0].update(change)
                self.assertIsNone(recorded_numbering(broken), change)
            for track in tracks:
                for sector in track['sectors']:
                    sector['id'][:2] = track['address']
            self.assertIsNone(recorded_numbering(tracks))

    def test_numbered_comparison_follows_physical_positions_in_all_orders(self):
        from outback_check import DEFINITION
        defs = self.directory/'diskdefs'
        defs.write_text(DEFINITION.replace('boottrk 2', 'boottrk 0'))
        self.result('catalogue', path=str(defs))
        # Keep the directory common to all three trials. A six-block file
        # spans both sides and contains a distinct marker for every sector.
        directory = bytearray(b'\xe5'*1024)
        entry = bytearray(32)
        entry[1:12] = b'CROSS   BIN'
        entry[15] = 48
        entry[16:22] = bytes(range(1, 7))
        directory[:32] = entry
        def sector(c, h, sid):
            if (c, h) == (0, 0):
                return directory[(sid-1)*128:sid*128]
            return bytes([10*c + 40*h + sid])*128

        # Independent physical track markers, in file order from block 1.
        expected = {}
        for name, markers in [('alternating', [40,10,50,20,60,30]),
                              ('side_major', [10,20,30,40,50,60]),
                              ('outback', [10,20,30,70,60,50])]:
            content = b''.join(bytes([m+i])*128 for m in markers for i in range(1,9))
            expected[name] = dict(bytes=6144, sha256=hashlib.sha256(content).hexdigest())
        for pattern in ('COLUMBIA', 'EVEN-ODD'):
            for kind in ('imd', 'td0'):
                with self.subTest(pattern=pattern, kind=kind):
                    data = numbered_capture(kind, pattern, 4, [1,5,2,6,3,7,4,8], 0, sector_bytes=sector)
                    source = self.directory/('cross.'+kind)
                    source.write_bytes(data)
                    info = self.result('investigate', image=str(source))
                    self.assertEqual(info['candidate_count'], 0)
                    token = info['token']
                    row, = self.result('investigation_page', token=token, view='rejected')['rows']
                    self.assertEqual(row['recorded_numbering'], pattern)
                    key = row['comparison_id']
                    if pattern == 'EVEN-ODD':
                        refused = self.request('investigation_compare_orders', token=token,
                                               comparison_id=key, complement_data=True)
                        self.assertEqual(refused['error'], 'invalid_request')
                    result = self.result('investigation_compare_orders', token=token, comparison_id=key)
                    self.assertEqual(result['track_basis'], 'physical_cylinder_head')
                    self.assertEqual(result['recorded_numbering'], pattern)
                    self.assertFalse(result['complement_data'])
                    self.assertEqual({t['order']: t['files']['00CROSS.BIN'] for t in result['trials']}, expected)
                    report = self.directory/(pattern+kind+'.json')
                    self.result('investigation_report', token=token, destination=str(report))
                    saved = json.loads(report.read_bytes())
                    self.assertEqual(saved['side_order_comparisons'][key], result)
                    self.assertEqual(saved['rejected'], [row])
                    self.assertIsNone(saved['selected_hypothesis'])
                    self.assertFalse(saved['candidates'])
                    self.assertEqual(source.read_bytes(), data)
                    self.assertFalse(list(self.directory.glob('*.mapping.json')))
                    self.assertFalse(list(self.directory.glob('*.cpmformat.json')))

    def test_columbia_complement_is_explicit_and_keeps_both_readings(self):
        # COLA and COLB dimensions only. No assumption about their DSM limits.
        # After two boot tracks, a 4 KiB file starts four sectors before
        # the side boundary in either side-major order.
        for cylinders, block_size, entries, blocks in (
                (40, 2048, 64, [94, 95]), (80, 4096, 256, [97])):
            known = dict(tracks=2*cylinders, sectors_per_track=10, sector_size=512,
                         block_size=block_size, directory_entries=entries, boot_sectors=20, skew=1)
            entry = bytearray(32)
            entry[1:12] = b'CROSS   BIN'
            entry[15] = 32
            entry[16:16+len(blocks)] = bytes(blocks)

            def sector(c, h, sid):
                data = b'\xe5'*512
                if (c, h, sid) == (2, 0, 1):
                    data = entry + data[32:]
                elif h == 0 and c == cylinders-1 and sid >= 7:
                    data = bytes([sid])*512
                elif h == 1 and c in (0, cylinders-1) and sid <= 4:
                    data = bytes([sid + (10 if c == 0 else 20)])*512
                return bytes(b ^ 255 for b in data)

            for kind in ('imd', 'td0'):
                with self.subTest(cylinders=cylinders, kind=kind):
                    image = numbered_capture(kind, 'COLUMBIA', cylinders, range(10,0,-1), 2, sector_bytes=sector)
                    source = self.directory/('anonymous.'+kind)
                    source.write_bytes(image)
                    token = self.result('investigate', image=str(source), known=known)['token']
                    rows = self.result('investigation_page', token=token, view='rejected')['rows']
                    row, = [r for r in rows if r['id'].startswith('hypothesis-') and 'comparison_id' in r]
                    key = row['comparison_id']
                    args = dict(token=token, comparison_id=key)
                    for bad in (1, 'true', None):
                        self.assertEqual(self.request('investigation_compare_orders', **args,
                                                      complement_data=bad)['error'], 'invalid_request')
                    plain = self.result('investigation_compare_orders', **args)
                    self.assertFalse(plain['complement_data'])
                    self.assertFalse(any(t.get('files') for t in plain['trials']))
                    result = self.result('investigation_compare_orders', **args, complement_data=True)
                    self.assertTrue(result['complement_data'])
                    alt, out, back = result['trials']
                    self.assertEqual(alt['status'], 'empty')
                    for trial, tail in ((out, [11,12,13,14]), (back, [21,22,23,24])):
                        data = b''.join(bytes([i])*512 for i in [7,8,9,10] + tail)
                        self.assertEqual(trial['files']['00CROSS.BIN'],
                                         dict(bytes=4096, sha256=hashlib.sha256(data).hexdigest()))
                    reference = self.directory/'cross.bin'
                    reference.write_bytes(data)
                    check = dict(**args, reference=str(reference), target='00CROSS.BIN')
                    self.assertEqual(self.request('investigation_check_reference', **check)['error'], 'invalid_request')
                    record = self.result('investigation_check_reference', **check, complement_data=True)
                    self.assertEqual(record['outcomes'], dict(alternating='absent', side_major='different', outback='match'))
                    result['reference_checks'] = [record]
                    result['reference_summary'] = dict(status='matches', check_count=1, target_count=1,
                        matching_orders=['outback'], unresolved_orders=[], conflicting_targets=[])
                    report = self.directory/f'comparison-{cylinders}-{kind}.json'
                    self.result('investigation_report', token=token, destination=str(report))
                    saved = json.loads(report.read_bytes())
                    self.assertEqual(saved['side_order_comparisons'][key], plain)
                    self.assertEqual(saved['complemented_side_order_comparisons'][key], result)
                    self.assertIn(row, saved['rejected'])
                    self.assertIsNone(saved['selected_hypothesis'])
                    self.assertEqual(source.read_bytes(), image)
                    self.assertFalse(list(self.directory.glob('*.mapping.json')))
                    self.assertFalse(list(self.directory.glob('*.cpmformat.json')))

    def test_columbia_report_shares_limit_across_payload_modes(self):
        from outback_check import DEFINITION
        defs = self.directory/'diskdefs'
        defs.write_text(''.join(DEFINITION.replace('outback-fixture', f'trial-{i}') for i in range(9)))
        self.result('catalogue', path=str(defs))
        source = self.directory/'numbered.imd'
        source.write_bytes(numbered_capture('imd', 'COLUMBIA', 4, range(1,9), 0,
                                            sector_bytes=lambda *_: b'\xe5'*128))
        token = self.result('investigate', image=str(source))['token']
        rows = self.result('investigation_page', token=token, view='rejected')['rows']
        keys = [row['comparison_id'] for row in rows]
        self.assertEqual(len(set(keys)), 9)
        for key in keys[:8]:
            for mode in (False, True):
                self.result('investigation_compare_orders', token=token, comparison_id=key, complement_data=mode)
        for mode in (False, True):
            refused = self.request('investigation_compare_orders', token=token,
                                   comparison_id=keys[8], complement_data=mode)
            self.assertEqual(refused['error'], 'verification_limit')
        self.result('investigation_compare_orders', token=token, comparison_id=keys[0], complement_data=True)

    def test_numbered_comparison_requires_exact_shape_and_no_explicit_mapping(self):
        from outback_check import DEFINITION
        defs = self.directory/'diskdefs'
        grouped = DEFINITION.replace('tracks 8', 'tracks 4').replace('sectrk 8', 'sectrk 16')
        offset = DEFINITION.replace(' skew 1', ' offset 128\n skew 1')
        defs.write_text(grouped.replace('outback-fixture', 'a-group') +
                        offset.replace('outback-fixture', 'b-offset') + DEFINITION)
        self.result('catalogue', path=str(defs))
        source = self.directory/'numbered.imd'
        data = numbered_capture('imd', 'COLUMBIA', 4, range(1,9), 0)
        source.write_bytes(data)
        def investigate(**known):
            token = self.result('investigate', image=str(source), known=known)['token']
            return token, [r for r in self.result('investigation_page', token=token, view='rejected')['rows']
                           if 'comparison_id' in r]
        self.assertFalse(investigate(tracks=7)[1])
        for suffix in ('.mapping.json', '.cpmformat.json'):
            token, rows = investigate()
            self.assertEqual([r['id'] for r in rows], ['outback-fixture'])
            sidecar = source.with_name(source.name+suffix)
            sidecar.write_text('{}')
            result = self.request('investigation_compare_orders', token=token, comparison_id=rows[0]['comparison_id'])
            self.assertEqual(result['error'], 'physical_mapping')
            self.assertFalse(investigate()[1])
            sidecar.unlink()
        damaged = bytearray(data)
        damaged[data.index(b'\x1a')+1+5+8] ^= 1
        source.write_bytes(damaged)
        self.assertFalse(investigate()[1])
        source = self.directory/'damaged.td0'
        damaged = bytearray(numbered_capture('td0', 'EVEN-ODD', 4, range(1,9), 0))
        damaged[12+4+5] ^= 1  # Payload checksum on a sector with a differing cylinder ID.
        source.write_bytes(damaged)
        self.assertFalse(investigate()[1])

    def test_even_odd_arc2_shape_uses_definition_skew_across_heads(self):
        # Supply the ARC2 dimensions as a hypothesis. The research definition
        # itself remains unavailable in the executable catalogue.
        known = dict(tracks=160, sectors_per_track=5, sector_size=1024, block_size=2048,
                     directory_entries=320, boot_sectors=10, skew=3)

        def sector(c, h, sid):
            # Two boot tracks. Block 17 starts at logical sector 44.
            # The 1,4,2,5,3 translation puts it at 4/0/3 and 4/1/1 in ALT,
            # clear of both side-major directory tracks (2/0 and 3/0).
            if (c, h, sid) == (1, 0, 1):
                entry = bytearray(32)
                entry[1:12] = b'ACROSS  BIN'
                entry[15:18] = bytes([16,17,0])
                return entry + b'\xe5'*992
            if (c, h, sid) == (4, 0, 3):
                return b'A'*1024
            if (c, h, sid) == (4, 1, 1):
                return b'B'*1024
            return b'\xe5'*1024

        source = self.directory/'anonymous.imd'
        data = numbered_capture('imd', 'EVEN-ODD', 80, [5,4,3,2,1], 3, sector_bytes=sector)
        source.write_bytes(data)
        info = self.result('investigate', image=str(source), known=known)
        token = info['token']
        rows = self.result('investigation_page', token=token, view='rejected')['rows']
        row, = [r for r in rows if r['id'].startswith('hypothesis-') and 'comparison_id' in r]
        result = self.result('investigation_compare_orders', token=token, comparison_id=row['comparison_id'])
        alt, out, back = result['trials']
        expected = hashlib.sha256(b'A'*1024 + b'B'*1024).hexdigest()
        self.assertEqual(alt['files']['00ACROSS.BIN'], dict(bytes=2048, sha256=expected))
        self.assertEqual([out['status'], back['status']], ['empty', 'empty'])
        self.assertEqual(source.read_bytes(), data)

    def test_investigation_exports_numbering_as_observation_only(self):
        source = self.directory/'observed.imd'
        data = numbered_capture('imd', 'EVEN-ODD', 4, [2, 1], 0)
        source.write_bytes(data)
        info = self.result('investigate', image=str(source), known={'tracks': 8})
        observed = info['observations']
        self.assertEqual(observed['recorded_numbering']['pattern'], 'EVEN-ODD')
        self.assertNotIn('layout_hypothesis_constraints', observed)
        target = self.directory/'observations.json'
        result = self.result('investigation_report', token=info['token'], destination=str(target))
        self.assertEqual(result['sha256'], hashlib.sha256(target.read_bytes()).hexdigest())
        report = json.loads(target.read_text(encoding='utf-8'))
        self.assertEqual(report['observations']['recorded_numbering'], observed['recorded_numbering'])
        self.assertEqual(report['observations']['tracks'][0]['address'], [3, 1])
        self.assertEqual(report['observations']['tracks'][0]['recorded_address'], [7, 1])
        self.assertEqual(report['observations']['tracks'][0]['sector_ids'], [[7, 1, 2], [7, 1, 1]])
        self.assertEqual(report['known_parameters'], {'tracks': 8})
        self.assertIsNone(report['selected_hypothesis'])
        self.assertEqual(source.read_bytes(), data)

    def test_raw_original_payload_survives_working_edits_and_checks_fingerprint(self):
        original=self.image.read_bytes();session=self.result('open',image=str(self.image),format='ibm-3740',container='raw')['session']
        fields=dict(session=session,include_raw=True,track=[0,0],track_index=0,sector_index=1)
        def read():return base64.b64decode(self.result('source_metadata',**fields)['data'])
        self.assertEqual(read(),original[128:256])
        replacement=self.directory/'boot.bin';replacement.write_bytes(b'Z'*(52*128))
        self.result('systems_import',session=session,path=str(replacement),confirmed=True)
        self.assertEqual(read(),original[128:256]);self.assertEqual(self.image.read_bytes(),original)
        self.image.write_bytes(b'Z'+original[1:]);self.assertEqual(self.request('source_metadata',**fields)['error'],'source_changed')
    def test_imd_original_inventory_and_scan_identity(self):
        raw=self.image.read_bytes();encoded=bytearray(b'IMD 1.18: original source test\r\n\x1a')
        for track in range(77):
            encoded.extend(bytes([5,track,0,26,0])+bytes(range(1,27)))
            for slot in range(26):
                data=raw[(track*26+slot)*128:(track*26+slot+1)*128]
                encoded.extend(bytes([1])+data)
        source=self.directory/'source.imd';source.write_bytes(encoded)
        session=self.result('open',image=str(source),format='ibm-3740',container='imd')['session']
        summary=self.result('source_metadata',session=session);self.assertEqual(len(summary['tracks']),77)
        self.assertEqual(len(summary['tracks'][0]['map_states']),26)
        rows=self.result('source_metadata',session=session,track=[0,0])['sectors'];self.assertEqual(rows[1]['recorded_id'],[0,0,2])
        result=self.result('source_metadata',session=session,track=[0,0],track_index=0,sector_index=1)
        self.assertTrue(result['available']);self.assertEqual(base64.b64decode(result['data']),raw[128:256])
        self.assertEqual(source.read_bytes(),bytes(encoded))
    def test_capture_inspector_keeps_duplicate_missing_and_error_records(self):
        source=self.directory/'uncertain.imd'
        data=b'IMD 1.18: uncertain records\r\n\x1a'+bytes([5,0,0,3,0,1,1,2,2,65,6,66,0])
        source.write_bytes(data)
        fields=dict(image=str(source),source_sha256=hashlib.sha256(data).hexdigest())
        summary=self.result('capture_inspector',**fields)
        self.assertEqual(summary['tracks'][0]['map_states'],[1,2,3])
        rows=self.result('capture_inspector',track_index=0,**fields)['sectors']
        self.assertEqual([row['id'] for row in rows],[1,1,2])
        second=self.result('capture_inspector',track_index=0,sector_index=1,**fields)
        self.assertEqual(base64.b64decode(second['data']),b'B'*128)
        self.assertTrue(second['findings'])
        missing=self.result('capture_inspector',track_index=0,sector_index=2,**fields)
        self.assertFalse(missing['available']);self.assertEqual(missing['data'],'')
        source.write_bytes(data+b'X');self.assertEqual(self.request('capture_inspector',**fields)['error'],'source_changed')
if __name__=='__main__':unittest.main()
