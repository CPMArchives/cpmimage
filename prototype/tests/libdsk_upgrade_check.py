# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve explicitly mapped IMD modes across the LibDsk 1.5 LDBS backend."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from container_mapping import inspect_imd


class LibDskUpgradeCheck(unittest.TestCase):
    def test_all_explicit_imd_modes_and_payloads_roundtrip(self):
        helper = os.environ['CPMIMAGE_HELPER']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mapping = root / 'tracks.map'
            # 26 sectors exercises the upstream 250/300 kbps heuristic boundary.
            mapping.write_text(''.join(f'{mode} 0 {mode} 128 26 ' +
                ' '.join(map(str, range(1, 27))) + '\n' for mode in range(6)))
            expected = b''.join(bytes((mode, sector)) * 64 for mode in range(6) for sector in range(1, 27))
            raw, image, restored = root / 'input.raw', root / 'modes.imd', root / 'output.raw'
            raw.write_bytes(expected)
            for operation, target in [('mapped-write', raw), ('mapped-read', restored)]:
                result = subprocess.run([helper, operation, 'imd', str(mapping), str(target), str(image)], capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            inventory, _ = inspect_imd(image.read_bytes())
            self.assertEqual({c: t.mode for (c, h), t in inventory.items()}, {mode: mode for mode in range(6)})
            self.assertEqual(restored.read_bytes(), expected)


if __name__ == '__main__':
    unittest.main()
