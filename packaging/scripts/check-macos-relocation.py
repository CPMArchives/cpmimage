# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real helper and CLI library relocation without a build directory."""
from pathlib import Path
import shutil
import subprocess
import tempfile
from macos_dependencies import audit_dependencies, relocate_dependencies

with tempfile.TemporaryDirectory(prefix='cpmwb-relocation-') as temporary:
    folder = Path(temporary)
    build = folder / 'removed-build'
    build.mkdir()
    library = build / 'libdsk.5.dylib'
    (build / 'lib.c').write_text('int probe(void) { return 42; }\n')
    (build / 'main.c').write_text('int probe(void); int main(void) { return probe() == 42 ? 0 : 1; }\n')
    subprocess.run(['cc', '-dynamiclib', str(build / 'lib.c'), '-install_name',
                    str(library), '-o', str(library)], check=True)
    app = folder / 'Relocated App.app'
    frameworks = app / 'Contents/Frameworks'
    frameworks.mkdir(parents=True)
    shutil.copy2(library, frameworks / library.name)
    executables = []
    for relative in ('Contents/Helpers/helper', 'Contents/MacOS/cpmtools/tool'):
        target = app / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['cc', str(build / 'main.c'), str(library),
                        '-Wl,-rpath,' + str(build), '-o', str(target)], check=True)
        executables.append(target)
    try:
        audit_dependencies(app)
    except RuntimeError:
        pass
    else:
        raise AssertionError('Build-directory dependency was accepted')
    relocate_dependencies(app)
    shutil.rmtree(build)
    audit_dependencies(app)
    for binary in [frameworks / library.name, *executables]:
        subprocess.run(['codesign', '--force', '--sign', '-', str(binary)], check=True)
    for target in executables:
        subprocess.run([str(target)], cwd=folder, check=True)
    # A missing bundled library must also fail the audit.
    (frameworks / library.name).unlink()
    try:
        audit_dependencies(app)
    except RuntimeError:
        pass
    else:
        raise AssertionError('Missing bundled library was accepted')
print('Helper and CLI relocation, stale search paths, and missing-library checks passed.')
