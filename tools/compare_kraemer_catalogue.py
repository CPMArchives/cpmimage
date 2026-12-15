# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the 22DISK and cpmtools sections of a local Kraemer export with the master.

Never execute the input or install a definition. Only the alias ledger is
consumed by the catalogue builder. Review files include unmatched records.
"""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'prototype'))
import catalogue


def slots(count, step):
    """cpmtools advances by step, then advances by one past occupied slots."""
    result = []
    pos = 0
    for _ in range(count):
        while pos in result:
            pos = (pos + 1) % count
        result.append(pos)
        pos = (pos + step) % count
    return result


def geometry(text, helper, directory):
    parsed = catalogue.import_definition(text)
    errors = [d.message for d in parsed.diagnostics if d.code != 'noncanonical_offset']
    if errors:
        return {}, errors
    (directory / 'diskdefs').write_text(text, encoding='utf-8')
    name, = catalogue.definitions(text)
    result = subprocess.run([helper, 'describe', name], cwd=directory, capture_output=True, timeout=10)
    if result.returncode:
        return {}, ['Native helper rejected definition']
    g = json.loads(result.stdout)
    if not g.pop('ok'):
        return {}, ['Invalid geometry']
    g.pop('v')
    step = g.pop('skew')
    count = g['sectors_per_track']
    if not 0 < count <= 256:
        return {}, ['Unsupported sectors per track']
    g['skew_table'] = g['skew_table'] or slots(count, step)
    if sorted(g['skew_table']) != list(range(count)):
        return {}, ['Invalid sector permutation']
    return g, []


def master_sources(block):
    """Preserve individual source records even when one diskdef has several aliases."""
    for section in re.split(r'^# Index \d+; source offset \S+; source ID ', block, flags=re.M)[1:]:
        code = section.splitlines()[0].strip()
        m = re.search(r'^# Physical: (\d+) cylinders; (\d+) sides; (\d+) sectors/track; '
                      r'(\d+) bytes/sector; (\w+),(\w+); ORDER (\w+)', section, re.M)
        if not m:
            raise ValueError('Unreadable physical record ' + code)
        fields = dict(zip(('cylinders', 'sides', 'sectors', 'size'), map(int, m.groups()[:4])))
        fields.update(encoding=m[5], rate=m[6], order=m[7])
        dpb = re.search(r'^# DPB: (BSH=.*)', section, re.M)[1]
        fields.update({k: int(v) for k, v in re.findall(r'(\w+)=(\d+)', dpb)})
        boot = re.search(r'^# Boot: boottrk=(\d+); .* SKEW=(\S+)', section, re.M)
        fields.update(OFS=int(boot[1]), interleave=boot[2], skip='# NOTE: SKIP:' in section,
                      complement='complemented bytes require preprocessing' in section)
        for side in range(1, fields['sides']+1):
            fields[f'side{side}'] = json.loads(re.search(rf'^# SIDE{side}: (.*)', section, re.M)[1])
        yield code.upper(), fields


def number(token):
    return int(token[:-1], 16) if token.upper().endswith('H') else int(token)


def physical(section):
    header = re.sub(r',\s*\n\s*(?=\d)', ',', section.split('\n#', 1)[0])
    rows = {parts[0]: parts[1:] for line in header.splitlines()
            if (parts := line.replace(',', ' ').split())}
    if 'END' not in rows:
        return {}
    c, density = rows['CYLINDERS'], rows['DENSITY']
    fields = dict(cylinders=int(c[0]), sides=int(c[2]), sectors=int(c[4]), size=int(c[5]),
                  encoding=density[0], rate=density[1], order=' '.join(rows.get('ORDER', ['UNSPECIFIED'])),
                  interleave=c[c.index('SKEW')+1] if 'SKEW' in c else 'unspecified',
                  skip='SKIP' in c, complement='COMPLEMENT' in density)
    for side in range(1, fields['sides']+1):
        nums = list(map(number, rows[f'SIDE{side}']))
        fields[f'side{side}'] = dict(head=nums[0], sectors=nums[1:])
    values = ['BSH'] + rows['BSH']
    fields.update({k: number(v) for k, v in zip(values[::2], values[1::2], strict=True)})
    return fields


def records(text):
    """A header can have more than one cpmtools variant, e.g. HEA4 and H8D."""
    headers = list(re.finditer(r'^(BEGIN|SYSTEM)[ \t]+(\S+)[ \t]+(.*)', text, re.M))
    for i, h in enumerate(headers):
        source = text[h.start():headers[i+1].start() if i+1 < len(headers) else len(text)]
        defs = catalogue.definitions('\n'.join(re.findall(r'^diskdef .*?^end\b[^\n]*', source, re.M|re.S)))
        code = h[2].upper()
        block = defs.pop(code.lower())
        params = physical(source)
        warnings = []
        # The secondary exports can count logical tracks as cylinders.
        # Keep these separate from equivalence of the primary definitions.
        if params:
            for section, key in [('LibDsk', 'cylinders'), ('FlashFloppy', 'cyls')]:
                m = re.search(rf'^{key}\s*=\s*(\d+)', source, re.M)
                if m and int(m[1]) != params['cylinders']:
                    warnings.append(f"{section} {key}={m[1]}, primary={params['cylinders']}")
        yield code, h[3].strip(), text.count('\n', 0, h.start())+1, params, block, sorted(defs), warnings


def differences(left, right):
    return {key: [left.get(key), right.get(key)] for key in sorted(left.keys() | right.keys())
            if left.get(key) != right.get(key)}


def consistency(p, g):
    """Independent checks on the primary 22DISK record versus its RAW projection."""
    if not p:
        return ['Missing 22DISK parameters']
    if not g:
        return ['RAW comparison unavailable']
    findings = []
    size = p['size']
    n = p['sectors']
    if p.get('OFS') is None or p['skip'] or p['complement'] or p['order'] not in ('SIDES', 'UNSPECIFIED'):
        findings.append('Requires explicit layout or transform')
    if p['sides'] == 2 and p['order'] == 'UNSPECIFIED':
        findings.append('Unknown traversal')
    expected = dict(sector_size=size, sectors_per_track=n, tracks=p['cylinders']*p['sides'],
                    block_size=128 << p['BSH'], directory_entries=p['DRM']+1,
                    extent_factor=p['EXM']+1, offset=0)
    if 'OFS' in p:
        expected['boot_sectors'] = p['OFS'] * n
    for side in range(1, p['sides']+1):
        ids = p[f'side{side}']['sectors']
        if len(ids) != n or sorted(ids) != list(range(min(ids), min(ids)+n)):
            findings.append(f'Nonuniform SIDE{side}')
        elif [i-min(ids) for i in ids] != g['skew_table']:
            findings.append(f'SIDE{side} differs from RAW skew')
    findings += [f'{key} differs from 22DISK' for key in expected if g[key] != expected[key]]
    if p['BLM'] != (1 << p['BSH'])-1:
        findings.append('BSH/BLM mismatch')
    blocks = (g['tracks']*g['sectors_per_track']-g['boot_sectors'])*g['sector_size']//g['block_size']
    if blocks != p['DSM'] + 1:
        findings.append(f"DSM gives {p['DSM']+1} blocks, RAW gives {blocks}")
    if not 1 <= g['directory_blocks'] <= 16 or (p['AL0'] << 8 | p['AL1']) != (65536 - (1 << (16-g['directory_blocks']))):
        findings.append('Directory allocation mask differs')
    return findings


# Candidate links from the machine and media descriptions in the master.
# Useful for finding discrepancies in entries without an old source ID.
# No name or model match is sufficient to merge an entry.
RELATED = {
    'ALS1': 'alspa-acidos', 'CDC1': 'cdc-110', 'EAG2': 'eagle-iii-dsqd',
    'MUL1': 'multitech-mic540', 'NCR1': 'ncr-dmv-cpm80', 'OTR1': 'otrona-attache-380',
    'P110': 'p112-old', 'SAN1': 'sanyo-mbc1000', 'TEL1': 'teletek-systemaster',
    'TEL4': 'televideo-802', 'XER3': 'xerox820ii-ssdd', 'ZOR1': 'zorba-dsdd',
}


def canonical(p):
    # There is only one possible head traversal on a one-sided disk.
    if p.get('sides') == 1 and p['order'] in ('SIDES', 'UNSPECIFIED'):
        return dict(p, order='single')
    return p


def compare(master, text, helper, directory):
    source_map, by_id, titles = defaultdict(list), defaultdict(list), defaultdict(list)
    def normalized(title):
        return re.sub('[^a-z0-9]', '', title.lower())
    layouts, issues, sources = {}, {}, {}
    for name, block in catalogue.definitions(master).items():
        layouts[name], issues[name] = geometry(block, helper, directory)
        sources[name] = dict(master_sources(block))
        by_id[name.lower().removeprefix('22disk-').upper()].append(name)
        for title in re.findall(r'^# 22disk-\S+ \| (.*)', block, re.M|re.I):
            titles[normalized(title)].append(name)
        for code in sources[name]:
            source_map[code].append(name)
    report = {}
    for code, title, line, p, block, extra, secondary in records(text):
        if code in report:
            raise ValueError('Duplicate source ID ' + code)
        # Compare the cpmtools portion even when the source carries physical
        # extensions. Do not silently accept the resulting projection.
        extensions = re.findall(r'^[ \t]*(?:secbase|sides|datarate|fm)\b[^\n]*', block, re.M)
        for extension in extensions:
            block = block.replace(extension + '\n', '', 1)
        g, diagnostics = geometry(block, helper, directory)
        findings = diagnostics + consistency(p, g)
        for extension in extensions:
            parts = extension.split()
            if (len(parts) == 2 and parts[0] == 'secbase' and p
                    and all(min(p[f'side{h}']['sectors']) == int(parts[1]) for h in range(1, p['sides']+1))):
                continue
            findings.append('Review physical directive ' + extension.strip())
        direct = set(source_map[code]) | set(by_id[code]) | set(titles[normalized(title)])
        raw = {name for name, other in layouts.items() if g and other == g}
        same = {name for name, variants in sources.items()
                if p and any(canonical(p) == canonical(other) for other in variants.values())}
        related = {RELATED[code]} if RELATED.get(code) in layouts else set()
        matches = sorted(raw & same)
        details = {}
        for name in sorted(direct | same | related):
            baseline = sources[name].get(code)
            details[name] = dict(raw=differences(layouts[name], g) if g and layouts[name] else None,
                                 physical=differences(canonical(baseline), canonical(p)) if baseline and p else None,
                                 master_issues=issues[name])
        # A named source must itself agree. Identical projections under other
        # names cannot erase a discrepancy in the named source.
        targets = sorted(direct & set(matches)) if direct else matches
        if (targets and not findings and direct <= raw
                and not any(d['physical'] for d in details.values())):
            status = 'merged'
        elif any(d['raw'] or d['physical'] for d in details.values()):
            status = 'conflict'
        elif direct or same or related:
            status = 'review'
        elif raw:
            status = 'raw_only'
        else:
            status = 'unmatched'
        report[code] = dict(status=status, title=title, line=line, named=sorted(direct), raw=sorted(raw),
                            physical=sorted(same), differences=details, findings=findings, additional=extra,
                            targets=targets if status == 'merged' else [], secondary=secondary,
                            related=sorted(related), traversal=p.get('order', 'unknown'))
    return report, layouts, issues


def changes(row):
    for name, diff in row['differences'].items():
        for layer in ('raw', 'physical'):
            for field, (old, new) in (diff[layer] or {}).items():
                yield f'{name} {layer}.{field} {old} → {new}'
        for issue in diff['master_issues']:
            yield f'{name} {issue}'


def write_csv(path, header, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(header)
        for row in rows:
            # These reports may be opened as spreadsheets.
            writer.writerow(["'" + cell if isinstance(cell, str) and cell.startswith(('=', '+', '-', '@'))
                             else cell for cell in row])


def export(master, source, report, layouts, issues, output, ledger):
    blocks = catalogue.definitions(master)
    output.mkdir(parents=True, exist_ok=True)
    aliases, flags, matches, named = (defaultdict(list) for _ in range(4))
    crosswalk, review = [], []
    for code, row in sorted(report.items()):
        for name in row['targets']:
            aliases[name].append(code)
        for name in row['raw']:
            matches[name].append(code)
        for name in set(row['named'] + row['related']):
            named[name].append(code)
        for name, diff in row['differences'].items():
            if diff['raw'] or diff['physical']:
                flags[name].append(code)
        values = [code, row['status'], row['line'], row['title'], row['traversal'],
                  ', '.join(row['targets']), ', '.join(row['named']), ', '.join(row['related']),
                  ', '.join(row['raw']), ', '.join(row['physical']), ' | '.join(changes(row)),
                  ' | '.join(row['findings']), ' | '.join(row['secondary']), ', '.join(row['additional'])]
        crosswalk.append(values)
        if row['status'] in ('conflict', 'review') or any(changes(row)):
            review.append(values)
    header = ['Source ID', 'Decision', 'Line', 'Description', 'Order', 'Merged into', 'Name or source ID',
              'Related model', 'Same RAW parameters', 'Same primary parameters', 'Master → Kraemer',
              'Source checks', 'Secondary cylinder warnings', 'Additional drafts']
    write_csv(output/'comparison.csv', header, crosswalk)
    write_csv(output/'investigate.csv', header, review)
    write_csv(output/'master.csv', ['Workbench', 'Merged sources', 'Review differences', 'Name or model',
              'Same RAW parameters', 'Master findings'], (
        [name, ', '.join(aliases.get(name, [])), ', '.join(flags.get(name, [])),
         ', '.join(named.get(name, [])), ', '.join(matches.get(name, [])), ' | '.join(issues[name])]
        for name in sorted(layouts)))
    source_hash = sha256(source.read_bytes()).hexdigest()
    entries = {}
    for name in sorted(aliases.keys() | flags.keys()):
        entries[name] = dict(definition_sha256=catalogue.digest(blocks[name]),
                             aliases=aliases.get(name, []), investigate=flags.get(name, []))
    data = dict(schema_version=1, source=source.name, source_sha256=source_hash,
                master_sha256=sha256(master.encode()).hexdigest(), entries=entries)
    ledger.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(master=len(blocks), records=len(report),
                          counts=Counter(row['status'] for row in report.values()),
                          merged_into=len(aliases), pairs=sum(map(len, aliases.values())),
                          investigation_rows=len(review),
                          warnings=sum(bool(row['secondary']) for row in report.values())), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--ledger', type=Path, required=True)
    parser.add_argument('--master', type=Path, required=True, help='Original pre-import master')
    args = parser.parse_args()
    master = args.master.read_text(encoding='utf-8')
    if catalogue.RESEARCH_HOLD in master:
        parser.error('Use the pre-import master so the source cannot match its own additions.')
    with tempfile.TemporaryDirectory() as tmp:
        report, layouts, issues = compare(master, args.source.read_text(encoding='utf-8-sig'),
                                         args.helper.resolve(), Path(tmp))
    if not report:
        parser.error('No source records found')
    export(master, args.source, report, layouts, issues, args.output, args.ledger)


if __name__ == '__main__':
    main()
