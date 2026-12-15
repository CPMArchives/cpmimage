# SPDX-License-Identifier: GPL-3.0-or-later
import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from content_evidence import shortlist,manifest_matches,geometry_key,load_signatures

class ContentEvidenceCheck(unittest.TestCase):
    def test_matches_are_positive_and_do_not_identify_a_machine(self):
        db={('DDT.COM',4864):{'a'*64:['one/disk','two/disk']}}
        result=manifest_matches([dict(name='00DDT.COM',bytes=4864,sha256='a'*64)],db)
        self.assertEqual(result['matched_files'],1);self.assertFalse(result['historical_identity_confirmed'])
        no_match=manifest_matches([dict(name='00DDT.COM',bytes=4864,sha256='b'*64)],db)
        self.assertEqual(no_match['matched_files'],0);self.assertTrue(no_match['positive_evidence_only'])
    def test_shortlist_is_bounded_and_uses_name_and_size(self):
        db={(n,1024):{} for n in ['A.COM','B.COM','C.COM','D.COM']}
        entries=[dict(name=n,size=1024) for n in ['00A.COM','01A.COM','00B.COM','00C.COM','00D.COM']]
        self.assertEqual([e['name'] for e in shortlist(entries,db)],['00A.COM','00B.COM','00C.COM'])
        self.assertFalse(shortlist([dict(name='00A.COM',size=2048)],db))
    def test_equivalent_sector_units_share_a_cache_key(self):
        g=dict(sector_size=512,tracks=80,sectors_per_track=10,offset=0,block_size=2048,
               directory_entries=128,directory_blocks=2,boot_sectors=20,extent_factor=2,os_flags=1,skew=0)
        equivalent=dict(g,sector_size=256,sectors_per_track=20,boot_sectors=40,skew=1)
        self.assertEqual(geometry_key(g),geometry_key(equivalent))
        self.assertNotEqual(geometry_key(g),geometry_key(dict(g,allocation_blocks=180)))
        self.assertNotEqual(geometry_key(g),geometry_key(dict(g,skew=3)))
    def test_shipped_hashes_have_multiple_qualified_format_sources(self):
        db=load_signatures(Path(__file__).resolve().parents[2]/'fixtures/known-file-signatures.json')
        self.assertTrue(db)
        for hashes in db.values():
            for digest,sources in hashes.items():
                self.assertEqual(len(digest),64);self.assertGreaterEqual(len({s.split('/')[0] for s in sources}),2)

if __name__=='__main__':unittest.main()
