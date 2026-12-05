# SPDX-License-Identifier: GPL-3.0-or-later
import sys,json,hashlib
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from near_match import variants,layout_comments
from side_order_check import DEFINITION,capture
from imd_inspection import decode_imd

class NearMatchCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**kw):
        r=self.request(op,**kw);self.assertTrue(r['ok'],r);return r['result']
    def test_neighbour_is_proposed_with_files_verified_and_no_source_changes(self):
        path=self.directory/'unfamiliar.imd';path.write_bytes(capture('side_major'))
        definitions=self.directory/'diskdefs';text=DEFINITION.replace('BOOT','3');definitions.write_text(text)
        self.result('catalogue',path=str(definitions))
        original=path.read_bytes()
        result=self.result('inspect',image=str(path))
        proposed=result['proposed'];self.assertTrue(proposed,result)
        row=next(r for r in proposed if r['change']==dict(field='boot_sectors',before=24,after=16))
        self.assertEqual(row['based_on'],['unfamiliar-format'])
        self.assertEqual(row['evaluation']['file_verification']['status'],'complete')
        self.assertEqual(row['evaluation']['file_verification']['files'],1)
        self.assertEqual(row['evaluation']['layout']['side_order'],'side_major')
        self.assertIn('SIDES_OUTOUT',row['definition']);self.assertIn('Recorded sector IDs: 9..16',row['definition'])
        self.assertEqual(path.read_bytes(),original);self.assertEqual(definitions.read_text(),text)
        repeated=self.result('inspect',image=str(path))
        same=next(r for r in repeated['proposed'] if r['id']==row['id'])
        self.assertEqual(same['evaluation']['file_verification'],row['evaluation']['file_verification'])
        offset=original.index(b'X'*128);changed=original[:offset]+b'Y'+original[offset+1:];path.write_bytes(changed)
        refreshed=self.result('inspect',image=str(path));updated=next(r for r in refreshed['proposed'] if r['id']==row['id'])
        self.assertNotEqual(updated['evaluation']['file_verification']['manifest_sha256'],row['evaluation']['file_verification']['manifest_sha256'])
        path.write_bytes(original)
        self.assertFalse(path.with_name(path.name+'.mapping.json').exists());self.assertFalse(path.with_suffix('.FDF').exists())
        # The draft can be reviewed/tested by the existing format editor API.
        imported=self.result('definition_import',text=row['definition'])
        checked=self.result('definition_check_image',record=imported['record'],image=str(path))
        self.assertEqual(len(checked['entries']),1)
        self.assertIn('SIDES_OUTOUT',checked['diskdefs'])
        self.assertIn('Source SHA-256',checked['diskdefs'])
        from disk_format import render_definition,DiskFormatError
        bad=dict(imported['record'],comments=['unsafe\nend\ndiskdef injected'])
        with self.assertRaises(DiskFormatError):render_definition(bad)
        # The same near definition works with an explicit RAW source hypothesis.
        inv=decode_imd(original);raw=self.directory/'unfamiliar.raw'
        raw.write_bytes(b''.join(s['payload'] for t in inv['tracks'] for s in sorted(t['sectors'],key=lambda s:s['id'])))
        h=dict(cylinders=4,heads=2,sectors_per_track=8,sector_size=128,source_order='alternating')
        raw_result=self.result('inspect',image=str(raw),raw_layout=h)
        raw_row=next(r for r in raw_result['proposed'] if r['change']['field']=='boot_sectors' and r['change']['after']==16)
        self.assertIn('RAW geometry hypothesis (not observed)',raw_row['definition'])
        imported=self.result('definition_import',text=raw_row['definition'])
        checked=self.result('definition_check_image',record=imported['record'],image=str(raw),raw_layout=h)
        self.assertEqual(len(checked['entries']),1)
    def test_catalogue_only_does_not_repeat_hypothesis_search(self):
        path=self.directory/'unfamiliar.imd';path.write_bytes(capture('side_major'))
        definitions=self.directory/'only.diskdefs';definitions.write_text(DEFINITION.replace('BOOT','3'))
        self.result('catalogue',path=str(definitions))
        result=self.result('inspect',image=str(path),catalogue_only=True)
        self.assertFalse(result['proposed']);self.assertEqual(result['proposal_tested'],0)
        self.assertIn('not run',result['proposal_note'])
        invalid=self.request('inspect',image=str(path),catalogue_only='true');self.assertEqual(invalid['error'],'invalid_request')

    def test_generated_reading_layout_is_private_read_only_and_bound_to_inspection(self):
        path=self.directory/'unknown.imd';original=capture('side_major');path.write_bytes(original)
        defs=self.directory/'catalogue';text=DEFINITION.replace('BOOT','3');defs.write_text(text)
        self.result('catalogue',path=str(defs))
        inspected=self.result('inspect',image=str(path))
        row=next(r for r in inspected['proposed'] if r['change']==dict(field='boot_sectors',before=24,after=16))
        args=dict(image=str(path),format=row['id'],container='imd',reading_hypothesis=row['reading_hypothesis'],definition_sha256=row['definition_sha256'])
        invalid=self.request('open',**dict(args,reading_hypothesis='not-issued'))
        self.assertEqual(invalid['error'],'stale_hypothesis')
        other=self.directory/'same-bytes.imd';other.write_bytes(original)
        self.assertEqual(self.request('open',**dict(args,image=str(other)))['error'],'stale_hypothesis')
        opened=self.result('open',**dict(args,read_only=False))
        self.assertIn('read_only_view',opened)
        out=self.directory/'export.bin'
        self.result('export',session=opened['session'],name=opened['entries'][0]['name'],destination=str(out))
        self.assertEqual(out.read_bytes(),b'X'*128)
        denied=self.request('systems_import',session=opened['session'])
        self.assertEqual(denied['error'],'read_only')
        current=self.result('catalogue')['formats']
        self.assertNotIn(row['id'],{r['id'] for r in current})
        self.assertEqual(defs.read_text(),text);self.assertEqual(path.read_bytes(),original)
        changed=bytearray(original);changed[-1]^=1;path.write_bytes(changed)
        self.assertEqual(self.request('open',**args)['error'],'stale_hypothesis')
        path.write_bytes(original)
        self.result('inspect',image=str(other))
        self.assertEqual(self.request('open',**args)['error'],'stale_hypothesis')

    def test_empty_and_ambiguous_interpretations_are_not_supported_proposals(self):
        definitions=self.directory/'diskdefs';definitions.write_text(DEFINITION.replace('BOOT','3'))
        self.result('catalogue',path=str(definitions))
        path=self.directory/'empty.imd'
        for empty,ambiguous in ((True,False),(False,True)):
            path.write_bytes(capture('alternating',empty=empty,ambiguous=ambiguous))
            result=self.result('inspect',image=str(path));self.assertFalse(result['proposed'],result)
    def test_generation_is_bounded_and_raw_geometry_is_not_invented(self):
        g=dict(sector_size=128,tracks=8,sectors_per_track=8,offset=0,boot_sectors=24,block_size=1024,directory_entries=32,skew=1,skew_table=[])
        rows,limited=variants([('base',DEFINITION.replace('BOOT','3'),g)],raw_bytes=8192)
        self.assertLessEqual(len(rows),96);self.assertFalse(limited)
        self.assertTrue(all(' bootsec ' not in row['definition'] for row in rows if row['change']['field']=='boot_sectors'))
        self.assertEqual(variants([('base',DEFINITION.replace('BOOT','3'),g)],raw_bytes=8191)[0],[])
        many=[(str(i),DEFINITION.replace('BOOT','3'),g) for i in range(100)]
        self.assertTrue(variants(many,raw_bytes=8192)[1])
        self.assertNotIn('cylinders',layout_comments())

if __name__=='__main__':unittest.main()
