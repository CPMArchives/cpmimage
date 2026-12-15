# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import os,platform,shutil,subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from notices import BASE,ROOT,create
from utility_bundle import install_utilities
from wordstar_bundle import install_wordstar
from editor_bundle import install_validator, stage_editor
architecture = {'aarch64': 'arm64', 'x86_64': 'x86-64'}.get(platform.machine())
if architecture is None:
 raise SystemExit('Unsupported package build architecture: ' + platform.machine())
out=BASE/'dist'/f'CPMImage-linux-{architecture}'
if out.exists():shutil.rmtree(out)
for sub in ['bin','lib','libexec','share/cpmimage','plugins']: (out/sub).mkdir(parents=True,exist_ok=True)
shutil.copy2(BASE/'app-linux/cpmimage-review',out/'bin/cpmwb')
qt=BASE/'qt-linux/install'
for stem in ['Core','Gui','Widgets','PrintSupport','XcbQpa','OpenGL']:
 for f in (qt/'lib').glob('libQt6'+stem+'.so*'):
  if f.is_symlink(): (out/'lib'/f.name).symlink_to(os.readlink(f))
  elif f.is_file(): shutil.copy2(f,out/'lib'/f.name)
for group in ['platforms','xcbglintegrations','imageformats','platformthemes','styles']:
 if group=='platforms':
  (out/'plugins/platforms').mkdir(exist_ok=True)
  for name in ['libqxcb.so','libqoffscreen.so']:shutil.copy2(qt/'plugins/platforms'/name,out/'plugins/platforms'/name)
 elif (qt/'plugins'/group).exists():shutil.copytree(qt/'plugins'/group,out/'plugins'/group,symlinks=True)
helper=ROOT/'prototype/build/helper-readonly';shutil.copy2(helper,out/'libexec/cpmimage-helper')
for f in (ROOT/'prototype/build/deps/lib').glob('libdsk.so.5*'):
 if f.is_symlink(): (out/'lib'/f.name).symlink_to(os.readlink(f))
 else: shutil.copy2(f,out/'lib'/f.name)
runtime=out/'runtime';(runtime/'bin').mkdir(parents=True);(runtime/'lib').mkdir()
py=BASE/'python-linux';shutil.copy2(py/'bin/python3.13',runtime/'bin/python3.13')
for f in (py/'lib').glob('libpython*.so*'):
 if f.is_symlink(): (runtime/'lib'/f.name).symlink_to(os.readlink(f))
 else:shutil.copy2(f,runtime/'lib'/f.name)
shutil.copytree(py/'lib/python3.13',runtime/'lib/python3.13',symlinks=True,ignore=shutil.ignore_patterns('__pycache__','test','config-*'))
validator = install_validator(runtime, 'linux-' + architecture)
archive_codecs = sorted(str(path.relative_to(ROOT)) for path in (ROOT/'prototype/archive_codecs').iterdir() if path.is_file())
for rel in ['prototype/archive_view.py', 'prototype/broker.py','prototype/command_console.py','prototype/format_preview.py','prototype/console_commands.json','prototype/td02imd_cli.py','prototype/physical_comparison.py','prototype/investigation.py','prototype/catalogue.py','prototype/container_mapping.py','prototype/teledisk_inspection.py','prototype/imd_inspection.py','prototype/publication.py','prototype/source_ownership.py','prototype/helper_guard.py','experiments/process-comparison/adapters.py','experiments/process-comparison/windows_supervisor.py','fixtures/diskdefs','fixtures/diskdefs-metadata.json','fixtures/diskdefs-provenance.json'] + archive_codecs:
 dst=out/'share/cpmimage'/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,dst)
stage_editor(out/'share/cpmimage')
install_utilities(out/'bin', 'linux')
renderer=install_wordstar(out/'bin',out/'share/licenses/cpmimage','linux-'+architecture)
(out/'bin/qt.conf').write_text('[Paths]\nPrefix=..\nLibraries=lib\nPlugins=plugins\n')
launcher=out/'cpmwb';launcher.write_text('''#!/bin/sh
HERE=$(CDPATH= cd -- "${0%/*}" && pwd)
export QT_PLUGIN_PATH="$HERE/plugins"
export QT_QPA_PLATFORM_PLUGIN_PATH="$HERE/plugins/platforms"
unset QT_QPA_PLATFORMTHEME QT_STYLE_OVERRIDE
exec "$HERE/bin/cpmwb" "$@"
''');launcher.chmod(0o755)
for f in out.rglob('*'):
 if not f.is_file() or f.is_symlink():continue
 with f.open('rb') as stream:magic=stream.read(4)
 if magic!=b'\x7fELF':continue
 # The locked manylinux extension is already relocatable. Preserve its wheel bytes.
 if validator/'rpds' in f.parents:continue
 if f in (out/'bin/cpmwb',out/'libexec/cpmimage-helper',renderer):rpath='$ORIGIN/../lib'
 elif any(out/'bin'/suite in f.parents for suite in ('cpmtools', 'libdsk', 'imagedisk')):rpath='$ORIGIN/../../lib'
 elif f==runtime/'bin/python3.13':rpath='$ORIGIN/../lib'
 elif out/'plugins' in f.parents:rpath='$ORIGIN/../../lib'
 else:rpath='$ORIGIN'
 subprocess.run(['patchelf','--set-rpath',rpath,str(f)],check=True)
create(out/'share/licenses/cpmimage','linux',validator)
print(out)
