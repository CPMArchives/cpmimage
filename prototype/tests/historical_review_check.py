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
    def test_restored_commas_and_review_decisions(self):
        text = controls.collection()
        lines = text.splitlines(keepends=True)
        ledger = Path(__file__).resolve().parents[2] / 'docs/validation/v2.6-historical-import/decisions.csv'
        with ledger.open(encoding='utf-8', newline='') as f:
            decisions = {r['Source ID']: r for r in csv.DictReader(f)}
        self.assertEqual(len(decisions), 292)
        with ledger.with_name('allocation-limits.csv').open(encoding='utf-8', newline='') as f:
            lower = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(set(lower), controls.LIMITED | {'JR01','VAR1'})
        with ledger.with_name('recorded-heads.csv').open(encoding='utf-8', newline='') as f:
            heads = {r['Source ID']:r for r in csv.DictReader(f)}
        self.assertEqual(len(heads), 62)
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
                    if name in controls.LIMITED:
                        self.assertEqual(limit['Decision'], 'Provisional interpretation')
                        self.assertEqual(result['definition']['allocation_blocks'], int(limit['DSM']) + 1)
                        self.assertEqual(result['schema_version'], 4)
                    else:
                        self.assertEqual(limit['Decision'], 'Review only')
                        self.assertIn('AL0/AL1', result)
                elif isinstance(result, str):
                    self.assertEqual(decision['Decision'], 'Review only')
                    self.assertEqual(decision['Current finding'], result)
                else:
                    self.assertEqual(decision['Decision'], 'Provisional draft')
                    additional.add(name)
        self.assertEqual(complete, 574)
        self.assertFalse(decisions)
        self.assertFalse(lower)
        self.assertFalse(heads)
        self.assertEqual(additional, controls.ADDITIONAL)
