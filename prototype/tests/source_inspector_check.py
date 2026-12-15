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


def numbered_capture(container, pattern, cylinders, ids, shift):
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
                payload = bytes([c, h, sid, label]) * (32 << shift)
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
