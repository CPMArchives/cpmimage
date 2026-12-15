# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional synthetic write checks for the newly representable 22DISK layouts."""
import os
from pathlib import Path
import unittest

import historical_collection_check as controls


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE'), 'external 22DISK definitions')
class HistoricalWriteCheck(unittest.TestCase):
    def test_private_copy_round_trip(self):
        text = controls.collection()
        lines = text.splitlines(keepends=True)
        broker = controls.workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        seen = set()
        for item in controls.index_blocks(text):
            name = item['name']
            if item['kind'] != '22DISK' or name not in controls.ADDITIONAL | controls.LIMITED:
                continue
            source = ''.join(lines[item['line']-1:item['end']])
            raw, imd, original = controls.two_entry_image(source)
            added = broker.folder / 'added.bin'
            added.write_bytes(original[::-1])
            record = request('definition_import', text=source)['record']
            fmt = 'write-' + name.lower()
            request('definition_save', record=dict(record, identifier=fmt))
            for kind, data in [('raw', raw), ('imd', imd)]:
                with self.subTest(identifier=name, container=kind):
                    path = broker.folder / f'{name}.{kind}'
                    target = broker.folder / f'{name}-copy.{kind}'
                    path.write_bytes(data)
                    opened = request('open', image=str(path), format=fmt, container=kind)
                    token = opened['session']
                    limited = name in controls.LIMITED
                    if limited:
                        fields = record['definition']
                        self.assertEqual(opened['total_bytes'], fields['allocation_blocks'] * fields['blocksize'])
                        # Fill every remaining block to expose any allocation beyond DSM.
                        added.write_bytes(b'Z' * opened['free_bytes'])
                    edit = dict(action='import', session=token, name='00ADDED.BIN',
                                path=str(added), confirmed=True)
                    request('edit', **edit)
                    request('discard', session=token)
                    self.assertEqual(path.read_bytes(), data)
                    request('edit', **edit)
                    if limited:
                        extra = broker.folder / 'extra.bin'
                        extra.write_bytes(b'X' * 128)
                        failed = broker.receive(broker.send('edit', **dict(edit, name='00EXTRA.BIN', path=str(extra))))
                        self.assertEqual(failed.get('error'), 'edit_failed', failed)
                    save = dict(session=token, destination=str(target), container=kind)
                    plan = request('save_plan', **save)
                    request('save', **save, plan=plan, confirm_sidecar=True)
                    if limited:
                        self.assertTrue(Path(str(target)+'.cpmformat.json').is_file())
                        self.assert_protected_sectors(kind, data, target.read_bytes(), record['definition']['seclen'])
                    reopened = request('open', image=str(target), format=fmt, container=kind, sidecar=limited)
                    if limited:
                        self.assertEqual(reopened['free_bytes'], 0)
                    for filename, expected in [('CROSS', original), ('ADDED', added.read_bytes())]:
                        out = broker.folder / f'{name}-{kind}-{filename}.bin'
                        request('export', session=reopened['session'], name=f'00{filename}.BIN',
                                destination=str(out))
                        self.assertEqual(out.read_bytes(), expected)
                    self.assertEqual(path.read_bytes(), data)
                    seen.add((name, kind))
        self.assertEqual(len(seen), len(controls.ADDITIONAL | controls.LIMITED) * 2)

    def assert_protected_sectors(self, kind, before, after, size):
        def sectors(data):
            if kind == 'raw':
                return {i: data[i:i+size] for i in range(0,len(data),size)}
            from imd_inspection import decode_imd
            return {(t['cylinder'],t['head'],s['id']): s['payload']
                    for t in decode_imd(data)['tracks'] for s in t['sectors']}
        protected = {k:v for k,v in sectors(before).items() if v == b'\xa7'*size}
        self.assertTrue(protected)
        saved = sectors(after)
        for k, v in protected.items():
            self.assertEqual(saved[k], v)
