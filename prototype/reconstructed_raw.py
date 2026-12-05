# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit, documented reconstruction export. RAW is published after its reports."""
import json
import os
from pathlib import Path
import tempfile


class ReconstructionError(ValueError):
    pass


def companions(destination):
    path=Path(destination)
    return Path(str(path)+'.recovery.json'),Path(str(path)+'.recovery.txt')


def publish(destination,data,report,cancelled=lambda:False):
    destination=Path(destination).absolute()
    if destination.suffix.lower()!='.raw':raise ReconstructionError('Choose a new .raw filename.')
    json_path,text_path=companions(destination)
    paths=(json_path,text_path,destination)
    if any(p.exists() or p.is_symlink() for p in paths):raise ReconstructionError('The RAW or one of its reports already exists. Choose a new filename.')
    text=['RECONSTRUCTED RAW — NOT AN INTACT ORIGINAL CAPTURE',
          'Original TD0/IMD preserved. Unavailable bytes were not recovered.',
          'Keep both .recovery.json and .recovery.txt beside this RAW file.',
          f"Source: {report['source']['path']}",f"Source SHA-256: {report['source']['sha256']}",
          f"Format: {report['format']}",f"RAW bytes: {len(data)}",f"RAW SHA-256: {report['raw']['sha256']}",
          'Output order: ascending cylinder, head 0, ascending recorded sector ID.',
          'Placeholder fill: 0x00. These bytes are synthetic, not recorded data.',
          'Placeholder locations (zero-based byte offsets):']
    for p in report['placeholders']:
        text.append(f"  Cylinder {p['address'][0]}, head {p['address'][1]}, sector ID {p['address'][2]}: offset {p['offset']} (0x{p['offset']:X}), {p['bytes']} bytes of 0x00.")
    text += [f"Intact files: {len(report['intact_files'])}; affected files: {len(report['capture']['blocked_files'])}.",
             'Affected files contain unknown data in this RAW and must not be treated as recovered.']
    for f in report['capture']['blocked_files']:text.append('  Affected file: '+f['name'])
    text += [f"Boot bytes fully recorded: {report['capture']['boot_complete']}.",
             'No claim of bootability or historical authenticity. See JSON for geometry, duplicate/excluded records, file hashes and the selected disk definition.']
    contents=((json.dumps(report,indent=2)+'\n').encode(),('\n'.join(text)+'\n').encode(),data)
    made=[]
    try:
        with tempfile.TemporaryDirectory(prefix='.cpmimage-reconstruct-',dir=destination.parent) as tmp:
            staged=[]
            for i,payload in enumerate(contents):
                p=Path(tmp)/str(i)
                with p.open('xb') as stream:stream.write(payload);stream.flush();os.fsync(stream.fileno())
                staged.append(p)
            # Publish documentation first, RAW last, exclusively and on the same filesystem.
            for p,target in zip(staged,paths):
                if cancelled():raise ReconstructionError('Reconstruction export cancelled.')
                os.link(p,target);made.append((target,target.stat().st_ino))
    except BaseException:
        for p,inode in reversed(made):
            if p.exists() and p.stat().st_ino==inode:p.unlink()
        raise
    return dict(destination=str(destination),report=str(json_path),notes=str(text_path),bytes=len(data),placeholders=len(report['placeholders']))
