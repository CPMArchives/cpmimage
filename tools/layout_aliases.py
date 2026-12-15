# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewed shared layouts. Preserve legacy bytes for explicit, revision-bound lookups."""
import re
from compare_kraemer_catalogue import catalogue

MARKER = '# Workbench layout alias '
ARCHIVE = re.compile(
    r'^# Workbench layout alias (\S+) -> (\S+) \| (.+)\n'
    r'# Revisions ([0-9a-f]{64}) ([0-9a-f]{64})\n'
    r'((?:#\|.*\n)+)', re.M)


def original(match):
    return ''.join(line[2:] for line in match[6].splitlines(keepends=True))


def reviewed(master, blocks):
    aliases = {}
    for match in ARCHIVE.finditer(master):
        name, target, label, revision, target_revision = match.groups()[:5]
        text = original(match)
        if (name in blocks or name in aliases or target not in blocks
                or catalogue.definitions(text) != {name: text}
                or catalogue.digest(text) != revision
                or catalogue.digest(blocks[target]) != target_revision):
            raise ValueError(f'Review the layout alias {name} and its target {target} again.')
        aliases[name] = dict(target=target, display_name=label, definition=text,
                             target_sha256=target_revision)
    if master.count(MARKER) != len(aliases):
        raise ValueError('Malformed Workbench layout alias archive.')
    return aliases
