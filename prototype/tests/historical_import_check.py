# SPDX-License-Identifier: GPL-3.0-or-later
"""Historical import boundaries and independent IBM 3740 layout checks."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import catalogue
from disk_format import DiskFormatError, RenderedDefinition, render_definition
from historical_import import convert, select, ReviewOnly


def sample():
    # Independent 26-sector permutation, step six followed by the odd slots.
    slots = [(6*i+offset) % 26 for offset in (0,1) for i in range(13)]
    ids = ','.join(str(i+1) for i in slots)
    return f"""BEGIN T1 Generic 8-inch test
DENSITY FM, HIGH
CYLINDERS 77 SIDES 1 SECTORS 26,128
SIDE1 0 {ids}
BSH 3 BLM 7 EXM 0 DSM 242 DRM 63 AL0 0C0H AL1 0 OFS 2
END
"""


class HistoricalImportCheck(unittest.TestCase):
    def test_numbering_is_a_prediction_only(self):
        source = """BEGIN LABELS
DENSITY MFM, LOW COMPLEMENT
CYLINDERS 40 SIDES 2 SECTORS 10,512
SIDE1 0 1,2,3,4,5,6,7,8,9,10
SIDE2 1 1,2,3,4,5,6,7,8,9,10
ORDER COLUMBIA
BSH 4 BLM 15 EXM 1 DSM 194 DRM 63 AL0 80H AL1 0 OFS 2
END
"""
        for order, expected in [('COLUMBIA', '41/1'), ('SIDES EVEN-ODD', '3/1')]:
            with self.subTest(order=order), self.assertRaises(ReviewOnly) as caught:
                convert(source.replace('COLUMBIA', order))
            self.assertIn('recorded cylinder/head '+expected, str(caught.exception))
            self.assertIn('Verify complemented data', str(caught.exception))
            self.assertNotIn('DSM', str(caught.exception))
        for old, new in [('40 SIDES', '1 SIDES'), ('40 SIDES', '129 SIDES'), ('SIDE2 1', 'SIDE2 0')]:
            with self.subTest(new=new), self.assertRaisesRegex(ReviewOnly, 'separate address check'):
                convert(source.replace(old, new).replace('OFS 2', 'OFS 0'))

    def test_directory_and_extent_failures_are_independent(self):
        bad = sample().replace('0C0H', '80H').replace('EXM 0', 'EXM 1')
        with self.assertRaises(ReviewOnly) as caught:
            convert(bad)
        self.assertIn('AL0/AL1 8000 reserves 1,024 bytes', str(caught.exception))
        self.assertIn('EXM 1 needs 32,768 bytes', str(caught.exception))
        for mask, message in [('0', 'reserves 0 bytes'), ('60H', 'starting at block 0'),
                              ('100H', 'fit in one byte'), ('0A0H', 'consecutive blocks')]:
            with self.subTest(mask=mask), self.assertRaisesRegex(ReviewOnly, message):
                convert(sample().replace('0C0H', mask))
        with self.assertRaisesRegex(ReviewOnly, 'leaving no file space'):
            convert(sample().replace('DSM 242', 'DSM 1'))
        with self.assertRaisesRegex(ReviewOnly, 'power of two'):
            convert(sample().replace('EXM 0', 'EXM 2'))

    def test_skip_review_keeps_reservation_hypotheses_separate(self):
        source = sample().replace('26,128', '26,128 SKIP')
        with self.assertRaisesRegex(ReviewOnly, 'data tracks also specify FM'):
            convert(source)
        mfm = source.replace('FM, HIGH', 'MFM, HIGH')
        for dsm, expected in [(242, 'directory 3,328 bytes'), (239, 'directory 3,328 or 6,656 bytes'),
                              (243, 'Neither count fits')]:
            with self.subTest(dsm=dsm), self.assertRaisesRegex(ReviewOnly, expected):
                convert(mfm.replace('DSM 242', f'DSM {dsm}'))
        for reservation in ('SOFS 52', 'OFS 0', 'OFS 77'):
            with self.assertRaisesRegex(ReviewOnly, 'SKIP needs a capture'):
                convert(mfm.replace('OFS 2', reservation))

    def test_oversized_allocations_stay_under_review(self):
        # 77 x 26 x 128, less 52 sectors, leaves 243 KiB and 768 bytes.
        for reservation in ('OFS 2', 'SOFS 52'):
            source = sample().replace('OFS 2', reservation).replace('DSM 242', 'DSM 243')
            with self.assertRaises(ReviewOnly) as error:
                convert(source)
            self.assertIn('short by 256 bytes', str(error.exception))
            self.assertIn('last 768 bytes', str(error.exception))
            self.assertNotIn('whole disk', str(error.exception))
        with self.assertRaises(ReviewOnly) as error:
            convert(sample().replace('OFS 2', 'SOFS 50').replace('DSM 242', 'DSM 256'))
        self.assertIn('whole disk is too small', str(error.exception))
        self.assertIn('width of file block pointers', str(error.exception))
        self.assertNotIn('last 0 bytes', str(error.exception))
        for reservation in ('OFS 77', 'SOFS 2003'):
            with self.assertRaisesRegex(ReviewOnly, 'No space remains'):
                convert(sample().replace('OFS 2', reservation))

    def test_both_syntaxes_and_source_retention(self):
        original = sample()
        for source in [original, original.replace('FM, HIGH','FM HIGH').replace('26,128','26 128'),
                       original.replace('0C0H','11000000B').replace('BEGIN','SYSTEM')]:
            r = convert(select(source)).record
            self.assertEqual(r['import_source']['diskdefs_text'], source)
            self.assertEqual(r['layout']['track_order'], [[c,0] for c in range(77)])
            self.assertEqual(r['layout']['default'], dict(mode=0,size=128,sectors=list(range(1,27))))
            g = render_definition(r).describe(os.environ['CPMIMAGE_HELPER'])
            self.assertEqual((g['boot_sectors'],g['directory_entries'],g['block_size']), (52,64,1024))
            self.assertEqual(g['skew_table'], [0,6,12,18,24,4,10,16,22,2,8,14,20,
                                              1,7,13,19,25,5,11,17,23,3,9,15,21])

    def test_lower_allocation_limit_and_native_bounds(self):
        helper = os.environ['CPMIMAGE_HELPER']
        source = sample().replace('DSM 242','DSM 239')
        draft = convert(source)
        self.assertIn('240 of 243', str(draft.diagnostics))
        rendered = render_definition(draft.record)
        complemented = convert(source.replace('HIGH', 'HIGH COMPLEMENT')).record
        self.assertIn('version-4', render_definition(complemented).text)
        self.assertNotEqual(rendered.revision, render_definition(complemented).revision)
        g = rendered.describe(helper)
        self.assertEqual((g['allocation_blocks'],g['tracks'],g['boot_sectors']), (240,77,52))
        with self.assertRaises(catalogue.CatalogueError):
            catalogue.import_definition(rendered.text)
        for invalid in ['244', '0', '-1', '7junk', '65537', '1', '240 extra', '240\n  workbench:blocks=241']:
            with self.subTest(value=invalid), self.assertRaises(DiskFormatError):
                RenderedDefinition(rendered.identifier, rendered.text.replace('blocks=240','blocks='+invalid)).describe(helper)
        for field, value in [('allocation_blocks',241), ('blocksize',2048), ('boot',dict(unit='tracks',count=1))]:
            with self.subTest(field=field), self.assertRaises(DiskFormatError):
                render_definition(dict(draft.record, definition={**draft.record['definition'],field:value}))

    def test_controls_and_addressing(self):
        source = sample().replace('OFS 2','SOFS 52').replace('HIGH','HIGH COMPLEMENT')
        r = convert(source).record
        self.assertEqual(r['definition']['boot'], dict(unit='sectors', count=52))
        self.assertEqual(r['schema_version'], 3)
        self.assertTrue(r['layout']['complement_data'])
        render_definition(r)
        for old, new in [('DSM 242','DSM 243'), ('EXM 0','EXM 1'), ('BLM 7','BLM 8'),
                         ('0C0H','0A0H'), ('SIDE1 0','SIDE1 256'), ('1,7,','1,1,'),
                         ('OFS 2','OFS 2 SOFS 52'), ('DRM 63','DRM 64'), ('128','128 SKIP'),
                         ('END','UNKNOWN 1\nEND'), ('OFS 2','OFS 2 OFS 2'),
                         ('BSH 3','BSH 65535'), ('HIGH','HIGH HIGH')]:
            with self.subTest(new=new), self.assertRaises(ReviewOnly):
                convert(sample().replace(old,new))
        with self.assertRaises(catalogue.CatalogueError):
            select(sample().replace('END',''))
        with self.assertRaises(catalogue.CatalogueError):
            select(sample()+'\0')

    def test_recorded_labels_are_source_bound(self):
        record = convert(sample().replace('SIDE1 0', 'SIDE1 240')).record
        self.assertEqual(record['schema_version'], 5)
        self.assertEqual(record['layout']['recorded_heads'], [240])
        self.assertIn('240', render_definition(record).text)
        layout = record['layout'].copy()
        layout.pop('recorded_heads')
        for variant in (dict(record, schema_version=2, layout=layout),
                        dict(record, layout=dict(layout, recorded_heads=[241])),
                        dict(record, layout=dict(layout, recorded_heads=[240, 242])),
                        dict(record, definition=dict(record['definition'], maxdir=32))):
            with self.assertRaises(DiskFormatError):
                render_definition(variant)

    def test_ranked_ids_and_smaller_extent_mask(self):
        source = """BEGIN RANK Test
DENSITY MFM, LOW
CYLINDERS 40 SIDES 2 SECTORS 4,512
SIDE1 0 1,5,3,7
SIDE2 1 101,105,103,107
BSH 4 BLM 15 EXM 0 DSM 77 DRM 63 AL0 80H AL1 0 OFS 2
END
"""
        result = convert(source)
        r = result.record
        self.assertIn('alternating sides', str(result.diagnostics))
        self.assertEqual(r['layout']['track_order'][:3], [[0,0],[0,1],[1,0]])
        self.assertEqual(r['layout']['default']['sectors'], [1,3,5,7])
        self.assertEqual(r['layout']['tracks'], {f'{c}/1': {'sectors': [101,103,105,107]}
                                                for c in range(40)})
        self.assertEqual(r['definition']['skew']['slots'], [0,2,1,3])
        self.assertEqual(r['definition']['logicalextents'], 1)
        self.assertIn('logicalextents 1', render_definition(r).text)
        repeated = convert(source.replace('SIDE2 1', 'SIDE2 0')).record
        self.assertEqual(repeated['layout']['recorded_heads'], [0, 0])
        self.assertEqual(repeated['layout']['tracks'], r['layout']['tracks'])
        for old, new in [('105,103','103,103'),
                         ('EXM 0','EXM 3'), ('DSM 77','DSM 78'),
                         ('BSH 4 BLM 15 EXM 0 DSM 77','BSH 5 BLM 31 EXM 2 DSM 38')]:
            with self.subTest(new=new), self.assertRaises(ReviewOnly):
                convert(source.replace(old,new))

    def test_two_permutations_share_one_logical_cylinder(self):
        source = """BEGIN TWO Two orders
DENSITY MFM, LOW
CYLINDERS 40 SIDES 2 SECTORS 4,512
SIDE1 0 1,5,3,7
SIDE2 1 105,107,101,103
ORDER SIDES
BSH 4 BLM 15 EXM 0 DSM 77 DRM 63 AL0 80H AL1 0 OFS 2
END
"""
        r = convert(source).record
        self.assertEqual(r['schema_version'], 5)
        self.assertEqual(r['layout']['recorded_heads'], [0, 1])
        self.assertEqual(len(r['layout']['track_order']), 80)
        self.assertEqual(r['layout']['tracks']['39/1']['sectors'], [101,103,105,107])
        fields = r['definition']
        self.assertEqual((fields['tracks'], fields['sectrk']), (40, 8))
        self.assertEqual(fields['boot'], dict(unit='tracks', count=1))
        self.assertEqual(fields['skew']['slots'], [0,2,1,3,6,7,4,5])
        self.assertIn('skewtab 0,2,1,3,6,7,4,5', render_definition(r).text)
        for traversal in ('ORDER ALT', ''):
            other = convert(source.replace('ORDER SIDES', traversal)).record
            self.assertEqual(other['definition'], fields)
            self.assertEqual(other['layout'], r['layout'])
        altered = dict(fields, skew=dict(mode='table', slots=list(range(8))))
        with self.assertRaises(DiskFormatError):
            render_definition(dict(r, definition=altered))
        for order in ('EAGLE', 'CYLINDERS'):
            with self.assertRaisesRegex(ReviewOnly, 'alternating'):
                convert(source.replace('ORDER SIDES', 'ORDER ' + order))
        for reservation, count in (('OFS 1', 4), ('SOFS 8', 8)):
            other = convert(source.replace('OFS 2', reservation)).record
            self.assertEqual(other['definition']['boot'], dict(unit='sectors', count=count))
            self.assertEqual(render_definition(other).describe(os.environ['CPMIMAGE_HELPER'])['boot_sectors'], count)

    def test_annotated_orders_and_rates(self):
        annotated = """diskdef TEST
  seclen 512
  tracks 80
  sectrk 10
  sides {order}
  heads 2
  cylinders 40
  fm {fm}
  datarate {rate}
  secbase 0
  blocksize 2048
  maxdir 128
  skew 1
  boottrk 2
  os 2.2
end
"""
        for order, middle in [('alt',[20,0]),('outout',[0,1]),('outback',[39,1])]:
            for rate, fm, mode in [('SD','NO',5), ('DD','YES',1), ('HD','NO',3)]:
                source = annotated.format(order=order, fm=fm, rate=rate)
                r = convert(source).record
                self.assertEqual(r['layout']['track_order'][40],middle)
                self.assertEqual(r['layout']['default']['mode'],mode)
                self.assertEqual(r['import_source']['diskdefs_text'],source)
                self.assertNotIn('sides', render_definition(r).text)
        for old, new in [('tracks 80','tracks 79'), ('heads 2','heads 0'),
                         ('secbase 0','secbase 0\noffset 256'), ('fm NO','FM NO\nfm YES')]:
            with self.subTest(new=new), self.assertRaises(ReviewOnly):
                convert(source.replace(old,new))
