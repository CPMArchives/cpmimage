# SPDX-License-Identifier: GPL-3.0-or-later
"""Run one bundled utility without a shell, holding Workbench ownership locks."""
import contextlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
import stat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_ownership import Ownership


def catalogue():
    return json.loads(Path(__file__).with_name('console_commands.json').read_text())['commands']


def argument_paths(command, args):
    """Identify pathname arguments conservatively; never interpret shell syntax."""
    options = {o['token']: o for o in command['options']}
    paths = []
    position = 0
    pending = None
    for arg in args:
        if pending:
            if pending['kind'] in ('path', 'image'):
                paths.append(arg)
            pending = None
            continue
        option = options.get(arg)
        if option:
            if option['kind'] and not arg.endswith('='):
                pending = option
            continue
        attached = next((o for key, o in options.items() if key.endswith('=') and arg.startswith(key)), None)
        if attached:
            if attached['kind'] == 'path':
                paths.append(arg.split('=', 1)[1])
            continue
        if arg.startswith('-'):
            # Unknown switches can hide filenames; lock any explicit value and
            # existing embedded pathname too. The native utility validates syntax.
            if '=' in arg:
                paths.append(arg.split('=', 1)[1])
            continue
        roles = command['positionals']
        role = roles[min(position, len(roles)-1)] if roles else 'path'
        if role in ('image', 'path'):
            paths.append(arg)
        position += 1
    # Option values not understood by the completion catalogue may still be files.
    paths.extend(a for a in args if not a.startswith('-') and Path(a).exists())
    return list(dict.fromkeys(paths))


def positional_arguments(command, args):
    options = {o['token']: o for o in command['options']}
    values = []
    pending = False
    for arg in args:
        if pending:
            pending = False
            continue
        if arg in options:
            pending = bool(options[arg]['kind']) and not arg.endswith('=')
        elif any(key.endswith('=') and arg.startswith(key) for key in options):
            continue
        elif arg.startswith('-'):
            # Recognize cpmtools getopt groups and attached values.
            if command['family'] == 'cpmtools' and len(arg)>1 and not arg.startswith('--'):
                for i, letter in enumerate(arg[1:], 1):
                    option = options.get('-'+letter)
                    if not option:
                        return None
                    if option['kind']:
                        pending = i == len(arg)-1
                        break
            else:
                return None
        else:
            values.append(arg)
    return values


def write_paths(command, args):
    positions = positional_arguments(command, args)
    if positions is None:
        return argument_paths(command, args)
    name = command['name']
    if name == 'cpmcp' and len(positions)>=3:
        is_cpm = lambda value: re.match(r'^[0-9]{1,2}:', value) is not None
        if all(is_cpm(v) for v in positions[1:-1]) and not is_cpm(positions[-1]):
            return [positions[-1]]  # Export reads the image; only the host output is written.
        if is_cpm(positions[-1]):
            return positions[:1]
    if name in ('dsktrans','dskdump','bin2imd','td02imd'):
        return positions[1:2]
    if name == 'imdu':
        outputs = positions[-1:] if len(positions)>=2 else []
        return outputs + [a.split('=',1)[1] for a in args if a.upper().startswith('-EC=')]
    if name in ('cpmrm','cpmchmod','cpmchattr','mkfs.cpm','fsck.cpm','fsed.cpm'):
        return positions[:1]
    return argument_paths(command, args)

def same_file(path, other):
    try:
        path, other = Path(path).resolve(), Path(other).resolve()
        return path == other or (path.exists() and other.exists() and os.path.samefile(path, other))
    except (OSError, ValueError):
        return False


def copy_for_edit(source, destination, held):
    """Publish a new copy without replacing a pathname or touching source bytes."""
    source, destination = Path(source).resolve(), Path(destination).absolute()
    owner = held.enter_context(Ownership(destination, Path.home()/'.cpmimage'/'ownership'))
    if owner.current is not None:
        raise ValueError('Choose a new filename for the edited copy; existing files are never replaced.')
    before = source.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('The source must be a regular disk-image file.')
    with tempfile.TemporaryDirectory(prefix='.cpmimage-console-copy-', dir=destination.parent) as scratch:
        staged = Path(scratch)/'image'
        with source.open('rb') as incoming, staged.open('xb') as outgoing:
            opened = os.fstat(incoming.fileno())
            if (opened.st_dev, opened.st_ino, opened.st_size) != (before.st_dev, before.st_ino, before.st_size):
                raise ValueError('The source changed before it could be copied.')
            shutil.copyfileobj(incoming, outgoing, 1024*1024)
            outgoing.flush(); os.fsync(outgoing.fileno())
        after = source.stat()
        signature = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if signature(before) != signature(after) or staged.stat().st_size != before.st_size:
            raise ValueError('The source changed while it was being copied.')
        owner.reserve_replacement(staged)
        owner.check()
        os.link(staged, destination)  # Atomic, no-clobber publication, on the same filesystem.
        owner.adopt_replacement()
    return destination.resolve()


def redirect_image_arguments(args, source, destination):
    redirected = []
    for arg in args:
        if arg.startswith('-'):
            if '=' in arg:
                option, value = arg.split('=', 1)
                if value and same_file(value, source): arg = option+'='+str(destination)
        elif same_file(arg, source):
            arg = str(destination)
        redirected.append(arg)
    return redirected

def run(spec):
    commands = {c['name']: c for c in catalogue()}
    name = spec['command']
    if name not in commands:
        raise ValueError('Choose a bundled utility from the command list.')
    command = commands[name]
    args = spec['arguments']
    if not isinstance(args, list) or any(not isinstance(a, str) or '\0' in a for a in args):
        raise ValueError('Invalid utility arguments.')
    cwd = Path(spec['cwd']).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError('Choose an existing working directory.')
    os.chdir(cwd)
    binary = Path(spec['utilities']).resolve() / command['family'] / (name + ('.exe' if os.name == 'nt' else ''))
    env = dict(os.environ)
    for key in ('PYTHONHOME', 'PYTHONPATH', 'CPMTOOLSFMT', 'CPMTOOLS_DISKDEFS'):
        env.pop(key, None)
    if command['family'] == 'cpmtools':
        definitions = Path(spec['diskdefs']).resolve(strict=True)
        env['CPMTOOLS_DISKDEFS'] = str(definitions)
    argv = [str(binary), *args]
    if name == 'td02imd':
        argv = [sys.executable, '-I', '-B', str(Path(__file__).with_name('td02imd_cli.py')),
                '--helper', spec['helper'], *args]
    elif not binary.is_file():
        raise ValueError('Bundled utility is missing: ' + name)
    help_only = args in (['--help'], ['-h'], ['-?'], ['--version'], ['--formats'], ['--types'])
    writing = command['may_write'] and not help_only and not (name == 'fsck.cpm' and '-n' in args)
    paths = write_paths(command, args)
    active = spec.get('active_image')
    copy_needed = bool(writing and active and any(same_file(path, active) for path in paths))
    if spec.get('plan_only') is True:
        print(json.dumps(dict(copy_needed=copy_needed, may_write=writing)), flush=True)
        return 0
    with contextlib.ExitStack() as held:
        copy_path = None
        if copy_needed:
            if spec.get('confirmed') is not True:
                raise ValueError('Confirm the modifying command before creating its copy.')
            if not spec.get('copy_destination'):
                raise ValueError('Choose a new filename for a separate edited copy.')
            copy_path = copy_for_edit(active, spec['copy_destination'], held)
            args = redirect_image_arguments(args, active, copy_path)
            paths = write_paths(command, args)
            argv = ([sys.executable, '-I', '-B', str(Path(__file__).with_name('td02imd_cli.py')), '--helper', spec['helper'], *args]
                    if name == 'td02imd' else [str(binary), *args])
            print('Editing separate copy: '+str(copy_path)+'\nOriginal image and Workbench session remain unchanged.', flush=True)
            print('Running: '+subprocess.list2cmdline([name, *args]), flush=True)
        if writing:
            if spec.get('confirmed') is not True:
                raise ValueError('Confirm this image-modifying command before running it.')
            protected = [Path(p).resolve() for p in spec.get('protected', []) if p]
            locked_paths, locked_identities = set(), set()
            if copy_path:
                info = copy_path.stat()
                locked_paths.add(os.path.normcase(str(copy_path)))
                locked_identities.add((info.st_dev, info.st_ino))
            for raw in sorted(paths):
                p = Path(raw).resolve()
                if p.is_dir():
                    # cpmcp host export directory: protect existing outputs conservatively.
                    candidates = []
                    if name == 'cpmcp':
                        # Ask the same native reader for possible exported names,
                        # rather than locking unrelated files in the output directory.
                        fmt, driver = 'ibm-3740', 'raw'
                        for i, arg in enumerate(args):
                            if arg in ('-f', '-T') and i+1<len(args):
                                if arg == '-f': fmt = args[i+1]
                                else: driver = args[i+1]
                            elif arg.startswith('-f') and len(arg)>2: fmt = arg[2:]
                            elif arg.startswith('-T') and len(arg)>2: driver = arg[2:]
                        positions = positional_arguments(command, args)
                        if not positions:
                            raise ValueError('Cannot establish export filenames; specify -f FORMAT and explicit file arguments.')
                        with tempfile.TemporaryDirectory(prefix='cpmimage-console-list-') as scratch:
                            shutil.copyfile(definitions, Path(scratch)/'diskdefs')
                            listed = subprocess.run([spec['helper'], 'list', str(Path(positions[0]).resolve()), fmt, driver],
                                                    cwd=scratch, env=env, capture_output=True, timeout=30)
                        listing = json.loads(listed.stdout)
                        if listed.returncode or not listing.get('ok'):
                            raise ValueError('Cannot establish export filenames. Check the format and image arguments.')
                        for entry in listing['entries']:
                            filename = entry['name'][2:].replace('/', ',')
                            if '-u' not in args: filename = filename.lower()
                            candidates.append(p/filename)

                else:
                    candidates = [p]
                for candidate in candidates:
                    if candidate.exists() and not candidate.is_file():
                        raise ValueError('Console ownership requires regular image/files, not devices.')
                    for opened in protected:
                        if candidate == opened or (candidate.exists() and opened.exists() and os.path.samefile(candidate, opened)):
                            raise ValueError('This file is open in Workbench. Close its image tab before modifying it from the console: ' + str(candidate))
                    key = os.path.normcase(str(candidate.resolve()))
                    info = candidate.stat() if candidate.exists() else None
                    file_id = (info.st_dev, info.st_ino) if info else None
                    if key in locked_paths or (file_id and file_id in locked_identities):
                        continue
                    held.enter_context(Ownership(candidate, Path.home()/'.cpmimage'/'ownership'))
                    locked_paths.add(key)
                    if file_id: locked_identities.add(file_id)
        child = subprocess.Popen(argv, env=env, stdin=sys.stdin.buffer, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer)
        return child.wait()


def main():
    try:
        # The GUI sends this only after process-tree containment is established.
        line = bytearray()
        while not line.endswith(b'\n'):
            byte = os.read(sys.stdin.fileno(), 1)
            if not byte or len(line) > 1024 * 1024:
                raise ValueError('Incomplete or oversized console request.')
            line.extend(byte)
        spec = json.loads(line)
        return run(spec)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print('Console: ' + str(error), file=sys.stderr, flush=True)
        return 2


if __name__ == '__main__':
    sys.exit(main())
