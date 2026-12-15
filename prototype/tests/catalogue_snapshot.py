# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore the original December 14 assembly in memory for archival hash and line checks."""
import json
from pathlib import Path


def before_layout_aliases():
    from layout_aliases import ARCHIVE, original
    path = Path(__file__).resolve().parents[2]/'fixtures/diskdefs-master'
    return ARCHIVE.sub(original, path.read_bytes().decode('utf-8')).encode('utf-8')


def historical_entries():
    path = Path(__file__).resolve().parents[2]/'fixtures/diskdefs-provenance.json'
    metadata = json.loads(path.read_bytes())
    return {**metadata['entries'], **metadata['layout_aliases']}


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
