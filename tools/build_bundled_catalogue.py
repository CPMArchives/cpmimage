# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate runtime definitions and evidence metadata without modifying the master.

Unknown directives are retained as research material, never silently ignored.
The native cpmtools helper must accept each executable definition.
"""
import argparse, hashlib, json, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'prototype'))
import catalogue
from compare_kraemer_catalogue import slots
from layout_aliases import reviewed


def active(text):
    return [re.split(r'[#;]', line, maxsplit=1)[0].split()
            for line in text.splitlines() if re.split(r'[#;]', line, maxsplit=1)[0].split()]


def check_raw_pairs(pairs, blocks):
    """Only explicitly reviewed, separately named presets can share RAW settings."""
    seen = set()
    for pair in pairs:
        members = pair['members']
        if len(members) != 2 or seen.intersection(members):
            raise ValueError(f"Invalid RAW pair {pair['group']}")
        for name, item in members.items():
            if name not in blocks or catalogue.digest(blocks[name]) != item['definition_sha256']:
                raise ValueError(f'Review the RAW pairing for {name} again.')
        left, right = members
        if active(blocks[left])[1:] != active(blocks[right])[1:]:
            raise ValueError(f'Different RAW settings for {left} and {right}.')
        seen.update(members)
    return seen


def raw_evidence(text, rows):
    """Use only reviewed RAW checks bound to this exact catalogue revision."""
    for row in rows:
        if (row.get('definition_sha256') != catalogue.digest(text)
                or not all(re.fullmatch(r'[0-9a-f]{64}', row.get(k, ''))
                           for k in ('raw_sha256', 'boot_sha256'))
                or not all(row.get(k, 0) > 0 for k in ('boot_bytes', 'files', 'file_bytes'))
                or not row.get('verification_path') or not (row.get('url') or row.get('collection_path'))):
            continue
        if not row.get('url') and not all(re.fullmatch(r'[0-9a-f]{64}', row.get(k, ''))
                                          for k in ('imd_sha256', 'manifest_sha256')):
            continue
        yield dict(row, collection_path=row.get('url') or row['collection_path'])


def container_checks(entries, checks, controls):
    """Attach only reviewed synthetic results, independently of historical status."""
    fixtures = {}
    for row in controls:
        if row.get('trimmed'):
            continue
        if row['format'] in fixtures:
            raise ValueError(f"Duplicate container control for {row['format']}.")
        fixtures[row['format']] = row
    for name, record in checks.items():
        entry, fixture = entries.get(name), fixtures.get(name)
        if (not entry or not entry['executable'] or not fixture
                or not isinstance(record, dict) or not {'raw', 'imd'}.intersection(record)
                or record.get('definition_sha256') != entry['definition_sha256']
                or record.get('fixture') != fixture['file']
                or set(record) - {'definition_sha256', 'fixture', 'raw', 'imd'}):
            raise ValueError(f'Review the container checks for {name} again.')
        coverage = {}
        for kind in ('raw', 'imd'):
            if kind not in record:
                continue
            row = record[kind]
            if (not isinstance(row, dict)
                    or set(row) - {'source_sha256', 'exported_sha256', 'saved_sha256', 'write_mapping'}
                    or not isinstance(row.get('source_sha256'), str)
                    or not re.fullmatch(r'[0-9a-f]{64}', row['source_sha256'])
                    or row.get('exported_sha256') != fixture['export_sha256']):
                raise ValueError(f'Invalid {kind} read evidence for {name}.')
            coverage[kind] = dict(read='synthetic')
            if 'saved_sha256' in row or 'write_mapping' in row:
                mappings = ('default', 'explicit_alt') if kind == 'imd' else ('default',)
                if (row.get('write_mapping') not in mappings
                        or not isinstance(row.get('saved_sha256'), str)
                        or not re.fullmatch(r'[0-9a-f]{64}', row['saved_sha256'])
                        or row['saved_sha256'] == row['source_sha256']):
                    raise ValueError(f'Invalid {kind} save evidence for {name}.')
                coverage[kind]['write'] = row['write_mapping']
        entry['container_checks'] = coverage


def historical_writes(entries, checks):
    """Summarize reviewed round trips without authorizing writes on other disks."""
    seen = set()
    for name, proof in checks.items():
        entry = entries.get(name)
        captures = proof.get('captures', {})
        if (not entry or not entry['executable']
                or (proof.get('mapping') == 'alternating' and entry['status'] != 'image_verified')
                or proof.get('definition_sha256') != entry['definition_sha256']
                or proof.get('mapping') not in ('alternating', 'explicit_outback') or not captures):
            raise ValueError(f'Review the historical write checks for {name} again.')
        for capture, result in captures.items():
            if (not all(re.fullmatch(r'[0-9a-f]{64}', result.get(k, ''))
                        for k in ('raw_sha256','imd_sha256','saved_raw_sha256',
                                  'saved_imd_sha256','exported_sha256'))
                    or any(result[k] == result['saved_'+k] for k in ('raw_sha256','imd_sha256'))
                    or result['imd_sha256'] in seen):
                raise ValueError(f'Invalid historical write evidence for {capture}.')
            seen.add(result['imd_sha256'])
        entry['historical_writes'] = dict(mapping=proof['mapping'], captures=sorted(captures))


def reading_profiles(entries, ledger):
    """Compile reviewed traversal evidence, bound to the exact definition revision."""
    profiles = {}
    for name, record in ledger.items():
        if (not entries[name]['executable'] or entries[name]['definition_sha256'] != record['definition_sha256']
                or record['order'] not in ('alternating', 'outback') or not record['references']):
            raise ValueError(f'Review the historical reading profile for {name} again.')
        for ref in record['references']:
            if (not all(re.fullmatch(r'[0-9a-f]{64}', ref[k]) for k in ('boot_sha256', 'manifest_sha256'))
                    or ref['files'] < 1 or ref['boot_bytes'] < 1):
                raise ValueError(f'Invalid reading evidence for {name}.')
        profiles[name] = record
    return profiles


def verified_captures(entries, associations, records):
    """Bind private verification results to the reviewed revision and source bytes."""
    index = {}
    for fmt, group in records.items():
        revision = group['definition_sha256']
        if not entries[fmt]['executable'] or entries[fmt]['definition_sha256'] != revision:
            raise ValueError(f'Review the verified captures for {fmt} again.')
        disks = {r['disk']: r for r in associations.get(fmt, [])}
        for name, row in group['disks'].items():
            sources = row['sources']
            if row['reference'] == 'independent-allocation':
                # The headered MYZ80 sample has no TD0 association.
                if fmt != 'myz80' or set(sources) != {'raw'} or row['raw_view'].get('header') != 256:
                    raise ValueError(f'Unexpected independent capture for {fmt}.')
                association = {}
                expected = 'independent-allocation'
            else:
                association = disks[name]
                expected = association.get('verification_sha256') or 'cross-container'
                if len(sources) < 2:
                    raise ValueError(f'Missing companion evidence for {fmt}/{name}.')
            if (row['reference'] != expected or row['files'] < 1 or row['boot_bytes'] < 0
                    or not sources.keys() <= {'raw', 'imd', 'td0'}
                    or ('td0' in sources and sources['td0'] != association['td0_sha256'])
                    or not all(re.fullmatch('[0-9a-f]{64}', sha) for sha in
                               [row['manifest_sha256'], row['boot_sha256'], *sources.values()])):
                raise ValueError(f'Invalid verification record for {fmt}/{name}.')
            for kind, sha in sources.items():
                proof = dict(format=fmt, definition_sha256=revision, container=kind,
                             files=row['files'], manifest_sha256=row['manifest_sha256'],
                             boot_bytes=row['boot_bytes'], boot_sha256=row['boot_sha256'])
                if kind == 'raw' and 'raw_view' in row:
                    view = row['raw_view']
                    allowed = {'order', 'tracks', 'offset', 'paired_cylinders', 'header',
                               'excluded_span', 'terminal_sample_source'}
                    if (not view.keys() <= allowed
                            or view['order'] not in ('alternating', 'side_major', 'as_stored')
                            or not 0 < view.get('tracks', 1) <= 1024 or view.get('offset', 0) < 0
                            or ('header' in view and expected != 'independent-allocation')
                            or ('terminal_sample_source' in view and view['terminal_sample_source'] != sources['td0'])
                            or ('excluded_span' in view and (len(view['excluded_span']) != 2
                                                            or min(view['excluded_span']) <= 0))
                            or ('paired_cylinders' in view and (view['order'] != 'side_major'
                                    or not 0 < 2 * view['paired_cylinders'] <= view['tracks']))):
                        raise ValueError(f'Invalid capture view for {fmt}/{name}.')
                    proof['raw_view'] = view
                if index.setdefault(sha, proof) != proof:
                    raise ValueError(f'Conflicting verification records for {sha}.')
            if 'reconstruction_sha256' in row:
                sha = row['reconstruction_sha256']
                evidence = json.loads((ROOT/'docs/validation/v2.4-rm-sd/reconstructed-raw.json').read_bytes())
                if fmt != 'rm-sd' or sha != evidence['raw']['sha256'] or sha in index:
                    raise ValueError('Unverified reconstructed image.')
                index[sha] = dict(index[sources['raw']], reconstructed=True)
    return index


def build(master, ledger, helper):
    associations = ledger['associations']
    blocks = catalogue.definitions(master)
    raw_pairs = json.loads((ROOT/'fixtures/diskdefs-raw-pairs.json').read_text(encoding='utf-8'))
    variants = check_raw_pairs(raw_pairs, blocks)
    layout_aliases = reviewed(master, blocks)
    # Apply the same provenance, hold and native checks to the archived revisions.
    blocks.update({name: item['definition'] for name, item in layout_aliases.items()})
    linked = variants | set(layout_aliases) | {item['target'] for item in layout_aliases.values()}
    geometries = {}
    crosswalk = json.loads((ROOT/'fixtures/diskdefs-kraemer.json').read_text(encoding='utf-8'))
    review = json.loads((ROOT/'fixtures/diskdefs-kraemer-review.json').read_text(encoding='utf-8'))
    matches = json.loads((ROOT/'fixtures/diskdefs-kraemer-matches.json').read_text(encoding='utf-8'))
    if (review['source_sha256'] != crosswalk['source_sha256'] or
            any(review[k] != matches[k] for k in ('source_sha256','master_sha256','comparison_sha256'))):
        raise ValueError('Kraemer decisions refer to different inputs')
    scopy = json.loads((ROOT/'fixtures/diskdefs-scopy.json').read_text(encoding='utf-8'))
    if scopy['inputs_sha256'].get(crosswalk['source']) != crosswalk['source_sha256']:
        raise ValueError('SCopy and Kraemer decisions refer to different inputs')
    update = json.loads((ROOT/'fixtures/diskdefs-kraemer-update.json').read_bytes())
    upstream = json.loads((ROOT/'fixtures/diskdefs-upstream-index.json').read_text(encoding='utf-8'))
    entries, executable = {}, {}
    with tempfile.TemporaryDirectory(prefix='cpmwb-catalogue-') as temporary:
        directory = Path(temporary)
        for name, text in blocks.items():
            imported = catalogue.import_definition(text)
            issues = [d.message for d in imported.diagnostics if d.code != 'noncanonical_offset']
            held = any(line.startswith(catalogue.RESEARCH_HOLD) for line in text.splitlines())
            if held:
                issues.append('Research only pending image qualification.')
                issues.extend(line[2:] for line in text.splitlines()
                              if line.startswith(('# Review ', '# Secondary projection ', '# Matching primary ')))
            if not issues:
                (directory / 'diskdefs').write_bytes(text.encode('utf-8'))
                result = subprocess.run([str(helper), 'describe', name], cwd=directory,
                                        capture_output=True, text=True, timeout=10)
                try:
                    geometry = json.loads(result.stdout)
                    if result.returncode or not geometry.get('ok'):
                        issues.append('Native engine rejected the definition.')
                    elif name in linked:
                        step = geometry.pop('skew')
                        if not geometry['skew_table']:
                            geometry['skew_table'] = slots(geometry['sectors_per_track'], step)
                        geometries[name] = geometry
                except ValueError:
                    issues.append('Native engine did not return a valid geometry.')
            evidence = list(raw_evidence(text, ledger.get('external_raw', {}).get(name, [])))
            related = []
            for row in associations.get(name, []):
                # Stored placement alone and a modified effective view cannot
                # establish this exact catalogue revision as image-verified.
                reference = {k: row.get(k) for k in ('disk', 'collection_path', 'td0_sha256',
                    'verification_path', 'verification_sha256', 'archive_heading',
                    'archive_description', 'observed_views', 'effective_geometry')}
                tested = row.get('tested_definition')
                fingerprinted = all(re.fullmatch(r'[0-9a-f]{64}', row.get(key) or '')
                                    for key in ('td0_sha256','verification_sha256'))
                if (row.get('stored_verification') and fingerprinted and row.get('verification_path')
                        and tested and active(tested) == active(text) and not row.get('observed_views')):
                    evidence.append(reference)
                else:
                    related.append(reference)
            sources = [line.lstrip('# ').strip() for line in text.splitlines()
                       if line.lstrip().startswith('#') and
                       any(word in line.lower() for word in ('source', '22disk', 'assumption', 'provisional', 'aliases:'))]
            provisional = any('22disk' in v.lower() or 'provisional' in v.lower() for v in sources)
            status = 'image_verified' if evidence and not issues else 'provisional' if provisional else 'no_recorded_verification'
            origins = []
            if name in upstream['identifiers']:
                origins.append('cpmtools 2.23 identifier; master may include documented corrections')
            if held and any(note.startswith('Source Larry Kraemer, SCopy340,') for note in sources):
                origins.append('SCopy340 worksheet supplied by Larry Kraemer. Provisional Workbench conversion.')
            elif provisional:
                origins.append('22DISK-derived or provisional research; see source notes')
            if not origins:
                origins.append('Workbench master addition; see source/evidence comments')
            origin = '; '.join(origins)
            summary = {'image_verified': 'Image-verified for the recorded exact definition and evidence scope.',
                       'provisional': 'Provisional definition; source attribution is not verification.',
                       'no_recorded_verification': 'No recorded Workbench verification for this exact definition.'}[status]
            entries[name] = dict(definition_sha256=catalogue.digest(text), status=status,
                origin=origin, summary=summary, source_notes=sources, evidence=evidence,
                related_image_evidence=related, executable=not issues, capability_findings=issues,
                definition=text if issues else None)
            if held:
                entries[name]['research_only'] = True
                entries[name]['display_name'] = next((line.removeprefix('# Source description ')
                    for line in text.splitlines() if line.startswith('# Source description ')), name)
                # Keep layout aliases inside the research block. They inherit
                # its hold and never supply evidence to executable definitions.
                aliases = re.findall(r'^# Source alias ([A-Z0-9]+) \| ', text, re.M)
                if aliases:
                    entries[name]['kraemer_aliases'] = aliases
                    # The picker shows four notes. Keep both machine names in view.
                    entries[name]['source_notes'] = sorted(sources, key=lambda note: note.startswith('Historical link '))
            # Cross-catalogue equivalence adds provenance only. A revision
            # change invalidates both the aliases and the comparison findings.
            revision = entries[name]['definition_sha256']
            records = [ledger['entries'][name] for ledger in (crosswalk, review, matches)
                       if ledger['entries'].get(name, {}).get('definition_sha256') == revision]
            if records:
                notes = []
                aliases = sorted({code for r in records for code in r['aliases']})
                if aliases:
                    entries[name]['kraemer_aliases'] = aliases
                    notes.append('Larry Kraemer 22DISK 1.45B equivalent definitions — '
                                 + ', '.join(aliases) + '.')
                pending = sorted({code for r in records for code in r.get('investigate', [])}
                                 - {code for r in records for code in r.get('reviewed', [])})
                if pending:
                    notes.append('Review before use. Larry Kraemer 22DISK 1.45B differs for '
                                 + ', '.join(pending) + '.')
                entries[name]['source_notes'] = notes + [n for r in records for n in r.get('notes', [])] + sources
            change = update['entries'].get(name)
            if change and change['definition_sha256'] == revision:
                entry = entries[name]
                entry['source_notes'].remove(change['supersedes'])
                entry['source_notes'].insert(0, change['note'])
                if change['aliases']:
                    entry['kraemer_aliases'] = sorted(set(entry.get('kraemer_aliases', [])) | set(change['aliases']))
            scopy_record = scopy['entries'].get(name, {})
            if scopy_record.get('definition_sha256') == revision:
                aliases = scopy_record['aliases']
                pending = scopy_record['investigate']
                notes = []
                if aliases:
                    entries[name]['scopy_aliases'] = [item['id'] for item in aliases]
                    names = ', '.join(f"{a['id']} ({a['description']}, row {a['row']})" for a in aliases)
                    notes.append('SCopy340 layout aliases from Larry Kraemer, DISKDEF — ' + names
                                 + '. Machine associations remain unverified by this comparison.')
                if pending:
                    names = ', '.join(f"{a['id']} (row {a['row']})" for a in pending)
                    notes.append('SCopy340 comparison from Larry Kraemer, DISKDEF — '
                                 + names + ' differs. Check the variant before use.')
                entries[name]['scopy_notes'] = notes
            if not issues and name not in layout_aliases:
                executable[name] = text
    for pair in raw_pairs:
        left, right = pair['members']
        if left not in geometries or geometries[left] != geometries.get(right):
            raise ValueError(f'Incompatible or unavailable RAW layouts {left} and {right}.')
    for name, alias in layout_aliases.items():
        target = alias['target']
        if name not in geometries or geometries[name] != geometries.get(target):
            raise ValueError(f'Incompatible or unavailable alias {name} for {target}.')
        layout_aliases[name] = {**entries.pop(name), **alias}
    historical_writes(entries, json.loads((ROOT/'fixtures/diskdefs-historical-writes.json').read_bytes()))
    container_checks(entries, json.loads((ROOT/'fixtures/diskdefs-container-checks.json').read_bytes()),
                     json.loads((ROOT/'fixtures/final-track-manifest.json').read_bytes()) +
                     json.loads((ROOT/'fixtures/container-controls.json').read_bytes()))
    return ''.join(executable.values()), dict(schema_version=1,
        master_sha256=hashlib.sha256(master.encode()).hexdigest(),
        associations_sha256=hashlib.sha256(json.dumps(ledger,sort_keys=True).encode()).hexdigest(),
        upstream=upstream, entries=entries, layout_aliases=layout_aliases, raw_pairs=raw_pairs,
        verified_captures=verified_captures(entries, associations, json.loads(
            (ROOT/'fixtures/diskdefs-verified-captures.json').read_bytes())),
        reading_profiles=reading_profiles(entries, json.loads(
            (ROOT/'fixtures/diskdefs-reading-profiles.json').read_bytes())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', required=True, type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    runtime, metadata = build((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'),
        json.loads((ROOT/'fixtures/diskdefs-associations.json').read_text(encoding='utf-8')), args.helper.resolve())
    outputs = {'diskdefs': runtime, 'diskdefs-provenance.json': json.dumps(metadata, indent=2, ensure_ascii=False)+'\n'}
    for name, text in outputs.items():
        path = ROOT/'fixtures'/name
        if args.check:
            if not path.exists() or path.read_bytes() != text.encode('utf-8'):
                raise SystemExit('Regenerate '+str(path))
        else:
            path.write_bytes(text.encode('utf-8'))
    counts = {status: sum(e['status']==status for e in metadata['entries'].values())
              for status in ('image_verified','provisional','no_recorded_verification')}
    print(json.dumps(dict(entries=len(metadata['entries']), executable=sum(e['executable'] for e in metadata['entries'].values()), statuses=counts)))

if __name__ == '__main__':
    main()
