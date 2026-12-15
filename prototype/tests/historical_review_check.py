# SPDX-License-Identifier: GPL-3.0-or-later
"""Check both spellings and the identity of every previously held record."""
import csv
import os
from pathlib import Path
import re
import unittest

import historical_collection_check as controls


def outcome(source):
    try:
        record = controls.convert(source).record
    except controls.ReviewOnly as reason:
        return str(reason)
    return {key: value for key, value in record.items() if key not in ('record_id', 'import_source')}


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE'), 'external 22DISK definitions')
class HistoricalReviewCheck(unittest.TestCase):
    def check_directory_extents(self, row, source, line, result):
        from compare_kraemer_catalogue import physical
        p = physical(source)
        block = (p['BLM']+1)*128
        reserved = p['OFS']*p['sectors'] if 'OFS' in p else p['SOFS']
        space = (p['cylinders']*p['sides']*p['sectors'] - reserved)*p['size']
        pointer = 1 if p['DSM'] < 256 else 2
        mask = 256*p['AL0'] + p['AL1']
        for key, value in [('Source line', line), ('Block bytes', block), ('Declared blocks', p['DSM']+1),
                           ('Complete blocks', space//block), ('Directory entries', p['DRM']+1),
                           ('Directory bytes', (p['DRM']+1)*32), ('Marked bytes', mask.bit_count()*block),
                           ('EXM', p['EXM']), ('Pointer bytes', pointer), ('Entry capacity', 16*block//pointer)]:
            self.assertEqual(int(row[key]), value, key)
        self.assertEqual(row['AL0/AL1'], f'{mask:04X}')
        self.assertEqual(row['Decision'], 'Review only')
        self.assertIsInstance(result, str)
        for phrase in {
            'IBX2': ('EXM 2', '3 logical extents', 'power of two'),
            'JR01': ('8000 reserves 1,024', '64 directory entries need 2,048', 'EXM 1', '16,384'),
            'P112': ('C000 reserves 4,096', '256 directory entries need 8,192'),
            'VAR1': ('6000', 'starting at block 0', 'EXM 0', '8 block pointers cover only 8,192'),
        }[row['Source ID']]:
            self.assertIn(phrase, result)

    def check_side_orders(self, row, source, line, result):
        from compare_kraemer_catalogue import physical
        p = physical(source)
        self.assertEqual(p['order'], 'SIDES')
        width = 2 * p['sectors']
        reserved = p['OFS'] * p['sectors']
        block = 128 * (p['BLM'] + 1)
        capacity = (p['cylinders'] * width - reserved) * p['size']
        needed = p['DSM'] + 1
        short = max(0, needed * block - capacity)
        for key, value in [('Source line', line), ('Physical 0 label', p['side1']['head']),
                           ('Physical 1 label', p['side2']['head']), ('Logical tracks', p['cylinders']),
                           ('Sectors per logical track', width), ('Reserved sectors', reserved),
                           ('Required blocks', needed), ('Available blocks', capacity // block),
                           ('Shortfall bytes', short)]:
            self.assertEqual(int(row[key]), value, key)
        if short:
            self.assertEqual(row['Decision'], 'Review only')
            self.assertIsInstance(result, str)
            self.assertIn(f'short by {short} bytes', result)
        else:
            self.assertEqual(row['Decision'], 'Provisional interpretation')
            self.assertEqual(result['schema_version'], 5)
            self.assertEqual(result['layout']['recorded_heads'], [16, 17])
            fields = result['definition']
            self.assertEqual((fields['tracks'], fields['sectrk']), (40, 10))
            self.assertEqual(fields['boot'], dict(unit='tracks', count=1))
            self.assertEqual(fields['skew']['slots'], [0,2,4,1,3,6,8,5,7,9])

    def check_skip(self, row, source, line, result):
        from compare_kraemer_catalogue import physical
        p = physical(source)
        self.assertTrue(p['skip'])
        self.assertEqual(row['Decision'], 'Review only')
        self.assertEqual(row['Data encoding'], p['encoding'])
        track = p['sectors'] * p['size']
        block = 128 * (p['BLM'] + 1)
        needed = p['DSM'] + 1
        space = (p['cylinders'] * p['sides'] - p['OFS']) * track
        inside, extra = space // block, (space - track) // block
        for key, value in [('Source line', line), ('OFS', p['OFS']), ('Data track bytes', track),
                           ('Required blocks', needed), ('First track in OFS', inside),
                           ('First track extra', extra)]:
            self.assertEqual(int(row[key]), value, key)
        self.assertIsInstance(result, str)
        self.assertIn(f'SKIP · DSM requires {needed} blocks', result)
        self.assertIn(f"inside OFS {p['OFS']}, {inside} fit", result)
        self.assertIn(f'separately leaves {extra}', result)
        self.assertIn({'Neither': 'Neither count fits', 'Both': 'Both counts fit',
                       'Included only': 'Only counting it inside OFS fits'}[row['Capacity result']], result)

    def check_shortfall(self, row, source, line, result):
        # Use the independent comparison parser and count bytes before division.
        from compare_kraemer_catalogue import physical
        p = physical(source)
        disk = p['size'] * p['sectors'] * p['cylinders'] * p['sides']
        reserved = p['OFS'] * p['sectors'] if 'OFS' in p else p['SOFS']
        block = (p['BLM'] + 1) * 128
        count = p['DSM'] + 1
        space = disk - reserved * p['size']
        capacity, tail = divmod(space, block)
        shortfall = count * block - space
        self.assertGreater(shortfall, 0)
        self.assertEqual(row['Decision'], 'Review only')
        for key, value in [('Source line', line), ('DSM', count - 1), ('Block bytes', block),
                           ('Reserved sectors', reserved), ('Whole blocks after reservation', capacity),
                           ('Tail bytes', tail), ('Missing blocks', count - capacity),
                           ('Shortfall bytes', shortfall)]:
            self.assertEqual(int(row[key]), value, key)
        self.assertIn(f'short by {shortfall} bytes', result)
        self.assertEqual('cannot form' in result, bool(tail))
        for key, phrase, applies in [('Exceeds whole disk', 'whole disk', count * block > disk),
                                     ('Pointer width would change', 'width of file block pointers',
                                      capacity <= 256 < count)]:
            self.assertEqual(row[key], 'yes' if applies else 'no')
            self.assertEqual(phrase in result, applies)
        # A diagnostic experiment only. Never save or substitute this candidate.
        trial = re.sub(r'\bDSM\s+\w+', f'DSM {capacity-1}', source)
        followup = outcome(trial)
        issue = followup.split()[0] if isinstance(followup, str) else ''
        self.assertEqual(row['Next issue at capacity'], issue)

    def test_restored_commas_and_review_decisions(self):
        text = controls.collection()
        lines = text.splitlines(keepends=True)
        ledger = Path(__file__).resolve().parents[2] / 'docs/validation/v2.6-historical-import/decisions.csv'
        with ledger.open(encoding='utf-8', newline='') as f:
            decisions = {r['Source ID']: r for r in csv.DictReader(f)}
        self.assertEqual(len(decisions), 292)
        with ledger.with_name('directory-extents.csv').open(encoding='utf-8', newline='') as f:
            directories = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(set(directories), {'IBX2','JR01','P112','VAR1'})
        with ledger.with_name('allocation-limits.csv').open(encoding='utf-8', newline='') as f:
            lower = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(set(lower), controls.LIMITED | {'JR01','VAR1'})
        with ledger.with_name('recorded-heads.csv').open(encoding='utf-8', newline='') as f:
            heads = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(len(heads), 62)
        with ledger.with_name('oversized-allocations.csv').open(encoding='utf-8', newline='') as f:
            oversized = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(len(oversized), 141)
        with ledger.with_name('side-orders.csv').open(encoding='utf-8', newline='') as f:
            side_orders = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(set(side_orders), {'COL8', 'NUM1', 'SHA5'})
        with ledger.with_name('skip.csv').open(encoding='utf-8', newline='') as f:
            skips = {r['Source ID']: r for r in csv.DictReader(f)}
        self.assertEqual(len(skips), 16)
        self.assertEqual(set(skips), {k for k, r in decisions.items() if r['Current finding'].startswith('SKIP')})
        self.assertEqual(set(heads), {k for k, row in decisions.items() if 'records head' in row['Current finding']})
        additional = set()
        complete = 0
        for item in controls.index_blocks(text):
            if item['kind'] != '22DISK' or not item['end']:
                continue
            name = item['name']
            with self.subTest(identifier=name):
                source = ''.join(lines[item['line']-1:item['end']])
                original, n = re.subn(r'(?i)\b(DENSITY\s+M?FM)\s+(?=HIGH|LOW)', r'\1, ', source)
                original, m = re.subn(r'(?i)\b(SECTORS\s+\d+)[ \t]+(?=\d)', r'\1,', original)
                self.assertEqual((n, m), (1, 1))
                result = outcome(source)
                self.assertEqual(outcome(original), result)
                complete += 1
                decision = decisions.pop(name, None)
                if decision is None:
                    self.assertIsInstance(result, dict)
                    continue
                self.assertEqual(int(decision['Source line']), item['line'])
                limit = lower.pop(name, None)
                head = heads.pop(name, None)
                if name in ('ARC2', 'COLA', 'COLB'):
                    self.assertEqual(decision['Decision'], 'Review only')
                    self.assertIsInstance(result, str)
                    self.assertIn('physical track 1/1', result)
                    self.assertIn('CP/M traversal separately', result)
                    self.assertEqual('complemented data' in result, name != 'ARC2')
                    for finding in {'ARC2': ('SIDES EVEN-ODD', 'cylinder/head 3/1'),
                                    'COLA': ('cylinder/head 41/1', '191 of 195'),
                                    'COLB': ('cylinder/head 81/1', '198 blocks', '197 fit', '2,048 bytes')}[name]:
                        self.assertIn(finding, result)
                    continue
                if name in directories:
                    self.assertEqual(decision['Decision'], 'Review only')
                    if limit:
                        self.assertEqual(limit['Decision'], 'Review only')
                        self.assertEqual(int(limit['Source line']), item['line'])
                    self.check_directory_extents(directories.pop(name), source, item['line'], result)
                    continue
                if name in side_orders:
                    self.assertIn('different CP/M sector orders', (head or decision)['Current finding'])
                    self.check_side_orders(side_orders.pop(name), source, item['line'], result)
                    continue
                if name in skips:
                    self.check_skip(skips.pop(name), source, item['line'], result)
                    continue
                if name in oversized:
                    prior = head or decision
                    self.assertEqual(prior['Decision'], 'Review only')
                    self.assertIsInstance(result, str)
                    self.assertEqual(result.split(' After reserving ')[0], prior['Current finding'])
                    self.check_shortfall(oversized.pop(name), source, item['line'], result)
                    continue
                if head:
                    self.assertEqual(int(head['Source line']), item['line'])
                    if name in controls.LABELLED:
                        self.assertEqual(head['Decision'], 'Provisional interpretation')
                        self.assertEqual(result['schema_version'], 5)
                        labels = [int(x) for x in (head['Physical 0 label'], head['Physical 1 label']) if x]
                        self.assertEqual(result['layout']['recorded_heads'], labels)
                    else:
                        self.assertEqual(head['Decision'], 'Review only')
                        self.assertEqual(head['Current finding'], result)
                elif limit:
                    self.assertEqual(decision['Decision'], 'Review only')
                    self.assertEqual(int(limit['Source line']), item['line'])
                    self.assertIn(name, controls.LIMITED)
                    self.assertEqual(limit['Decision'], 'Provisional interpretation')
                    self.assertEqual(result['definition']['allocation_blocks'], int(limit['DSM']) + 1)
                    self.assertEqual(result['schema_version'], 4)
                elif isinstance(result, str):
                    self.assertEqual(decision['Decision'], 'Review only')
                    self.assertEqual(decision['Current finding'], result)
                else:
                    self.assertEqual(decision['Decision'], 'Provisional draft')
                    additional.add(name)
        self.assertEqual(complete, 574)
        self.assertFalse(decisions)
        self.assertFalse(directories)
        self.assertFalse(lower)
        self.assertFalse(heads)
        self.assertFalse(oversized)
        self.assertFalse(side_orders)
        self.assertFalse(skips)
        self.assertEqual(additional, controls.ADDITIONAL)
