#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build metadata-only signatures corroborated by independent format folders."""
import argparse,json
from pathlib import Path
from collections import defaultdict

def build(root):
    signatures=defaultdict(set)
    for path in sorted(root.glob('*/*/VERIFICATION.json')):
        proof=json.loads(path.read_text())
        if not proof.get('coverage',{}).get('all_file_directory_and_boot_sectors_healthy'):continue
        if not proof.get('independent_checks'):continue
        for name,row in proof.get('file_hashes',{}).items():
            if not name.startswith('00') or not 1024<=row['bytes']<=65536:continue
            signatures[(name[2:].upper(),row['bytes'],row['sha256'])].add(str(path.parent.relative_to(root)))
    rows=[dict(name=n,bytes=size,sha256=digest,qualified_sources=sorted(sources))
          for (n,size,digest),sources in sorted(signatures.items()) if len({s.split('/')[0] for s in sources})>=2]
    return dict(schema_version=1,policy='Exact file hashes independently qualified in at least two format folders. Positive evidence only; absence does not reject a candidate or establish historical identity.',signatures=rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('verified',type=Path);parser.add_argument('output',type=Path);args=parser.parse_args()
    result=build(args.verified);args.output.write_text(json.dumps(result,indent=2)+'\n');print(len(result['signatures']),'corroborated signatures')
