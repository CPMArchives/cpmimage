# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile only the 11 peer groups in the frozen 615-entry research import."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import re

from assemble_kraemer_master import INPUTS, REPORT, SOURCE, checked
from compare_kraemer_catalogue import canonical, catalogue, master_sources, records, write_csv
from sync_diskdefs_master import fields


# These are source-definition aliases. Shared warnings still block operational use.
SEPARATE = {
    'ADV4': 'HOL1 has no older cross-reference and describes DSHD media. ADV4 and ZEND say DSDD.',
    'AMA1': 'AMA1 reports FlashFloppy bps=512 despite 1024-byte primary, cpmtools and LibDsk sectors. IMS2 reports bps=1024.',
    'AMS0': 'AMS0 and AMS4 describe different media and lack an older cross-reference. Check the PCW boot parameters.',
    'ATT1': 'ATT1 and OLI4 lack an older cross-reference. Check the two side ID ranges against the flattened RAW projection.',
    'IBX1': 'IBX1 and XER6 lack an older cross-reference. Compare independent OUTBACK captures for both machines.',
    'SHL1': 'WRE1 has no older cross-reference and describes 96 tpi. SUP2 and SHL1 say 48 tpi.',
}


def historical(text, code):
    match = re.search(r'^# 22disk-' + re.escape(code.lower()) + r' \| .*?(?=^# 22disk-|\Z)', text, re.M | re.S)
    if not match:
        return None, '', ''
    section = match[0]
    primary = dict(master_sources(section))[code]
    ref = re.search(r'^# SEE (\S+) ', section, re.M)
    return primary, ref[1] if ref else '', text.count('\n', 0, match.start()) + 1


def secondary(lines, code):
    """Compare both device exports, including sector size, rate and interleave."""
    headers = [i for i, line in enumerate(lines) if line.strip().lower() == f'[{code.lower()}]']
    if len(headers) != 2:
        raise ValueError('Unexpected secondary sections for ' + code)
    def settings(rows):
        result = []
        for line in rows:
            key, sep, value = line.partition('=')
            if sep and not line.lstrip().startswith('#') and key.strip() != 'description':
                result.append((key.strip(), value.strip()))
        if not result:
            raise ValueError('Empty secondary settings for ' + code)
        return result
    return settings(lines[headers[0]+1:headers[1]]), settings(lines[headers[1]+1:])


def reconcile(master, source, earlier, rows):
    blocks = catalogue.definitions(master)
    peers = {r['22DISK ID']: r for r in rows if r['Possible peers']}
    lines = source.splitlines()
    headings = list(records(source))
    evidence, history = {}, {}
    for i, (code, title, line, p, block, extra, warnings) in enumerate(headings):
        if code not in peers:
            continue
        end = headings[i+1][2]-1 if i+1 < len(headings) else len(lines)
        evidence[code] = (canonical(p), fields(block), *secondary(lines[line-1:end], code))
        prior, ref, location = historical(earlier, code)
        history[code] = (ref, location)
        row = peers[code]
        if (prior and canonical(prior) != canonical(p) or extra or int(row['Original line']) != line
                or fields(blocks[row['Workbench']]) != fields(block)
                or catalogue.digest(blocks[row['Workbench']]) != row['Definition SHA-256']):
            raise ValueError('Peer evidence changed for ' + code)

    aliases = defaultdict(list)
    targets = {}
    for code, row in peers.items():
        ref, _ = history[code]
        if (ref and ref in row['Possible peers'].split(', ') and evidence[ref] == evidence[code]
                and all(peers[ref][key] == row[key] for key in
                        ('Primary checks', 'Secondary warnings', 'Import diagnostics'))):
            targets[code] = ref
            aliases[ref].append(code)
    if len(peers) != 27 or len(targets) != 10 or len(aliases) != 8 or aliases.keys() & targets.keys():
        raise ValueError('Unexpected peer decisions, review the evidence before continuing')

    result = master.replace('# Appended 240 unmatched records', '# Initially appended 240 unmatched records', 1)
    result = result.replace('# See diskdefs-sources/', (
        '# Peer review 2026-12-14. Ten source IDs now share eight provisional definitions, leaving 605 blocks.\n'
        '# See diskdefs-sources/2026-12-14-peers/ for the decisions and the prior snapshot reference.\n'
        '# See diskdefs-sources/'), 1)
    report = []
    for code, row in peers.items():
        name = row['Workbench']
        original = blocks[name]
        group = sorted([code] + row['Possible peers'].split(', '))
        remaining = sorted({targets.get(k, k) for k in group})
        review = SEPARATE[group[0]] if len(remaining) > 1 else ''
        if code in targets:
            result = result.replace('\n' + original, '', 1)
        else:
            extra = []
            for alias in aliases.get(code, []):
                item = peers[alias]
                title = item['Earlier catalogue matches or source description']
                extra.append(f"# Source alias {alias} | {SOURCE} line {item['Original line']} | {title}")
                extra.append(f"# Historical link diskdefs.22disk line {history[alias][1]} | {alias} SEE {code}")
            updated = re.sub(r'^# Matching primary .*\n', ('# Review ' + review + '\n') if review else '',
                             original, count=1, flags=re.M)
            if extra:
                updated = updated.replace(catalogue.RESEARCH_HOLD, '\n'.join(extra) + '\n' + catalogue.RESEARCH_HOLD, 1)
            catalogue.import_definition(updated)
            result = result.replace(original, updated, 1)
        ref, location = history[code]
        decision = 'alias' if code in targets else 'shared' if code in aliases else 'separate'
        destination = peers[targets.get(code, code)]['Workbench']
        report.append([', '.join(group), code, row['Original line'], location, ref, decision, destination,
                       row['Earlier catalogue matches or source description'], review, row['Primary checks'],
                       row['Secondary warnings'], row['Definition SHA-256']])
    final = catalogue.definitions(result)
    if (set(final) != set(blocks) - {peers[k]['Workbench'] for k in targets}
            or any(fields(block) != fields(blocks[name]) for name, block in final.items())
            or '# Matching primary parameters' in result):
        raise ValueError('Unexpected master changes')
    for row in report:
        row.append(catalogue.digest(final[row[6]]))
    return result, sorted(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='Original 2026-12-14-kraemer archive')
    parser.add_argument('output', type=Path, help='New output directory')
    args = parser.parse_args()
    manifest = json.loads((REPORT/'assembly.json').read_text(encoding='utf-8'))
    master = checked(args.archive/'result/diskdefs-master', manifest['master_sha256'])
    source = checked(args.archive/'originals'/SOURCE, INPUTS[SOURCE]).replace('\r\n', '\n')
    old = checked(args.archive/'originals/diskdefs.22disk', INPUTS['diskdefs.22disk'])
    rows = csv.DictReader(checked(REPORT/'assembly.csv', manifest['assembly_sha256']).splitlines())
    result, report = reconcile(master, source, old, rows)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'diskdefs-master').write_bytes(result.encode())
    write_csv(args.output/'peers.csv', ['Peer group', 'ID', 'Kraemer line', 'Older line', 'Older SEE',
              'Decision', 'Workbench', 'Source description', 'Remaining question', 'Primary checks',
              'Secondary warnings', 'Before SHA-256', 'After SHA-256'], report)
    print(catalogue.digest(result))


if __name__ == '__main__':
    main()
