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
                if isinstance(result, str):
                    self.assertEqual(decision['Decision'], 'Review only')
                    self.assertEqual(decision['Current finding'], result)
                else:
                    self.assertEqual(decision['Decision'], 'Provisional draft')
                    additional.add(name)
        self.assertEqual(complete, 574)
        self.assertFalse(decisions)
        self.assertEqual(additional, controls.ADDITIONAL)
