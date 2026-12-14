# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore the original December 14 assembly in memory for archival hash and line checks."""
from pathlib import Path


def before_test_cleanup():
    tests = Path(__file__).resolve().parent
    master = (tests.parents[1]/'fixtures/diskdefs-master').read_bytes()
    _, alias = (tests/'preview-alias.diskdefs').read_bytes().split(b'\n\n')
    anchor = b'diskdef impactech-pt20\n'
    if master.count(anchor) != 1 or alias in master:
        raise ValueError('Unexpected placement of the historical test definition')
    for count in (b'375', b'605'):
        master = master.replace(
            b'Original input had '+count+b' definitions before removal of one test entry.',
            b'The preceding '+count+b' definitions are unchanged.')
    return master.replace(anchor, alias+b'\n'+anchor)
