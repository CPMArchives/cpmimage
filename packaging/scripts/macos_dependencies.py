# SPDX-License-Identifier: GPL-3.0-or-later
"""Relocate bundled LibDsk loads and reject external macOS build dependencies."""
import os
from pathlib import Path
import re
import subprocess

MAGIC = {b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
         b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}


def binaries(app):
    for path in app.rglob('*'):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open('rb') as stream:
            if stream.read(4) in MAGIC:
                yield path


def dependencies(path):
    output = subprocess.check_output(['otool', '-L', str(path)], text=True)
    return [line.strip().split(' (')[0] for line in output.splitlines()[1:]]


def relocate_dependencies(app):
    library = app / 'Contents/Frameworks/libdsk.5.dylib'
    if not library.is_file():
        raise RuntimeError(f'Missing bundled library: {library}')
    for path in binaries(app):
        commands = subprocess.check_output(['otool', '-l', str(path)], text=True)
        for rpath in re.findall(r'cmd LC_RPATH\s+cmdsize \d+\s+path (.*?) \(offset', commands):
            if rpath.startswith('/'):
                subprocess.run(['install_name_tool', '-delete_rpath', rpath, str(path)], check=True)
        for dependency in dependencies(path):
            if Path(dependency).name != 'libdsk.5.dylib' or path == library:
                continue
            relative = os.path.relpath(library, path.parent)
            target = '@loader_path/' + relative
            if dependency != target:
                subprocess.run(['install_name_tool', '-change', dependency,
                                target, str(path)], check=True)
    subprocess.run(['install_name_tool', '-id', '@rpath/libdsk.5.dylib',
                    str(library)], check=True)


def audit_dependencies(app):
    rows = []
    for path in binaries(app):
        loads = dependencies(path)
        for dependency in loads:
            if dependency.startswith('/') and not dependency.startswith(('/usr/lib/', '/System/Library/')):
                raise RuntimeError(f'External library dependency in {path}: {dependency}')
            if dependency.startswith('@loader_path/'):
                target = path.parent / dependency.removeprefix('@loader_path/')
                if not target.exists():
                    raise RuntimeError(f'Missing bundle dependency in {path}: {dependency}')
        commands = subprocess.check_output(['otool', '-l', str(path)], text=True)
        for rpath in re.findall(r'cmd LC_RPATH\s+cmdsize \d+\s+path (.*?) \(offset', commands):
            if rpath.startswith('/'):
                raise RuntimeError(f'Absolute runtime search path in {path}: {rpath}')
        rows.append(dict(path=str(path.relative_to(app)), dependencies=loads))
    return rows
