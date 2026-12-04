# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib,json
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reconstructed_raw import publish,companions,ReconstructionError

class ReconstructedRawCheck(unittest.TestCase):
    def test_documented_export_preserves_existing_outputs_and_rolls_back_cancellation(self):
        data=b'K'*128+bytes(128)
        report=dict(source=dict(path='original.td0',sha256='a'*64),format='example',raw=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)),placeholders=[dict(address=[0,0,2],offset=128,bytes=128,fill_byte=0)],intact_files={'00FILE.COM':'b'*64},capture=dict(blocked_files=[],boot_complete=True))
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'reconstructed.raw';result=publish(dest,data,report)
            self.assertEqual(dest.read_bytes(),data);self.assertEqual(json.loads(Path(result['report']).read_text()),report);self.assertIn('offset 128',Path(result['notes']).read_text());self.assertIn('synthetic',Path(result['notes']).read_text())
            before={p:p.read_bytes() for p in (dest,*companions(dest))}
            with self.assertRaises(ReconstructionError):publish(dest,b'changed',report)
            self.assertEqual({p:p.read_bytes() for p in before},before)
            other=Path(tmp)/'cancelled.raw';calls=0
            def cancel():
                nonlocal calls
                calls+=1
                return calls==3
            with self.assertRaises(ReconstructionError):publish(other,data,report,cancel)
            self.assertFalse(any(p.exists() for p in (other,*companions(other))))
            self.assertFalse(list(Path(tmp).glob('.cpmimage-reconstruct-*')))

if __name__=='__main__':unittest.main()
