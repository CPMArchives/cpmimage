# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore the original December 14 assembly in memory for archival hash and line checks."""
import json
from pathlib import Path


def december_baseline():
    return json.loads(Path(__file__).with_name('kraemer-20261214-snapshot.json').read_bytes())


def before_layout_aliases():
    from layout_aliases import ARCHIVE, original
    path = Path(__file__).resolve().parents[2]/'fixtures/diskdefs-master'
    from reconcile_kraemer_update import MARK, catalogue
    text = path.read_bytes().decode('utf-8').partition(MARK)[0]
    blocks = catalogue.definitions(text)
    for name, item in december_baseline().items():
        if 'definition' in item:
            text = text.replace(blocks[name], item['definition'])
    return ARCHIVE.sub(original, text).encode('utf-8')


def historical_entries():
    path = Path(__file__).resolve().parents[2]/'fixtures/diskdefs-provenance.json'
    metadata = json.loads(path.read_bytes())
    entries = {**metadata['entries'], **metadata['layout_aliases']}
    for name, item in december_baseline().items():
        entries[name].pop('kraemer_aliases', None)
        entries[name].update(item)
    # The SCopy census preceded the external RAW checks added in f5e067b.
    for name in ('p112','p112-old'):
        entries[name]['status'] = 'no_recorded_verification'
        entries[name]['evidence'] = []
    return entries


def before_test_cleanup():
    tests = Path(__file__).resolve().parent
    master = before_layout_aliases()
    _, alias = (tests/'preview-alias.diskdefs').read_bytes().split(b'\n\n')
    anchor = b'diskdef impactech-pt20\n'
    if master.count(anchor) != 1 or alias in master:
        raise ValueError('Unexpected placement of the historical test definition')
    for count in (b'375', b'605'):
        master = master.replace(
            b'Original input had '+count+b' definitions before removal of one test entry.',
            b'The preceding '+count+b' definitions are unchanged.')
    return master.replace(anchor, alias+b'\n'+anchor)
