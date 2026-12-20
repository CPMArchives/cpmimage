# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the December 20 delta from private originals into a staging folder."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from assemble_kraemer_master import INPUTS, REPORT, SOURCE, checked, physical_notes
from compare_kraemer_catalogue import catalogue, compare, master_sources, physical, records

UPDATE = 'b3af250cec81fceea10ac1b94d834d168a73dac4519ede8b900462be221e2032'
BASE = 'd4eee6b29b11f4c876abba088b7c844d518142a914255f958c80a377d5548de6'
MARK = '\n# Workbench December 20, 2026 — Larry Kraemer update and EPC image investigation\n'
ADDED = {
    'BIG0': 'Same RAW settings as A1. FM LOW differs from A1 HIGH. Confirm rate.',
    'KRA1': 'EAGLE and COMPLEMENT required. 561 of 570 blocks specified. Confirm intentional limit.',
    'KRA2': 'COMPLEMENT required. 280 of 281 blocks specified. Confirm intentional limit.',
    'KRA2A': 'COMPLEMENT. 282 blocks exceed 273. Directory needs 3 blocks, mask reserves 2. Check skew and maxdir 191 versus 192 entries.',
    'KRA3': 'EAGLE and COMPLEMENT. 570 blocks exceed 562. Directory needs 15 blocks, mask reserves 2. Check CP/M 3 versus os 2.2.',
    'PLY1': 'Skew 0 differs from SIDE1. Offset 7680 equals three tracks.',
    'PLY2': '16 sectors versus title 10. 67 of 148 blocks. Check 64 versus 128 entries and offset 8192 versus 12288.',
    'PLY3': '16 sectors versus title 10. 67 blocks exceed 64. Check 1 versus 2 KiB blocks, 64 versus 128 entries and offset 8192 versus 12288.',
}
CHANGED = {'ADV7','AMS0','DEC1','ICL3','MAG1','OLY4','RML1','SCH1'}
SCOPY = {
    'AMS0': 'JOYCE (row 115) also has 175 blocks. Check media and PCW boot fields.',
    'ICL3': 'ICL-1 (row 105) also has 391 blocks. Check sector offset and CCP/M variant.',
    'SCH1': 'CPC-1 (row 43) reserves two tracks. CPC-3 (row 45) has 180 blocks. Check sector IDs.',
    'OLY3': 'OLYTEXT (row 189) has 312 blocks, one fewer than OLY3 specifies.',
    'OLY4': 'PEOPLE (row 218) also has 312 blocks. Check media and recording parameters.',
}
EPC = """
diskdef oer-epc-702
# Source Oettle & Reichler EPC, 001 and 004. CP/M 3 STAT and AUTODPB1.ASM format 1.
# Source checks docs/validation/v2.7-kraemer. Alternating tracks, sector IDs 1-9.
  seclen 512
  tracks 160
  sectrk 9
  blocksize 2048
  maxdir 128
  dirblks 2
  logicalextents 1
  skewtab 0,3,6,1,4,7,2,5,8
  boottrk 4
  os 3
end

diskdef oer-epc-780
# Source Oettle & Reichler EPC, 005, 006, 008 and 009. CP/M 3 STAT and AUTODPB1.ASM format 3.
# Source checks docs/validation/v2.7-kraemer. Alternating tracks, sector IDs 1-5. DSM 194.
  seclen 1024
  tracks 160
  sectrk 5
  blocksize 4096
  maxdir 128
  skew 1
  boottrk 4
  os 3
end
"""


def source(text):
    lines = text.splitlines()
    data = {}
    for code, title, line, params, block, extra, warnings in records(text):
        if code in data:
            raise ValueError(code)
        if code in ADDED:
            # A standalone COMPLEMENT and intervening notes occur in the Krause records.
            section = lines[line-1:lines.index('END', line)+1]
            params = physical('\n'.join(s for s in section if not s.startswith('#')))
            if 'COMPLEMENT' in section:
                params['complement'] = True
        data[code] = (title, line, params, block, extra)
    return data


def maximum_dsm(p):
    sectors = (p['cylinders']*p['sides']-p.get('OFS',0))*p['sectors']-p.get('SOFS',0)
    return sectors*p['size']//(128 << p['BSH'])-1


def stage(old, folder, output, helper):
    output.mkdir(parents=True, exist_ok=True)
    master = checked(folder/'diskdefs-master', BASE)
    frozen = json.loads(checked(folder/'diskdefs-provenance.json',
                                '8c567b7ba1193af4563864c195127696913cb6eb9353546d340a7c99ddd670ec'))
    if frozen['master_sha256'] != BASE:
        raise ValueError('Wrong base provenance')
    original = source(checked(old, INPUTS[SOURCE]))
    text = checked(folder/SOURCE, UPDATE)
    latest = source(text)
    if len(original) != 582 or latest.keys() != original.keys() | ADDED.keys():
        raise ValueError('Unexpected inventory')
    for code, (title, _, p, block, extra) in original.items():
        if code in CHANGED:
            p = dict(p, DSM=p['DSM']-1)
            if maximum_dsm(p) != p['DSM']:
                raise ValueError(code)
        new_title, _, new_p, new_block, new_extra = latest[code]
        if (title,p,block,extra) != (new_title,new_p,new_block,new_extra):
            raise ValueError('Unexpected change to '+code)

    blocks = catalogue.definitions(master)
    dav = blocks['22disk-dav1']
    if latest['ADV7'][2] != dict(master_sources(dav))['DAV1']:
        raise ValueError('ADV7 physical mismatch')
    # Compare the changed primary records and their RAW projections to all
    # pre-update definitions. Existing adjudications remain tied to the frozen base.
    sections = [s for s in re.split(r'(?=^(?:BEGIN|SYSTEM)[ \t])', text, flags=re.M)
                if s.startswith(('BEGIN ', 'SYSTEM ')) and s.split()[1] in CHANGED | ADDED.keys()]
    with TemporaryDirectory() as tmp:
        delta, _, _ = compare(master, ''.join(sections), helper, Path(tmp))
    if delta.keys() != CHANGED | ADDED.keys() or delta['ADV7']['targets'] != ['22disk-dav1']:
        raise ValueError('Unexpected delta or ADV7 mismatch')
    with (output/'delta.csv').open('w',newline='',encoding='utf-8') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['ID','Same native RAW layout before update','Maximum DSM','Review'])
        for code in sorted(delta):
            p = latest[code][2]
            maximum = maximum_dsm(p)
            writer.writerow([code,', '.join(delta[code]['raw']),maximum,ADDED.get(code,'')])

    baseline = {}
    for code in ('AMS0','ICL3','SCH1','OLY3'):
        name = '22disk-'+code.lower()
        old_block = blocks[name]
        baseline[name] = frozen['entries'][name]
        if code == 'OLY3':
            new = re.sub(r'^# (?:Source alias OLY4|Historical link .*OLY4 SEE OLY3).*\n', '', old_block, flags=re.M)
            new = new.replace('# Review DSM', '# Review OLY4 separated on December 20. OLY3 remains unchanged.\n# Review DSM')
        else:
            prior, current = original[code], latest[code]
            new = old_block.replace(f'line {prior[1]}, ID', f'line {current[1]}, ID')
            new = new.replace(f" DSM={prior[2]['DSM']} ", f" DSM={current[2]['DSM']} ")
            note = f"# Source December 20 DSM correction from {prior[2]['DSM']} to {current[2]['DSM']}. December 14 line {prior[1]}."
            new = re.sub(r'^# Review DSM gives .*', note, new, flags=re.M)
        new = new.replace('# Physical cylinders=', '# Source comparison SCopy340 — '+SCOPY[code]+'\n# Physical cylinders=')
        master = master.replace(old_block, new)
    master += MARK + '# Source SHA-256 '+UPDATE+'\n'
    for code in sorted(ADDED.keys() | {'OLY4'}):
        title, line, p, block, _ = latest[code]
        note = ADDED.get(code,'DSM 311 supersedes 312. Historical OLY3 link no longer agrees.')
        notes = [f'Source Larry Kraemer, 22DISK 1.45B, {SOURCE} line {line}, ID {code}',
                 'Source description '+title, 'Source December 20, 2026. See docs/validation/v2.7-kraemer.',
                 'Workbench research only. Provisional pending image qualification.',
                 *physical_notes(p), 'Review '+note]
        if code in SCOPY:
            notes.insert(3, 'Source comparison SCopy340 — '+SCOPY[code])
        master += '\ndiskdef 22disk-'+code.lower()+'\n'+''.join('# '+n+'\n' for n in notes)+block.split('\n',1)[1]
    master += EPC
    (output/'diskdefs-master').write_text(master, encoding='utf-8')
    entries = {**frozen['entries'], **frozen['layout_aliases']}
    decisions = {}
    for name, item in entries.items():
        dest = item.get('target', name)
        for alias in item.get('kraemer_aliases', []):
            decisions[alias] = ('research' if item.get('research_only') else 'equivalent', dest)
    for name, block in catalogue.definitions(master).items():
        match = re.search(r'^# Source Larry Kraemer, 22DISK .* ID (\S+)$', block, re.M)
        if match:
            decisions[match[1]] = ('research', name)
    decisions['ADV7'] = ('equivalent','22disk-dav1')
    notes = {
        '22disk-dav1': ('ADV7', 'ADV7 now agrees with DAV1 including DSM 384, both head sequences and the RAW layout.'),
        'rm-sd': ('RML1','RML1 now agrees on DSM 73. Repeated sector IDs still need inspection.'),
        'avatar-tc1': ('AVA1','AVA1 OUTBACK matches reference files on AVARTAR2 and AVATAR1A. Use explicit OUTBACK for these IMDs.'),
    }
    changes = {}
    for name, (code, note) in notes.items():
        item = entries[name]
        stale, = [s for s in item['source_notes'] if code in s]
        changes[name] = dict(definition_sha256=item['definition_sha256'], supersedes=stale,
                             note='Kraemer December 20 — '+note, aliases=['ADV7'] if code=='ADV7' else [])
        baseline[name] = {k:item[k] for k in ('source_notes','kraemer_aliases') if k in item}
    for filename, record in [('kraemer-20261214-snapshot.json',baseline),
                             ('diskdefs-kraemer-update.json',dict(source_sha256=UPDATE, entries=changes))]:
        (output/filename).write_text(json.dumps(record, indent=2, ensure_ascii=False)+'\n',encoding='utf-8')

    with (REPORT/'comparison.csv').open(encoding='utf-8') as rows:
        previous = {r['Source ID']:r for r in csv.DictReader(rows)}
    with (REPORT/'conflicts.csv').open(encoding='utf-8') as rows:
        flagged = {r['ID']:r['Flagged Workbench entries'] for r in csv.DictReader(rows)}
    counts = Counter()
    with (output/'reconciliation.csv').open('w',newline='',encoding='utf-8') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['ID','Line','Delta','Prior DSM','DSM','Disposition','Master or candidates','Description'])
        for code,(title,line,p,_,_) in latest.items():
            r = previous.get(code,{})
            candidate = flagged.get(code) or r.get('Name or source ID') or r.get('Same RAW parameters') or r.get('Related model','')
            decision, target = decisions.get(code,(r.get('Decision'),candidate))
            if decision not in ('research','equivalent','raw_only','conflict','review'):
                raise ValueError((code,decision))
            counts[decision] += 1
            delta = 'added' if code in ADDED else 'corrected' if code in CHANGED else 'unchanged'
            prior = original[code][2].get('DSM','') if code in original else ''
            writer.writerow([code,line,delta,prior,p.get('DSM',''),decision,target,title])
    print(counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('old','folder','output','helper'):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    stage(args.old,args.folder,args.output,args.helper.resolve())
