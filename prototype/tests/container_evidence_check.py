# SPDX-License-Identifier: GPL-3.0-or-later
"""Check complete RAW and IMD controls against independently predicted saved bytes."""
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
CONTROLS = [item for item in json.loads((FIXTURES / 'final-track-manifest.json').read_bytes())
            if not item['trimmed']]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def image_bytes(raw, name, container):
    """Independent IMD writer. Reverse scan order and compress uniform sectors."""
    if container == 'raw':
        return raw
    size, tracks, sectors, *_ = FORMATS[name]
    heads = 2 if tracks == 160 else 1
    mode = {128: 0, 256: 5, 512: 3 if tracks == 77 else 5}[size]
    result = bytearray(b'IMD 1.18: 12/17/2026 12:00:00\r\nFinal track control\x1a')
    for track in range(tracks):
        cylinder, head = divmod(track, heads)
        result.extend((mode, cylinder, head, sectors, {128: 0, 256: 1, 512: 2}[size]))
        result.extend(range(sectors, 0, -1))
        for index in reversed(range(sectors)):
            start = (track * sectors + index) * size
            sector = raw[start:start + size]
            result.extend(b'\x02' + sector[:1] if sector == sector[:1] * size else b'\x01' + sector)
    return bytes(result)


def expected_import(raw, name):
    """Slot zero holds LAST.BIN at the far end. Add one block in slot one."""
    size, _, sectors, block, slots, boot, skew = FORMATS[name]
    directory = boot * sectors * size
    number = slots * 32 // block
    payload = bytes((n * 29 + n // 128 + 7) % 256 for n in range(block))
    entry = bytearray(32)
    entry[1:12] = b'ADDED   BIN'
    entry[15] = block // 128
    entry[16] = number
    expected = bytearray(raw)
    expected[directory + 32:directory + 64] = entry
    for i in range(block // size):
        track, logical = divmod(number * (block // size) + i, sectors)
        offset = directory + (track * sectors + skew[logical]) * size
        expected[offset:offset + size] = payload[i * size:(i + 1) * size]
    return bytes(expected), payload


class ContainerEvidenceCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, operation, **fields):
        reply = self.request(operation, **fields)
        self.assertTrue(reply['ok'], reply)
        return reply['result']

    def check_control(self, item, container):
        name = item['format']
        raw = (FIXTURES / item['file']).read_bytes()
        self.assertEqual(digest(raw), item['sha256'])
        size, _, sectors, _, _, boot, _ = FORMATS[name]
        # Nonuniform reservation bytes expose accidental rewrites and reordering.
        prefix = bytes((i * 17 + i // 128) % 256 for i in range(size * sectors * boot))
        raw = prefix + raw[len(prefix):]
        original = image_bytes(raw, name, container)
        expected, payload = expected_import(raw, name)
        saved = image_bytes(expected, name, container)
        image = self.directory / ('private.' + container)
        image.write_bytes(original)
        source = self.directory / 'added.bin'
        source.write_bytes(payload)

        definition = json.loads((FIXTURES / 'diskdefs-provenance.json').read_bytes())['entries'][name]
        revision = definition['definition_sha256']

        def open_copy():
            opened = self.result('open', image=str(image), format=name, container=container)
            self.assertEqual(opened['definition_sha256'], revision)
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

        session = open_copy()
        last = item['file_name'].upper()
        self.assertEqual(digest(exported(session, last)), item['export_sha256'])
        edit = dict(session=session, action='import', name='00ADDED.BIN', path=str(source), confirmed=True)
        explicit = container == 'imd' and name == 'bettercpm-mm-80t-ds-data'
        if explicit:
            self.assertEqual(self.request('edit', **edit)['error'], 'read_only')
            self.assertEqual(image.read_bytes(), original)
            profile = dict(track_order=[[c, h] for c in range(80) for h in (0, 1)],
                           default=dict(mode=5, size=512, sectors=list(range(1, 11))))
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
        self.assertEqual(image.read_bytes(), saved)
        session = open_copy()
        self.assertEqual(exported(session, '00ADDED.BIN'), payload)
        self.assertEqual(digest(exported(session, last)), item['export_sha256'])
        self.assertEqual(image.read_bytes(), saved)
        return dict(source_sha256=digest(original), exported_sha256=item['export_sha256'],
                    saved_sha256=digest(saved), write_mapping='explicit_alt' if explicit else 'default')


def control_case(item, container):
    def test(self):
        actual = self.check_control(item, container)
        ledger = json.loads((FIXTURES / 'diskdefs-container-checks.json').read_bytes())
        record = ledger[item['format']]
        self.assertEqual(record['fixture'], item['file'])
        self.assertEqual(actual, record[container])
    return test


for item in CONTROLS:
    for kind in ('raw', 'imd'):
        test = 'test_' + kind + '_' + item['format'].replace('-', '_')
        setattr(ContainerEvidenceCheck, test, control_case(item, kind))


if __name__ == '__main__':
    unittest.main(verbosity=2)
