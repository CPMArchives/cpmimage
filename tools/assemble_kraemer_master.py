# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the 2026-12-14 research import in a separate output directory.

Read the frozen inputs only. Never update a live master or the originals.
"""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from compare_kraemer_catalogue import ROOT, canonical, catalogue, records, write_csv
from sync_diskdefs_master import fields

REPORT = ROOT / 'docs/validation/v2.6-catalogue/kraemer'
INPUTS = {
    'diskdefs-master': '198cc66546500eec760a6f227fc5e5f641dd61bb10b35d026b45b3cc3fecb52d',
    'LKREGCPM2017145-exp-comp.txt': '0c1803f56f6fdd10548becbe5d0bccddb5251e41a13bf58e3a3e5f7f90fe1481',
    'diskdefs-consolidated': '91b12159fccfe029616332928f6d6a8b8f382d4551fbef51ef38b6985478c575',
    'diskdefs-2.24': '7e56c1dc8ab21200258ec86603a5f0322d2862e90800f22dd7e9c3102e11a2d5',
    'diskdefs.cpmtools': '22ec7d5f5c167dc5826de3c76a8945573690457fe9ce90ba0c46f9155e6a8471',
    'diskdefs.22disk': '566b88f6d23364f431cf5ca4100b6a7f86096bd26616ceabbb66b6c72df86f18',
    'diskdefs-merge-report.txt': '9e39b379a3fb94d83db1a29e90c07d22e079f5f417ac15151999c8811de1dbfd',
}
SOURCE = 'LKREGCPM2017145-exp-comp.txt'
COMPARISON = 'fddc2fdf123a1e088c5a8a60e6221b58148736e54b4ed7e7e84bdebf1e4e0451'


def checked(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'Input differs from the December 14 snapshot: {path}')
    return raw.decode('utf-8')


def positions(text):
    return {line.split()[1]: i for i, line in enumerate(text.splitlines(), 1)
            if line.split()[:1] == ['diskdef']}


def physical_notes(p):
    if not p:
        return
    yield 'Physical ' + ' '.join(f'{k}={v}' for k, v in p.items() if k.islower() and not isinstance(v, dict))
    yield 'DPB ' + ' '.join(f'{k}={v}' for k, v in p.items() if k.isupper())
    for side in range(1, p['sides'] + 1):
        data = p[f'side{side}']
        yield f"SIDE{side} head={data['head']} sectors=" + ','.join(map(str, data['sectors']))


def assemble(inputs, decisions):
    master = inputs['diskdefs-master']
    original = catalogue.definitions(master)
    history = {key: catalogue.definitions(inputs[key], bundled=True)
               for key in ('diskdefs-consolidated', 'diskdefs-2.24', 'diskdefs.cpmtools', 'diskdefs.22disk')}
    index = []
    lines = positions(master)
    for name, block in original.items():
        source = next((k for k in ('diskdefs-2.24', 'diskdefs.cpmtools', 'diskdefs.22disk')
                       if name in history[k]), '')
        lineage = []
        for key in (source, 'diskdefs-consolidated'):
            if key and name in history[key]:
                relation = 'same directives' if fields(history[key][name]) == fields(block) else 'directives changed'
                lineage.append(f'{key} ({relation})')
        ids = re.findall(r'^# Index \d+; source offset \S+; source ID (\S+)', block, re.M)
        index.append([name, 'retained', 'diskdefs-master', lines[name], ', '.join(ids),
                      ' | '.join(lineage) or 'Workbench addition after consolidation', catalogue.digest(block),
                      '', '', '', ''])

    selected = [row for row in records(inputs[SOURCE].replace('\r\n', '\n'))
                if decisions[row[0]]['Decision'] == 'unmatched']
    if len(selected) != 240 or {r[0] for r in selected} != {k for k, v in decisions.items() if v['Decision'] == 'unmatched'}:
        raise ValueError('Unexpected source selection')
    groups = defaultdict(list)
    for code, _, _, p, block, *_ in selected:
        if p:
            groups[json.dumps([canonical(p), fields(block)], sort_keys=True)].append(code)
    peers = {code: [other for other in group if other != code]
             for group in groups.values() if len(group) > 1 for code in group}

    additions = [
        '\n# Workbench assembly 2026-12-14. The preceding 375 definitions are unchanged.\n',
        f"# Original diskdefs-master SHA-256 {INPUTS['diskdefs-master']}\n",
        f'# Larry Kraemer supplied {SOURCE} (22DISK 1.45B, revised 2026-12-13).\n',
        f'# Attachment SHA-256 {INPUTS[SOURCE]}\n',
        '# Appended 240 unmatched records as provisional research. Retained all cpmtools directives.\n',
        '# The 205 equivalents remain aliases. The 69 conflicts, 20 review and 48 RAW-only matches remain separate.\n',
        '# See diskdefs-sources/2026-12-14-kraemer/ for originals, assembly.csv and comparison.csv.\n',
    ]
    for code, title, line, p, block, extra, secondary in selected:
        decision = decisions[code]
        if int(decision['Line']) != line or decision['Secondary cylinder warnings'] != ' | '.join(secondary):
            raise ValueError('Source record changed: ' + code)
        name = '22disk-' + code.lower()
        heading, body = block.split('\n', 1)
        if heading != 'diskdef ' + code.lower():
            raise ValueError('Unrecognized heading ' + heading)
        diagnostics = [d.message for d in catalogue.import_definition(block).diagnostics]
        notes = [f'Source Larry Kraemer, 22DISK 1.45B, {SOURCE} line {line}, ID {code}',
                 'Source description ' + title,
                 'Workbench research only. Provisional pending image qualification.',
                 *physical_notes(p)]
        notes.extend('Review ' + item for item in decision['Source checks'].split(' | ') if item)
        notes.extend('Secondary projection ' + warning for warning in secondary)
        notes.extend('Import diagnostic ' + issue for issue in diagnostics)
        if extra:
            notes.append('Separate draft excluded from this definition ' + ', '.join(extra))
        similar = ', '.join(peers.get(code, []))
        if similar:
            notes.append('Matching primary parameters and directives to review with ' + similar)
        text = f'diskdef {name}\n' + ''.join('# ' + note + '\n' for note in notes) + body
        catalogue.import_definition(text)  # Enforce the editor's byte limits including comments.
        if fields(text) != fields(block):
            raise ValueError('Changed directives for ' + code)
        additions.append('\n' + text)
        index.append([name, 'provisional research', SOURCE, line, code, title, catalogue.digest(text),
                      ' | '.join(diagnostics), decision['Source checks'], decision['Secondary cylinder warnings'], similar])
    result = master + ''.join(additions)
    blocks = catalogue.definitions(result)
    if len({name.casefold() for name in blocks}) != 615 or len(result.encode()) > catalogue.MAX_CATALOGUE_BYTES:
        raise ValueError('Unexpected catalogue size or name collision')
    return result, index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('originals', type=Path)
    parser.add_argument('output', type=Path, help='New directory for the reconstructed master and reports')
    args = parser.parse_args()
    inputs = {key: checked(args.originals / key, value) for key, value in INPUTS.items()}
    rows = csv.DictReader(checked(REPORT / 'comparison.csv', COMPARISON).splitlines())
    result, index = assemble(inputs, {row['Source ID']: row for row in rows})
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'diskdefs-master').write_bytes(result.encode())
    report = args.output / 'assembly.csv'
    write_csv(report, ['Workbench', 'Treatment', 'Original file', 'Original line', '22DISK ID',
                       'Earlier catalogue matches or source description', 'Definition SHA-256',
                       'Import diagnostics', 'Primary checks', 'Secondary warnings', 'Possible peers'], index)
    manifest = dict(date='2026-12-14', originals=INPUTS, comparison_sha256=COMPARISON,
                    assembly_sha256=sha256(report.read_bytes()).hexdigest(),
                    master_sha256=catalogue.digest(result), retained=375, provisional_added=240)
    (args.output / 'assembly.json').write_bytes((json.dumps(manifest, indent=2)+'\n').encode())
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
