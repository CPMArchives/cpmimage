# SPDX-License-Identifier: GPL-3.0-or-later
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from sync_diskdefs_master import merge,fields
import catalogue
class MasterSyncCheck(unittest.TestCase):
    def test_research_comments_and_old_values_survive_verified_correction(self):
        master='# Original header\ndiskdef known\n# Existing machine alias\n seclen 128 # inline attribution\n tracks 77\nend\n\n# Research provenance\ndiskdef research\n# Provisional model\n seclen 256\n tracks 40\nend\n'
        curated='diskdef known\n# Observed LibDsk geometry\n seclen 512\n tracks 80\nend\n\ndiskdef added\n seclen 128\n tracks 77\nend\n'
        result,added,changed=merge(master,curated,{},'2026-12-05');defs=catalogue.definitions(result)
        self.assertEqual(added,['added']);self.assertEqual(changed,['known']);self.assertEqual(fields(defs['known']),[['seclen','512'],['tracks','80']])
        self.assertIn('# Existing machine alias',result);self.assertIn('seclen 128 # inline attribution',result);self.assertIn('# Research provenance',result);self.assertIn('# Provisional model',result)
        self.assertEqual(defs['research'],catalogue.definitions(master)['research']);self.assertEqual(merge(result,curated,{},'2026-12-05')[0],result)
    def test_machine_rom_associations_are_updated_without_duplicates(self):
        master='diskdef known\n seclen 512\nend\n'
        row=dict(disk='system-a',archive_heading='Example machine',archive_description='CP/M ROM 1.2',catalogue_machine='Example',stored_verification=True,verification_path='_VERIFIED/known/system-a/VERIFICATION.json',effective_geometry={'offset':1024,'tracks':40})
        first,_,_=merge(master,master,{'known':[row]},'2026-12-05');second,_,_=merge(first,master,{'known':[row]},'2026-12-05')
        self.assertEqual(first,second);self.assertEqual(first.count('Disk system-a: '),1);self.assertIn('CP/M ROM 1.2',first);self.assertIn('not a global format correction',first)
        third,_,_=merge(second,master,{'known':[dict(row,archive_description='CP/M ROM 1.3')]},'2026-12-05');self.assertNotIn('CP/M ROM 1.2',third);self.assertIn('CP/M ROM 1.3',third)
if __name__=='__main__':unittest.main()
