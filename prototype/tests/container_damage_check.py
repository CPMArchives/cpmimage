# SPDX-License-Identifier: GPL-3.0-or-later
"""Test damaged copies separately from the complete-image catalogue claims."""
import unittest

import container_evidence_check as controls


# Each IMD fault replaces a single record, except the interrupted stream.
IMD_CASES = ('missing', 'error', 'deleted_mark', 'boot', 'directory', 'free_error', 'cut')
RAW_CASES = ('allocated_tail', 'last_sector', 'partial_sector', 'unused_tail')


class ContainerDamageCheck(controls.ContainerTestCase):
    def check_damage(self, item, case):
        if case == 'unused_tail':
            self.check_control(item, 'raw', unused_tail=True)
            return
        raw, added = controls.expected_import(controls.fixture_bytes(item), item)
        size = item['sector_size']
        track = size * len(item['slots'])
        start = item['boot_tracks'] * track
        end_block = (len(raw) - start) // item['block_size'] - 1
        offsets = list(controls.block_offsets(item, end_block))
        if case in RAW_CASES:
            kind = 'raw'
            # E5 in the reserved area deliberately makes a shifted directory
            # look valid even though the file pointers would address filler.
            stop = dict(allocated_tail=min(offsets), last_sector=max(offsets), partial_sector=-1)
            data = raw[:stop[case]]
        else:
            kind = 'imd'
            raw = bytes((i * 13 + i // size) % 256 for i in range(start)) + raw[start:]
            last = offsets[0]
            fault = dict(missing=(last, 0), error=(last, 5), deleted_mark=(last, 3),
                         boot=(size, 0), directory=(start, 0), free_error=(start + 6 * track, 6))
            data = controls.image_bytes(raw, item, kind, fault=fault.get(case))
            if case == 'cut':
                data = data[:-1]
        path = self.directory / ('damaged.' + kind)
        path.write_bytes(data)
        reply = self.request('open', image=str(path), format=item['format'], container=kind)
        refused = dict(allocated_tail='image_truncated', last_sector='image_truncated', partial_sector='image_size',
                       cut='request_or_io', directory='incomplete_filesystem')
        # Both side orders are plausible in these incomplete captures.
        if item['heads'] == 2 and case in ('missing', 'error', 'boot', 'free_error'):
            refused[case] = 'incomplete_filesystem'
        if case in refused:
            self.assertEqual(reply.get('error'), refused[case])
            if refused[case] == 'image_truncated':
                self.assertIn('beyond the end', reply['message'])
                self.assertIn(f'{len(raw)-len(data):,} bytes short', reply['message'])
            if refused[case] == 'incomplete_filesystem':
                # With two sides, one traversal may still yield an empty directory.
                reason = 'Directory sector' if item['heads'] == 1 else (
                    'No nonempty file' if case == 'directory' else 'side order')
                self.assertIn(reason, reply['message'])
            if case == 'cut':
                self.assertIn('Truncated IMD', reply['message'])
            if kind == 'raw':
                inspected = self.result('inspect', image=str(path), catalogue_only=True)
                self.assertNotIn(item['format'], [row['id'] for row in inspected['candidates']])
        else:
            self.assertTrue(reply['ok'], reply)
            self.check_recovery(reply['result'], case, item, raw[:start], added)
        if kind == 'imd' and case != 'cut':
            inspected = self.result('inspect', image=str(path), inspection_only=True)
            info = inspected['imd_inspection']
            self.assertTrue(info['read_only'])
            offset, code = fault[case]
            number, slot = divmod(offset // size, len(item['slots']))
            records = self.result('imd_inspection_track', inspection=info['token'], track=number)
            sector = records['sectors'][-1 - slot]  # Reversed scan order
            self.assertEqual((sector['id'], sector['code']), (item['base'] + slot, code))
        self.assertEqual(path.read_bytes(), data)

    def check_recovery(self, opened, case, item, prefix, added):
        session = opened['session']
        expected = {'00ADDED.BIN': controls.digest(added)}
        view = opened['read_only_view']
        notice = opened['interpretation_notice']
        if case == 'deleted_mark':
            self.assertIn('deleted data mark', notice)
            self.assertIn('cylinder', notice)
            self.assertIn('does not mean a CP/M file was deleted', notice)
        if case == 'boot':
            self.assertIn('Boot export is blocked', notice)
        if case == 'free_error':
            self.assertIn('recorded read error', notice)
        if case in ('missing', 'error'):
            self.assertIn('LAST.BIN (user 0)', notice)
            self.assertIn('no recorded data' if case == 'missing' else 'recorded read error', notice)
            self.assertIn('cylinder', notice)
            self.assertEqual([row['name'] for row in view['blocked_files']], ['00LAST.BIN'])
            dest = self.directory / 'missing.bin'
            for op in ('preview', 'export'):
                reply = self.request(op, session=session, name='00LAST.BIN', destination=str(dest))
                self.assertEqual(reply.get('error'), 'unavailable_file')
                self.assertFalse(dest.exists())
        else:
            expected['00LAST.BIN'] = item['export_sha256']
        self.assertCountEqual([row['name'] for row in opened['entries']], expected)
        for name, sha in expected.items():
            dest = self.directory / name
            self.result('export', session=session, name=name, destination=str(dest))
            self.assertEqual(controls.digest(dest.read_bytes()), sha)

        boot = self.directory / 'boot.bin'
        if case == 'boot':
            reply = self.request('systems_export', session=session, path=str(boot))
            self.assertEqual(reply.get('error'), 'unavailable_boot')
            self.assertFalse(boot.exists())
        else:
            self.result('systems_export', session=session, path=str(boot))
            self.assertEqual(boot.read_bytes(), prefix)
        reply = self.request('edit', session=session, action='delete', name='00ADDED.BIN', confirmed=True)
        self.assertEqual(reply.get('error'), 'read_only')
        other = self.directory / 'other.imd'
        for fields in ({}, {'destination': str(other)}):
            self.assertEqual(self.request('save_plan', session=session, **fields).get('error'), 'read_only')
        self.assertFalse(other.exists())


def damage_case(item, case):
    def test(self):
        self.check_damage(item, case)
    return test


for item in controls.CONTROLS:
    if item['file'].startswith('generated/'):
        for case in RAW_CASES + IMD_CASES:
            kind = 'raw' if case in RAW_CASES else 'imd'
            name = 'test_' + kind + '_' + item['format'].replace('-', '_') + '_' + case
            setattr(ContainerDamageCheck, name, damage_case(item, case))


if __name__ == '__main__':
    unittest.main(verbosity=2)
