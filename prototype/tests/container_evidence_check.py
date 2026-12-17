# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise RAW and IMD file operations with independent controls and injected faults."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue_check

ROOT = catalogue_check.ROOT
sys.path.insert(0, str(ROOT / 'experiments/process-comparison'))
from adapters import FORMATS

FIXTURES = ROOT / 'fixtures'


def controls():
    """Use fixed geometry independent of the Workbench catalogue and IMD reader."""
    for item in json.loads((FIXTURES / 'final-track-manifest.json').read_bytes()):
        if item['trimmed']:
            continue
        size, tracks, sectors, block, entries, boot, slots = FORMATS[item['format']]
        heads = 2 if tracks == 160 else 1
        mode = {128: 0, 256: 5, 512: 3 if tracks == 77 else 5}[size]
        yield dict(item, sector_size=size, cylinders=tracks // heads, heads=heads, mode=mode,
                   base=1, slots=slots, block_size=block, boot_tracks=boot,
                   directory_blocks=entries * 32 // block)
    yield from json.loads((FIXTURES / 'container-controls.json').read_bytes())


CONTROLS = list(controls())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def block_offsets(item, number):
    size, slots = item['sector_size'], item['slots']
    count = item['block_size'] // size
    for i in range(number * count, (number + 1) * count):
        track, logical = divmod(i, len(slots))
        yield ((item['boot_tracks'] + track) * len(slots) + slots[logical]) * size


def fixture_bytes(item, *, unused_tail=False):
    """Place LAST.BIN at the far end unless testing an unused tail."""
    if 'sha256' in item:
        data = (FIXTURES / item['file']).read_bytes()
        if digest(data) != item['sha256']:
            raise ValueError(item['file'])
        return data
    size, block = item['sector_size'], item['block_size']
    track_bytes = size * len(item['slots'])
    start = item['boot_tracks'] * track_bytes
    data = bytearray(b'\xe5') * (item['cylinders'] * item['heads'] * track_bytes)
    last = item['directory_blocks'] + 1 if unused_tail else (len(data) - start) // block - 1
    entry = bytearray(32)
    entry[1:12] = b'LAST    BIN'
    entry[15] = block // 128
    entry[16:18] = last.to_bytes(2, 'little')
    data[start:start + 32] = entry
    payload = bytes((i * 17 + i // 128 * 31 + 93) % 256 for i in range(block))
    for i, offset in enumerate(block_offsets(item, last)):
        data[offset:offset + size] = payload[i * size:(i + 1) * size]
    return bytes(data)


def image_bytes(raw, item, container, *, fault=None):
    """Reverse IMD scan order and compress uniform sectors. Faults use physical byte offsets."""
    if container == 'raw':
        return raw
    size, heads, sectors = item['sector_size'], item['heads'], len(item['slots'])
    base = item['base']
    result = bytearray(b'IMD 1.18: 12/17/2026 12:00:00\r\nFinal track control\x1a')
    for track in range(item['cylinders'] * heads):
        cylinder, head = divmod(track, heads)
        result.extend((item['mode'], cylinder, head, sectors, {128: 0, 256: 1, 512: 2, 1024: 3}[size]))
        result.extend(reversed(range(base, base + sectors)))
        for index in reversed(range(sectors)):
            start = (track * sectors + index) * size
            sector = raw[start:start + size]
            compressed = sector == sector[:1] * size
            code = 2 if compressed else 1
            if fault and start == fault[0]:
                code = fault[1]
            result.append(code)
            if code:
                result.extend(sector if code % 2 else sector[:1])
    return bytes(result)


def expected_import(raw, item):
    """Slot zero holds LAST.BIN. Add one block in slot one."""
    size, block = item['sector_size'], item['block_size']
    directory = item['boot_tracks'] * len(item['slots']) * size
    number = item['directory_blocks']
    payload = bytes((n * 29 + n // 128 + 7) % 256 for n in range(block))
    entry = bytearray(32)
    entry[1:12] = b'ADDED   BIN'
    entry[15] = block // 128
    entry[16] = number
    expected = bytearray(raw)
    expected[directory + 32:directory + 64] = entry
    for i, offset in enumerate(block_offsets(item, number)):
        expected[offset:offset + size] = payload[i * size:(i + 1) * size]
    return bytes(expected), payload


class ContainerTestCase(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, operation, **fields):
        reply = self.request(operation, **fields)
        self.assertTrue(reply['ok'], reply)
        return reply['result']

    def check_control(self, item, container, *, unused_tail=False):
        name = item['format']
        raw = fixture_bytes(item, unused_tail=unused_tail)
        size, sectors, boot = item['sector_size'], len(item['slots']), item['boot_tracks']
        # Nonuniform reservation bytes expose accidental rewrites and reordering.
        prefix = bytes((i * 17 + i // 128) % 256 for i in range(size * sectors * boot))
        raw = prefix + raw[len(prefix):]
        original = image_bytes(raw, item, container)
        if unused_tail:
            self.assertEqual(container, 'raw')
            self.assertEqual(original[-size:], b'\xe5' * size)
            original = original[:-size]
        expected, payload = expected_import(raw, item)
        saved = image_bytes(expected, item, container)
        image = self.directory / ('private.' + container)
        image.write_bytes(original)
        source = self.directory / 'added.bin'
        source.write_bytes(payload)

        definition = json.loads((FIXTURES / 'diskdefs-provenance.json').read_bytes())['entries'][name]
        revision = definition['definition_sha256']

        def open_copy(trimmed=False):
            opened = self.result('open', image=str(image), format=name, container=container)
            self.assertEqual(opened['definition_sha256'], revision)
            self.assertEqual(opened['unused_tail_filled'], trimmed)
            self.assertEqual(opened['source_sha256'], digest(image.read_bytes()))
            if container == 'imd' and name == 'bettercpm-mm-80t-ds-data' and not image.with_name(image.name + '.mapping.json').exists():
                self.assertIn('verified mapping', opened['interpretation_notice'])
                self.assertIn('side order', opened['interpretation_notice'])
                self.assertIn('failed_check', opened['read_only_view'])
            if prefix:
                boot_file = self.directory / 'system.bin'
                self.result('systems_export', session=opened['session'], path=str(boot_file))
                self.assertEqual(boot_file.read_bytes(), prefix)
                boot_file.unlink()
            return opened['session']

        def exported(session, filename):
            dest = self.directory / (filename + '.out')
            self.result('export', session=session, name=filename, destination=str(dest))
            data = dest.read_bytes()
            dest.unlink()
            return data

        session = open_copy(trimmed=unused_tail)
        last = '00LAST.BIN'
        self.assertEqual(digest(exported(session, last)), item['export_sha256'])
        edit = dict(session=session, action='import', name='00ADDED.BIN', path=str(source), confirmed=True)
        explicit = container == 'imd' and name == 'bettercpm-mm-80t-ds-data'
        if explicit:
            self.assertEqual(self.request('edit', **edit)['error'], 'read_only')
            self.assertEqual(image.read_bytes(), original)
            profile = dict(track_order=[[c, h] for c in range(item['cylinders']) for h in (0, 1)],
                           default=dict(mode=item['mode'], size=size,
                                        sectors=list(range(item['base'], item['base'] + sectors))))
            image.with_name(image.name + '.mapping.json').write_text(json.dumps(profile))
            session = open_copy()
            edit['session'] = session
        self.result('edit', **edit)
        self.assertEqual(exported(session, '00ADDED.BIN'), payload)
        self.assertFalse(self.result('discard', session=session)['dirty'])
        self.assertEqual(image.read_bytes(), original)
        self.result('edit', **edit)
        self.assertEqual(image.read_bytes(), original)
        plan = self.result('save_plan', session=session)
        self.result('save', session=session, plan=plan, confirm_sidecar=True)
        self.assertEqual(digest(image.read_bytes()), digest(saved))
        session = open_copy()
        self.assertEqual(exported(session, '00ADDED.BIN'), payload)
        self.assertEqual(digest(exported(session, last)), item['export_sha256'])
        self.assertEqual(image.read_bytes(), saved)
        return dict(source_sha256=digest(original), exported_sha256=item['export_sha256'],
                    saved_sha256=digest(saved), write_mapping='explicit_alt' if explicit else 'default')


class ContainerEvidenceCheck(ContainerTestCase):
    """Complete controls with results recorded in the catalogue."""


def control_case(item, container):
    def test(self):
        actual = self.check_control(item, container)
        ledger = json.loads((FIXTURES / 'diskdefs-container-checks.json').read_bytes())
        record = ledger[item['format']]
        self.assertEqual(record['fixture'], item['file'])
        self.assertEqual(record['definition_sha256'], json.loads(
            (FIXTURES / 'diskdefs-provenance.json').read_bytes())['entries'][item['format']]['definition_sha256'])
        self.assertEqual(actual, record[container])
    return test


for item in CONTROLS:
    for kind in ('raw', 'imd'):
        test = 'test_' + kind + '_' + item['format'].replace('-', '_')
        setattr(ContainerEvidenceCheck, test, control_case(item, kind))


if __name__ == '__main__':
    unittest.main(verbosity=2)
