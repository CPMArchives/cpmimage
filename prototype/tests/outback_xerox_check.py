# SPDX-License-Identifier: GPL-3.0-or-later
"""Maslin Xerox 16/8. Test the historical traversal directly and on an address-normalized copy."""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

import catalogue_check
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from td02imd_cli import native
from teledisk_inspection import decode_inventory

# Local test interpretation based on 22DISK XER7. The 40-cylinder address
# projection below is image-specific. Do not install this as a machine default.
DEFINITION = """diskdef xerox-outback-test
 seclen 512
 tracks 80
 sectrk 9
 blocksize 2048
 maxdir 64
 boottrk 2
 skew 1
 os 2.2
end
"""
SOURCES = {
    '16-8cpm5': 'c0fd0b25e2d18bf011f8e4b8010dd9ae8c5fc6a5941529445e95eaed16f394d4',
    '16-8sys8': '8f7641b794be2f7e9966e3a7987a21a6398f91df98b6f062aaf6c63b73186188',
    '16-8dev5': '93bfcc1b7b0d7a3518c2d884da651b23c04bf685a4fc5bc955a9a8cde434a81a',
    '16-8dev8': '42fad9446dd8a23ace6a7da24a398c46bdc97a2e516e6dc0aa55a5b9e4b85772',
}
# Each file also has a live directory entry on the 8-inch system disk.
# Pin its directory byte offset, first allocation block and record length in
# bytes. These addresses are independent of the 5.25-inch CP/M mapping.
SYSTEM = {
    '00TERMINAL.BAX': (864, 95, 1024),
    '00XERBAK.BOS': (992, 127, 19712),
    '00XERMAIN.BOS': (928, 106, 12800),
    '00SUBMIT.CMD': (608, 53, 3968),
}
# Additional matching runs on the 8-inch development disk. Some directory
# entries there are deleted, so compare clean sectors without trusting names.
DEVELOPMENT = {
    '00TERMINAL.BAX': (9, 2560),
    '00XERBAK.BOS': (9, 4608),
    '00XERMAIN.BOS': (17, 512),
}


def outback_bytes(sectors):
    """Assemble the 80 core tracks independently of Workbench's mapping."""
    order = [(c, 0) for c in range(40)] + [(c, 1) for c in reversed(range(40))]
    return b''.join(sectors[c, h, sid] for c, h in order for sid in range(1, 10))


def core_image(inventory):
    return outback_bytes({(c, h, s['id']): inventory['records'][s['index']][1]
                          for (c, h), rows in inventory['tracks'].items() for s in rows})


@unittest.skipUnless(os.environ.get('CPMWB_XEROX_DIR'), 'External Xerox 16/8 captures not configured')
class XeroxOutbackCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **kwargs):
        response = self.request(op, **kwargs)
        self.assertTrue(response['ok'], response)
        return response['result']

    def inventory(self, stem):
        source = Path(os.environ['CPMWB_XEROX_DIR']) / (stem + '.td0')
        data = source.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), SOURCES[stem])
        copy = self.directory / source.name
        copy.write_bytes(data)
        output = copy.with_suffix('.inv')
        native(catalogue_check.HELPER, 'teledisk-inspect', copy, output)
        self.assertEqual(copy.read_bytes(), data)
        return decode_inventory(output.read_bytes())

    def read_reference(self, inventory, cylinder, offset, size):
        data = bytearray()
        while len(data) < offset + size:
            sectors = sorted(inventory['tracks'][cylinder, 0], key=lambda s: s['id'])
            self.assertEqual([s['id'] for s in sectors], list(range(1, 27)))
            self.assertTrue(all(not s['reasons'] and s['size'] == 256 for s in sectors))
            for sector in sectors:
                payload = inventory['records'][sector['index']][1]
                self.assertEqual(len(payload), 256)
                data.extend(payload)
            cylinder += 1
        return bytes(data[offset:offset + size])

    def system_file(self, inventory, name):
        offset, first, size = SYSTEM[name]
        entry = self.read_reference(inventory, 2, offset, 32)
        stem, ext = name[2:].split('.')
        self.assertEqual(entry[0], 0)
        self.assertEqual(bytes(b & 127 for b in entry[1:12]), f'{stem:<8}{ext}'.encode('ascii'))
        self.assertEqual((entry[12] * 128 + entry[15]) * 128, size)
        blocks = bytes(range(first, first + (size + 2047) // 2048))
        self.assertEqual(entry[16:], blocks.ljust(16, b'\x00'))
        # Consecutive 2 KiB blocks after two reserved tracks, 26 x 256 bytes.
        cylinder, offset = divmod(first * 2048, 26 * 256)
        return self.read_reference(inventory, 2 + cylinder, offset, size)

    def test_development_files_match_eight_inch_capture(self):
        system = self.inventory('16-8sys8')
        development = self.inventory('16-8dev8')
        expected = {}
        for name, (cylinder, offset) in DEVELOPMENT.items():
            data = self.system_file(system, name)
            self.assertEqual(data, self.read_reference(development, cylinder, offset, len(data)))
            expected[name] = data
        self.compare_orders('16-8dev5', 25, expected)

    def test_system_file_matches_eight_inch_capture(self):
        data = self.system_file(self.inventory('16-8sys8'), '00SUBMIT.CMD')
        self.compare_orders('16-8cpm5', 30, {'00SUBMIT.CMD': data})

    def check_files(self, opened, raw):
        # These two disks have one entry per file, with up to two 16 KiB extents.
        body = raw[9216:]
        files, used = {}, {0}
        for offset in range(0, 2048, 32):
            entry = body[offset:offset+32]
            if entry[0] == 0xe5:
                continue
            self.assertEqual(entry[0], 0)
            title = bytes(b & 127 for b in entry[1:12]).decode('ascii')
            name = '00' + title[:8].rstrip() + '.' + title[8:].rstrip()
            self.assertNotIn(name, files)
            self.assertIn(entry[12], (0, 1))
            length = (128 * entry[12] + entry[15]) * 128
            pointers = entry[16:].rstrip(b'\0')
            self.assertEqual(len(pointers), (length + 2047) // 2048)
            for block in pointers:
                self.assertNotIn(block, used)
                self.assertLess(block, 163)
                used.add(block)
            files[name] = b''.join(body[i*2048:(i+1)*2048] for i in pointers)[:length]
        self.assertEqual(opened['total_bytes'], 163 * 2048)
        self.assertEqual(opened['free_bytes'], (163 - len(used)) * 2048)
        self.check_exports(opened, files)
        return used, files

    def check_exports(self, opened, files):
        self.assertEqual({e['name'] for e in opened['entries']}, set(files))
        for i, (name, expected) in enumerate(files.items()):
            dest = self.directory / f"{opened['session']}-{i}.bin"
            self.result('export', session=opened['session'], name=name, destination=str(dest))
            self.assertEqual(dest.read_bytes(), expected, name)

    def check_fill(self, stem, kind, data, raw):
        from imd_inspection import decode_imd
        image = self.directory / f'{stem}-source.{kind}'
        image.write_bytes(data)
        target = self.directory / f'{stem}-saved.{kind}'
        args = dict(format='private-xer7', container=kind)
        opened = self.result('open', image=str(image), **args)
        used, files = self.check_files(opened, raw)
        token = opened['session']
        addition = self.directory / 'fill.bin'
        addition.write_bytes(hashlib.shake_256(b'XER7').digest(opened['free_bytes']))
        edit = dict(session=token, action='import', name='00FILL.BIN', path=str(addition), confirmed=True)
        self.result('edit', **edit)
        self.result('discard', session=token)
        self.assertEqual(image.read_bytes(), data)
        self.result('edit', **edit)
        extra = self.directory / 'overflow.bin'
        extra.write_bytes(b'X' * 128)
        self.assertEqual(self.request('edit', **dict(edit, name='00EXTRA.BIN', path=str(extra)))['error'],
                         'edit_failed')
        save = dict(session=token, destination=str(target), container=kind)
        plan = self.result('save_plan', **save)
        self.result('save', plan=plan, confirm_sidecar=True, **save)
        self.assertEqual(image.read_bytes(), data)
        saved = target.read_bytes()
        if kind == 'imd':
            before, after = decode_imd(data), decode_imd(saved)

            def headers(inv):
                return [(t['cylinder'], t['head'], t['mode'], t['cylinder_map'], t['head_map'],
                         [(s['cylinder'], s['head'], s['id'], s['size']) for s in t['sectors']])
                        for t in inv['tracks']]
            self.assertEqual(headers(before), headers(after))
            self.assertEqual(before['reasons'], after['reasons'])
            self.assertEqual(before['comment'], after['comment'])
            saved = outback_bytes({(t['cylinder'], t['head'], s['id']): s['payload']
                                    for t in after['tracks'] for s in t['sectors']})
        self.assertEqual(saved[:9216], raw[:9216])
        for slot in range(9216, 9216 + 2048, 32):
            if raw[slot] != 0xe5:
                self.assertEqual(saved[slot:slot+32], raw[slot:slot+32])
        end = 9216 + 163 * 2048
        self.assertEqual(saved[end:], raw[end:])
        for block in used - {0}:
            start = 9216 + block * 2048
            self.assertEqual(saved[start:start+2048], raw[start:start+2048])
        reopened = self.result('open', image=str(target), sidecar=True, **args)
        self.assertEqual(reopened['free_bytes'], 0)
        self.assertEqual(reopened['total_bytes'], 163 * 2048)
        self.check_exports(reopened, {**files, '00FILL.BIN': addition.read_bytes()})

    @unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE'), 'External 22DISK definitions')
    def test_xer7_with_original_recorded_heads(self):
        """Keep the observed F0/F2 maps in private 40-cylinder IMD projections."""
        from historical_collection_check import collection, index_blocks
        text = collection()
        entry, = [i for i in index_blocks(text) if i['kind'] == '22DISK' and i['name'] == 'XER7']
        block = ''.join(text.splitlines(keepends=True)[entry['line']-1:entry['end']])
        record = self.result('definition_import', text=block)['record']
        self.assertEqual(record['layout']['recorded_heads'], [240, 242])
        self.assertEqual(record['definition']['allocation_blocks'], 163)
        self.result('definition_save', record=dict(record, identifier='private-xer7'))
        reference = self.inventory('16-8sys8')
        for stem, count, names in [('16-8cpm5', 30, ['00SUBMIT.CMD']), ('16-8dev5', 25, DEVELOPMENT)]:
            with self.subTest(source=stem):
                original = self.inventory(stem)
                imd = bytearray(b'IMD 1.18: private physical label test\r\n\x1a')
                for (c, h), rows in sorted(original['tracks'].items()):
                    if c >= 40:
                        self.assertEqual([(s['id'], s['flags']) for s in rows], [(100, 64)])
                        continue
                    self.assertEqual(len(rows), 9)
                    imd.extend([5, c, h | 0xc0, 9, 2])
                    for key in ('id', 'id_cylinder', 'id_head'):
                        imd.extend(s[key] for s in rows)
                    for s in rows:
                        self.assertEqual((s['flags'], s['archive_checksum']), (0, 'Pass'))
                        imd.append(1)
                        imd.extend(original['records'][s['index']][1])
                image = self.directory / (stem + '.imd')
                image.write_bytes(imd)
                opened = self.result('open', image=str(image), format='private-xer7', container='imd', read_only=True)
                self.assertEqual(len(opened['entries']), count)
                for name in names:
                    dest = self.directory / (stem + name)
                    self.result('export', session=opened['session'], name=name, destination=str(dest))
                    self.assertEqual(dest.read_bytes(), self.system_file(reference, name))
                self.assertEqual(image.read_bytes(), imd)
                raw = core_image(original)
                for kind, data in [('raw', raw), ('imd', bytes(imd))]:
                    with self.subTest(container=kind):
                        self.check_fill(stem, kind, data, raw)

    def check_original(self, stem, count, expected, raw):
        path = self.directory / 'unlabelled.td0'
        path.write_bytes((self.directory / (stem + '.td0')).read_bytes())
        inspected = self.result('inspect', image=str(path))
        self.assertFalse(inspected['candidates'])
        self.assertNotIn('td0_inspection', inspected)
        row, = inspected['proposed']
        self.assertEqual(row['status'], 'hypothesis')
        self.assertEqual(row['geometry']['allocation_blocks'], 163)
        self.assertEqual(row['evaluation']['file_verification']['files'], count)
        args = dict(format=row['id'], container='td0', reading_hypothesis=row['reading_hypothesis'],
                    definition_sha256=row['definition_sha256'])
        opened = self.result('open', image=str(path), **args)
        self.assertEqual(len(opened['entries']), count)
        self.check_files(opened, raw)
        view = opened['read_only_view']
        self.assertEqual(view['order'], 'outback')
        self.assertEqual(view['head_labels'], {'0': 240, '1': 242})
        self.assertEqual((view['retained_source_bytes'], view['view_payload_bytes']), (370688, 368640))
        self.assertEqual([(t['cylinder'], t['head'], t['id']) for t in view['excluded_tracks']],
                         [(40, 0, 100), (40, 1, 100), (41, 0, 100), (41, 1, 100)])
        session = opened['session']
        for name, data in expected.items():
            out = self.directory / ('original-' + name)
            self.result('export', session=session, name=name, destination=str(out))
            self.assertEqual(out.read_bytes(), data)
        meta = self.result('source_metadata', session=session, track=[41, 1])
        self.assertEqual(meta['sectors'][0]['id'], 100)
        self.assertEqual(self.request('save_plan', session=session,
                                      destination=str(self.directory/'unsafe.raw'))['error'], 'read_only')
        self.assertEqual(self.request('edit', session=session, action='import',
                                      name='00TEST.BIN', path=str(out), confirmed=True)['error'], 'read_only')
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), SOURCES[stem])
        other = self.directory / (stem + '.td0')
        self.assertEqual(self.request('open', image=str(other), **args)['error'], 'stale_hypothesis')
        physical = self.result('inspect', image=str(path), inspection_only=True)['td0_inspection']
        self.assertEqual(physical['sector_count'], 724)

    def compare_orders(self, source, entries, expected):
        original = self.inventory(source)
        self.check_original(source, entries, expected, core_image(original))
        # Preserve scan order and physical addresses. Only the temporary IMD
        # normalizes recorded head IDs F0/F2 and excludes four no-ID observations.
        self.assertEqual(set(original['tracks']), {(c, h) for c in range(42) for h in (0, 1)})
        imd = bytearray(b'IMD 1.18: private Xerox 16/8 traversal test\r\n\x1a')
        for (c, h), sectors in sorted(original['tracks'].items()):
            if c >= 40:
                self.assertEqual([(s['id'], s['flags']) for s in sectors], [(100, 64)])
                continue
            ids = [s['id'] for s in sectors]
            self.assertEqual(sorted(ids), list(range(1, 10)))
            imd.extend([5, c, h, 9, 2, *ids])
            for s in sectors:
                self.assertEqual((s['id_cylinder'], s['id_head'], s['flags'], s['archive_checksum']),
                                 (c, 240 + 2*h, 0, 'Pass'))
                payload = original['records'][s['index']][1]
                self.assertEqual(len(payload), 512)
                imd.append(1)
                imd.extend(payload)

        defs = self.directory / 'diskdefs'
        defs.write_text(DEFINITION)
        self.result('catalogue', path=str(defs))
        unprofiled = self.directory / 'compare.imd'
        unprofiled.write_bytes(imd)
        token = self.result('investigate', image=str(unprofiled))['token']
        row, = self.result('investigation_page', token=token)['rows']
        comparison = self.result('investigation_compare_orders', token=token,
                                 comparison_id=row['comparison_id'])
        _, outout, outback = comparison['trials']
        self.assertEqual(len(outout['files']), entries)
        self.assertEqual(len(outback['files']), entries)
        for name, data in expected.items():
            self.assertIn(dict(name=name, reason='different_bytes'), comparison['differences'])
            digest = hashlib.sha256(data).hexdigest()
            self.assertEqual(outback['files'][name]['sha256'], digest)
            self.assertNotEqual(outout['files'][name]['sha256'], digest)
            reference = self.directory/'eight-inch reference.bin'
            reference.write_bytes(data)
            check = self.result('investigation_check_reference', token=token, comparison_id=row['comparison_id'],
                                target=name, reference=str(reference), include_summary=True)
            self.assertEqual([k for k, v in check['outcomes'].items() if v == 'match'], ['outback'])
            self.assertEqual(check['reference']['sha256'], digest)
            self.assertEqual(reference.read_bytes(), data)
        summary = check['reference_summary']
        self.assertEqual(summary['status'], 'matches')
        self.assertEqual(summary['matching_orders'], ['outback'])
        self.assertEqual(summary['target_count'], len(expected))
        self.assertEqual(summary['check_count'], len(expected))
        self.assertEqual(unprofiled.read_bytes(), imd)
        for reverse in (False, True):
            image = self.directory / ('outback.imd' if reverse else 'outout.imd')
            image.write_bytes(imd)
            head1 = range(39, -1, -1) if reverse else range(40)
            profile = dict(track_order=[[c, 0] for c in range(40)] + [[c, 1] for c in head1],
                           default=dict(mode=5, size=512, sectors=list(range(1, 10))))
            image.with_suffix('.imd.mapping.json').write_text(json.dumps(profile))
            opened = self.result('open', image=str(image), format='xerox-outback-test', container='imd')
            self.assertEqual(len(opened['entries']), entries)
            for name, data in expected.items():
                target = self.directory / (image.stem + name)
                self.result('export', session=opened['session'], name=name, destination=str(target))
                actual = target.read_bytes()
                self.assertEqual(len(actual), len(data))
                self.assertEqual(actual == data, reverse, name)
            self.assertEqual(image.read_bytes(), imd)


if __name__ == '__main__':
    unittest.main(verbosity=2)
