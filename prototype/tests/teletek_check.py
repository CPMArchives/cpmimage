# SPDX-License-Identifier: GPL-3.0-or-later
"""External historical captures: compare every extraction to Larry's padded RAW workflow.

The captures are not redistributed. See docs/validation/v2.3-investigation/teletek.md.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from imd_inspection import decode_imd,export_mixed_boot_view,ImdError

SOURCES={
 'tsysmstr':'6cad3963cea060cf22dc2009afd6596f998d7fba6c218b35810462a463622c5e',
 'tsysmtrc':'aef8c90f2332990678c81d2a104e6aa97eb0c196501eeb8bf98100afb7d4f2fe',
}
ORIGINAL='''diskdef tel1-original
 seclen 256
 tracks 77
 sectrk 26
 blocksize 2048
 maxdir 128
 skew 6
 boottrk 2
 os 2.2
end
'''

@unittest.skipUnless(os.environ.get('CPMWB_TELETEK_DIR'),'External Teletek captures not configured')
class TeletekCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request

    def result(self,op,**values):
        reply=self.request(op,**values)
        self.assertTrue(reply['ok'],reply)
        return reply['result']

    def test_both_captures_match_independent_full_file_extraction(self):
        fixtures=Path(os.environ['CPMWB_TELETEK_DIR'])
        records=[]
        for stem,expected in SOURCES.items():
            with self.subTest(capture=stem):
                td0=fixtures/(stem+'.td0');imd=fixtures/(stem+'.IMD')
                original=td0.read_bytes();capture=imd.read_bytes()
                self.assertEqual(hashlib.sha256(original).hexdigest(),expected)
                raw=self.directory/(stem+'.raw')
                subprocess.run([os.environ['CPMWB_IMDU'],str(imd),str(raw),'-B','-Q'],check=True,capture_output=True)
                geo=dict(sector_size=256,tracks=76,sectors_per_track=26,boot_sectors=26,offset=3328)
                payload=export_mixed_boot_view(decode_imd(capture),0,geo)
                self.assertEqual(payload,raw.read_bytes())
                oracle=self.directory/(stem+'-padded.raw');oracle.write_bytes(bytes(3328)+payload)
                definitions=self.directory/'diskdefs';definitions.write_text(ORIGINAL)
                env=dict(os.environ,CPMTOOLS_DISKDEFS=str(definitions))
                listing=subprocess.run([os.environ['CPMWB_CPMLS'],'-f','tel1-original',str(oracle)],env=env,cwd=self.directory,check=True,capture_output=True,text=True).stdout
                names=[line.strip().upper() for line in listing.splitlines() if line.strip() and not line.endswith(':')]
                inspected=self.result('inspect',image=str(imd),inspection_only=True)
                token=inspected['imd_inspection']['token']
                found=self.result('imd_detect_filesystems',inspection=token)
                self.assertIn('teletek-systemaster',[row['format'] for row in found['filesystems']])
                view=self.directory/(stem+'-view.raw')
                self.result('imd_prepare_view',inspection=token,head=0,format='teletek-systemaster',destination=str(view))
                self.assertEqual(view.read_bytes(),payload)
                opened=self.result('open',image=str(view),format='teletek-systemaster',container='raw')
                self.assertEqual(sorted(names),sorted(e['name'][2:] for e in opened['entries']))
                files=[]
                for index,entry in enumerate(opened['entries']):
                    out=self.directory/f'wb-{stem}-{index}.bin';ref=self.directory/f'cli-{stem}-{index}.bin'
                    self.result('export',session=opened['session'],name=entry['name'],destination=str(out))
                    subprocess.run([os.environ['CPMWB_CPMCP'],'-f','tel1-original',str(oracle),f"{int(entry['name'][:2])}:{entry['name'][2:]}",str(ref)],env=env,cwd=self.directory,check=True,capture_output=True)
                    self.assertEqual(out.read_bytes(),ref.read_bytes(),entry['name'])
                    files.append(dict(name=entry['name'],bytes=out.stat().st_size,sha256=hashlib.sha256(out.read_bytes()).hexdigest()))
                self.assertEqual(len(files),36)
                direct=self.result('open',image=str(td0),format='teletek-systemaster',container='td0')
                self.assertEqual(sorted(e['name'] for e in direct['entries']),sorted(e['name'] for e in opened['entries']))
                self.assertEqual(direct['geometry']['boot_sectors'],26)
                for index,entry in enumerate(direct['entries']):
                    out=self.directory/f'direct-{stem}-{index}.bin'
                    self.result('export',session=direct['session'],name=entry['name'],destination=str(out))
                    self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),next(f['sha256'] for f in files if f['name']==entry['name']))
                self.assertEqual(td0.read_bytes(),original)
                self.assertEqual(imd.read_bytes(),capture)
                records.append(dict(source=stem,source_sha256=expected,imd_sha256=hashlib.sha256(capture).hexdigest(),view_sha256=hashlib.sha256(payload).hexdigest(),files=files))
        if os.environ.get('CPMWB_TELETEK_REPORT'):
            Path(os.environ['CPMWB_TELETEK_REPORT']).write_text(json.dumps(records,indent=2)+'\n')

if __name__=='__main__':unittest.main(verbosity=2)
