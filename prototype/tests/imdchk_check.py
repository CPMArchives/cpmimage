# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with CPMWB_IMDCHK pointing to the newly built or packaged utility."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from imd_inspection_check import mixed_image

class ImdChkCheck(unittest.TestCase):
    def test_exit_status_and_payload_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            clean = Path(directory)/'clean.imd'
            clean.write_bytes(mixed_image())
            truncated = Path(directory)/'truncated.imd'
            truncated.write_bytes(mixed_image()[:-1])
            for label, args, expected in (
                ('clean', [str(clean)], 0),
                ('constraint', ['--cylinders','1',str(clean)], 1),
                ('masked constraint', ['--cylinders','1','--error-mask','0',str(clean)], 0),
                ('missing', [str(clean)+'missing'], -1),
                ('truncated', [str(truncated)], 1),
                ('masked truncation', ['--error-mask','0',str(truncated)], 0)):
                with self.subTest(label=label):
                    reply = subprocess.run([os.environ['CPMWB_IMDCHK'], *args], capture_output=True, text=True)
                    if expected == -1:
                        self.assertNotEqual(reply.returncode, 0)
                    else:
                        self.assertEqual(reply.returncode, expected, reply.stdout + reply.stderr)

if __name__ == '__main__': unittest.main()
