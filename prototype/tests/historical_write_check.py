# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional synthetic write checks for the newly representable 22DISK layouts."""
import os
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
            if item['kind'] != '22DISK' or name not in controls.ADDITIONAL:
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
                    token = request('open', image=str(path), format=fmt, container=kind)['session']
                    edit = dict(action='import', session=token, name='00ADDED.BIN',
                                path=str(added), confirmed=True)
                    request('edit', **edit)
                    request('discard', session=token)
                    self.assertEqual(path.read_bytes(), data)
                    request('edit', **edit)
                    save = dict(session=token, destination=str(target), container=kind)
                    plan = request('save_plan', **save)
                    request('save', **save, plan=plan, confirm_sidecar=True)
                    reopened = request('open', image=str(target), format=fmt, container=kind)
                    for filename, expected in [('CROSS', original), ('ADDED', added.read_bytes())]:
                        out = broker.folder / f'{name}-{kind}-{filename}.bin'
                        request('export', session=reopened['session'], name=f'00{filename}.BIN',
                                destination=str(out))
                        self.assertEqual(out.read_bytes(), expected)
                    self.assertEqual(path.read_bytes(), data)
                    seen.add((name, kind))
        self.assertEqual(len(seen), len(controls.ADDITIONAL) * 2)
