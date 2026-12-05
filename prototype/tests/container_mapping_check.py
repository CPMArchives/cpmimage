# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from container_mapping import MappingError, PhysicalMapping, Track, inspect_imd, derive_mapping, update_imd_payloads, side_order_candidates


class ContainerMappingCheck(unittest.TestCase):
    def test_complement_changes_payload_only_and_preserves_compressed_records(self):
        from container_mapping import strict_profile
        g=dict(tracks=1,sectors_per_track=1,sector_size=128,offset=0)
        p=dict(track_order=[[0,0]],default=dict(mode=5,size=128,sectors=[3]),complement_data=True)
        m=PhysicalMapping.from_profile(p,g);header=b'IMD explicit complement\r\nsource comment\x1a'
        original=header+bytes((5,0,0,1,0,3,2,0x5a));logical=bytes([0xa5])*128
        self.assertEqual(update_imd_payloads(original,m,logical),original)
        changed=update_imd_payloads(original,m,bytes([0x11])*128)
        self.assertEqual(changed,header+bytes((5,0,0,1,0,3,2,0xee)))
        self.assertEqual(m.interpret_payload(m.interpret_payload(bytes(range(256)))),bytes(range(256)))
        self.assertEqual(strict_profile(m),p)
        with self.assertRaises(MappingError):PhysicalMapping.from_profile(dict(p,complement_data=1),g)
    def test_qualified_ampro_inference_and_original_imd_structure(self):
        from imd_inspection import decode_imd
        geometry = dict(tracks=80, offset=0, sector_size=512, sectors_per_track=10,
                        libdsk_format='ampro400d', skew=0)
        scan = (17,22,18,23,19,24,20,25,21,26)
        header = b'IMD 1.18: 03/12/2026 10:00:00\r\nSynthetic Ampro\x1a'
        def capture(mode=5, omit=None, changed_ids=False, error=False):
            result = bytearray(header)
            for c in range(40):
                for h in (0,1):
                    if (c,h)==omit: continue
                    ids = tuple(x+1 for x in scan) if changed_ids and (c,h)==(0,1) else scan
                    result.extend(bytes((mode,c,h,10,2)) + bytes(ids))
                    result.extend(bytes((6 if error and (c,h)==(0,1) else 2,65))*10)
            return bytes(result)
        data = capture()
        mapping = dict(side_order_candidates(data, geometry))['alternating']
        self.assertEqual([(t.cylinder,t.head) for t in mapping.tracks],[(c,h) for c in range(40) for h in (0,1)])
        self.assertEqual(mapping.tracks[0].sectors,tuple(range(17,27)))
        self.assertEqual(len(side_order_candidates(capture(mode=4),dict(geometry,libdsk_format=''))),2)
        choices = dict(side_order_candidates(data, dict(geometry, libdsk_format='', skew=1)))
        self.assertEqual([t.head for t in choices['side_major'].tracks], [0]*40+[1]*40)
        raw = b'A'*409600
        self.assertEqual(update_imd_payloads(data,mapping,raw),data)
        changed = bytes(range(256))*2 + raw[512:]
        encoded = update_imd_payloads(data,mapping,changed)
        before,after = decode_imd(data),decode_imd(encoded)
        self.assertEqual(encoded[:len(header)],header)
        self.assertEqual([s['id'] for s in after['tracks'][0]['sectors']],list(scan))
        self.assertEqual(after['tracks'][0]['sectors'][0]['payload'],changed[:512])
        self.assertEqual(before['tracks'][1:],after['tracks'][1:])
        # A second save uses the latest template, retaining the first edit.
        self.assertEqual(update_imd_payloads(encoded,mapping,changed),encoded)
        with self.assertRaises(MappingError):update_imd_payloads(data,mapping,raw[:-1])
        for candidate,geo in [(capture(omit=(39,1)),geometry),
                              (capture(changed_ids=True),geometry),(capture(error=True),geometry),
                              (data,dict(geometry,offset=512)),(data,dict(geometry,tracks=40))]:
            with self.subTest(geometry=geo),self.assertRaises(MappingError):side_order_candidates(candidate,geo)

    def test_single_head_scan_interleave_uses_recorded_ids(self):
        geometry = dict(tracks=2, offset=0, sector_size=128, sectors_per_track=4)
        for base in (0, 1, 17):
            scan = (base, base+2, base+1, base+3)
            data = b'IMD test\x1a' + b''.join(
                bytes((4,c,0,4,0)) + bytes(scan) +
                b''.join(bytes((2,sid)) for sid in scan) for c in range(2))
            mapping = derive_mapping('imd', data, geometry)
            self.assertEqual(mapping.tracks[0].sectors, tuple(range(base,base+4)))
            raw = bytes(range(base,base+4))  # Distinct logical-sector payloads.
            payload = b''.join(bytes((sid,))*128 for c in range(2) for sid in raw)
            self.assertEqual(update_imd_payloads(data,mapping,payload),data)
            with self.assertRaises(MappingError):
                derive_mapping('imd',data,dict(geometry,tracks=3))
        # Contiguous IDs are required, even when scan interleave is accepted.
        malformed = data.replace(bytes(scan),bytes((17,19,18,21)))
        with self.assertRaises(MappingError):derive_mapping('imd',malformed,geometry)

    def test_two_physical_tracks_per_logical_track(self):
        geometry=dict(tracks=2,offset=0,sector_size=128,sectors_per_track=4)
        tracks=tuple(Track(c,h,5,128,(1,2)) for c in range(2) for h in (0,1))
        mapping=PhysicalMapping(tracks);mapping.verify(geometry)
        from container_mapping import strict_profile
        self.assertEqual(PhysicalMapping.from_profile(strict_profile(mapping),geometry),mapping)
        for bad in (tracks[:-1],tracks[:-1]+(Track(3,1,5,128,(1,2)),),
                    tracks[:-1]+(Track(1,1,5,128,(1,2,3,4)),)):
            with self.assertRaises(MappingError):PhysicalMapping(bad).verify(geometry)

    def test_inventory_preserves_physical_order_and_comment(self):
        tracks, comment = inspect_imd(b'IMD header\nComment\x1a'
                                      + bytes((5, 0, 0, 2, 0, 2, 1, 2, 65, 2, 66)))
        self.assertEqual(comment, b'Comment')
        self.assertEqual(tracks[0, 0].sectors, (2, 1))

    def test_duplicate_missing_and_truncated_imd_sectors(self):
        prefix = b'IMD header\x1a' + bytes((5, 0, 0, 2, 0))
        for tail, error in ((bytes((1, 1, 2, 65, 2, 66)), 'Repeated'),
                            (bytes((2, 1, 0, 2, 65)), 'Missing'),
                            (bytes((2, 1, 1, 0)), 'Truncated')):
            with self.subTest(error=error), self.assertRaisesRegex(MappingError, error):
                inspect_imd(prefix + tail)

    def test_profile_expands_track_specific_exception(self):
        geometry = dict(tracks=2, offset=0, sector_size=128, sectors_per_track=2)
        mapping = PhysicalMapping.from_profile({
            'track_order': [[0, 0], [0, 1]],
            'default': dict(mode=5, size=128, sectors=[2, 1]),
            'tracks': {'0/1': dict(mode=2, sectors=[8, 9])},
        }, geometry)
        self.assertEqual(mapping.tracks[1], Track(0, 1, 2, 128, (8, 9)))
        inventory = {(track.cylinder, track.head): track for track in mapping.tracks}
        mapping.verify_inventory(inventory)
        del inventory[0, 1]
        with self.assertRaisesRegex(MappingError, 'inventory'):
            mapping.verify_inventory(inventory)

    def test_noncontiguous_ids_require_profile(self):
        geometry = dict(tracks=1, offset=0, sector_size=128, sectors_per_track=2)
        data = b'IMD header\x1a' + bytes((5, 0, 0, 2, 0, 3, 1, 2, 65, 2, 66))
        with self.assertRaisesRegex(MappingError, 'explicit profile'):
            derive_mapping('imd', data, geometry)

    def test_mapping_checks_geometry_without_applying_skew(self):
        geometry = dict(tracks=2, offset=0, sector_size=128, sectors_per_track=2, skew=2)
        tracks = (Track(0, 1, 5, 128, (1, 2)), Track(0, 0, 2, 128, (9, 8)))
        PhysicalMapping(tracks).verify(geometry)
        with self.assertRaisesRegex(MappingError, 'track address'):
            PhysicalMapping((tracks[0], tracks[0])).verify(geometry)


if __name__ == '__main__':
    unittest.main()
